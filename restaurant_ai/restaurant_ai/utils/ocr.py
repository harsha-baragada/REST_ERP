import frappe
import json

def process_ocr_invoice(ocr_invoice_name):
    doc = frappe.get_doc("OCR Invoice", ocr_invoice_name)
    doc.ocr_status = "Processing"
    doc.save(ignore_permissions=True)

    try:
        file_path = frappe.get_site_path("public", doc.invoice_file.lstrip("/"))
        extracted = call_google_document_ai(file_path)
        doc.extracted_vendor_name = extracted.get("vendor_name")
        doc.extracted_invoice_no = extracted.get("invoice_number")
        doc.extracted_date = extracted.get("invoice_date")
        doc.extracted_total = extracted.get("total_amount")
        doc.ocr_raw_response = json.dumps(extracted)

        for item in extracted.get("line_items", []):
            doc.append("items_table", {
                "item_name": item.get("description"),
                "qty": item.get("quantity"),
                "rate": item.get("unit_price"),
                "amount": item.get("amount")
            })

        mismatch = validate_against_purchase_order(doc)
        doc.ocr_status = "Mismatch" if mismatch else "Completed"
        doc.mismatch_notes = mismatch or ""

        if not mismatch:
            auto_create_purchase_receipt(doc)

    except Exception as e:
        doc.ocr_status = "Failed"
        doc.mismatch_notes = str(e)
        frappe.log_error(frappe.get_traceback(), "OCR Processing Failed")

    doc.save(ignore_permissions=True)

def call_google_document_ai(file_path):
    """
    Replace this stub with actual Google Document AI call.
    Install: pip install google-cloud-documentai
    """
    # from google.cloud import documentai
    # client = documentai.DocumentProcessorServiceClient()
    # ... process and return structured data
    raise NotImplementedError("Configure Google Document AI credentials and processor ID in site_config.json")

def validate_against_purchase_order(doc):
    if not doc.vendor:
        return "Vendor not identified"
    pos = frappe.get_list("Purchase Order", filters={
        "supplier": doc.vendor, "status": ["in", ["To Receive and Bill", "To Bill"]]
    }, fields=["name", "grand_total"])
    if not pos:
        return f"No open PO found for vendor {doc.vendor}"
    best_match = min(pos, key=lambda x: abs(x.grand_total - (doc.extracted_total or 0)))
    tolerance = 0.05
    
    # Safe division to prevent ZeroDivisionError
    if best_match.grand_total == 0:
        if (doc.extracted_total or 0) != 0:
            return f"Amount mismatch: PO={best_match.grand_total}, Invoice={doc.extracted_total}"
    else:
        if abs(best_match.grand_total - (doc.extracted_total or 0)) / best_match.grand_total > tolerance:
            return f"Amount mismatch: PO={best_match.grand_total}, Invoice={doc.extracted_total}"
            
    doc.matched_purchase_order = best_match.name
    return None

def auto_create_purchase_receipt(doc):
    pr = frappe.new_doc("Purchase Receipt")
    pr.supplier = doc.vendor
    pr.posting_date = doc.extracted_date or frappe.utils.today()
    for item in doc.items_table:
        pr.append("items", {
            "item_code": frappe.db.get_value("Item", {"item_name": item.item_name}, "name") or item.item_name,
            "qty": item.qty,
            "rate": item.rate,
            "warehouse": frappe.db.get_single_value("Stock Settings", "default_warehouse")
        })
    pr.insert(ignore_permissions=True)
    doc.matched_purchase_receipt = pr.name

@frappe.whitelist()
def trigger_ocr_processing(ocr_invoice_name):
    frappe.enqueue(
        "restaurant_ai.restaurant_ai.utils.ocr.process_ocr_invoice",
        ocr_invoice_name=ocr_invoice_name,
        queue="long"
    )
    return {"message": "OCR processing queued"}
