# Demo BPT di demo-bpt.smagri.id: Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** BPT jalan sementara di `https://demo-bpt.smagri.id` buat demo ke client, di droplet sawit, tanpa
mengganggu `app.smagri.id`, `demo.smagri.id` dan `demo-autograde.smagri.id`.

**Architecture:** Image dirakit GitHub Actions dari tag `vX.Y.Z` lalu di-push ke `ghcr.io/delta-anugrah/bpt`.
Droplet cuma `docker compose pull`. BPT punya compose project sendiri di `/opt/bpt` (MariaDB, Redis, volume,
network sendiri), RAM dikunci ±1 GB, cuma buka `127.0.0.1:8090`. nginx host + certbot nerusin domainnya ke situ,
sama persis kayak tiga domain yang udah ada.

**Tech Stack:** Frappe `2231252fe8caf420e89914b2209d510d6de5aa9f`, ERPNext `83f5c0349474ed26b067097b749ee05fe4e59209`,
bpt (repo ini), image dasar `frappe/build:v16.35.0` + `frappe/base:v16.35.0` (Python 3.14.7, Node 24.21, sama
dengan image AutoERP di droplet), MariaDB `11.8.9`, Redis `6.2-alpine`, GitHub Actions, nginx + certbot, Cloudflare.

> **Changed while executing (2026-10-22):** root SSH is refused, so the stack lives in `/home/deploy/bpt`, not
> `/opt/bpt`, and Abel runs the nginx/certbot steps himself with sudo. `main` needs a PR, so the work and the tags
> are on branch `deploy/demo-smagri`. The live image is `v0.0.4` (v0.0.1 to v0.0.3 failed the checks: the checker
> matched itself, and frappe's `node_modules`, which socketio.js needs, had been deleted). After every `up -d` or
> `restart`: `docker compose rm -f configurator` (sawit's monitor alerts on Exited containers). Task 5 Steps 3-4 are
> `deploy/droplet/nginx-demo-bpt.sh`. Caps now: mariadb 400m, tools 1400m, always-on ±1,3 GB (backend 450m setelah tes beban). Cloudflare: Proxied
> dulu, baru certbot (port 80/443 origin cuma terbuka buat Cloudflare; DNS only bikin HTTP-01 timeout), jadi Task 5
> Step 1/7 dibalik. Pertanyaan 1–3 terjawab: demo 23 Okt, refresh 30 hari (`refresh-demo.sh`) jalan 23 Okt 00:05, jadi run 04:30 tidak dijadwalkan, login
> Administrator + `pertamina@`/`mor3@`/`operator@example.test` (`akun_demo.py`), Asisten ikut (key dipasang Abel).

**Spec:** percakapan 2026-10-22 dengan Abel; fakta server di `docs/deploy-prep.md` § Target server.

## Global Constraints

- Tujuannya demo sementara. Habis demo semuanya dicabut (Task 7) dan server balik kayak sekarang.
- App sawit nggak boleh disentuh: jangan ubah `/opt/autoerp`, `/opt/autograde-demo`, container, volume, atau DB-nya.
- Di server cuma perintah baca, kecuali langkah di plan ini. Tiap langkah root ditunjukin dulu ke Abel.
- Rahasia (sandi root MariaDB, sandi Administrator, key Anthropic, token GHCR) nggak pernah masuk repo, chat, log CI,
  atau argumen yang di-echo. Dibikin di server (`openssl rand`) ke berkas `chmod 600`. Abel baca sendiri.
- 🚫 Jangan `docker logout ghcr.io` atau login GHCR pakai akun lain di droplet: deploy AutoERP bergantung login itu.
- 🚫 Jangan nulis IP droplet ke repo (Cloudflare nyembunyiin IP itu). Pakai alias SSH `autoerpprod`.
- Image nggak pernah dirakit di droplet. Tag image selalu versi persis, nggak pernah `latest`.
- Versi dipaku: Frappe dan ERPNext SHA di atas, MariaDB `11.8.9` (bukan 12.3+), Python 3.14.
- `developer_mode` tetap mati. Wizard wajib bahasa Indonesia lewat console (`.claude/skills/setup-bench/SKILL.md` § 3).
- Total `mem_limit` BPT awal ±1 GB, boleh naik sampai 1,3 GB cuma kalau Task 6 lolos. Semua container BPT
  `oom_score_adj: 500`, jadi kalau RAM server habis, BPT yang dimatiin duluan.
- Nginx ikut aturan sawit: blok baru ditambah di `/etc/nginx/sites-available/smagri.conf` (satu berkas gabungan),
  backup dulu. Certbot cuma `-d demo-bpt.smagri.id`.
- Cloudflare (dikerjain Abel): record `A demo-bpt` **DNS only** dulu, **Proxied** sesudah sertifikat terbit. SSL tetap
  Full (strict).

## Review Focus

1. Situs dipilih dari Host header: request ke domain baru harus dapet site `demo-bpt.smagri.id`, bukan 404
   "site not found". Diuji di Task 4 Step 8 dan Task 5 Step 6.
2. Live update BPT Live lewat Cloudflare + nginx (`/socket.io`): ganti status Workstation harus kelihatan di twin
   tanpa refresh. Diuji di Task 6 Step 3.
3. Aset basi atau hilang (jebakan `assets.json` yang pernah kena AutoERP): Desk harus kebuka bergaya, tanpa 404 di
   `/assets/`. Diuji di Task 2 Step 3 (cek image) dan Task 6 Step 3.
4. Container BPT kena OOM waktu seed, cetak PDF, atau laporan Asisten: dicek `OOMKilled=false` dan restart 0 di Task 4
   Step 9 dan Task 6 Step 4.
5. Grant user DB ke IP container yang berubah habis restart ("Access denied" berminggu-minggu kemudian, jebakan #6
   sawit): site dibikin pakai `--mariadb-user-host-login-scope='%'`, diuji pakai restart di Task 4 Step 9.

---

### Task 1: Commit perubahan lokal yang belum masuk

Fix buat ERPNext asli (`bpt/setup.py`, `bpt/stok.py`) belum ada di GitHub, padahal image dirakit dari GitHub.

**Files:**
- Commit: `bpt/setup.py`, `bpt/stok.py`, `.gitignore`, `CLAUDE.md`, `README.md`, `.claude/`, `docs/`

- [ ] **Step 1:** Cek nggak ada rahasia yang ikut: `git diff; git status --short .claude docs` lalu
  `grep -rnE "sk-ant-|ghp_|gho_|password\s*=" .claude docs bpt/setup.py bpt/stok.py`. Expected: kosong.
  `.claude/settings.local.json` harus tetap ke-ignore (`git check-ignore .claude/settings.local.json` → nama berkas).
- [ ] **Step 2:** Self-check RBS: `python3.14 -m bpt.rbs`. Expected: lolos.
- [ ] **Step 3:** Dua commit:
  - `fix: run on upstream ERPNext (brand, help menu, report roles, gudang cleanup order)` → `bpt/setup.py bpt/stok.py`
  - `docs: Claude Code setup, setup-bench, deploy prep` → `.gitignore CLAUDE.md README.md .claude docs`
- [ ] **Step 4:** `git log --format=%B origin/main..HEAD | grep -i co-authored` → kosong. `git push origin main`.

### Task 2: Resep image + CI build ke GHCR

**Files:**
- Create: `deploy/Containerfile`, `deploy/check_image.sh`, `.dockerignore`, `.github/workflows/image.yml`

**Interfaces:**
- Produces: image `ghcr.io/delta-anugrah/bpt:<tag>` yang isinya `apps/{frappe,erpnext,bpt}`, `sites/apps.txt` =
  `frappe`, `erpnext`, `bpt`, dan `/home/frappe/frappe-bench/BUILD_INFO` (SHA frappe, erpnext, bpt). Entry point
  dan path bench sama dengan image resmi `frappe/erpnext`, jadi compose ala frappe_docker langsung jalan.

- [ ] **Step 1: `deploy/Containerfile`**, dua stage, berdasarkan `images/layered/Containerfile` di
  github.com/frappe/frappe_docker (cara aset dan entrypoint-nya diikutin persis):
  - `ARG FRAPPE_SHA`, `ARG ERPNEXT_SHA` (nilai di Tech Stack), `FROM frappe/build:v16.35.0 AS builder`.
  - Frappe dan ERPNext di-fetch per SHA (`git init` + `git fetch --depth 1 https://github.com/frappe/<app> <SHA>` +
    `git checkout -b bpt-pin FETCH_HEAD`), lalu `bench init --frappe-path /tmp/frappe --frappe-branch bpt-pin
    --no-procfile --no-backups --skip-redis-config-generation` dan `bench get-app --branch bpt-pin /tmp/erpnext`.
    Gagal kalau SHA hasil checkout beda dari ARG.
  - bpt dari build context (`COPY` ke `apps/bpt`), `yarn install --frozen-lockfile` di `apps/bpt` (butuh
    `three@0.160.0`), `env/bin/pip install -e apps/bpt`, tambah `bpt` ke `sites/apps.txt`,
    `bench build --app bpt --production`.
  - Tulis `BUILD_INFO`, hapus semua `.git`, `node_modules` bpt, cache yarn/npm, kosongin `logs/*`.
  - `FROM frappe/base:v16.35.0`, `COPY --from=builder` bench-nya, lalu `apt-get install -y --no-install-recommends
    libpango-1.0-0 libpangoft2-1.0-0` (WeasyPrint, `docs/deploy-prep.md` § System packages). Kembali ke `USER frappe`.
- [ ] **Step 2: `.dockerignore`**: `.git`, `node_modules`, `tools/out`, `.claude`, `.remember`, `docs`, `**/__pycache__`.
- [ ] **Step 3: `deploy/check_image.sh <image>`**, keluar non-zero kalau salah satu gagal (contoh: `build.sh` autoerp):
  - `sites/apps.txt` persis `frappe erpnext bpt`; `BUILD_INFO` memuat dua SHA di Tech Stack.
  - `python --version` → `3.14.*`.
  - `assets/assets.json` (path yang dilayani setelah entrypoint) memuat kunci `bpt_live.bundle.js`,
    `asisten.bundle.js`, `brand.bundle.js`, `blokir.bundle.js`, `bpt_theme.bundle.css`, dan berkas yang dirujuk ada.
  - `python -c "import weasyprint; weasyprint.HTML(string='<p>x</p>').write_pdf()"` jalan (Pango ada).
  - Nggak ada kredensial: `grep -rqE "x-access-token:|ghp_|gho_|sk-ant-" /home/frappe/frappe-bench` → nggak ketemu.
- [ ] **Step 4: `.github/workflows/image.yml`**: `on: push: tags: ["v*.*.*"]`, `permissions: contents: read,
  packages: write`, validasi tag `^v[0-9]+\.[0-9]+\.[0-9]+$` dan commit-nya turunan `origin/main`, build
  `linux/amd64` dengan `docker/build-push-action` (`load: true`, belum push), jalanin `deploy/check_image.sh`, baru
  push `ghcr.io/delta-anugrah/bpt:<tag>`. Login pakai `GITHUB_TOKEN`. Nggak ada langkah SSH ke server (deploy manual,
  jadi nggak ada kunci server yang disimpan di GitHub).
- [ ] **Step 5:** Cek lokal yang murah: `bash -n deploy/check_image.sh`, YAML valid
  (`python3.14 -c "import yaml,sys; yaml.safe_load(open('.github/workflows/image.yml'))"`).
- [ ] **Step 6:** Commit `ci: build the bpt image on a version tag and push it to GHCR`, push, lalu
  `git tag v0.0.1 && git push origin v0.0.1` (sama dengan `bpt/__init__.py`).
- [ ] **Step 7:** Tunggu CI: `gh run watch` → sukses. `gh api /orgs/delta-anugrah/packages/container/bpt/versions`
  memuat tag `v0.0.1`. Kalau gagal: baca log, fix, tag berikutnya `v0.0.2` (tag lama nggak dipindah).

### Task 3: Compose BPT buat droplet

**Files:**
- Create: `deploy/droplet/docker-compose.yml`, `deploy/droplet/.env.example`, `deploy/droplet/README.md`

**Interfaces:**
- Consumes: image Task 2.
- Produces: service `configurator`, `backend`, `queue`, `scheduler`, `websocket`, `frontend`, `mariadb`,
  `redis-cache`, `redis-queue`, dan `tools` (profile `setup`, buat perintah bench sekali jalan).
  `.env`: `BPT_IMAGE`, `MARIADB_ROOT_PASSWORD`, `ADMIN_PASSWORD`, `SITE=demo-bpt.smagri.id`.

- [ ] **Step 1:** `docker-compose.yml` turunan `/opt/autoerp/docker-compose.prod.yml` (pola yang sama: `x-logging`
  50m×3, `restart: unless-stopped`, `configurator` nulis `common_site_config.json`, frontend pakai
  `FRAPPE_SITE_NAME_HEADER: $$host`), bedanya:
  - Port cuma `127.0.0.1:8090:8080`. Nama project `bpt` (`name: bpt`), volume dan network otomatis `bpt_*`.
  - `backend`: `GUNICORN_WORKERS=1`, `GUNICORN_THREADS=4`. Satu `queue`: `bench worker --queue short,default,long`.
  - `mariadb: mariadb:11.8.9`, argumen utf8mb4 (`docs/deploy-prep.md` § Database) + `--innodb-buffer-pool-size=128M
    --performance-schema=OFF --max-connections=60`, healthcheck kayak AutoERP, tanpa port.
  - `mem_limit` awal (total 1048m): mariadb 300m, backend 300m, queue 140m, scheduler 130m, websocket 110m,
    redis-cache 32m (`--maxmemory 24mb --maxmemory-policy allkeys-lru`), redis-queue 16m, frontend 20m.
    `cpus: 1.0` buat backend dan mariadb. `oom_score_adj: 500` di semua service.
  - `tools`: image sama, `profiles: [setup]`, `mem_limit: 1g`, `env_file: .env`, volume `sites`, `restart: "no"`.
- [ ] **Step 2:** `.env.example` (tanpa nilai rahasia) + `README.md` singkat: isi folder, cara `up`, cara ganti
  versi (`BPT_IMAGE`), cara refresh data (Task 4 Step 6), cara cabut (Task 7).
- [ ] **Step 3:** Validasi di server tanpa ngejalanin apa-apa (Task 4 Step 2).
- [ ] **Step 4:** Commit `feat(deploy): compose for the temporary demo on the smagri droplet`, push.

### Task 4: Pasang BPT di droplet (belum ada domain)

Semua sebagai `deploy` kecuali Step 1.

- [ ] **Step 1 (root, ditunjukin dulu):** `ssh autoerpprodroot 'install -d -o deploy -g deploy -m 750 /opt/bpt'`.
- [ ] **Step 2:** `scp deploy/droplet/docker-compose.yml autoerpprod:/opt/bpt/`. Bikin `.env` di server tanpa
  nampilin isinya: `umask 077`, `MARIADB_ROOT_PASSWORD=$(openssl rand -hex 24)`, `ADMIN_PASSWORD=$(openssl rand
  -base64 18)`, `BPT_IMAGE=ghcr.io/delta-anugrah/bpt:v0.0.1`, `SITE=demo-bpt.smagri.id`. Cek: `stat -c %a .env` → `600`,
  `docker compose config -q` → tanpa error.
- [ ] **Step 3:** `docker compose pull`. Kalau `denied`: berhenti, lapor ke Abel (login GHCR yang ada nggak punya
  akses ke paket bpt). Jangan login ulang.
- [ ] **Step 4:** `docker compose up -d mariadb redis-cache redis-queue configurator`, tunggu mariadb healthy.
- [ ] **Step 5:** Site + wizard + bpt, lewat `docker compose run --rm tools bash -c '…'` (rahasia dibaca dari env di
  dalam container, nggak ditulis di perintah):
  `bench new-site $SITE --db-root-username root --db-root-password "$MARIADB_ROOT_PASSWORD" --admin-password
  "$ADMIN_PASSWORD" --mariadb-user-host-login-scope='%' --install-app erpnext`, lalu wizard Indonesia lewat
  `bench --site $SITE console` (snippet `.claude/skills/setup-bench/SKILL.md` § 3, `full_name` "Admin BPT",
  `email` `admin@contoh.test`), `install-app bpt`, `migrate`, `set-config host_name https://demo-bpt.smagri.id`,
  `enable-scheduler`, dan `Website Settings.disable_signup = 1`.
- [ ] **Step 6:** Backup dasar sebelum data contoh (buat refresh H-1 demo): `bench --site $SITE backup`, salin dump ke
  `/opt/bpt/dasar/`. Refresh nanti = `restore` dump itu + `migrate` + `seed_panjang.py` (`deploy/droplet/refresh-demo.sh`).
- [ ] **Step 7:** Data contoh: `bench --site $SITE execute bpt.setup.seed_demo` di `tools`. Pantau
  `free -m` tiap 5 detik selama jalan; batal kalau sisa RAM server < 300 MB.
- [ ] **Step 8:** Semua `_check` di `tools`: `bpt.peran._check`, `bpt.asisten._check`, `bpt.pengiriman._check`,
  `bpt.blokir._check`, `bpt.cetak._check`, `bpt.setup._check_seed`. Expected: semua lolos. Lalu
  `docker compose up -d` dan `curl -s -H "Host: demo-bpt.smagri.id" http://127.0.0.1:8090/api/method/ping` →
  `{"message":"pong"}`.
- [ ] **Step 9:** `docker compose restart`, ulang ping (jebakan grant). `docker inspect` semua container `bpt-*`:
  `OOMKilled=false`, `RestartCount=0`. Catat `docker stats --no-stream` dan `free -m` (pemakaian diam).
- [ ] **Step 10 (Abel, opsional):** key Asisten, dimasukin sendiri:
  `ssh autoerpprod`, `cd /opt/bpt`, `read -rs K; export K`, `docker compose exec -T -e K backend bash -c 'bench --site
  demo-bpt.smagri.id set-config anthropic_api_key "$K"'`, `unset K`.

### Task 5: Domain, nginx, SSL

- [ ] **Step 1 (Abel):** Cloudflare: record `A`, nama `demo-bpt`, isi = `HostName` alias `autoerpprod` di
  `~/.ssh/config`, **DNS only**. Cek: `dig +short demo-bpt.smagri.id` → IP itu.
- [ ] **Step 2:** Patokan sebelum: `curl -s -o /dev/null -w "%{http_code} %{time_total}\n"` ke
  `https://app.smagri.id/api/method/ping`, `https://demo.smagri.id/api/method/ping`, `https://demo-autograde.smagri.id/`.
- [ ] **Step 3 (root, ditunjukin dulu):** `cp -a /etc/nginx/sites-available/smagri.conf
  /root/smagri.conf.bak-20261022`, lalu tambah di akhir berkas satu blok `server` salinan blok `demo.smagri.id`
  (443-nya belum ada) dengan `server_name demo-bpt.smagri.id`, `listen 80`, `proxy_pass http://127.0.0.1:8090` di
  `/socket.io` dan `/`.
- [ ] **Step 4 (root):** `nginx -t && systemctl reload nginx`. Kalau `nginx -t` gagal: kembaliin dari backup, stop.
- [ ] **Step 5 (root):** `certbot --nginx -d demo-bpt.smagri.id --redirect`. Cek `diff` berkas vs backup: cuma blok
  baru (plus baris certbot di blok itu) yang berubah.
- [ ] **Step 6:** `https://demo-bpt.smagri.id/api/method/ping` → pong. Ulang tiga curl Step 2 → status sama.
- [ ] **Step 7 (Abel):** Cloudflare record `demo-bpt` → **Proxied**. Ulang Step 6.

### Task 6: Tes berat sambil mantau RAM, lalu atur limit

- [ ] **Step 1:** Di server, perekam jalan di background ke `/opt/bpt/ram-tes.log`: tiap 5 detik `date`, `free -m`,
  `docker stats --no-stream` semua container.
- [ ] **Step 2:** Skrip Playwright di scratchpad (bukan di repo) login Administrator ke `https://demo-bpt.smagri.id`.
  Sandi diambil saat jalan (`ssh autoerpprod 'cat /opt/bpt/.env'` diparse ke env proses), nggak pernah dicetak.
- [ ] **Step 3:** Skrip buka berurutan, 3 putaran, dengan 3 tab barengan: BPT Live (peta → MOR → BPT, tunggu twin
  render), daftar Retest Tabung, satu Retest Tabung + Jejak Proses, laporan stok, cetak Surat Jalan (PDF), dan kalau key
  ada satu pertanyaan + satu laporan Asisten. Di tengahnya set satu Workstation ke `Problem` lewat API → twin berubah
  tanpa refresh, lalu balikin. Expected: tiap halaman < 5 detik, nggak ada 404 `/assets/`, nggak ada dialog error.
- [ ] **Step 4:** Lulus kalau: sisa RAM server terendah ≥ 400 MB, swap kepake < 200 MB, semua container BPT
  `OOMKilled=false` dan restart 0, tiga domain sawit tetap jawab < 1 detik selama tes.
- [ ] **Step 5:** Atur limit: container BPT yang puncaknya > 85% limit dinaikin, total maksimal 1,3 GB, dan cuma kalau
  sisa RAM server terendah ≥ 400 MB + kenaikannya. `docker compose up -d` (cuma BPT yang restart), ulang Step 3–4.
  Kalau tetap nggak lulus: stop, lapor ke Abel (opsi: naikin RAM droplet).
- [ ] **Step 6:** Kasih Abel cara lihat sandi Administrator sendiri: `ssh autoerpprod "grep ^ADMIN_PASSWORD
  /opt/bpt/.env"`.

### Task 7: Docs, lalu cabut habis demo

- [ ] **Step 1:** `docs/deploy-prep.md` § Target server: yang beneran kepasang (folder, port 8090, limit final, hasil
  tes RAM), refresh data H-1, dan langkah cabut. `memory/deploy-demo-smagri.md` diperbarui.
- [ ] **Step 2:** Jalanin agen `docs-sync` (dan `docs-sweep`) dengan daftar berkas Task 1–3; betulin temuannya. Commit
  `docs: the temporary demo on demo-bpt.smagri.id`, push.
- [ ] **Step 3:** Kabarin Abel: skill sawit `server-droplet-prod` § nginx + TLS sekarang kurang satu blok/sertifikat
  (repo sawit nggak disentuh dari sini).
- [ ] **Step 4 (setelah demo, minta konfirmasi dulu, ini hapus data):** Abel hapus record Cloudflare. Root: hapus blok
  `demo-bpt` dari `smagri.conf`, `nginx -t && systemctl reload nginx`, `certbot delete --cert-name
  demo-bpt.smagri.id`. Deploy: `cd /opt/bpt && docker compose --profile setup down -v`, root: `rm -rf /opt/bpt`.
  Cek tiga domain sawit tetap jawab, `docker ps` cuma sisa container sawit.

## Pertanyaan yang perlu dijawab Abel sebelum Task 4

1. Tanggal demo? Data contoh dihitung mundur 7 hari dari hari seed, jadi seed ulang H-1 (Task 4 Step 6–7).
2. Presenter login pakai apa? Administrator, atau user demo (mis. `pertamina@contoh.test`) yang perlu dikasih sandi.
3. Asisten BPT mau ikut didemoin? Kalau iya, key Anthropic dari workspace mana (Task 4 Step 10).
