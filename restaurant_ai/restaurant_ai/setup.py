import frappe

def after_install():
    add_custom_fields()

def add_custom_fields():
    custom_fields = [
        # Customer: loyalty fields
        {
            "dt": "Customer", 
            "fieldname": "loyalty_tier", 
            "fieldtype": "Data", 
            "label": "Loyalty Tier", 
            "read_only": 1, 
            "insert_after": "customer_name"
        },
        {
            "dt": "Customer", 
            "fieldname": "date_of_birth", 
            "fieldtype": "Date", 
            "label": "Date of Birth", 
            "insert_after": "loyalty_tier"
        },
        {
            "dt": "Customer", 
            "fieldname": "preferred_language", 
            "fieldtype": "Select", 
            "label": "Preferred Language", 
            "options": "English\nHindi\nTelugu", 
            "insert_after": "date_of_birth"
        },
        # Sales Invoice: table reference
        {
            "dt": "Sales Invoice", 
            "fieldname": "dining_table", 
            "fieldtype": "Link", 
            "label": "Table", 
            "options": "Table Master", 
            "insert_after": "customer"
        },
        {
            "dt": "Sales Invoice", 
            "fieldname": "dining_session", 
            "fieldtype": "Link", 
            "label": "Dining Session", 
            "options": "Dining Session", 
            "insert_after": "dining_table"
        },
        # Employee: station and table assignments for KDS/Waiter permissions
        {
            "dt": "Employee",
            "fieldname": "custom_kitchen_station",
            "fieldtype": "Select",
            "label": "Kitchen Station",
            "options": "\nGrill\nFryer\nSalad\nDessert\nBar\nMain Kitchen",
            "insert_after": "designation",
            "description": "Used to filter Kitchen Tickets shown to this employee",
        },
        {
            "dt": "Employee",
            "fieldname": "custom_assigned_tables",
            "fieldtype": "Small Text",
            "label": "Assigned Tables",
            "insert_after": "custom_kitchen_station",
            "description": "Comma-separated Table Master names. Reference for manual User Permission setup.",
        },
        # Sales Order: third-party delivery fields
        {
            "dt": "Sales Order",
            "fieldname": "custom_delivery_source",
            "fieldtype": "Select",
            "label": "Delivery Source",
            "options": "\nSwiggy\nZomato",
            "insert_after": "customer",
        },
        {
            "dt": "Sales Order",
            "fieldname": "custom_swiggy_order_id",
            "fieldtype": "Data",
            "label": "Swiggy Order ID",
            "insert_after": "custom_delivery_source",
        },
        {
            "dt": "Sales Order",
            "fieldname": "custom_zomato_order_id",
            "fieldtype": "Data",
            "label": "Zomato Order ID",
            "insert_after": "custom_swiggy_order_id",
        },
        # Reservation: WhatsApp reminder sent
        {
            "dt": "Reservation",
            "fieldname": "reminder_sent",
            "fieldtype": "Check",
            "label": "WhatsApp Reminder Sent",
            "default": 0,
        },
        # Kitchen Ticket: custom_stock_entry link
        {
            "dt": "Kitchen Ticket",
            "fieldname": "custom_stock_entry",
            "fieldtype": "Link",
            "label": "Stock Entry",
            "options": "Stock Entry",
            "read_only": 1,
        },
        # Purchase Order: custom_auto_generated check
        {
            "dt": "Purchase Order",
            "fieldname": "custom_auto_generated",
            "fieldtype": "Check",
            "label": "Auto Generated",
            "default": 0,
        },
        # Material Request: custom_source data
        {
            "dt": "Material Request",
            "fieldname": "custom_source",
            "fieldtype": "Data",
            "label": "Custom Source",
        },
        # Stock Entry: custom_kitchen_ticket link
        {
            "dt": "Stock Entry",
            "fieldname": "custom_kitchen_ticket",
            "fieldtype": "Link",
            "label": "Kitchen Ticket",
            "options": "Kitchen Ticket",
            "read_only": 1,
        },
    ]
    for cf in custom_fields:
        if not frappe.db.exists("Custom Field", {"dt": cf["dt"], "fieldname": cf["fieldname"]}):
            frappe.get_doc({
                "doctype": "Custom Field", 
                **cf, 
                "module": "Restaurant AI"
            }).insert(ignore_permissions=True)
    
    frappe.db.commit()
