"""
HQ Dashboard API — aggregates data across all branches in a single call.
"""
import frappe
from datetime import datetime, date, timedelta

@frappe.whitelist()
def get_hq_summary():
    """Returns full chain-wide summary for the HQ dashboard."""
    today = date.today().isoformat()
    since_7d = (date.today() - timedelta(days=7)).isoformat()

    branches = frappe.get_all("Company", pluck="name")
    branch_data = [_branch_summary(b, today, since_7d) for b in branches]

    chain = _chain_kpis(branch_data)
    alerts = _critical_alerts(branches)
    top_items = _top_items(today)
    hourly = _hourly_revenue(today)

    return {
        "generated_at": datetime.now().isoformat(),
        "chain":        chain,
        "branches":     branch_data,
        "alerts":       alerts,
        "top_items":    top_items,
        "hourly_revenue": hourly,
    }

def _branch_summary(branch: str, today: str, since_7d: str) -> dict:
    rev = frappe.db.sql("""
        SELECT SUM(grand_total) AS rev, COUNT(*) AS orders, AVG(grand_total) AS aov
        FROM `tabSales Order`
        WHERE (branch=%s OR company=%s) AND DATE(transaction_date)=%s AND docstatus=1
    """, (branch, branch, today), as_dict=True)[0]

    occ = frappe.db.sql("""
        SELECT
            SUM(status='Occupied') AS occ,
            COUNT(*) AS total
        FROM `tabTable Master` WHERE branch=%s
    """, (branch,), as_dict=True)[0]

    rating = frappe.db.sql("""
        SELECT AVG(rating) AS avg_r FROM `tabCustomer Feedback`
        WHERE branch=%s AND DATE(creation)=%s
    """, (branch, today), as_dict=True)[0]

    kitchen = frappe.db.sql("""
        SELECT AVG(TIMESTAMPDIFF(MINUTE, queued_at, ready_at)) AS prep_time,
               SUM(status IN ('Queued','Preparing')) AS pending
        FROM `tabKitchen Ticket` WHERE branch=%s AND DATE(creation)=%s
    """, (branch, today), as_dict=True)[0]

    crit_stock = frappe.db.sql("""
        SELECT COUNT(*) FROM `tabBin`
        WHERE warehouse LIKE %s AND actual_qty <= reorder_level AND reorder_level > 0
    """, (f"%{branch}%",))[0][0] or 0

    weekly_rev = frappe.db.sql("""
        SELECT COALESCE(SUM(grand_total), 0) FROM `tabSales Order`
        WHERE (branch=%s OR company=%s) AND DATE(transaction_date)>=%s AND docstatus=1
    """, (branch, branch, since_7d))[0][0] or 0

    total = int(occ.total or 1)
    occupied = int(occ.occ or 0)

    return {
        "branch":           branch,
        "revenue_today":    float(rev.rev or 0),
        "orders_today":     int(rev.orders or 0),
        "aov":              round(float(rev.aov or 0), 2),
        "occupancy_pct":    round(occupied / total * 100, 1),
        "occupied_tables":  occupied,
        "total_tables":     total,
        "avg_rating":       round(float(rating.avg_r or 0), 2),
        "avg_prep_mins":    round(float(kitchen.prep_time or 0), 1),
        "pending_orders":   int(kitchen.pending or 0),
        "critical_stock":   int(crit_stock),
        "revenue_7d":       float(weekly_rev),
    }

def _chain_kpis(branch_data: list) -> dict:
    total_rev  = sum(b["revenue_today"] for b in branch_data)
    total_ord  = sum(b["orders_today"] for b in branch_data)
    avg_occ    = round(sum(b["occupancy_pct"] for b in branch_data) / max(len(branch_data), 1), 1)
    avg_rating = round(sum(b["avg_rating"] for b in branch_data) / max(len(branch_data), 1), 2)
    total_crit = sum(b["critical_stock"] for b in branch_data)
    total_pend = sum(b["pending_orders"] for b in branch_data)
    return {
        "total_revenue_today":  total_rev,
        "total_orders_today":   total_ord,
        "avg_occupancy_pct":    avg_occ,
        "avg_rating":           avg_rating,
        "critical_stock_total": total_crit,
        "pending_orders_total": total_pend,
    }

def _critical_alerts(branches: list) -> list:
    alerts = []
    for branch in branches:
        # Low stock
        items = frappe.db.sql("""
            SELECT item_code as item_name, actual_qty, reorder_level
            FROM `tabBin`
            WHERE warehouse LIKE %s AND actual_qty <= reorder_level AND reorder_level > 0
            LIMIT 3
        """, (f"%{branch}%",), as_dict=True)
        for item in items:
            alerts.append({"type": "stock",  "branch": branch,
                           "message": f"{item.item_name}: {item.actual_qty} units left (Reorder: {item.reorder_level})",
                           "severity": "critical"})
        # Pending orders > 15 min
        long_pending = frappe.db.sql("""
            SELECT COUNT(*) FROM `tabKitchen Ticket`
            WHERE branch=%s AND status='Queued'
              AND TIMESTAMPDIFF(MINUTE, queued_at, NOW()) > 15
        """, (branch,))[0][0]
        if long_pending:
            alerts.append({"type": "kitchen", "branch": branch,
                           "message": f"{long_pending} orders waiting > 15 min",
                           "severity": "warning"})
        # Bad reviews today
        bad = frappe.db.count("Customer Feedback", {
            "branch": branch, "rating": ["<", 3],
            "creation": [">=", date.today().isoformat()]
        })
        if bad:
            alerts.append({"type": "feedback", "branch": branch,
                           "message": f"{bad} negative reviews today",
                           "severity": "warning"})
    alerts.sort(key=lambda x: 0 if x["severity"] == "critical" else 1)
    return alerts[:20]

def _top_items(today: str) -> list:
    return frappe.db.sql("""
        SELECT si.item_name, SUM(si.qty) AS qty_sold, SUM(si.amount) AS revenue
        FROM `tabSales Order Item` si
        JOIN `tabSales Order` so ON so.name = si.parent
        WHERE DATE(so.transaction_date)=%s AND so.docstatus=1
        GROUP BY si.item_name ORDER BY qty_sold DESC LIMIT 10
    """, (today,), as_dict=True)

def _hourly_revenue(today: str) -> list:
    return frappe.db.sql("""
        SELECT HOUR(creation) AS hour, SUM(grand_total) AS revenue, COUNT(*) AS orders
        FROM `tabSales Order`
        WHERE DATE(transaction_date)=%s AND docstatus=1
        GROUP BY HOUR(creation) ORDER BY hour
    """, (today,), as_dict=True)
