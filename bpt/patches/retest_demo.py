"""DocType "Mesin Demo" -> "Retest Demo" (2026-11-17), pre_model_sync so the model sync finds the new JSON already
named. Keeps the Single's values (a running demo switch stays on), points the System sidebar's demo link at the new
name once (no dangling "Mesin Demo" link, no duplicate), and drops the old cron row `bpt.mesin_demo.jalan` (hooks.py
now names `bpt.retest_demo.jalan`). Neither DocType is replicated."""

import frappe

LAMA, BARU = "Mesin Demo", "Retest Demo"


def execute():
	if frappe.db.exists("DocType", LAMA):
		if frappe.db.exists("DocType", BARU):
			frappe.delete_doc("DocType", LAMA, force=True, ignore_missing=True)
		else:
			frappe.rename_doc("DocType", LAMA, BARU, force=True)
	# a Single's values live in tabSingles under its name; rename_doc does not move them
	if not frappe.db.sql("select 1 from `tabSingles` where doctype = %s limit 1", BARU):
		frappe.db.sql("update `tabSingles` set doctype = %s where doctype = %s", (BARU, LAMA))
	frappe.db.sql("delete from `tabSingles` where doctype = %s", LAMA)
	_sidebar()
	for nama in frappe.get_all("Scheduled Job Type", filters={"method": "bpt.mesin_demo.jalan"}, pluck="name"):
		frappe.delete_doc("Scheduled Job Type", nama, force=True, ignore_permissions=True)


def _sidebar():
	if not frappe.db.exists("Workspace Sidebar", "System"):
		return
	sidebar = frappe.get_doc("Workspace Sidebar", "System")
	ada_baru = any(i.type == "Link" and i.link_to == BARU for i in sidebar.items)
	ubah = False
	for i in list(sidebar.items):
		# rename_doc already moved the dynamic link `link_to`, but not the label
		if i.type == "Link" and i.link_to == BARU and i.label == LAMA:
			i.label, ubah = BARU, True
		elif i.type == "Link" and i.link_to == LAMA:
			if ada_baru:
				sidebar.remove(i)
			else:
				i.link_to, i.label, ada_baru = BARU, BARU, True
			ubah = True
	if ubah:
		sidebar.save(ignore_permissions=True)
