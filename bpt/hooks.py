app_name = "bpt"
app_title = "BPT"
app_publisher = "Jesse Samuel"
app_description = "Bengkel Pemeliharaan Tabung: LPG cylinder retest records and the BPT Live digital twin"
app_email = "jessewidjaja@gmail.com"
app_license = "unlicensed"

required_apps = ["erpnext"]

# Custom fields on Plant Floor / Workstation, workstation types and read access for BPT users.
# Runs on install and on every migrate, so a site where bpt was installed earlier picks up changes.
after_install = "bpt.setup.ensure_setup"
after_migrate = "bpt.setup.ensure_setup"

# MariaDB 11.6+ snapshot isolation makes Frappe's read-then-update patterns fail as "Deadlock Occurred".
before_request = ["bpt.utils.relax_snapshot_isolation"]
before_job = ["bpt.utils.relax_snapshot_isolation"]

# The twin listens on its Plant Floor's realtime room; ERPNext's own event only fires on a status change.
doc_events = {
	"Workstation": {
		"on_update": "bpt.utils.workstation_changed",
		"after_rename": "bpt.utils.workstation_changed",
		"on_trash": "bpt.utils.workstation_changed",
	},
	"Plant Floor": {"on_update": "bpt.utils.plant_floor_changed"},
}
