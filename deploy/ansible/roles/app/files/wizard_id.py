# The setup wizard in Indonesian (docs/deploy-prep.md, Site setup order 2). The same body as tools/lokal.sh's
# heredoc: keep them in step. Run from the bench's sites/ with env SITE, COMPANY, ABBR, on stdin of ../env/bin/python.
import os

import frappe
from frappe.utils import nowdate

frappe.init(site=os.environ["SITE"], sites_path=".")
frappe.connect()
if frappe.is_setup_complete():
	print("wizard sudah selesai")
else:
	frappe.db.set_value("Language", "id", "enabled", 1)
	frappe.db.commit()
	frappe.local.lang = "id"
	from frappe.desk.page.setup_wizard.setup_wizard import setup_complete

	tahun = nowdate()[:4]
	setup_complete({
		"language": "Indonesia", "country": "Indonesia", "timezone": "Asia/Jakarta", "currency": "IDR",
		"company_name": os.environ["COMPANY"], "company_abbr": os.environ["ABBR"],
		"chart_of_accounts": "Indonesia - Chart of Accounts",
		"fy_start_date": f"{tahun}-01-01", "fy_end_date": f"{tahun}-12-31", "setup_demo": 0,
	})
	frappe.db.commit()
	print("wizard selesai")
frappe.destroy()
