"""Who sees which site (Jesse 2026-10-20). Six roles, plus Paket Max (`MAX`) for owners and operators on the Max package:

- Pertamina reads every BPT: retests, cylinders, BPT Live, Laporan and Asisten. No stock, DOs or customers, and no
  station or downtime screens (it has no DocPerms for them, see setup.ensure_setup; BPT Live reads stations through
  the BPT).
- Pertamina MOR reads the same, for the sites of one MOR (Pertamina's 8 regions; User.bpt_mor, Plant Floor.bpt_mor).
- Pemilik BPT (an owner) reads everything of its companies' sites, like BPT User. An owner may hold several companies
  (a BPT and an SPBE are usually two PTs, Jesse 2026-10-30) and reads the union of their scopes.
- BPT User (an operator) reads one site.
- Pemilik SPBE and SPBE User: the same for an SPBE (Jesse 2026-10-30). An owner of a BPT and an SPBE holds both owner
  roles and reads the union. Without a BPT role (`PERAN_BPT`) there is no BPT screen, Paket Max or not: no BPT icon,
  sidebar, BPT Live, Beranda or Asisten (`boot`, asisten), no Retest Tabung or Tabung LPG. Their sidebar is SPBE's.

A site is a Plant Floor with a code (`LOKASI`), one per company: a BPT or an SPBE (Plant Floor.bpt_jenis). Scope covers
every site; BPT-only screens (BPT Live, the map, Alokasi, Laporan) filter on `BPT`.

Scope is plain Frappe User Permissions, written only here. One Company permission per owner or operator is not
enough: Frappe filters on a document's own Link fields only, and Retest Tabung and Tabung LPG link a Plant Floor,
Downtime Entry a Workstation, the stock reports a Warehouse. So `atur` writes all four (Company, the company's root
Warehouse, its sites' Plant Floors, their Workstations) in one `_tulis`, and Frappe's own filtering then covers lists,
forms, link search, get_list, number cards and the query reports' rows. Pertamina gets none, which in Frappe means
every row. Only users with a `TERCAKUP` role are scoped: a Company permission alone gives nothing.

A user with a `TERCAKUP` role or Paket Max and no Company or no Plant Floor permission sees every BPT (Frappe's default):
`saring` refuses them (fail closed) and `_check` lists them. Set one up:
`bench --site bpt.localhost execute bpt.peran.atur --kwargs "{'user': '…', 'company': '…'}"`, or add a Company User
Permission in Desk, before or after the role: the rest follows (`sinkron`), editing it moves the rest, and removing it (or
the role) takes the rest away.
"""

import json

import frappe

from bpt import stok

PERTAMINA = "Pertamina"
PERTAMINA_MOR = "Pertamina MOR"
PEMILIK = "Pemilik BPT"
OPERATOR = "BPT User"
# an SPBE's owner and operator (Jesse 2026-10-30): scoped like a BPT's, on the SPBE sidebar, no BPT screen
PEMILIK_SPBE = "Pemilik SPBE"
OPERATOR_SPBE = "SPBE User"
# owners and operators of a company on the Max package (Company.bpt_paket; blank counts as Max): BPT Live, Asisten BPT,
# stations, downtime, stock and DOs. Pro keeps retests, cylinders and Laporan (Jesse 2026-10-22). Given only by `atur`.
MAX = "Paket Max"
DIATUR = ("Company", "Warehouse", "Plant Floor", "Workstation")  # the User Permissions this module owns
TERCAKUP = (PEMILIK, OPERATOR, PEMILIK_SPBE, OPERATOR_SPBE)  # the roles `atur` scopes by company
PEMILIK_SEMUA = (PEMILIK, PEMILIK_SPBE)  # owners read the union of their companies' sites; operators keep their site(s)
# the roles with BPT screens. Paket Max alone (an SPBE-only owner or operator) is no BPT's: no BPT Live, Beranda, BPT
# icon or Asisten, though their pages and icon take Max (Phase 2, 2026-10-30)
PERAN_BPT = (PEMILIK, OPERATOR, PERTAMINA, PERTAMINA_MOR)
PERAN_SPBE = (PEMILIK_SPBE, OPERATOR_SPBE)  # the SPBE icon and sidebar (Pertamina's come with SPBE Live, Phase 3)
# every site, BPT or SPBE (scope), and a BPT only (BPT Live, the map, Alokasi, Laporan). Plant Floor.bpt_jenis, 2026-10-30
LOKASI = {"bpt_kode": ("is", "set")}
BPT = LOKASI | {"bpt_jenis": "BPT"}
# Pertamina's Marketing Operation Regions (Jesse 2026-10-20)
MOR = {
	1: "Sumatera Bagian Utara", 2: "Sumatera Bagian Selatan", 3: "DKI Jakarta, Jawa Barat, Banten",
	4: "Jawa Tengah, DI Yogyakarta", 5: "Jawa Timur, Bali, Nusa Tenggara", 6: "Kalimantan", 7: "Sulawesi", 8: "Maluku, Papua",
}
MOR_OPSI = "\n" + "\n".join(f"MOR {n}" for n in MOR)


def bpt_dari(company: str) -> list[str]:
	return frappe.get_all("Plant Floor", filters=BPT | {"company": company}, pluck="name", order_by="creation")


def atur(user: str, company: str | list, plant_floor: str | list | None = None):
	"""Scope `user` to `company` (one or several): an owner (`PEMILIK_SEMUA`) to every site of those and of the companies it
	already holds, so a one-company call (seed_demo, deploy/droplet/akun_demo.py, the CLI) never drops its other PT; an
	operator to the given site(s), else every site of the companies. Idempotent: one `_tulis` drops what no longer
	applies. Paket Max if any of the companies isn't Pro (one tier per owner, Jesse 2026-10-30)."""
	diminta = [company] if isinstance(company, str) else list(company)
	lama = frappe.get_all("User Permission", filters={"user": user, "allow": "Company"}, pluck="for_value") if set(PEMILIK_SEMUA) & set(frappe.get_roles(user)) else []
	perusahaan = frappe.get_all("Company", filters={"name": ("in", diminta + lama)}, fields=["name", "bpt_paket"], order_by="creation")
	companies = [c.name for c in perusahaan]
	if hilang := set(diminta) - set(companies):
		frappe.throw(f"Perusahaan {', '.join(sorted(hilang))} tidak ada.")
	pfs = [plant_floor] if isinstance(plant_floor, str) else list(plant_floor or [])
	if any(frappe.db.get_value("Plant Floor", pf, "company") not in companies for pf in pfs):
		frappe.throw(f"BPT {', '.join(pfs)} bukan milik {', '.join(companies)}.")
	pfs = pfs or frappe.get_all("Plant Floor", filters=LOKASI | {"company": ("in", companies)}, pluck="name", order_by="creation")
	root = frappe.get_all("Warehouse", filters={"company": ("in", companies), "is_group": 1, "parent_warehouse": ("is", "not set")}, pluck="name")
	ingin = [*(("Company", c) for c in companies), *(("Warehouse", w) for w in root), *(("Plant Floor", pf) for pf in pfs)]
	if pfs:
		ingin += [("Workstation", ws) for ws in frappe.get_all("Workstation", filters={"plant_floor": ("in", pfs)}, pluck="name")]
	_tulis(user, ingin)
	_paket(user, any(c.bpt_paket != "Pro" for c in perusahaan))


def _paket(user: str, maks: bool):
	"""Paket Max on or off: `atur` by the companies' package, `sinkron` off for a user that lost its owner or operator role
	(Max stayed, and with it Max's screens on the old scope: review 2026-10-30)."""
	if maks != (MAX in frappe.get_roles(user)):
		frappe.flags.bpt_peran = True  # the User save must not run sinkron again
		try:
			u = frappe.get_doc("User", user)
			u.add_roles(MAX) if maks else u.remove_roles(MAX)
		finally:
			frappe.flags.bpt_peran = False


def atur_mor(user: str, mor: int):
	"""Scope a Pertamina MOR user to the BPTs of `mor` and their stations. No Company permission: the role reads no
	stock. Idempotent."""
	pfs = frappe.get_all("Plant Floor", filters=LOKASI | {"bpt_mor": f"MOR {mor}"}, pluck="name", order_by="creation")
	# a MOR without BPTs leaves no permission (one must name a real BPT); saring then refuses the user's requests
	ws = frappe.get_all("Workstation", filters={"plant_floor": ("in", pfs)}, pluck="name") if pfs else []
	_tulis(user, [*(("Plant Floor", pf) for pf in pfs), *(("Workstation", w) for w in ws)])


def _tulis(user: str, ingin: list):
	"""Make this user's DIATUR permissions exactly `ingin`, [(allow, value)]. Company and Plant Floor keep one is_default
	each (Frappe fills new forms from it and refuses a second): the current one if it stays, else the first in `ingin`."""
	frappe.flags.bpt_peran = True  # our own inserts must not trigger sinkron again
	try:
		ada = frappe.get_all("User Permission", filters={"user": user, "allow": ("in", DIATUR)},
			fields=["name", "allow", "for_value", "is_default", "apply_to_all_doctypes"])
		tetap = set(ingin)
		for up in ada:
			if (up.allow, up.for_value) not in tetap:
				frappe.delete_doc("User Permission", up.name, ignore_permissions=True)
		# the default is an apply-to-all row's: a row Desk limited to one doctype ("Applicable For") may share its value,
		# and making both default is refused (it broke every migrate in sinkron, review 2026-10-30)
		utama = {}
		for allow in ("Company", "Plant Floor"):
			nilai = [v for a, v in ingin if a == allow]
			lama = [up.for_value for up in ada if up.allow == allow and up.is_default and up.apply_to_all_doctypes and up.for_value in nilai]
			if nilai:
				utama[allow] = (lama or nilai)[0]
		ganti = []
		for up in ada:
			jadi = int(utama.get(up.allow) == up.for_value)
			if up.apply_to_all_doctypes and (up.allow, up.for_value) in tetap and jadi != up.is_default:
				ganti.append((jadi, up.name))
		for jadi, name in sorted(ganti):  # the old default first (0 sorts before 1): Frappe refuses a second
			doc = frappe.get_doc("User Permission", name)
			doc.is_default = jadi
			doc.save(ignore_permissions=True)
		punya = {(up.allow, up.for_value) for up in ada}
		for allow, value in dict.fromkeys(ingin):
			if (allow, value) not in punya:
				frappe.get_doc(
					{"doctype": "User Permission", "user": user, "allow": allow, "for_value": value, "apply_to_all_doctypes": 1,
					"is_default": int(utama.get(allow) == value)}
				).insert(ignore_permissions=True)
	finally:
		frappe.flags.bpt_peran = False
	# User Permission clears the cached scope inside the transaction; a request of this user running meanwhile
	# caches the old rows again, so clear it once more after commit (sweep 2026-10-21: a stale MOR scope)
	frappe.db.after_commit.add(lambda: frappe.cache.hdel("user_permissions", user))


def sinkron(user: str | None = None):
	"""Re-derive Plant Floor, Workstation and Warehouse permissions from each scoped user's Company permissions (owners,
	operators; one `atur` per user over all its companies) or MOR (Pertamina MOR): a new site or station shows up for
	them. Operators keep the site(s) they were given. A Company permission without a `TERCAKUP` role is left alone: it
	made anyone holding one Paket Max (2026-10-30)."""
	for u in frappe.get_all("User", filters={"bpt_mor": ("is", "set"), "enabled": 1} | ({"name": user} if user else {}), fields=["name", "bpt_mor"]):
		if PERTAMINA_MOR in frappe.get_roles(u.name):
			atur_mor(u.name, int(u.bpt_mor.split()[-1]))
	per_user = {}
	for up in frappe.get_all("User Permission", filters={"allow": "Company"} | ({"user": user} if user else {}), fields=["user", "for_value"], order_by="creation"):
		per_user.setdefault(up.user, []).append(up.for_value)
	for u, companies in per_user.items():
		if frappe.db.get_value("User", u, "enabled") is None:
			continue
		roles = set(frappe.get_roles(u))
		if not roles & set(TERCAKUP):
			_paket(u, False)  # the owner or operator role taken away: Max goes with it
			continue
		if roles & set(PEMILIK_SEMUA):
			atur(u, companies)
		else:
			pfs = frappe.get_all("User Permission", filters={"user": u, "allow": "Plant Floor"}, pluck="for_value")
			atur(u, companies, [pf for pf in pfs if frappe.db.get_value("Plant Floor", pf, "company") in companies])


def ubah(doc, method=None):
	"""doc_events: a new or moved Workstation / Plant Floor, a Company permission added, edited or removed in Desk, a
	scoped role given or taken, or a company's package. The doc that fired it is reloaded when sinkron may have saved it
	again (the first Company permission made default, Paket Max on the User): Desk got the stale copy, and its next save
	was "modified after you have opened it" (review 2026-10-30)."""
	if frappe.flags.bpt_peran or frappe.flags.in_install or frappe.flags.in_migrate:
		return
	if doc.doctype == "Company":
		if doc.has_value_changed("bpt_paket"):
			for user in frappe.get_all("User Permission", filters={"allow": "Company", "for_value": doc.name}, pluck="user", distinct=True):
				sinkron(user)
	elif doc.doctype == "User Permission":
		# an edit may move the row to another company, user or doctype: the old user is re-scoped too (review 2026-10-30)
		lama = doc.get_doc_before_save() or doc
		if "Company" in (doc.allow, lama.allow):
			for user in dict.fromkeys((doc.user, lama.user)):
				sinkron(user)
				# sinkron walks only users that still hold a Company permission: the last one gone takes the rest with it.
				# Only for users peran scopes: anyone else's hand-set restrictions stay
				roles = set(frappe.get_roles(user))
				if roles & {*TERCAKUP, MAX} and PERTAMINA_MOR not in roles and not frappe.db.exists(
					"User Permission", {"user": user, "allow": "Company"}
				):
					_tulis(user, [])
			if frappe.db.exists(doc.doctype, doc.name):  # gone on after_delete, or when _tulis dropped it
				doc.reload()
	elif doc.doctype == "User":  # every save: the role may come after the MOR or the Company permission (idempotent, one user)
		# Max too: unticking the owner or operator role leaves it, and sinkron takes it away
		if doc.get("bpt_mor") or {r.role for r in doc.get("roles", [])} & {PERTAMINA_MOR, MAX, *TERCAKUP}:
			sinkron(doc.name)
			doc.reload()
	# in_insert: a new one always counts. has_value_changed alone missed a new station (2026-10-30): utils.catat_downtime's
	# db_set runs first and loads the just-inserted row as the doc before save
	elif doc.doctype == "Workstation" and (doc.flags.in_insert or doc.has_value_changed("plant_floor")):
		sinkron()
	elif doc.doctype == "Plant Floor" and (
		doc.flags.in_insert or any(doc.has_value_changed(f) for f in ("company", "bpt_kode", "bpt_jenis", "bpt_mor"))
	):
		sinkron()
		# its Alokasi row and MOR now, not at the next migrate (alokasi imports peran)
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
LAPORAN = ("frappe.desk.query_report.run", "frappe.desk.query_report.export_query")
# refused outright: the tree views' raw queries (every company's and warehouse's names), and a background report, whose job
# runs the report as the user with no hold on its filters and no `laporan`: every company's stock and downtime, in a
# file the user may download (leak hunt 2026-10-31; no kept report is a prepared one)
DILARANG = ("frappe.desk.treeview.", "frappe.core.doctype.prepared_report.prepared_report.make_prepared_report")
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
		if m.startswith(DILARANG):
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
	if PERTAMINA in roles or not roles & {*TERCAKUP, MAX, PERTAMINA_MOR}:
		return False
	up = frappe.permissions.get_user_permissions(user)
	if PERTAMINA_MOR in roles and not roles & {*TERCAKUP, MAX}:
		return not up.get("Plant Floor")
	# both: a Company permission alone (its company has no site yet) filters no Plant Floor link, so every retest
	return not (up.get("Company") and up.get("Plant Floor"))


def boot(bootinfo):
	"""extend_bootinfo: ERPNext's boot lists every company (name, abbreviation, default accounts); keep the ones this
	user may read."""
	if _bebas(frappe.session.user):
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
				sidebar["bpt"] = {**sidebar["bpt"], "items": [i for i in sidebar["bpt"]["items"] if i.get("link_to") == "bpt-live"]}
	# SPBE's sidebar has module Manufacturing so an SPBE-only user gets it (Frappe sends a sidebar only to readers of its
	# module): everyone else reading Plant Floor got it too
	if not roles & set(PERAN_SPBE):
		sidebar.pop("spbe", None)
	# an SPBE-only owner or operator on Max: BPT's icon, sidebar, BPT Live and Beranda all take Paket Max, but none is
	# theirs. Typed, /desk/bpt-live and /desk/bpt show "not found" (blokir.bundle.js halamanAsing: not in page_info)
	if not roles & set(PERAN_BPT):
		sidebar.pop("bpt", None)
		bootinfo.desktop_icons = [i for i in bootinfo.get("desktop_icons") or [] if i.get("label") != "BPT"]
		(bootinfo.get("page_info") or {}).pop("bpt-live", None)
		if isinstance(bootinfo.get("workspaces"), dict):
			bootinfo.workspaces["pages"] = [w for w in bootinfo.workspaces.get("pages") or [] if w.get("name") != "BPT"]
	bootinfo.docs = [
		d for d in bootinfo.get("docs") or []
		if d.get("doctype") != ":Company" or boleh("Company", "read", doc=d.get("name"))
	]


def _situs_saya(user: str) -> set | None:
	"""The sites a scoped user (`TERCAKUP` or Max) may read, its Plant Floor permissions; None for whom no site scope
	applies (Pertamina and MOR users read no downtime). Fail closed: a scoped user with none reads none (review 2026-10-31)."""
	if _bebas(user) or not set(frappe.get_roles(user)) & {*TERCAKUP, MAX}:
		return None
	return {p.doc for p in frappe.permissions.get_user_permissions(user).get("Plant Floor", [])}


def kondisi_downtime(user=None) -> str:
	"""permission_query_conditions for Downtime Entry: its site (bpt_plant_floor) is one of the user's (Phase 2,
	2026-10-30). Frappe filters it by its Workstation only, and a Max user whose sites have no station yet holds no
	Workstation permission: it read every company's downtime. Fail closed: a downtime with no site shows nobody scoped."""
	situs = _situs_saya(user or frappe.session.user)
	if situs is None:
		return ""
	if not situs:
		return "1=0"
	return f"`tabDowntime Entry`.bpt_plant_floor in ({', '.join(frappe.db.escape(p) for p in sorted(situs))})"


def boleh_downtime(doc, ptype=None, user=None) -> bool:
	"""has_permission for Downtime Entry: the same rule per record (a form opened by its name)."""
	situs = _situs_saya(user or frappe.session.user)
	return situs is None or doc.get("bpt_plant_floor") in situs


def _nama_laporan(nama) -> str:
	"""The report Frappe runs for `nama`: MariaDB finds a Report by its name in any case, so "downtime analysis" ran
	Downtime Analysis past every exact-case check here (leak hunt 2026-10-31); a Custom Report runs its reference."""
	r = frappe.db.get_value("Report", nama, ["name", "report_type", "reference_report"], as_dict=True) if nama and isinstance(nama, str) else None
	if not r:
		return nama
	return r.reference_report if r.report_type == "Custom Report" and r.reference_report else r.name


def _filter_laporan(report: str, filters):
	"""A scoped user's report: its company filter is one of its own (a stock report without one gets the user's default
	company: refusing an owner of several PTs was an error dialog), a warehouse filter one it may read."""
	report = _nama_laporan(report)
	up = frappe.permissions.get_user_permissions(frappe.session.user).get("Company", [])
	companies = [p.doc for p in up]
	if not companies:
		return filters
	f = json.loads(filters) if isinstance(filters, str) else dict(filters or {})
	if not isinstance(f, dict):
		frappe.throw(TOLAK, frappe.PermissionError)
	if f.get("company") or report in STOK:
		if f.get("company") not in companies:
			if f.get("company"):
				frappe.throw(TOLAK, frappe.PermissionError)
			f["company"] = next((p.doc for p in up if p.is_default), companies[0])
	for key in ("warehouse", "parent_warehouse"):
		for wh in f.get(key) if isinstance(f.get(key), list) else [f.get(key)]:
			if wh and not boleh("Warehouse", "read", doc=wh):
				frappe.throw(TOLAK, frappe.PermissionError)
	# Frappe filters Downtime Analysis' rows by their workstation only, and export_query runs it without `laporan`: a user
	# with no station yet has no downtime of its own, so its range starts after any (an empty report, not every company's)
	if report == "Downtime Analysis" and not frappe.permissions.get_user_permissions(frappe.session.user).get("Workstation"):
		f["from_date"] = "9999-12-31"
	return json.dumps(f)


@frappe.whitelist()
@frappe.read_only()
def laporan(report_name, filters=None, user=None, ignore_prepared_report=False, custom_columns=None, is_tree=False,
	parent_field=None, are_default_filters=True, js_filters=None, skip_total_calculation=False):
	"""frappe.desk.query_report.run, whose rows Frappe filters per user but whose chart some reports build from every
	row (Downtime Analysis): a scoped user's chart is rebuilt from its own rows. Its stop reasons are translated. A user
	with no station has no rows of its own: `_filter_laporan` empties its range (Frappe's row filter let every row through)."""
	from frappe.desk.query_report import run

	if not _bebas(frappe.session.user):
		user = None  # rows as the asking user, never another one (saring pops it too)
		filters = _filter_laporan(report_name, filters)  # also here, so no in-process caller skips it
	res = run(report_name, filters, user, ignore_prepared_report, custom_columns, is_tree, parent_field, are_default_filters,
		js_filters, skip_total_calculation)
	nama = _nama_laporan(report_name)
	if nama == "Downtime Analysis":  # a Data column, so Desk shows the Select value as stored: in English
		for r in res.get("result") or []:
			if isinstance(r, dict) and r.get("stop_reason"):
				r["stop_reason"] = frappe._(r["stop_reason"])
	if nama == "Downtime Analysis" and res.get("chart") and not _bebas(frappe.session.user):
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
	if not boleh("Workstation"):  # the station board is Max (Pro and Pertamina have no station screens): none
		return []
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
	"""Enabled `TERCAKUP` / Paket Max users without both a Company and a Plant Floor permission, and Pertamina MOR users
	with no Plant Floor permission: they see every BPT."""
	pengguna = frappe.get_all("Has Role", filters={"role": ("in", (*TERCAKUP, MAX)), "parenttype": "User"}, pluck="parent", distinct=True)
	pf = set(frappe.get_all("User Permission", filters={"allow": "Plant Floor"}, pluck="user"))
	punya = set(frappe.get_all("User Permission", filters={"allow": "Company"}, pluck="user")) & pf
	mor = frappe.get_all("Has Role", filters={"role": PERTAMINA_MOR, "parenttype": "User"}, pluck="parent", distinct=True)
	punya |= (set(mor) - set(pengguna)) & pf
	pengguna += mor
	return sorted(u for u in pengguna if u not in punya and u != "Administrator" and frappe.db.get_value("User", u, "enabled"))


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
		assert minta(m + DILARANG[1], "POST", report_name="Stock Balance", filters="{}"), f"{user}: a background report"
		assert not minta(m + "frappe.desk.form.load.getdoc", doctype="Plant Floor", name=pf), user

	situs = {s["kode"]: s for s in setup.SITUS if s["pemilik"] and s["jenis"] == "BPT"}  # the BPTs with demo owners and operators
	# every seeded site of a demo user: SMD's owner also owns the sample SPBE (its other PT)
	milik = lambda user: {x["pf"] for x in setup.SITUS if user in (x["pemilik"], x["operator"]) and frappe.db.exists("Plant Floor", x["pf"])}  # noqa: E731
	semua = frappe.get_all("Plant Floor", filters=BPT, pluck="name")
	assert len(semua) >= 2, "run bpt.setup.seed_demo first"
	assert not tanpa_cakupan(), f"BPT users without a Company and a Plant Floor permission see every BPT: {tanpa_cakupan()}"
	hasil = {}
	# no search index rows for the throwaway records: a worker moves the queue into __global_search (MyISAM) after the rollback
	cari, frappe.local.conf.disable_global_search = frappe.local.conf.get("disable_global_search"), 1
	try:
		for kode, s in situs.items():
			lain = [x for x in semua if x != s["pf"]]
			for user in (s["pemilik"], s["operator"]):
				frappe.set_user(user)
				lihat = lambda dt, field: set(frappe.get_list(dt, pluck=field, distinct=True))  # noqa: E731
				assert lihat("Plant Floor", "name") == milik(user), (user, lihat("Plant Floor", "name"))
				assert lihat("Retest Tabung", "plant_floor") == {s["pf"]}, user
				assert lihat("Tabung LPG", "bpt_terakhir") <= {s["pf"], None}, user
				assert lihat("Workstation", "plant_floor") == milik(user), user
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
				pt = {frappe.db.get_value("Plant Floor", pf, "company") for pf in milik(user)}
				for r in cari_global("Gudang BPT"):  # the search bar listed every company's gudang and DOs
					assert r.doctype != "Warehouse" or frappe.db.get_value("Warehouse", r.name, "company") in pt, (user, r.name)
				# query reports: rows only through their Link columns
				dt = run("Downtime Analysis", {"from_date": "2000-01-01", "to_date": "2100-01-01"})["result"]
				assert {r.get("workstation") for r in dt if isinstance(r, dict)} <= ws, user
				sp = run("Stock Projected Qty", {"company": s["company"]})["result"]
				assert {r.get("warehouse") for r in sp if isinstance(r, dict) and r.get("warehouse")} <= {stok.gudang(s["company"])}, user
				# the leak hunt's paths (2026-10-20): reports held to the user's company, ERPNext endpoints checked
				dt = laporan("Downtime Analysis", {"from_date": "2000-01-01", "to_date": "2100-01-01"})
				assert set((dt.get("chart") or {}).get("data", {}).get("labels", [])) <= ws, (user, dt.get("chart"))
				# the name in another case is the same report (MariaDB), and gets the same holds (leak hunt 2026-10-31)
				rentang = json.dumps({"from_date": "2000-01-01", "to_date": "2100-01-01"})
				assert not minta("/api/method/frappe.desk.query_report.run", report_name="downtime analysis", filters=rentang), user
				dt = laporan(**frappe.form_dict)
				assert {r.get("workstation") for r in dt["result"] if isinstance(r, dict)} <= ws, user
				assert set((dt.get("chart") or {}).get("data", {}).get("labels", [])) <= ws, (user, "'downtime analysis' chart")
				assert not minta("/api/method/frappe.desk.query_report.run", report_name="STOCK PROJECTED QTY", filters="{}"), user
				gudang = {r["warehouse"] for r in laporan(**frappe.form_dict)["result"] if isinstance(r, dict) and r.get("warehouse")}
				assert gudang and {frappe.db.get_value("Warehouse", w, "company") for w in gudang} <= pt, (user, "'STOCK PROJECTED QTY'", gudang)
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
		assert set(frappe.get_list("Plant Floor", filters=LOKASI, pluck="name")) == set(
			frappe.get_all("Plant Floor", filters=LOKASI, pluck="name")), "Pertamina doesn't read every site"
		assert {x["name"] for x in api.peta()["sites"]} == set(semua)
		for pf in semua:
			st = api.twin_snapshot(pf)["stations"]
			assert st and not any(x["workstation"] for x in st), f"BPT Live of {pf}: no stations, or a station link Pertamina can't open"
		# no stock, DOs or customers, and no station or downtime screens (2026-10-22): BPT Live reads them through the BPT
		for dt in ("Stock Entry", "Delivery Note", "Customer", "Item", "Stock Ledger Entry", "Warehouse", "Workstation",
				"Workstation Type", "Downtime Entry"):
			assert not frappe.has_permission(dt, "read"), f"Pertamina reads {dt}"
		roles = set(frappe.get_roles())
		assert not any({r.role for r in frappe.get_doc("Desktop Icon", i).roles} & roles for i in ("Manufacturing", "Stock", "AutoERP"))
		ditolak(lambda: run("Downtime Analysis", {"from_date": "2000-01-01", "to_date": "2100-01-01"}), "Pertamina")
		assert minta("/api/method/" + DILARANG[1], "POST", report_name="Stock Balance", filters="{}"), "Pertamina: a background report"
		assert stasiun_lantai(plant_floor=semua[0]) == [], "Pertamina sees the station board"
		# its plan (Jesse 2026-10-22): the twin, Laporan, Alokasi and the Asisten; BPT's sidebar is BPT Live alone, no Beranda
		bpt_items = [{"link_to": "bpt-live"}, {"link_to": "BPT"}, {"type": "Section Break"}, {"link_to": "Retest Tabung"}]
		bi = frappe._dict(workspace_sidebar_item={"bpt": {"items": bpt_items}, "laporan": {}, "alokasi": {}, "manufacturing": {}, "stock": {},
			"spbe": {}}, docs=[])
		boot(bi)
		assert bi.workspace_sidebar_item == {"bpt": {"items": [{"link_to": "bpt-live"}]}, "laporan": {}, "alokasi": {}}, bi.workspace_sidebar_item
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
		punya = set(frappe.get_all("Plant Floor", filters=BPT | {"bpt_mor": mor}, pluck="name"))  # its BPTs; its scope: every site
		lokasi = set(frappe.get_all("Plant Floor", filters=LOKASI | {"bpt_mor": mor}, pluck="name"))
		assert punya and set(frappe.get_list("Plant Floor", filters=LOKASI, pluck="name")) == lokasi, (mor, lokasi)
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
		assert set(frappe.get_all("User Permission", filters={"user": setup.MOR_USER, "allow": "Plant Floor"}, pluck="for_value")) == lokasi
		frappe.set_user("Administrator")  # the role given after the MOR still scopes the user (leak hunt 2026-10-20)
		baru = frappe.get_doc({"doctype": "User", "email": "uji-mor@contoh.test", "first_name": "Uji", "send_welcome_email": 0,
			"bpt_mor": "MOR 1"}).insert(ignore_permissions=True)
		baru.add_roles(PERTAMINA_MOR)
		assert set(frappe.get_all("User Permission", filters={"user": baru.name, "allow": "Plant Floor"}, pluck="for_value")) == set(
			frappe.get_all("Plant Floor", filters=LOKASI | {"bpt_mor": "MOR 1"}, pluck="name")), "role after MOR"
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
		assert api.peta()["terdaftar"] == alokasi.terdaftar(), "Pertamina gets the whole registered list"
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
		assert exp and api.peta()["terdaftar"] == exp, "mor3 gets its MOR's registered BPTs, and only those"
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
		_cek_spbe_contoh(minta)
		_cek_spbe(minta)
		_cek_spbe_kosong(minta)
		_cek_dua_pemilik()
	finally:
		frappe.set_user("Administrator")
		frappe.local.form_dict = frappe._dict()
		frappe.local.conf.disable_global_search = cari
		frappe.db.rollback()
		# __global_search is MyISAM, outside the rollback: rows of this check's throwaway records (uji-mor's from before 2026-10-30)
		frappe.db.sql("delete from `__global_search` where name in %s or name like %s",
			[(UJI_SPBE, UJI_PEMILIK, UJI_OPERATOR, UJI_DUA, "uji-mor@contoh.test", "UJS-06 Uji Kebocoran", UJI_STASIUN), "% - UJS"])
		# redis kept what was read from rolled-back rows (roles, User Permissions, the throwaway company); ERPNext's
		# Company insert clears every cache too
		frappe.clear_cache()
	return f"ok: retests visible {hasil}"


UJI_SPBE = "PT Uji SPBE (cek)"  # _check's throwaway SPBE: its company and Plant Floor (abbr UJS), and their owner
UJI_PEMILIK = "uji-dua@contoh.test"
UJI_OPERATOR = "uji-tiga@contoh.test"  # an SPBE operator on Max whose site has no station yet
UJI_DUA = "uji-empat@contoh.test"  # an owner holding Pemilik BPT and Pemilik SPBE
UJI_STASIUN = "UJS-01 Bongkar Tabung Kosong"


def _boot():
	"""The current user's boot lists as Desk builds them: Frappe's sidebars and desktop icons, then blokir.boot and boot."""
	from frappe.boot import get_allowed_pages, get_sidebar_items
	from frappe.desk.desktop import get_workspace_sidebar_items
	from frappe.desk.doctype.desktop_icon.desktop_icon import get_desktop_icons

	from bpt import blokir

	# Frappe's get_bootinfo builds them through load_user; unbuilt, the sidebars and icons came back empty from a warm
	# cache, and every "not in" assert passed on nothing (review 2026-10-31)
	frappe.get_user().build_permissions()
	frappe.cache.hdel("desktop_icons", frappe.session.user)
	bi = frappe._dict(workspaces=get_workspace_sidebar_items(), page_info=get_allowed_pages(), docs=[], user={})
	bi.workspace_sidebar_item = get_sidebar_items([w["name"] for w in bi.workspaces["pages"]])
	bi.desktop_icons = get_desktop_icons(bootinfo=bi)
	blokir.boot(bi)
	boot(bi)
	bi.ikon = {i.label for i in bi.desktop_icons if not i.hidden}
	return bi


def _cek_spbe_contoh(minta):
	"""The sample SPBE (setup.SITUS; Phase 2, Jesse 2026-10-30). Its owner is SMD's: both PTs, BPT screens SMD only, both
	icons and sidebars. Its operator on Max: its site and stations, nothing of BPT's (no records, cylinders, BPT Live,
	Beranda, BPT icon or Asisten). A BPT's owner and Pertamina get no SPBE sidebar or icon."""
	from frappe.desk.query_report import run

	from bpt import api, asisten, blokir, dasbor, setup

	spbe = next(x for x in setup.SITUS if x["jenis"] == "SPBE")
	if not frappe.db.exists("Plant Floor", spbe["pf"]):
		print(f"peran: {spbe['pf']} is not seeded (bpt.setup.seed_demo): the sample SPBE is not replayed")
		return
	tpm, smd = spbe["pf"], next(x for x in setup.SITUS if x["kode"] == "SMD")
	frappe.set_user(spbe["pemilik"])
	assert set(frappe.get_list("Plant Floor", pluck="name")) == {smd["pf"], tpm}, f"{spbe['pemilik']} doesn't read both sites"
	assert set(frappe.get_list("Company", pluck="name")) == {smd["company"], spbe["company"]}, f"{spbe['pemilik']} doesn't read both PTs"
	assert api.bpt_terlihat() == [smd["pf"]] and [x["name"] for x in api.peta()["sites"]] == [smd["pf"]], "an SPBE on a BPT screen"
	assert set(frappe.get_list("Retest Tabung", pluck="plant_floor", distinct=True)) == {smd["pf"]}, "an SPBE owner reads another BPT"
	ditolak(lambda: api.twin_snapshot(tpm), "BPT Live of an SPBE")
	# Laporan with the SPBE typed in: its empty state, no dialog; the filters' link search (get_query) offers BPTs only
	for nama in ("Rekap Harian", "Status Stasiun"):
		assert not run(nama, {"plant_floor": tpm})["result"], f"{nama} shows an SPBE"
	assert not dasbor.data(plant_floor=tpm)["ada"], "Dasbor Proses shows an SPBE"
	cari = [r["value"] for r in blokir.cari_tautan("Plant Floor", "", filters={"bpt_jenis": "BPT"})]
	assert cari == [smd["pf"]], f"the BPT filter's link search: {cari}"
	bi = _boot()
	assert {"bpt", "spbe"} <= set(bi.workspace_sidebar_item) and {"BPT", "SPBE"} <= bi.ikon, (spbe["pemilik"], bi.ikon)
	frappe.set_user(spbe["operator"])
	assert MAX in frappe.get_roles() and not _tanpa_cakupan_saya(spbe["operator"]), f"{spbe['operator']}: no Max, or refused"
	assert frappe.get_list("Plant Floor", pluck="name") == [tpm], f"{spbe['operator']} reads another site"
	ws = {f"{spbe['kode']}-{no:02d} {nama}" for no, nama, _, _ in setup.STATIONS_SPBE}
	assert set(frappe.get_list("Workstation", pluck="name")) == ws, f"{spbe['operator']} doesn't read exactly its 8 stations"
	assert not minta("/api/method/frappe.desk.form.load.getdoc", doctype="Plant Floor", name=tpm), "saring refuses an SPBE operator"
	# Tabung LPG: Paket Max's level-0 row (Frappe needs one beside its level-1 do_terakhir) is select only, no read
	for dt in ("Retest Tabung", "Tabung LPG", "Alokasi Tabung"):
		assert not frappe.has_permission(dt, "read"), f"an SPBE operator reads {dt}"
	assert not frappe.get_list("Tabung LPG", pluck="name"), f"{spbe['operator']} lists cylinders (Paket Max's select on Tabung LPG)"
	for pf in (tpm, smd["pf"]):
		ditolak(lambda p=pf: api.twin_snapshot(p), f"{spbe['operator']}: BPT Live of {pf}")
	ditolak(asisten._penanya, f"{spbe['operator']} asks the Asisten")
	assert minta("/api/method/" + DILARANG[1], "POST", report_name="Downtime Analysis", filters="{}"), "an SPBE operator's background report"
	bi = _boot()
	assert "spbe" in bi.workspace_sidebar_item and "SPBE" in bi.ikon, f"{spbe['operator']} lost the SPBE sidebar or icon"
	assert "bpt" not in bi.workspace_sidebar_item and "BPT" not in bi.ikon, f"{spbe['operator']} (Max) got BPT's sidebar or icon"
	assert "bpt-live" not in bi.page_info and "BPT" not in {w["name"] for w in bi.workspaces["pages"]}, "BPT Live or Beranda by URL"
	for user in (next(x["pemilik"] for x in setup.SITUS if x["kode"] == "MBD"), setup.PERTAMINA_USER):
		frappe.set_user(user)
		bi = _boot()
		assert "bpt" in bi.workspace_sidebar_item and "BPT" in bi.ikon, f"{user}: no BPT sidebar or icon (boot unbuilt?): the next assert proves nothing"
		assert "spbe" not in bi.workspace_sidebar_item and "SPBE" not in bi.ikon, f"{user} got the SPBE sidebar or icon"
	frappe.set_user("Administrator")


def _cek_spbe_kosong(minta):
	"""Downtime by site (Phase 2): an SPBE operator on Max whose site has no station yet holds no Workstation permission,
	and Frappe filtered Downtime Entry by its workstation only: it read every company's downtime, in lists and in
	Downtime Analysis. On UJS (from _cek_spbe), its station deleted, inside _check's rollback."""
	from frappe.desk.query_report import run
	from frappe.desk.reportview import get

	frappe.set_user("Administrator")
	assert frappe.db.count("Downtime Entry"), "no downtime to hide: run bpt.setup.seed_demo"
	assert frappe.get_hooks("permission_query_conditions").get("Downtime Entry") == ["bpt.peran.kondisi_downtime"], (
		"Downtime Entry's scope hook isn't loaded: bench clear-cache, and restart bench start after editing hooks.py")
	for ws in frappe.get_all("Workstation", filters={"plant_floor": UJI_SPBE}, pluck="name"):
		frappe.delete_doc("Workstation", ws, ignore_permissions=True)
	frappe.db.set_value("Company", UJI_SPBE, "bpt_paket", "Max")  # _cek_spbe left it on Pro
	frappe.get_doc({"doctype": "User", "email": UJI_OPERATOR, "first_name": "Uji", "send_welcome_email": 0,
		"roles": [{"role": OPERATOR_SPBE}]}).insert(ignore_permissions=True)
	atur(UJI_OPERATOR, UJI_SPBE, UJI_SPBE)
	assert MAX in frappe.get_roles(UJI_OPERATOR) and not frappe.db.exists("User Permission", {"user": UJI_OPERATOR, "allow": "Workstation"})
	rentang = {"from_date": "2000-01-01", "to_date": "2100-01-01"}
	frappe.set_user(UJI_OPERATOR)
	assert not _tanpa_cakupan_saya(UJI_OPERATOR), "an SPBE operator with no station yet is refused"
	assert not frappe.get_list("Downtime Entry"), "an SPBE with no station reads every company's downtime (Downtime Entry.bpt_plant_floor?)"
	assert not minta("/api/method/frappe.desk.reportview.get", doctype="Downtime Entry", fields=json.dumps(["name"]),
		ignore_user_permissions=1), "saring refuses the downtime list"
	assert not get(), "the downtime list (reportview.get) shows other companies' downtime"
	lap = laporan("Downtime Analysis", rentang)
	assert not lap["result"] and not (lap.get("chart") or {}).get("data", {}).get("labels"), f"Downtime Analysis: {lap['result'][:2]}"
	# the name in another case is the same report (MariaDB), past every exact-case check (leak hunt 2026-10-31)
	assert not minta("/api/method/frappe.desk.query_report.run", report_name="downtime analysis", filters=json.dumps(rentang))
	lap = laporan(**frappe.form_dict)
	assert not lap["result"] and not (lap.get("chart") or {}).get("data", {}).get("labels"), f"'downtime analysis': {lap['result'][:2]}"
	assert not run(frappe.form_dict.report_name, frappe.form_dict.filters)["result"], "'downtime analysis' export"
	# export_query runs Frappe's own report (not `laporan`) on the filters saring held: still nothing
	assert not run("Downtime Analysis", json.loads(_filter_laporan("Downtime Analysis", rentang)))["result"], "Downtime Analysis' export"
	lain = frappe.db.get_value("Downtime Entry", {"bpt_plant_floor": ("!=", UJI_SPBE)})
	assert not boleh("Downtime Entry", "read", doc=lain), f"an SPBE with no station opens {lain} (has_permission hook?)"
	# its first station: its downtime, filed by utils.catat_downtime (ignore_permissions), carries its site, and shows
	frappe.set_user("Administrator")
	ws = frappe.get_doc({"doctype": "Workstation", "workstation_name": UJI_STASIUN, "plant_floor": UJI_SPBE,
		"workstation_type": "Manual", "bpt_stasiun": 1, "production_capacity": 1, "status": "Production"}).insert(ignore_permissions=True)
	ws.status = "Problem"
	ws.save(ignore_permissions=True)
	frappe.db.set_value("Workstation", ws.name, "bpt_mati_sejak", frappe.utils.add_to_date(None, minutes=-10), update_modified=False)
	ws.reload()
	ws.status = "Production"
	ws.save(ignore_permissions=True)
	dt = frappe.get_last_doc("Downtime Entry", {"workstation": ws.name})
	assert dt.bpt_plant_floor == UJI_SPBE, f"catat_downtime's Downtime Entry has no site: {dt.bpt_plant_floor}"
	frappe.set_user(UJI_OPERATOR)
	assert frappe.get_list("Downtime Entry", pluck="name") == [dt.name], "an SPBE operator doesn't read exactly its own downtime"
	baris = [r for r in laporan("Downtime Analysis", rentang)["result"] if isinstance(r, dict)]
	assert [r["workstation"] for r in baris] == [ws.name], f"Downtime Analysis: {baris}"
	# fail closed: a scoped user left with no site reads no downtime (the hooks let Frappe's Workstation-only filter decide)
	frappe.set_user("Administrator")
	frappe.delete_doc("User Permission", frappe.db.get_value("User Permission", {"user": UJI_OPERATOR, "allow": "Plant Floor"}),
		ignore_permissions=True)
	assert kondisi_downtime(UJI_OPERATOR) == "1=0" and not boleh_downtime(dt, user=UJI_OPERATOR), "a scoped user with no site reads downtime"


def _cek_dua_pemilik():
	"""An owner of a BPT and an SPBE holding both owner roles (Phase 2): Pemilik SPBE alone already reads the union of
	its PTs, given in Desk's order (the role, then each Company permission); one default each, the first given; Paket
	Max while either PT is Max."""
	from bpt import api

	frappe.set_user("Administrator")
	mbd = frappe.db.get_value("Plant Floor", {"bpt_kode": "MBD"}, ["name", "company"], as_dict=True)
	frappe.get_doc({"doctype": "User", "email": UJI_DUA, "first_name": "Uji", "send_welcome_email": 0,
		"roles": [{"role": PEMILIK_SPBE}]}).insert(ignore_permissions=True)
	for company in (UJI_SPBE, mbd.company):
		frappe.get_doc({"doctype": "User Permission", "user": UJI_DUA, "allow": "Company", "for_value": company,
			"apply_to_all_doctypes": 1}).insert(ignore_permissions=True)
	izin = lambda: {(up.allow, up.for_value): up.is_default for up in frappe.get_all(  # noqa: E731
		"User Permission", filters={"user": UJI_DUA}, fields=["allow", "for_value", "is_default"])}
	akar = frappe.get_all("Warehouse", filters={"company": ("in", (UJI_SPBE, mbd.company)), "is_group": 1,
		"parent_warehouse": ("is", "not set")}, pluck="name")
	ingin = {("Company", UJI_SPBE), ("Company", mbd.company), ("Plant Floor", UJI_SPBE), ("Plant Floor", mbd.name),
		*(("Warehouse", w) for w in akar),
		*(("Workstation", w) for w in frappe.get_all("Workstation", filters={"plant_floor": ("in", (UJI_SPBE, mbd.name))}, pluck="name"))}
	for peran_ in ("Pemilik SPBE alone", "both owner roles"):
		if peran_ == "both owner roles":
			frappe.get_doc("User", UJI_DUA).add_roles(PEMILIK)
		assert set(izin()) == ingin, f"{peran_}: an owner of a BPT and an SPBE isn't scoped to both: {set(izin()) ^ ingin}"
		utama = sorted(k for k, d in izin().items() if d)
		assert utama == [("Company", UJI_SPBE), ("Plant Floor", UJI_SPBE)], f"{peran_}: not one default each, the first given: {utama}"
	assert MAX in frappe.get_roles(UJI_DUA), "an owner of two Max PTs has no Paket Max"
	frappe.db.set_value("Company", mbd.company, "bpt_paket", "Pro")  # set, not saved: MBD's own users stay as they are
	sinkron(UJI_DUA)
	assert MAX in frappe.get_roles(UJI_DUA), "Pro on the BPT took Paket Max while the SPBE is Max"
	frappe.db.set_value("Company", UJI_SPBE, "bpt_paket", "Pro")
	sinkron(UJI_DUA)
	assert MAX not in frappe.get_roles(UJI_DUA), "Pro on both PTs kept Paket Max"
	frappe.db.set_value("Company", mbd.company, "bpt_paket", "Max")
	frappe.set_user(UJI_DUA)
	assert set(frappe.get_list("Plant Floor", pluck="name")) == {UJI_SPBE, mbd.name}, "the dual owner doesn't read both sites"
	assert api.bpt_terlihat() == [mbd.name], "an SPBE on the dual owner's BPT screens"
	frappe.set_user("Administrator")


def _cek_spbe(minta):
	"""The owner side for BPT + SPBE (Jesse 2026-10-30), on a throwaway SPBE company inside _check's rollback: an owner of
	two PTs reads the union of their sites, one default each; an SPBE is in scope but on no BPT screen; ERPNext's default
	warehouses go, an SPBE's tank stays."""
	from bpt import alokasi, api, setup

	frappe.set_user("Administrator")
	lang, frappe.local.lang = frappe.local.lang, "id"  # ERPNext names the company's warehouses in the site language
	try:
		frappe.get_doc(
			{"doctype": "Company", "company_name": UJI_SPBE, "abbr": "UJS", "default_currency": "IDR", "country": "Indonesia",
			"create_chart_of_accounts_based_on": "Standard Template", "chart_of_accounts": "Standard"}
		).insert(ignore_permissions=True)
	finally:
		frappe.local.lang = lang
	induk = frappe.db.get_value("Warehouse", {"company": UJI_SPBE, "is_group": 1, "parent_warehouse": ("is", "not set")})
	tangki = frappe.get_doc(
		{"doctype": "Warehouse", "warehouse_name": "Tangki LPG", "company": UJI_SPBE, "parent_warehouse": induk}
	).insert(ignore_permissions=True).name
	bawaan = [f"{frappe._(n, lang='id')} - UJS" for n in stok.GUDANG_ERPNEXT]
	assert all(frappe.db.exists("Warehouse", w) for w in bawaan), f"ERPNext's default warehouses are named otherwise: {bawaan}"
	# accounting off on every company; the gudang only on a BPT's
	setup._siapkan_perusahaan()
	assert not frappe.db.get_value("Company", UJI_SPBE, "enable_perpetual_inventory"), "_siapkan_perusahaan left an SPBE's accounting on"
	assert not frappe.db.exists("Warehouse", stok.gudang(UJI_SPBE)), "_siapkan_perusahaan gave an SPBE company a Gudang BPT"
	stok.ensure_masters(UJI_SPBE)
	assert frappe.db.exists("Warehouse", tangki), "ensure_masters deleted an SPBE's empty tank (only GUDANG_ERPNEXT may go)"
	assert not any(frappe.db.exists("Warehouse", w) for w in bawaan), "ensure_masters kept ERPNext's default warehouses named in id"
	# a Company permission without a scoped role gives nothing (sinkron made anyone holding one Paket Max)
	pengguna = frappe.get_doc({"doctype": "User", "email": UJI_PEMILIK, "first_name": "Uji", "send_welcome_email": 0}).insert(
		ignore_permissions=True).name
	izin = lambda: {  # noqa: E731
		(up.allow, up.for_value): up.is_default
		for up in frappe.get_all("User Permission", filters={"user": pengguna}, fields=["allow", "for_value", "is_default"])
	}
	utama = lambda: sorted(x for x, d in izin().items() if d)  # noqa: E731
	frappe.get_doc({"doctype": "User Permission", "user": pengguna, "allow": "Company", "for_value": UJI_SPBE,
		"apply_to_all_doctypes": 1}).insert(ignore_permissions=True)
	assert set(izin()) == {("Company", UJI_SPBE)} and MAX not in frappe.get_roles(pengguna), f"no role, yet scoped: {izin()}"
	# the role after the Company permission (Desk's order) scopes the user; with no site yet it is refused (fail closed)
	u = frappe.get_doc("User", pengguna)
	u.add_roles(PEMILIK)
	assert ("Warehouse", induk) in izin() and MAX in frappe.get_roles(pengguna), f"ubah missed the role given second: {izin()}"
	segar = lambda d: d.modified == frappe.db.get_value(d.doctype, d.name, "modified")  # noqa: E731
	assert MAX in {r.role for r in u.roles} and segar(u),"Desk's User form kept the copy from before Paket Max (TimestampMismatchError next)"
	assert _tanpa_cakupan_saya(pengguna) and pengguna in tanpa_cakupan(), "an owner with no Plant Floor permission isn't refused"
	frappe.set_user(pengguna)
	assert minta("/api/method/bpt.api.default_plant_floor"), "saring let an owner with no Plant Floor permission through"
	frappe.set_user("Administrator")
	# an SPBE site: in its owner's scope; no Alokasi row, no BPT role key
	frappe.get_doc({"doctype": "Plant Floor", "floor_name": UJI_SPBE, "company": UJI_SPBE, "warehouse": tangki, "bpt_kode": "UJS",
		"bpt_jenis": "SPBE"}).insert(ignore_permissions=True)
	ws = frappe.get_doc(
		{"doctype": "Workstation", "workstation_name": "UJS-06 Uji Kebocoran", "plant_floor": UJI_SPBE, "workstation_type": "Otomatis",
		"bpt_stasiun": 6, "production_capacity": 1, "status": "Production"}
	).insert(ignore_permissions=True).name
	assert {("Plant Floor", UJI_SPBE), ("Workstation", ws)} <= set(izin()), f"an SPBE isn't in its owner's scope: {izin()}"
	assert not _tanpa_cakupan_saya(pengguna), "an owner of an SPBE is refused"
	assert not alokasi.sinkron() and not frappe.db.exists(alokasi.DT, {"plant_floor": UJI_SPBE}), "an SPBE got an Alokasi row"
	setup._isi_kunci()
	assert not frappe.db.get_value("Workstation", ws, "bpt_kunci"), "_isi_kunci gave an SPBE station a BPT role key"
	# a second PT: the union of both, one default each (the one it had), and sinkron again changes nothing for anyone
	smd = frappe.db.get_value("Plant Floor", {"bpt_kode": "SMD"}, ["name", "company"], as_dict=True)
	frappe.get_doc({"doctype": "User Permission", "user": pengguna, "allow": "Company", "for_value": smd.company,
		"apply_to_all_doctypes": 1}).insert(ignore_permissions=True)
	akar = frappe.db.get_value("Warehouse", {"company": smd.company, "is_group": 1, "parent_warehouse": ("is", "not set")})
	ingin = {("Company", UJI_SPBE), ("Company", smd.company), ("Warehouse", induk), ("Warehouse", akar), ("Plant Floor", UJI_SPBE),
		("Plant Floor", smd.name), *(("Workstation", w) for w in frappe.get_all("Workstation", filters={"plant_floor": ("in", [UJI_SPBE, smd.name])}, pluck="name"))}
	assert set(izin()) == ingin, f"an owner of two PTs isn't scoped to both: {set(izin()) ^ ingin}"
	assert utama() == [("Company", UJI_SPBE), ("Plant Floor", UJI_SPBE)], f"not one default each, the one it had: {utama()}"
	semua_izin = lambda: frappe.get_all("User Permission", fields=["name", "user", "allow", "for_value", "is_default"], order_by="name")  # noqa: E731
	sebelum = semua_izin()
	sinkron()
	assert semua_izin() == sebelum, "a second sinkron changed someone's User Permissions"
	# BPT screens show the BPT only; another company stays refused; a stock report gets the default company
	mbd = frappe.db.get_value("Plant Floor", {"bpt_kode": "MBD"}, ["name", "company"], as_dict=True)
	frappe.set_user(pengguna)
	assert set(frappe.get_list("Plant Floor", pluck="name")) == {UJI_SPBE, smd.name}, "the owner doesn't read both sites"
	assert api.bpt_terlihat() == [smd.name] and [x["name"] for x in api.peta()["sites"]] == [smd.name], "an SPBE on a BPT screen"
	assert set(frappe.get_list("Retest Tabung", pluck="plant_floor", distinct=True)) == {smd.name}, "an owner of two PTs reads another BPT"
	assert not minta("/api/method/bpt.api.default_plant_floor"), "saring refuses an owner of two PTs"
	ditolak(lambda: api.twin_snapshot(mbd.name), pengguna)
	ditolak(lambda: _filter_laporan("Stock Projected Qty", {"company": mbd.company}), pengguna)
	assert json.loads(_filter_laporan("Stock Projected Qty", {}))["company"] == UJI_SPBE, "a stock report without a company: not the default"
	assert json.loads(_filter_laporan("Stock Ledger", {"company": smd.company}))["company"] == smd.company, "its second PT refused"
	# Pertamina reads the SPBE's Plant Floor, but no BPT screen shows it
	frappe.set_user(setup.PERTAMINA_USER)
	assert UJI_SPBE in frappe.get_list("Plant Floor", pluck="name"), "Pertamina doesn't read an SPBE"
	assert UJI_SPBE not in api.bpt_terlihat() and UJI_SPBE not in {x["name"] for x in api.peta()["sites"]}, "an SPBE on Pertamina's map"
	# one tier per owner: Max while any of its companies is Max
	frappe.set_user("Administrator")
	uji = frappe.get_doc("Company", UJI_SPBE)
	uji.bpt_paket = "Pro"
	uji.save()  # doc_event: re-scopes its users
	assert MAX in frappe.get_roles(pengguna), "Pro on one of two PTs took Paket Max"
	paket = frappe.db.get_value("Company", smd.company, "bpt_paket")
	frappe.db.set_value("Company", smd.company, "bpt_paket", "Pro")  # set, not saved: SMD's own users stay as they are
	sinkron(pengguna)
	assert MAX not in frappe.get_roles(pengguna), "Pro on both PTs kept Paket Max"
	frappe.db.set_value("Company", smd.company, "bpt_paket", paket)
	# removing a company in Desk (after_delete) takes its site, stations and gudang; the last one takes everything
	frappe.delete_doc("User Permission", frappe.db.get_value("User Permission", {"user": pengguna, "allow": "Company", "for_value": UJI_SPBE}),
		ignore_permissions=True)
	ingin = {x for x in ingin if x[1] not in (UJI_SPBE, induk, ws)}
	assert set(izin()) == ingin, f"a removed company left its scope (User Permission after_delete hook?): {set(izin()) ^ ingin}"
	assert utama() == [("Company", smd.company), ("Plant Floor", smd.name)], f"the default didn't move to the PT left: {utama()}"
	# an edit in Desk moving the row to another PT moves the scope (on_update; review 2026-10-30: it kept the old PT's sites)
	up = frappe.get_doc("User Permission", frappe.db.get_value("User Permission", {"user": pengguna, "allow": "Company"}))
	up.for_value = mbd.company
	up.save(ignore_permissions=True)
	assert ("Plant Floor", mbd.name) in izin() and not set(izin()) & ingin, f"an edited Company permission kept the old PT: {izin()}"
	frappe.delete_doc("User Permission", up.name, ignore_permissions=True)
	assert not izin(), f"the last company removed left permissions: {izin()}"
	# the role first, then the first Company permission (Desk leaves Is Default off): _tulis makes it the default, and the
	# form gets that copy back
	up = frappe.get_doc({"doctype": "User Permission", "user": pengguna, "allow": "Company", "for_value": smd.company,
		"apply_to_all_doctypes": 1}).insert(ignore_permissions=True)
	assert up.is_default and segar(up), "Desk's User Permission form kept the copy from before it became the default"
	# a second row for the same PT, limited to one doctype (Frappe allows it), never becomes a second default (broke migrate)
	frappe.get_doc({"doctype": "User Permission", "user": pengguna, "allow": "Company", "for_value": smd.company,
		"apply_to_all_doctypes": 0, "applicable_for": "Delivery Note"}).insert(ignore_permissions=True)
	assert frappe.db.count("User Permission", {"user": pengguna, "allow": "Company", "is_default": 1}) == 1, "two default companies"
	# the owner role taken away takes Paket Max (it kept Max's screens on the old scope); peran then leaves the user alone:
	# removing its Company permissions wipes nothing set by hand
	u.reload()
	u.remove_roles(PEMILIK)
	assert MAX not in frappe.get_roles(pengguna) and MAX not in {r.role for r in u.roles} and segar(u), "Paket Max outlived the owner role"
	for name in frappe.get_all("User Permission", filters={"user": pengguna, "allow": "Company"}, pluck="name"):
		frappe.delete_doc("User Permission", name, ignore_permissions=True)
	assert ("Plant Floor", smd.name) in izin(), "removing a Company permission wiped a user peran doesn't scope"

