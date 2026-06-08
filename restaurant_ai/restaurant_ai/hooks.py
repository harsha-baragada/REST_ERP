app_name = "restaurant_ai"
app_title = "Restaurant AI"
app_publisher = "Your Company"
app_description = "AI-powered restaurant management"
app_version = "1.0.0"

after_install = "restaurant_ai.restaurant_ai.setup.after_install"

# DocType events
doc_events = {
    "Sales Invoice": {
        "on_submit": "restaurant_ai.restaurant_ai.api.loyalty.award_points_on_invoice",
    },
    "Stock Entry": {
        "after_insert": "restaurant_ai.restaurant_ai.api.ai_hooks.check_low_stock_trigger",
    },
    "Employee Checkin": {
        "after_insert": "restaurant_ai.restaurant_ai.api.ai_hooks.verify_hygiene_checkin",
    },
    "Purchase Receipt": {
        "on_submit": "restaurant_ai.restaurant_ai.api.inventory.on_grn_submit",
        "on_cancel": "restaurant_ai.restaurant_ai.api.inventory.on_grn_cancel",
    },
    "Purchase Order": {
        "on_submit": "restaurant_ai.restaurant_ai.api.procurement.on_po_submit",
    },
}

# Scheduled tasks
scheduler_events = {
    "daily": [
        "restaurant_ai.restaurant_ai.utils.analytics.run_daily_reconciliation",
        "restaurant_ai.restaurant_ai.api.ai_hooks.trigger_demand_forecast",
        "restaurant_ai.restaurant_ai.api.whatsapp_scheduler.send_birthday_offers",
        "restaurant_ai.restaurant_ai.api.procurement.run_auto_procurement",
    ],
    "hourly": [
        "restaurant_ai.restaurant_ai.utils.notifications.check_unattended_tables",
        "restaurant_ai.restaurant_ai.utils.notifications.check_cleaning_compliance",
        "restaurant_ai.restaurant_ai.api.whatsapp_scheduler.send_reservation_reminders",
        "restaurant_ai.restaurant_ai.api.whatsapp_scheduler.alert_low_stock",
    ],
    "cron": {
        "*/5 * * * *": [
            "restaurant_ai.restaurant_ai.api.delivery_integrations.sync_swiggy_orders",
            "restaurant_ai.restaurant_ai.api.delivery_integrations.sync_zomato_orders",
            "restaurant_ai.restaurant_ai.api.powerbi_push.push_all_branches",
        ]
    }
}

# Custom fields on existing ERPNext doctypes
fixtures = [
    {
        "doctype": "Custom Field",
        "filters": [["module", "=", "Restaurant AI"]],
    }
]
