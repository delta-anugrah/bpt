# Demo BPT at demo-bpt.smagri.id: Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** BPT runs temporarily at `https://demo-bpt.smagri.id` for a client demo, on the sawit droplet, without
disturbing `app.smagri.id`, `demo.smagri.id` and `demo-autograde.smagri.id`.

**Architecture:** The image is assembled by GitHub Actions from a `vX.Y.Z` tag, then pushed to `ghcr.io/delta-anugrah/bpt`.
The droplet only does `docker compose pull`. BPT has its own compose project in `/opt/bpt` (its own MariaDB, Redis,
volume and network), RAM capped at about 1 GB, and it only opens `127.0.0.1:8090`. The host nginx + certbot forward its
domain there, exactly like the three domains that already exist.

**Tech Stack:** Frappe `2231252fe8caf420e89914b2209d510d6de5aa9f`, ERPNext `83f5c0349474ed26b067097b749ee05fe4e59209`,
bpt (this repo), base images `frappe/build:v16.35.0` + `frappe/base:v16.35.0` (Python 3.14.7, Node 24.21, same
as the AutoERP image on the droplet), MariaDB `11.8.9`, Redis `6.2-alpine`, GitHub Actions, nginx + certbot, Cloudflare.

> **Changed while executing (2026-10-22):** root SSH is refused, so the stack lives in `/home/deploy/bpt`, not
> `/opt/bpt`, and Abel runs the nginx/certbot steps himself with sudo. `main` needs a PR, so the work and the tags
> are on branch `deploy/demo-smagri`. The live image is `v0.0.4` (v0.0.1 to v0.0.3 failed the checks: the checker
> matched itself, and frappe's `node_modules`, which socketio.js needs, had been deleted). After every `up -d` or
> `restart`: `docker compose rm -f configurator` (sawit's monitor alerts on Exited containers). Task 5 Steps 3-4 are
> `deploy/droplet/nginx-demo-bpt.sh`. Caps now: mariadb 400m, tools 1400m, always-on about 1.3 GB (backend 450m after the load test). Cloudflare: Proxied
> first, then certbot (ports 80/443 on the origin are only open to Cloudflare; DNS only makes HTTP-01 time out), so Task 5
> Step 1/7 are swapped. Questions 1 to 3 answered: demo on 23 Oct, the 30-day refresh (`refresh-demo.sh`) runs 23 Oct 00:05, so the 04:30 run is not scheduled, login is
> Administrator + `pertamina@`/`mor3@`/`operator@example.test` (`akun_demo.py`), the Asisten is included (key installed by Abel).

**Spec:** conversation of 2026-10-22 with Abel; server facts in `docs/deploy-prep.md` § Target server.

## Global Constraints

- The goal is a temporary demo. After the demo everything is removed (Task 7) and the server goes back to how it is now.
- The sawit app must not be touched: do not change `/opt/autoerp`, `/opt/autograde-demo`, their containers, volumes or DBs.
- On the server only read commands, except the steps in this plan. Every root step is shown to Abel first.
- Secrets (MariaDB root password, Administrator password, Anthropic key, GHCR token) never go into the repo, chat, CI logs,
  or echoed arguments. They are made on the server (`openssl rand`) into a `chmod 600` file. Abel reads them himself.
- 🚫 Do not `docker logout ghcr.io` or log in to GHCR with another account on the droplet: the AutoERP deploy depends on that login.
- 🚫 Do not write the droplet's IP into the repo (Cloudflare hides that IP). Use the SSH alias `autoerpprod`.
- The image is never assembled on the droplet. The image tag is always an exact version, never `latest`.
- Versions are pinned: the Frappe and ERPNext SHAs above, MariaDB `11.8.9` (not 12.3+), Python 3.14.
- `developer_mode` stays off. The wizard must be in Indonesian, through the console (`.claude/skills/setup-bench/SKILL.md` § 3).
- The initial BPT total `mem_limit` is about 1 GB, and may rise to 1.3 GB only if Task 6 passes. Every BPT container has
  `oom_score_adj: 500`, so if the server runs out of RAM, BPT is killed first.
- Nginx follows the sawit rules: the new block is added to `/etc/nginx/sites-available/smagri.conf` (one combined file),
  with a backup first. Certbot only with `-d demo-bpt.smagri.id`.
- Cloudflare (done by Abel): record `A demo-bpt` **DNS only** first, **Proxied** after the certificate is issued. SSL stays
  Full (strict).

## Review Focus

1. The site is chosen from the Host header: a request to the new domain must get the site `demo-bpt.smagri.id`, not a 404
   "site not found". Tested in Task 4 Step 8 and Task 5 Step 6.
2. BPT Live live updates through Cloudflare + nginx (`/socket.io`): changing a Workstation status must show in the twin
   without a refresh. Tested in Task 6 Step 3.
3. Stale or missing assets (the `assets.json` trap that hit AutoERP): Desk must open styled, with no 404 on
   `/assets/`. Tested in Task 2 Step 3 (image check) and Task 6 Step 3.
4. BPT containers hit by OOM during the seed, PDF printing or Asisten reports: checked as `OOMKilled=false` and restart 0 in Task 4
   Step 9 and Task 6 Step 4.
5. The DB user's grant to a container IP that changes after a restart ("Access denied" weeks later, sawit's trap #6):
   the site is created with `--mariadb-user-host-login-scope='%'`, tested with a restart in Task 4 Step 9.

---

### Task 1: Commit the local changes that are not in yet

The fixes for upstream ERPNext (`bpt/setup.py`, `bpt/stok.py`) are not on GitHub yet, even though the image is assembled from GitHub.

**Files:**
- Commit: `bpt/setup.py`, `bpt/stok.py`, `.gitignore`, `CLAUDE.md`, `README.md`, `.claude/`, `docs/`

- [ ] **Step 1:** Check that no secret comes along: `git diff; git status --short .claude docs` then
  `grep -rnE "sk-ant-|ghp_|gho_|password\s*=" .claude docs bpt/setup.py bpt/stok.py`. Expected: empty.
  `.claude/settings.local.json` must stay ignored (`git check-ignore .claude/settings.local.json` → the file name).
- [ ] **Step 2:** RBS self-check: `python3.14 -m bpt.rbs`. Expected: passes.
- [ ] **Step 3:** Two commits:
  - `fix: run on upstream ERPNext (brand, help menu, report roles, gudang cleanup order)` → `bpt/setup.py bpt/stok.py`
  - `docs: Claude Code setup, setup-bench, deploy prep` → `.gitignore CLAUDE.md README.md .claude docs`
- [ ] **Step 4:** `git log --format=%B origin/main..HEAD | grep -i co-authored` → empty. `git push origin main`.

### Task 2: Image recipe + CI build to GHCR

**Files:**
- Create: `deploy/Containerfile`, `deploy/check_image.sh`, `.dockerignore`, `.github/workflows/image.yml`

**Interfaces:**
- Produces: image `ghcr.io/delta-anugrah/bpt:<tag>` containing `apps/{frappe,erpnext,bpt}`, `sites/apps.txt` =
  `frappe`, `erpnext`, `bpt`, and `/home/frappe/frappe-bench/BUILD_INFO` (SHAs of frappe, erpnext, bpt). The entry point
  and bench path are the same as the official `frappe/erpnext` image, so a frappe_docker-style compose works right away.

- [ ] **Step 1: `deploy/Containerfile`**, two stages, based on `images/layered/Containerfile` in
  github.com/frappe/frappe_docker (its way of handling assets and the entrypoint is followed exactly):
  - `ARG FRAPPE_SHA`, `ARG ERPNEXT_SHA` (values in Tech Stack), `FROM frappe/build:v16.35.0 AS builder`.
  - Frappe and ERPNext are fetched by SHA (`git init` + `git fetch --depth 1 https://github.com/frappe/<app> <SHA>` +
    `git checkout -b bpt-pin FETCH_HEAD`), then `bench init --frappe-path /tmp/frappe --frappe-branch bpt-pin
    --no-procfile --no-backups --skip-redis-config-generation` and `bench get-app --branch bpt-pin /tmp/erpnext`.
    Fail if the checked-out SHA differs from the ARG.
  - bpt comes from the build context (`COPY` to `apps/bpt`), `yarn install --frozen-lockfile` in `apps/bpt` (needs
    `three@0.160.0`), `env/bin/pip install -e apps/bpt`, add `bpt` to `sites/apps.txt`,
    `bench build --app bpt --production`.
  - Write `BUILD_INFO`, delete every `.git`, bpt's `node_modules`, the yarn/npm caches, and empty `logs/*`.
  - `FROM frappe/base:v16.35.0`, `COPY --from=builder` its bench, then `apt-get install -y --no-install-recommends
    libpango-1.0-0 libpangoft2-1.0-0` (WeasyPrint, `docs/deploy-prep.md` § System packages). Go back to `USER frappe`.
- [ ] **Step 2: `.dockerignore`**: `.git`, `node_modules`, `tools/out`, `.claude`, `.remember`, `docs`, `**/__pycache__`.
- [ ] **Step 3: `deploy/check_image.sh <image>`**, exits non-zero if any check fails (example: autoerp's `build.sh`):
  - `sites/apps.txt` is exactly `frappe erpnext bpt`; `BUILD_INFO` holds the two SHAs in Tech Stack.
  - `python --version` → `3.14.*`.
  - `assets/assets.json` (the path served after the entrypoint) holds the keys `bpt_live.bundle.js`,
    `asisten.bundle.js`, `brand.bundle.js`, `blokir.bundle.js`, `bpt_theme.bundle.css`, and the files they point to exist.
  - `python -c "import weasyprint; weasyprint.HTML(string='<p>x</p>').write_pdf()"` runs (Pango is there).
  - No credentials: `grep -rqE "x-access-token:|ghp_|gho_|sk-ant-" /home/frappe/frappe-bench` → not found.
- [ ] **Step 4: `.github/workflows/image.yml`**: `on: push: tags: ["v*.*.*"]`, `permissions: contents: read,
  packages: write`, validate the tag `^v[0-9]+\.[0-9]+\.[0-9]+$` and that its commit descends from `origin/main`, build
  `linux/amd64` with `docker/build-push-action` (`load: true`, not pushed yet), run `deploy/check_image.sh`, only then
  push `ghcr.io/delta-anugrah/bpt:<tag>`. Log in with `GITHUB_TOKEN`. No SSH step to the server (manual deploy,
  so no server key is stored on GitHub).
- [ ] **Step 5:** Cheap local checks: `bash -n deploy/check_image.sh`, valid YAML
  (`python3.14 -c "import yaml,sys; yaml.safe_load(open('.github/workflows/image.yml'))"`).
- [ ] **Step 6:** Commit `ci: build the bpt image on a version tag and push it to GHCR`, push, then
  `git tag v0.0.1 && git push origin v0.0.1` (same as `bpt/__init__.py`).
- [ ] **Step 7:** Wait for CI: `gh run watch` → success. `gh api /orgs/delta-anugrah/packages/container/bpt/versions`
  holds the tag `v0.0.1`. If it fails: read the log, fix, next tag `v0.0.2` (the old tag is not moved).

### Task 3: BPT compose for the droplet

**Files:**
- Create: `deploy/droplet/docker-compose.yml`, `deploy/droplet/.env.example`, `deploy/droplet/README.md`

**Interfaces:**
- Consumes: the image from Task 2.
- Produces: services `configurator`, `backend`, `queue`, `scheduler`, `websocket`, `frontend`, `mariadb`,
  `redis-cache`, `redis-queue`, and `tools` (profile `setup`, for one-off bench commands).
  `.env`: `BPT_IMAGE`, `MARIADB_ROOT_PASSWORD`, `ADMIN_PASSWORD`, `SITE=demo-bpt.smagri.id`.

- [ ] **Step 1:** `docker-compose.yml` derived from `/opt/autoerp/docker-compose.prod.yml` (same pattern: `x-logging`
  50m×3, `restart: unless-stopped`, `configurator` writes `common_site_config.json`, the frontend uses
  `FRAPPE_SITE_NAME_HEADER: $$host`), with these differences:
  - Port only `127.0.0.1:8090:8080`. Project name `bpt` (`name: bpt`), volumes and network automatically `bpt_*`.
  - `backend`: `GUNICORN_WORKERS=1`, `GUNICORN_THREADS=4`. One `queue`: `bench worker --queue short,default,long`.
  - `mariadb: mariadb:11.8.9`, utf8mb4 arguments (`docs/deploy-prep.md` § Database) + `--innodb-buffer-pool-size=128M
    --performance-schema=OFF --max-connections=60`, healthcheck like AutoERP's, no port.
  - Initial `mem_limit` (total 1048m): mariadb 300m, backend 300m, queue 140m, scheduler 130m, websocket 110m,
    redis-cache 32m (`--maxmemory 24mb --maxmemory-policy allkeys-lru`), redis-queue 16m, frontend 20m.
    `cpus: 1.0` for backend and mariadb. `oom_score_adj: 500` on every service.
  - `tools`: same image, `profiles: [setup]`, `mem_limit: 1g`, `env_file: .env`, volume `sites`, `restart: "no"`.
- [ ] **Step 2:** `.env.example` (no secret values) + a short `README.md`: folder contents, how to `up`, how to change
  the version (`BPT_IMAGE`), how to refresh the data (Task 4 Step 6), how to remove it (Task 7).
- [ ] **Step 3:** Validate on the server without running anything (Task 4 Step 2).
- [ ] **Step 4:** Commit `feat(deploy): compose for the temporary demo on the smagri droplet`, push.

### Task 4: Install BPT on the droplet (no domain yet)

Everything as `deploy` except Step 1.

- [ ] **Step 1 (root, shown first):** `ssh autoerpprodroot 'install -d -o deploy -g deploy -m 750 /opt/bpt'`.
- [ ] **Step 2:** `scp deploy/droplet/docker-compose.yml autoerpprod:/opt/bpt/`. Create `.env` on the server without
  showing its contents: `umask 077`, `MARIADB_ROOT_PASSWORD=$(openssl rand -hex 24)`, `ADMIN_PASSWORD=$(openssl rand
  -base64 18)`, `BPT_IMAGE=ghcr.io/delta-anugrah/bpt:v0.0.1`, `SITE=demo-bpt.smagri.id`. Check: `stat -c %a .env` → `600`,
  `docker compose config -q` → no error.
- [ ] **Step 3:** `docker compose pull`. If `denied`: stop, report to Abel (the existing GHCR login has no
  access to the bpt package). Do not log in again.
- [ ] **Step 4:** `docker compose up -d mariadb redis-cache redis-queue configurator`, wait until mariadb is healthy.
- [ ] **Step 5:** Site + wizard + bpt, through `docker compose run --rm tools bash -c '…'` (secrets are read from the env inside
  the container, not written in the command):
  `bench new-site $SITE --db-root-username root --db-root-password "$MARIADB_ROOT_PASSWORD" --admin-password
  "$ADMIN_PASSWORD" --mariadb-user-host-login-scope='%' --install-app erpnext`, then the Indonesian wizard through
  `bench --site $SITE console` (snippet in `.claude/skills/setup-bench/SKILL.md` § 3, `full_name` "Admin BPT",
  `email` `admin@contoh.test`), `install-app bpt`, `migrate`, `set-config host_name https://demo-bpt.smagri.id`,
  `enable-scheduler`, and `Website Settings.disable_signup = 1`.
- [ ] **Step 6:** Base backup before the sample data (for the refresh the day before the demo): `bench --site $SITE backup`, copy the dump to
  `/opt/bpt/dasar/`. A later refresh = `restore` that dump + `migrate` + `seed_panjang.py` (`deploy/droplet/refresh-demo.sh`).
- [ ] **Step 7:** Sample data: `bench --site $SITE execute bpt.setup.seed_demo` in `tools`. Watch
  `free -m` every 5 seconds while it runs; abort if the server's free RAM drops below 300 MB.
- [ ] **Step 8:** All the `_check`s in `tools`: `bpt.peran._check`, `bpt.asisten._check`, `bpt.pengiriman._check`,
  `bpt.blokir._check`, `bpt.cetak._check`, `bpt.setup._check_seed`. Expected: all pass. Then
  `docker compose up -d` and `curl -s -H "Host: demo-bpt.smagri.id" http://127.0.0.1:8090/api/method/ping` →
  `{"message":"pong"}`.
- [ ] **Step 9:** `docker compose restart`, repeat the ping (the grant trap). `docker inspect` every `bpt-*` container:
  `OOMKilled=false`, `RestartCount=0`. Record `docker stats --no-stream` and `free -m` (idle usage).
- [ ] **Step 10 (Abel, optional):** the Asisten key, entered by himself:
  `ssh autoerpprod`, `cd /opt/bpt`, `read -rs K; export K`, `docker compose exec -T -e K backend bash -c 'bench --site
  demo-bpt.smagri.id set-config anthropic_api_key "$K"'`, `unset K`.

### Task 5: Domain, nginx, SSL

- [ ] **Step 1 (Abel):** Cloudflare: record `A`, name `demo-bpt`, value = the `HostName` of the alias `autoerpprod` in
  `~/.ssh/config`, **DNS only**. Check: `dig +short demo-bpt.smagri.id` → that IP.
- [ ] **Step 2:** Baseline before: `curl -s -o /dev/null -w "%{http_code} %{time_total}\n"` to
  `https://app.smagri.id/api/method/ping`, `https://demo.smagri.id/api/method/ping`, `https://demo-autograde.smagri.id/`.
- [ ] **Step 3 (root, shown first):** `cp -a /etc/nginx/sites-available/smagri.conf
  /root/smagri.conf.bak-20261022`, then add at the end of the file one `server` block copied from the `demo.smagri.id` block
  (without its 443 part) with `server_name demo-bpt.smagri.id`, `listen 80`, `proxy_pass http://127.0.0.1:8090` at
  `/socket.io` and `/`.
- [ ] **Step 4 (root):** `nginx -t && systemctl reload nginx`. If `nginx -t` fails: restore from the backup, stop.
- [ ] **Step 5 (root):** `certbot --nginx -d demo-bpt.smagri.id --redirect`. Check the `diff` of the file against the backup: only the new
  block (plus certbot's lines in that block) changed.
- [ ] **Step 6:** `https://demo-bpt.smagri.id/api/method/ping` → pong. Repeat the three curls of Step 2 → same status.
- [ ] **Step 7 (Abel):** Cloudflare record `demo-bpt` → **Proxied**. Repeat Step 6.

### Task 6: Heavy test while watching RAM, then set the limits

- [ ] **Step 1:** On the server, start a recorder in the background to `/opt/bpt/ram-tes.log`: every 5 seconds `date`, `free -m`,
  `docker stats --no-stream` of all containers.
- [ ] **Step 2:** A Playwright script in the scratchpad (not in the repo) logs in as Administrator to `https://demo-bpt.smagri.id`.
  The password is fetched at run time (`ssh autoerpprod 'cat /opt/bpt/.env'` parsed into the process env), never printed.
- [ ] **Step 3:** The script opens in sequence, 3 rounds, with 3 tabs at once: BPT Live (map → MOR → BPT, wait for the twin to
  render), the Retest Tabung list, one Retest Tabung + Jejak Proses, the stock report, print a Surat Jalan (PDF), and if the key
  is there one Asisten question + one report. In the middle set one Workstation to `Problem` through the API → the twin changes
  without a refresh, then put it back. Expected: every page < 5 seconds, no 404 on `/assets/`, no error dialog.
- [ ] **Step 4:** Passes if: the server's lowest free RAM is ≥ 400 MB, swap used < 200 MB, all BPT containers
  `OOMKilled=false` and restart 0, the three sawit domains keep answering in < 1 second during the test.
- [ ] **Step 5:** Set the limits: a BPT container whose peak is > 85% of its limit is raised, total at most 1.3 GB, and only if
  the server's lowest free RAM stays ≥ 400 MB + the increase. `docker compose up -d` (only BPT restarts), repeat Steps 3–4.
  If it still does not pass: stop, report to Abel (option: raise the droplet's RAM).
- [ ] **Step 6:** Give Abel the way to see the Administrator password himself: `ssh autoerpprod "grep ^ADMIN_PASSWORD
  /opt/bpt/.env"`.

### Task 7: Docs, then remove after the demo

- [ ] **Step 1:** `docs/deploy-prep.md` § Target server: what was actually installed (folder, port 8090, final limits, RAM
  test results), the refresh the day before, and the removal steps. `memory/deploy-demo-smagri.md` updated.
- [ ] **Step 2:** Run the `docs-sync` agent (and `docs-sweep`) with the list of files from Tasks 1–3; fix the findings. Commit
  `docs: the temporary demo on demo-bpt.smagri.id`, push.
- [ ] **Step 3:** Tell Abel: the sawit skill `server-droplet-prod` § nginx + TLS is now missing one block/certificate
  (the sawit repo is not touched from here).
- [ ] **Step 4 (after the demo, ask for confirmation first, this deletes data):** Abel deletes the Cloudflare record. Root: remove the
  `demo-bpt` block from `smagri.conf`, `nginx -t && systemctl reload nginx`, `certbot delete --cert-name
  demo-bpt.smagri.id`. Deploy: `cd /opt/bpt && docker compose --profile setup down -v`, root: `rm -rf /opt/bpt`.
  Check the three sawit domains still answer, `docker ps` only has the sawit containers left.

## Questions Abel must answer before Task 4

1. Demo date? The sample data is counted back 7 days from the seed day, so reseed the day before (Task 4 Step 6–7).
2. What does the presenter log in with? Administrator, or a demo user (e.g. `pertamina@contoh.test`) who needs a password.
3. Should the Asisten BPT be part of the demo? If so, the Anthropic key from which workspace (Task 4 Step 10).
