"""seed_demo for many days (refresh-demo.sh): the same steps, committed per site (the sample SPBE gets no records).
seed_demo commits once at the end, and 30 days of the sample BPTs (34 and an SPBE since 2026-11-17) pass Frappe's
200,000-writes-per-transaction guard (TooManyWritesError at a DO submit, 2026-10-22), which rolls everything back.
Run inside `tools`: cd sites && ../env/bin/python /out/seed_panjang.py 30
"""

import os
import sys

import frappe

frappe.init(site=os.environ["SITE"], sites_path=".")
frappe.connect()

from bpt import alokasi, setup  # noqa: E402

days = int(sys.argv[1])
# one BPT's 30 days still pass 200,000 (its DOs post a ledger row per cylinder); the guard is for runaway requests
frappe.db.MAX_WRITES_PER_TRANSACTION = 5_000_000
setup.ensure_setup()
frappe.db.commit()
for s in setup.SITUS:
	print(setup._seed_situs(s, days, 1450), flush=True)  # seed_demo's default per_day
	frappe.db.commit()
setup._pengguna_pertamina()
frappe.db.commit()
alokasi.sinkron()  # seed_demo's tail: an Alokasi row per new BPT, then the sample allocations (contoh commits)
print(alokasi.contoh(), flush=True)
