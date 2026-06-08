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
    """
    Daily scheduler job.
    1. Fetches 7-day item-level sales forecast from FastAPI AI service.
    2. Compares predicted consumption to current stock in Bin.
    3. Creates Material Requests for items predicted to run short.
    4. Sends WhatsApp summary to Branch Manager.
    """
    import requests
    from frappe.utils import flt

    settings = frappe.db.get_singles_dict("Restaurant Settings")
    ai_url   = settings.get("ai_service_url")
    token    = settings.get("ai_service_token")

    if not ai_url:
        frappe.log_error("AI service URL not configured in Restaurant Settings", "Demand Forecast")
        return

    companies = [c.name for c in frappe.get_list("Company", fields=["name"])]

    for company in companies:
        try:
            resp = requests.post(
                f"{ai_url}/forecast-demand",
                json={"branch": company, "days_ahead": 7},
                headers={"Authorization": f"Bearer {token}"} if token else {},
                timeout=30,
            )
            resp.raise_for_status()
            forecasts = resp.json()  # list of {item_code, ds, yhat}

            # Group forecasts by item_code, sum predicted qty over 7 days
            item_demand = {}
            for row in forecasts:
                ic = row.get("item_code")
                if ic:
                    item_demand[ic] = item_demand.get(ic, 0) + flt(row.get("yhat", 0))

            _create_material_requests_from_forecast(item_demand, company)

        except Exception:
            frappe.log_error(frappe.get_traceback(), f"Demand Forecast Failed: {company}")


def _create_material_requests_from_forecast(item_demand, company):
    """
    For each item in the forecast, check current stock.
    If projected stock < predicted demand, create a Material Request.
    """
    from restaurant_ai.restaurant_ai.api.inventory import _get_branch_manager_mobile
    from restaurant_ai.restaurant_ai.api.whatsapp import send_text
    from frappe.utils import flt

    mr_items = []

    for item_code, predicted_qty in item_demand.items():
        warehouse = frappe.db.get_value(
            "Bin",
            {"item_code": item_code},
            "warehouse",
            order_by="actual_qty desc",
        )
        if not warehouse:
            continue

        actual_qty = flt(frappe.db.get_value(
            "Bin",
            {"item_code": item_code, "warehouse": warehouse},
            "actual_qty",
        ))

        if actual_qty < predicted_qty:
            shortfall = predicted_qty - actual_qty
            mr_items.append({
                "item_code": item_code,
                "qty":       round(shortfall * 1.2, 3),  # 20% buffer
                "warehouse": warehouse,
                "item_name": frappe.db.get_value("Item", item_code, "item_name"),
            })

    if not mr_items:
        return

    # Create one Material Request per company
    mr = frappe.new_doc("Material Request")
    mr.material_request_type = "Purchase"
    mr.company               = company
    mr.transaction_date      = frappe.utils.nowdate()
    mr.schedule_date         = frappe.utils.add_days(frappe.utils.nowdate(), 2)
    mr.custom_source         = "AI Forecast"

    for item in mr_items:
        mr.append("items", {
            "item_code":     item["item_code"],
            "item_name":     item["item_name"],
            "qty":           item["qty"],
            "warehouse":     item["warehouse"],
            "schedule_date": frappe.utils.add_days(frappe.utils.nowdate(), 2),
        })

    mr.insert(ignore_permissions=True)
    frappe.db.commit()

    # WhatsApp summary
    mobile = _get_branch_manager_mobile(company)
    if mobile:
        lines = "\n".join(f"  • {i['item_name']}: need {i['qty']}" for i in mr_items[:5])
        more  = f"\n  ...+{len(mr_items)-5} more" if len(mr_items) > 5 else ""
        send_text(
            mobile,
            f"🤖 *AI Forecast Alert*\n"
            f"7-day demand prediction shows {len(mr_items)} items may run short.\n"
            f"{lines}{more}\n\n"
            f"Material Request {mr.name} created for review."
        )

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
