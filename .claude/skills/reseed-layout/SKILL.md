---
name: reseed-layout
description: Moves the sample data (DATA CONTOH) onto new station layouts after a release that changed setup.TATA (a pure station rename, setup.NAMA_LAMA, is a migrate patch, not a reseed), on the demo droplet or the laptop Docker stack, without losing accounts, companies, Plant Floors, Alokasi or SPK. It wipes the sample BPTs' retests, cylinders, stock, DOs and stations (deploy/droplet/hapus_contoh.py) and reseeds them (seed_panjang.py) through deploy/droplet/reseed-layout.sh. Use when BPT Live still shows a BPT's old stations after an upgrade, or when asked to reseed the sample data on the new layouts. Not for a fresh demo-day refresh (refresh-demo.sh) and never on a site with a real bengkel.
argument-hint: "[days, default 30 on the droplet, 7 locally]"
disable-model-invocation: true
---

# Move sample data to new layouts

It deletes data. Run it only when the user asked for it, and say first which stack (laptop or the demo droplet)
and how many days. The runbook is `deploy/droplet/README.md`, "Move sample data to new layouts"; the laptop path is
README.md, `make reseed`.

## Before

1. The release with the new layout is merged, and the stack runs it: laptop `make update`; the demo droplet per
   `deploy/droplet/README.md`, New version (image tag, pull, up, migrate). Test on the laptop first (CLAUDE.md
   rule: local, then the demo).
2. The site is mode tunggal and every Plant Floor is sample data. The script refuses otherwise; do not work around
   it. A real bengkel on the site means stop and ask.
3. Start before 20:00 (each BPT's data ends on the day the seed reaches it). `PAKSA=1` only when the user says so.
4. On the droplet, nothing else heavy runs (another seed, an AutoERP deploy). Ask the user before touching the
   server at all; copy the three files (`reseed-layout.sh`, `hapus_contoh.py`, `seed_panjang.py`) from the merged
   commit to `~/bpt`.

## Run

Laptop (from the repo, about 20 min for 7 days):

```bash
make reseed HAPUS_CONTOH=bpt-docker.localhost DAYS=7
```

Demo droplet (as `deploy` in `~/bpt`, unattended; the site name is `SITE` in `~/bpt/.env`):

```bash
HAPUS_CONTOH=<site> nohup setsid ./reseed-layout.sh 30 > reseed.log 2>&1 &
```

Optional dry check of the refusals first, rolled back (inside `tools`):
`cd sites && ../env/bin/python /out/hapus_contoh.py --cek` (ends `hapus_contoh --cek: lulus`).

## After

- The script exits 0 only when the wipe, the seed, `peran.sinkron`, `kamera.isi_contoh`, clear-cache,
  `setup._check_seed` and the ping all passed; it prints each count. Report the exit code and the last lines of the
  log, never "done" without them.
- The scheduler and the queue are brought back on any exit and checked; the script fails if they are not running. If
  the log says so, run
  `docker compose up -d --no-deps scheduler queue` (with the same compose arguments; `start` refuses once the
  configurator container was removed).
- Look at BPT Live for one BPT whose layout changed, as Administrator.
- A failed seed leaves some BPTs empty: run it again with `TANPA_HAPUS=1` (laptop: `make reseed
  HAPUS_CONTOH=bpt-docker.localhost TANPA_HAPUS=1`), which skips the wipe and seeds only the empty BPTs.
