# api/inventory.py
# Hooks into Purchase Receipt (GRN) submit and cancel events.
# Adds restaurant-specific inbound stock logging and notifications.
# Also handles direct kitchen outbound stock deduction from BOM when Kitchen Ticket is Delivered.

import frappe
from frappe.utils import nowdate, flt


# ── Doc event hook (wire in hooks.py doc_events) ────────────────────────────
# "Purchase Receipt": {
#     "on_submit": "restaurant_ai.restaurant_ai.api.inventory.on_grn_submit",
#     "on_cancel": "restaurant_ai.restaurant_ai.api.inventory.on_grn_cancel",
# }

def on_grn_submit(doc, method):
    """
    Fires when a Purchase Receipt is submitted.
    1. Creates an Inventory Inbound Log entry for each item.
    2. Checks if any item was critically low before this GRN.
    3. Sends WhatsApp notification to Branch Manager.
    4. Links back to OCR Invoice if one triggered this GRN.
    """
    branch = doc.company
    critical_items_restocked = []

    for item in doc.items:
        # Log inbound movement
        _create_inbound_log(
            item_code=item.item_code,
            item_name=item.item_name,
            qty=item.qty,
            uom=item.uom,
            rate=item.rate,
            warehouse=item.warehouse,
            supplier=doc.supplier,
            purchase_receipt=doc.name,
            branch=branch,
            batch_no=item.batch_no or "",
            expiry_date=item.expiry_date if hasattr(item, "expiry_date") else None,
        )

        # Check if this item was previously below threshold
        was_critical = _was_stock_critical(item.item_code, item.warehouse)
        if was_critical:
            critical_items_restocked.append(item.item_name)

    # Links back to OCR Invoice if one triggered this GRN
    ocr_invoice = frappe.db.get_value("OCR Invoice", {"matched_purchase_receipt": doc.name}, "name")
    if not ocr_invoice and doc.items and hasattr(doc.items[0], "purchase_order") and doc.items[0].purchase_order:
        po = doc.items[0].purchase_order
        ocr_invoice = frappe.db.get_value("OCR Invoice", {"matched_purchase_order": po, "matched_purchase_receipt": ["is", "not set"]}, "name")
        if ocr_invoice:
            frappe.db.set_value("OCR Invoice", ocr_invoice, "matched_purchase_receipt", doc.name)

    # Notify Branch Manager via WhatsApp
    frappe.enqueue(
        "restaurant_ai.restaurant_ai.api.inventory._notify_grn_received",
        purchase_receipt=doc.name,
        supplier=doc.supplier,
        item_count=len(doc.items),
        total_value=doc.grand_total,
        branch=branch,
        critical_restocked=critical_items_restocked,
        queue="short",
    )


def on_grn_cancel(doc, method):
    """Mark all Inventory Inbound Log entries for this GRN as cancelled."""
    frappe.db.set_value(
        "Inventory Inbound Log",
        {"purchase_receipt": doc.name},
        "status",
        "Cancelled",
    )
    frappe.db.commit()


def _create_inbound_log(
    item_code, item_name, qty, uom, rate, warehouse,
    supplier, purchase_receipt, branch, batch_no="", expiry_date=None
):
    log = frappe.new_doc("Inventory Inbound Log")
    log.item_code         = item_code
    log.item_name         = item_name
    log.qty               = qty
    log.uom               = uom
    log.rate              = rate
    log.total_value       = flt(qty) * flt(rate)
    log.warehouse         = warehouse
    log.supplier          = supplier
    log.purchase_receipt  = purchase_receipt
    log.branch            = branch
    log.batch_no          = batch_no
    log.expiry_date       = expiry_date
    log.inbound_date      = nowdate()
    log.status            = "Received"
    log.insert(ignore_permissions=True)


def _was_stock_critical(item_code, warehouse):
    """Return True if stock was below reorder level before this GRN."""
    bin_doc = frappe.db.get_value(
        "Bin",
        {"item_code": item_code, "warehouse": warehouse},
        ["actual_qty", "reorder_level"],
        as_dict=True,
    )
    if not bin_doc:
        return False
    return flt(bin_doc.actual_qty) < flt(bin_doc.reorder_level or 0)


def _notify_grn_received(
    purchase_receipt, supplier, item_count, total_value, branch,
    critical_restocked
):
    """Send WhatsApp alert to Branch Manager when GRN is submitted."""
    from restaurant_ai.restaurant_ai.api.whatsapp import send_text

    manager_mobile = _get_branch_manager_mobile(branch)
    if not manager_mobile:
        return

    msg = (
        f"📦 *Stock Received*\n"
        f"Supplier: {supplier}\n"
        f"Items: {item_count} | Value: ₹{total_value:,.2f}\n"
        f"GRN: {purchase_receipt}\n"
    )
    if critical_restocked:
        msg += f"✅ Critical items restocked: {', '.join(critical_restocked)}"

    send_text(manager_mobile, msg)


def _get_branch_manager_mobile(branch):
    """Find mobile number of the user with Branch Manager role for this branch."""
    users = frappe.db.sql("""
        SELECT u.mobile_no FROM `tabUser` u
        JOIN `tabUserRole` ur ON ur.parent = u.name
        WHERE ur.role = 'Branch Manager'
        AND u.enabled = 1
        AND u.mobile_no IS NOT NULL
        LIMIT 1
    """, as_dict=True)
    return users[0].mobile_no if users else None


@frappe.whitelist()
def get_inbound_summary(branch=None, from_date=None, to_date=None):
    """
    Return inbound stock summary for the inventory dashboard.
    Called by the inventory_dashboard page JS.
    """
    filters = {"status": "Received"}
    if branch:
        filters["branch"] = branch
    if from_date:
        filters["inbound_date"] = [">=", from_date]
    if to_date:
        filters["inbound_date"] = ["<=", to_date]

    logs = frappe.get_list(
        "Inventory Inbound Log",
        filters=filters,
        fields=[
            "item_name", "qty", "uom", "total_value",
            "supplier", "inbound_date", "batch_no",
            "expiry_date", "warehouse", "status",
        ],
        order_by="inbound_date desc",
        limit=200,
    )
    return logs


# ── Kitchen Outbound Stock Deduction ────────────────────────────────────────

def deduct_kitchen_stock(kitchen_ticket):
    """
    Called when Kitchen Ticket status → Delivered.
    Fetches the Sales Order linked to this ticket, gets each ordered item's
    BOM, and creates a Stock Entry (Material Issue) to deduct raw materials
    from the kitchen warehouse.
    """
    ticket = frappe.get_doc("Kitchen Ticket", kitchen_ticket)
    if not ticket.sales_order:
        frappe.log_error(
            f"Kitchen Ticket {kitchen_ticket} has no Sales Order — cannot deduct stock",
            "Kitchen Outbound"
        )
        return

    so = frappe.get_doc("Sales Order", ticket.sales_order)
    kitchen_warehouse = _get_kitchen_warehouse(ticket.branch or so.company)

    stock_entry = frappe.new_doc("Stock Entry")
    stock_entry.stock_entry_type = "Material Issue"
    stock_entry.company          = so.company
    stock_entry.from_warehouse   = kitchen_warehouse
    stock_entry.remarks          = f"Kitchen outbound: Ticket {kitchen_ticket} / Order {so.name}"
    stock_entry.custom_kitchen_ticket = kitchen_ticket

    bom_items_added = False

    for so_item in so.items:
        # Get the default BOM for this finished item
        bom_name = frappe.db.get_value(
            "BOM",
            {"item": so_item.item_code, "is_default": 1, "is_active": 1},
            "name"
        )
        if not bom_name:
            # No BOM — deduct the finished item directly
            stock_entry.append("items", {
                "item_code":      so_item.item_code,
                "qty":            so_item.qty,
                "s_warehouse":    kitchen_warehouse,
                "basic_rate":     so_item.rate,
            })
            bom_items_added = True
            continue

        bom = frappe.get_doc("BOM", bom_name)
        qty_multiplier = so_item.qty  # scale BOM quantities by ordered qty

        for bom_item in bom.items:
            stock_entry.append("items", {
                "item_code":   bom_item.item_code,
                "qty":         flt(bom_item.qty) * qty_multiplier,
                "uom":         bom_item.uom,
                "s_warehouse": kitchen_warehouse,
                "basic_rate":  bom_item.rate,
            })
            bom_items_added = True

    if not bom_items_added:
        return

    try:
        stock_entry.insert(ignore_permissions=True)
        stock_entry.submit()

        # Log outbound
        _create_outbound_log(ticket, so, stock_entry.name)

        # Update ticket reference
        ticket.db_set("custom_stock_entry", stock_entry.name)

    except Exception as e:
        frappe.log_error(frappe.get_traceback(), f"Kitchen Outbound Failed: {kitchen_ticket}")


def _create_outbound_log(ticket, so, stock_entry_name):
    """Create a readable Inventory Outbound Log record."""
    log = frappe.new_doc("Inventory Outbound Log")
    log.kitchen_ticket  = ticket.name
    log.sales_order     = so.name
    log.table           = ticket.table
    log.stock_entry     = stock_entry_name
    log.branch          = so.company
    log.outbound_date   = frappe.utils.nowdate()
    log.status          = "Deducted"
    log.insert(ignore_permissions=True)


def _get_kitchen_warehouse(company):
    """Return kitchen warehouse for a branch. Falls back to default warehouse."""
    settings = frappe.db.get_singles_dict("Restaurant Settings")
    kitchen_wh = settings.get("kitchen_warehouse")
    if kitchen_wh:
        return kitchen_wh
    return frappe.db.get_value(
        "Warehouse",
        {"company": company, "warehouse_name": ["like", "%Kitchen%"]},
        "name"
    ) or frappe.db.get_single_value("Stock Settings", "default_warehouse")
