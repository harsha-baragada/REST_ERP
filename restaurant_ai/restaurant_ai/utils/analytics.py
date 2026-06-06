import frappe
from frappe.utils import today

def run_daily_reconciliation():
    """Scheduled task to compile daily performance metrics and reconcile dining session values."""
    frappe.logger().info("Running daily reconciliation for Restaurant AI")
    
    # Reconcile completed dining sessions that have checkout times but no order value
    completed_sessions = frappe.get_all("Dining Session", filters={
        "check_out": ["is", "set"],
        "order_value": 0,
        "docstatus": 1
    }, fields=["name", "sales_invoice"])
    
    for session in completed_sessions:
        if session.sales_invoice:
            invoice_total = frappe.db.get_value("Sales Invoice", session.sales_invoice, "grand_total")
            if invoice_total:
                frappe.db.set_value("Dining Session", session.name, "order_value", invoice_total)
                frappe.logger().info(f"Reconciled Dining Session {session.name} with Sales Invoice {session.sales_invoice}")
