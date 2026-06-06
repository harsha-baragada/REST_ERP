"""
WhatsApp Business API (Cloud API v19.0) integration.
Meta Business Manager → WhatsApp → Phone Numbers → API Setup
"""
import frappe
import requests

def get_config():
    settings = frappe.get_doc("Restaurant Settings")
    return {
        "PHONE_NUMBER_ID": settings.whatsapp_phone_number_id,
        "ACCESS_TOKEN": settings.whatsapp_access_token,
        "VERIFY_TOKEN": settings.whatsapp_verify_token,
    }

# ── Low-level sender ──────────────────────────────────────────────
def send_message(to: str, payload: dict):
    """
    to: phone number with country code, no '+', e.g. '919876543210'
    payload: WhatsApp message object
    """
    cfg = get_config()
    if not cfg["PHONE_NUMBER_ID"] or not cfg["ACCESS_TOKEN"]:
        frappe.log_error("WhatsApp credentials not configured", "WhatsApp Send")
        return {}
    url = f"https://graph.facebook.com/v19.0/{cfg['PHONE_NUMBER_ID']}/messages"
    headers = {
        "Authorization": f"Bearer {cfg['ACCESS_TOKEN']}",
        "Content-Type":  "application/json",
    }
    body = {"messaging_product": "whatsapp", "to": to, **payload}
    r = requests.post(url, headers=headers, json=body)
    if not r.ok:
        frappe.log_error(r.text, f"WhatsApp send failed → {to}")
    return r.json()

def send_text(to: str, text: str):
    return send_message(to, {"type": "text", "text": {"body": text, "preview_url": False}})

def send_template(to: str, template_name: str, language_code: str = "en", components: list = None):
    payload = {
        "type": "template",
        "template": {
            "name": template_name,
            "language": {"code": language_code},
        }
    }
    if components:
        payload["template"]["components"] = components
    return send_message(to, payload)

# ── Template message helpers ──────────────────────────────────────
# NOTE: All templates below must be pre-approved in Meta Business Manager
# before they can be sent. Template names must match exactly.

def send_reservation_confirmation(to: str, customer_name: str, date: str,
                                  time: str, guests: int, table: str):
    """Template: reservation_confirmation"""
    return send_template(to, "reservation_confirmation", components=[{
        "type": "body",
        "parameters": [
            {"type": "text", "text": customer_name},
            {"type": "text", "text": date},
            {"type": "text", "text": time},
            {"type": "text", "text": str(guests)},
            {"type": "text", "text": table},
        ]
    }])

def send_reservation_reminder(to: str, customer_name: str, time: str):
    """Template: reservation_reminder — sent 2 hours before"""
    return send_template(to, "reservation_reminder", components=[{
        "type": "body",
        "parameters": [
            {"type": "text", "text": customer_name},
            {"type": "text", "text": time},
        ]
    }])

def send_order_preparing(to: str, customer_name: str, order_id: str, eta_mins: int):
    """Template: order_preparing"""
    return send_template(to, "order_preparing", components=[{
        "type": "body",
        "parameters": [
            {"type": "text", "text": customer_name},
            {"type": "text", "text": order_id},
            {"type": "text", "text": str(eta_mins)},
        ]
    }])

def send_order_ready(to: str, customer_name: str, order_id: str):
    """Template: order_ready"""
    return send_template(to, "order_ready", components=[{
        "type": "body",
        "parameters": [
            {"type": "text", "text": customer_name},
            {"type": "text", "text": order_id},
        ]
    }])

def send_order_delivered(to: str, customer_name: str, order_id: str, feedback_url: str):
    """Template: order_delivered_with_feedback"""
    return send_template(to, "order_delivered_with_feedback", components=[{
        "type": "body",
        "parameters": [
            {"type": "text", "text": customer_name},
            {"type": "text", "text": order_id},
            {"type": "text", "text": feedback_url},
        ]
    }])

def send_birthday_offer(to: str, customer_name: str, offer_code: str, expiry: str):
    """Template: birthday_offer"""
    return send_template(to, "birthday_offer", components=[{
        "type": "body",
        "parameters": [
            {"type": "text", "text": customer_name},
            {"type": "text", "text": offer_code},
            {"type": "text", "text": expiry},
        ]
    }])

def send_low_stock_alert(to: str, manager_name: str, item: str, days_left: float):
    """Plain text alert to kitchen/store manager"""
    return send_text(to,
        f"⚠️ *Stock Alert* — {manager_name}\n"
        f"Item *{item}* has only *{days_left} days* of stock remaining.\n"
        f"Please raise a purchase order immediately.")

def send_manager_escalation(to: str, manager_name: str, customer_name: str,
                             rating: int, complaint: str, branch: str):
    """Plain text escalation for negative review"""
    return send_text(to,
        f"🔴 *Negative Review Escalation*\n"
        f"Branch: {branch}\n"
        f"Customer: {customer_name} | Rating: {'⭐' * rating}\n"
        f"Complaint: {complaint}\n"
        f"Please follow up immediately.")

# ── Webhook handler (incoming messages) ───────────────────────────
@frappe.whitelist(allow_guest=True)
def webhook():
    """
    Endpoint: /api/method/restaurant_ai.restaurant_ai.api.whatsapp.webhook
    Register this URL in Meta Business Manager → Webhook → Subscribe
    Verify token must match whatsapp_verify_token in Restaurant Settings
    """
    import json
    from frappe import request

    # Verification handshake
    if request.method == "GET":
        verify_token = frappe.db.get_single_value("Restaurant Settings", "whatsapp_verify_token")
        if (request.args.get("hub.mode") == "subscribe" and
                request.args.get("hub.verify_token") == verify_token):
            return request.args.get("hub.challenge")
        frappe.throw("Verification failed", frappe.AuthenticationError)

    # Incoming message
    data = json.loads(request.data)
    try:
        entry    = data["entry"][0]
        changes  = entry["changes"][0]["value"]
        messages = changes.get("messages", [])
        for msg in messages:
            from_number = msg["from"]
            msg_type    = msg["type"]
            if msg_type == "text":
                body = msg["text"]["body"].strip().lower()
                _handle_incoming_text(from_number, body)
    except Exception:
        frappe.log_error(frappe.get_traceback(), "WhatsApp Webhook Error")
    return "OK"

def _handle_incoming_text(from_number: str, body: str):
    """Simple keyword router for incoming customer messages."""
    if any(k in body for k in ["menu", "manu", "food"]):
        settings = frappe.get_single("Restaurant Settings")
        send_text(from_number,
            f"Here is our menu 🍽️\n{settings.menu_url or 'https://yoursite.com/menu'}")
    elif any(k in body for k in ["reserve", "book", "table"]):
        send_text(from_number,
            "To reserve a table, please visit:\n"
            "https://yoursite.com/reservation\n"
            "or call us directly. We look forward to hosting you! 🙏")
    elif any(k in body for k in ["order", "status"]):
        send_text(from_number,
            "Please share your Order ID and we'll check the status right away.")
    else:
        send_text(from_number,
            "Hello! 👋 How can we help you?\n"
            "Reply with:\n• *Menu* — View our menu\n"
            "• *Reserve* — Book a table\n• *Order* — Check order status")
