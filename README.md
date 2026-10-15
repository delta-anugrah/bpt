### BPT

AutoERP app for a BPT (Bengkel Pemeliharaan Tabung, the LPG 3 kg cylinder retest workshop), built for the PERTA PAS pitch.
It is a separate app on a clean AutoERP (ERPNext) and has nothing to do with the Palm Mill work.

- **Records:** Tabung LPG (cylinder register), Retest Tabung (one per visit, RBS rules applied on save) with its
  Jejak Proses Tabung trail (stations 1–14).
- **Factory and stations:** ERPNext's own Plant Floor (one per BPT) and Workstation (one per station), with a few `bpt_`
  custom fields.
- **BPT Live** (`/desk/bpt-live`): the 3D digital twin. Plant, stations, operators, station status and the daily totals
  come from the records; the cylinders moving on the conveyors are a simulation.
- **Navigation:** its own "BPT" icon on the app rail.

#### Setup

```bash
bench get-app --soft-link ~/Desktop/bpt
bench --site bpt.localhost install-app bpt
bench --site bpt.localhost execute bpt.setup.seed_demo   # sample BPT "PT Sumedang Indah" (DATA CONTOH)
```

`python -m bpt.rbs` self-checks the RBS rules (grams; same rule engine as the client's `gtm-os/lib/lpg/retest.py`).
