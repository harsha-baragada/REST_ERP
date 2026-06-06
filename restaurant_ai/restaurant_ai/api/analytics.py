import frappe

@frappe.whitelist()
def get_occupancy_dashboard(branch=None, date=None):
    date = date or frappe.utils.today()
    filters = {"docstatus": 1, "check_in": [">=", date]}
    if branch:
        filters["branch"] = branch

    sessions = frappe.get_list("Dining Session", filters=filters,
                               fields=["dining_duration_minutes", "order_value", "section", "table"])
    total_tables = frappe.db.count("Table Master", {"branch": branch} if branch else {})
    occupied = frappe.db.count("Table Master", {"status": "Occupied", **({"branch": branch} if branch else {})})
    avg_duration = (sum(s.dining_duration_minutes or 0 for s in sessions) / len(sessions)) if sessions else 0
    total_revenue = sum(s.order_value or 0 for s in sessions)

    return {
        "occupancy_rate": round((occupied / total_tables * 100), 2) if total_tables else 0,
        "table_turnover": round(len(sessions) / total_tables, 2) if total_tables else 0,
        "avg_dining_duration_minutes": round(avg_duration, 1),
        "total_sessions_today": len(sessions),
        "total_revenue_today": total_revenue,
        "tables_by_status": {
            status: frappe.db.count("Table Master", {"status": status, **({"branch": branch} if branch else {})})
            for status in ["Available", "Occupied", "Reserved", "Cleaning"]
        }
    }

@frappe.whitelist()
def get_sales_history(branch=None, days=90):
    results = frappe.db.sql("""
        SELECT posting_date as ds, SUM(grand_total) as y
        FROM `tabSales Invoice`
        WHERE docstatus=1
        AND posting_date >= DATE_SUB(CURDATE(), INTERVAL %s DAY)
        GROUP BY posting_date
        ORDER BY posting_date
    """, (int(days),), as_dict=True)
    return results
