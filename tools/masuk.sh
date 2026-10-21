#!/bin/bash
# Open BPT Live in your browser as one of the demo users (the roles, bpt/peran.py). `bench browse --user` needs
# developer_mode, which this site keeps off, so this makes the session the way tools/peta_desk.mjs does.
# The new session replaces whoever that browser was logged in as; use a private window to keep both.
# Usage: tools/masuk.sh pertamina@contoh.test   (or mor3@contoh.test, pemilik@sumedang.test, Administrator, …)
set -eo pipefail  # a failed login must not open the browser as whoever is logged in now
user=${1:?usage: tools/masuk.sh <email>}
cd "$HOME/Desktop/bpt-bench/sites"
sid=$(../env/bin/python -c "
import sys, frappe
frappe.init(site='bpt.localhost', sites_path='.')
frappe.connect()
from frappe.auth import CookieManager, LoginManager
frappe.utils.set_request(path='/')
frappe.local.cookie_manager = CookieManager()  # LoginManager() needs it
frappe.local.login_manager = LoginManager()
frappe.local.login_manager.login_as(sys.argv[1])
frappe.db.commit()
print(frappe.session.sid)
" "$user" | tail -1)
open "http://bpt.localhost:8001/desk/bpt-live?sid=$sid"
