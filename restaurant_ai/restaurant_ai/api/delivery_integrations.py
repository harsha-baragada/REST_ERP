import frappe
import requests
import json

def sync_swiggy_orders():
    """Scheduled: poll Swiggy Partner API for new orders."""
    settings = frappe.get_doc("Restaurant Settings")
    swiggy_key = frappe.conf.get("swiggy_api_key")
    swiggy_secret = frappe.conf.get("swiggy_api_secret")
    swiggy_restaurant_id = frappe.conf.get("swiggy_restaurant_id")
    
    if not all([swiggy_key, swiggy_secret, swiggy_restaurant_id]):
        frappe.log_error("Swiggy API credentials not configured in site_config.json", "Swiggy Sync")
        return

    try:
        resp = requests.get(
            f"https://partner.swiggy.com/api/v1/orders/pending",
            headers={"Authorization": f"Bearer {swiggy_key}", "X-Restaurant-ID": swiggy_restaurant_id},
            timeout=15
        )
        orders = resp.json().get("orders", [])
        
        for order in orders:
            if frappe.db.exists("Sales Order", {"custom_swiggy_order_id": order.get("order_id")}):
                continue  # Already imported
            _create_delivery_order(order, source="Swiggy")
            
    except Exception as e:
        frappe.log_error(str(e), "Swiggy Sync Error")

def sync_zomato_orders():
    """Scheduled: poll Zomato Partner API for new orders."""
    zomato_key = frappe.conf.get("zomato_api_key")
    zomato_restaurant_id = frappe.conf.get("zomato_restaurant_id")
    
    if not all([zomato_key, zomato_restaurant_id]):
        frappe.log_error("Zomato API credentials not configured", "Zomato Sync")
        return

    try:
        resp = requests.get(
            f"https://partner-api.zomato.com/api/v3/orders",
            headers={"Authorization": f"Bearer {zomato_key}", "X-Restaurant-ID": zomato_restaurant_id},
            params={"status": "placed", "limit": 50},
            timeout=15
        )
        orders = resp.json().get("orders", [])
        for order in orders:
            if frappe.db.exists("Sales Order", {"custom_zomato_order_id": order.get("order_id")}):
                continue
            _create_delivery_order(order, source="Zomato")
            
    except Exception as e:
        frappe.log_error(str(e), "Zomato Sync Error")

def _create_delivery_order(order_data, source):
    """Create Sales Order + Kitchen Ticket from delivery platform order."""
    settings = frappe.get_doc("Restaurant Settings")
    customer = settings.default_walk_in_customer or "Walk-in Customer"
    
    # Map platform items to ERPNext item codes
    items = []
    for item in order_data.get("items", []):
        erpnext_code = frappe.db.get_value("Item", 
            {"item_name": item.get("name"), "disabled": 0}, "name")
        if not erpnext_code:
            frappe.log_error(f"Item not found: {item.get('name')}", f"{source} Item Mapping")
            continue
        items.append({
            "item_code": erpnext_code,
            "qty": item.get("quantity", 1),
            "rate": item.get("price", 0),
            "delivery_date": frappe.utils.today()
        })
    
    if not items:
        return
    
    so = frappe.get_doc({
        "doctype": "Sales Order",
        "customer": customer,
        "delivery_date": frappe.utils.today(),
        "custom_delivery_source": source,
        f"custom_{source.lower()}_order_id": order_data.get("order_id"),
        "items": items
    })
    so.insert(ignore_permissions=True)
    so.submit()
    
    kt = frappe.get_doc({
        "doctype": "Kitchen Ticket",
        "sales_order": so.name,
        "status": "Queued",
        "priority": "Normal",
        "delivery_source": source
    })
    kt.insert(ignore_permissions=True)
    
    frappe.publish_realtime("kitchen_ticket_update", {
        "source": source,
        "order_id": order_data.get("order_id")
    }, room="kds")
    
    frappe.db.commit()
    frappe.logger().info(f"Created {source} order: {so.name}")
