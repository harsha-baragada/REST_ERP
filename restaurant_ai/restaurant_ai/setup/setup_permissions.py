# restaurant_ai/restaurant_ai/setup/setup_permissions.py
#
# Run after bench migrate:
#   bench --site your-site.localhost execute restaurant_ai.restaurant_ai.setup.setup_permissions.run
#
# Or run once directly:
#   bench --site your-site.localhost execute restaurant_ai.restaurant_ai.setup.setup_permissions.run

import frappe


# ---------------------------------------------------------------------------
# Role definitions
# ---------------------------------------------------------------------------

ROLES = [
    {
        "role_name": "Branch Manager",
        "desk_access": 1,
        "description": "Restaurant branch manager — full visibility across all tables, sessions, tickets, and reports for their branch",
    },
    {
        "role_name": "Waiter",
        "desk_access": 1,
        "description": "Floor staff — sees only tables and dining sessions assigned to them",
    },
    {
        "role_name": "Kitchen Staff",
        "desk_access": 1,
        "description": "Kitchen team — sees only Kitchen Tickets routed to their station",
    },
]


# ---------------------------------------------------------------------------
# Permission matrix
#
# Each entry: (DocType, role, permlevel, permissions_dict)
#
# permlevel 0 = document level (standard)
# permlevel 1 = field level (used for sensitive fields)
#
# Permissions dict keys map to ERPNext DocPerm boolean columns:
#   read, write, create, delete, submit, cancel, amend,
#   report, export, import, share, print, email
# ---------------------------------------------------------------------------

PERMISSIONS = [

    # ── Table Master ────────────────────────────────────────────────────────
    # Branch Manager: full CRUD + report
    ("Table Master", "Branch Manager", 0, {
        "read": 1, "write": 1, "create": 1, "delete": 1,
        "report": 1, "export": 1, "print": 1, "email": 1,
    }),
    # Waiter: read only — row-level restriction added via User Permission below
    ("Table Master", "Waiter", 0, {
        "read": 1, "write": 0, "create": 0, "delete": 0,
        "report": 0, "export": 0, "print": 0,
    }),
    # Kitchen Staff: no access to tables
    ("Table Master", "Kitchen Staff", 0, {
        "read": 0,
    }),

    # ── Reservation ─────────────────────────────────────────────────────────
    ("Reservation", "Branch Manager", 0, {
        "read": 1, "write": 1, "create": 1, "delete": 1,
        "submit": 1, "cancel": 1,
        "report": 1, "export": 1, "print": 1, "email": 1,
    }),
    ("Reservation", "Waiter", 0, {
        "read": 1, "write": 1, "create": 1, "delete": 0,
        "submit": 1, "cancel": 0,
        "report": 0, "print": 1,
    }),
    ("Reservation", "Kitchen Staff", 0, {
        "read": 0,
    }),

    # ── Dining Session ───────────────────────────────────────────────────────
    # Branch Manager: full access
    ("Dining Session", "Branch Manager", 0, {
        "read": 1, "write": 1, "create": 1, "delete": 1,
        "submit": 1, "cancel": 1,
        "report": 1, "export": 1, "print": 1, "email": 1,
    }),
    # Waiter: create + edit their own sessions (row restriction via User Permission)
    ("Dining Session", "Waiter", 0, {
        "read": 1, "write": 1, "create": 1, "delete": 0,
        "submit": 1, "cancel": 0,
        "report": 0, "print": 1,
    }),
    # Kitchen Staff: no access
    ("Dining Session", "Kitchen Staff", 0, {
        "read": 0,
    }),

    # ── Kitchen Ticket ───────────────────────────────────────────────────────
    # Branch Manager: full access
    ("Kitchen Ticket", "Branch Manager", 0, {
        "read": 1, "write": 1, "create": 1, "delete": 1,
        "report": 1, "export": 1, "print": 1,
    }),
    # Waiter: read + can mark Ready/Delivered via API (no raw write)
    ("Kitchen Ticket", "Waiter", 0, {
        "read": 1, "write": 0, "create": 0, "delete": 0,
        "report": 0, "print": 0,
    }),
    # Kitchen Staff: read + write own station tickets (station restriction in controller)
    ("Kitchen Ticket", "Kitchen Staff", 0, {
        "read": 1, "write": 1, "create": 0, "delete": 0,
        "report": 0, "print": 1,
    }),

    # ── Customer Wallet ──────────────────────────────────────────────────────
    ("Customer Wallet", "Branch Manager", 0, {
        "read": 1, "write": 1, "create": 1, "delete": 0,
        "report": 1, "export": 1,
    }),
    ("Customer Wallet", "Waiter", 0, {
        "read": 1, "write": 0, "create": 0, "delete": 0,
        "report": 0,
    }),
    ("Customer Wallet", "Kitchen Staff", 0, {
        "read": 0,
    }),

    # ── Customer Feedback ────────────────────────────────────────────────────
    ("Customer Feedback", "Branch Manager", 0, {
        "read": 1, "write": 1, "create": 1, "delete": 0,
        "report": 1, "export": 1, "email": 1,
    }),
    ("Customer Feedback", "Waiter", 0, {
        "read": 1, "write": 1, "create": 1, "delete": 0,
        "report": 0,
    }),
    ("Customer Feedback", "Kitchen Staff", 0, {
        "read": 1, "write": 0, "create": 0, "delete": 0,
        "report": 0,
    }),

    # ── OCR Invoice ──────────────────────────────────────────────────────────
    ("OCR Invoice", "Branch Manager", 0, {
        "read": 1, "write": 1, "create": 1, "delete": 0,
        "submit": 1, "cancel": 1,
        "report": 1, "export": 1,
    }),
    ("OCR Invoice", "Waiter", 0, {
        "read": 0,
    }),
    ("OCR Invoice", "Kitchen Staff", 0, {
        "read": 0,
    }),
]


# ---------------------------------------------------------------------------
# User Permission rules
#
# These create row-level filters so Waiters only see records linked to their
# assigned Table Master documents.
#
# In ERPNext, User Permissions work by restricting a DocType to records
# where a specific Link field matches the user's allowed values.
#
# We define the *structure* here. Actual per-user table assignments are done
# in ERPNext desk: HR > User Permission > New
#   Allow: Table Master
#   For User: waiter@example.com
#   Applicable For: Dining Session   (leave blank = applies everywhere)
# ---------------------------------------------------------------------------

USER_PERMISSION_RULES = [
    # Waiters are restricted by Table Master on these doctypes
    {
        "role": "Waiter",
        "allow_doctype": "Table Master",
        "applicable_doctypes": ["Dining Session", "Reservation", "Kitchen Ticket"],
        "note": (
            "After running this script, go to HR > User Permission and create one "
            "'Table Master' permission per Waiter user listing their assigned tables. "
            "Set 'Applicable For' to each doctype in applicable_doctypes above."
        ),
    },
    # Kitchen Staff are restricted by their station field on Kitchen Ticket
    {
        "role": "Kitchen Staff",
        "allow_doctype": "Kitchen Ticket",
        "applicable_doctypes": ["Kitchen Ticket"],
        "note": (
            "Station-level filtering is enforced in KitchenTicket.get_list_query (see below). "
            "Each Kitchen Staff user must have their 'station' set in the Employee record "
            "linked to their User account."
        ),
    },
]


# ---------------------------------------------------------------------------
# Kitchen Staff station filter — patch onto Kitchen Ticket controller
#
# Add this method to kitchen_ticket.py so Kitchen Staff only see their station.
# ---------------------------------------------------------------------------

KITCHEN_TICKET_CONTROLLER_PATCH = '''
    @staticmethod
    def get_list_query(query, filters=None, **kwargs):
        """
        Row-level filter for Kitchen Staff: restrict to their station.
        Branch Managers and Waiters are unaffected.
        """
        KT = frappe.qb.DocType("Kitchen Ticket")
        user_roles = frappe.get_roles(frappe.session.user)

        if "Kitchen Staff" in user_roles and "Branch Manager" not in user_roles:
            # Resolve station from Employee linked to this user
            station = frappe.db.get_value(
                "Employee",
                {"user_id": frappe.session.user},
                "custom_kitchen_station",   # custom field added below
            )
            if station:
                query = query.where(KT.station == station)

        return query
'''


# ---------------------------------------------------------------------------
# Custom field: Employee.custom_kitchen_station
# Lets you assign a station to each Kitchen Staff member
# ---------------------------------------------------------------------------

CUSTOM_FIELDS = [
    {
        "dt": "Employee",
        "fieldname": "custom_kitchen_station",
        "fieldtype": "Select",
        "label": "Kitchen Station",
        "options": "\nGrill\nFryer\nSalad\nDessert\nBar\nMain Kitchen",
        "insert_after": "designation",
        "module": "Restaurant AI",
        "description": "Used to filter Kitchen Tickets shown to this employee",
    },
    {
        "dt": "Employee",
        "fieldname": "custom_assigned_tables",
        "fieldtype": "Small Text",
        "label": "Assigned Tables",
        "insert_after": "custom_kitchen_station",
        "module": "Restaurant AI",
        "description": "Comma-separated Table Master names. Reference for manual User Permission setup.",
    },
]


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

def run():
    frappe.only_for("System Manager")

    print("\n=== restaurant_ai: Setting up roles and permissions ===\n")

    _create_roles()
    _apply_permissions()
    _add_custom_fields()
    _print_user_permission_instructions()

    frappe.db.commit()
    print("\n✓ Done. Run `bench clear-cache` to apply permission changes.\n")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _create_roles():
    for role_def in ROLES:
        role_name = role_def["role_name"]
        if frappe.db.exists("Role", role_name):
            print(f"  Role already exists — skipping:  {role_name}")
            continue
        role = frappe.new_doc("Role")
        role.role_name = role_name
        role.desk_access = role_def.get("desk_access", 1)
        role.description = role_def.get("description", "")
        role.insert(ignore_permissions=True)
        print(f"  ✓ Created role: {role_name}")


def _apply_permissions():
    for (doctype, role, permlevel, perms) in PERMISSIONS:
        if not frappe.db.exists("DocType", doctype):
            print(f"  ⚠ DocType not found — skipping permissions: {doctype}")
            continue

        # Remove any existing perm row for this doctype+role+permlevel
        # so we always get a clean, known state
        frappe.db.delete("DocPerm", {
            "parent": doctype,
            "role": role,
            "permlevel": permlevel,
        })

        # Skip if all permissions are 0 (no-access row — deletion is enough)
        if not any(perms.values()):
            print(f"  ✓ Removed access: [{role}] → {doctype}")
            continue

        perm_doc = frappe.new_doc("DocPerm")
        perm_doc.parent = doctype
        perm_doc.parenttype = "DocType"
        perm_doc.parentfield = "permissions"
        perm_doc.role = role
        perm_doc.permlevel = permlevel

        for perm_key, value in perms.items():
            if hasattr(perm_doc, perm_key):
                setattr(perm_doc, perm_key, value)

        perm_doc.insert(ignore_permissions=True)
        granted = [k for k, v in perms.items() if v]
        print(f"  ✓ Set [{role}] → {doctype}: {', '.join(granted)}")


def _add_custom_fields():
    for cf in CUSTOM_FIELDS:
        if frappe.db.exists("Custom Field", {"dt": cf["dt"], "fieldname": cf["fieldname"]}):
            print(f"  Custom field already exists — skipping: {cf['dt']}.{cf['fieldname']}")
            continue
        doc = frappe.new_doc("Custom Field")
        doc.update(cf)
        doc.insert(ignore_permissions=True)
        print(f"  ✓ Added custom field: {cf['dt']}.{cf['fieldname']}")


def _print_user_permission_instructions():
    print("\n─── Manual steps required after this script ───────────────────────\n")

    print("1. ADD KITCHEN STAFF CONTROLLER PATCH")
    print("   Append this static method to KitchenTicket in kitchen_ticket.py:\n")
    print(KITCHEN_TICKET_CONTROLLER_PATCH)

    print("\n2. ASSIGN ROLES TO USERS")
    print("   ERPNext Desk → Settings → Users → [user] → Roles tab:")
    print("   • Branch Managers → assign role 'Branch Manager'")
    print("   • Floor staff    → assign role 'Waiter'")
    print("   • Kitchen team   → assign role 'Kitchen Staff'")

    print("\n3. SET EMPLOYEE KITCHEN STATION")
    print("   HR → Employee → [kitchen staff member]")
    print("   Set 'Kitchen Station' to their station (Grill / Fryer / etc.)")

    print("\n4. CREATE USER PERMISSIONS FOR WAITERS")
    print("   HR → User Permission → New (one entry per waiter per table):")
    print("   ┌─────────────────────┬──────────────────────────────────┐")
    print("   │ Field               │ Value                            │")
    print("   ├─────────────────────┼──────────────────────────────────┤")
    print("   │ User                │ waiter@yourrestaurant.com        │")
    print("   │ Allow               │ Table Master                     │")
    print("   │ For Value           │ T-01  (the table name)           │")
    print("   │ Applicable For      │ Dining Session                   │")
    print("   └─────────────────────┴──────────────────────────────────┘")
    print("   Repeat with 'Applicable For' = Reservation and Kitchen Ticket")
    print("   Or leave 'Applicable For' blank to restrict across ALL doctypes\n")

    print("5. CLEAR CACHE")
    print("   bench --site your-site.localhost clear-cache\n")
