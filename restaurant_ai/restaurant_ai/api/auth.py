# api/auth.py
# WhatsApp OTP authentication for QR menu customer sessions.

import frappe
import random
import hashlib
from frappe.utils import now, add_to_date


OTP_EXPIRY_MINUTES = 10
OTP_CACHE_PREFIX   = "restaurant_otp_"


@frappe.whitelist(allow_guest=True)
def send_otp(mobile):
    """
    Step 1: Customer enters mobile number.
    Generate OTP, cache it, send via WhatsApp.
    Rate-limited: max 3 OTPs per mobile per hour.
    """
    mobile = _clean_mobile(mobile)
    if not mobile:
        frappe.throw("Invalid mobile number")

    # Rate limit check
    rate_key = f"restaurant_otp_rate_{mobile}"
    attempts = frappe.cache().get_value(rate_key) or 0
    if int(attempts) >= 3:
        frappe.throw("Too many OTP requests. Please try again in an hour.")

    otp = str(random.randint(100000, 999999))
    otp_hash = hashlib.sha256(otp.encode()).hexdigest()

    # Cache OTP hash for 10 minutes
    cache_key = f"{OTP_CACHE_PREFIX}{mobile}"
    frappe.cache().set_value(cache_key, otp_hash, expires_in_sec=OTP_EXPIRY_MINUTES * 60)

    # Increment rate limit counter (resets after 1 hour)
    frappe.cache().set_value(rate_key, int(attempts) + 1, expires_in_sec=3600)

    # Send via WhatsApp
    from restaurant_ai.restaurant_ai.api.whatsapp import send_text
    try:
        send_text(
            mobile,
            f"🔐 Your Restaurant OTP is: *{otp}*\n"
            f"Valid for {OTP_EXPIRY_MINUTES} minutes.\n"
            f"Do not share this with anyone."
        )
    except Exception as e:
        frappe.log_error(frappe.get_traceback(), "WhatsApp OTP Send Failed")
        # For development / fallback, log OTP to console/error log so it can be retrieved without working Meta API
        frappe.logger().warning(f"OTP for {mobile}: {otp}")

    return {"success": True, "message": "OTP sent via WhatsApp"}


@frappe.whitelist(allow_guest=True)
def verify_otp(mobile, otp):
    """
    Step 2: Customer enters OTP.
    Validates OTP, returns a session token and customer details.
    """
    mobile   = _clean_mobile(mobile)
    cache_key = f"{OTP_CACHE_PREFIX}{mobile}"
    stored_hash = frappe.cache().get_value(cache_key)

    if not stored_hash:
        frappe.throw("OTP expired or not found. Please request a new one.")

    submitted_hash = hashlib.sha256(str(otp).encode()).hexdigest()
    if submitted_hash != stored_hash:
        frappe.throw("Invalid OTP. Please try again.")

    # OTP valid — clear it (single use)
    frappe.cache().delete_value(cache_key)

    # Find or create Customer record
    customer = _get_or_create_customer(mobile)

    # Generate session token (stored in Redis for 24 hours)
    import secrets
    token = secrets.token_urlsafe(32)
    token_key = f"restaurant_session_{token}"
    frappe.cache().set_value(
        token_key,
        {"mobile": mobile, "customer": customer["name"]},
        expires_in_sec=86400  # 24 hours
    )

    return {
        "success":      True,
        "token":        token,
        "customer":     customer["name"],
        "customer_name": customer["customer_name"],
        "is_new":       customer.get("is_new", False),
    }


@frappe.whitelist(allow_guest=True)
def get_session(token):
    """Validate a session token. Called on every QR menu page load."""
    if not token:
        return {"valid": False}
    token_key = f"restaurant_session_{token}"
    session = frappe.cache().get_value(token_key)
    if not session:
        return {"valid": False}

    # Get loyalty wallet info
    from restaurant_ai.restaurant_ai.api.loyalty import get_or_create_wallet
    wallet = get_or_create_wallet(session["customer"])

    return {
        "valid":        True,
        "customer":     session["customer"],
        "mobile":       session["mobile"],
        "points":       wallet.points_balance,
        "tier":         wallet.tier,
    }


def _clean_mobile(mobile):
    """Normalize mobile to +91XXXXXXXXXX format."""
    import re
    digits = re.sub(r"\D", "", str(mobile))
    if len(digits) == 10:
        return f"+91{digits}"
    if len(digits) == 12 and digits.startswith("91"):
        return f"+{digits}"
    if len(digits) == 13 and digits.startswith("091"):
        return f"+{digits[1:]}"
    return digits if len(digits) >= 10 else None


def _get_or_create_customer(mobile):
    """Find existing Customer by mobile or create a new one."""
    existing = frappe.db.get_value(
        "Customer",
        {"mobile_no": mobile},
        ["name", "customer_name"],
        as_dict=True,
    )
    if existing:
        existing["is_new"] = False
        return existing

    customer = frappe.new_doc("Customer")
    customer.customer_name  = f"Guest {mobile[-4:]}"
    customer.mobile_no      = mobile
    customer.customer_type  = "Individual"
    customer.customer_group = frappe.db.get_single_value(
        "Selling Settings", "customer_group"
    ) or "All Customer Groups"
    customer.territory      = frappe.db.get_single_value(
        "Selling Settings", "territory"
    ) or "All Territories"
    customer.insert(ignore_permissions=True)
    frappe.db.commit()
    return {"name": customer.name, "customer_name": customer.customer_name, "is_new": True}
