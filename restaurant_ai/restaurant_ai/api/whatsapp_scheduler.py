"""
Scheduled WhatsApp jobs — hooked into ERPNext scheduler.
"""
import frappe
from datetime import datetime, timedelta
from restaurant_ai.restaurant_ai.api.whatsapp import (
    send_reservation_reminder, send_birthday_offer, send_low_stock_alert
)

def send_reservation_reminders():
    """Run every hour. Remind customers 2 hours before reservation."""
    target_time = datetime.now() + timedelta(hours=2)
    window_start = target_time.replace(minute=0, second=0)
    window_end   = target_time.replace(minute=59, second=59)
    
    # Query reservations
    reservations = frappe.get_all("Reservation", filters={
        "status":           "Confirmed",
        "reservation_time": ["between", [window_start, window_end]],
        "reminder_sent":    0,
    }, fields=["name", "customer_name", "mobile_no", "reservation_time"])

    for r in reservations:
        if r.mobile_no:
            send_reservation_reminder(
                r.mobile_no.replace("+", ""),
                r.customer_name,
                r.reservation_time.strftime("%I:%M %p")
            )
            frappe.db.set_value("Reservation", r.name, "reminder_sent", 1)
    frappe.db.commit()

def send_birthday_offers():
    """Run daily at 9 AM. Send birthday offers to customers."""
    today = datetime.today()
    # In ERPNext, Customer date_of_birth is a standard Date field or custom fields DOB.
    # Let's search using the month and day of DOB.
    customers = frappe.get_all("Customer", filters={
        "date_of_birth": ["like", f"%-{today.month:02d}-{today.day:02d}"]
    }, fields=["name", "customer_name", "mobile_no"])

    for c in customers:
        if c.mobile_no:
            offer_code = f"BDAY{c.name[:4].upper()}{today.year}"
            send_birthday_offer(
                c.mobile_no.replace("+", ""),
                c.customer_name,
                offer_code,
                expiry=(today + timedelta(days=7)).strftime("%d %b %Y")
            )

def alert_low_stock():
    """Run every 30 minutes. Alert kitchen managers about critical stock."""
    settings = frappe.get_single("Restaurant Settings")
    manager_phone = (settings.kitchen_manager_phone or "").replace("+", "")
    if not manager_phone:
        return

    items = frappe.db.sql("""
        SELECT i.item_name, b.actual_qty,
               ROUND(b.actual_qty / GREATEST(COALESCE(daily_avg.avg_use, 1), 0.1), 1) AS days_left
        FROM `tabBin` b
        JOIN `tabItem` i ON i.name = b.item_code
        LEFT JOIN (
            SELECT item_code, AVG(ABS(actual_qty_after_transaction - actual_qty_before_transaction)) AS avg_use
            FROM `tabStock Ledger Entry`
            WHERE posting_date >= DATE_SUB(CURDATE(), INTERVAL 7 DAY)
            GROUP BY item_code
        ) daily_avg ON daily_avg.item_code = b.item_code
        WHERE b.actual_qty <= b.reorder_level
          AND b.actual_qty > 0
        ORDER BY days_left ASC
        LIMIT 5
    """, as_dict=True)

    for item in items:
        send_low_stock_alert(manager_phone, "Kitchen Manager", item.item_name, item.days_left)
