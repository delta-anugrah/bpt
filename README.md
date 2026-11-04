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

#### Make commands

From this repo (`Makefile`; `tools/lokal.sh` does the work of `make up`, `down`, `update` and `dev`):

| Command | What it does |
|---|---|
| `make help` | Lists these commands. |
| `make up` | bpt the way the demo runs it, in Docker, with DATA CONTOH. The first time (no `.local/siap`) it writes `.local/.env` (generated passwords, mode 600), builds the image `bpt:local` from this repo with `deploy/Containerfile` (uncommitted changes included; `deploy/check_image.sh` checks it), starts `deploy/droplet/docker-compose.yml` as project `bpt-local`, makes the site `bpt-docker.localhost` (erpnext, the Indonesian wizard for PT Sumedang Indah, bpt, migrate, `host_name`, scheduler; the passwords go from `.local/.env` to Python, never onto a command line), runs `seed_demo` (7 days) and the demo logins (`deploy/droplet/akun_demo.py`, into `.local/akun-demo.txt`, mode 600), then waits for the stack: 30-60 minutes. Every step skips what is done, so a run that stopped continues. Afterwards it only starts the containers (about a minute), and makes the demo logins again when `.local/akun-demo.txt` is missing. Open `http://bpt-docker.localhost:8090` in Chrome, Edge or Firefox (Safari doesn't resolve `*.localhost`); its own host keeps its sign-in apart from the bench's `bpt.localhost:8001` and erp-internal's `localhost:8080`. Mode tunggal, like the demo. |
| `make down` | Stops the stack; the data stays in its Docker volumes. |
| `make update` | After `git pull`: rebuilds the image from this repo, stops the app containers (web, workers, scheduler, socketio), migrates, starts the stack. The data stays. |
| `make dev` | For coding (not Docker): the bench in `BPT_BENCH` (default `../bpt-bench`, beside this repo): starts its MariaDB container when it has a `docker-compose.yml`, stops what an earlier `bench start` of that bench left running (only its Procfile processes, judged by working folder: never a bench command running meanwhile, never another bench's; `tools/lokal.sh sisa` lists them without stopping anything), then `bench start`. Its output also goes to the bench's `logs/bench-start.log` (this run only, mode 600, without the debugger PIN), which `tools/desk_crawl.mjs` reads. Ctrl+C stops it. Without a bench it says so. |
| `make setup-cloud` / `make setup-onprem` | First-time setup of a cloud or on-prem server (`docs/deploy-prep.md`; variables in `tools/pasang_server.sh`). |

`.local/` is ignored by git and by the image build. New passwords for the three demo users: delete
`.local/akun-demo.txt` and run `make up` (Administrator keeps its password, `ADMIN_PASSWORD` in `.local/.env`). To start over: `make down`, then
`docker compose -p bpt-local --project-directory .local -f deploy/droplet/docker-compose.yml down -v` and
remove `.local/` (this deletes the stack's data).

Working on it with Claude Code: `CLAUDE.md` and `.claude/README.md`.
