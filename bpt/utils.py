import os

import frappe
from frappe.utils import now_datetime

_assets_mtime = None


def assets_segar(*args, **kwargs):
	"""before_request: every asset build (bench start's watcher on a CSS/JS save, bench build) renames the bundles, and
	the web process keeps the old list (frappe.client_cache, up to 10 minutes), so Desk linked deleted CSS and showed
	unstyled. Drop the cached list whenever assets.json changes on disk; costs one stat per request."""
	global _assets_mtime
	try:
		mtime = os.path.getmtime(os.path.join(frappe.local.sites_path, "assets", "assets.json"))
	except OSError:
		return
	if mtime != _assets_mtime:
		if _assets_mtime is not None:
			frappe.client_cache.delete_value("assets_json", shared=True)
		_assets_mtime = mtime


def relax_snapshot_isolation(*args, **kwargs):
	"""MariaDB 11.6+ turns a concurrent same-row update into error 1020 instead of a lock
	wait, and Frappe reads a document then updates it later in the same transaction all over
	the place (dashboard charts, naming series). Frappe shows 1020 as "Deadlock Occurred".
	Restore the pre-11.6 behaviour for this connection; older servers don't know the variable."""
	# ponytail: belongs in AutoERP main once a second app needs it
	if frappe.db.db_type != "mariadb":
		return
	try:
		frappe.db.sql("set session innodb_snapshot_isolation = OFF")
	except Exception:
		pass


def publish(plant_floor: str | None):
	"""Tell open BPT Live pages of this plant floor to refetch their snapshot (after the commit, so they read it).
	First, also after the commit, raise its cache version (bpt/ingatan.py): the refetch then reads the new figures, and
	a request between the write and the commit can't cache the old ones under the new version."""
	if plant_floor:
		from bpt import ingatan

		frappe.db.after_commit.add(lambda: ingatan.naikkan(plant_floor))
		frappe.publish_realtime(
			"bpt_twin", {"plant_floor": plant_floor}, doctype="Plant Floor", docname=plant_floor, after_commit=True
		)


def publish_spbe(spbe: str | None, kejadian: bool = False) -> None:
	"""Tell this SPBE's open pages to refetch (its doc room; `spbe.kirim` after a batch with `baru`). `kejadian`: only
	gate events changed, so Kunjungan Truk and SPBE Live ignore it; Kejadian Gate takes both."""
	if spbe:
		from bpt import ingatan

		frappe.db.after_commit.add(lambda: ingatan.naikkan(f"pantau:{spbe}"))  # Pantau SPBE's cached day
		frappe.publish_realtime("bpt_spbe", {"spbe": spbe, **({"kejadian": 1} if kejadian else {})}, doctype="SPBE", docname=spbe, after_commit=True)


MATI = {"Maintenance": "Unplanned machine maintenance", "Problem": "Machine malfunction"}


def workstation_changed(doc, method=None, *args):
	if method == "on_update":
		catat_downtime(doc)
	publish(doc.plant_floor)


def catat_downtime(doc):
	"""The downtime log writes itself: Problem/Maintenance starts the clock, leaving it files a Downtime Entry."""
	before = doc.get_doc_before_save()
	lama = before.status if before else None
	if doc.status == lama:
		return
	if lama in MATI and doc.get("bpt_mati_sejak"):
		frappe.get_doc(
			{
				"doctype": "Downtime Entry",
				"workstation": doc.name,
				"from_time": doc.bpt_mati_sejak,
				"to_time": now_datetime(),
				"stop_reason": MATI[lama],
				"remarks": f"Otomatis dari status stasiun ({lama})",
			}
		).insert(ignore_permissions=True)
	doc.db_set("bpt_mati_sejak", now_datetime() if doc.status in MATI else None, update_modified=False)


def plant_floor_changed(doc, method=None, *args):
	publish(doc.name)


# BPT Live draws station and BPT names into innerHTML. Some twin sinks (twin.js where()/cylStatus()) are not escaped,
# and twin.js is generated from a file that lives only on the original Mac. So the names are kept HTML-safe at the
# source: a name with these characters is refused on save, on the cloud and on the replica (design §15 item 7, T18).
NAMA_HTML = ("<", ">", '"', "'", "&", "`")
# fieldname that becomes the doc name, per doctype
NAMA_FIELD = {
	"Workstation": "workstation_name",
	"Plant Floor": "floor_name",
	"Workstation Type": "workstation_type",
	"SPBE": "nama_spbe",  # Data Kendaraan and the SPBE list (Phase 4); replicated
}
# other text fields drawn into HTML: the BPT code is a Select label on the owner's Pengguna screen (Frappe's
# Select writes labels with .html()) and part of BPT Live's labels (leak hunt, Task 3 of the cloud accounts
# plan)
TEKS_FIELD = {"Plant Floor": ("bpt_kode",), "SPBE": ("kode", "kota")}


def muat_induk(doc) -> None:
	"""A child row loaded on its own (`frappe.get_doc(child, name)`: frappe.client.get, /api/resource) gets its parent
	as `parent_doc`. Frappe's `has_child_permission` judges the row by `parent_doc`, which a standalone child lacks, so
	it checked the parent DocType only and any reader of Retest Tabung or Kunjungan SPBE opened another tenant's Jejak
	or Langkah row by name (Phase 4 Task 4). Called from those controllers' `load_from_db`; an orphan row fails to load."""
	if doc.parenttype and doc.parent:
		doc.parent_doc = frappe.get_lazy_doc(doc.parenttype, doc.parent)


def muat_induk(doc) -> None:
	"""A child row loaded on its own (`frappe.get_doc(child, name)`: frappe.client.get, /api/resource) gets its parent
	as `parent_doc`. Frappe's `has_child_permission` judges the row by `parent_doc`, which a standalone child lacks, so
	it checked the parent DocType only and any reader of Retest Tabung or Delivery Note opened another tenant's Jejak
	or Tabung Dikirim row by name (leak hunt 2026-11-14). Called from those controllers' `load_from_db`; an orphan row
	fails to load."""
	if doc.parenttype and doc.parent:
		doc.parent_doc = frappe.get_lazy_doc(doc.parenttype, doc.parent)


def _tolak_html(nilai):
	if nilai and any(c in nilai for c in NAMA_HTML):
		frappe.throw(f"Nama tidak boleh memakai karakter { ' '.join(NAMA_HTML) }.", title="Nama tidak valid")


def nama_aman(doc, method=None, *args):
	"""Refuse HTML-unsafe characters in a station's or BPT's name, so it can't carry a script into a Pertamina viewer's
	BPT Live (the twin interpolates the name into innerHTML). Wired as `validate` (the save path) and `before_rename`
	(the rename path, which skips validate; Frappe's own validate_name blocks only < and >). On rename the new name is
	in `args` (before_rename(doc, method, old, new, merge))."""
	field = NAMA_FIELD.get(doc.doctype)
	if method == "before_rename":
		_tolak_html(args[1] if len(args) > 1 else None)  # the new name
	elif field:
		_tolak_html(doc.get(field))
	if method != "before_rename":
		for f in TEKS_FIELD.get(doc.doctype, ()):
			_tolak_html(doc.get(f))


def nama_tidak_aman() -> list[tuple[str, str]]:
	"""(doctype, name) of every Workstation, Plant Floor and Workstation Type whose name, name field or
	`TEKS_FIELD` holds an HTML character: values stored before `nama_aman` existed (or written past it) that
	BPT Live or the Pengguna screen would still draw."""
	hasil = []
	for dt, field in NAMA_FIELD.items():
		for name, *nilai in frappe.get_all(dt, fields=["name", field, *TEKS_FIELD.get(dt, ())], as_list=True):
			if any(c in (x or "") for x in (name, *nilai) for c in NAMA_HTML):
				hasil.append((dt, name))
	return hasil


def _check():
	"""Self-check: `bench --site bpt.localhost execute bpt.utils._check`. Covers both the save path (validate) and the
	rename path (before_rename), because Frappe's rename does not run validate and its own validate_name blocks only
	< and > (not " ' & `). No lasting writes: the rename is rolled back."""
	for dt, field in NAMA_FIELD.items():
		doc = frappe.new_doc(dt)
		doc.set(field, 'Stasiun <img src=x onerror=alert(1)>')
		try:
			nama_aman(doc)
			raise AssertionError(f"{dt}: an HTML name was accepted on save")
		except frappe.ValidationError:
			frappe.clear_messages()
		# a normal name passes
		doc.set(field, "Stasiun 1 (Seleksi)")
		nama_aman(doc)

	# the rename path: renaming to an HTML name must be refused for every one of the four characters Frappe lets through
	contoh = {dt: frappe.get_all(dt, limit=1, pluck="name") for dt in NAMA_FIELD}
	for dt, names in contoh.items():
		if not names:
			continue
		asli = names[0]
		for jahat in (f'{asli} "q"', f"{asli} 'q'", f"{asli} &amp", f"{asli} `x`"):
			try:
				frappe.rename_doc(dt, asli, jahat, force=True)
				frappe.db.rollback()
				raise AssertionError(f"{dt}: rename to {jahat!r} was accepted")
			except frappe.ValidationError:
				frappe.clear_messages()
	assert not nama_tidak_aman(), f"stored names with HTML characters: {nama_tidak_aman()[:5]}; rename them"
	# the scan bites: a name written past validate, as data stored before nama_aman would be
	wt = frappe.get_all("Workstation Type", limit=1, pluck="name")[0]
	frappe.db.sql("update `tabWorkstation Type` set workstation_type = %s where name = %s", ("A<b>", wt))
	assert ("Workstation Type", wt) in nama_tidak_aman()
	frappe.db.rollback()
	# the BPT code (TEKS_FIELD): refused on save, swept when stored past validate
	pf = frappe.new_doc("Plant Floor")
	pf.floor_name = "BPT Cek Kode"
	for jahat in ("<img src=x onerror=alert(1)>", "A>B", 'A"B', "A&B"):
		pf.bpt_kode = jahat
		try:
			nama_aman(pf, "validate")
			raise AssertionError(f"Plant Floor: bpt_kode {jahat!r} was accepted on save")
		except frappe.ValidationError:
			frappe.clear_messages()
	pf.bpt_kode = "SMD"
	nama_aman(pf, "validate")
	pfs = frappe.get_all("Plant Floor", limit=1, pluck="name")
	if pfs:
		frappe.db.sql("update `tabPlant Floor` set bpt_kode = %s where name = %s", ("<b>", pfs[0]))
		assert ("Plant Floor", pfs[0]) in nama_tidak_aman(), "nama_tidak_aman misses a stored bpt_kode"
		frappe.db.rollback()
	# SPBE (Phase 4): its name, code and city are drawn on Data Kendaraan and replicated; refused on save, swept
	assert "SPBE" in NAMA_FIELD and "kode" in TEKS_FIELD.get("SPBE", ()), "SPBE missing from NAMA_FIELD/TEKS_FIELD"
	# a throwaway SPBE inside the rollback, so the probe never skips on a site without SPBE rows; the flag lets it
	# past the copy's read-only fence (pasang_server.sh runs this check on onprem too)
	lama = frappe.flags.bpt_replikasi
	frappe.flags.bpt_replikasi = True
	try:
		doc = frappe.get_doc({
			"doctype": "SPBE", "kode": "CEK-UTILS-SPBE", "nama_spbe": "SPBE Uji", "mor": "MOR 1", "kota": "Kota",
		})
		doc.flags.tanpa_lokasi = True  # a test SPBE has no SPBE site (SPBE.validate's cloud rule; make setup-cloud, 2026-12-02)
		spbe = doc.insert(ignore_permissions=True).name
	finally:
		frappe.flags.bpt_replikasi = lama
	frappe.db.sql("update `tabSPBE` set kota = %s where name = %s", ("Kota & Co", spbe))
	assert ("SPBE", spbe) in nama_tidak_aman(), "nama_tidak_aman misses a stored SPBE kota"
	frappe.db.rollback()
	assert not frappe.db.exists("SPBE", spbe), "the throwaway SPBE survived the rollback"
	return "ok"
