"""The Data Kendaraan desktop icon was labelled "Vehicle Data", but Frappe's `DesktopIcon.is_permitted` looks the
icon's sidebar up by the icon's own label (`workspace_sidebar_item[label.lower()]`), so it never found the sidebar
"Data Kendaraan" and hid the icon from everyone (Abel 2026-11-16). The icon is now `desktop_icon/data_kendaraan.json`,
labelled like its sidebar; this drops the old record, which migrate does not remove. Desktop Icon is not replicated."""

import frappe


def execute():
	if frappe.db.exists("Desktop Icon", "Vehicle Data"):
		frappe.delete_doc("Desktop Icon", "Vehicle Data", force=True, ignore_permissions=True)
	frappe.cache.delete_key("desktop_icons")
	frappe.cache.delete_key("bootinfo")
