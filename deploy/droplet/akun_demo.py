"""Demo logins for the client demo on demo-bpt.smagri.id: copies of seed_demo's scoped users under @example.test,
their passwords in akun-demo.txt (chmod 600, next to .env). A password already in that file (`atur-sandi.sh`, or an
earlier run) is kept, Administrator's included; only a missing one is random. Run inside the `tools` container:
  cd sites && ../env/bin/python /tmp/akun_demo.py /tmp/out/akun-demo.txt
"""

import os
import secrets
import sys

import frappe
from frappe.utils.password import update_password

frappe.init(site=os.environ["SITE"], sites_path=".")
frappe.connect()

from bpt import peran, setup  # noqa: E402

AKUN = [  # (email, first, last, roles, scope)
	("pertamina@example.test", "Pengawas", "Pertamina", [peran.PERTAMINA], None),
	("mor3@example.test", "Pengawas", "MOR 3", [peran.PERTAMINA_MOR], ("mor", 3)),
	("operator@example.test", "Operator", "Sumedang", [setup.ROLE], ("bpt", "PT Sumedang Indah")),
]

lama = {}
if os.path.exists(sys.argv[1]):
	with open(sys.argv[1]) as f:
		lama = dict(b.rstrip("\n").split("\t", 1) for b in f if "\t" in b)
admin = lama.get("Administrator") or os.environ.get("ADMIN_PASSWORD")
if not admin:  # an Ansible-built server keeps no ADMIN_PASSWORD in .env
	sys.exit("Sandi Administrator belum ada. Jalankan atur-sandi.sh sekali dulu (isi sandi Administrator).")
update_password("Administrator", admin)
baris = [f"Administrator\t{admin}"]
for email, first, last, roles, scope in AKUN:
	setup._pengguna(email, first, last, roles)
	if scope and scope[0] == "mor":
		frappe.db.set_value("User", email, "bpt_mor", f"MOR {scope[1]}")
		peran.atur_mor(email, scope[1])
	elif scope:
		pf = scope[1]
		peran.atur(email, frappe.db.get_value("Plant Floor", pf, "company"), pf)
	sandi = lama.get(email) or secrets.token_urlsafe(12)
	update_password(email, sandi)
	baris.append(f"{email}\t{sandi}")
frappe.db.commit()

# Created 0600 from the start: the passwords never sit in a world-readable file, not even for a moment.
with os.fdopen(os.open(sys.argv[1], os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
	os.fchmod(f.fileno(), 0o600)
	f.write("\n".join(baris) + "\n")
print("akun:", ", ".join(b.split("\t")[0] for b in baris))
