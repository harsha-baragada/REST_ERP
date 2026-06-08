# api/projector.py
# Data endpoint for the projector display page.

import frappe
from frappe.utils import today, flt


@frappe.whitelist(allow_guest=True)
def get_display_data():
    """
    Returns all data needed by the projector display.
    Called every 60 seconds by the projector browser.
    """
    return {
        "leaderboard":       _get_game_leaderboard(),
        "promotions":        _get_active_promotions(),
        "birthdays":         _get_todays_birthdays(),
        "loyalty_highlight": _get_loyalty_highlight(),
        "top_items":         _get_top_items_today(),
    }


def _get_game_leaderboard():
    """Top 5 game scores today."""
    return frappe.db.sql("""
        SELECT gs.customer, c.customer_name,
               SUM(gs.score) as total_score
        FROM `tabGame Session` gs
        JOIN `tabCustomer` c ON c.name = gs.customer
        WHERE DATE(gs.started_at) = CURDATE()
          AND gs.status = 'Completed'
        GROUP BY gs.customer, c.customer_name
        ORDER BY total_score DESC
        LIMIT 5
    """, as_dict=True)


def _get_active_promotions():
    """Active coupon codes / promotions."""
    return frappe.get_list(
        "Coupon Code",
        filters={
            "valid_from":  ["<=", today()],
            "valid_upto":  [">=", today()],
            "disabled":    0,
        },
        fields=["coupon_name", "description", "discount_percentage"],
        limit=3,
    )


def _get_todays_birthdays():
    """Customers with birthday today."""
    # We query custom_date_of_birth because custom fields on standard DocTypes are prefixed with custom_
    return frappe.db.sql("""
        SELECT customer_name
        FROM `tabCustomer`
        WHERE DAY(custom_date_of_birth)   = DAY(CURDATE())
          AND MONTH(custom_date_of_birth) = MONTH(CURDATE())
          AND custom_date_of_birth IS NOT NULL
        LIMIT 5
    """, as_dict=True)


def _get_loyalty_highlight():
    """Most active loyalty customer today."""
    result = frappe.db.sql("""
        SELECT c.customer_name, cw.points_balance as points, cw.tier
        FROM `tabCustomer Wallet` cw
        JOIN `tabCustomer` c ON c.name = cw.customer
        ORDER BY cw.points_balance DESC
        LIMIT 1
    """, as_dict=True)
    return result[0] if result else None


def _get_top_items_today():
    """Top selling items today."""
    return frappe.db.sql("""
        SELECT sii.item_name, SUM(sii.qty) as qty_sold
        FROM `tabSales Invoice Item` sii
        JOIN `tabSales Invoice` si ON si.name = sii.parent
        WHERE si.docstatus = 1
          AND DATE(si.posting_date) = CURDATE()
        GROUP BY sii.item_name
        ORDER BY qty_sold DESC
        LIMIT 8
    """, as_dict=True)
