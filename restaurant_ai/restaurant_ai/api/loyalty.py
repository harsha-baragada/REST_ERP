import frappe

POINTS_PER_RUPEE = 1
TIER_THRESHOLDS = {"Silver": 5000, "Gold": 15000, "Platinum": 50000}

def award_points_on_invoice(doc, method):
    if doc.customer:
        points = doc.grand_total * POINTS_PER_RUPEE
        wallet = get_or_create_wallet(doc.customer)
        wallet.points_balance += points
        wallet.total_spend += doc.grand_total
        wallet.tier = calculate_tier(wallet.total_spend)
        wallet.append("transactions", {
            "transaction_date": frappe.utils.now(),
            "transaction_type": "Earn",
            "points": points,
            "reference_invoice": doc.name,
            "notes": f"Points earned on invoice {doc.name}"
        })
        wallet.save(ignore_permissions=True)

@frappe.whitelist()
def redeem_points(customer, points_to_redeem):
    wallet = get_or_create_wallet(customer)
    if wallet.points_balance < float(points_to_redeem):
        frappe.throw("Insufficient points balance")
    wallet.points_balance -= float(points_to_redeem)
    wallet.append("transactions", {
        "transaction_date": frappe.utils.now(),
        "transaction_type": "Redeem",
        "points": -float(points_to_redeem),
        "notes": "Points redeemed at POS"
    })
    wallet.save(ignore_permissions=True)
    return {"success": True, "new_balance": wallet.points_balance}

def get_or_create_wallet(customer):
    existing = frappe.db.get_value("Customer Wallet", {"customer": customer}, "name")
    if existing:
        return frappe.get_doc("Customer Wallet", existing)
    wallet = frappe.new_doc("Customer Wallet")
    wallet.customer = customer
    wallet.insert(ignore_permissions=True)
    return wallet

def calculate_tier(total_spend):
    for tier, threshold in sorted(TIER_THRESHOLDS.items(), key=lambda x: -x[1]):
        if total_spend >= threshold:
            return tier
    return "Bronze"
