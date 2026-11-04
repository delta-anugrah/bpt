### BPT

AutoERP app for a BPT (Bengkel Pemeliharaan Tabung, the LPG 3 kg cylinder retest workshop), built for the PERTA PAS pitch.
It is a separate app on a clean AutoERP (ERPNext), or on upstream ERPNext at AutoERP's base (`83f5c03`, with Frappe
`2231252`); the setup steps for both are in `.claude/skills/setup-bench/SKILL.md`.

- **Records:** Tabung LPG (cylinder register), Retest Tabung (one per visit, RBS rules applied on save) with its
  Jejak Proses Tabung trail (the 18 stations of Panduan BPT 2025; PT Sumedang Indah's twin still draws its 14).
- **Factory and stations:** ERPNext's own Plant Floor (one per BPT) and Workstation (one per station), with a few `bpt_`
  custom fields.
- **BPT Live** (`/desk/bpt-live`): the 3D digital twin. Plant, stations, operators, station status and the daily totals
  come from the records; the cylinders moving on the conveyors are a simulation.
- **Packages:** per company, Pro (retests, cylinders, Laporan, Alokasi) or Max (also BPT Live, Asisten BPT, stations,
  downtime, stock and DOs); Pertamina has its own plan.
- **Navigation:** its own icons on the app rail: BPT (BPT Live; the Max package and Pertamina), Laporan (Dasbor
  Proses, Rekap Harian, Status Stasiun) and Alokasi (Pertamina's daily allocation per BPT).
- **Replication** (`bpt/replikasi/`, off unless site config `bpt_mode` is set): the cloud side of a cloud/on-prem
  split; design in `docs/superpowers/specs/2026-10-23-bpt-onprem-cloud-design.md`.

#### Setup

Needs MariaDB 11.8 LTS or 12.2.x, not 12.3+ (`TO_DATE` became reserved and breaks ERPNext's tax rules).
Going to a server: `docs/deploy-prep.md`. The image (`deploy/Containerfile`, built by
`.github/workflows/image.yml` on a `vX.Y.Z` tag) and the demo stack on demo-bpt.smagri.id: `deploy/droplet/README.md`.
First-time setup of a cloud or on-prem server: `make setup-cloud` / `make setup-onprem` (`make help`; from a terminal the bare command asks for what is missing; `docs/deploy-prep.md`).

```bash
bench get-app --soft-link <path to this repo>
bench --site bpt.localhost install-app bpt               # after the site's setup wizard (.claude/skills/setup-bench/SKILL.md)
bench --site bpt.localhost execute bpt.setup.seed_demo   # eight sample BPTs, one per Pertamina MOR (DATA CONTOH)
```

`python3.14 -m bpt.rbs` self-checks the RBS rules (grams; the weight rules are the client's
`gtm-os/lib/lpg/retest.py`, the rest is Panduan BPT 2025).

Working on it with Claude Code: `CLAUDE.md` and `.claude/README.md`.
