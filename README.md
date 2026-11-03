### BPT

AutoERP app for a BPT (Bengkel Pemeliharaan Tabung, the LPG 3 kg cylinder retest workshop), built for the PERTA PAS pitch.
It is a separate app on a clean AutoERP (ERPNext), or on upstream ERPNext at AutoERP's base (`83f5c03`, with Frappe
`2231252`); the setup steps for both are in `.claude/skills/setup-bench/SKILL.md`.

- **Records:** Tabung LPG (cylinder register), Retest Tabung (one per visit, RBS rules applied on save) with its
  Jejak Proses Tabung trail (19 stations by default: Panduan BPT 2025's 18 plus a seal tape station; PT Sumedang
  Indah has its own 18, in its own order; PT Ciayumajakuning Gas its own 22).
- **Factory and stations:** ERPNext's own Plant Floor (one per BPT) and Workstation (one per station), with a few `bpt_`
  custom fields.
- **BPT Live** (`/desk/bpt-live`): the 3D digital twin. Plant, stations, operators, station status and the daily totals
  come from the records; the cylinders moving on the conveyors are a simulation.
- **Navigation:** its own "BPT" icon on the app rail, and an "SPBE" icon for an SPBE's (LPG filling plant's) owner and
  operator, whose records come later.

#### Setup

Needs MariaDB 11.8 LTS or 12.2.x, not 12.3+ (`TO_DATE` became reserved and breaks ERPNext's tax rules).
Going to a server: `docs/deploy-prep.md`. The image (`deploy/Containerfile`, built by
`.github/workflows/image.yml` on a `vX.Y.Z` tag) and the demo stack on demo-bpt.smagri.id: `deploy/droplet/README.md`.

```bash
bench get-app --soft-link <path to this repo>
bench --site bpt.localhost install-app bpt               # after the site's setup wizard (.claude/skills/setup-bench/SKILL.md)
bench --site bpt.localhost execute bpt.setup.seed_demo   # nine sample BPTs (one per Pertamina MOR, a second in MOR 3) and one SPBE (DATA CONTOH)
```

`python3.14 -m bpt.rbs` self-checks the RBS rules (grams; the weight rules are the client's
`gtm-os/lib/lpg/retest.py`, the rest is Panduan BPT 2025).

Working on it with Claude Code: `CLAUDE.md` and `.claude/README.md`.
