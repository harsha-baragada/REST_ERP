import frappe
from frappe.model.document import Document

class CustomerFeedback(Document):
    def after_insert(self):
        self.process_feedback()

    def process_feedback(self):
        if not self.rating:
            return
        
        rating = float(self.rating)
        if rating >= 4:
            # Positive: send Google Review prompt via Email
            self.send_review_prompt()
        else:
            # Negative: escalate to manager
            self.escalate_to_manager()
            
        # Always trigger AI sentiment analysis
        self.trigger_sentiment_analysis()

    def send_review_prompt(self):
        customer_email = frappe.db.get_value("Customer", self.customer, "email_id")
        if not customer_email:
            return
        
        google_review_url = frappe.db.get_single_value("Restaurant Settings", "google_review_url") or "#"
        customer_name = frappe.db.get_value("Customer", self.customer, "customer_name") or self.customer or "Valued Guest"
        
        frappe.sendmail(
            recipients=[customer_email],
            subject="Thank you! Share your experience ⭐",
            message=f"""
            <p>Dear {customer_name},</p>
            <p>Thank you for dining with us! We're thrilled you enjoyed your experience.</p>
            <p>Would you mind leaving us a Google Review? It takes just 30 seconds and means the world to us:</p>
            <p><a href="{google_review_url}" style="background:#FF6B35;color:white;padding:10px 20px;border-radius:6px;text-decoration:none">⭐ Leave a Review</a></p>
            <p>See you again soon!</p>
            """
        )

    def escalate_to_manager(self):
        # 1. Create Issue doc in ERPNext
        issue = frappe.new_doc("Issue")
        customer_name = frappe.db.get_value("Customer", self.customer, "customer_name") or self.customer or "Walk-in"
        issue.subject = f"Low rating feedback - Table {self.table or 'N/A'} - {customer_name}"
        issue.description = self.review_text or "No comment provided."
        issue.priority = "High"
        issue.insert(ignore_permissions=True)
        self.db_set("escalation_issue", issue.name)
        
        # 2. Notify Branch Manager role users
        managers = frappe.get_all("Has Role", filters={"role": "Branch Manager"}, fields=["parent"])
        recipients = [frappe.db.get_value("User", m.parent, "email") for m in managers if m.parent != "Administrator"]
        recipients = [r for r in recipients if r]
        
        if recipients:
            frappe.sendmail(
                recipients=recipients,
                subject=f"⚠️ Negative Feedback Alert — Table {self.table or 'N/A'}",
                message=f"""
                <p><b>Negative feedback received</b></p>
                <p>Customer: {customer_name}</p>
                <p>Rating: {'⭐' * int(self.rating)} ({self.rating}/5)</p>
                <p>Table: {self.table or 'N/A'}</p>
                <p>Comment: {self.review_text or 'No comment provided'}</p>
                <p><a href="/app/customer-feedback/{self.name}">View Full Feedback →</a></p>
                """
            )
            
        # 3. Create in-app realtime notification
        frappe.publish_realtime("feedback_escalation", {
            "customer": self.customer,
            "rating": self.rating,
            "table": self.table,
            "message": f"Negative feedback from {customer_name}: {self.rating}/5"
        }, room="branch_manager")

        # 4. Trigger WhatsApp escalation
        self._whatsapp_escalate()

    def _whatsapp_escalate(self):
        try:
            from restaurant_ai.restaurant_ai.api.whatsapp import send_manager_escalation
            settings = frappe.get_single("Restaurant Settings")
            manager_phone = (settings.branch_manager_phone or "").replace("+", "")
            customer_name = frappe.db.get_value("Customer", self.customer, "customer_name") or self.customer or "Walk-in"
            if manager_phone:
                send_manager_escalation(
                    manager_phone,
                    "Branch Manager",
                    customer_name,
                    int(self.rating or 0),
                    self.review_text or "No details provided",
                    self.table or "N/A"
                )
        except Exception as e:
            frappe.log_error(f"WhatsApp Escalation Error: {str(e)}", "WhatsApp Escalation")

    def trigger_sentiment_analysis(self):
        if not self.review_text:
            return
        frappe.enqueue(
            "restaurant_ai.restaurant_ai.api.ai_hooks.analyze_feedback_sentiment",
            feedback_name=self.name,
            queue="short"
        )
