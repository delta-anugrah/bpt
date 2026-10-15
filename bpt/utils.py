import frappe


def relax_snapshot_isolation(*args, **kwargs):
	"""MariaDB 11.6+ turns a concurrent same-row update into error 1020 instead of a lock
	wait, and Frappe reads a document then updates it later in the same transaction all over
	the place (dashboard charts, naming series). Frappe shows 1020 as "Deadlock Occurred".
	Restore the pre-11.6 behaviour for this connection; older servers don't know the variable."""
	# ponytail: same fix as the Palm Mill branch of the fork; move it to AutoERP main if a third app needs it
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


def workstation_changed(doc, method=None, *args):
	publish(doc.plant_floor)


def plant_floor_changed(doc, method=None, *args):
	publish(doc.name)
