import frappe
from frappe.utils import now, time_diff_in_seconds

def check_unattended_tables():
    """Run every hour via scheduler. Alert if table occupied > 3 mins without order."""
    occupied = frappe.get_list("Table Master", filters={"status": "Occupied"},
                               fields=["name", "last_status_change"])
    for table in occupied:
        last_change = table.last_status_change or now()
        minutes_occupied = time_diff_in_seconds(now(), last_change) / 60
        has_active_ticket = frappe.db.count("Kitchen Ticket", {
            "table": table.name,
            "status": ["in", ["Queued", "Preparing"]]
        })
        if minutes_occupied > 3 and not has_active_ticket:
            frappe.publish_realtime(
                "unattended_table_alert",
                {"table": table.name, "minutes": round(minutes_occupied)},
                room="occupancy_dashboard"
            )

def check_cleaning_compliance():
    """Alert if table in Cleaning status > 15 minutes."""
    cleaning_tables = frappe.get_list("Table Master", filters={"status": "Cleaning"},
                                      fields=["name", "last_status_change"])
    for table in cleaning_tables:
        last_change = table.last_status_change or now()
        minutes_cleaning = time_diff_in_seconds(now(), last_change) / 60
        if minutes_cleaning > 15:
            frappe.publish_realtime(
                "cleaning_overdue_alert",
                {"table": table.name, "minutes": round(minutes_cleaning)},
                room="occupancy_dashboard"
            )

def send_reservation_sms(reservation, mobile):
    doc = frappe.get_doc("Reservation", reservation)
    company_name = frappe.db.get_default('company') or "our restaurant"
    message = (
        f"Your reservation at {company_name} is confirmed. "
        f"Date: {doc.reservation_date}, Time: {doc.reservation_time}, "
        f"Table: {doc.assigned_table or 'TBD'}. See you soon!"
    )
    # Twilio/MSG91 SMS gateway integration would happen here
    frappe.logger().info(f"SMS to {mobile}: {message}")
