import frappe
from frappe.utils import today, add_days, flt

def execute(filters=None):
    filters = filters or {}
    date = filters.get("date", today())
    branch = filters.get("branch")

    columns = [
        {"label": "Metric", "fieldname": "metric", "fieldtype": "Data", "width": 220},
        {"label": "Value", "fieldname": "value", "fieldtype": "Data", "width": 160},
        {"label": "Unit", "fieldname": "unit", "fieldtype": "Data", "width": 100},
    ]

    def q(sql, *args):
        return frappe.db.sql(sql, args, as_dict=True)

    branch_filter = "AND company = %s" if branch else ""
    branch_args = [branch] if branch else []

    # Revenue
    rev = frappe.db.sql(f"""
        SELECT COALESCE(SUM(grand_total),0) as total, COUNT(*) as cnt
        FROM `tabSales Invoice`
        WHERE docstatus=1 AND posting_date=%s {branch_filter}
    """, [date] + branch_args, as_dict=True)[0]

    # Table stats
    total_tables = frappe.db.count("Table Master", {"branch": branch} if branch else {})
    sessions = frappe.db.sql(f"""
        SELECT COUNT(*) as cnt, COALESCE(AVG(dining_duration_minutes),0) as avg_dur
        FROM `tabDining Session`
        WHERE docstatus=1 AND DATE(check_in)=%s
    """, [date], as_dict=True)[0]

    # Kitchen
    kt = frappe.db.sql("""
        SELECT 
            COUNT(*) as total,
            AVG(TIMESTAMPDIFF(MINUTE, queued_at, ready_at)) as avg_prep
        FROM `tabKitchen Ticket`
        WHERE DATE(queued_at)=%s AND status='Ready'
    """, [date], as_dict=True)[0]

    # Feedback
    fb = frappe.db.sql("""
        SELECT COALESCE(AVG(rating),0) as avg_rating, COUNT(*) as cnt
        FROM `tabCustomer Feedback`
        WHERE DATE(creation)=%s
    """, [date], as_dict=True)[0]

    # Inventory alerts
    low_stock = frappe.db.sql("""
        SELECT COUNT(*) as cnt FROM `tabBin`
        WHERE actual_qty <= reorder_level AND reorder_level > 0
    """, as_dict=True)[0]

    data = [
        {"metric": "— REVENUE —", "value": "", "unit": ""},
        {"metric": "Total Revenue", "value": f"₹{flt(rev.total):,.2f}", "unit": "INR"},
        {"metric": "Total Invoices", "value": rev.cnt, "unit": "count"},
        {"metric": "Avg Order Value", "value": f"₹{flt(rev.total)/max(rev.cnt,1):,.2f}", "unit": "INR"},
        {"metric": "— TABLES —", "value": "", "unit": ""},
        {"metric": "Total Tables", "value": total_tables, "unit": "count"},
        {"metric": "Dining Sessions", "value": sessions.cnt, "unit": "count"},
        {"metric": "Table Turnover Rate", "value": f"{flt(sessions.cnt)/max(total_tables,1):.2f}", "unit": "x"},
        {"metric": "Avg Dining Duration", "value": f"{flt(sessions.avg_dur):.1f}", "unit": "minutes"},
        {"metric": "— KITCHEN —", "value": "", "unit": ""},
        {"metric": "Orders Completed", "value": kt.total or 0, "unit": "count"},
        {"metric": "Avg Prep Time", "value": f"{flt(kt.avg_prep):.1f}", "unit": "minutes"},
        {"metric": "— CUSTOMER EXPERIENCE —", "value": "", "unit": ""},
        {"metric": "Feedback Received", "value": fb.cnt, "unit": "count"},
        {"metric": "Avg Rating", "value": f"{flt(fb.avg_rating):.1f}/5", "unit": "stars"},
        {"metric": "— INVENTORY —", "value": "", "unit": ""},
        {"metric": "Low Stock Items", "value": low_stock.cnt, "unit": "items"},
    ]

    return columns, data
