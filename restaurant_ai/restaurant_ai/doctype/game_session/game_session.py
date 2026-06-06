import frappe
from frappe.model.document import Document

class GameSession(Document):
    def on_submit(self):
        if self.status == "Completed" and self.points_awarded:
            # Credit wallet points
            wallet_name = frappe.db.get_value("Customer Wallet", {"customer": self.customer}, "name")
            if wallet_name:
                wallet = frappe.get_doc("Customer Wallet", wallet_name)
                wallet.append("transactions", {
                    "transaction_date": frappe.utils.now(),
                    "transaction_type": "Earn",
                    "points": self.points_awarded,
                    "notes": f"Game reward: {self.game_type} (score {self.score})"
                })
                wallet.points_balance = (wallet.points_balance or 0) + self.points_awarded
                wallet.save(ignore_permissions=True)

    @staticmethod
    def calculate_points(score, game_type):
        """Points scale by game type and score."""
        multipliers = {"Quiz": 2, "Puzzle": 1.5, "Bingo": 3, "Trivia": 2}
        m = multipliers.get(game_type, 1)
        return min(int(score * m / 10), 50)  # Cap at 50 points per game
