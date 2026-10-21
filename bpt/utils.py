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
	"""Tell open BPT Live pages of this plant floor to refetch their snapshot (after the commit, so they read it)."""
	if plant_floor:
		frappe.publish_realtime(
			"bpt_twin", {"plant_floor": plant_floor}, doctype="Plant Floor", docname=plant_floor, after_commit=True
		)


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
