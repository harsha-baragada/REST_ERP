import frappe
from frappe.model.document import Document
from frappe.utils import time_diff_in_seconds

class DiningSession(Document):
    def before_save(self):
        if self.check_in and self.check_out:
            diff = time_diff_in_seconds(self.check_out, self.check_in)
            self.dining_duration_minutes = round(diff / 60, 2)

    def on_submit(self):
        if self.table:
            frappe.get_doc("Table Master", self.table).set_status("Cleaning")

    @staticmethod
    def get_occupancy_rate(branch=None, date=None):
        filters = {}
        if branch:
            filters["branch"] = branch
        if date:
            filters["check_in"] = [">=", date]
        total_tables = frappe.db.count("Table Master", filters={"branch": branch} if branch else {})
        
        # Use check_out is not set to represent active/open dining sessions
        session_filters = {"check_out": ("is", "not set")}
        if branch:
            session_filters["branch"] = branch
        occupied = frappe.db.count("Dining Session", filters=session_filters)
        
        if total_tables == 0:
            return 0
        return round((occupied / total_tables) * 100, 2)

    @staticmethod
    def get_table_turnover(branch=None, date=None):
        filters = {"docstatus": 1}
        if branch:
            filters["branch"] = branch
        if date:
            filters["check_in"] = [">=", date]
        sessions = frappe.db.count("Dining Session", filters=filters)
        total_tables = frappe.db.count("Table Master", filters={"branch": branch} if branch else {})
        if total_tables == 0:
            return 0
        return round(sessions / total_tables, 2)
