### BPT

AutoERP app for a BPT (Bengkel Pemeliharaan Tabung, the LPG 3 kg cylinder retest workshop), built for the PERTA PAS pitch.
It is a separate app on a clean AutoERP (ERPNext), or on upstream ERPNext at AutoERP's base (`83f5c03`, with Frappe
`2231252`); the setup steps for both are in `.claude/skills/setup-bench/SKILL.md`.

- **Records:** Tabung LPG (cylinder register), Retest Tabung (one per visit, RBS rules applied on save) with its
  Jejak Proses Tabung trail (19 stations by default: Panduan BPT 2025's 18 plus a seal tape station; PT Sumedang
  Indah has its own 18, in its own order; PT CIAYUMAJAKUNING GAS its own 22).
- **Factory and stations:** ERPNext's own Plant Floor (one per BPT) and Workstation (one per station), with a few `bpt_`
  custom fields.
- **BPT Live** (`/desk/bpt-live`): the 3D digital twin. Plant, stations, operators, station status and the daily totals
  come from the records; the cylinders moving on the conveyors are a simulation.
- **Packages:** per company, Pro (retests, cylinders, Laporan, Alokasi) or Max (also BPT Live, Asisten PERTA PAS, stations,
  downtime, stock and DOs); Pertamina has its own plan.
- **Navigation:** its own icons on the app rail: BPT (BPT Live; the Max package and Pertamina), SPBE (SPBE Live, a simulated 3D twin of an
  SPBE's filling floor behind a map of Indonesia; an SPBE's owner and operator, and Pertamina; its menu also holds the gate camera, truck visits, SPA/LO, the SPBE master data and a daily scale recap from sample figures), Laporan (Dasbor Proses, Rekap Harian, Status
  Stasiun) and Alokasi (Pertamina's daily allocation per BPT and each BPT's Surat Perintah Kerja, the signed SPK PDF),
  plus Kunjungan Truk (page `data-kendaraan`: SPBE Gate visits and vehicles per SPBE, live; Pertamina and Pertamina MOR),
  and Kejadian Gate (vehicles that passed the gate with or without the process)
  and Wajah Gagal (photos of failed face scans, 30 days; off for every role until a System Manager allows it).
- **Replication** (`bpt/replikasi/`, off unless site config `bpt_mode` is set): the cloud side of a cloud/on-prem
  split; design in `docs/superpowers/specs/2026-10-23-bpt-onprem-cloud-design.md`.

#### Setup

Needs MariaDB 11.8 LTS or 12.2.x, not 12.3+ (`TO_DATE` became reserved and breaks ERPNext's tax rules).
Going to a server: `docs/deploy-prep.md`. The image (`deploy/Containerfile`, built by
`.github/workflows/image.yml` on a `vX.Y.Z` tag) and the demo stack on demo-bpt.smagri.id: `deploy/droplet/README.md`.
A dedicated bptauto cloud server is built by the Ansible playbook (`deploy/ansible/README.md`), after which you run
`make setup-cloud`. First-time setup of a cloud or on-prem server: `make setup-cloud` / `make setup-onprem` (`make help`; from a terminal the bare command asks for what is missing; `docs/deploy-prep.md`).

```bash
bench get-app --soft-link <path to this repo>
bench --site bpt.localhost install-app bpt               # after the site's setup wizard (.claude/skills/setup-bench/SKILL.md)
bench --site bpt.localhost execute bpt.setup.seed_demo   # 121 sample BPTs (four per Pertamina MOR, MOR 3 also every registered BPT with a location) and two SPBEs, Chunur and Ujung Berung (DATA CONTOH)
```

`python3.14 -m bpt.rbs` self-checks the RBS rules (grams; the weight rules are the client's
`gtm-os/lib/lpg/retest.py`, the rest is Panduan BPT 2025).

#### Make commands

From this repo (`Makefile`; `tools/lokal.sh` does the work of `make setup`, `up`, `akun`, `api-key`, `api-keys`, `down`, `update`, `reseed` and `dev`):

| Command | What it does |
|---|---|
| `make help` | Lists these commands. |
| `make setup` | The first time after a clone: bpt the way the demo runs it, in Docker, with DATA CONTOH. It asks first (in a terminal; `tools/tanya.sh`): the setup wizard **automatic** or **by hand in the browser**, the company's name and abbreviation (filled in with PT Sumedang Indah / SMD: Enter keeps them, Backspace changes them, as in erp-internal; PT Sumedang Indah must keep SMD, another name becomes an extra company without a BPT and may not take a sample BPT's code), then the accounts, one per role (Administrator always; Pertamina Pusat, Pertamina MOR with its MOR, Pemilik BPT and Operator BPT of PT Sumedang Indah, all ticked by default), each an e-mail (Enter takes the `@example.test` suggestion) and a typed password (at least 8 characters), or one password for every demo account. Then it writes `.local/.env` (generated passwords, mode 600), builds the image `bpt:local` from this repo with `deploy/Containerfile` (uncommitted changes included; `deploy/check_image.sh` checks it), starts `deploy/droplet/docker-compose.yml` plus the local-only `tools/compose.lokal.yml` (a relay so live updates work) as project `bpt-local`, makes the site `bpt-docker.localhost` (erpnext; Administrator gets its typed password and `ADMIN_PASSWORD` leaves `.local/.env`), the wizard (automatic: Indonesian, the company typed above, from Python; by hand: it turns Indonesian on, starts the stack, prints the values to type and waits until the wizard is done, says to keep the browser closed until "Siap" (the web stops while bpt and DATA CONTOH go in), then refuses to go on unless the site is in Indonesian with the company typed above), bpt, migrate, `host_name`, scheduler, `seed_demo` (7 days), the accounts (`tools/akun_lokal.py`; the passwords reach the container as an environment variable, never a command line or a file), then waits for the stack: 30-60 minutes. Every step skips what is done, so a run that stopped continues (the wizard answer and the company typed are kept in `.local/wizard`; the passwords are asked again until the accounts are made). Mode tunggal, like the demo. |
| `make up` | Starts the stack again (about a minute). Without `make setup` first (no `.local/siap`) it says so and stops. Open `http://bpt-docker.localhost:8090` in Chrome, Edge or Firefox (Safari doesn't resolve `*.localhost`); its own host keeps its sign-in apart from the bench's `bpt.localhost:8001` and erp-internal's `localhost:8080`. Sign in as Administrator or an account typed in `make setup`. |
| `make akun` | The account questions again on a set-up stack: new accounts or new passwords. |
| `make api-key` | The terminal fallback of Desk's Developer > Kunci API. Sets or replaces the Asisten PERTA PAS's Anthropic key (`anthropic_api_key` in the site config), pasted at a hidden prompt. Used within a minute, no restart. Use a key scoped to a Workspace, not the Organization. It asks which key from the list in `tools/lokal.sh` (`KUNCI_API`; also the camera's second reader: `bpt_kamera_kunci`, a separate Anthropic key, `bpt_openrouter_kunci`, an OpenRouter key (only when Setelan Kamera's model is a `vendor/model`), `bpt_telegram_token` from @BotFather and `bpt_telegram_grup`, see `.claude/rules/kamera.md`); `NAME=<key>` skips that question. A new key needs a row there (and code that reads it). The list also holds `gemini_api_key`, the Asisten's voice (Gemini Live): from aistudio.google.com, Get API key, on a paid tier (the free tier may use conversations to train Google's models). Without it the voice button answers "Asisten sedang tidak tersedia."; each user picks the voice in the panel's mic modal (`bpt_gemini_suara` is the site default). And `bpt_github_rilis_token` (cloud only): a fine-grained GitHub token, Contents: Read, on `delta-anugrah/perta-pas-rilis` only (`rilis.REPO`; site config `bpt_rilis_repo` overrides it, `.claude/rules/replikasi.md` Site PC updates), which the Bengkel page's Ambil rilis uses. |
| `make api-keys` | Lists those keys: set (with its last 4 characters) or empty. About a second while the stack is up, about 10 s after `make down`. |
| `make down` | Stops the stack; the data stays in its Docker volumes. |
| `make update` | After `git pull`: rebuilds the image from this repo, stops the app containers (web, workers, scheduler, socketio), migrates, starts the stack. The data stays. Needs `make setup` first. |
| `make reseed` | After a `make update` that changed station layouts (`setup.TATA`): wipes the sample BPTs' records and stations and seeds `DAYS` days (default 7, about 20 minutes) on the new layouts, with the demo droplet's `deploy/droplet/reseed-layout.sh`. Accounts, companies, Plant Floors, Alokasi and SPK stay. It deletes data, so it asks for `HAPUS_CONTOH=bpt-docker.localhost` (`make reseed HAPUS_CONTOH=bpt-docker.localhost`); refused in another mode or with a BPT that is not sample data. After a seed that failed part way, `TANPA_HAPUS=1` continues it without wiping. Detail: `deploy/droplet/README.md`, Move sample data to new layouts. |
| `make dev` | For coding (not Docker): the bench in `BPT_BENCH` (default `../bpt-bench`, beside this repo): starts its MariaDB container when it has a `docker-compose.yml`, stops what an earlier `bench start` of that bench left running (only its Procfile processes, judged by working folder: never a bench command running meanwhile, never another bench's; `tools/lokal.sh sisa` lists them without stopping anything), then `bench start`. When the checkout the bench serves has a new commit since the last one it migrated, it also migrates `bpt.localhost` once `bench start` answers (in the background, log `logs/bpt-migrate.log`, last commit in `logs/bpt-migrate-terakhir`; reload the browser when it says so). Its output also goes to the bench's `logs/bench-start.log` (this run only, mode 600, without the debugger PIN), which `tools/desk_crawl.mjs` reads. Ctrl+C stops it. Without a bench it says so. |
| `make setup-cloud` / `make setup-onprem` | First-time setup of a cloud or on-prem server (`docs/deploy-prep.md`; variables in `tools/pasang_server.sh`). |

`.local/` is ignored by git and by the image build. A stack set up by the old first `make up` (before 2026-11-05)
keeps its random logins in `.local/akun-demo.txt`; `make akun` gives it typed passwords. To start over: `make down`, then
`docker compose -p bpt-local --project-directory .local -f deploy/droplet/docker-compose.yml -f tools/compose.lokal.yml down -v` and
remove `.local/` (this deletes the stack's data), then `make setup`.

Working on it with Claude Code: `CLAUDE.md` and `.claude/README.md`.
