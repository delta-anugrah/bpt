"""Role "Mesin BPT" -> "PC BPT" (2026-11-17: BPT takes no retests from bengkel machines; a bengkel PC only reports).
pre_model_sync, before `setup.ensure_setup` (after_migrate) would create an empty "PC BPT": the rename moves every
Has Role row with it. When "PC BPT" exists already, the old role is merged into it. Role is not replicated."""

import frappe

LAMA, BARU = "Mesin BPT", "PC BPT"


def execute():
	if not frappe.db.exists("Role", LAMA):
		return
	frappe.rename_doc("Role", LAMA, BARU, force=True, merge=bool(frappe.db.exists("Role", BARU)))
