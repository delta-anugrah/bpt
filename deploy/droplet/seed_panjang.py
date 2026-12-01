"""seed_demo for many days (refresh-demo.sh): the same steps, committed per site (the sample SPBE gets no records).
seed_demo commits per site too (2026-11-17), but one BPT's 30 days alone pass Frappe's 200,000-writes-per-transaction
guard (TooManyWritesError at a DO submit, 2026-10-22), which rolls that site back; this raises the guard.
Run inside `tools`: cd sites && ../env/bin/python /out/seed_panjang.py 30 [per_day]
per_day: retests a day for a BPT with `bagian` 1 (default 1450, seed_demo's); a smaller server takes fewer.
"""

import os
import sys

import frappe

frappe.init(site=os.environ["SITE"], sites_path=".")
frappe.connect()

from bpt import alokasi, setup, utils

# this script skips the before_request hook: without it MariaDB 11.8 fails the seed with error 1020 when a scheduler
# job writes meanwhile (2026-11-18)
utils.relax_snapshot_isolation()
days = int(sys.argv[1])
per_day = int(sys.argv[2]) if len(sys.argv) > 2 else 1450  # seed_demo's default
assert days > 0 and per_day > 0
# one BPT's 30 days still pass 200,000 (its DOs post a ledger row per cylinder); the guard is for runaway requests
frappe.db.MAX_WRITES_PER_TRANSACTION = 5_000_000
setup.ensure_setup()
frappe.db.commit()
for s in setup.SITUS:
	print(setup._seed_situs(s, days, per_day), flush=True)
	frappe.db.commit()
setup._pengguna_pertamina()
frappe.db.commit()
alokasi.sinkron()  # seed_demo's tail: an Alokasi row per new BPT, then the sample allocations (contoh commits)
print(alokasi.contoh(), flush=True)
