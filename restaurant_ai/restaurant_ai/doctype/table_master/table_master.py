import frappe
from frappe.model.document import Document

class TableMaster(Document):
    def before_save(self):
        self.last_status_change = frappe.utils.now()
        if not self.qr_code_url:
            self.qr_code_url = self.generate_qr_url()

    def generate_qr_url(self):
        base = frappe.utils.get_url()
        return f"{base}/qr-menu?table={self.name}"

    def set_status(self, status):
        self.status = status
        self.save(ignore_permissions=True)
        frappe.publish_realtime(
            "table_status_update",
            {"table": self.name, "status": status},
            room="occupancy_dashboard"
        )
