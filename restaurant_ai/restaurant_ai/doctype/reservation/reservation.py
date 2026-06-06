import frappe
from frappe.model.document import Document

class Reservation(Document):
    def on_submit(self):
        self.status = "Confirmed"
        self.db_set("status", "Confirmed")
        self.send_confirmation_notification()
        self.auto_assign_table()

    def auto_assign_table(self):
        if self.assigned_table:
            return
        filters = {"status": "Available", "capacity": [">=", self.guest_count]}
        if self.preferred_section:
            filters["section"] = self.preferred_section
        table = frappe.db.get_value("Table Master", filters, "name")
        if table:
            self.assigned_table = table
            frappe.get_doc("Table Master", table).set_status("Reserved")
            self.db_set("assigned_table", table)

    def send_confirmation_notification(self):
        customer_mobile = frappe.db.get_value("Customer", self.customer, "mobile_no")
        if customer_mobile and not self.notification_sent:
            frappe.enqueue(
                "restaurant_ai.restaurant_ai.utils.notifications.send_reservation_sms",
                reservation=self.name,
                mobile=customer_mobile,
                queue="short"
            )
            self.notification_sent = 1
            self.db_set("notification_sent", 1)
