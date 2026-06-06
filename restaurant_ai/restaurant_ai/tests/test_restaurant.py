import unittest
import frappe
from restaurant_ai.restaurant_ai.api.loyalty import calculate_tier
from restaurant_ai.restaurant_ai.utils.ocr import validate_against_purchase_order

class TestRestaurantAI(unittest.TestCase):
    def test_calculate_tier(self):
        self.assertEqual(calculate_tier(0), "Bronze")
        self.assertEqual(calculate_tier(4999), "Bronze")
        self.assertEqual(calculate_tier(5000), "Silver")
        self.assertEqual(calculate_tier(14999), "Silver")
        self.assertEqual(calculate_tier(15000), "Gold")
        self.assertEqual(calculate_tier(49999), "Gold")
        self.assertEqual(calculate_tier(50000), "Platinum")
        self.assertEqual(calculate_tier(100000), "Platinum")

    def test_ocr_po_validation_mismatch(self):
        # Create a mock doc
        doc = frappe._dict({
            "vendor": "Test Vendor",
            "extracted_total": 120.0
        })
        
        # Mock frappe.get_list to simulate database output
        def mock_get_list(doctype, filters=None, fields=None):
            return [{"name": "PO-0001", "grand_total": 100.0}]
        
        original_get_list = frappe.get_list
        frappe.get_list = mock_get_list
        try:
            mismatch = validate_against_purchase_order(doc)
            # 120 vs 100 is > 5% tolerance, should return mismatch note
            self.assertIsNotNone(mismatch)
            self.assertIn("Amount mismatch", mismatch)
        finally:
            frappe.get_list = original_get_list

    def test_ocr_po_validation_match(self):
        # Create a mock doc
        doc = frappe._dict({
            "vendor": "Test Vendor",
            "extracted_total": 101.0
        })
        
        # Mock frappe.get_list to simulate database output
        def mock_get_list(doctype, filters=None, fields=None):
            return [{"name": "PO-0001", "grand_total": 100.0}]
            
        original_get_list = frappe.get_list
        frappe.get_list = mock_get_list
        try:
            mismatch = validate_against_purchase_order(doc)
            # 101 vs 100 is within 5% tolerance, should match
            self.assertIsNone(mismatch)
            self.assertEqual(doc.matched_purchase_order, "PO-0001")
        finally:
            frappe.get_list = original_get_list

    def test_get_menu_items(self):
        from restaurant_ai.restaurant_ai.api.ordering import get_menu_items
        original_get_list = frappe.get_list
        # Mock menu fetch
        frappe.get_list = lambda dt, filters=None, fields=None, order_by=None, limit=None: [
            {"name": "ITEM-001", "item_name": "Garlic Bread"}
        ]
        try:
            items = get_menu_items()
            self.assertEqual(len(items), 1)
            self.assertEqual(items[0]["item_name"], "Garlic Bread")
        finally:
            frappe.get_list = original_get_list

    def test_submit_feedback_review_redirect(self):
        from restaurant_ai.restaurant_ai.api.ordering import submit_feedback
        original_get_single_value = frappe.db.get_single_value
        frappe.db.get_single_value = lambda dt, field: "https://g.page/r/review-link"
        
        # Mock document insertion
        class MockFeedbackDoc:
            def __init__(self, data):
                self.__dict__.update(data)
            def insert(self, ignore_permissions=False):
                self.name = "CF-0001"
                return self
                
        original_get_doc = frappe.get_doc
        frappe.get_doc = lambda data: MockFeedbackDoc(data)
        
        try:
            # Positive feedback (>= 4 stars) should return the Google review link
            res = submit_feedback("SESSION-01", "CUST-01", "T-01", 5, "Amazing service!")
            self.assertTrue(res["success"])
            self.assertEqual(res["google_review_url"], "https://g.page/r/review-link")
            
            # Negative feedback (< 4 stars) should NOT return the Google review link
            res_neg = submit_feedback("SESSION-01", "CUST-01", "T-01", 2, "Too slow.")
            self.assertTrue(res_neg["success"])
            self.assertIsNone(res_neg["google_review_url"])
        finally:
            frappe.db.get_single_value = original_get_single_value
            frappe.get_doc = original_get_doc

    def test_powerbi_data_collection(self):
        from restaurant_ai.restaurant_ai.api.powerbi_push import collect_sales_summary, collect_occupancy
        original_sql = frappe.db.sql
        original_count = frappe.db.count
        
        # Mock database sql queries
        frappe.db.sql = lambda q, values=None, as_dict=False: [
            {"total_revenue": 1500.0, "total_orders": 12, "avg_order_value": 125.0}
        ]
        frappe.db.count = lambda dt, filters=None: 10 if dt == "Table Master" else 5
        
        try:
            summary = collect_sales_summary("Test Branch", "2026-06-06 00:00:00")
            self.assertEqual(summary["total_revenue"], 1500.0)
            self.assertEqual(summary["total_orders"], 12)
            
            occupancy = collect_occupancy("Test Branch")
            self.assertEqual(occupancy["total_tables"], 10)
        finally:
            frappe.db.sql = original_sql
            frappe.db.count = original_count

    def test_whatsapp_message_senders(self):
        from restaurant_ai.restaurant_ai.api.whatsapp import send_text, send_template
        original_post = requests.post
        
        class MockResponse:
            def __init__(self):
                self.ok = True
            def json(self):
                return {"message_id": "wa_msg_123"}
                
        requests.post = lambda url, headers=None, json=None, data=None: MockResponse()
        original_get_doc = frappe.get_doc
        frappe.get_doc = lambda dt: frappe._dict({
            "whatsapp_phone_number_id": "12345",
            "whatsapp_access_token": "token123"
        })
        
        try:
            res = send_text("919876543210", "Hello test")
            self.assertEqual(res.get("message_id"), "wa_msg_123")
            
            res_temp = send_template("919876543210", "test_template")
            self.assertEqual(res_temp.get("message_id"), "wa_msg_123")
        finally:
            requests.post = original_post
            frappe.get_doc = original_get_doc

    def test_hq_dashboard_api(self):
        from restaurant_ai.restaurant_ai.api.hq_dashboard import get_hq_summary
        original_get_all = frappe.get_all
        original_sql = frappe.db.sql
        original_count = frappe.db.count
        
        frappe.get_all = lambda dt, pluck=None, filters=None: ["Branch A", "Branch B"]
        
        def mock_sql(q, values=None, as_dict=False):
            if "Sales Order" in q:
                return [{"rev": 5000.0, "orders": 10, "aov": 500.0}] if as_dict else [[0]]
            if "Table Master" in q:
                return [{"occ": 4, "total": 8}]
            if "Feedback" in q:
                return [{"avg_r": 4.5}]
            if "Kitchen Ticket" in q:
                return [{"prep_time": 12.5, "pending": 2}]
            if "Bin" in q:
                return [[1]]
            return [[0]]
            
        frappe.db.sql = mock_sql
        frappe.db.count = lambda dt, filters=None: 0
        
        try:
            summary = get_hq_summary()
            self.assertIn("chain", summary)
            self.assertIn("branches", summary)
            self.assertEqual(len(summary["branches"]), 2)
            self.assertEqual(summary["chain"]["total_revenue_today"], 10000.0)
        finally:
            frappe.get_all = original_get_all
            frappe.db.sql = original_sql
            frappe.db.count = original_count


