"""The accounts typed in `make setup` / `make akun` (tools/tanya.sh), made on the local Docker site (mode tunggal).
Piped into the tools container by tools/lokal.sh, never copied into the image:

  cd sites && ../env/bin/python - admin    # Administrator's password only (before a wizard filled by hand)
  cd sites && ../env/bin/python - semua    # Administrator and every account (after seed_demo: the BPTs exist)

The answers come in the environment variable BPT_AKUN (JSON: {"Administrator": pw, "akun": [{"peran", "email",
"sandi", "mor"?}]}), never on a command line or in a file; nothing here prints a password. A rerun sets the
password again and keeps the account's scope current (peran.atur and atur_mor are idempotent).
"""

import json
import os
import sys

import frappe
from frappe.utils.password import update_password

frappe.init(site=os.environ["SITE"], sites_path=".")
frappe.connect()

from bpt import peran, setup

SMD = setup.SITUS[0]  # PT Sumedang Indah, the original twin
# key → (first name, last name, roles)
PERAN = {
	"pertamina": ("Pengawas", "Pertamina", [peran.PERTAMINA]),
	"mor": ("Pengawas", "MOR", [peran.PERTAMINA_MOR]),
	"pemilik": ("Pemilik", "Sumedang", [peran.PEMILIK]),
	"operator": ("Operator", "Sumedang", [setup.ROLE]),
}

data = json.loads(os.environ["BPT_AKUN"])
bagian = sys.argv[1] if len(sys.argv) > 1 else "semua"
assert bagian in ("admin", "semua"), "bagian: admin atau semua"

update_password("Administrator", data["Administrator"])
dibuat = ["Administrator"]
if bagian == "semua":
	for a in data.get("akun", []):
		first, last, roles = PERAN[a["peran"]]
		email = a["email"].strip().lower()
		if a["peran"] == "mor":
			mor = int(a["mor"])
			assert 1 <= mor <= 8, "MOR 1 sampai 8"
			last = f"MOR {mor}"
		setup._pengguna(email, first, last, roles)
		if a["peran"] == "mor":
			frappe.db.set_value("User", email, "bpt_mor", f"MOR {mor}")
			peran.atur_mor(email, mor)
		elif a["peran"] == "pemilik":
			peran.atur(email, SMD["company"])
		elif a["peran"] == "operator":
			peran.atur(email, SMD["company"], SMD["pf"])
		update_password(email, a["sandi"])
		dibuat.append(email)
frappe.db.commit()
print("akun:", ", ".join(dibuat))
frappe.destroy()
