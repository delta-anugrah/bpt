"""Blokir: everything BPT doesn't use is unreachable, for every user including Administrator.

Three layers, all re-applied on every migrate (`terapkan`, from setup.ensure_setup):
1. Data. Blocked doctypes get `restrict_to_domain` = an inactive Domain, which drops them from every boot list
   (search bar, New, link "create", Connections, global search, notifications) for everyone (frappe/utils/user.py).
   Blocked reports get `disabled` (frappe/desk/query_report.py refuses them even for Administrator).
2. Server gate (`tolak`, before_request): the Desk endpoints that open, list or write a blocked doctype, report,
   page or workspace answer 403. Lookups ERPNext needs behind the scenes (getdoctype, link search, get_value) stay open.
3. Client (`boot` + public/js/blokir.bundle.js): routes to blocked things show "not found", and buttons and menu items
   named after them are never added.
Escape hatch: `bench --site bpt.localhost set-config -p bpt_buka_semua 1` and migrate lifts all of it; remove it to
block again. It works only in mode tunggal (`bpt_mode` unset); in sumber/salinan it is ignored and `_check` fails.
Console/API reads (frappe.client.get_list, get_value, search) stay open on purpose: ERPNext's own forms need them.
"""

import json
import re
from urllib.parse import unquote

import frappe
from frappe.custom.doctype.property_setter.property_setter import make_property_setter

from bpt.replikasi import konfig, mode, salinan_atau_asing

DOMAIN = "BPT Nonaktif"
# Roles that stay in Permission Manager and the User form's role list (Abel 2026-11-19: ERPNext's own roles read as
# if BPT used them). Frappe's core roles, then bpt's (peran, replikasi.akun, akun_pc, perangkat, replikasi; `_check`
# asserts the constants are here). Every other role nobody holds gets the inactive DOMAIN in `terapkan`.
PERAN_TETAP = frozenset({
	"Administrator", "Guest", "All", "Desk User", "System Manager",
	"Pertamina", "Pertamina MOR", "Admin Pertamina", "Pemilik BPT", "BPT User", "Pemilik SPBE", "SPBE User", "Admin SPBE", "Pemantau SPBE",
	"Paket Max", "PC BPT", "Gate SPBE", "Replikasi BPT",
})
# whole modules nobody at a BPT uses
MODUL = (
	# ERPNext: buying, selling, accounting, taxes, HR-ish setup, and the Manufacturing/Stock parts BPT doesn't use
	"Accounts", "Assets", "Bulk Transaction", "Buying", "Communication", "CRM", "EDI", "ERPNext Integrations",
	"Maintenance", "Manufacturing", "Portal", "Projects", "Quality Management", "Regional", "Selling", "Setup",
	"Stock", "Subcontracting", "Support", "Telephony", "Utilities",
	# Frappe admin tools (Jesse 2026-10-18: only System and Users stay)
	"Automation", "Custom", "Integrations", "Website", "Workflow",
)
# sidebars (and their icons) that stay; every other sidebar's doctypes, reports, pages and workspaces are blocked
SIDEBAR_TETAP = (
	"BPT", "SPBE", "Laporan", "Alokasi", "Pengguna", "Developer", "Manufacturing", "Stock", "System", "Users",
)
# The Developer menu (Abel 2026-11-19): our team's tools in one icon and sidebar, System Manager only. A link listed
# here stays only in its modes (an unknown mode keeps none: fail closed); the icon goes with the last link. The pages
# and methods behind them keep their own guards: this is navigation only.
DEVELOPER = "Developer"
DEVELOPER_MODE = {
	# accounts and sign-ins, from Frappe's Users sidebar, which no boot carries any more (Abel 2026-12-26)
	"User": ("tunggal", "sumber", "salinan"),
	"Activity Log": ("tunggal", "sumber", "salinan"),
	"setelan-akses": ("tunggal", "sumber"),  # feature switches per role (bpt/akses.py); the copy has its own Pengguna screen
	"kunci-api": ("tunggal", "sumber"),  # the API keys (bpt/kunci_api.py); the copy runs none of their features
	"Setelan Kamera": ("tunggal", "sumber"),
	"Baca Kamera": ("tunggal", "sumber"),
	"uji-model": ("tunggal", "sumber"),  # up to 10 panoramas through several models (bpt/uji_model.py), where the keys live
	"Retest Demo": ("tunggal",),
	"SPBE Demo": ("tunggal",),
	"bengkel": ("sumber",),
	"Company": ("tunggal", "sumber"),  # the package, also on the cloud's Lokasi page (Abel 2026-12-27); the copy has none
	"pantau-spbe": ("tunggal", "sumber"),  # one SPBE's day (bpt/pantau.py); the copy has no gate events
	"Perangkat Lokasi": ("sumber",),  # a PC registers on the cloud only (Abel 2026-11-19)
	"Status Replikasi": ("salinan",),
	"Arsip Replikasi": ("salinan",),
	# the server's own state, from Frappe's System sidebar (the rest of it stays reachable by the search)
	"System Health Report": ("tunggal", "sumber", "salinan"),
	"Error Log": ("tunggal", "sumber", "salinan"),
	"RQ Job": ("tunggal", "sumber", "salinan"),
	"Scheduled Job Type": ("tunggal", "sumber", "salinan"),
}
# never blocked, even inside a blocked module or sidebar
BOLEH = {
	# what BPT works with
	"Plant Floor", "Workstation", "Workstation Type", "Downtime Entry", "Item", "Warehouse", "Stock Entry",
	"Stock Ledger Entry", "Delivery Note", "Customer",
	# masters behind mandatory links on those forms
	"Company", "Currency", "Price List", "UOM", "Item Group", "Customer Group", "Territory", "Stock Entry Type",
	"Address", "Contact", "Country", "Address Template",
	# Desk itself: workspaces, sidebars, icons, the BPT number cards and the bell (judged per record by the gate)
	"Workspace", "Workspace Sidebar", "Desktop Icon", "Number Card", "Notification Log",
}
# Frappe admin tools outside any sidebar (Core, Desk, Email, Printing): blocked too, only System and Users stay
ADMIN = {
	"Domain", "Domain Settings", "Document Naming Rule", "Document Naming Settings", "Package", "Package Import",
	"Package Release", "Translation", "Navbar Settings", "Global Search Settings", "Desktop Settings", "Desktop Layout",
	"Form Tour", "Module Onboarding", "Onboarding Step", "Custom HTML Block", "Custom Role", "Audit Trail",
	"Prepared Report", "Submission Queue", "Success Action", "Installed Applications", "Print Style", "Print Heading",
	"Network Printer Settings", "Print Format Field Template", "Email Rule", "Email Group", "Email Template",
	"Email Domain", "Email Queue", "Unhandled Email", "Auto Email Report", "Document Follow", "Kanban Board",
	"Calendar View", "List View Settings", "Data Import", "Data Export", "Bulk Update",
	"Deleted Document", "Server Script", "Client Script", "Dashboard", "Dashboard Chart",
	# the rest of Core, Desk, Email and Printing outside the kept sidebars (sweep 2026-10-21)
	"Custom DocPerm", "Data Import Log", "Document Share Key", "Language", "Module Profile", "Permission Type",
	"Role Permission for Page and Report", "Role Profile", "Role Replication", "Session Default Settings", "User Group",
	"User Invitation", "User Type", "Console Log", "Dashboard Chart Source", "Event", "Note", "Sidebar Item Group",
	"Email Flag Queue", "Email Group Member", "Email Unsubscribe", "Gender", "Salutation",
}
# Frappe infrastructure behind the kept forms (timeline, attachments, assignments, tags, saved filters, print, the
# navigation history): their own screens are blocked, the data and the methods the forms call stay
LAYAR = {
	"Comment", "Version", "File", "ToDo", "Tag", "Tag Link", "DocShare", "List Filter", "Route History",
	"Changelog Feed", "Letter Head",
	"Dashboard Settings",  # a user's chart layout: every workspace with a chart reads (and first makes) it
}
LAPORAN_ADMIN = {"Database Storage Usage By Tables", "Document Share Report", "Prepared Report Analytics",
	"Addresses And Contacts", "User Doctype Permissions", "Permitted Documents For User"}
LAPORAN_BOLEH = {"Stock Projected Qty", "Stock Ledger", "Downtime Analysis"}
HALAMAN_BOLEH = {"bpt-live", "desktop", "permission-manager", "print", "setup-wizard"}

# fields, sections and tabs on the kept forms that belong to blocked modules (none is mandatory)
SEMBUNYI = {
	"Delivery Note": (
		"accounting_dimensions_section", "cost_center", "project", "taxes_section", "tax_category", "shipping_rule",
		"taxes_and_charges", "taxes", "sec_tax_breakup", "pricing_rule_details", "transporter_info",
		"customer_po_details", "sales_team_section_break", "section_break1", "subscription_section", "incoterm",
		"named_place", "inter_company_reference", "territory", "terms_tab", "tc_name", "utm_analytics_section",
		"currency_and_price_list",  # currency and price list are mandatory but default to IDR / Standard Selling
		"scan_barcode",  # a BPT has no item barcodes; typing there called scan_barcode, refused (demo 2026-12-09)
	),
	"Delivery Note Item": (
		"quality_inspection", "item_tax_template", "project", "material_request", "against_sales_order",
		"against_sales_invoice", "expense_account", "cost_center",
	),
	"Stock Entry": (
		"work_order", "inspection_required", "from_bom", "bom_no", "bom_info_section", "apply_putaway_rule",
		"additional_costs_section", "supplier_info_tab", "accounting_dimensions_section", "project",
		"reference_details_section", "pick_list", "purchase_order", "job_card",
	),
	"Stock Entry Detail": ("quality_inspection", "project", "putaway_rule", "expense_account", "cost_center"),
	"Item": (
		"opening_stock", "standard_rate",  # both silently create records in blocked modules
		"is_fixed_asset", "asset_category", "brand", "allow_alternative_item", "variants_section", "accounting",
		"purchasing_tab", "sales_details", "item_tax_section_break", "quality_tab", "manufacturing", "reorder_section",
	),
	"Customer": (
		"lead_name", "opportunity_name", "prospect_name", "account_manager", "default_bank_account",
		"default_currency", "default_price_list", "is_internal_customer", "represents_company", "companies",
		"tax_tab", "accounting_tab", "sales_team_tab", "settings_tab", "portal_users_tab", "more_info_tab",
		"customer_group", "territory",  # defaulted in Selling Settings below
	),
	"Warehouse": (
		"account", "customer", "warehouse_type", "default_in_transit_warehouse",
		"is_rejected_warehouse", "parent_warehouse", "is_group",  # one gudang per BPT (stok.py): no tree
	),
	"Company": (
		"accounts_tab", "accounts_closing_tab", "buying_and_selling_tab", "stock_tab", "dashboard_tab",
		# BPT keeps the name, abbreviation, currency, country, package and contact (Abel 2026-11-19)
		"is_group", "default_holiday_list", "default_letter_head", "tax_id", "domain", "date_of_establishment",
		"parent_company", "reporting_currency", "date_of_incorporation", "date_of_commencement", "fax",
		"company_description", "registration_info", "registration_details",
	),
	"Workstation": ("over_heads", "workstation_costs", "holiday_list", "dashboard_tab", "disabled"),  # Job Cards tab; disabled crashes ERPNext's status broadcast
}

# methods of blocked doctypes, pages and reports (`<app>.<module>.doctype|page|report.<name>.…`) the kept screens call;
# checked by a crawl of every kept list, form and report as Administrator and each role (2026-10-21)
METODE_BOLEH = {
	"frappe.core.doctype.prepared_report.prepared_report.get_reports_in_queued_state",  # the query report page
	"frappe.core.doctype.prepared_report.prepared_report.make_prepared_report",
	"frappe.core.doctype.prepared_report.prepared_report.delete_prepared_reports",
	"frappe.core.doctype.submission_queue.submission_queue.get_latest_submissions",  # every submittable form
	"frappe.desk.doctype.bulk_update.bulk_update.submit_cancel_or_update_docs",  # list bulk edit; judged per record
	"frappe.integrations.doctype.google_settings.google_settings.get_file_picker_settings",  # the attach dialog
	"frappe.integrations.doctype.geolocation_settings.geolocation_settings.autocomplete",  # address autocomplete
	# the notifications panel's Events tab, on every Desk start; Event is blocked, so there are none and it returns []
	"frappe.desk.doctype.event.event.get_events",
	"frappe.core.doctype.server_script.server_script.get_autocompletion_items",  # System Console's editor (System Manager)
	# the DO and Stock Entry forms (transaction.js, utils.js), Company and Stock Entry onload
	"erpnext.accounts.doctype.accounting_dimension.accounting_dimension.get_dimensions",
	"erpnext.accounts.doctype.pricing_rule.pricing_rule.apply_pricing_rule",
	"erpnext.accounts.doctype.pricing_rule.pricing_rule.remove_pricing_rule_for_item",
	"erpnext.accounts.doctype.pricing_rule.pricing_rule.remove_pricing_rules",
	"erpnext.stock.doctype.stock_settings.stock_settings.get_enable_stock_uom_editing",
	"erpnext.stock.doctype.inventory_dimension.inventory_dimension.get_inventory_dimensions",
	"erpnext.stock.doctype.stock_reservation_entry.stock_reservation_entry.get_stock_reservation_entries_for_voucher",
	"erpnext.manufacturing.doctype.manufacturing_settings.manufacturing_settings.is_material_consumption_enabled",
	"erpnext.setup.doctype.transaction_deletion_record.transaction_deletion_record.is_deletion_doc_running",
	"erpnext.setup.doctype.terms_and_conditions.terms_and_conditions.get_terms_and_conditions",
	"erpnext.accounts.doctype.account.chart_of_accounts.chart_of_accounts.get_charts_for_country",  # Company form
}
# Desk writes nobody at a BPT makes (Jesse's number cards and reports are fixtures): refused for everyone
TULIS_TOLAK = (
	"frappe.desk.doctype.number_card.number_card.create_number_card",
	"frappe.desk.doctype.number_card.number_card.add_card_to_dashboard",
	"frappe.desk.reportview.save_report", "frappe.desk.reportview.delete_report",
	"frappe.desk.listview.set_list_settings",
	# the menus are fixtures too: Frappe lets any Desk user rewrite them (Desk User holds write, save_page saves with
	# ignore_permissions), so an operator could empty or repoint everyone's menu (leak hunt 2026-12-25; `boleh_menu`)
	"frappe.desk.doctype.workspace.workspace.new_page", "frappe.desk.doctype.workspace.workspace.save_page",
	"frappe.desk.doctype.workspace.workspace.update_page",
	"frappe.desk.doctype.workspace_sidebar.workspace_sidebar.add_sidebar_items",
	# file bytes by File name past the File permission hooks (cctv.boleh_foto, BerkasKunci): zip_files checks only the
	# attached record's read, email.make attaches any File to a mail. BPT uses neither (leak hunt 2026-12-21, gate photos)
	# (by `kanonik` name: frappe.core.api.file.zip_files is file.py's function imported)
	"frappe.core.doctype.file.file.zip_files", "frappe.core.api.file.zip_files",
	"frappe.core.doctype.communication.email.make",
)

# endpoints the gate checks: exact method names, or a module when it ends in "."
VIEW = (
	"frappe.desk.form.load.getdoc", "frappe.desk.form.load.get_docinfo", "frappe.desk.form.save.",
	"frappe.desk.reportview.", "frappe.desk.listview.", "frappe.desk.treeview.", "frappe.desk.calendar.get_events",
	"frappe.desk.query_report.", "frappe.desk.desk_page.getpage", "frappe.desk.desktop.get_desktop_page",
	"frappe.client.insert", "frappe.client.insert_many", "frappe.client.save", "frappe.client.submit", "frappe.client.cancel",
	"frappe.client.delete", "frappe.client.set_value", "frappe.client.rename_doc", "frappe.client.bulk_update",
	"frappe.model.rename_doc.", "run_doc_method", "runserverobj", "frappe.handler.run_doc_method",
	"frappe.www.printview.", "frappe.utils.print_format.", "frappe.website.doctype.web_form.web_form.",
	"frappe.www.list.", "frappe.desk.doctype.number_card.number_card.get_result", "frappe.utils.weasyprint.",
	"frappe.desk.doctype.bulk_update.bulk_update.submit_cancel_or_update_docs",
)
LIJST = ("frappe.desk.reportview.", "frappe.desk.listview.")  # list views: infra doctypes refused outright
# the Desk views of a doctype (LAYAR doctypes are refused only here, their data stays reachable for the forms)
LAYAR_VIEW = ("frappe.desk.reportview.", "frappe.desk.listview.", "frappe.desk.form.load.getdoc", "frappe.desk.calendar.",
	"frappe.www.printview.", "frappe.utils.print_format.", "frappe.www.list.", "frappe.utils.weasyprint.")
# portal and website pages nobody at a BPT opens (ERPNext's portal lists, Website module): refused for everyone
WEB_TOLAK = ("/project", "/rfq", "/supplier-quotations", "/purchase-orders", "/purchase-invoices", "/quotations",
	"/orders", "/invoices", "/shipments", "/issues", "/addresses", "/timesheets", "/material-requests", "/support",
	"/contact", "/about", "/me", "/blog", "/newsletters", "/projects", "/third_party_apps", "/list")
# methods that call another whitelisted method named in the request (`method`): that one is judged too
PERANTARA = ("frappe.model.mapper.make_mapped_doc", "frappe.model.mapper.map_docs")
# On the on-prem copy (mode salinan) stock, DOs and their masters are shut too: nothing there writes them (spec §7)
SALINAN_TUTUP = ("Delivery Note", "Stock Entry", "Warehouse", "Customer", "Item", "Bin", "Stock Ledger Entry")
# and the stock reports, which read only Bin/Stock Ledger Entry (never pulled, so always empty there), plus the Stock
# icon. Frappe's Users icon goes too: it reads "Pengguna" beside Admin Pertamina's own (Abel 2026-10-28)
SALINAN_LAPORAN = ("Stock Projected Qty", "Stock Ledger")
SALINAN_IKON = ("Stock", "Users")
# The Pengguna screens, each in its own modes: Admin Pertamina's on the copy (`akun._jaga_admin`), the
# owner's on the cloud (`akun_pemilik._jaga`, Abel 2026-10-29). A page is blocked in every other mode (a
# typo too); the "Pengguna" sidebar and icon exist only in `MODE_PENGGUNA` and leave the boot elsewhere
# (`_pangkas`). The methods refuse by mode themselves.
# The Bengkel page (`bpt/bengkel.py`, Abel 2026-11-06) is our team's on the cloud: it registers bengkels and
# their owners and PCs, so it shares the sumber mode with the owner's screen; since 2026-11-19 it sits in the Developer
# sidebar, so only `HALAMAN_PENGGUNA` decide whether the Pengguna icon shows.
# Since 2026-11-24 (Abel) Admin Pertamina's screen opens on the cloud too, for an Admin Pertamina that Setelan Akses
# lets sign in there (`akun.MODE_ADMIN`).
HALAMAN_MODE = {
	"pengguna-pertamina": ("salinan", "sumber"),
	"pengguna-bengkel": ("sumber",),
	"bengkel": ("sumber",),
	# not a Pengguna page (no HALAMAN_PERAN row): the gate camera live view, the cloud and a dev tunggal site with a relay
	"cctv-gate": ("sumber", "tunggal"),
	"kejadian-gate": ("sumber", "tunggal"),  # nor this one: gate events are not replicated
	"pantau-spbe": ("sumber", "tunggal"),  # nor this one, for the same reason
	"wajah-gagal": ("sumber", "tunggal"),  # nor the failed face scans
}
HALAMAN_PENGGUNA = ("pengguna-pertamina", "pengguna-bengkel")
MODE_PENGGUNA = ("salinan", "sumber")
# who opens each Pengguna page: (the role in the user's own Has Role rows, the modes where Administrator does). Own
# rows, never frappe.get_roles: Administrator holds every role and would see the owner's screen, which refuses it. On
# the cloud Administrator keeps the bench (and Setelan Akses), so Admin Pertamina's screen stays out of its boot there.
HALAMAN_PERAN = {
	"pengguna-pertamina": (("Admin Pertamina",), ("salinan",)),
	"pengguna-bengkel": (("Pemilik BPT", "Pemilik SPBE"), ()),  # an SPBE's owner too (Abel 2026-12-07)
	"bengkel": (("System Manager",), ("sumber",)),
}
PENGGUNA = "Pengguna"  # the sidebar and the desktop icon
SALINAN_METODE = ("frappe.core.doctype.user.user.sign_up",)  # no sign-up: accounts are made by Admin Pertamina
# Frappe's web reset of another user's OTP (the User form's "Reset OTP Secret", System Manager): wherever the OTP is
# required a reset is bench only (`akun.reset_otp`) or on a screen that judges its target, and this one let a System
# Manager clear a peer's phone, then set a password and enrol its own (leak hunt 2026-12-16)
TUNGGAL_METODE = ("frappe.twofactor.reset_otp_secret",)
INFRA = {"Workspace", "Workspace Sidebar", "Number Card", "Desktop Icon"}
BACA = {"read", "select", "report", "export", "print", "email"}


def boleh_menu(doc, ptype=None, user=None) -> bool:
	"""has_permission of Workspace, Workspace Sidebar and Desktop Icon (hooks.py): only a System Manager changes a menu,
	however the write comes (REST, frappe.client, savedocs, rename); Frappe's own DocPerm gives every Desk user write."""
	return (ptype or "read") in BACA or "System Manager" in frappe.get_roles(user)


def buka() -> bool:
	# Only on a standalone site: on a source or copy one config key would lift every block (spec §15 no. 12).
	return bool(konfig("bpt_buka_semua")) and mode() == "tunggal"


def _sidebar_links(tetap: bool) -> dict[str, set]:
	"""What the kept (or the hidden) sidebars link to, by link type."""
	op = "in" if tetap else "not in"
	out = {"DocType": set(), "Report": set(), "Page": set(), "Workspace": set()}
	for t, to in frappe.get_all(
		"Workspace Sidebar Item",
		filters={"parent": (op, SIDEBAR_TETAP), "parenttype": "Workspace Sidebar", "type": "Link"},
		fields=["link_type", "link_to"],
		as_list=True,
	):
		if t in out and to:
			out[t].add(to)
	return out


def hitung() -> dict[str, list]:
	"""The blocked doctypes, reports, pages and workspaces, from the current DB."""
	tetap, hilang = _sidebar_links(True), _sidebar_links(False)
	boleh = BOLEH | tetap["DocType"] | set(frappe.get_all("DocType", filters={"module": "BPT"}, pluck="name"))
	doctype = (
		set(frappe.get_all("DocType", filters={"module": ("in", MODUL), "istable": 0}, pluck="name"))
		| hilang["DocType"]
		| ADMIN
	) - boleh
	doctype -= set(frappe.get_all("DocType", filters={"istable": 1, "name": ("in", list(doctype) or [""])}, pluck="name"))
	boleh_lap = LAPORAN_BOLEH | tetap["Report"]
	# a report someone makes later is judged by its doctype only, not by the module it lands in
	report = {
		r.name
		for r in frappe.get_all("Report", fields=["name", "module", "ref_doctype", "is_standard"])
		if (r.is_standard == "Yes" and r.module in MODUL) or r.ref_doctype in doctype or r.ref_doctype in LAYAR
		or r.name in hilang["Report"]
	} | LAPORAN_ADMIN
	report -= boleh_lap
	page = (
		set(frappe.get_all("Page", filters={"module": ("in", MODUL)}, pluck="name"))
		| hilang["Page"]
		| {"dashboard-view", "backups", "print-format-builder", "print-format-builder-beta", "workflow-builder"}
	) - HALAMAN_BOLEH - tetap["Page"]
	# public workspaces only; a user's private workspace stays theirs
	workspace = set(frappe.get_all("Workspace", filters={"for_user": ("in", ("", None))}, pluck="name"))
	workspace -= tetap["Workspace"] | {"BPT"}
	sidebar = set(frappe.get_all("Workspace Sidebar", filters={"title": ("not in", SIDEBAR_TETAP)}, pluck="name"))
	layar = LAYAR - boleh
	return {
		k: sorted(v)
		for k, v in dict(doctype=doctype, report=report, page=page, workspace=workspace, sidebar=sidebar, layar=layar).items()
	}


def _salinan(b: dict[str, list]) -> dict[str, list]:
	"""`b` plus what the mode shuts. Applied on top of the cached set, so a mode change never needs a cache
	clear. An unknown mode fails closed: it shuts what a copy shuts AND keeps both Pengguna screens blocked.
	"""
	m = mode()
	b = {**b, "page": sorted(set(b["page"]) | {p for p, di in HALAMAN_MODE.items() if m not in di})}
	if m not in MODE_PENGGUNA:
		b["sidebar"] = sorted(set(b["sidebar"]) | {PENGGUNA})
	if salinan_atau_asing():
		b = {
			**b,
			"doctype": sorted(set(b["doctype"]) | set(SALINAN_TUTUP)),
			"report": sorted(set(b["report"]) | set(SALINAN_LAPORAN)),
		}
	return b


def peran_tersembunyi() -> list[str]:
	"""Roles to hide: not in PERAN_TETAP and held by no user other than Administrator and System Managers (a role
	someone else holds stays visible, so it can be reviewed and taken away). Administrator has a row of every role
	and the setup wizard gives its first System Manager every ERPNext role; both reach everything anyway.
	Nothing while bpt_buka_semua is set."""
	if buka():
		return []
	sm = {"Administrator", "Guest", *frappe.get_all(
		"Has Role", filters={"parenttype": "User", "role": "System Manager"}, pluck="parent"
	)}
	dipegang = set(frappe.get_all(
		"Has Role", filters={"parenttype": "User", "parent": ("not in", sorted(sm))}, pluck="role", distinct=True
	))
	return sorted(r for r in frappe.get_all("Role", pluck="name") if r not in PERAN_TETAP and r not in dipegang)


def _sembunyikan_peran():
	"""Only the display: Permission Manager and User.get_all_roles skip a role restricted to an inactive domain.
	Its DocPerms and Has Role rows stay; deleting would not last, since Frappe recreates a role named in a DocType's
	permissions on every DocType sync (make_module_and_roles)."""
	role = frappe.qb.DocType("Role")
	frappe.qb.update(role).set(role.restrict_to_domain, None).where(role.restrict_to_domain == DOMAIN).run()
	sembunyi = peran_tersembunyi()
	if sembunyi:
		frappe.qb.update(role).set(role.restrict_to_domain, DOMAIN).where(role.name.isin(sembunyi)).run()


def _cek_peran():
	"""ERPNext's unused roles are hidden, bpt's and Frappe's core ones and any held role stay (called by _check)."""
	from frappe.core.doctype.user.user import get_all_roles

	from bpt import akun_pc, peran, perangkat, replikasi
	from bpt.replikasi import akun

	kode = {*peran.PERAN_BPT, *peran.PERAN_SPBE, peran.PEMANTAU_SPBE, peran.MAX, akun.ADMIN, akun_pc.PERAN, perangkat.PERAN_SPBE, replikasi.PERAN}
	assert kode <= PERAN_TETAP, f"add {kode - PERAN_TETAP} to blokir.PERAN_TETAP"
	sembunyi = set(peran_tersembunyi())
	assert not sembunyi & PERAN_TETAP
	ada = set(frappe.get_all("Role", filters={"restrict_to_domain": DOMAIN}, pluck="name"))
	assert ada == sembunyi, f"run migrate (blokir.terapkan): {sorted(ada ^ sembunyi)[:5]}"
	tampil = set(get_all_roles())
	assert not tampil & sembunyi and {peran.PEMILIK, peran.OPERATOR} <= tampil, "role list after hiding"


def blokir() -> dict[str, list]:
	"""The blocked set, cached; empty while bpt_buka_semua is set."""
	if buka():
		return {"doctype": [], "report": [], "page": [], "workspace": [], "sidebar": [], "layar": []}
	return _salinan(frappe.cache.get_value("bpt_blokir", generator=hitung))


def _kecil() -> dict[str, set]:
	"""blokir() lowercased: Frappe and MariaDB resolve names case-insensitively."""
	return {k: {n.lower() for n in v} for k, v in blokir().items()}


def terapkan():
	"""Apply (or, with bpt_buka_semua, lift) the domain flags and report switches. Idempotent."""
	if not frappe.db.exists("Domain", DOMAIN):
		frappe.get_doc({"doctype": "Domain", "domain": DOMAIN}).insert(ignore_permissions=True)
	frappe.cache.delete_value(["bpt_blokir", "bpt_blokir_skrip"])
	b = {"doctype": [], "report": []} if buka() else _salinan(hitung())
	dt = frappe.qb.DocType("DocType")
	frappe.qb.update(dt).set(dt.restrict_to_domain, None).where(dt.restrict_to_domain == DOMAIN).run()
	if b["doctype"]:
		frappe.qb.update(dt).set(dt.restrict_to_domain, DOMAIN).where(dt.name.isin(b["doctype"])).run()
	_sembunyikan_peran()
	# reports: only ever re-enable the ones we switched off
	mati = set(frappe.parse_json(frappe.db.get_default("bpt_laporan_mati") or "[]"))
	nyala = sorted(mati - set(b["report"]))
	if nyala:
		frappe.db.set_value("Report", {"name": ("in", nyala)}, "disabled", 0, update_modified=False)
	baru = frappe.get_all("Report", filters={"name": ("in", b["report"] or [""]), "disabled": 0}, pluck="name")
	if baru:
		frappe.db.set_value("Report", {"name": ("in", baru)}, "disabled", 1, update_modified=False)
	frappe.db.set_default("bpt_laporan_mati", frappe.as_json(sorted((mati - set(nyala)) | set(baru))))
	# ticking the domain in Domain Settings would bring every blocked doctype back
	if frappe.db.exists("Has Domain", {"parent": "Domain Settings", "domain": DOMAIN}):
		frappe.db.delete("Has Domain", {"parent": "Domain Settings", "domain": DOMAIN})
		frappe.cache.delete_value("active_domains")
	# portal web forms of blocked doctypes (Issue, Task...): unpublished, and only ours republished
	wf_mati = set(frappe.parse_json(frappe.db.get_default("bpt_webform_mati") or "[]"))
	wf_blok = set(frappe.get_all("Web Form", filters={"doc_type": ("in", b["doctype"] or [""])}, pluck="name"))
	for wf in wf_mati - wf_blok:
		frappe.db.set_value("Web Form", wf, "published", 1, update_modified=False)
	wf_baru = set(frappe.get_all("Web Form", filters={"name": ("in", list(wf_blok) or [""]), "published": 1}, pluck="name"))
	for wf in wf_baru:
		frappe.db.set_value("Web Form", wf, "published", 0, update_modified=False)
	frappe.db.set_default("bpt_webform_mati", frappe.as_json(sorted((wf_mati & wf_blok) | wf_baru)))
	frappe.cache.delete_value(["bpt_blokir", "bpt_blokir_skrip"])


def rapikan_form():
	"""The kept forms without the parts of blocked modules, and no background job creating records in them."""
	for dt, fields in SEMBUNYI.items():
		meta = frappe.get_meta(dt)
		for f in fields:
			if meta.get_field(f) and not meta.get_field(f).hidden:
				make_property_setter(dt, f, "hidden", 1, "Check", validate_fields_for_doctype=False)
	make_property_setter("Delivery Note", None, "allow_auto_repeat", 0, "Check", for_doctype=True)
	# the timeline's "New Event" (Event is blocked)
	if frappe.get_meta("Customer").allow_events_in_timeline:
		make_property_setter("Customer", None, "allow_events_in_timeline", 0, "Check", for_doctype=True)
	# a customer made by bpt.pelanggan has a random ID: every link to one shows its name
	if not frappe.get_meta("Customer").show_title_field_in_link:
		make_property_setter("Customer", None, "show_title_field_in_link", 1, "Check", for_doctype=True)
	# hidden on Customer, so they get field defaults (Selling Settings only fills them in the form)
	for field, value in {"customer_group": "Commercial", "territory": "Indonesia"}.items():
		if frappe.get_meta("Customer").get_field(field).default != value:
			make_property_setter("Customer", field, "default", value, "Text", validate_fields_for_doctype=False)
	for doctype, values in {
		"Selling Settings": {"customer_group": "Commercial", "territory": "Indonesia"},
		"Stock Settings": {"auto_indent": 0},  # would create Material Requests at reorder level
	}.items():
		for field, value in values.items():
			if frappe.db.get_single_value(doctype, field) != value and (
				not isinstance(value, str) or frappe.db.exists(frappe.get_meta(doctype).get_field(field).options, value)
			):
				frappe.db.set_single_value(doctype, field, value)
	# DO PDFs: wkhtmltopdf isn't installed here; Frappe's Chrome renderer is
	if frappe.db.get_single_value("Print Settings", "pdf_generator") != "chrome":
		frappe.db.set_single_value("Print Settings", "pdf_generator", "chrome")
	frappe.db.set_value("Print Format", {"pdf_generator": "wkhtmltopdf"}, "pdf_generator", "chrome", update_modified=False)
	# its "Page X of Y" footer is cloned per page and merged by index, which breaks on a DO's ~40 pages (IndexError in
	# pdf_merge.py), so no DO could be downloaded; without it a 1,100-cylinder DO renders in about a second
	if frappe.db.get_single_value("Print Settings", "repeat_header_footer"):
		frappe.db.set_single_value("Print Settings", "repeat_header_footer", 0)
	for name in ("Material Request Receipt Notification", "Notification for new fiscal year"):
		if frappe.db.get_value("Notification", name, "enabled"):
			frappe.db.set_value("Notification", name, "enabled", 0)
	# a chart on a kept workspace (Users: "Login") loads a Dashboard Chart, which is blocked: a dialog on every visit
	tutup = set(blokir()["workspace"])
	for ws in set(frappe.get_all("Workspace Chart", filters={"parenttype": "Workspace"}, pluck="parent")) - tutup:
		isi = [b for b in frappe.parse_json(frappe.db.get_value("Workspace", ws, "content") or "[]") if b.get("type") != "chart"]
		frappe.db.set_value("Workspace", ws, "content", frappe.as_json(isi, indent=None), update_modified=False)
		frappe.db.delete("Workspace Chart", {"parenttype": "Workspace", "parent": ws})


def panggilan() -> tuple[str, str, dict]:
	"""What this request runs, resolved the way Frappe resolves it (frappe/app.py, frappe/api), so that no spelling of
	a path gets past the gates (sweep 2026-10-21). Returns (kind, name, args):
	- ("method", dotted name, args): `cmd`, /api/method/…, /api/v2/method/…. v1 drops everything after a "/",
	  v2 turns /method/<doctype>/<method> into the controller's module, and a method an override points to (our own
	  bpt.peran.laporan, …) counts as the method it overrides.
	- ("api", endpoint, args): the REST endpoints (document_list, read_doc, execute_doc_method, …) with their
	  doctype, name and method; ("api", "", {}) for a path Frappe won't route either.
	- ("web", path, {}): anything else, lowercased, without trailing slashes."""
	fd, req = frappe.form_dict, frappe.request
	if fd.get("cmd"):  # Frappe dispatches on cmd before the path
		return "method", kanonik(str(fd.cmd)), {}
	if not req.path.startswith("/api/"):
		return "web", req.path.rstrip("/").lower() or "/", {}
	from frappe.api import API_URL_MAP

	try:
		endpoint, args = API_URL_MAP.bind_to_environ(req.environ).match()
	except Exception:
		return "api", "", {}
	nama = getattr(endpoint, "__name__", "")
	if nama == "handle_rpc_call":
		m = str(args.get("method") or "").split("/")[0]
		if args.get("doctype"):
			from frappe.modules.utils import load_doctype_module

			try:
				m = load_doctype_module(args["doctype"]).__name__ + "." + m
			except Exception:
				return "api", "", args  # Frappe fails on it too
		return "method", kanonik(m), args
	if nama == "<lambda>":  # v2 /method/run_doc_method
		return "method", "run_doc_method", args
	return "api", nama, args


def kanonik(method: str) -> str:
	"""The name a method is judged by: where its function is defined, so every alias of it (frappe.client.search_widget
	is frappe.desk.search.search_widget, a doctype controller re-exporting a helper, …) is the same method. A method
	an override points to counts as the one it overrides. An alias of an overridden method would run the original
	without our checks (overrides go by name), so it becomes "!", which the gate refuses."""
	m = method.strip()
	ganti = frappe.get_hooks("override_whitelisted_methods") or {}
	for asal, ke in ganti.items():
		if m in (ke if isinstance(ke, list) else [ke]):
			return asal
	if "." not in m:  # Frappe's own short names (run_doc_method, runserverobj, logout, …)
		return m
	try:
		fn = frappe.get_attr(m)
	except Exception:
		return m  # Frappe can't run it either
	fn = getattr(fn, "__func__", fn)
	nama = f"{getattr(fn, '__module__', None)}.{getattr(fn, '__name__', None)}"
	if "None" in nama.split("."):
		return m
	return "!" if nama != m and nama in ganti else nama


def dalam(method: str) -> str | None:
	"""The method a go-between (`PERANTARA`) is asked to call, judged like a direct call."""
	inner = frappe.form_dict.get("method")
	return kanonik(str(inner)) if method in PERANTARA and inner else None


def _docs() -> list[dict]:
	fd = frappe.form_dict
	doc = fd.get("doc") or fd.get("docs")
	if isinstance(doc, str):
		doc = frappe.parse_json(doc) if doc.lstrip()[:1] in "[{" else None
	return [d for d in (doc if isinstance(doc, list) else [doc]) if isinstance(d, dict)]


def _record(doctype: str, name: str | None) -> tuple[str, str | None]:
	"""Desk records that stand for something else are judged by what they stand for."""
	if not name:
		return "doctype", doctype
	if doctype == "Report":  # the report page loads its Report doc
		return "report", name
	if doctype == "Workspace":
		return "workspace", name
	if doctype == "Workspace Sidebar":
		return "sidebar", name
	if doctype == "Number Card":
		return "doctype", frappe.db.get_value("Number Card", name, "document_type") or doctype
	return "doctype", doctype


def _target(method: str) -> list[tuple[str, str | None]]:
	"""Every (kind, name) a Desk call is about."""
	fd = frappe.form_dict
	if method.startswith("frappe.desk.query_report."):
		return [("report", fd.get("report_name"))]
	if method == "frappe.desk.desk_page.getpage":
		return [("page", fd.get("name"))]
	if method == "frappe.desk.desktop.get_desktop_page":
		return [("workspace", (frappe.parse_json(fd.get("page") or "{}") or {}).get("name"))]
	if method.startswith("frappe.website.doctype.web_form.web_form."):
		wf = fd.get("web_form") or fd.get("web_form_name")
		return [("doctype", wf and frappe.db.get_value("Web Form", wf, "doc_type")), ("doctype", fd.get("doctype"))]
	docs = _docs()
	if method.endswith("number_card.get_result"):  # a card passed whole is judged by what it counts
		return [("doctype", d.get("document_type")) for d in docs] + [_record(d.get("doctype"), d.get("name")) for d in docs]
	if docs:  # the doctype inside the doc wins over any stray top-level one
		return [_record(d.get("doctype"), d.get("name")) for d in docs]
	doctype = fd.get("doctype") or fd.get("dt")
	if not doctype and isinstance(fd.get("doc"), str):  # printview.get_html_and_style(doc=<doctype>, name=…)
		doctype = fd.get("doc")
	if isinstance(doctype, str) and doctype.lstrip().startswith("{"):  # download_multi_pdf: {doctype: [names]}
		return [("doctype", d) for d in frappe.parse_json(doctype)]
	if method.startswith(LIJST) and doctype in INFRA:
		return [("doctype", "*")]
	return [_record(doctype, fd.get("name") or fd.get("docname") or fd.get("dn"))]


def _modul(method: str) -> list[tuple[str, str]]:
	"""The doctype, page or report a method's module belongs to: frappe.desk.doctype.kanban_board.kanban_board.x ->
	("doctype", "kanban_board"). Doctypes count for every app (an ERPNext helper of a blocked doctype is that
	doctype's), pages and reports too."""
	seg = method.split(".")
	return [(seg[i], seg[i + 1]) for i in range(len(seg) - 2) if seg[i] in ("doctype", "page", "report")]


def _ditolak(*_):
	frappe.throw("Modul ini tidak dipakai di BPT.", frappe.PermissionError)


def tolak(*args, **kwargs):
	"""before_request: refuse Desk views, prints, exports and writes of anything blocked (403), however the request
	spells it (`panggilan`)."""
	if not getattr(frappe.local, "request", None):
		return
	# Frappe-Authorization-Source makes validate_auth look an API key up in another DocType (and take its `user`);
	# a DocType without api_key answers 500. BPT keeps keys on User only, so refuse it first, in every mode and
	# before the escape hatch (`buka`): this runs before validate_auth.
	if (frappe.get_request_header("Frappe-Authorization-Source") or "User") != "User":
		_ditolak()
	if buka():
		return
	kind, nama, args = panggilan()
	b = _kecil()
	if kind == "web":
		if any(nama == p or nama.startswith(p + "/") for p in WEB_TOLAK):
			from frappe.website.page_renderers.not_found_page import NotFoundPage
			from werkzeug.exceptions import HTTPException

			raise HTTPException(response=NotFoundPage(nama).render())
		if nama != "/printview":
			return
		kind, nama = "method", "frappe.www.printview."
	if kind == "api":  # REST: the doctype in the path, or in the body (v2 /method/bulk_update, bulk_delete)
		targets = [("doctype", args.get("doctype")), ("doctype", frappe.form_dict.get("doctype"))]
		targets += [("doctype", d.get("doctype")) for d in _docs()]
	else:
		targets = [("doctype", args.get("doctype"))] if args.get("doctype") else []
		for metode in filter(None, (nama, dalam(nama))):
			if metode == "!" or metode.startswith(("frappe.automation.", "frappe.integrations.oauth2.")) or metode in TULIS_TOLAK:
				# an alias of an override; Reminder, Auto Repeat, Assignment Rule; Desk writes nobody makes; the OAuth
				# provider (authorize, get_token, register_client: allow_guest; BPT is never a provider). NOT oauth2_logins,
				# the SSO consumer the on-prem copy uses (a different module, so the trailing dot doesn't catch it).
				_ditolak()
			if metode in SALINAN_METODE and salinan_atau_asing():
				_ditolak()
			if metode in TUNGGAL_METODE and mode() != "tunggal":
				_ditolak()
			if metode not in METODE_BOLEH:
				skrip = _skrip()
				for jenis, x in _modul(metode):
					if skrip[jenis].get(x) in b[jenis]:
						_ditolak()
			if any(metode == v or (v.endswith(".") and metode.startswith(v)) for v in VIEW):
				targets += _target(metode)
			# reportview.get_list is a data read like frappe.client.get_list (open), and every list's Saved Filters menu
			# reads List Filter through it
			if metode.startswith(LAYAR_VIEW) and metode != "frappe.desk.reportview.get_list":
				for k, n in targets:
					if k == "doctype" and n and str(n).lower() in b["layar"]:
						_ditolak()
	for k, n in targets:
		if n and (n == "*" or str(n).lower() in b[k]):
			_ditolak()


def _skrip() -> dict[str, dict]:
	"""scrub(name) -> lowercased name of every blocked doctype, page and report, for `_modul`."""
	def hitung_skrip():
		b = blokir()
		return {k: {frappe.scrub(n): n.lower() for n in b[k]} for k in ("doctype", "page", "report")}

	return frappe.cache.get_value("bpt_blokir_skrip", generator=hitung_skrip)


@frappe.whitelist()
def terhubung(doctype, docname):
	"""Form menu "Show Links" without the records of blocked doctypes or of Frappe infrastructure without screens
	(override of frappe.desk.form.linked_with.get). Filtered before the query: a blocked doctype's permlevel field
	(Voice Call Settings.user) would otherwise abort the whole call with a permission error."""
	from frappe.desk.form.linked_with import get_linked_docs, get_linked_doctypes

	frappe.has_permission(doctype, doc=docname, throw=True)
	b = _kecil()
	blok = b["doctype"] | b["layar"] | {d.lower() for d in INFRA}
	links = {k: v for k, v in get_linked_doctypes(doctype).items() if k.lower() not in blok}
	return get_linked_docs(doctype, docname, links)


@frappe.whitelist()
def cari_tautan(doctype, txt, query=None, filters=None, page_length=10, searchfield=None, reference_doctype=None,
	ignore_user_permissions=False, link_fieldname=None):
	"""Link search (override of frappe.desk.search.search_link) that answers no options, without a message, when the
	user may not read the doctype: a report filter or Link field pointing there (Brand on Stock Projected Qty for an
	owner) would otherwise put Frappe's "Izin tidak cukup" dialog on a kept screen. Nothing is read either way."""
	from frappe.desk.search import search_link

	try:
		# exactly search_link's parameters: Frappe passes an override every request argument its signature names
		return search_link(doctype, txt, query, filters, int(page_length or 10), searchfield, reference_doctype,
			ignore_user_permissions, link_fieldname=link_fieldname)
	except frappe.PermissionError:
		frappe.clear_messages()
		frappe.local.response.pop("exc_type", None)
		return []


@frappe.whitelist()
@frappe.read_only()
def beranda(page):
	"""Override of frappe.desk.desktop.get_desktop_page: a workspace's shortcuts to a doctype this server shuts (the
	copy's stock and DOs, `SALINAN_TUTUP`) are left out. Desk counts a doctype shortcut with a call the gate refuses,
	which put an error dialog on Beranda for Administrator, the one user who sees it on the copy. The blocks of the
	workspace's content that lose their shortcut render empty and the theme hides them."""
	from frappe.desk.desktop import get_desktop_page

	hasil = get_desktop_page(page)
	if isinstance(hasil, dict) and salinan_atau_asing():
		tutup = {n.lower() for n in blokir()["doctype"]}
		baris = hasil.get("shortcuts")
		if isinstance(baris, dict) and isinstance(baris.get("items"), list):
			baris["items"] = [
				i
				for i in baris["items"]
				if not (i.get("type") == "DocType" and str(i.get("link_to") or "").lower() in tutup)
			]
	return hasil


def boot(bootinfo):
	"""extend_bootinfo: the blocked set for the client guard, and blocked things out of the boot lists.
	Cosmetic (the gate is the lock), so it never fails Desk: an error is logged and the lists stay as they are."""
	b = blokir()
	bootinfo.bpt_blokir = b
	if not any(b.values()):
		return
	try:
		_pangkas(bootinfo, b)
	except Exception:
		frappe.log_error("BPT: blokir.boot")


def _sasaran(route: list, halaman: set, lain: set) -> bool:
	"""Whether a route leads to something blocked: a page is its first segment, anything else its second
	(List/Sales Invoice, query-report/General Ledger). The view name itself (List, Report, print) never counts."""
	r = [unquote(x).lower() for x in route if x]
	return bool(r) and (r[0] in {h.lower() for h in halaman} or (len(r) > 1 and r[1] in lain) or (len(r) == 1 and r[0] in lain))


def _pangkas(bootinfo, b):
	dt, rp, pg, ws = (set(b[k]) for k in ("doctype", "report", "page", "workspace"))
	# the search bar's "<Module> Dashboard" (Dashboard is blocked) and "<Doctype> Tree" / calendar entries
	bootinfo.dashboards = []
	layar = set(b.get("layar") or [])
	for key in ("treeviews", "calendars"):
		if bootinfo.get(key):
			bootinfo[key] = [d for d in bootinfo[key] if d not in dt and d not in layar]
	for p in list(bootinfo.get("page_info") or {}):
		if p in pg:
			bootinfo.page_info.pop(p)
	if bootinfo.get("workspaces"):
		bootinfo.workspaces["pages"] = [w for w in bootinfo.workspaces.get("pages") or [] if w.get("name") not in ws]
	user = bootinfo.get("user") or {}
	if user.get("all_reports"):
		user["all_reports"] = {k: v for k, v in user["all_reports"].items() if k not in rp}
	# no "New Company" anywhere (list, link fields): a bengkel comes from the Bengkel page or the seed (Abel 2026-11-19).
	# Frappe's boot reads in_create from tabDocType, not setup's Property Setter, which only covers the form's menu
	if "Company" in (user.get("can_create") or []):
		user["can_create"] = [d for d in user["can_create"] if d != "Company"]
		user["in_create"] = [*(user.get("in_create") or []), "Company"]
	recent = user.get("recent")
	recent = (frappe.parse_json(recent) if isinstance(recent, str) else recent) or []
	if recent:
		user["recent"] = frappe.as_json([r for r in recent if not (isinstance(r, list) and r and r[0] in dt)])
	if bootinfo.get("frequently_visited_links"):  # routes like "List/Sales Invoice/List", "query-report/General Ledger"
		naam = {n.lower() for n in dt | rp | pg | ws}
		bootinfo.frequently_visited_links = [
			v for v in bootinfo.frequently_visited_links
			if not _sasaran(str(v.get("route", "")).split("/"), pg, naam - {n.lower() for n in pg})
		]
	sidebars = bootinfo.get("workspace_sidebar_item") or {}
	# Frappe's System and Users menus go for everyone: their screens stay open, the ones worth a link are in Developer
	tetap = {s.lower() for s in SIDEBAR_TETAP} - {"system", "users"}
	# on the cloud the Pengguna sidebar keeps only the pages this user may open: an owner its operators' screen,
	# our team the Bengkel page (both open in mode sumber, so `_salinan` leaves both in)
	pg = pg | (set(HALAMAN_PERAN) - _halaman_pengguna())
	if not _pengguna_terlihat():
		tetap -= {PENGGUNA.lower()}
		bootinfo.desktop_icons = [
			i for i in bootinfo.get("desktop_icons") or [] if i.get("label") != PENGGUNA
		]
	if salinan_atau_asing():  # an unknown mode drops them too (fail closed, like `_salinan`)
		tetap -= {"stock"}
		bootinfo.desktop_icons = [i for i in bootinfo.get("desktop_icons") or [] if i.get("label") not in SALINAN_IKON]
	if "System Manager" not in frappe.get_roles():
		tetap -= {DEVELOPER.lower()}  # Frappe sends Developer (module BPT) to any BPT reader
	tutup = {"doctype": {n.lower() for n in dt}, "report": {n.lower() for n in rp}, "page": {n.lower() for n in pg}}
	for key in list(sidebars):
		if key not in tetap and (sidebars[key].get("label") or key).lower() not in tetap:
			sidebars.pop(key)
		elif isinstance(sidebars[key].get("items"), list):
			items = sidebars[key]["items"]
			if key == DEVELOPER.lower():
				items = _menurut_mode(items)
			sidebars[key]["items"] = _tanpa_tertutup(items, tutup)
	dev = sidebars.get(DEVELOPER.lower())
	if dev is not None and isinstance(dev.get("items"), list) and not any(
		isinstance(i, dict) and i.get("type") == "Link" for i in dev["items"]
	):
		sidebars.pop(DEVELOPER.lower())
	# SPBE's module is Desk (setup: every account is sent it, peran.boot trims it). The client opens the first sidebar of a
	# DocType's module when none lists it, so the bell's list jumped to SPBE's menu: no module, no jump
	if sidebars.get("spbe"):
		sidebars["spbe"]["module"] = None
	if DEVELOPER.lower() not in sidebars:
		bootinfo.desktop_icons = [i for i in bootinfo.get("desktop_icons") or [] if i.get("label") != DEVELOPER]


def _menurut_mode(items: list) -> list:
	"""The Developer sidebar's links of this mode (`DEVELOPER_MODE`); a link not listed stays."""
	m = mode()
	return [
		i for i in items
		if not (isinstance(i, dict) and i.get("type") == "Link" and m not in DEVELOPER_MODE.get(i.get("link_to"), (m,)))
	]


def _halaman_pengguna() -> set[str]:
	"""The Pengguna pages this user may open in this mode (`HALAMAN_MODE`, `HALAMAN_PERAN`). Any error: none (the
	pages' own roles and the methods' guards are the lock; this only keeps links to a refusal out of the boot)."""
	m = mode()
	try:
		from bpt.replikasi import akun

		user = frappe.session.user
		roles = akun.peran_user(user) if user and user != "Guest" else set()
		boleh = set()
		for p, (peran_hal, admin) in HALAMAN_PERAN.items():
			buka = m in admin if user == "Administrator" else bool(set(peran_hal) & set(roles))
			if buka and m in HALAMAN_MODE.get(p, ()):
				boleh.add(p)
		return boleh
	except Exception:
		return set()


def _pengguna_terlihat() -> bool:
	"""Whether the Pengguna icon and sidebar stay in this user's boot: only when one of its pages opens for this
	user in this mode. On the copy an Admin Pertamina (and Administrator); on the cloud an owner (its operators).
	Our team's Bengkel page moved to the Developer menu (2026-11-19), so it no longer keeps the icon. The icon's roles
	include System Manager, so a System Manager is held back here, not by Frappe."""
	return mode() in MODE_PENGGUNA and bool(_halaman_pengguna() & set(HALAMAN_PENGGUNA))


def _tanpa_tertutup(items: list, tutup: dict[str, set]) -> list:
	"""A sidebar's items without links to a blocked doctype, report or page (Administrator saw the copy's Entri
	Persediaan lead to "not found"), and without a Section Break left with no link under it."""
	hasil = []
	for it in items:
		if not isinstance(it, dict):
			hasil.append(it)
		elif it.get("type") == "Section Break":
			while hasil and isinstance(hasil[-1], dict) and hasil[-1].get("type") == "Section Break":
				hasil.pop()
			hasil.append(it)
		elif str(it.get("link_to") or "").lower() not in tutup.get(str(it.get("link_type") or "").lower(), ()):
			hasil.append(it)
	while hasil and isinstance(hasil[-1], dict) and hasil[-1].get("type") == "Section Break":
		hasil.pop()
	return hasil


def _check(kosong=False):
	"""Self-check: `bench --site bpt.localhost execute bpt.blokir._check` (no writes). `kosong` (first-time server
	setup): without the sample owner a real one (Pemilik BPT) stands in; with neither, or no sample operator, those boot cases are skipped."""
	from werkzeug.test import EnvironBuilder
	from werkzeug.wrappers import Request

	b = hitung()
	dt = set(b["doctype"])
	assert not dt & BOLEH, dt & BOLEH
	assert not frappe.get_all("DocType", filters={"name": ("in", list(dt)), "istable": 1}), "a child table is blocked"
	for name in ("Sales Invoice", "Journal Entry", "Purchase Order", "Work Order", "BOM", "Employee", "DocType", "Web Page", "Customize Form", "System Settings"):
		assert name in dt, name
	assert {"General Ledger", "Accounts Receivable", "Stock Balance"} <= set(b["report"]) and not LAPORAN_BOLEH & set(b["report"])
	assert {"Selling", "Manufacturing", "Stock", "Build"} <= set(b["workspace"]) and "BPT" not in b["workspace"]
	assert "bpt-live" not in b["page"] and "print" not in b["page"]
	assert {"Domain Settings", "Package", "Translation", "Kanban Board", "Dashboard"} <= dt
	assert {"User", "Role", "Address Template", "Number Card", "Workspace"}.isdisjoint(dt)
	# a System Manager opens a PC row from the alarm on the bell (Task 2.3b review, replayed in 2.4a)
	assert {"Perangkat Lokasi", "Notification Log"}.isdisjoint(dt), "Perangkat Lokasi or Notification Log is blocked"
	assert "Database Storage Usage By Tables" in b["report"] and "Selling" in b["sidebar"] and not {"BPT", "SPBE", "Laporan"} & set(b["sidebar"])
	assert not (konfig("bpt_buka_semua") and mode() != "tunggal"), (
		f"bpt_buka_semua has no effect in mode {mode()}: remove it from site_config.json"
	)
	if buka():
		return "buka: nothing blocked"
	assert frappe.db.get_value("DocType", "Sales Invoice", "restrict_to_domain") == DOMAIN
	assert frappe.db.get_value("Report", "General Ledger", "disabled") == 1
	antre = frappe.get_all("Report", filters={"module": "BPT", "prepared_report": 1}, pluck="name")
	assert not antre, f"{antre} became prepared reports (a run took over 15 s): run migrate (setup.ensure_setup resets them)"
	assert not frappe.db.exists("Has Domain", {"parent": "Domain Settings", "domain": DOMAIN})
	_cek_peran()
	assert not frappe.get_all("Web Form", filters={"doc_type": ("in", b["doctype"]), "published": 1})

	def ditolak(path, verb="GET", **form):
		frappe.local.request = Request(EnvironBuilder(path=path, method=verb).get_environ())
		frappe.local.form_dict = frappe._dict(form)
		try:
			tolak()
			return False
		except frappe.PermissionError:
			frappe.clear_messages()
			return True

	try:
		m = "/api/method/"
		assert ditolak(m + "frappe.desk.form.load.getdoc", doctype="Sales Invoice", name="x")
		assert ditolak(m + "frappe.desk.reportview.get", doctype="Work Order")
		assert ditolak(m + "frappe.desk.form.save.savedocs", doc=frappe.as_json({"doctype": "Journal Entry"}), action="Save")
		assert ditolak(m + "frappe.client.insert", doc={"doctype": "Quality Review"})
		assert ditolak(m + "frappe.desk.query_report.run", report_name="General Ledger")
		assert ditolak(m + "frappe.desk.desktop.get_desktop_page", page=frappe.as_json({"name": "Selling"}))
		assert ditolak("/api/resource/Sales%20Invoice")
		assert not ditolak(m + "frappe.desk.form.load.getdoc", doctype="Delivery Note", name="x")
		assert not ditolak(m + "frappe.desk.form.load.getdoc", doctype="Perangkat Lokasi", name="x")
		assert not ditolak(m + "frappe.desk.query_report.run", report_name="Stock Ledger")
		assert not ditolak(m + "frappe.desk.form.load.getdoc", doctype="Report", name="Stock Ledger")
		assert ditolak(m + "frappe.desk.form.load.getdoc", doctype="Report", name="General Ledger")
		assert not ditolak(m + "frappe.desk.form.load.getdoctype", doctype="Cost Center")  # ERPNext forms need the meta
		assert not ditolak(m + "frappe.client.get_value", doctype="Price List", fieldname="name")
		assert not ditolak(m + "frappe.desk.search.search_link", doctype="Customer", txt="")
		# the ways around the gate the review found
		assert ditolak("/api/v1/resource/Sales Invoice")
		# Frappe's web OTP reset: tunggal only (leak hunt 2026-12-16: a System Manager reset a peer's phone on the cloud)
		from bpt.replikasi import konfig_uji

		otp = m + "frappe.twofactor.reset_otp_secret"
		with konfig_uji(bpt_mode="tunggal"):
			assert not ditolak(otp, "POST", user="x@contoh.test"), "reset_otp_secret refused in tunggal"
		for mode_otp in ("sumber", "salinan", "Salinan"):
			with konfig_uji(bpt_mode=mode_otp):
				assert ditolak(otp, "POST", user="x@contoh.test"), f"reset_otp_secret open in {mode_otp}"
		assert ditolak("/api/v2/document/Sales Invoice/x")
		assert ditolak("/api/v2/doctype/Account/count")
		assert ditolak("/api/v2/method/Sales Invoice/make_delivery_note")
		assert ditolak("/api/resource/Delivery Note", cmd="frappe.desk.form.load.getdoc", doctype="Sales Invoice", name="x")
		assert ditolak(m + "frappe.client.insert", doctype="Delivery Note", doc={"doctype": "Journal Entry"})
		assert ditolak(m + "frappe.desk.form.load.getdoc", doctype="sales invoice", name="x")
		assert ditolak("/api/resource/sales%20invoice")
		assert ditolak(m + "frappe.automation.doctype.reminder.reminder.create_new_reminder", remind_at="x")
		# the OAuth provider is refused (BPT is never a provider), but the SSO consumer oauth2_logins is not (on-prem)
		assert ditolak(m + "frappe.integrations.oauth2.register_client")
		assert ditolak(m + "frappe.integrations.oauth2.get_token")
		assert not ditolak(m + "frappe.integrations.oauth2_logins.login_via_google", code="x", state="y")
		assert ditolak("/printview", doctype="Sales Invoice", name="x")
		assert ditolak(m + "frappe.utils.print_format.download_pdf", doctype="Journal Entry", name="x")
		assert not ditolak(m + "frappe.utils.print_format.download_pdf", doctype="Delivery Note", name="x")
		assert ditolak(m + "run_doc_method", docs=frappe.as_json({"doctype": "Sales Invoice", "name": "x"}), method="m")
		assert ditolak(m + "frappe.desk.reportview.get", doctype="Number Card")
		assert ditolak(m + "frappe.desk.form.load.getdoc", doctype="Workspace", name="Selling")
		assert not ditolak(m + "frappe.desk.form.load.getdoc", doctype="Workspace", name="BPT")
		assert ditolak(m + "frappe.desk.form.load.getdoc", doctype="Workspace Sidebar", name="Selling")
		for metode in ("workspace.workspace.new_page", "workspace.workspace.save_page", "workspace.workspace.update_page",
			"workspace_sidebar.workspace_sidebar.add_sidebar_items"):
			assert ditolak(f"{m}frappe.desk.doctype.{metode}", "POST"), f"{metode} is open"
		assert not ditolak(m + "frappe.desk.form.load.getdoc", doctype="Number Card", name="Tabung Afkir")
		assert ditolak(m + "frappe.desk.form.load.getdoc", doctype="Domain Settings", name="Domain Settings")
		# the sweep of 2026-10-21: every spelling resolves to what Frappe runs
		assert ditolak(m + "frappe.desk.form.load.getdoc/", doctype="Account", name="x")
		assert ditolak(m + "frappe.desk.form.load.getdoc/x/y", doctype="Account", name="x")
		assert ditolak("/api/v2/method/frappe.desk.form.load.getdoc", doctype="Account", name="x")
		assert ditolak(m + "frappe.desk.desk_page.getpage/", name="backups")
		# the Pengguna screens: Admin Pertamina's on the copy and (Abel 2026-11-24) the cloud (akun._check_admin), the
		# owner's on the cloud only (akun_pemilik._check); a typo'd mode opens neither, tunggal neither
		from bpt.replikasi import konfig_uji

		for mode_uji in ("tunggal", "sumber", "salinan", "sumbr", "Salinan"):
			with konfig_uji(bpt_mode=mode_uji):
				for halaman, buka_di in (
					("pengguna-pertamina", ("salinan", "sumber")), ("pengguna-bengkel", ("sumber",)),
					("bengkel", ("sumber",)), ("cctv-gate", ("sumber", "tunggal")), ("kejadian-gate", ("sumber", "tunggal")),
					("pantau-spbe", ("sumber", "tunggal")),
					("wajah-gagal", ("sumber", "tunggal")),
				):
					tutup = ditolak(m + "frappe.desk.desk_page.getpage", name=halaman)
					assert tutup == (mode_uji not in buka_di), (
						f"{halaman} in {mode_uji!r}: open in {buka_di} only"
					)
					assert ("bengkel" in blokir()["page"]) == (mode_uji != "sumber"), (mode_uji, "bengkel")
		assert HALAMAN_MODE == {
			"pengguna-pertamina": ("salinan", "sumber"), "pengguna-bengkel": ("sumber",), "bengkel": ("sumber",),
			"cctv-gate": ("sumber", "tunggal"), "kejadian-gate": ("sumber", "tunggal"), "pantau-spbe": ("sumber", "tunggal"), "wajah-gagal": ("sumber", "tunggal"),
		}, HALAMAN_MODE
		assert set(MODE_PENGGUNA) == {m_ for p in HALAMAN_PERAN for m_ in HALAMAN_MODE[p]}
		assert set(HALAMAN_PERAN) == set(HALAMAN_MODE) - {"cctv-gate", "kejadian-gate", "pantau-spbe", "wajah-gagal"}, "every Pengguna page needs its role in HALAMAN_PERAN"
		assert "Pengguna" in SIDEBAR_TETAP and "Pengguna" not in b["sidebar"]
		assert not set(HALAMAN_MODE) & set(b["page"]), "a Pengguna page is in the cached blocked set"
		pemilik, operator = "pemilik@sumedang.test", "operator@sumedang.test"
		ada = lambda u: bool(u and frappe.db.exists("User", u))  # noqa: E731
		assert (ada(pemilik) and ada(operator)) or kosong, (
			"run bpt.setup.seed_demo first (pemilik@ and operator@sumedang.test)"
		)
		if not ada(pemilik):
			# a real server has no sample owner: its first owner from PEMILIK stands in, if there is one
			pemilik = next(iter(frappe.get_all(
				"Has Role", {"role": "Pemilik BPT", "parenttype": "User"}, pluck="parent", limit=1
			)), None)
		if ada(pemilik):
			assert "System Manager" not in frappe.get_roles(pemilik), pemilik
		else:
			print("pemilik: dilewati, belum ada")
		if not ada(operator):
			print("operator contoh: dilewati, belum ada")
		ikon = ("Pengguna", "BPT", "Stock", "Users")
		item_pengguna = [
			{"type": "Link", "link_type": "Page", "link_to": "pengguna-pertamina"},
			{"type": "Link", "link_type": "Page", "link_to": "pengguna-bengkel"},
		]
		pertamina = "pertamina@contoh.test"
		# the Bengkel page (bpt/bengkel.py) sits in the Developer menu since 2026-11-19: it keeps no Pengguna icon
		for mode_uji, siapa, terlihat in (
			("sumber", "Administrator", False), ("sumber", pertamina, False), ("tunggal", "Administrator", False),
			("salinan", pertamina, False), ("sumber", operator, False),
		):
			if siapa != "Administrator" and not ada(siapa):
				continue
			with konfig_uji(bpt_mode=mode_uji):
				frappe.set_user(siapa)
				try:
					assert _pengguna_terlihat() == terlihat, (mode_uji, siapa)
				finally:
					frappe.set_user("Administrator")
		# a System Manager that is not Administrator, by its own rows (stubbed: this check writes nothing): the
		# Bengkel page on the cloud, nothing on the copy (the icon's System Manager role must not open it there)
		from bpt.replikasi import akun as akun_

		asli_peran = akun_.peran_user
		# and an Admin Pertamina by its own rows: its copy screen only, as before the Bengkel page
		stub = {"sm@uji.invalid": {"System Manager"}, "adm@uji.invalid": {"Admin Pertamina", "Pertamina"}}
		akun_.peran_user = lambda u: stub[u] if u in stub else asli_peran(u)
		try:
			for siapa, mode_uji, harap in (
				("sm@uji.invalid", "sumber", {"bengkel"}), ("sm@uji.invalid", "salinan", set()),
				("sm@uji.invalid", "tunggal", set()),
				("adm@uji.invalid", "salinan", {"pengguna-pertamina"}),
				("adm@uji.invalid", "sumber", {"pengguna-pertamina"}),  # the cloud keeps its icon (2026-11-24)
				("adm@uji.invalid", "tunggal", set()),
			):
				frappe.session.user = siapa
				with konfig_uji(bpt_mode=mode_uji):
					assert _halaman_pengguna() == harap, (siapa, mode_uji, _halaman_pengguna())
					assert _pengguna_terlihat() == bool(harap & set(HALAMAN_PENGGUNA)), (siapa, mode_uji)
		finally:
			akun_.peran_user = asli_peran
			frappe.set_user("Administrator")
		# (mode, user, icons left, Pengguna sidebar items left or None when the sidebar is gone)
		for mode_uji, siapa, ikut, sisa in (
			("tunggal", "Administrator", ["BPT", "Stock", "Users"], None),
			("tunggal", pemilik, ["BPT", "Stock", "Users"], None),
			("sumber", pemilik, list(ikon), item_pengguna[1:2]),
			("sumber", "Administrator", ["BPT", "Stock", "Users"], None),
			("sumber", operator, ["BPT", "Stock", "Users"], None),
			("sumber", pertamina, ["BPT", "Stock", "Users"], None),
			("salinan", "Administrator", ["Pengguna", "BPT"], item_pengguna[:1]),
			("salinan", pemilik, ["BPT"], None),
			("Salinan", "Administrator", ["BPT"], None),
			("sumbr", pemilik, ["BPT"], None),
		):
			if siapa != "Administrator" and not ada(siapa):
				continue
			with konfig_uji(bpt_mode=mode_uji):
				frappe.set_user(siapa)
				try:
					boot_uji = frappe._dict(
						desktop_icons=[{"label": x} for x in ikon],
						workspace_sidebar_item={
							"pengguna": {"label": PENGGUNA, "items": list(item_pengguna)}
						},
					)
					_pangkas(boot_uji, blokir())
				finally:
					frappe.set_user("Administrator")
				label = [i["label"] for i in boot_uji.desktop_icons]
				assert label == ikut, (mode_uji, siapa, label)
				sb = boot_uji.workspace_sidebar_item.get("pengguna")
				assert (sb and sb["items"]) == sisa if sisa else sb is None, (mode_uji, siapa, sb)
		# a copy's sidebars: no link to what it shuts (Stock Entry, the stock reports), no Section Break left empty
		bagian = lambda label: {"type": "Section Break", "label": label}  # noqa: E731
		tautan = lambda jenis, ke: {"type": "Link", "link_type": jenis, "link_to": ke}  # noqa: E731
		item_bpt = [tautan("Page", "bpt-live"), bagian("Produksi"), tautan("DocType", "Retest Tabung"), bagian("Persediaan"),
			tautan("DocType", "Stock Entry"), tautan("Report", "Stock Ledger"), bagian("Pengiriman"), tautan("DocType", "Delivery Note")]
		for mode_uji, ikut in (("tunggal", item_bpt), ("salinan", item_bpt[:3]), ("Salinan", item_bpt[:3])):  # unknown: closed
			with konfig_uji(bpt_mode=mode_uji):
				boot_uji = frappe._dict(workspace_sidebar_item={"bpt": {"items": list(item_bpt)}, "stock": {"items": []}})
				_pangkas(boot_uji, blokir())
				assert boot_uji.workspace_sidebar_item["bpt"]["items"] == ikut, (mode_uji, boot_uji.workspace_sidebar_item)
				assert ("stock" in boot_uji.workspace_sidebar_item) == (mode_uji == "tunggal"), mode_uji
				assert ditolak(m + "frappe.desk.query_report.run", report_name="Stock Ledger") == (mode_uji != "tunggal"), mode_uji
		# CCTV Gate's link in SPBE's sidebar: cloud and tunggal only, like its page (leak hunt 2026-12-21: the copy showed it empty)
		for mode_uji, ada_cctv in (("tunggal", True), ("sumber", True), ("salinan", False), ("Salinan", False)):
			with konfig_uji(bpt_mode=mode_uji):
				boot_uji = frappe._dict(workspace_sidebar_item={"spbe": {"label": "SPBE", "items": [tautan("Page", "spbe-live"), tautan("Page", "cctv-gate"), tautan("Page", "kejadian-gate"), tautan("Page", "wajah-gagal")]}})
				_pangkas(boot_uji, blokir())
				dapat = [i["link_to"] for i in boot_uji.workspace_sidebar_item["spbe"]["items"]]
				assert dapat == ["spbe-live", *(["cctv-gate", "kejadian-gate", "wajah-gagal"] if ada_cctv else [])], (mode_uji, dapat)
		# the Developer menu (Abel 2026-11-19): each link in its modes only, an empty section dropped, the icon with the
		# last link; the sidebar as shipped (its JSON), so a link added there without a mode fails here
		with open(frappe.get_app_path("bpt", "workspace_sidebar", "developer.json")) as f:
			item_dev = json.load(f)["items"]
		assert {i["link_to"] for i in item_dev if i["type"] == "Link"} == set(DEVELOPER_MODE), "DEVELOPER_MODE vs developer.json"
		assert "bengkel" not in {i.get("link_to") for i in item_pengguna}
		# no "New Company" (Abel 2026-11-19): the boot, the form's meta, and the form keeps only what BPT uses
		boot_uji = frappe._dict(user={"can_create": ["Company", "Plant Floor"], "in_create": []})
		_pangkas(boot_uji, blokir())
		assert boot_uji.user["can_create"] == ["Plant Floor"] and "Company" in boot_uji.user["in_create"], boot_uji.user
		meta_pt = frappe.get_meta("Company")
		assert meta_pt.in_create, "run bench migrate (setup's Company in_create)"
		assert all(meta_pt.get_field(f).hidden for f in SEMBUNYI["Company"] if meta_pt.get_field(f)), "run bench migrate"
		assert not any(meta_pt.get_field(f).hidden for f in ("company_name", "abbr", "bpt_paket"))
		with open(frappe.get_app_path("bpt", "workspace_sidebar", "pengguna.json")) as f:
			assert "bengkel" not in {i.get("link_to") for i in json.load(f)["items"]}, "Bengkel left in the Pengguna sidebar"
		akun_dev = ["Akun", "User", "setelan-akses", "Activity Log"]
		sistem_dev = ["System Health Report", "Error Log", "RQ Job", "Scheduled Job Type"]
		for mode_uji, siapa, harap in (
			("tunggal", "Administrator", [*akun_dev, "Lokasi & PC", "Company", "pantau-spbe", "Kamera", "Setelan Kamera", "Baca Kamera",
				"uji-model", "Demo", "Retest Demo", "SPBE Demo", "Sistem", "kunci-api", *sistem_dev]),
			("sumber", "Administrator", [*akun_dev, "Lokasi & PC", "bengkel", "Perangkat Lokasi", "Company", "pantau-spbe", "Kamera", "Setelan Kamera",
				"Baca Kamera", "uji-model", "Sistem", "kunci-api", *sistem_dev]),
			("salinan", "Administrator", ["Akun", "User", "Activity Log", "Replikasi", "Status Replikasi",
				"Arsip Replikasi", "Sistem", *sistem_dev]),
			("Salinan", "Administrator", None),  # unknown: nothing, and no icon
			("tunggal", pemilik, None),  # not a System Manager
		):
			if not ada(siapa) and siapa != "Administrator":
				continue
			with konfig_uji(bpt_mode=mode_uji):
				frappe.set_user(siapa)
				try:
					boot_uji = frappe._dict(
						desktop_icons=[{"label": DEVELOPER}, {"label": "BPT"}],
						workspace_sidebar_item={
							"developer": {"label": DEVELOPER, "items": json.loads(json.dumps(item_dev))},
							# Frappe's own menus: dropped for everyone, even with an open screen in them
							**{k.lower(): {"label": k, "items": [{"type": "Link", "link_type": "DocType", "link_to": "User",
								"label": "User"}]} for k in ("System", "Users")},
						},
					)
					_pangkas(boot_uji, blokir())
				finally:
					frappe.set_user("Administrator")
			assert not {"system", "users"} & set(boot_uji.workspace_sidebar_item), (mode_uji, siapa)
			sb = boot_uji.workspace_sidebar_item.get("developer")
			dapat = [i.get("link_to") or i["label"] for i in sb["items"]] if sb else None
			assert dapat == harap, (mode_uji, siapa, dapat)
			assert (DEVELOPER in [i["label"] for i in boot_uji.desktop_icons]) == bool(harap), (mode_uji, siapa)
		# Beranda: a copy leaves out the shortcuts to the doctypes it shuts (their count call is refused by the gate and
		# would put an error dialog on the page), a standalone site keeps them
		frappe.set_user("Administrator")
		asli_pf = frappe.local.form_dict
		for mode_uji, ada in (("tunggal", True), ("salinan", False)):
			with konfig_uji(bpt_mode=mode_uji):
				link = {i.get("link_to") for i in beranda(frappe.as_json({"name": "BPT"}))["shortcuts"]["items"]}
				assert ("Stock Entry" in link and "Delivery Note" in link) == ada, (mode_uji, link)
				assert "Retest Tabung" in link and "Tabung LPG" in link, (mode_uji, link)
		frappe.local.form_dict = asli_pf
		assert ditolak("/printview/", doctype="Account", name="x")
		assert ditolak("/PrintView", doctype="Account", name="x")
		assert ditolak(m + "frappe.www.printview.get_html_and_style", doc="Account", name="x")
		assert not ditolak(m + "frappe.www.printview.get_html_and_style", doc="Delivery Note", name="x")
		assert ditolak(m + "frappe.core.doctype.data_import.data_import.download_template", doctype="Account")
		assert ditolak(m + "frappe.core.doctype.data_export.exporter.export_data", doctype="Account")
		assert ditolak(m + "frappe.desk.doctype.dashboard_chart.dashboard_chart.get", chart_name="x")
		assert ditolak(m + "frappe.desk.doctype.number_card.number_card.create_number_card", args="{}")
		assert ditolak(m + "frappe.desk.doctype.number_card.number_card.get_result",
			doc=frappe.as_json({"doctype": "Number Card", "document_type": "Account"}))
		assert not ditolak(m + "frappe.desk.doctype.number_card.number_card.get_result",
			doc=frappe.as_json({"doctype": "Number Card", "name": "Tabung Afkir"}))
		assert ditolak(m + "frappe.desk.doctype.kanban_board.kanban_board.quick_kanban_board", doctype="Retest Tabung")
		assert ditolak(m + "frappe.desk.reportview.save_report", name="x", doctype="Retest Tabung")
		assert ditolak(m + "frappe.desk.listview.set_list_settings", doctype="Workstation", values="{}")
		assert ditolak(m + "frappe.desk.doctype.list_view_settings.list_view_settings.save_listview_settings", doctype="Item")
		assert ditolak(m + "frappe.www.list.get_list_data", doctype="Account")
		assert ditolak(m + "erpnext.selling.page.sales_funnel.sales_funnel.get_funnel_data")
		assert ditolak("/api/v2/method/Sales Invoice/get_bank_cash_account")
		assert ditolak(m + "frappe.desk.reportview.get", doctype="File")  # Frappe infrastructure: no screen
		assert not ditolak(m + "frappe.desk.reportview.get_list", doctype="List Filter")  # Saved Filters on every list
		assert ditolak(m + "frappe.desk.form.load.getdoc", doctype="ToDo", name="x")
		assert not ditolak(m + "frappe.desk.form.load.get_docinfo", doctype="Delivery Note", name="x")
		assert not ditolak(m + "frappe.desk.doctype.route_history.route_history.deferred_insert", routes="[]")
		assert not ditolak(m + "erpnext.accounts.doctype.pricing_rule.pricing_rule.apply_pricing_rule", args="{}")
		assert not ditolak(m + "frappe.core.doctype.submission_queue.submission_queue.get_latest_submissions", doctype="Delivery Note")
		assert not ditolak(m + "frappe.desk.form.load.getdoc/", doctype="Delivery Note", name="x")
		# the recheck: aliases, go-betweens, bulk bodies, the weasyprint PDF, portal and website pages
		assert ditolak(m + "frappe.www.portal.get_list_data", doctype="Account")
		assert ditolak(m + "frappe.email.inbox.set_value", doctype="Account", name="x", fieldname="x", value="x")
		assert ditolak(m + "frappe.utils.weasyprint.download_pdf", doctype="Account", name="x")
		assert ditolak(m + "frappe.model.mapper.make_mapped_doc", method="frappe.desk.doctype.number_card.number_card.create_number_card")
		assert ditolak(m + "frappe.model.mapper.map_docs", method="frappe.desk.doctype.kanban_board.kanban_board.quick_kanban_board")
		assert ditolak("/api/v2/method/bulk_update", "POST", docs=frappe.as_json([{"doctype": "Account", "name": "x"}]))
		assert ditolak(m + "frappe.desk.doctype.bulk_update.bulk_update.submit_cancel_or_update_docs", doctype="Account")
		assert ditolak("/api/v2/method/Stock Entry/get_bin_details")  # an alias of an overridden method
		for halaman_web in ("/support", "/orders/", "/Contact"):
			try:
				ditolak(halaman_web)
				raise AssertionError(f"{halaman_web} was served")
			except Exception as e:  # werkzeug HTTPException with Frappe's 404 page
				assert getattr(e, "response", None) is not None and e.response.status_code == 404, (halaman_web, e)
		assert not ditolak("/login") and not ditolak("/desk/retest-tabung")
		assert "ToDo" in b["report"] and "Addresses And Contacts" in b["report"]
		assert not ditolak(m + "frappe.desk.doctype.event.event.get_events", start="x", end="x")  # the bell, every page
		assert not ditolak(m + "erpnext.accounts.doctype.account.chart_of_accounts.chart_of_accounts.get_charts_for_country",
			country="Indonesia")  # the Company form
		assert not _sasaran(["Report", "Delivery Note", "Report"], set(b["page"]), {n.lower() for n in dt})
		assert _sasaran(["List", "Sales Invoice", "List"], set(b["page"]), {n.lower() for n in dt})
	finally:
		frappe.local.request = None
		frappe.local.form_dict = frappe._dict()
	links = terhubung("Company", frappe.db.get_value("Company", {}))
	assert links and not {"Account", "Cost Center", "Bin"} & set(links), sorted(links)
	return "ok"
