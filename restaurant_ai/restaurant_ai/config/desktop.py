from frappe import _

def get_data():
    return [
        {
            "module_name": "Restaurant AI",
            "color": "#FF6B35",
            "icon": "octicon octicon-home",
            "type": "module",
            "label": _("Restaurant"),
            "items": [
                {"type": "doctype", "name": "Table Master", "label": _("Tables")},
                {"type": "doctype", "name": "Reservation", "label": _("Reservations")},
                {"type": "doctype", "name": "Dining Session", "label": _("Dining Sessions")},
                {"type": "doctype", "name": "Kitchen Ticket", "label": _("Kitchen Tickets")},
                {"type": "doctype", "name": "Customer Wallet", "label": _("Customer Wallets")},
                {"type": "doctype", "name": "OCR Invoice", "label": _("OCR Invoices")},
                {"type": "doctype", "name": "Customer Feedback", "label": _("Feedback")},
                {"type": "page", "name": "kds-screen", "label": _("KDS Screen")},
                {"type": "page", "name": "occupancy-dashboard", "label": _("Occupancy Dashboard")},
            ]
        }
    ]
