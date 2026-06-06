"""
Power BI Streaming Dataset Push
Runs every 5 minutes via ERPNext scheduler.
"""
import frappe
import requests
from datetime import datetime, timedelta

# ── Config ────────────────────────────────────────────────────────
def get_config():
    settings = frappe.get_doc("Restaurant Settings")
    return {
        "TENANT_ID": settings.powerbi_tenant_id,
        "CLIENT_ID": settings.powerbi_client_id,
        "CLIENT_SECRET": settings.powerbi_client_secret,
        "WORKSPACE_ID": settings.powerbi_workspace_id,
        "DATASET_NAME": "RestaurantAI_Live"
    }

TABLES = {
    "SalesSummary":     "sales_summary",
    "OccupancyMetrics": "occupancy_metrics",
    "InventoryAlerts":  "inventory_alerts",
    "KitchenKPIs":      "kitchen_kpis",
    "CustomerMetrics":  "customer_metrics",
    "DeliveryMetrics":  "delivery_metrics",
}

# ── Auth ──────────────────────────────────────────────────────────
def get_access_token():
    cfg = get_config()
    if not all([cfg["TENANT_ID"], cfg["CLIENT_ID"], cfg["CLIENT_SECRET"]]):
        frappe.throw("Power BI credentials not fully configured in Restaurant Settings")
    url = f"https://login.microsoftonline.com/{cfg['TENANT_ID']}/oauth2/v2.0/token"
    r = requests.post(url, data={
        "grant_type":    "client_credentials",
        "client_id":     cfg["CLIENT_ID"],
        "client_secret": cfg["CLIENT_SECRET"],
        "scope":         "https://analysis.windows.net/powerbi/api/.default",
    })
    r.raise_for_status()
    return r.json()["access_token"]

# ── Dataset bootstrap (run once) ──────────────────────────────────
def create_streaming_dataset(token):
    """Creates the dataset in Power BI if it does not already exist."""
    cfg = get_config()
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    schema = {
        "name": cfg["DATASET_NAME"],
        "defaultMode": "PushStreaming",
        "tables": [
            {
                "name": "SalesSummary",
                "columns": [
                    {"name": "timestamp",       "dataType": "DateTime"},
                    {"name": "branch",           "dataType": "string"},
                    {"name": "total_revenue",    "dataType": "Double"},
                    {"name": "total_orders",     "dataType": "Int64"},
                    {"name": "avg_order_value",  "dataType": "Double"},
                    {"name": "dine_in_revenue",  "dataType": "Double"},
                    {"name": "delivery_revenue", "dataType": "Double"},
                    {"name": "takeaway_revenue", "dataType": "Double"},
                ]
            },
            {
                "name": "OccupancyMetrics",
                "columns": [
                    {"name": "timestamp",        "dataType": "DateTime"},
                    {"name": "branch",           "dataType": "string"},
                    {"name": "occupied_tables",  "dataType": "Int64"},
                    {"name": "total_tables",     "dataType": "Int64"},
                    {"name": "occupancy_rate",   "dataType": "Double"},
                    {"name": "avg_dining_time",  "dataType": "Double"},
                    {"name": "table_turnover",   "dataType": "Double"},
                ]
            },
            {
                "name": "InventoryAlerts",
                "columns": [
                    {"name": "timestamp",        "dataType": "DateTime"},
                    {"name": "branch",           "dataType": "string"},
                    {"name": "item_name",        "dataType": "string"},
                    {"name": "current_stock",    "dataType": "Double"},
                    {"name": "reorder_level",    "dataType": "Double"},
                    {"name": "days_remaining",   "dataType": "Double"},
                    {"name": "alert_level",      "dataType": "string"},
                ]
            },
            {
                "name": "KitchenKPIs",
                "columns": [
                    {"name": "timestamp",        "dataType": "DateTime"},
                    {"name": "branch",           "dataType": "string"},
                    {"name": "avg_prep_time",    "dataType": "Double"},
                    {"name": "orders_completed", "dataType": "Int64"},
                    {"name": "orders_pending",   "dataType": "Int64"},
                    {"name": "wastage_kg",       "dataType": "Double"},
                ]
            },
            {
                "name": "CustomerMetrics",
                "columns": [
                    {"name": "timestamp",          "dataType": "DateTime"},
                    {"name": "branch",             "dataType": "string"},
                    {"name": "new_customers",      "dataType": "Int64"},
                    {"name": "repeat_customers",   "dataType": "Int64"},
                    {"name": "avg_rating",         "dataType": "Double"},
                    {"name": "loyalty_points_issued", "dataType": "Int64"},
                    {"name": "nps_score",          "dataType": "Double"},
                ]
            },
            {
                "name": "DeliveryMetrics",
                "columns": [
                    {"name": "timestamp",          "dataType": "DateTime"},
                    {"name": "branch",             "dataType": "string"},
                    {"name": "platform",           "dataType": "string"},
                    {"name": "orders",             "dataType": "Int64"},
                    {"name": "avg_delivery_mins",  "dataType": "Double"},
                    {"name": "cancellations",      "dataType": "Int64"},
                    {"name": "revenue",            "dataType": "Double"},
                ]
            },
        ]
    }
    url = f"https://api.powerbi.com/v1.0/myorg/groups/{cfg['WORKSPACE_ID']}/datasets"
    r = requests.post(url, headers=headers, json=schema)
    if r.status_code == 201:
        dataset_id = r.json()["id"]
        frappe.db.set_single_value("Restaurant Settings", "powerbi_dataset_id", dataset_id)
        frappe.db.commit()
        frappe.logger().info(f"Power BI dataset created: {dataset_id}")
    elif r.status_code == 409:
        frappe.logger().info("Power BI dataset already exists — skipping creation.")
    else:
        r.raise_for_status()

# ── Data collectors ───────────────────────────────────────────────
def collect_sales_summary(branch, since):
    rows = frappe.db.sql("""
        SELECT
            SUM(grand_total)                                    AS total_revenue,
            COUNT(*)                                            AS total_orders,
            AVG(grand_total)                                    AS avg_order_value,
            SUM(CASE WHEN custom_delivery_source IS NULL THEN grand_total ELSE 0 END) AS dine_in_revenue,
            SUM(CASE WHEN custom_delivery_source IS NOT NULL THEN grand_total ELSE 0 END) AS delivery_revenue,
            0.0 AS takeaway_revenue
        FROM `tabSales Order`
        WHERE (branch = %s OR company = %s) AND creation >= %s AND docstatus = 1
    """, (branch, branch, since), as_dict=True)
    r = rows[0] if rows else {}
    return {
        "timestamp":        datetime.utcnow().isoformat(),
        "branch":           branch,
        "total_revenue":    float(r.get("total_revenue") or 0),
        "total_orders":     int(r.get("total_orders") or 0),
        "avg_order_value":  float(r.get("avg_order_value") or 0),
        "dine_in_revenue":  float(r.get("dine_in_revenue") or 0),
        "delivery_revenue": float(r.get("delivery_revenue") or 0),
        "takeaway_revenue": float(r.get("takeaway_revenue") or 0),
    }

def collect_occupancy(branch):
    total = frappe.db.count("Table Master", {"branch": branch})
    occupied = frappe.db.count("Table Master", {"branch": branch, "status": "Occupied"})
    avg_dining = frappe.db.sql("""
        SELECT AVG(TIMESTAMPDIFF(MINUTE, check_in, NOW()))
        FROM `tabDining Session`
        WHERE docstatus=1 AND check_out IS NULL
    """)[0][0] or 0
    served_today = frappe.db.sql("""
        SELECT SUM(guest_count) FROM `tabDining Session`
        WHERE DATE(check_in)=CURDATE() AND docstatus=1
    """)[0][0] or 0
    turnover = round(float(served_today) / max(total, 1), 2)
    return {
        "timestamp":       datetime.utcnow().isoformat(),
        "branch":          branch,
        "occupied_tables": occupied,
        "total_tables":    total,
        "occupancy_rate":  round(occupied / max(total, 1) * 100, 2),
        "avg_dining_time": round(float(avg_dining), 2),
        "table_turnover":  turnover,
    }

def collect_inventory_alerts(branch):
    items = frappe.db.sql("""
        SELECT b.item_code as item_name, b.actual_qty, b.reorder_level
        FROM `tabBin` b
        WHERE b.warehouse LIKE %s AND b.actual_qty <= b.reorder_level AND b.reorder_level > 0
        LIMIT 50
    """, (f"%{branch}%",), as_dict=True)
    rows = []
    for item in items:
        daily_use = frappe.db.sql("""
            SELECT AVG(qty) FROM `tabStock Ledger Entry`
            WHERE item_code=%s AND warehouse LIKE %s
            AND posting_date >= DATE_SUB(CURDATE(), INTERVAL 7 DAY)
            AND actual_qty_after_transaction < actual_qty_before_transaction
        """, (item.item_name, f"%{branch}%"))[0][0] or 1
        days = round(float(item.actual_qty) / float(daily_use), 1)
        rows.append({
            "timestamp":     datetime.utcnow().isoformat(),
            "branch":        branch,
            "item_name":     item.item_name,
            "current_stock": float(item.actual_qty),
            "reorder_level": float(item.reorder_level or 0),
            "days_remaining": days,
            "alert_level":   "Critical" if days <= 1 else "Low",
        })
    return rows

def collect_kitchen_kpis(branch, since):
    r = frappe.db.sql("""
        SELECT
            AVG(TIMESTAMPDIFF(MINUTE, queued_at, ready_at))   AS avg_prep,
            SUM(status='Ready')                               AS completed,
            SUM(status IN ('Queued','Preparing'))             AS pending,
            0.0                                               AS wastage
        FROM `tabKitchen Ticket`
        WHERE branch=%s AND creation >= %s
    """, (branch, since), as_dict=True)[0]
    return {
        "timestamp":        datetime.utcnow().isoformat(),
        "branch":           branch,
        "avg_prep_time":    round(float(r.avg_prep or 0), 2),
        "orders_completed": int(r.completed or 0),
        "orders_pending":   int(r.pending or 0),
        "wastage_kg":       float(r.wastage or 0),
    }

def collect_customer_metrics(branch, since):
    r = frappe.db.sql("""
        SELECT
            COUNT(DISTINCT CASE WHEN c.creation >= %s THEN c.name END) AS new_c,
            COUNT(DISTINCT CASE WHEN c.creation <  %s THEN c.name END) AS repeat_c,
            AVG(f.rating)                                              AS avg_rating,
            0                                                          AS pts,
            0.0                                                        AS nps
        FROM `tabCustomer` c
        LEFT JOIN `tabCustomer Feedback` f ON f.customer = c.name AND f.creation >= %s
    """, (since, since, since), as_dict=True)[0]
    return {
        "timestamp":             datetime.utcnow().isoformat(),
        "branch":                branch,
        "new_customers":         int(r.new_c or 0),
        "repeat_customers":      int(r.repeat_c or 0),
        "avg_rating":            round(float(r.avg_rating or 0), 2),
        "loyalty_points_issued": int(r.pts or 0),
        "nps_score":             round(float(r.nps or 0), 2),
    }

def collect_delivery_metrics(branch, since):
    rows = frappe.db.sql("""
        SELECT
            custom_delivery_source                             AS platform,
            COUNT(*)                                           AS orders,
            AVG(TIMESTAMPDIFF(MINUTE, creation, modified))     AS avg_mins,
            SUM(status='Cancelled')                            AS cancellations,
            SUM(grand_total)                                   AS revenue
        FROM `tabSales Order`
        WHERE (branch=%s OR company=%s) AND creation>=%s AND custom_delivery_source IS NOT NULL AND docstatus=1
        GROUP BY custom_delivery_source
    """, (branch, branch, since), as_dict=True)
    result = []
    for r in rows:
        result.append({
            "timestamp":         datetime.utcnow().isoformat(),
            "branch":            branch,
            "platform":          r.platform or "Direct",
            "orders":            int(r.orders or 0),
            "avg_delivery_mins": round(float(r.avg_mins or 0), 2),
            "cancellations":     int(r.cancellations or 0),
            "revenue":           float(r.revenue or 0),
        })
    return result

# ── Push rows to Power BI ─────────────────────────────────────────
def push_rows(token, dataset_id, table_name, rows):
    if not rows:
        return
    if not isinstance(rows, list):
        rows = [rows]
    cfg = get_config()
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    url = (f"https://api.powerbi.com/v1.0/myorg/groups/{cfg['WORKSPACE_ID']}"
           f"/datasets/{dataset_id}/tables/{table_name}/rows")
    r = requests.post(url, headers=headers, json={"rows": rows})
    r.raise_for_status()

# ── Main scheduler entry point ────────────────────────────────────
def push_all_branches():
    """Called by ERPNext scheduler every 5 minutes."""
    settings = frappe.get_single("Restaurant Settings")
    dataset_id = settings.powerbi_dataset_id
    branches = frappe.get_all("Company", pluck="name")
    since = (datetime.utcnow() - timedelta(minutes=5)).strftime("%Y-%m-%d %H:%M:%S")

    try:
        token = get_access_token()
        if not dataset_id:
            create_streaming_dataset(token)
            dataset_id = frappe.db.get_single_value("Restaurant Settings", "powerbi_dataset_id")

        for branch in branches:
            push_rows(token, dataset_id, "SalesSummary",     collect_sales_summary(branch, since))
            push_rows(token, dataset_id, "OccupancyMetrics", collect_occupancy(branch))
            push_rows(token, dataset_id, "KitchenKPIs",      collect_kitchen_kpis(branch, since))
            push_rows(token, dataset_id, "CustomerMetrics",  collect_customer_metrics(branch, since))
            alerts = collect_inventory_alerts(branch)
            if alerts:
                push_rows(token, dataset_id, "InventoryAlerts", alerts)
            delivery = collect_delivery_metrics(branch, since)
            if delivery:
                push_rows(token, dataset_id, "DeliveryMetrics", delivery)

        frappe.logger().info("Power BI push completed successfully.")
    except Exception as e:
        frappe.log_error(frappe.get_traceback(), "Power BI Push Error")
