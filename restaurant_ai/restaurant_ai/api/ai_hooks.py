import frappe
import requests
import json

def get_ai_service_settings():
    site_config = frappe.get_conf()
    url = site_config.get("ai_service_url") or "http://localhost:8080"
    token = site_config.get("ai_service_token")
    return url, token

def check_low_stock_trigger(doc, method):
    """Triggered on Stock Entry after_insert. Inspect items and check reorder levels."""
    frappe.logger().info("Checking low stock triggers on Stock Entry")
    for item in doc.items:
        qty = frappe.db.get_value("Bin", {"item_code": item.item_code, "warehouse": item.t_warehouse or item.s_warehouse}, "actual_qty")
        reorder_level = frappe.db.get_value("Item Reorder", {"parent": item.item_code}, "warehouse_reorder_level")
        if reorder_level and qty <= reorder_level:
            frappe.logger().warning(f"Item {item.item_code} is below reorder level. Qty: {qty}, Reorder Level: {reorder_level}")

def verify_hygiene_checkin(doc, method):
    """Triggered on Employee Checkin after_insert. Hook to check hygiene compliance."""
    frappe.logger().info(f"Verifying hygiene for Employee Checkin: {doc.employee}")

def trigger_demand_forecast():
    """Daily job. Calls the FastAPI demand forecasting service."""
    url, token = get_ai_service_settings()
    companies = frappe.get_all("Company", fields=["name"])
    for company in companies:
        payload = {
            "branch": company.name,
            "days_ahead": 7
        }
        headers = {}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        try:
            res = requests.post(f"{url}/forecast-demand", json=payload, headers=headers, timeout=30)
            if res.status_code == 200:
                forecast_data = res.json()
                frappe.logger().info(f"Demand forecast generated for {company.name}: {len(forecast_data)} records")
            else:
                frappe.log_error(f"AI Service demand forecast failed: {res.text}", "Demand Forecast Failed")
        except Exception as e:
            frappe.log_error(frappe.get_traceback(), "Demand Forecast Connection Error")

def analyze_feedback_sentiment(feedback_name):
    """Triggered via queue. Calls FastAPI sentiment analysis service."""
    url, token = get_ai_service_settings()
    doc = frappe.get_doc("Customer Feedback", feedback_name)
    if not doc.review_text:
        return

    payload = {
        "feedback_name": feedback_name,
        "review_text": doc.review_text
    }
    headers = {}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    
    try:
        res = requests.post(f"{url}/analyze-sentiment", json=payload, headers=headers, timeout=30)
        if res.status_code == 200:
            result = res.json()
            if isinstance(result, str):
                result = json.loads(result)
            
            doc.db_set("sentiment_score", result.get("sentiment_score"))
            doc.db_set("root_cause", result.get("root_cause"))
            doc.db_set("summary", result.get("summary"))
        else:
            frappe.log_error(f"AI Service sentiment analysis failed: {res.text}", "Sentiment Analysis Failed")
    except Exception as e:
        frappe.log_error(frappe.get_traceback(), "Sentiment Analysis Connection Error")
