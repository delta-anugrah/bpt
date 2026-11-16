"""Who sees which BPT (Jesse 2026-10-20). Four roles, plus Paket Max (`MAX`) for owners and operators on the Max package:

- Pertamina reads every BPT: retests, cylinders, BPT Live, Laporan and Asisten. No stock, DOs or customers, and no
  station or downtime screens (it has no DocPerms for them, see setup.ensure_setup; BPT Live reads stations through
  the BPT).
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
# owners and operators of a company on the Max package (Company.bpt_paket; blank counts as Max): BPT Live, Asisten BPT,
# stations, downtime, stock and DOs. Pro keeps retests, cylinders and Laporan (Jesse 2026-10-22). Given only by `atur`.
MAX = "Paket Max"
# BPT sidebar links only Administrator and System Managers keep, and only in mode tunggal (`boot`): owners read
# Company (BACA_PRO), so "Perusahaan (Paket)" would show them the package form; on the cloud the package is set on
# the Bengkel page (bengkel.ubah_paket), and the copy holds no package (Company is not replicated)
SIDEBAR_ADMIN = ("Company",)  # the package: Administrator's, in tunggal only
# the demo switches, in Frappe's System sidebar since 2026-11-16 (`setup._sidebar_sistem`): tunggal only (`boot`)
SIDEBAR_DEMO = ("Mesin Demo", "SPBE Demo")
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
	"""Scope `user` to `company`: all its BPTs (an owner, `plant_floor` None) or the given one(s) (an
	operator; an empty list is none, never all: fix round 2 I5). Idempotent; drops permissions of these four
	doctypes that no longer apply."""
	from bpt.replikasi import akun

	dibuat = akun.dibuat_pemilik(user)
	if dibuat and dibuat != company:  # an account an owner created stays that company's (leak hunt H1)
		frappe.throw(akun.TIDAK, frappe.PermissionError)
	if plant_floor is None:
		pfs = bpt_dari(company)
	else:
		pfs = [plant_floor] if isinstance(plant_floor, str) else list(plant_floor)
	if any(frappe.db.get_value("Plant Floor", pf, "company") != company for pf in pfs):
		frappe.throw(f"BPT {', '.join(pfs)} bukan milik {company}.")
	root = frappe.db.get_value("Warehouse", {"company": company, "is_group": 1, "parent_warehouse": ("is", "not set")})
	ingin = {("Company", company), *(("Plant Floor", pf) for pf in pfs)}
	if root:
		ingin.add(("Warehouse", root))
	if pfs:
		ingin |= {("Workstation", ws) for ws in frappe.get_all("Workstation", filters={"plant_floor": ("in", pfs)}, pluck="name")}
	_tulis(user, ingin)
	# no Paket Max without a BPT, owner or operator (J4, K1): with no Workstation permission Max's downtime
	# list (no company field) would be every BPT's, and its screens filter stations by those permissions
	maks = frappe.db.get_value("Company", company, "bpt_paket") != "Pro" and bool(pfs)
	# a user holding a role this mode forbids can't be saved (akun.cek_user); it can't sign in either, so skip it
	# instead of failing migrate
	if maks != (MAX in frappe.get_roles(user)) and not akun.terlarang(akun.peran_user(user) | {MAX}):
		frappe.flags.bpt_peran = True  # the User save must not run sinkron again
		try:
			u = frappe.get_doc("User", user)
			# the owner's screen (replikasi.akun_pemilik) runs this in an owner's session, who has no write on
			# User; atur is not whitelisted, its callers check the target first
			u.flags.ignore_permissions = True
			u.add_roles(MAX) if maks else u.remove_roles(MAX)
		finally:
			frappe.flags.bpt_peran = False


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
	rows = frappe.get_all("User Permission", filters=filters, fields=["user", "for_value"], distinct=True)
	from bpt.replikasi import akun

	# an owner-created account with a Company permission of another company (written past atur): no scope at
	# all, fail closed, instead of failing a migrate or another user's save (leak hunt H1)
	asing = {up.user for up in rows if (d := akun.dibuat_pemilik(up.user)) and d != up.for_value}
	for u in asing:
		_tulis(u, set())
	for up in rows:
		if up.user in asing or frappe.db.get_value("User", up.user, "enabled") is None:
			continue
		if PEMILIK in frappe.get_roles(up.user):
			atur(up.user, up.for_value)
		else:
			pfs = frappe.get_all("User Permission", filters={"user": up.user, "allow": "Plant Floor"}, pluck="for_value")
			atur(up.user, up.for_value, [pf for pf in pfs if frappe.db.get_value("Plant Floor", pf, "company") == up.for_value])


def jaga_izin(doc, method=None):
	"""doc_events User Permission `validate` (insert and edit): an account an owner created
	(`User.bpt_dibuat_pemilik`) gets no Company, Plant Floor, Workstation or Warehouse permission outside that
	company, whoever writes it (fix round 2 I1: an edited Company row skipped `ubah`, which runs on insert
	only). `_tulis` (flag `bpt_peran`) writes only what `atur` derived after its own company check."""
	if frappe.flags.bpt_peran or doc.allow not in DIATUR:
		return
	from bpt.replikasi import akun

	dibuat = akun.dibuat_pemilik(doc.user)
	if not dibuat:
		return
	bpt = set(bpt_dari(dibuat))
	sah = {
		"Company": lambda v: v == dibuat,
		"Plant Floor": lambda v: v in bpt,
		"Workstation": lambda v: frappe.db.get_value("Workstation", v, "plant_floor") in bpt,
		"Warehouse": lambda v: frappe.db.get_value("Warehouse", v, "company") == dibuat,
	}[doc.allow]
	if not sah(doc.for_value):
		frappe.throw(akun.TIDAK, frappe.PermissionError)


def ubah(doc, method=None):
	"""doc_events: a new or moved Workstation / Plant Floor, a Company or Plant Floor permission added or
	edited in Desk, or a company's package."""
	if frappe.flags.bpt_peran or frappe.flags.in_install or frappe.flags.in_migrate:
		return
	if doc.doctype == "Company":
		if doc.has_value_changed("bpt_paket"):
			for user in frappe.get_all("User Permission", filters={"allow": "Company", "for_value": doc.name}, pluck="user", distinct=True):
				sinkron(user)
	elif doc.doctype == "User Permission":
		# a Plant Floor added in Desk after the Company brings its stations and Paket Max now (J1: without its
		# Workstation permissions a Max operator's downtime list was every BPT's until the next sinkron) runs
		# on insert and on every save (K2: an edited Plant Floor or Company row left the old stations, and the
		# edited row itself, until the next sinkron); an edit that moved the row to another user re-scopes
		# both
		lama = doc.get_doc_before_save()
		users = []
		if lama and lama.allow in ("Company", "Plant Floor") and (lama.user, lama.allow, lama.for_value) != (
			doc.user, doc.allow, doc.for_value
		):
			users.append(lama.user)
		berubah = not lama or (lama.user, lama.allow, lama.for_value) != (doc.user, doc.allow, doc.for_value)
		if doc.allow in ("Company", "Plant Floor") and berubah:
			from bpt.replikasi import akun

			dibuat = akun.dibuat_pemilik(doc.user)
			# refuse in Desk, not clear (H1)
			if doc.allow == "Company" and dibuat and dibuat != doc.for_value:
				frappe.throw(akun.TIDAK, frappe.PermissionError)
			users.append(doc.user)
		for user in dict.fromkeys(users):
			sinkron(user)
	elif doc.doctype == "User":  # every save: the role may come after the MOR (idempotent, one user)
		if doc.get("bpt_mor") or PERTAMINA_MOR in {r.role for r in doc.get("roles", [])}:
			sinkron(doc.name)
	elif doc.doctype == "Workstation" and doc.has_value_changed("plant_floor"):
		sinkron()
	elif doc.doctype == "Plant Floor" and any(
		doc.has_value_changed(f) for f in ("company", "bpt_kode", "bpt_mor", "bpt_nonaktif")
	):
		if any(doc.has_value_changed(f) for f in ("company", "bpt_kode", "bpt_mor")):
			sinkron()
		# its Alokasi row, MOR and Nonaktif mark now, not at the next migrate (alokasi imports peran)
		from bpt import alokasi

		alokasi.sinkron()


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
# single-record reads and permission probes: a child row named here is judged by its parent DocType alone (Frappe's
# has_child_permission finds no parent_doc on a name or a row loaded on its own), so a Delivery Note reader read
# another BPT's Delivery Note Item by name (leak hunt 2026-11-14). Desk reads child rows only through the parent.
ANAK_METODE = {
	"frappe.client.get", "frappe.client.has_permission", "frappe.client.get_doc_permissions",
	"frappe.desk.form.load.getdoc", "frappe.desk.form.load.get_docinfo", "frappe.realtime.has_permission",
}
ANAK_API = {"read_doc", "copy_doc"}  # /api/resource/<dt>/<name>, /api/v2/document/<dt>/<name>[/copy]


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
	from bpt.blokir import _docs, dalam, panggilan

	fd, user = frappe.form_dict, frappe.session.user
	kind, nama, args = panggilan()  # resolved as Frappe will run it: no spelling of the path slips past
	method = nama if kind == "method" else ""
	path = nama if kind == "web" else frappe.request.path
	# ganti_sandi is open to every user, scope or not: a marked account (temporary password) must reach it
	# with an empty scope; it changes only the caller's own password, needs the old one, is rate-limited and
	# works wherever 2FA is required (sumber, salinan)
	if method in ("logout", "frappe.auth.logout", "login", "bpt.replikasi.akun.ganti_sandi") or kind == "web":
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
	anak = []
	if method in ANAK_METODE:
		# every candidate: get_docinfo judges `doc` even when `doctype` names a parent
		anak = [fd.get("doctype"), *(d.get("doctype") for d in _docs())]
	elif kind == "api" and nama in ANAK_API:
		anak = [args.get("doctype")]
	if any(dt and frappe.is_table(str(dt)) for dt in anak):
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
		# a child row is judged by its parent DocType alone (boleh with a name has no parent_doc), so a Delivery Note
		# reader printed another company's Delivery Note Item: no print of a table at all (leak hunt 2026-11-14)
		if any(frappe.is_table(str(t)) for t in _dt_cetak(fd)) or (
			dt and any(n and not boleh(dt, "read", doc=n) for n in names)
		):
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


def _dt_cetak(fd) -> list:
	"""Every DocType a print request names: `doctype`, `doc`, a JSON doc's `doctype` and each key of
	download_multi_pdf's dict form {doctype: [names]}."""
	hasil = []
	for v in (fd.get("doctype"), fd.get("doc")):
		if isinstance(v, str) and v.lstrip().startswith("{"):
			try:
				v = json.loads(v)
			except ValueError:
				pass
		if isinstance(v, dict):
			hasil += [v.get("doctype"), *v]
		elif v:
			hasil.append(v)
	return [t for t in hasil if t]


def _tanpa_cakupan_saya(user: str) -> bool:
	roles = set(frappe.get_roles(user))
	if PERTAMINA in roles or not roles & {OPERATOR, PEMILIK, MAX, PERTAMINA_MOR}:
		return False
	up = frappe.permissions.get_user_permissions(user)
	if PERTAMINA_MOR in roles and not roles & {OPERATOR, PEMILIK, MAX}:
		return not up.get("Plant Floor")
	# no BPT, operator (all of its own were another company's, I5) or owner (onboarded before its BPT, or its
	# only BPT moved away, L1): Retest Tabung and Tabung LPG link only a Plant Floor, so Frappe would filter
	# nothing
	return not up.get("Company") or not up.get("Plant Floor")


def boot(bootinfo):
	"""extend_bootinfo: ERPNext's boot lists every company (name, abbreviation, default accounts); keep the ones this
	user may read. First the copy's flags (every user, Administrator too), which never fail Desk."""
	try:
		from bpt import asisten
		from bpt.replikasi import kunci, mode

		bootinfo.bpt_mode = mode()
		bootinfo.bpt_hanya_baca = kunci.hanya_baca()
		bootinfo.bpt_asisten = asisten.aktif()
		# an account with a temporary password: Desk shows the change-password dialog (replikasi/akun.py)
		from bpt.replikasi import akun

		bootinfo.bpt_sandi_sementara = akun.perlu_ganti(frappe.session.user)
	except Exception:
		try:
			frappe.log_error("BPT: peran.boot kunci")
		except Exception:  # boot must never fail, not even in its error path
			pass
		# no Asisten button when the flags are unknown (fail closed); the server fence answers any write anyway
		bootinfo.setdefault("bpt_asisten", False)
		bootinfo.setdefault("bpt_hanya_baca", [])
		bootinfo.setdefault("bpt_sandi_sementara", False)
	try:  # boot must never fail: any error (a sidebar or doc of an unexpected shape, a permission check) fails closed
		from bpt.replikasi import mode

		bebas = _bebas(frappe.session.user)
		bpt_sb = (bootinfo.get("workspace_sidebar_item") or {}).get("bpt")
		if bpt_sb and "items" in bpt_sb and (not bebas or mode() != "tunggal"):
			# an item of another shape is left alone: Administrator's Desk must not lose its sidebars over it
			bpt_sb["items"] = [i for i in bpt_sb["items"] if not (isinstance(i, dict) and i.get("link_to") in SIDEBAR_ADMIN)]
		sistem_sb = (bootinfo.get("workspace_sidebar_item") or {}).get("system")
		if sistem_sb and "items" in sistem_sb and mode() != "tunggal":
			sistem_sb["items"] = [
				i for i in sistem_sb["items"]
				if not (isinstance(i, dict) and (i.get("link_to") in SIDEBAR_DEMO or (i.get("type") == "Section Break" and i.get("label") == "Demo")))
			]
		if bebas:
			return
		# Frappe lists a module's sidebar for anyone reading one doctype in it, and a page picks the first sidebar that lists
		# it: Pro and Pertamina read Plant Floor, so its form opened under a Manufacturing sidebar of that one item. Without
		# Max: no Manufacturing or Stock sidebar; Pro (owners and operators) no BPT sidebar either: Laporan and Alokasi are its only ones.
		roles, sidebar = set(frappe.get_roles()), bootinfo.get("workspace_sidebar_item") or {}
		if MAX not in roles:
			for s in ("manufacturing", "stock"):
				sidebar.pop(s, None)
			if roles & {OPERATOR, PEMILIK} and not roles & {PERTAMINA, PERTAMINA_MOR}:
				sidebar.pop("bpt", None)
			elif roles & {PERTAMINA, PERTAMINA_MOR} and not roles & {OPERATOR, PEMILIK}:
				# Pertamina's plan (Jesse 2026-10-22): the twin, Laporan, Alokasi and the Asisten. BPT's sidebar is BPT Live alone:
				# the records are Laporan's (its Data section)
				if sidebar.get("bpt"):
					items = sidebar["bpt"].get("items") or []
					sidebar["bpt"] = {**sidebar["bpt"], "items": [i for i in items if i.get("link_to") == "bpt-live"]}
		bootinfo.docs = [
			d for d in bootinfo.get("docs") or []
			if d.get("doctype") != ":Company" or boleh("Company", "read", doc=d.get("name"))
		]
	except Exception:
		_boot_tertutup(bootinfo)


def _boot_tertutup(bootinfo):
	"""boot's error path: no BPT, Manufacturing or Stock sidebar and no company in the boot, rather than more than the
	user may see. Never raises."""
	try:
		sidebar = bootinfo.get("workspace_sidebar_item")
		if isinstance(sidebar, dict):
			for s in ("bpt", "manufacturing", "stock"):
				sidebar.pop(s, None)
	except Exception:
		pass
	try:
		bootinfo.docs = [d for d in bootinfo.get("docs") or [] if isinstance(d, dict) and d.get("doctype") != ":Company"]
	except Exception:
		try:
			bootinfo.docs = []
		except Exception:
			pass
	try:
		frappe.log_error("BPT: peran.boot")
	except Exception:
		pass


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


BARU_LANTAI = "new-plant-floor-"  # Frappe's name for a Plant Floor form not saved yet


@frappe.whitelist()
def stasiun_lantai(**kwargs):
	"""workstation.get_workstations: the Plant Floor visual's stations and their status."""
	from erpnext.manufacturing.doctype.workstation.workstation import get_workstations

	pf = kwargs.get("plant_floor")
	# an unsaved Plant Floor form asks with its temporary name: the read check answered 404 and a red dialog for a
	# System Manager on the cloud (e2e crawl, 2026-11-06). Only that name shape, so no other name becomes an oracle
	if isinstance(pf, str) and pf.startswith(BARU_LANTAI) and not frappe.db.exists("Plant Floor", pf):
		return []
	if not pf or not boleh("Plant Floor", "read", doc=pf):  # without a plant it lists every station
		frappe.throw(TOLAK, frappe.PermissionError)
	if not boleh("Workstation"):  # the station board is Max (Pro and Pertamina have no station screens): none
		return []
	kwargs.pop("cmd", None)
	baris = get_workstations(**kwargs)
	for b in baris:  # ERPNext's board template prints the status as is, no __(): "Production" (Abel 2026-10-28)
		if isinstance(b, dict) and b.get("status"):
			b["status"] = frappe._(b["status"])
	return baris


def dn_web(doc, ptype="read", user=None, verbose=False):
	"""has_website_permission for Delivery Note. Frappe needs every hook to agree; ERPNext's lets any DO through whose
	customer the user can read (the sample customer is shared), so a print or the /shipments page would show another
	company's DO. A DO is visible to whoever may read it in Desk."""
	return boleh("Delivery Note", "read", doc=doc, user=user)


# SPBE Gate data (Phase 4): Pertamina reads every SPBE, a Pertamina MOR user its MOR's, nobody else anything (the
# DocPerms give only System Manager, Pertamina and Pertamina MOR a read). Frappe's User Permission filter knows no
# MOR, so the scope is two hooks per DocType (hooks.py), like Alokasi Tabung's
SPBE_DATA = (
	"Perusahaan SPBE",
	"Kendaraan SPBE",
	"Awak SPBE",
	"Dokumen SPBE",
	"Kunjungan SPBE",
	"Transaksi SPBE",
	"Override SPBE",
)


def mor_spbe(user: str) -> str | None:
	"""The SPBEs `user` reads: None every SPBE (Administrator, System Manager, Pertamina), a MOR ("MOR 3") for a
	Pertamina MOR user whose `bpt_mor` is one of MOR, "" none (anyone else, a MOR user without a valid MOR included)."""
	roles = set(frappe.get_roles(user))
	if user == "Administrator" or roles & {"System Manager", PERTAMINA}:
		return None
	if PERTAMINA_MOR in roles:
		mor = frappe.db.get_value("User", user, "bpt_mor") or ""
		return mor if mor in {f"MOR {n}" for n in MOR} else ""
	return ""


def kondisi_spbe(user=None) -> str:
	"""permission_query_conditions of SPBE."""
	mor = mor_spbe(user or frappe.session.user)
	if mor is None:
		return ""
	return f"`tabSPBE`.`mor` = {frappe.db.escape(mor)}" if mor else "1=0"


def kondisi_data_spbe(user=None, doctype=None) -> str:
	"""permission_query_conditions of the SPBE_DATA DocTypes (Frappe passes `doctype`; without one, none)."""
	mor = mor_spbe(user or frappe.session.user)
	if mor is None:
		return ""
	if not mor or doctype not in SPBE_DATA:
		return "1=0"
	return f"`tab{doctype}`.`spbe` in (select `name` from `tabSPBE` where `mor` = {frappe.db.escape(mor)})"


def kondisi_langkah(user=None) -> str:
	"""permission_query_conditions of Langkah Kunjungan, a second layer: Frappe's qb engine already scopes a child
	list by the parent's conditions and a single row by `has_child_permission` on the parent; this holds the MOR rule
	of the visit should Frappe go back to db_query, which checked only the parent's read (review of Phase 4 Task 1)."""
	mor = mor_spbe(user or frappe.session.user)
	if mor is None:
		return ""
	if not mor:
		return "1=0"
	return (
		"`tabLangkah Kunjungan`.`parenttype` = 'Kunjungan SPBE' and `tabLangkah Kunjungan`.`parent` in "
		"(select k.`name` from `tabKunjungan SPBE` k join `tabSPBE` s on s.`name` = k.`spbe` "
		f"where s.`mor` = {frappe.db.escape(mor)})"
	)


def boleh_spbe(doc, ptype=None, user=None) -> bool:
	"""has_permission of SPBE, SPBE_DATA and Langkah Kunjungan (its visit's SPBE): the same rule per row. The
	Langkah branch is a second layer: Frappe judges a child row by `has_child_permission` on its parent visit first."""
	mor = mor_spbe(user or frappe.session.user)
	if mor is None:
		return True
	if not mor:
		return False
	if doc.doctype == "SPBE":
		punya = doc.mor
	else:
		spbe = doc.spbe if doc.doctype in SPBE_DATA else frappe.db.get_value("Kunjungan SPBE", doc.parent, "spbe")
		punya = spbe and frappe.db.get_value("SPBE", spbe, "mor")
	return bool(punya) and punya == mor


def ditolak(fn, siapa):
	try:
		fn()
	except frappe.PermissionError:
		frappe.clear_messages()
		return
	raise AssertionError(f"{siapa}: {fn} was not refused")


def tanpa_cakupan() -> list[str]:
	"""Enabled users `_tanpa_cakupan_saya` would refuse, judged from the database: a BPT User / Pemilik
	BPT / Paket Max holder with no Company or no Plant Floor permission (owners too, L1), and a Pertamina
	MOR (without those roles) with no Plant Floor permission. Pertamina reads every BPT anyway. Without the
	refusal they would see every BPT."""
	bpt_peran = {OPERATOR, PEMILIK, MAX}
	roles: dict[str, set] = {}
	saring_peran = {"role": ("in", (*bpt_peran, PERTAMINA_MOR, PERTAMINA)), "parenttype": "User"}
	for r in frappe.get_all("Has Role", filters=saring_peran, fields=["parent", "role"]):
		roles.setdefault(r.parent, set()).add(r.role)
	izin: dict[str, set] = {}
	saring_izin = {"allow": ("in", ("Company", "Plant Floor"))}
	for up in frappe.get_all("User Permission", filters=saring_izin, fields=["user", "allow"]):
		izin.setdefault(up.user, set()).add(up.allow)

	def kosong(u, rs):
		if PERTAMINA in rs or not rs & (bpt_peran | {PERTAMINA_MOR}):
			return False
		ada = izin.get(u, set())
		if PERTAMINA_MOR in rs and not rs & bpt_peran:
			return "Plant Floor" not in ada
		return "Company" not in ada or "Plant Floor" not in ada  # owners too (L1)

	return sorted(
		u
		for u, rs in roles.items()
		if u != "Administrator" and kosong(u, rs) and frappe.db.get_value("User", u, "enabled")
	)


def _cek_anak(minta):
	"""A child row read on its own (leak hunt 2026-11-14): Frappe's has_child_permission judged it by the parent
	DocType only, so any Delivery Note or Retest Tabung reader opened another BPT's row by name, and
	`has_permission(child, doc=<name>)` answered for it. Replays every door `saring` shuts and Tabung Dikirim's own
	load_from_db; no SPBE DocType, so it runs on main too."""
	from frappe.client import get as ambil

	from bpt import setup

	situs = {s["kode"]: s for s in setup.SITUS}
	smd, mbd = situs["SMD"], situs["MBD"]

	def baris(dt, company=None, pf=None):
		if pf:
			induk = frappe.get_all("Retest Tabung", filters={"plant_floor": pf}, pluck="name", limit=1)
		else:
			induk = frappe.get_all("Delivery Note", filters={"company": company}, pluck="name", limit=20)
		nama = frappe.db.get_value(dt, {"parent": ("in", induk or [""])}, "name")
		assert nama, f"no {dt} row of {company or pf}: run bpt.setup.seed_demo first"
		return nama

	dikirim = {k: baris("Tabung Dikirim", company=s["company"]) for k, s in (("SMD", smd), ("MBD", mbd))}
	item_smd = baris("Delivery Note Item", company=smd["company"])
	jejak = {k: baris("Jejak Proses Tabung", pf=s["pf"]) for k, s in (("SMD", smd), ("MBD", mbd))}

	def sebagai(user, fungsi):
		frappe.set_user(user)
		try:
			return fungsi()
		finally:
			frappe.set_user("Administrator")
			frappe.local.form_dict = frappe._dict()

	def baca(dt, nama):
		try:
			ambil(dt, nama)
		except frappe.PermissionError:
			frappe.clear_messages()
			return False
		return True

	m = "/api/method/"
	for user in (mbd["operator"], mbd["pemilik"]):
		assert MAX in frappe.get_roles(user) and boleh("Delivery Note", user=user), f"{user} must read DOs (Max)"
		# the controllers' own load_from_db (muat_induk), behind saring's refusal
		for dt, punya in (("Tabung Dikirim", dikirim), ("Jejak Proses Tabung", jejak)):
			assert not sebagai(user, lambda: baca(dt, punya["SMD"])), f"{user} opens SMD's {dt} by frappe.client.get"
			assert sebagai(user, lambda: baca(dt, punya["MBD"])), f"{user} can't open its own {dt}"
		for dt, nama in (("Tabung Dikirim", dikirim["SMD"]), ("Delivery Note Item", item_smd),
			("Jejak Proses Tabung", jejak["SMD"])):
			assert sebagai(user, lambda: minta(m + "frappe.client.get", doctype=dt, name=nama)), (
				f"{user} reads {dt} {nama} by frappe.client.get"
			)
		# prints: a child row is judged by its parent DocType alone there too, so every print door refuses a table
		dni = "Delivery Note Item"
		for path, form in (
			("/printview", {"doctype": dni, "name": item_smd, "format": "Standard"}),
			("/printview/", {"doctype": dni, "name": item_smd, "format": "Standard"}),
			(m + "frappe.utils.print_format.download_pdf", {"doctype": dni, "name": item_smd}),
			(m + "bpt.cetak.pdf", {"doctype": dni, "name": item_smd}),
			(m + "frappe.utils.print_format.download_multi_pdf", {"doctype": dni, "name": json.dumps([item_smd])}),
			(m + "frappe.utils.print_format.download_multi_pdf", {"doctype": json.dumps({dni: [item_smd]}), "name": "x"}),
			(m + "frappe.www.printview.get_html_and_style", {"doc": dni, "name": item_smd}),
		):
			assert sebagai(user, lambda: minta(path, **form)), f"{user} prints {dni} {item_smd} through {path}"
		do_mbd = frappe.db.get_value("Tabung Dikirim", dikirim["MBD"], "parent")
		assert not sebagai(user, lambda: minta("/printview", doctype="Delivery Note", name=do_mbd, format="Standard")), (
			f"{user} can't print its own DO {do_mbd}"
		)

	def cetak_anak(dt, nama):
		from bpt import cetak

		try:
			cetak.pdf(dt, nama)
		except frappe.PermissionError:
			frappe.clear_messages()
			return False
		return True

	# cetak's own layer, behind saring: a direct call (a job, a future caller) refuses a table too
	for dt, nama in (("Jejak Proses Tabung", jejak["SMD"]), ("Delivery Note Item", item_smd)):
		assert not sebagai(mbd["operator"], lambda: cetak_anak(dt, nama)), f"cetak.pdf prints SMD's {dt} for the MBD operator"
	# Pertamina reads every Retest Tabung, still no child row on its own
	assert sebagai(setup.PERTAMINA_USER, lambda: minta(m + "frappe.client.get", doctype="Jejak Proses Tabung",
		name=jejak["SMD"])), "Pertamina reads a Jejak row by frappe.client.get"
	assert not sebagai(setup.PERTAMINA_USER, lambda: minta(m + "frappe.desk.form.load.getdoc", doctype="Retest Tabung",
		name=frappe.db.get_value("Jejak Proses Tabung", jejak["SMD"], "parent"))), "Pertamina's Retest Tabung form is refused"
	for user in (mbd["operator"], setup.MOR_USER):
		nama = jejak["SMD"] if user != setup.MOR_USER else jejak["MBD"]  # mor3 is MOR 3: MBD is MOR 1
		dt = "Jejak Proses Tabung"
		for path, form in (
			(m + "frappe.client.has_permission", {"doctype": dt, "docname": nama}),
			(m + "frappe.client.get_doc_permissions", {"doctype": dt, "docname": nama}),
			(m + "frappe.realtime.has_permission", {"doctype": dt, "name": nama}),
			(m + "frappe.desk.form.load.getdoc", {"doctype": dt, "name": nama}),
			(m + "frappe.desk.form.load.get_docinfo", {"doctype": dt, "name": nama}),
			# a parent in `doctype`, the child in `doc`: get_docinfo judges `doc`
			(m + "frappe.desk.form.load.get_docinfo", {
				"doctype": "Retest Tabung", "doc": frappe.as_json({"doctype": dt, "name": nama}),
			}),
			(m + "frappe.client.get/", {"doctype": dt, "name": nama}),  # v1 drops what follows a "/"
			("/api/method/run", {"cmd": "frappe.client.get", "doctype": dt, "name": nama}),
			(f"/api/resource/{dt}/{nama}", {}),
			(f"/api/v2/document/{dt}/{nama}", {}),
			(f"/api/v2/document/{dt}/{nama}/copy", {}),
		):
			assert sebagai(user, lambda: minta(path, **form)), f"{user} reaches {dt} {nama} through {path}"
	# what a parent form needs stays open: the list of its rows with parent=, and the parent itself
	assert not sebagai(mbd["operator"], lambda: minta(
		m + "frappe.client.get_list", doctype="Tabung Dikirim", parent="Delivery Note", fields='["name"]'
	)), "a child list with parent= is refused"
	assert not sebagai(mbd["operator"], lambda: minta(
		m + "frappe.desk.form.load.getdoc", doctype="Delivery Note",
		name=frappe.db.get_value("Tabung Dikirim", dikirim["MBD"], "parent"),
	)), "the operator's own DO form is refused"
	assert not sebagai(mbd["operator"], lambda: minta(
		m + "frappe.desk.form.load.getdoc", doctype="Retest Tabung",
		name=frappe.db.get_value("Jejak Proses Tabung", jejak["MBD"], "parent"),
	)), "the operator's own Retest Tabung form (with its Jejak rows) is refused"


def _cek_dasbor(pfs: set, user: str):
	"""Dasbor Proses as the current user: every figure from its own BPTs only (dasbor.data runs SQL over bpt_terlihat)."""
	from bpt import dasbor

	akhir = frappe.db.sql("select max(tanggal) from `tabRetest Tabung` where plant_floor in %s", [list(pfs)])[0][0]
	assert dasbor.hari_terakhir()["to_date"] == str(akhir), (user, dasbor.hari_terakhir())
	g = {x["judul"]: x["data"] for x in dasbor.data("2000-01-01", "2100-01-01")["grafik"]}
	n, bocor, blast, dicat = frappe.db.sql("""select count(*), sum(alasan_afkir = 'Bocor'),
		sum(ifnull(alasan_afkir, '') not in ('Bocor', 'Pengembangan') and ifnull(kelas, '') != 'R1'), sum(tebal_cat > 0)
		from `tabRetest Tabung` where plant_floor in %s""", [list(pfs)])[0]
	jumlah = lambda judul, i=None: sum(sum(ds["values"]) for k, ds in enumerate(g[judul]["datasets"]) if i in (None, k))  # noqa: E731
	assert jumlah("Sisa gas per tabung (kg)") == n, (user, "gas histogram")
	assert jumlah("Tabung bocor per hari") == bocor and jumlah("Sandblast per hari", 0) == blast, user
	assert jumlah("Sebaran tebal cat (µm)") == dicat, (user, "paint histogram")
	kode = set(frappe.get_all("Plant Floor", filters={"name": ("in", list(pfs))}, pluck="bpt_kode"))
	assert (set(g["Gas dibuang per BPT (kg)"]["labels"]) == kode) if len(pfs) > 1 else "Gas dibuang per BPT (kg)" not in g, user


def _cek_nonaktif(pf: str, pertamina: str):
	"""A deactivated bengkel (`Plant Floor.bpt_nonaktif`, Abel 2026-11-06) is marked "Nonaktif" on BPT Live's map
	(`api.peta`), its Alokasi row and Rekap Harian's Status column. Writes inside _check's rollback."""
	from frappe.desk.query_report import run

	from bpt import alokasi, api, utils

	frappe.set_user(pertamina)
	sites = api.peta()["sites"]
	assert sites and all(type(s.get("nonaktif")) is bool for s in sites), "api.peta sends no nonaktif per site"
	assert not any(s["nonaktif"] for s in sites), "a seeded BPT is nonaktif: reactivate it (bengkel.aktifkan)"
	frappe.set_user("Administrator")
	utils.relax_snapshot_isolation()  # MariaDB 1020 on the document save
	doc = frappe.get_doc("Plant Floor", pf)
	doc.bpt_nonaktif = 1
	doc.save(ignore_permissions=True)
	frappe.set_user(pertamina)
	assert {s["name"] for s in api.peta()["sites"] if s["nonaktif"]} == {pf}, "api.peta: the deactivated BPT is not nonaktif"
	frappe.set_user("Administrator")
	# on the save itself (peran.ubah), and still after a migrate's sinkron
	assert frappe.db.get_value(alokasi.DT, {"plant_floor": pf}, "nonaktif") == 1, (
		"its Alokasi row is not nonaktif on save (peran.ubah; restart bench start after a hooks.py edit?)")
	alokasi.sinkron()
	assert frappe.db.get_value(alokasi.DT, {"plant_floor": pf}, "nonaktif") == 1, "its Alokasi row is not nonaktif"
	assert not frappe.db.count(alokasi.DT, {"nonaktif": 1, "plant_floor": ("!=", pf)}), "another Alokasi row is nonaktif"
	frappe.set_user(pertamina)
	rows = run("Rekap Harian", {"from_date": "2000-01-01", "to_date": "2100-01-01"})["result"]
	assert any(r["plant_floor"] == pf for r in rows), "no Rekap Harian row for the deactivated BPT"
	assert all(r.get("status") == ("Nonaktif" if r["plant_floor"] == pf else "") for r in rows), "Rekap Harian's Status"
	frappe.set_user("Administrator")
	doc.reload()
	doc.bpt_nonaktif = 0
	doc.save(ignore_permissions=True)
	assert not frappe.db.count(alokasi.DT, {"nonaktif": 1}), "reactivated, its Alokasi row stays nonaktif"


SPBE_UJI = (  # (kode, MOR, a visit's name) of the two test SPBEs `_cek_spbe` inserts inside _check's rollback
	("CEK-SPBE-1", "MOR 1", "0b5c1f0e-1111-4c1e-9a11-000000000001"),
	("CEK-SPBE-3", "MOR 3", "0b5c1f0e-3333-4c1e-9a11-000000000003"),
)


def _cek_spbe(pemilik: str, operator: str, minta=None):
	"""SPBE data (Phase 4): Pertamina reads every SPBE and its visits, a MOR user its MOR's only (an empty
	`bpt_mor`: none), owners and operators nothing. Writes inside _check's rollback."""
	from bpt import setup

	assert frappe.db.exists("User", setup.MOR_USER), f"no {setup.MOR_USER}: run bpt.setup.seed_demo first"
	assert frappe.db.exists("DocType", "SPBE"), "no DocType SPBE: run bench --site bpt.localhost migrate"
	ingin = {
		"permission_query_conditions": {
			"SPBE": "bpt.peran.kondisi_spbe",
			**{dt: "bpt.peran.kondisi_data_spbe" for dt in SPBE_DATA},
			"Langkah Kunjungan": "bpt.peran.kondisi_langkah",
		},
		"has_permission": {dt: "bpt.peran.boleh_spbe" for dt in ("SPBE", *SPBE_DATA, "Langkah Kunjungan")},
	}
	for hook, per_dt in ingin.items():
		h = frappe.get_hooks(hook)
		for dt, fungsi in per_dt.items():
			assert h.get(dt) == [fungsi], f"hooks.py {hook}[{dt}] is {h.get(dt)}, want [{fungsi}] (keep _SPBE_DATA in step)"
	frappe.set_user("Administrator")
	# no HTML in a SPBE's typed text: it is replicated (the copy stops on a `<`) and drawn on screens
	# (Frappe's own validate_name refuses `<`/`>` in a name; the kode case checks one it lets through)
	for field, nilai in (("kode", "CEK&1"), ("nama_spbe", "SPBE <b>"), ("kota", "Kota ' Co")):
		isi = {"doctype": "SPBE", "kode": "CEK-SPBE-HTML", "nama_spbe": "SPBE Uji", "mor": "MOR 1", field: nilai}
		try:
			frappe.get_doc(isi).insert(ignore_permissions=True)
		except frappe.ValidationError:
			frappe.clear_messages()
		else:
			raise AssertionError(f"SPBE.{field} {nilai!r} was stored")
	langkah = {}
	for kode, mor, nama in SPBE_UJI:
		frappe.get_doc({"doctype": "SPBE", "kode": kode, "nama_spbe": f"SPBE Uji {kode}", "mor": mor}).insert(
			ignore_permissions=True
		)
		k = frappe.get_doc(
			{"doctype": "Kunjungan SPBE", "name": nama, "spbe": kode, "flow": "RECEIVING", "langkah": [{"jenis": "qc"}]}
		).insert(ignore_permissions=True)
		langkah[kode] = k.langkah[0].name
	kode_uji = [k for k, _, _ in SPBE_UJI]
	nama_uji = [n for _, _, n in SPBE_UJI]

	def lihat_langkah(user):
		"""The test visits' steps `user` lists as a child table (`frappe.client.get_list` with parent_doctype)."""
		from frappe.client import get_list

		frappe.set_user(user)
		try:
			baris = get_list(
				"Langkah Kunjungan", fields=["name"], filters={"parent": ("in", nama_uji)},
				parent="Kunjungan SPBE", limit_page_length=0,
			)
			return {b["name"] for b in baris}
		except frappe.PermissionError:
			frappe.clear_messages()
			return set()
		finally:
			frappe.set_user("Administrator")

	assert lihat_langkah(setup.PERTAMINA_USER) == set(langkah.values()), "Pertamina must read every visit's steps"
	assert lihat_langkah(setup.MOR_USER) == {langkah["CEK-SPBE-3"]}, (
		f"mor3 lists another MOR's steps: {lihat_langkah(setup.MOR_USER)} (restart bench start after a hooks.py edit?)"
	)
	for user in (pemilik, operator):
		assert lihat_langkah(user) == set(), f"{user} lists SPBE visit steps"
	langkah_1 = frappe.get_doc("Langkah Kunjungan", langkah["CEK-SPBE-1"])
	assert not boleh_spbe(langkah_1, "read", setup.MOR_USER), "mor3 may read MOR 1's step"
	assert boleh_spbe(frappe.get_doc("Langkah Kunjungan", langkah["CEK-SPBE-3"]), "read", setup.MOR_USER)
	# Frappe's own door for a child row: judged through its parent visit (has_child_permission)
	assert not frappe.has_permission("Langkah Kunjungan", doc=langkah_1, user=setup.MOR_USER), (
		"frappe.has_permission lets mor3 read MOR 1's step"
	)
	frappe.clear_messages()
	langkah_3 = frappe.get_doc("Langkah Kunjungan", langkah["CEK-SPBE-3"])
	assert frappe.has_permission("Langkah Kunjungan", doc=langkah_3, user=setup.MOR_USER), "mor3 can't read its step"

	def lihat(user):
		"""(SPBEs, visits) of the test rows `user` lists; a refusal counts as none."""
		frappe.set_user(user)
		try:
			return (
				set(frappe.get_list("SPBE", filters={"name": ("in", kode_uji)}, pluck="name")),
				set(frappe.get_list("Kunjungan SPBE", filters={"name": ("in", nama_uji)}, pluck="name")),
			)
		except frappe.PermissionError:
			frappe.clear_messages()
			return set(), set()
		finally:
			frappe.set_user("Administrator")

	assert lihat(setup.PERTAMINA_USER) == (set(kode_uji), set(nama_uji)), "Pertamina must read every SPBE and visit"
	assert lihat(setup.MOR_USER) == ({"CEK-SPBE-3"}, {SPBE_UJI[1][2]}), (
		f"mor3 must read MOR 3's SPBE only: {lihat(setup.MOR_USER)} (restart bench start after a hooks.py edit?)"
	)
	for user in (pemilik, operator):
		assert lihat(user) == (set(), set()), f"{user} reads SPBE data"
	assert not frappe.has_permission("Kunjungan SPBE", doc=SPBE_UJI[0][2], user=setup.MOR_USER), (
		"mor3 may open MOR 1's visit"
	)
	frappe.clear_messages()
	assert frappe.has_permission("Kunjungan SPBE", doc=SPBE_UJI[1][2], user=setup.MOR_USER), "mor3 can't open its visit"
	assert mor_spbe(setup.PERTAMINA_USER) is None and mor_spbe(pemilik) == "", "mor_spbe"
	mor = frappe.db.get_value("User", setup.MOR_USER, "bpt_mor")
	frappe.db.set_value("User", setup.MOR_USER, "bpt_mor", "", update_modified=False)
	try:
		assert lihat(setup.MOR_USER) == (set(), set()), "a MOR user with no bpt_mor reads SPBE data"
	finally:
		frappe.db.set_value("User", setup.MOR_USER, "bpt_mor", mor, update_modified=False)
	assert kondisi_data_spbe(setup.MOR_USER) == "1=0", "kondisi_data_spbe without a doctype must be 1=0"
	_cek_spbe_pintu(nama_uji, minta)


def _cek_spbe_pintu(nama_uji: list, minta):
	"""Frappe's other list doors over the test rows of `_cek_spbe` (Phase 4 Task 2 review, extra 6): a child list of
	Jejak Proses Tabung, reportview's count, the sidebar's group-by count, a child get_value, the doctype-wide room.
	Each guards against a Frappe change (e.g. back to db_query, which checked only the parent's read)."""
	from frappe.client import get_list, get_value
	from frappe.desk.listview import get_group_by_count
	from frappe.desk.reportview import get_count

	from bpt import setup

	situs = {s["kode"]: s for s in setup.SITUS}
	rtb = {k: frappe.db.get_value("Retest Tabung", {"plant_floor": situs[k]["pf"]}, "name") for k in ("SMD", "MBD")}
	assert all(rtb.values()), f"no SMD or MBD retest: run bpt.setup.seed_demo first ({rtb})"
	mor_spbe_3 = set(frappe.get_all("SPBE", filters={"mor": "MOR 3"}, pluck="name"))

	def sebagai(user, fungsi):
		frappe.set_user(user)
		try:
			return fungsi()
		finally:
			frappe.set_user("Administrator")
			frappe.local.form_dict = frappe._dict()

	for user, kode in ((situs["MBD"]["operator"], "MBD"), (setup.MOR_USER, "SMD")):
		induk = sebagai(user, lambda: {r["parent"] for r in get_list(
			"Jejak Proses Tabung", parent="Retest Tabung", fields=["parent"],
			filters={"parent": ("in", list(rtb.values()))}, limit_page_length=0,
		)})
		assert induk == {rtb[kode]}, f"{user} lists Jejak rows of {induk}, want only {rtb[kode]}"

	def hitung():
		frappe.local.form_dict = frappe._dict(doctype="Kunjungan SPBE", filters=json.dumps({"name": ["in", nama_uji]}))
		return get_count()

	assert sebagai(setup.MOR_USER, hitung) == 1, "mor3's reportview count holds another MOR's visit"
	grup = sebagai(setup.MOR_USER, lambda: get_group_by_count("Kunjungan SPBE", "[]", "spbe"))
	assert {g["name"] for g in grup} <= mor_spbe_3 and "CEK-SPBE-3" in {g["name"] for g in grup}, (
		f"mor3's group-by count holds another MOR's SPBE: {grup}"
	)
	lain = sebagai(setup.MOR_USER, lambda: get_value(
		"Langkah Kunjungan", "name", {"parent": SPBE_UJI[0][2]}, parent="Kunjungan SPBE"
	))
	assert not lain, f"mor3 reads MOR 1's visit step by get_value: {lain}"
	# a child row opened on its own (frappe.client.get, /api/resource): Frappe judged it by the parent DocType only
	# (a standalone child has no parent_doc), so every reader of the parent read another tenant's rows (Task 4 extra 5)
	from frappe.client import get as ambil
	from frappe.model.document import Document

	jejak = {k: frappe.db.get_value("Jejak Proses Tabung", {"parent": r}, "name") for k, r in rtb.items()}
	step_1 = frappe.db.get_value("Langkah Kunjungan", {"parent": SPBE_UJI[0][2]}, "name")
	for user, dt, nama in (
		(situs["MBD"]["operator"], "Jejak Proses Tabung", jejak["SMD"]),
		(setup.MOR_USER, "Langkah Kunjungan", step_1),
	):
		def baca(dt=dt, nama=nama):
			try:
				ambil(dt, nama)
			except frappe.PermissionError:
				frappe.clear_messages()
				return False
			return True

		assert not sebagai(user, baca), f"{user} opens {dt} {nama} of another tenant by frappe.client.get"
	assert sebagai(situs["MBD"]["operator"], lambda: bool(ambil("Jejak Proses Tabung", jejak["MBD"]))), "own Jejak row"
	assert isinstance(frappe.get_doc("Langkah Kunjungan", step_1).parent_doc, Document), "a loaded step has no parent"
	if minta:
		frappe.set_user(setup.MOR_USER)
		try:
			assert minta("/api/method/frappe.realtime.has_permission", doctype="Kunjungan SPBE", name=""), (
				"mor3 may join the doctype-wide Kunjungan SPBE room"
			)

			def ruang(nama):  # the SPBE's doc room (Data Kendaraan's live door): saring, then Frappe's own check
				if minta("/api/method/frappe.realtime.has_permission", doctype="SPBE", name=nama):
					return False
				from frappe.realtime import has_permission as boleh_ruang

				try:
					return boleh_ruang("SPBE", nama)
				except frappe.PermissionError:
					frappe.clear_messages()
					return False

			assert not ruang("CEK-SPBE-1"), "mor3 may join MOR 1's SPBE doc room"
			assert ruang("CEK-SPBE-3"), "mor3 can't join its own SPBE doc room"
			# a visit step by name on every single-record door (follow-ups Task 3, item 8): `has_permission(child,
			# doc=<name>)` was an exists-only oracle; saring refuses a table there, Langkah Kunjungan like Jejak
			m, dt = "/api/method/", "Langkah Kunjungan"
			for path, form in (
				(m + "frappe.client.has_permission", {"doctype": dt, "docname": step_1}),
				(m + "frappe.client.get_doc_permissions", {"doctype": dt, "docname": step_1}),
				(m + "frappe.realtime.has_permission", {"doctype": dt, "name": step_1}),
				(m + "frappe.desk.form.load.getdoc", {"doctype": dt, "name": step_1}),
				(m + "frappe.desk.form.load.get_docinfo", {"doctype": dt, "name": step_1}),
				(m + "frappe.desk.form.load.get_docinfo", {
					"doctype": "Kunjungan SPBE", "doc": frappe.as_json({"doctype": dt, "name": step_1}),
				}),
				(m + "frappe.client.get", {"doctype": dt, "name": step_1}),
				(f"/api/resource/{dt}/{step_1}", {}),
				(f"/api/v2/document/{dt}/{step_1}", {}),
				(f"/api/v2/document/{dt}/{step_1}/copy", {}),
			):
				assert minta(path, **form), f"mor3 reaches {dt} {step_1} through {path}"
		finally:
			frappe.set_user("Administrator")
			frappe.local.form_dict = frappe._dict()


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
		# an operator whose BPTs are all another company's gets no BPT, never every BPT: atur's [] is none,
		# None is all (fix round 2 I5); with no BPT it has no scope, so saring refuses it outright
		cek, smd, mbd = "cek-peran-kosong@contoh.invalid", situs["SMD"], situs["MBD"]
		frappe.get_doc({"doctype": "User", "email": cek, "first_name": "Cek", "send_welcome_email": 0,
			"roles": [{"role": OPERATOR}]}).insert(ignore_permissions=True)
		atur(cek, smd["company"], [])
		assert not frappe.db.count("User Permission", {"user": cek, "allow": "Plant Floor"}), (
			"atur([]) gave every BPT")
		frappe.db.set_value("Company", smd["company"], "bpt_paket", "Max")  # rolled back at the end
		atur(cek, smd["company"], [])
		assert MAX not in set(frappe.get_all("Has Role", filters={"parent": cek}, pluck="role")), (
			"atur gave Paket Max to an operator with no BPT (J4)")
		_tulis(cek, {("Company", smd["company"]), ("Plant Floor", mbd["pf"])})
		sinkron(cek)
		assert not frappe.db.count("User Permission", {"user": cek, "allow": "Plant Floor"}), (
			"sinkron widened an operator with only foreign BPTs")
		assert cek in tanpa_cakupan() and _tanpa_cakupan_saya(cek), (
			"an operator with no BPT is not refused as scope-less")
		frappe.set_user(cek)
		assert minta("/api/method/frappe.client.get_list", doctype="Retest Tabung"), (
			"a BPT-less operator listed retests")
		frappe.set_user("Administrator")
		frappe.delete_doc("User", cek, force=True, ignore_permissions=True)
		# J5: a Pertamina MOR who also holds BPT User, with a Company but no BPT permission, is listed too
		cek_mor = "cek-peran-mor@contoh.invalid"
		frappe.get_doc({"doctype": "User", "email": cek_mor, "first_name": "Cek", "send_welcome_email": 0,
			"roles": [{"role": OPERATOR}, {"role": PERTAMINA_MOR}]}).insert(ignore_permissions=True)
		_tulis(cek_mor, {("Company", smd["company"])})
		assert _tanpa_cakupan_saya(cek_mor) and cek_mor in tanpa_cakupan(), (
			"tanpa_cakupan missed a MOR + BPT User")
		frappe.delete_doc("User", cek_mor, force=True, ignore_permissions=True)
		# J1: an operator scoped in Desk, a Company and then a Plant Floor permission (no manual sinkron),
		# gets the BPT's stations and Paket Max, and its downtime list stays inside them
		cek_desk = "cek-peran-desk@contoh.invalid"
		frappe.get_doc({"doctype": "User", "email": cek_desk, "first_name": "Cek", "send_welcome_email": 0,
			"roles": [{"role": OPERATOR}]}).insert(ignore_permissions=True)
		for allow, nilai in (("Company", smd["company"]), ("Plant Floor", smd["pf"])):
			frappe.get_doc({"doctype": "User Permission", "user": cek_desk, "allow": allow,
				"for_value": nilai, "apply_to_all_doctypes": 1}).insert(ignore_permissions=True)
		ws_smd = set(frappe.get_all("Workstation", filters={"plant_floor": smd["pf"]}, pluck="name"))
		ws_cek = set(frappe.get_all("User Permission", filters={"user": cek_desk, "allow": "Workstation"},
			pluck="for_value"))
		assert ws_smd and ws_cek == ws_smd, (
			f"a Desk-scoped operator got stations {len(ws_cek)} of {len(ws_smd)}")
		peran_desk = set(frappe.get_all("Has Role", filters={"parent": cek_desk}, pluck="role"))
		assert MAX in peran_desk, "no Paket Max on Max"
		frappe.clear_cache(user=cek_desk)
		frappe.set_user(cek_desk)
		mati = {d.workstation
			for d in frappe.get_list("Downtime Entry", fields=["workstation"], limit_page_length=0)}
		frappe.set_user("Administrator")
		assert mati <= ws_smd, (
			f"a Desk-scoped operator listed other BPTs' downtime: {sorted(mati - ws_smd)[:5]}")
		frappe.delete_doc("User", cek_desk, force=True, ignore_permissions=True)
		# K1: an owner of a Max company with no BPT yet gets no Paket Max: with no Workstation permission its
		# downtime list (no company field) would be every BPT's. A bare Company row (db_insert: no chart of
		# accounts), rolled back
		kosong = "Cek Peran Tanpa BPT"
		frappe.get_doc({"doctype": "Company", "company_name": kosong, "abbr": "CPTB",
			"default_currency": "IDR", "country": "Indonesia", "bpt_paket": "Max"}).db_insert()
		cek_pemilik = "cek-peran-pemilik@contoh.invalid"
		frappe.get_doc({"doctype": "User", "email": cek_pemilik, "first_name": "Cek", "send_welcome_email": 0,
			"roles": [{"role": PEMILIK}]}).insert(ignore_permissions=True)
		atur(cek_pemilik, kosong)
		assert MAX not in set(frappe.get_all("Has Role", filters={"parent": cek_pemilik}, pluck="role")), (
			"atur gave Paket Max to an owner with no BPT (K1)")
		frappe.clear_cache(user=cek_pemilik)
		frappe.set_user(cek_pemilik)
		try:
			mati = frappe.get_list("Downtime Entry", pluck="name", limit_page_length=0)
		except frappe.PermissionError:
			frappe.clear_messages()
			mati = []
		frappe.set_user("Administrator")
		assert not mati, f"an owner with no BPT listed {len(mati)} downtime entries (K1)"
		# L1: an owner with a Company but no Plant Floor permission is scope-less: Retest Tabung and Tabung
		# LPG link only a Plant Floor, so Frappe would list every BPT's rows. Refused outright (fail closed)
		assert _tanpa_cakupan_saya(cek_pemilik) and cek_pemilik in tanpa_cakupan(), (
			"an owner with no BPT is not scope-less (L1)")
		frappe.set_user(cek_pemilik)
		for dt in ("Retest Tabung", "Tabung LPG"):
			assert minta("/api/method/frappe.client.get_list", doctype=dt), (
				f"an owner with no BPT listed {dt} (L1)")
		frappe.set_user("Administrator")
		frappe.delete_doc("User", cek_pemilik, force=True, ignore_permissions=True)
		# L1: an owner whose only BPT moved to another company keeps its Company permission and loses the BPT:
		# refused, never every BPT's rows. Plant Floor's company is set only once in a form, so by SQL plus
		# the next sinkron (migrate's); moved back afterwards
		frappe.db.set_value("Plant Floor", mbd["pf"], "company", smd["company"])
		sinkron(mbd["pemilik"])
		try:
			assert not frappe.db.count("User Permission", {"user": mbd["pemilik"], "allow": "Plant Floor"}), (
				"an owner kept a BPT that moved to another company (L1)")
			frappe.clear_cache(user=mbd["pemilik"])
			assert _tanpa_cakupan_saya(mbd["pemilik"]), "an owner whose BPT moved away is not scope-less (L1)"
			frappe.set_user(mbd["pemilik"])
			for dt in ("Retest Tabung", "Tabung LPG"):
				assert minta("/api/method/frappe.client.get_list", doctype=dt), (
					f"an owner whose BPT moved away listed {dt} (L1)")
		finally:
			frappe.set_user("Administrator")
			frappe.db.set_value("Plant Floor", mbd["pf"], "company", mbd["company"])
			sinkron(mbd["pemilik"])
		pf_pemilik = set(frappe.get_all("User Permission",
			filters={"user": mbd["pemilik"], "allow": "Plant Floor"}, pluck="for_value"))
		assert pf_pemilik == {mbd["pf"]}, "moving the BPT back did not restore its owner's scope"
		# K2: an unmarked operator's Plant Floor permission edited in Desk to another company's BPT re-runs
		# sinkron: no station of that BPT, and it doesn't see it
		cek_edit = "cek-peran-edit@contoh.invalid"
		frappe.get_doc({"doctype": "User", "email": cek_edit, "first_name": "Cek", "send_welcome_email": 0,
			"roles": [{"role": OPERATOR}]}).insert(ignore_permissions=True)
		atur(cek_edit, smd["company"], smd["pf"])
		up = frappe.get_doc("User Permission", {"user": cek_edit, "allow": "Plant Floor"})
		up.for_value = mbd["pf"]
		up.save(ignore_permissions=True)
		ws_mbd = set(frappe.get_all("Workstation", filters={"plant_floor": mbd["pf"]}, pluck="name"))
		ws_cek = set(frappe.get_all("User Permission", filters={"user": cek_edit, "allow": "Workstation"},
			pluck="for_value"))
		assert not ws_cek & ws_mbd and ws_cek <= ws_smd, (
			f"an edited Plant Floor permission kept or gave stations: {len(ws_cek)} (K2)")
		pf_cek = set(frappe.get_all("User Permission", filters={"user": cek_edit, "allow": "Plant Floor"},
			pluck="for_value"))
		assert mbd["pf"] not in pf_cek, (
			"sinkron kept another company's Plant Floor permission after an edit (K2)")
		ws_pf = {frappe.db.get_value("Workstation", w, "plant_floor") for w in ws_cek}
		assert ws_pf <= pf_cek, (
			f"stations of {sorted(ws_pf - pf_cek)} stayed after their Plant Floor permission was edited (K2)")
		frappe.clear_cache(user=cek_edit)
		frappe.set_user(cek_edit)
		try:
			terlihat = set(api.bpt_terlihat())
		except frappe.PermissionError:
			frappe.clear_messages()
			terlihat = set()
		frappe.set_user("Administrator")
		assert mbd["pf"] not in terlihat, (
			"an edited Plant Floor permission let an operator see another company's BPT (K2)")
		frappe.delete_doc("User", cek_edit, force=True, ignore_permissions=True)
		for s in situs.values():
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
				assert all(x["workstation"] for x in api.twin_snapshot(s["pf"])["stations"]), f"{user} (Max) lost the station links"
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
				# an unsaved form's temporary name: empty, no 404 dialog (e2e crawl 2026-11-06)
				assert stasiun_lantai(plant_floor=BARU_LANTAI + "abcdefghij") == [], user
				jalan_pintas(user, s["pf"], sorted(other)[0])
				hasil[user] = len(lihat("Retest Tabung", "name"))
				# Laporan: rows, chart and summary from its own BPT only; the latest day equals BPT Live's KPIs
				rh = run("Rekap Harian", {"from_date": "2000-01-01", "to_date": "2100-01-01"})
				assert {r["plant_floor"] for r in rh["result"]} == {s["pf"]}, user
				assert rh["report_summary"][0]["value"] == hasil[user], (user, rh["report_summary"])
				hari, baris_hari, kpi = api._hari(s["pf"])
				baris = next(r for r in rh["result"] if r["tanggal"] == hari)
				assert (baris["tabung"], baris["lulus"], baris["functional_test"]) == (kpi["processed"], kpi["lulus"], kpi["functional_test"]), user
				assert all(baris[f"jalur_{j.lower()}"] == sum(r.n for r in baris_hari if r.jalur_pas == j) for j in api.LANES[:5]), user
				# Status Stasiun is BPT Live's station table: same stations, statuses and cylinders per station
				snap, ss = api.twin_snapshot(s["pf"]), run("Status Stasiun", {})["result"]
				assert {r["plant_floor"] for r in ss} == {s["pf"]}, user
				assert [(r["no"], r["diproses"]) for r in ss] == [(x["no"], snap["per_station"].get(x["no"], 0)) for x in snap["stations"]], user
				_cek_dasbor({s["pf"]}, user)
		frappe.set_user(setup.PERTAMINA_USER)
		assert set(frappe.get_list("Plant Floor", pluck="name")) == set(semua)
		assert {x["name"] for x in api.peta()["sites"]} == set(semua)
		for pf in semua:
			st = api.twin_snapshot(pf)["stations"]
			assert st and not any(x["workstation"] for x in st), f"BPT Live of {pf}: no stations, or a station link Pertamina can't open"
		# no stock, DOs or customers, and no station or downtime screens (2026-10-22): BPT Live reads them through the BPT
		for dt in ("Stock Entry", "Delivery Note", "Customer", "Item", "Stock Ledger Entry", "Warehouse", "Workstation",
				"Workstation Type", "Downtime Entry"):
			assert not frappe.has_permission(dt, "read"), f"Pertamina reads {dt}"
		roles = set(frappe.get_roles())
		assert not any({r.role for r in frappe.get_doc("Desktop Icon", i).roles} & roles for i in ("Manufacturing", "Stock", "AutoERP", "ERPNext")
			if frappe.db.exists("Desktop Icon", i))
		ditolak(lambda: run("Downtime Analysis", {"from_date": "2000-01-01", "to_date": "2100-01-01"}), "Pertamina")
		assert stasiun_lantai(plant_floor=semua[0]) == [], "Pertamina sees the station board"
		# its plan (Jesse 2026-10-22): the twin, Laporan, Alokasi and the Asisten; BPT's sidebar is BPT Live alone, no Beranda
		bpt_items = [{"link_to": "bpt-live"}, {"link_to": "BPT"}, {"type": "Section Break"}, {"link_to": "Retest Tabung"}]
		bi = frappe._dict(workspace_sidebar_item={"bpt": {"items": bpt_items}, "laporan": {}, "alokasi": {}, "manufacturing": {}, "stock": {}}, docs=[])
		boot(bi)
		assert bi.workspace_sidebar_item == {"bpt": {"items": [{"link_to": "bpt-live"}]}, "laporan": {}, "alokasi": {}}, bi.workspace_sidebar_item
		# boot never fails: a BPT sidebar without items, or with an item of another shape (the second drops it)
		bi = frappe._dict(workspace_sidebar_item={"bpt": {"label": "BPT"}, "laporan": {}}, docs=[])
		boot(bi)
		assert bi.workspace_sidebar_item == {"bpt": {"label": "BPT", "items": []}, "laporan": {}}, bi.workspace_sidebar_item
		bi = frappe._dict(workspace_sidebar_item={"bpt": {"items": [1, {"link_to": "bpt-live"}]}, "laporan": {}}, docs=[])
		log_asli = frappe.log_error
		frappe.log_error = lambda *a, **k: None  # nothing written to Error Log by the check
		try:
			boot(bi)
		finally:
			frappe.log_error = log_asli
		assert bi.workspace_sidebar_item == {"laporan": {}}, bi.workspace_sidebar_item
		# the Company filter's permission check failing: boot still answers, with no company (fail closed)
		import bpt.peran as ini

		boleh_asli, ini.boleh = ini.boleh, lambda *a, **k: 1 / 0
		frappe.log_error = lambda *a, **k: None
		try:
			bi = frappe._dict(
				workspace_sidebar_item={"bpt": {"items": bpt_items}, "laporan": {}},
				docs=[{"doctype": ":Company", "name": "x"}, {"doctype": "Lain", "name": "y"}],
			)
			boot(bi)
		finally:
			ini.boleh, frappe.log_error = boleh_asli, log_asli
		assert bi.docs == [{"doctype": "Lain", "name": "y"}], bi.docs
		assert bi.workspace_sidebar_item == {"laporan": {}}, bi.workspace_sidebar_item
		# "Perusahaan (Paket)" (SIDEBAR_ADMIN): Administrator keeps it in tunggal only; an owner reads Company but never
		# gets the link, and on the cloud nobody does (the package is the Bengkel page's)
		from bpt.replikasi import konfig_uji

		def sidebar_bpt(user):
			frappe.set_user(user)
			b = frappe._dict(workspace_sidebar_item={"bpt": {"items": [{"link_to": "Plant Floor"}, {"link_to": "Company"}]},
				"laporan": {}}, docs=[])
			boot(b)
			return [i["link_to"] for i in b.workspace_sidebar_item.get("bpt", {}).get("items", [])]

		def sidebar_sistem():  # the demo switches (SIDEBAR_DEMO) and their Demo section: tunggal only
			frappe.set_user("Administrator")
			b = frappe._dict(workspace_sidebar_item={"system": {"items": [{"link_to": "Error Log", "type": "Link"},
				{"type": "Section Break", "label": "Demo"}, {"link_to": "Mesin Demo", "type": "Link"},
				{"link_to": "SPBE Demo", "type": "Link"}]}}, docs=[])
			boot(b)
			return [i.get("link_to") or i["label"] for i in b.workspace_sidebar_item["system"]["items"]]

		pemilik_mbd = situs["MBD"]["pemilik"]
		assert frappe.has_permission("Company", "read", user=pemilik_mbd), "the owner no longer reads Company: drop this test"
		for user in (pemilik_mbd, situs["MBD"]["operator"]):
			assert sidebar_bpt(user) == ["Plant Floor"], f"{user} sees Perusahaan (Paket)"
		frappe.set_user(pemilik_mbd)  # the list the link opens: its own company, read only
		assert frappe.get_list("Company", pluck="name") == [situs["MBD"]["company"]], "the owner lists another company"
		assert not frappe.has_permission("Company", "write"), "the owner writes Company (its package)"
		for user in (setup.PERTAMINA_USER, setup.MOR_USER):
			assert not frappe.has_permission("Company", "read", user=user), f"{user} reads Company"
		with konfig_uji(bpt_mode="tunggal"):
			assert sidebar_bpt("Administrator") == ["Plant Floor", "Company"], "Administrator lost Perusahaan (Paket)"
			assert sidebar_sistem() == ["Error Log", "Demo", "Mesin Demo", "SPBE Demo"], "Administrator lost the demo switches"
		for m in ("sumber", "salinan", "Salinan"):  # an unknown mode too: fail closed
			with konfig_uji(bpt_mode=m):
				assert sidebar_bpt("Administrator") == ["Plant Floor"], f"mode {m} shows Perusahaan (Paket)"
				assert sidebar_sistem() == ["Error Log"], f"mode {m} shows the demo switches"
		frappe.set_user(setup.PERTAMINA_USER)
		assert not {r.role for r in frappe.get_doc("Workspace", "BPT").roles} & roles, "Pertamina has Beranda"
		for ikon in ("BPT", "Laporan", "Alokasi"):
			assert {r.role for r in frappe.get_doc("Desktop Icon", ikon).roles} & roles, f"Pertamina lost the {ikon} icon"
		assert frappe.has_permission("Retest Tabung", "export"), "Pertamina can't export Laporan to Excel"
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
		for dt in ("Stock Entry", "Delivery Note", "Warehouse", "Workstation", "Downtime Entry"):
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
		for user, punya_bpt in ((setup.PERTAMINA_USER, set(semua)), (setup.MOR_USER, punya)):   # Laporan: back for Pertamina
			frappe.set_user(user)
			assert {r["plant_floor"] for r in run("Rekap Harian", {"from_date": "2000-01-01", "to_date": "2100-01-01"})["result"]} == punya_bpt, user
			assert {r["plant_floor"] for r in run("Status Stasiun", {})["result"]} == punya_bpt, user
			_cek_dasbor(punya_bpt, user)
		# Alokasi (Jesse 2026-10-22): Pertamina edits every row, a MOR user its own MOR's, an owner or operator reads its own
		from bpt import alokasi

		frappe.set_user("Administrator")
		assert not alokasi.sinkron(), "sinkron created rows on a second run"
		n_semua = frappe.db.count(alokasi.DT)
		assert n_semua >= len(semua) + 90, n_semua
		mbd_baris = frappe.db.get_value(alokasi.DT, {"plant_floor": situs["MBD"]["pf"]})
		# a renamed Plant Floor (Frappe renames the link, not the row) keeps its one row (audit 2026-10-26)
		frappe.db.sql(f"update `tab{alokasi.DT}` set name = 'BPT UJI LAMA', bpt = 'BPT UJI LAMA' where name = %s", mbd_baris)
		assert not alokasi.sinkron(), "a renamed BPT got a second Alokasi row"
		frappe.db.sql(f"update `tab{alokasi.DT}` set name = %s, bpt = %s where name = 'BPT UJI LAMA'", (mbd_baris, mbd_baris))
		frappe.set_user(setup.PERTAMINA_USER)  # Pertamina's registered list only to its roles (api.peta; not in the bundle)
		# api.peta adds each registered BPT's automation level (the pin colour, alokasi.otomasi_peta)
		def daftar_peta():
			return [{k: v for k, v in t.items() if k != "otomasi"} for t in api.peta()["terdaftar"]]

		assert daftar_peta() == alokasi.terdaftar(), "Pertamina gets the whole registered list"
		frappe.set_user(setup.PERTAMINA_USER)
		assert len(frappe.get_list(alokasi.DT, pluck="name")) == n_semua, "Pertamina sees every allocation"
		d = frappe.get_doc(alokasi.DT, mbd_baris)
		mor_mbd = d.mor
		d.alokasi_harian, d.annealing, d.mor = 1800, 1, "MOR 2"
		d.save()  # Pertamina writes every row but not its MOR (permlevel 1): Frappe puts it back without a word
		assert frappe.db.get_value(alokasi.DT, mbd_baris, ["mor", "alokasi_harian"]) == (mor_mbd, 1800), "Pertamina moved a row"
		frappe.set_user(setup.MOR_USER)
		mor_ini = frappe.db.get_value("User", setup.MOR_USER, "bpt_mor")
		lihat_mor = frappe.get_list(alokasi.DT, fields=["name", "mor"])
		assert lihat_mor and {r.mor for r in lihat_mor} == {mor_ini}, ("mor3 allocations", {r.mor for r in lihat_mor})
		d = frappe.get_doc(alokasi.DT, lihat_mor[0].name)
		d.alokasi_harian = 900
		d.save()
		# BPT and MOR are permlevel 1, which only System Manager writes: the form shows them read-only (audit 2026-10-26; it
		# used to let them be edited, then refused the save in a dialog); an API save that moves the row is still refused
		assert not any(d.has_permlevel_access_to(f, permission_type="write") for f in ("bpt", "mor")), "mor3 can edit BPT or MOR"
		d.mor = "MOR 1"
		ditolak(d.save, "mor3 moves a row to another MOR")
		exp = [t for t in alokasi.terdaftar() if f"MOR {t['mor']}" == mor_ini]
		assert exp and daftar_peta() == exp, "mor3 gets its MOR's registered BPTs, and only those"
		frappe.db.set_value("User", setup.MOR_USER, "bpt_mor", "MOR 1", update_modified=False)  # no registered BPT there
		assert not api.peta()["terdaftar"], "a MOR 1 user gets MOR 3's registered BPTs"
		frappe.db.set_value("User", setup.MOR_USER, "bpt_mor", mor_ini, update_modified=False)
		frappe.set_user("Guest")
		assert not alokasi.terdaftar_terlihat() and alokasi.kondisi() == "1=0", "Guest sees the registered list"
		frappe.set_user(setup.MOR_USER)
		ditolak(lambda: frappe.get_doc(alokasi.DT, mbd_baris).check_permission("read"), "mor3 reads MOR 1's allocation")
		for kode in ("SMD", "MBD"):
			for user in (situs[kode]["pemilik"], situs[kode]["operator"]):
				frappe.set_user(user)
				baris = frappe.get_list(alokasi.DT, fields=["name", "plant_floor"])
				assert [r.plant_floor for r in baris] == [situs[kode]["pf"]], (user, baris)
				assert not api.peta()["terdaftar"], f"{user} gets Pertamina's registered list"
				ditolak(lambda b=baris[0].name: frappe.get_doc(alokasi.DT, b).check_permission("write"), f"{user} writes its allocation")
				# on the cloud (mode sumber) the figures are the copy's (§6.6; leak hunt Task 11): no save path opens them, and a
				# client's `flags` (in_insert would make cek_tulis treat the row as new) never reach the document
				from bpt.replikasi import konfig_uji

				with konfig_uji(bpt_mode="sumber"):
					b = baris[0].name
					sebelum = frappe.db.get_value(alokasi.DT, b, ["alokasi_harian", "annealing", "modified"])
					ditolak(lambda b=b: frappe.client.set_value(alokasi.DT, b, "alokasi_harian", 5), f"{user} sets its allocation (cloud)")
					simpan = {"doctype": alokasi.DT, "name": b, "alokasi_harian": 0, "annealing": 0, "modified": str(sebelum[2]),
						"flags": {"in_insert": 1, "ignore_validate": 1, "ignore_permissions": 1}}
					ditolak(lambda s=simpan: frappe.client.save(dict(s)), f"{user} saves its allocation with flags (cloud)")
					assert frappe.db.get_value(alokasi.DT, b, ["alokasi_harian", "annealing", "modified"]) == sebelum, f"{user} changed it"
		frappe.set_user("Administrator")
		# the Pro package (Jesse 2026-10-22): retests, cylinders and Laporan stay; BPT Live, the Asisten, stations, downtime,
		# stock and DOs go. Saving the company re-scopes its users (doc_events; after editing hooks.py restart bench start)
		from bpt import asisten

		frappe.set_user("Administrator")
		mbd = situs["MBD"]
		perusahaan = frappe.get_doc("Company", mbd["company"])
		perusahaan.bpt_paket = "Pro"
		perusahaan.save()
		for user in (mbd["pemilik"], mbd["operator"]):
			assert MAX not in frappe.get_roles(user), f"{user} kept {MAX} on Pro (Company doc_event missing: restart bench start?)"
			frappe.set_user(user)
			assert not frappe.get_doc("Page", "bpt-live").is_permitted(), user
			ditolak(lambda: frappe.only_for(asisten.PERAN), user)
			for dt in ("Workstation", "Downtime Entry", "Stock Entry", "Delivery Note", "Item", "Warehouse", "Customer"):
				assert not frappe.has_permission(dt, "read"), f"{user} on Pro reads {dt}"
			for ikon in ("BPT", "Manufacturing", "Stock"):  # Pro's desktop: Laporan and Alokasi
				assert not {r.role for r in frappe.get_doc("Desktop Icon", ikon).roles} & set(frappe.get_roles(user)), (user, ikon)
			assert {r.role for r in frappe.get_doc("Desktop Icon", "Laporan").roles} & set(frappe.get_roles(user)), user
			assert not {r.role for r in frappe.get_doc("Workspace", "BPT").roles} & set(frappe.get_roles(user)), user
			bi = frappe._dict(workspace_sidebar_item={"bpt": {}, "laporan": {}, "manufacturing": {}, "stock": {}}, docs=[])
			boot(bi)
			assert list(bi.workspace_sidebar_item) == ["laporan"], (user, bi.workspace_sidebar_item)
			assert stasiun_lantai(plant_floor=mbd["pf"]) == [], f"{user} on Pro sees the station board"
			tab = frappe.get_list("Tabung LPG", limit=1, pluck="name")[0]
			assert not frappe.get_doc("Tabung LPG", tab).has_permlevel_access_to("do_terakhir"), user
			assert set(frappe.get_list("Retest Tabung", pluck="plant_floor", distinct=True)) == {mbd["pf"]}, user
			assert frappe.has_permission("Plant Floor", "read") and not _tanpa_cakupan_saya(user), user
			assert {r["plant_floor"] for r in run("Rekap Harian", {})["result"]} <= {mbd["pf"]}, user
			assert {r["plant_floor"] for r in run("Status Stasiun", {})["result"]} == {mbd["pf"]}, user
		frappe.set_user(situs["SMD"]["operator"])
		assert frappe.get_doc("Page", "bpt-live").is_permitted() and frappe.has_permission("Stock Entry", "read"), "SMD lost Max"
		bi = frappe._dict(workspace_sidebar_item={"bpt": {}, "laporan": {}, "manufacturing": {}, "stock": {}}, docs=[])
		boot(bi)
		assert len(bi.workspace_sidebar_item) == 4, "Max lost a sidebar"
		assert stasiun_lantai(plant_floor=situs["SMD"]["pf"]), "Max lost the station board"
		frappe.set_user("Administrator")
		perusahaan.reload()
		perusahaan.bpt_paket = "Max"
		perusahaan.save()
		assert MAX in frappe.get_roles(mbd["pemilik"]) and MAX in frappe.get_roles(mbd["operator"]), "Max not given back"
		_cek_nonaktif(situs["SMD"]["pf"], setup.PERTAMINA_USER)
		_cek_anak(minta)
		_cek_spbe(situs["SMD"]["pemilik"], situs["SMD"]["operator"], minta)
	finally:
		frappe.set_user("Administrator")
		frappe.local.form_dict = frappe._dict()
		frappe.db.rollback()
	return f"ok: retests visible {hasil}"

