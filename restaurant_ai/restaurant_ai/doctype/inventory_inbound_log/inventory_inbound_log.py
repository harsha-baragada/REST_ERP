import frappe
from frappe.model.document import Document

class InventoryInboundLog(Document):
    def before_save(self):
        if self.qty and self.rate:
            self.total_value = self.qty * self.rate
