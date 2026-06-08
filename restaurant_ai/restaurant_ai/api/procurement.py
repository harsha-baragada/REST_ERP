# api/procurement.py
# Automated vendor Purchase Order generation from reorder rules.

import frappe
from frappe.utils import nowdate, add_days, flt


def run_auto_procurement(branch=None):
    """
    Main entry point — called by scheduler daily.
    Wire in hooks.py scheduler_events daily list:
      "restaurant_ai.restaurant_ai.api.procurement.run_auto_procurement"
    
    Finds all items below reorder level, groups by preferred supplier,
    creates one draft PO per supplier per branch, and alerts manager.
    """
    companies = [branch] if branch else [
        c.name for c in frappe.get_list("Company", fields=["name"])
    ]

    for company in companies:
        low_stock_items = _get_low_stock_items(company)
        if not low_stock_items:
            continue

        # Group by supplier
        supplier_items = {}
        for item in low_stock_items:
            supplier = _get_preferred_supplier(item.item_code)
            if not supplier:
                frappe.log_error(
                    f"No preferred supplier for {item.item_code} — skipping auto PO",
                    "Auto Procurement"
                )
                continue
            supplier_items.setdefault(supplier, []).append(item)

        for supplier, items in supplier_items.items():
            po = _create_draft_po(supplier, items, company)
            if po:
                _notify_manager_for_approval(po, supplier, items, company)


def _get_low_stock_items(company):
    """
    Return items where actual_qty < reorder_level AND
    no open Purchase Order already exists for this item.
    Uses ERPNext Bin (live stock) and Item Reorder child table.
    """
    results = frappe.db.sql("""
        SELECT
            b.item_code,
            b.warehouse,
            b.actual_qty,
            ir.warehouse_reorder_level  AS reorder_level,
            ir.warehouse_reorder_qty    AS reorder_qty,
            i.item_name,
            i.purchase_uom              AS uom,
            i.last_purchase_rate        AS last_rate
        FROM `tabBin` b
        JOIN `tabItem` i ON i.name = b.item_code
        JOIN `tabItem Reorder` ir
              ON ir.parent = b.item_code
             AND ir.warehouse = b.warehouse
        WHERE b.actual_qty < ir.warehouse_reorder_level
          AND i.is_purchase_item = 1
          AND i.disabled = 0
          AND NOT EXISTS (
              SELECT 1 FROM `tabPurchase Order Item` poi
              JOIN `tabPurchase Order` po ON po.name = poi.parent
              WHERE poi.item_code = b.item_code
                AND po.docstatus = 0            -- draft
                AND po.company   = %(company)s
          )
        ORDER BY (ir.warehouse_reorder_level - b.actual_qty) DESC
    """, {"company": company}, as_dict=True)

    return results


def _get_preferred_supplier(item_code):
    """
    Return the default supplier for an item.
    Checks Item Default Supplier first, then last Purchase Order supplier.
    """
    # Check Item Supplier table (ERPNext core)
    supplier = frappe.db.get_value(
        "Item Default",
        {"parent": item_code, "default_supplier": ["!=", ""]},
        "default_supplier"
    )
    if supplier:
        return supplier

    # Fallback: last PO supplier
    supplier = frappe.db.sql("""
        SELECT po.supplier FROM `tabPurchase Order` po
        JOIN `tabPurchase Order Item` poi ON poi.parent = po.name
        WHERE poi.item_code = %s AND po.docstatus = 1
        ORDER BY po.transaction_date DESC LIMIT 1
    """, item_code)
    return supplier[0][0] if supplier else None


def _create_draft_po(supplier, items, company):
    """
    Create a Draft Purchase Order for the given supplier and items.
    Returns the PO name or None on failure.
    """
    try:
        po = frappe.new_doc("Purchase Order")
        po.supplier          = supplier
        po.company           = company
        po.transaction_date  = nowdate()
        po.schedule_date     = add_days(nowdate(), 2)  # expected delivery in 2 days
        po.custom_auto_generated = 1  # custom flag

        for item in items:
            qty_to_order = flt(item.reorder_qty) or (
                flt(item.reorder_level) - flt(item.actual_qty)
            ) * 1.5  # order 150% of the gap as buffer

            po.append("items", {
                "item_code":      item.item_code,
                "item_name":      item.item_name,
                "qty":            round(qty_to_order, 3),
                "uom":            item.uom or "Nos",
                "schedule_date":  add_days(nowdate(), 2),
                "rate":           item.last_rate or 0,
                "warehouse":      item.warehouse,
            })

        po.insert(ignore_permissions=True)
        frappe.db.commit()

        # Log the auto PO
        _log_auto_po(po.name, supplier, company, "Draft Created")
        return po.name

    except Exception:
        frappe.log_error(frappe.get_traceback(), f"Auto PO Failed: {supplier} / {company}")
        return None


def _notify_manager_for_approval(po_name, supplier, items, company):
    """
    WhatsApp message to Branch Manager with PO details and approval link.
    Manager must open ERPNext desk and submit the PO to approve.
    """
    from restaurant_ai.restaurant_ai.api.inventory import _get_branch_manager_mobile
    from restaurant_ai.restaurant_ai.api.whatsapp import send_text

    mobile = _get_branch_manager_mobile(company)
    if not mobile:
        return

    item_lines = "\n".join(
        f"  • {i.item_name}: {round(flt(i.reorder_qty) or 0, 1)} {i.uom or ''}"
        for i in items[:5]  # show max 5 items in WhatsApp
    )
    more = f"\n  ...and {len(items) - 5} more items" if len(items) > 5 else ""

    site_url = frappe.utils.get_url()
    po_link  = f"{site_url}/app/purchase-order/{po_name}"

    msg = (
        f"🛒 *Auto Purchase Order Created*\n"
        f"Supplier: {supplier}\n"
        f"Items below reorder level:\n{item_lines}{more}\n\n"
        f"🔗 Review & Approve:\n{po_link}\n\n"
        f"_Submit the PO in ERPNext to send to vendor._"
    )
    send_text(mobile, msg)


def _log_auto_po(po_name, supplier, company, status):
    log = frappe.new_doc("Auto PO Log")
    log.purchase_order = po_name
    log.supplier       = supplier
    log.branch         = company
    log.status         = status
    log.log_date       = nowdate()
    log.insert(ignore_permissions=True)


@frappe.whitelist()
def get_procurement_status(branch=None):
    """
    Returns pending POs and low-stock summary for the inventory dashboard.
    """
    filters = {"docstatus": 0}
    if branch:
        filters["company"] = branch

    pending_pos = frappe.get_list(
        "Purchase Order",
        filters=filters,
        fields=["name", "supplier", "transaction_date", "grand_total", "status"],
        order_by="transaction_date desc",
        limit=50,
    )

    low_stock = _get_low_stock_items(branch or frappe.defaults.get_user_default("Company"))

    return {
        "pending_pos":       pending_pos,
        "low_stock_items":   low_stock,
        "total_pending_pos": len(pending_pos),
        "total_low_stock":   len(low_stock),
    }


def on_po_submit(doc, method):
    """
    Fires when Branch Manager submits (approves) an auto-generated PO.
    Sends PO confirmation email to vendor and WhatsApp to manager.
    """
    if not doc.get("custom_auto_generated"):
        return  # Only handle auto-generated POs

    # Email PO PDF to supplier
    supplier_email = frappe.db.get_value("Supplier", doc.supplier, "email_id")
    if supplier_email:
        try:
            frappe.sendmail(
                recipients=[supplier_email],
                subject=f"Purchase Order {doc.name} from {doc.company}",
                message=(
                    f"Dear {doc.supplier},\n\n"
                    f"Please find attached Purchase Order {doc.name}.\n"
                    f"Required by: {doc.schedule_date}\n\n"
                    f"Total: ₹{doc.grand_total:,.2f}\n\n"
                    f"Please confirm receipt of this order.\n\n"
                    f"Regards,\n{doc.company}"
                ),
                attachments=[frappe.attach_print("Purchase Order", doc.name, print_format="Standard")],
            )
        except Exception as e:
            frappe.log_error(frappe.get_traceback(), f"Auto PO Email Dispatch Failed: {doc.name}")

    # Update auto PO log
    frappe.db.set_value(
        "Auto PO Log",
        {"purchase_order": doc.name},
        "status",
        "Approved",
    )

    _log_auto_po(doc.name, doc.supplier, doc.company, "Approved")
