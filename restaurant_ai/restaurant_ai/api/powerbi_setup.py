import frappe
from restaurant_ai.restaurant_ai.api.powerbi_push import get_access_token, create_streaming_dataset

@frappe.whitelist()
def setup_powerbi():
    """Call once from browser console: frappe.call('restaurant_ai.restaurant_ai.api.powerbi_setup.setup_powerbi')"""
    token = get_access_token()
    create_streaming_dataset(token)
    return {"status": "Dataset created. Check Restaurant Settings for dataset ID."}
