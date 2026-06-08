import frappe
from frappe.model.document import Document
from frappe.utils import now, time_diff_in_seconds

class KitchenTicket(Document):
    def before_insert(self):
        self.queued_at = now()
        if self.sales_order and not getattr(self, "items_html", None):
            so_items = frappe.get_all("Sales Order Item", filters={"parent": self.sales_order}, fields=["item_code", "item_name", "qty"])
            html_list = []
            for item in so_items:
                html_list.append(f"<li>{item.item_name or item.item_code} x {int(item.qty)}</li>")
            self.items_html = f"<ul>{''.join(html_list)}</ul>"

    def set_status(self, status):
        self.status = status
        if status == "Preparing":
            self.prep_started_at = now()
            self._notify_order_preparing()
        elif status == "Ready":
            self.ready_at = now()
            if self.prep_started_at:
                diff = time_diff_in_seconds(self.ready_at, self.prep_started_at)
                self.prep_time_minutes = round(diff / 60, 2)
            self._notify_order_ready()
        elif status == "Delivered":
            # Trigger kitchen outbound stock deduction
            frappe.enqueue(
                "restaurant_ai.restaurant_ai.api.inventory.deduct_kitchen_stock",
                kitchen_ticket=self.name,
                queue="short",
            )
        self.save(ignore_permissions=True)
        # Push real-time update to KDS screen
        frappe.publish_realtime(
            "kitchen_ticket_update",
            {
                "ticket": self.name,
                "status": self.status,
                "table": self.table,
                "station": self.station,
            },
            room=f"kds_{self.station or 'main'}"
        )

    def _notify_order_preparing(self):
        try:
            from restaurant_ai.restaurant_ai.api.whatsapp import send_order_preparing
            customer = frappe.db.get_value("Sales Order", self.sales_order, "customer")
            phone = frappe.db.get_value("Customer", customer, "mobile_no")
            customer_name = frappe.db.get_value("Customer", customer, "customer_name") or customer
            if phone:
                send_order_preparing(phone.replace("+", ""), customer_name, self.sales_order, 20)
        except Exception as e:
            frappe.log_error(f"WhatsApp Notify Preparing Error: {str(e)}", "WhatsApp Notification")

    def _notify_order_ready(self):
        try:
            from restaurant_ai.restaurant_ai.api.whatsapp import send_order_ready
            customer = frappe.db.get_value("Sales Order", self.sales_order, "customer")
            phone = frappe.db.get_value("Customer", customer, "mobile_no")
            customer_name = frappe.db.get_value("Customer", customer, "customer_name") or customer
            if phone:
                send_order_ready(phone.replace("+", ""), customer_name, self.sales_order)
        except Exception as e:
            frappe.log_error(f"WhatsApp Notify Ready Error: {str(e)}", "WhatsApp Notification")

    @staticmethod
    def get_list_query(query, filters=None, **kwargs):
        """
        Row-level filter for Kitchen Staff: restrict to their station.
        Branch Managers and Waiters are unaffected.
        """
        KT = frappe.qb.DocType("Kitchen Ticket")
        user_roles = frappe.get_roles(frappe.session.user)

        if "Kitchen Staff" in user_roles and "Branch Manager" not in user_roles:
            # Resolve station from Employee linked to this user
            station = frappe.db.get_value(
                "Employee",
                {"user_id": frappe.session.user},
                "custom_kitchen_station",
            )
            if station:
                query = query.where(KT.station == station)

        return query


@frappe.whitelist()
def update_ticket_status(ticket_name, status):
    doc = frappe.get_doc("Kitchen Ticket", ticket_name)
    doc.set_status(status)
    return {"success": True, "status": status}
