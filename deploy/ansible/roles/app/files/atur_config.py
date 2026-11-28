# Sets site_config.json keys from a JSON object on stdin (so secrets never reach a command line), writing only the
# keys whose value differs, and makes the site's encryption_key now if it has none (Frappe makes it on first use; made
# here, it is in the very first backup). Run from the bench's sites/ with env SITE. Prints `berubah: <keys>` or `sama`.
import json
import os
import sys

import frappe
from frappe.installer import update_site_config

baru = json.load(sys.stdin)
frappe.init(site=os.environ["SITE"], sites_path=".")
lama = frappe.get_site_config()
beda = sorted(k for k, v in baru.items() if lama.get(k) != v)
for k in beda:
	update_site_config(k, baru[k])
if not lama.get("encryption_key"):
	from frappe.utils.password import get_encryption_key

	get_encryption_key()  # writes it to site_config.json; never printed
	beda.append("encryption_key")
print("berubah: " + ",".join(beda) if beda else "sama")
frappe.destroy()
