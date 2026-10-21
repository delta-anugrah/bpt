"""Who sees which BPT (Jesse 2026-10-20). Four roles:

- Pertamina reads every BPT, operations only: retests, cylinders, stations, downtime, BPT Live and Asisten. No stock,
  DOs or customers (it has no DocPerms for them, see setup.ensure_setup).
- Pertamina MOR reads the same, for the BPTs of one MOR (Pertamina's 8 regions; User.bpt_mor, Plant Floor.bpt_mor).
- Pemilik BPT (an owner) reads everything of its own company's BPTs, like BPT User.
- BPT User (an operator) reads one BPT.

Scope is plain Frappe User Permissions, written only here. One Company permission per owner or operator is not
enough: Frappe filters on a document's own Link fields only, and Retest Tabung and Tabung LPG link a Plant Floor,
Downtime Entry a Workstation, the stock reports a Warehouse. So `atur` writes all four (Company, the company's root
Warehouse, its BPT Plant Floors, their Workstations), and Frappe's own filtering then covers lists, forms, link
search, get_list, number cards and the query reports' rows. Pertamina gets none, which in Frappe means every row.

A user with BPT User or Pemilik BPT and no Company permission sees every BPT (Frappe's default); `_check` lists them.
Set one up: `bench --site bpt.localhost execute bpt.peran.atur --kwargs "{'user': '…', 'company': '…'}"`, or add a
Company User Permission in Desk: the rest follows (`sinkron`).
"""

import json

import frappe

from bpt import stok

PERTAMINA = "Pertamina"
PERTAMINA_MOR = "Pertamina MOR"
PEMILIK = "Pemilik BPT"
OPERATOR = "BPT User"
DIATUR = ("Company", "Warehouse", "Plant Floor", "Workstation")  # the User Permissions this module owns
# Pertamina's Marketing Operation Regions (Jesse 2026-10-20)
MOR = {
	1: "Sumatera Bagian Utara", 2: "Sumatera Bagian Selatan", 3: "DKI Jakarta, Jawa Barat, Banten",
	4: "Jawa Tengah, DI Yogyakarta", 5: "Jawa Timur, Bali, Nusa Tenggara", 6: "Kalimantan", 7: "Sulawesi", 8: "Maluku, Papua",
}
MOR_OPSI = "\n" + "\n".join(f"MOR {n}" for n in MOR)


def bpt_dari(company: str) -> list[str]:
	return frappe.get_all("Plant Floor", filters={"company": company, "bpt_kode": ("is", "set")}, pluck="name", order_by="creation")


def atur(user: str, company: str, plant_floor: str | list | None = None):
	"""Scope `user` to `company`: all its BPTs (an owner) or the given one(s) (an operator). Idempotent; drops
	permissions of these four doctypes that no longer apply."""
	pfs = [plant_floor] if isinstance(plant_floor, str) else list(plant_floor or bpt_dari(company))
	if any(frappe.db.get_value("Plant Floor", pf, "company") != company for pf in pfs):
		frappe.throw(f"BPT {', '.join(pfs)} bukan milik {company}.")
	root = frappe.db.get_value("Warehouse", {"company": company, "is_group": 1, "parent_warehouse": ("is", "not set")})
	ingin = {("Company", company), *(("Plant Floor", pf) for pf in pfs)}
	if root:
		ingin.add(("Warehouse", root))
	if pfs:
		ingin |= {("Workstation", ws) for ws in frappe.get_all("Workstation", filters={"plant_floor": ("in", pfs)}, pluck="name")}
	_tulis(user, ingin)


def atur_mor(user: str, mor: int):
	"""Scope a Pertamina MOR user to the BPTs of `mor` and their stations. No Company permission: the role reads no
	stock. Idempotent."""
	pfs = frappe.get_all("Plant Floor", filters={"bpt_mor": f"MOR {mor}", "bpt_kode": ("is", "set")}, pluck="name")
	# a MOR without BPTs leaves no permission (one must name a real BPT); saring then refuses the user's requests
	ws = frappe.get_all("Workstation", filters={"plant_floor": ("in", pfs)}, pluck="name") if pfs else []
	_tulis(user, {*(("Plant Floor", pf) for pf in pfs), *(("Workstation", w) for w in ws)})


def _tulis(user: str, ingin: set):
	frappe.flags.bpt_peran = True  # our own inserts must not trigger sinkron again
	try:
		ada = frappe.get_all("User Permission", filters={"user": user, "allow": ("in", DIATUR)}, fields=["name", "allow", "for_value"])
		for up in ada:
			if (up.allow, up.for_value) not in ingin:
				frappe.delete_doc("User Permission", up.name, ignore_permissions=True)
		for allow, value in sorted(ingin - {(up.allow, up.for_value) for up in ada}):
			frappe.get_doc(
				{"doctype": "User Permission", "user": user, "allow": allow, "for_value": value, "apply_to_all_doctypes": 1,
				"is_default": int(allow in ("Company", "Plant Floor") and len([x for x in ingin if x[0] == allow]) == 1)}
			).insert(ignore_permissions=True)
	finally:
		frappe.flags.bpt_peran = False
	# User Permission clears the cached scope inside the transaction; a request of this user running meanwhile
	# caches the old rows again, so clear it once more after commit (sweep 2026-10-21: a stale MOR scope)
	frappe.db.after_commit.add(lambda: frappe.cache.hdel("user_permissions", user))


def sinkron(user: str | None = None):
	"""Re-derive Plant Floor, Workstation and Warehouse permissions from each scoped user's Company permission (owners,
	operators) or MOR (Pertamina MOR): a new BPT or station shows up for them. Operators keep the BPT(s) they were given."""
	for u in frappe.get_all("User", filters={"bpt_mor": ("is", "set"), "enabled": 1} | ({"name": user} if user else {}), fields=["name", "bpt_mor"]):
		if PERTAMINA_MOR in frappe.get_roles(u.name):
			atur_mor(u.name, int(u.bpt_mor.split()[-1]))
	filters = {"allow": "Company"} | ({"user": user} if user else {})
	for up in frappe.get_all("User Permission", filters=filters, fields=["user", "for_value"], distinct=True):
		if frappe.db.get_value("User", up.user, "enabled") is None:
			continue
		if PEMILIK in frappe.get_roles(up.user):
			atur(up.user, up.for_value)
		else:
			pfs = frappe.get_all("User Permission", filters={"user": up.user, "allow": "Plant Floor"}, pluck="for_value")
			atur(up.user, up.for_value, [pf for pf in pfs if frappe.db.get_value("Plant Floor", pf, "company") == up.for_value])


def ubah(doc, method=None):
	"""doc_events: a new or moved Workstation / Plant Floor, or a Company permission added in Desk."""
	if frappe.flags.bpt_peran or frappe.flags.in_install or frappe.flags.in_migrate:
		return
	if doc.doctype == "User Permission":
		if doc.allow == "Company":
			sinkron(doc.user)
	elif doc.doctype == "User":  # every save: the role may come after the MOR (idempotent, one user)
		if doc.get("bpt_mor") or PERTAMINA_MOR in {r.role for r in doc.get("roles", [])}:
			sinkron(doc.name)
	elif doc.doctype == "Workstation" and doc.has_value_changed("plant_floor"):
		sinkron()
	elif doc.doctype == "Plant Floor" and any(doc.has_value_changed(f) for f in ("company", "bpt_kode", "bpt_mor")):
		sinkron()


# ---------- generic Frappe and ERPNext paths that would step around the scope (tenant leak hunt 2026-10-20) ----------
# Closed for everyone but Administrator and System Manager, who are never scoped. Every other user here only reads.
CETAK = ("frappe.www.printview.", "frappe.utils.print_format.", "frappe.utils.weasyprint.")
# The only ERPNext methods BPT's screens call for these roles (crawled 2026-10-20: every list, form and report in the
# BPT sidebar, as an owner, Pertamina and Pertamina MOR). ERPNext has many whitelisted stock helpers without a
# permission check (get_latest_stock_qty, get_projected_qty, ...), so everything else is refused.
ERPNEXT_BOLEH = {
	"erpnext.accounts.doctype.account.chart_of_accounts.chart_of_accounts.get_charts_for_country",  # Company form; templates only
	"erpnext.accounts.doctype.accounting_dimension.accounting_dimension.get_dimensions",
	"erpnext.controllers.taxes_and_totals.get_round_off_applicable_accounts",
	"erpnext.controllers.taxes_and_totals.get_rounding_tax_settings",
	"erpnext.manufacturing.doctype.plant_floor.plant_floor.get_stock_summary",  # overridden: stok_lantai
	"erpnext.manufacturing.doctype.workstation.workstation.get_job_cards",
	"erpnext.manufacturing.doctype.workstation.workstation.get_workstations",  # overridden: stasiun_lantai
	"erpnext.stock.dashboard.item_dashboard.get_data",
	"erpnext.stock.doctype.inventory_dimension.inventory_dimension.get_inventory_dimensions",
	"erpnext.stock.doctype.stock_settings.stock_settings.get_enable_stock_uom_editing",
	"erpnext.stock.get_item_details.get_bin_details",  # overridden: stok_bin
}
# document methods that only read, run on load by a form a read-only role opens
BACA_SAJA = {("Company", "check_if_transactions_exist")}
LAPORAN = ("frappe.desk.query_report.run", "frappe.desk.query_report.export_query", "frappe.desk.query_report.background_enqueue_run")
STOK = ("Stock Projected Qty", "Stock Ledger", "Stock Balance")  # rows have no Company column: Frappe's row filter lets
# another company's rows through, so the company filter itself is held to the user's own
TOLAK = "Tidak diizinkan untuk BPT Anda."


def boleh(doctype, ptype="read", doc=None, user=None) -> bool:
	"""frappe.has_permission without a message to the user. With a doc it isn't silent: when the doc check fails,
	Frappe's permissions.py asks has_permission(doc.doctype) again with print_logs left on, and a role without the doctype
	gets "does not have doctype access" in a dialog, even when nobody throws. Asking for the doctype first skips that."""
	return frappe.has_permission(doctype, ptype, user=user) and frappe.has_permission(doctype, ptype, doc=doc, user=user)


def _bebas(user: str) -> bool:
	return user in ("Administrator", "Guest") or "System Manager" in frappe.get_roles(user)


def saring(*args, **kwargs):
	"""before_request, after blokir.tolak: no request parameter may switch the scope off, and the paths that read
	stock or other tenants without a permission check are refused."""
	if not getattr(frappe.local, "request", None) or _bebas(frappe.session.user):
		return
	from bpt.blokir import dalam, panggilan

	fd, user = frappe.form_dict, frappe.session.user
	kind, nama, args = panggilan()  # resolved as Frappe will run it: no spelling of the path slips past
	method = nama if kind == "method" else ""
	path = nama if kind == "web" else frappe.request.path
	if method in ("logout", "frappe.auth.logout", "login") or kind == "web":
		pass
	elif _tanpa_cakupan_saya(user):  # a scoped role with no scope would see every BPT: refuse instead
		frappe.throw("Akun Anda belum diberi BPT. Hubungi admin.", frappe.PermissionError)
	fd.pop("ignore_user_permissions", None)  # reportview, get_list, link search honour it where a field allows it
	if method.startswith("frappe.desk.search.search_") or method == "frappe.client.validate_link_and_fetch":
		fd.pop("query", None)  # ERPNext's custom link queries run raw SQL on any table (get_filtered_child_rows)
	for m in filter(None, (method, dalam(method))):  # the mapper's `method` is a call of its own
		if m.startswith("erpnext.") and m not in ERPNEXT_BOLEH:
			frappe.throw(TOLAK, frappe.PermissionError)
		if m.startswith("frappe.desk.treeview."):  # raw queries: every company's and warehouse's names
			frappe.throw(TOLAK, frappe.PermissionError)
	if method.endswith("user_permission.get_user_permissions"):
		fd["user"] = user  # Frappe pins it only when called by its short name
	if method == "frappe.desk.form.linked_with.get_submitted_linked_docs":  # its tree walk reads with get_all
		if not boleh(fd.get("doctype"), "cancel", doc=fd.get("name")):
			frappe.throw(TOLAK, frappe.PermissionError)
	if method == "frappe.realtime.has_permission" and not fd.get("name"):
		# a doctype room's list_update carries every record's name and who saved it, of every BPT
		if any(frappe.permissions.get_user_permissions(user).get(dt) for dt in DIATUR):
			frappe.throw(TOLAK, frappe.PermissionError)
	# a document's methods (e.g. Plant Floor.make_stock_entry fills any warehouse's qty) need write permission, also
	# through REST: /api/v2/document/<dt>/<name>/method/<m>, and v1's run_method (GET runs it with read only)
	doc = None
	if method in ("run_doc_method", "runserverobj"):
		docs = fd.get("docs") or fd.get("document")
		doc = (json.loads(docs) if isinstance(docs, str) else docs) if docs else {"doctype": fd.get("dt"), "name": fd.get("dn")}
	elif kind == "api" and (nama == "execute_doc_method" or "run_method" in fd):
		doc = {"doctype": args.get("doctype"), "name": args.get("name")}
	if doc is not None:
		dt, dn = doc.get("doctype"), doc.get("name")
		ptype = "read" if (dt, fd.get("method") or fd.get("run_method") or args.get("method")) in BACA_SAJA else "write"
		if not dt or not boleh(dt, ptype, doc=dn if dn and frappe.db.exists(dt, dn) else None):
			frappe.throw(TOLAK, frappe.PermissionError)
	# Frappe answers a record the user can't read with a 500 (IndexError hiding the PermissionError) and an Error Log
	if method == "frappe.desk.notifications.get_open_count" and not (
		fd.get("doctype") and boleh(fd.get("doctype"), "read", doc=fd.get("name"))
	):
		frappe.throw(TOLAK, frappe.PermissionError)
	if path == "/printview" or method.startswith(CETAK):
		dt = fd.get("doctype") or fd.get("doc")
		names = fd.get("name")
		names = json.loads(names) if isinstance(names, str) and names.startswith("[") else [names]
		if dt and any(n and not boleh(dt, "read", doc=n) for n in names):
			if path == "/printview":  # a page: Frappe's 404, as blokir answers, not its error page with the traceback
				from frappe.website.page_renderers.not_found_page import NotFoundPage
				from werkzeug.exceptions import HTTPException

				raise HTTPException(response=NotFoundPage(path).render())
			frappe.throw(TOLAK, frappe.PermissionError)
	if method in LAPORAN:
		if not fd.get("report_name"):  # export_query reads it from the top level: inside form_params it crashed (500)
			frappe.throw(TOLAK, frappe.PermissionError)
		fd.pop("user", None)  # run() filters the rows as this user: never another one
		fd["filters"] = _filter_laporan(fd.get("report_name"), fd.get("filters"))


def _tanpa_cakupan_saya(user: str) -> bool:
	roles = set(frappe.get_roles(user))
	if PERTAMINA in roles or not roles & {OPERATOR, PEMILIK, PERTAMINA_MOR}:
		return False
	up = frappe.permissions.get_user_permissions(user)
	return not (up.get("Plant Floor") if PERTAMINA_MOR in roles and not roles & {OPERATOR, PEMILIK} else up.get("Company"))


def boot(bootinfo):
	"""extend_bootinfo: ERPNext's boot lists every company (name, abbreviation, default accounts); keep the ones this
	user may read."""
	if _bebas(frappe.session.user):
		return
	bootinfo.docs = [
		d for d in bootinfo.get("docs") or []
		if d.get("doctype") != ":Company" or boleh("Company", "read", doc=d.get("name"))
	]


def _filter_laporan(report: str, filters):
	"""A scoped user's report: its company filter is one of its own (set when it is the only one), a warehouse filter
	one it may read."""
	companies = [p.doc for p in frappe.permissions.get_user_permissions(frappe.session.user).get("Company", [])]
	if not companies:
		return filters
	f = json.loads(filters) if isinstance(filters, str) else dict(filters or {})
	if not isinstance(f, dict):
		frappe.throw(TOLAK, frappe.PermissionError)
	if f.get("company") or report in STOK:
		if f.get("company") not in companies:
			if f.get("company") or len(companies) != 1:
				frappe.throw(TOLAK, frappe.PermissionError)
			f["company"] = companies[0]
	for key in ("warehouse", "parent_warehouse"):
		for wh in f.get(key) if isinstance(f.get(key), list) else [f.get(key)]:
			if wh and not boleh("Warehouse", "read", doc=wh):
				frappe.throw(TOLAK, frappe.PermissionError)
	return json.dumps(f)


@frappe.whitelist()
@frappe.read_only()
def laporan(report_name, filters=None, user=None, ignore_prepared_report=False, custom_columns=None, is_tree=False,
	parent_field=None, are_default_filters=True, js_filters=None, skip_total_calculation=False):
	"""frappe.desk.query_report.run, whose rows Frappe filters per user but whose chart some reports build from every
	row (Downtime Analysis): a scoped user's chart is rebuilt from its own rows. Its stop reasons are translated."""
	from frappe.desk.query_report import run

	if not _bebas(frappe.session.user):
		user = None  # rows as the asking user, never another one (saring pops it too)
		filters = _filter_laporan(report_name, filters)  # also here, so no in-process caller skips it
	res = run(report_name, filters, user, ignore_prepared_report, custom_columns, is_tree, parent_field, are_default_filters,
		js_filters, skip_total_calculation)
	if report_name == "Downtime Analysis":  # a Data column, so Desk shows the Select value as stored: in English
		for r in res.get("result") or []:
			if isinstance(r, dict) and r.get("stop_reason"):
				r["stop_reason"] = frappe._(r["stop_reason"])
	if report_name == "Downtime Analysis" and res.get("chart") and not _bebas(frappe.session.user):
		from erpnext.manufacturing.report.downtime_analysis.downtime_analysis import get_chart_data

		rows = [frappe._dict(r) for r in res.get("result") or [] if isinstance(r, dict) and r.get("workstation")]
		res["chart"] = get_chart_data(rows, None)
	return res


# ERPNext endpoints with no permission check of their own: checked here, then ERPNext's function
@frappe.whitelist()
def cari_global(text, start=0, limit=20, doctype=""):
	"""global_search.search (the search bar's "search for" results): Frappe checks only that the user may read the
	doctype, so an owner was shown other BPTs' DOs and warehouses. Keeps the records the user may read and that still
	exist (the index keeps rows of records rolled back or deleted by SQL)."""
	from frappe.utils.global_search import search

	return [
		r for r in search(text, start, limit, doctype)
		if frappe.db.exists(r.doctype, r.name) and boleh(r.doctype, "read", doc=r.name)
	]


@frappe.whitelist()
def stok_lantai(warehouse, start=0, item_code=None, item_group=None):
	"""Plant Floor's Stock Summary tab (plant_floor.get_stock_summary)."""
	from erpnext.manufacturing.doctype.plant_floor.plant_floor import get_stock_summary

	if not boleh("Warehouse", "read", doc=warehouse):
		return []  # Pertamina reads no stock, an owner no other company's: the form's Stock Summary stays empty, no error
	return get_stock_summary(warehouse, start=start, item_code=item_code, item_group=item_group)


@frappe.whitelist()
def stok_bin(item_code, warehouse, company=None, include_child_warehouses=False):
	"""get_item_details.get_bin_details: the stock of one item in one warehouse."""
	from erpnext.stock.get_item_details import get_bin_details

	frappe.has_permission("Warehouse", "read", doc=warehouse, throw=True)
	return get_bin_details(item_code, warehouse, company, include_child_warehouses)


@frappe.whitelist()
def stasiun_lantai(**kwargs):
	"""workstation.get_workstations: the Plant Floor visual's stations and their status."""
	from erpnext.manufacturing.doctype.workstation.workstation import get_workstations

	pf = kwargs.get("plant_floor")
	if not pf or not boleh("Plant Floor", "read", doc=pf):  # without a plant it lists every station
		frappe.throw(TOLAK, frappe.PermissionError)
	kwargs.pop("cmd", None)
	return get_workstations(**kwargs)


def dn_web(doc, ptype="read", user=None, verbose=False):
	"""has_website_permission for Delivery Note. Frappe needs every hook to agree; ERPNext's lets any DO through whose
	customer the user can read (the sample customer is shared), so a print or the /shipments page would show another
	company's DO. A DO is visible to whoever may read it in Desk."""
	return boleh("Delivery Note", "read", doc=doc, user=user)


def ditolak(fn, siapa):
	try:
		fn()
	except frappe.PermissionError:
		frappe.clear_messages()
		return
	raise AssertionError(f"{siapa}: {fn} was not refused")


def tanpa_cakupan() -> list[str]:
	"""Enabled BPT User / Pemilik BPT users with no Company permission, and Pertamina MOR users with no Plant Floor
	permission: they see every BPT."""
	pengguna = frappe.get_all("Has Role", filters={"role": ("in", (OPERATOR, PEMILIK)), "parenttype": "User"}, pluck="parent", distinct=True)
	punya = set(frappe.get_all("User Permission", filters={"allow": "Company"}, pluck="user"))
	mor = frappe.get_all("Has Role", filters={"role": PERTAMINA_MOR, "parenttype": "User"}, pluck="parent", distinct=True)
	pengguna += mor
	punya |= {u for u in mor if frappe.db.exists("User Permission", {"user": u, "allow": "Plant Floor"})}
	return sorted(u for u in pengguna if u not in punya and u != "Administrator" and frappe.db.get_value("User", u, "enabled"))


def _check():
	"""Each seeded user sees exactly its own BPTs, through lists, reports, the twin and the APIs; Pertamina sees every
	BPT but no stock. Read-only: `bench --site bpt.localhost execute bpt.peran._check` (after setup.seed_demo)."""
	from frappe.desk.query_report import run
	from werkzeug.exceptions import HTTPException
	from werkzeug.test import EnvironBuilder
	from werkzeug.wrappers import Request

	from bpt import api, blokir, pengiriman, setup

	def minta(path, verb="GET", **form):  # saring on a request as Frappe would route it; True = refused
		frappe.local.request = Request(EnvironBuilder(path=path, method=verb).get_environ())
		frappe.local.form_dict = frappe._dict(form)
		try:
			blokir.tolak()
			saring()
			return False
		except (frappe.PermissionError, HTTPException):  # blokir answers a refused web page with its 404 page
			frappe.clear_messages()
			return True
		finally:
			frappe.local.request = None

	def jalan_pintas(user, pf, lain_company):  # the sweep of 2026-10-21: other spellings of refused paths
		m = "/api/method/"
		assert minta("/api/v2/method/Stock Entry/get_bin_details", item_code=stok.TABUNG, warehouse="x"), user
		assert minta("/api/v2/method/Company/get_children"), user
		assert minta("/api/v2/method/Delivery Note/update_delivery_note_status", "POST", docname="x", status="Closed"), user
		assert minta(m + "erpnext.stock.utils.get_stock_balance/", item_code=stok.TABUNG), user
		assert minta(m + "frappe.desk.treeview.get_children/x"), user
		assert minta(f"/api/v2/document/Plant Floor/{pf}/method/make_stock_entry"), user
		assert minta(f"/api/resource/Plant Floor/{pf}", run_method="make_stock_entry"), user
		assert minta("/orders/") and minta("/Orders"), user
		# aliases and go-betweens (recheck 2026-10-21): judged by the function, and the method a mapper is asked to call
		assert minta(m + "frappe.model.mapper.make_mapped_doc", method="erpnext.stock.utils.get_latest_stock_qty",
			source_name=stok.TABUNG), user
		assert minta(m + "frappe.model.mapper.map_docs", method="frappe.desk.doctype.number_card.number_card.create_number_card",
			source_names="[]", target_doc="{}"), user
		assert minta(m + "frappe.client.search_widget", doctype="Delivery Note Item",
			query="erpnext.controllers.queries.get_filtered_child_rows") is False and "query" not in frappe.form_dict, user
		minta(m + "frappe.model.create_new.get_user_permissions", user="Administrator")
		assert frappe.form_dict.get("user") == user, "get_user_permissions alias not pinned"
		assert minta("/api/v2/method/Stock Entry/get_bin_details"), user  # an alias of an overridden method
		if lain_company:
			assert minta(m + "bpt.peran.laporan", report_name="Stock Ledger", filters=json.dumps({"company": lain_company})), user
			assert minta(m + "frappe.desk.query_report.run/", report_name="Stock Ledger", filters=json.dumps({"company": lain_company})), user
		assert minta(m + "frappe.desk.query_report.export_query", "POST",
			form_params=json.dumps({"report_name": "Stock Balance", "file_format_type": "Excel"})), user
		assert not minta(m + "frappe.desk.form.load.getdoc", doctype="Plant Floor", name=pf), user

	situs = {s["kode"]: s for s in setup.SITUS if s["pemilik"]}  # the BPTs with demo owners and operators
	semua = frappe.get_all("Plant Floor", filters={"bpt_kode": ("is", "set")}, pluck="name")
	assert len(semua) >= 2, "run bpt.setup.seed_demo first"
	assert not tanpa_cakupan(), f"BPT users without a Company permission see every BPT: {tanpa_cakupan()}"
	hasil = {}
	try:
		for kode, s in situs.items():
			lain = [x for x in semua if x != s["pf"]]
			for user in (s["pemilik"], s["operator"]):
				frappe.set_user(user)
				lihat = lambda dt, field: set(frappe.get_list(dt, pluck=field, distinct=True))  # noqa: E731
				assert lihat("Plant Floor", "name") == {s["pf"]}, (user, lihat("Plant Floor", "name"))
				assert lihat("Retest Tabung", "plant_floor") == {s["pf"]}, user
				assert lihat("Tabung LPG", "bpt_terakhir") <= {s["pf"], None}, user
				assert lihat("Workstation", "plant_floor") == {s["pf"]}, user
				ws = lihat("Workstation", "name")
				assert {d.workstation for d in frappe.get_list("Downtime Entry", fields=["workstation"])} <= ws, user
				assert lihat("Stock Entry", "company") == {s["company"]} and lihat("Delivery Note", "company") <= {s["company"]}, user
				assert api.default_plant_floor() == s["pf"] and [x["name"] for x in api.peta()["sites"]] == [s["pf"]], user
				for pf in lain:
					try:
						api.twin_snapshot(pf)
						raise AssertionError(f"{user} read the twin of {pf}")
					except frappe.PermissionError:
						frappe.clear_messages()
				other = {frappe.db.get_value("Plant Floor", pf, "company") for pf in lain}
				for company in other:
					try:
						pengiriman.isi(5, company)
						raise AssertionError(f"{user} listed {company}'s cylinders")
					except frappe.PermissionError:
						frappe.clear_messages()
				assert frappe.has_permission("Stock Settings", "read"), f"{user}'s Stock Entry form can't read Stock Settings"
				for r in cari_global("Gudang BPT"):  # the search bar listed every company's gudang and DOs
					assert r.doctype != "Warehouse" or frappe.db.get_value("Warehouse", r.name, "company") == s["company"], (user, r.name)
				# query reports: rows only through their Link columns
				dt = run("Downtime Analysis", {"from_date": "2000-01-01", "to_date": "2100-01-01"})["result"]
				assert {r.get("workstation") for r in dt if isinstance(r, dict)} <= ws, user
				sp = run("Stock Projected Qty", {"company": s["company"]})["result"]
				assert {r.get("warehouse") for r in sp if isinstance(r, dict) and r.get("warehouse")} <= {stok.gudang(s["company"])}, user
				# the leak hunt's paths (2026-10-20): reports held to the user's company, ERPNext endpoints checked
				dt = laporan("Downtime Analysis", {"from_date": "2000-01-01", "to_date": "2100-01-01"})
				assert set((dt.get("chart") or {}).get("data", {}).get("labels", [])) <= ws, (user, dt.get("chart"))
				assert json.loads(_filter_laporan("Stock Projected Qty", {}))["company"] == s["company"]
				for company in other:
					ditolak(lambda c=company: _filter_laporan("Stock Projected Qty", {"company": c}), user)
					ditolak(lambda c=company: _filter_laporan("Stock Ledger", {"company": c}), user)
					assert stok_lantai(stok.gudang(company)) == [], user
					ditolak(lambda c=company: stok_bin(stok.TABUNG, stok.gudang(c)), user)
					assert not dn_web(frappe.get_last_doc("Delivery Note", {"company": company}), user=user), user
				for pf in lain:
					ditolak(lambda p=pf: stasiun_lantai(plant_floor=p), user)
				ditolak(lambda: stasiun_lantai(), user)
				jalan_pintas(user, s["pf"], sorted(other)[0])
				hasil[user] = len(lihat("Retest Tabung", "name"))
		frappe.set_user(setup.PERTAMINA_USER)
		assert set(frappe.get_list("Plant Floor", pluck="name")) == set(semua)
		assert {x["name"] for x in api.peta()["sites"]} == set(semua)
		for pf in semua:
			api.twin_snapshot(pf)
		for dt in ("Stock Entry", "Delivery Note", "Customer", "Item", "Stock Ledger Entry", "Warehouse"):
			assert not frappe.has_permission(dt, "read"), f"Pertamina reads {dt}"
		frappe.local.message_log = []
		assert stok_lantai(stok.gudang(situs["SMD"]["company"])) == [], "Pertamina reads a stock summary"
		assert not frappe.local.message_log, "the Plant Floor form shows Pertamina a permission dialog"
		ditolak(lambda: stok_bin(stok.TABUNG, stok.gudang(situs["SMD"]["company"])), "Pertamina")
		# DO numbers are stock and shipping: Tabung LPG.do_terakhir sits on permlevel 1, which Pertamina lacks
		tab = frappe.get_list("Tabung LPG", filters={"status": "Beredar"}, limit=1, pluck="name")[0]
		assert not frappe.get_doc("Tabung LPG", tab).has_permlevel_access_to("do_terakhir"), "Pertamina reads do_terakhir"
		hasil[setup.PERTAMINA_USER] = frappe.db.count("Retest Tabung")
		# Pertamina MOR: operations only, the BPTs of its MOR
		frappe.set_user(setup.MOR_USER)
		mor = frappe.db.get_value("User", setup.MOR_USER, "bpt_mor")
		punya = set(frappe.get_all("Plant Floor", filters={"bpt_mor": mor, "bpt_kode": ("is", "set")}, pluck="name"))
		assert punya and set(frappe.get_list("Plant Floor", pluck="name")) == punya, (mor, punya)
		assert set(frappe.get_list("Retest Tabung", pluck="plant_floor", distinct=True)) == punya
		assert api.peta()["mor"] == int(mor.split()[-1]) and {x["name"] for x in api.peta()["sites"]} == punya
		for pf in set(semua) - punya:
			ditolak(lambda p=pf: api.twin_snapshot(p), "Pertamina MOR")
		for dt in ("Stock Entry", "Delivery Note", "Warehouse"):
			assert not frappe.has_permission(dt, "read"), f"Pertamina MOR reads {dt}"
		assert not frappe.get_doc("Tabung LPG", frappe.get_list("Tabung LPG", limit=1, pluck="name")[0]).has_permlevel_access_to("do_terakhir")
		hasil[setup.MOR_USER] = len(frappe.get_list("Retest Tabung", pluck="name"))
		jalan_pintas(setup.MOR_USER, sorted(punya)[0], None)
		# its own User record: the MOR is permlevel 1 (System Manager), so a self-chosen MOR is dropped on save
		diri = frappe.get_doc("User", setup.MOR_USER)
		diri.bpt_mor = "MOR 1" if mor != "MOR 1" else "MOR 2"
		diri.save()
		assert frappe.db.get_value("User", setup.MOR_USER, "bpt_mor") == mor, "a MOR user moved itself"
		assert set(frappe.get_all("User Permission", filters={"user": setup.MOR_USER, "allow": "Plant Floor"}, pluck="for_value")) == punya
		frappe.set_user("Administrator")  # the role given after the MOR still scopes the user (leak hunt 2026-10-20)
		baru = frappe.get_doc({"doctype": "User", "email": "uji-mor@contoh.test", "first_name": "Uji", "send_welcome_email": 0,
			"bpt_mor": "MOR 1"}).insert(ignore_permissions=True)
		baru.add_roles(PERTAMINA_MOR)
		assert set(frappe.get_all("User Permission", filters={"user": baru.name, "allow": "Plant Floor"}, pluck="for_value")) == set(
			frappe.get_all("Plant Floor", filters={"bpt_mor": "MOR 1", "bpt_kode": ("is", "set")}, pluck="name")), "role after MOR"
		assert not _tanpa_cakupan_saya(baru.name)
	finally:
		frappe.set_user("Administrator")
		frappe.local.form_dict = frappe._dict()
		frappe.db.rollback()
	return f"ok: retests visible {hasil}"

