import frappe

@frappe.whitelist(allow_guest=True)
def get_menu_items():
    """Return published menu items with pricing."""
    items = frappe.get_list(
        "Item",
        filters={"disabled": 0, "is_sales_item": 1},
        fields=["name", "item_name", "item_group", "description", "image", "standard_rate"],
        order_by="item_group, item_name",
        limit=200
    )
    return items

@frappe.whitelist(allow_guest=True)
def place_table_order(table, items, customer=None, session_token=None):
    """Create Sales Order from QR menu, trigger Kitchen Ticket."""
    import json
    if isinstance(items, str):
        items = json.loads(items)
    
    table_doc = frappe.get_doc("Table Master", table)
    if table_doc.status not in ("Available", "Occupied"):
        frappe.throw(f"Table {table} is not available for ordering.")

    # Resolve customer from session token if provided
    if not customer:
        token = frappe.local.request.headers.get("X-RA-Session") or session_token
        if token:
            session_data = frappe.cache().get_value(f"restaurant_session_{token}")
            if session_data:
                customer = session_data.get("customer")

    # Get or create active Dining Session
    sessions = frappe.get_list("Dining Session", 
        filters={"table": table, "docstatus": 1, "check_out": ["is", "not set"]},
        fields=["name"])
    
    if not sessions:
        # Create a walk-in session
        session = frappe.get_doc({
            "doctype": "Dining Session",
            "table": table,
            "check_in": frappe.utils.now(),
            "guest_count": 1
        })
        session.insert(ignore_permissions=True)
        session.submit()
        session_name = session.name
    else:
        session_name = sessions[0].name

    # Build Sales Order
    default_cust = frappe.db.get_single_value("Restaurant Settings", "default_walk_in_customer")
    customer = customer or default_cust or "Walk-in Customer"
    
    so = frappe.get_doc({
        "doctype": "Sales Order",
        "customer": customer,
        "delivery_date": frappe.utils.today(),
        "dining_table": table,
        "dining_session": session_name,
        "items": [
            {
                "item_code": i["item_code"],
                "qty": i["qty"],
                "rate": i["rate"],
                "delivery_date": frappe.utils.today()
            } for i in items
        ]
    })
    so.insert(ignore_permissions=True)
    so.submit()

    # Create Kitchen Ticket
    kt = frappe.get_doc({
        "doctype": "Kitchen Ticket",
        "sales_order": so.name,
        "table": table,
        "dining_session": session_name,
        "status": "Queued",
        "priority": "Normal"
    })
    kt.insert(ignore_permissions=True)

    # Update table status
    table_doc.set_status("Occupied")

    frappe.publish_realtime("kitchen_ticket_update", {"table": table}, room="kds")

    return {"success": True, "order_id": so.name, "session": session_name}

@frappe.whitelist(allow_guest=True)
def record_game_result(session=None, customer=None, score=0, points=0, game_type="", table=None, coins_earned=0, session_token=None):
    # Resolve customer and session from session_token if provided
    if session_token:
        sess_data = frappe.cache().get_value(f"restaurant_session_{session_token}")
        if sess_data:
            customer = sess_data.get("customer")
            
    if coins_earned:
        points = coins_earned
        
    # Resolve dining session from table if session not provided
    if not session and table:
        sessions = frappe.get_list("Dining Session", 
            filters={"table": table, "docstatus": 1, "check_out": ["is", "not set"]},
            fields=["name"])
        if sessions:
            session = sessions[0].name

    gs = frappe.get_doc({
        "doctype": "Game Session",
        "customer": customer or "Walk-in Customer",
        "dining_session": session,
        "game_type": game_type,
        "score": int(score),
        "points_awarded": int(points),
        "status": "Completed",
        "started_at": frappe.utils.now(),
        "completed_at": frappe.utils.now()
    })
    gs.insert(ignore_permissions=True)
    
    # Credit wallet
    wallet_name = frappe.db.get_value("Customer Wallet", {"customer": customer}, "name")
    if wallet_name and int(points) > 0:
        wallet = frappe.get_doc("Customer Wallet", wallet_name)
        wallet.append("transactions", {
            "transaction_date": frappe.utils.now(),
            "transaction_type": "Earn",
            "points": int(points),
            "notes": f"Game reward: {game_type}"
        })
        wallet.points_balance += int(points)
        wallet.save(ignore_permissions=True)
    return {"success": True}

@frappe.whitelist(allow_guest=True)
def submit_feedback(session, customer, table, rating, comments=""):
    fb = frappe.get_doc({
        "doctype": "Customer Feedback",
        "dining_session": session,
        "customer": customer,
        "table": table,
        "rating": int(rating),
        "review_text": comments
    })
    fb.insert(ignore_permissions=True)
    google_url = frappe.db.get_single_value("Restaurant Settings", "google_review_url")
    return {"success": True, "google_review_url": google_url if int(rating) >= 4 else None}
