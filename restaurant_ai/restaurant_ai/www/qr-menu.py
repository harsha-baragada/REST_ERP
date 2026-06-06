import frappe

def get_context(context):
    table = frappe.form_dict.get("table")
    if not table:
        frappe.throw("Invalid table link")
    table_doc = frappe.get_doc("Table Master", table)
    context.table = table
    context.table_number = table_doc.table_number
    context.section = table_doc.section
    context.no_cache = 1
