# The temporary demo on the smagri droplet

`https://demo-bpt.smagri.id`, for a client demo, on the droplet that runs AutoERP (`app.` and `demo.smagri.id`) and
the autograde demo. Those must keep running: nothing here touches `/opt/autoerp`, `/opt/autograde-demo` or their
containers. Server facts: `docs/deploy-prep.md`, Target server. A dedicated bptauto cloud server is not set up by hand
like this: `deploy/ansible/README.md`. The demo is moving to its own 2 GB droplet built with that playbook
(`inventories/bptauto-demo`, `docs/TODO.md`); this page describes the one on the shared droplet until DNS moves. The plan:
`docs/superpowers/plans/2026-10-22-demo-bpt-smagri.md`.

| File | What |
|---|---|
| `docker-compose.yml` | `/home/deploy/bpt/docker-compose.yml`: bpt's own stack on `127.0.0.1:8090` (`BPT_PORT` in `.env`; a second stack on the same host, such as the trial cloud beside the demo, sets `BPT_PORT=8091` and `COMPOSE_PROJECT_NAME=bpt-cloud` in its own folder's `.env`, so its containers, volumes and network are its own; its helpers then need the port too: `HULU=http://127.0.0.1:8091` for `nginx-bpt.sh` (only for the second stack's own vhost: the script's `SITUS` stays demo-bpt.smagri.id, so 8091 there would point the demo at the second stack), `PORT=8091` for `reseed-layout.sh`; `refresh-demo.sh` and `nginx-demo-bpt.sh` are the demo's only), capped at about 1.9 GB (always-on; backend 450m after the load test, mariadb 600m since 2026-11-18, queue 500m since 2026-11-20). On a laptop `make setup` / `make up` run the same file plus `tools/compose.lokal.yml` (local only, never on the droplet) as project `bpt-local` with a locally built image (README.md, Make commands). |
| `nginx-bpt.sh` | Run with sudo: bpt's whole nginx part (the replication gate and the hardened demo-bpt vhost) in one managed region of `smagri.conf` plus `/etc/nginx/bpt/`; every change tested, restored on failure. Gerbang replikasi (P4), below. |
| `nginx_bpt.py` | The `smagri.conf` editor `nginx-bpt.sh` calls: replaces only bpt's blocks and proves sawit's bytes are unchanged (`python3 nginx_bpt.py periksa`). |
| `uji/` | Local test only: the `smagri.conf` fixture and `nginx_docker.sh`, the `nginx -t` stand-in for `nginx-bpt.sh`'s dry run. |
| `nginx-demo-bpt.sh` | The first demo-bpt block (2026-10-22). Run it once on a first install only, before certbot (Install, HTTPS: `nginx-bpt.sh pasang` refuses without the Let's Encrypt certificate it creates); after certbot every change is `nginx-bpt.sh pasang` (or its other subcommands). |
| `seed_panjang.py` | seed_demo's steps for many days (30): seed_demo commits per site too, but one BPT's 30 days alone pass Frappe's 200,000-write guard, so this raises it; called by `refresh-demo.sh` and `reseed-layout.sh`. An optional second argument sets the retests a day of a full-size BPT (default 1450); both scripts pass `PER_HARI` from the environment (a 2 GB droplet: `PER_HARI=500`, Demo on 2 GB below). |
| `refresh-demo.sh`, `akun_demo.py`, `atur-sandi.sh` | Fresh sample data and demo logins for the demo day, and chosen passwords for those logins (below). |
| `reseed-layout.sh`, `hapus_contoh.py` | Sample data moved onto new station layouts, keeping accounts, Alokasi and SPK (Move sample data to new layouts, below); also `make reseed` on a laptop. |
| `.env.example` | The shape of `/home/deploy/bpt/.env` (chmod 600, created on the droplet, never in git). |

The image comes from `.github/workflows/image.yml` (tag `vX.Y.Z` → `ghcr.io/delta-anugrah/bpt:vX.Y.Z`). The droplet
pulls it with its GHCR login, account `supportusahaai` (AutoERP's deploys depend on it; never `docker logout ghcr.io`).
That account needs read access to the `delta-anugrah/bpt` repo, or the pull is denied.

⚠️ Sawit's monitor (`/opt/monitor/resource-check.sh`) alerts Discord on any Exited container except
`autoerp-configurator`. `configurator` runs once and exits 0, so on smagri, after every `docker compose up -d` or `restart`:
`docker compose rm -f configurator`.

## Install (as `deploy`, in `/home/deploy/bpt`)

In `deploy`'s home, so no root is needed (root SSH is refused): `mkdir -m 750 ~/bpt`.

```bash
umask 077
printf 'BPT_IMAGE=ghcr.io/delta-anugrah/bpt:v0.0.6\nSITE=demo-bpt.smagri.id\nMARIADB_ROOT_PASSWORD=%s\nADMIN_PASSWORD=%s\n' \
  "$(openssl rand -hex 24)" "$(openssl rand -hex 12)" > .env
docker compose pull && docker compose up -d mariadb redis-cache redis-queue configurator && docker compose rm -f configurator
docker compose run --rm tools bash -c 'bench new-site "$SITE" --db-root-username root \
  --db-root-password "$MARIADB_ROOT_PASSWORD" --admin-password "$ADMIN_PASSWORD" \
  --mariadb-user-host-login-scope="%" --install-app erpnext'
```

`--mariadb-user-host-login-scope="%"`: without it the site's DB user is granted to the container's IP, which changes
on restart, and the site dies with "Access denied" later (sawit's trap #6).

Then, in the same `tools` container: the Indonesian wizard from `bench --site "$SITE" console`
(`.claude/skills/setup-bench/SKILL.md`, section 3), `install-app bpt`, `migrate`,
`set-config host_name https://demo-bpt.smagri.id`, `enable-scheduler`, Website Settings `disable_signup` 1, a base
backup copied to `/home/deploy/bpt/dasar/`, `execute bpt.setup.seed_demo`, and every `_check` (CLAUDE.md, Commands). Last,
`docker compose up -d && docker compose rm -f configurator`. `seed_demo` (7 days) takes about 20 min; its process
peaks near 370 MB and mariadb near its 400m cap (300m then, 600m since 2026-11-18). Don't run it during an AutoERP deploy.

HTTPS (Abel, with sudo): Cloudflare record `A demo-bpt` **Proxied** first (the origin's 80/443 are closed to the
internet, only Cloudflare reaches them, so HTTP-01 on a DNS only record times out), then `sudo bash ~/bpt/nginx-demo-bpt.sh` and
`sudo certbot --nginx -d demo-bpt.smagri.id --redirect` (that domain only). `nginx-demo-bpt.sh` runs this once, on a
first install; every later nginx change is `nginx-bpt.sh` (Gerbang replikasi (P4), below), which needs that
certificate.

The Administrator password: the `Administrator` line of `/home/deploy/bpt/akun-demo.txt` once `refresh-demo.sh` or
`atur-sandi.sh` has run (until then `grep ^ADMIN_PASSWORD .env`), read by the person who needs it, never pasted.
The API keys: Desk, Developer > Kunci API (System Manager, asks for the password again). Fallback, typed by its owner: `read -rs K; export K; docker compose exec -T -e K backend bash -c
'bench --site demo-bpt.smagri.id set-config anthropic_api_key "$K"'; unset K`. The voice key (optional) the same way
with `gemini_api_key` (Google AI Studio, paid tier); without it the voice button says the Asisten is not available, typed chat works.
The camera's second reader (optional, `.claude/rules/kamera.md`): `bpt_kamera_kunci` (and `bpt_openrouter_kunci` for an OpenRouter model), `bpt_telegram_token` and
`bpt_telegram_grup` the same way (or Desk, Developer > Kunci API; the group id on Setelan Kamera), then once `docker compose exec backend bench --site demo-bpt.smagri.id execute
bpt.baca_manual.pasang_webhook`. Off without them; `kamera.isi_contoh`'s samples are never held, so the demo is unchanged.
From v0.0.40 the group id, model, deadline, thresholds and caps are also on the Setelan Kamera form (Developer icon,
System Manager), with Tes kirim ke grup and Pasang webhook buttons; from v0.0.41 the bot token and the Claude and OpenRouter keys
are on Developer > Kunci API (or `set-config`); the webhook secret is made by `baca_manual`, never typed. From v0.0.43
Developer > Kamera > Uji Model runs up to 10 panoramas through the ticked models: real calls, each one costs (an
OpenRouter model spends its credit), and a big test holds the stack's one worker for minutes, delaying the camera's
jobs: run it off the line's busy hours. From v0.0.46 each model card shows a price tag (Mahal, Sedang, Murah) and the
page an estimated cost before Baca (a guide, `uji_model.PERKIRAAN`); the queue container's cap is 500m (`BPT_MEM_QUEUE`; at
140m the test's job was killed), so copy the repo's `docker-compose.yml` to the server with this version.
It needs the scheduler (every minute): while a read is held, job `jaga` holds the one worker up to ~55 s a minute for
the 10 s reminders, so with Retest Demo on as well add a second worker on `default` or the photo reaches the group late.

## Refresh the sample data (the morning of the demo)

`seed_demo` counts back from the day it runs, so "today" is empty the day after a seed. `./refresh-demo.sh 30`
(as `deploy`, in `~/bpt`) removes bpt's web containers, restores the base backup in `dasar/` and migrates it to the image's version, seeds 30 days (falls back
to 7 if that fails), recreates the demo logins (`akun_demo.py`: `pertamina@`, `mor3@` and `operator@example.test`,
passwords in `akun-demo.txt`, chmod 600, with Administrator's: one already in that file is kept, a missing one is
random) and brings bpt back up. 30 days (≈310,000 retests, with eight BPTs; Ciayu adds ~12 %, Abel's 25 small ones and Ujung Berung more) took 85 min, 7 days about 20 min. A 2 GB droplet runs `PER_HARI=500 ./refresh-demo.sh 30` (Demo on 2 GB, below);
the same variable works for `reseed-layout.sh` and `make reseed`. A RAM guard stops the seed
below 300 MB available; `ram-refresh.log` keeps the samples. Unattended, e.g. at 04:30:
`nohup setsid bash -c 'sleep $(( $(date -d "tomorrow 04:30" +%s) - $(date +%s) )); ./refresh-demo.sh 30 > refresh.log 2>&1' &`.
Logins: `cat ~/bpt/akun-demo.txt`, read by the presenter on the server, never pasted. Chosen passwords instead of
random ones: `./atur-sandi.sh` (after a refresh has finished) asks each login's with a hidden prompt (at least 8
characters; empty keeps the current one), writes them to `akun-demo.txt` and applies them at once; every later refresh
keeps them. On the demo built with `deploy/ansible` (`/opt/bpt`, 2026-12-02) everything runs through `sudo` (`deploy`
is not in the docker group) and `.env` has no `ADMIN_PASSWORD`: run `ssh -t <host> sudo /opt/bpt/atur-sandi.sh` once,
Administrator's password included, and `akun_demo.py` stops with that hint until it has run; the script hands
`akun-demo.txt` to the folder's owner, since the tools container reads it as `deploy`. Never set `bpt_demo_sandi` here
(site or common config): it gives the seeded users one shared password on every migrate, and this refresh migrates.

Since v0.0.27 there are 33 sample BPTs (4 per MOR, MOR 3 five, `setup.SITUS`; 34 and an SPBE since the 2026-11-17 merge, MOR 3 six; 121 and an SPBE since 2026-12-09, a second SPBE (UJBS) since v0.0.115, the 87 registered ones small, `bagian` 0.10-0.20): a full refresh took about 2.5 h for 34 and should take about 5 h for 121 (estimated, not measured). Each BPT's data
ends on the day the seed reaches it, so the script refuses to start from 15:00 to midnight (`PAKSA=1` overrides): start it
in the morning, or at 01:00 (unattended, as above with `01:00`).

### Add new sample BPTs without a refresh (the demo stays up)

`_seed_situs` skips a BPT that already has retests, so after a release that adds entries to `SITUS`, run only the
seed (no restore, no container stopped; copy the new `seed_panjang.py` first):
`docker compose run --rm -T -v "$PWD:/out" tools bash -c 'cd sites && ../env/bin/python /out/seed_panjang.py 30'` (add `500` after `30` on a 2 GB droplet: the
retests a day of a full-size BPT, default 1450), then `docker compose run --rm tools bash -c 'bench --site "$SITE" clear-cache'`. The 24 BPTs of v0.0.19 (`bagian`
0.20-0.30) take about an hour. Watch `free -m` meanwhile (the refresh's RAM guard is not around it).

### Move sample data to new layouts (accounts, Alokasi and SPK stay)

`seed_demo` keeps a BPT's stations once it has some, so a release that changes a BPT's layout (`setup.TATA`) shows
the old stations until the sample data is laid out again. `refresh-demo.sh` would do it, but it restores the base
backup of 2026-11-08 and so loses every account, SPK record and setting made since. Instead, after the migrate of
that release (New version, below), as `deploy` in `~/bpt` with the new `reseed-layout.sh`, `hapus_contoh.py` and
`seed_panjang.py` copied there:

```bash
HAPUS_CONTOH=<the SITE of .env> nohup setsid ./reseed-layout.sh 30 > reseed.log 2>&1 &
```

- `hapus_contoh.py` deletes, in one transaction, every Retest Tabung (with its trail and its camera photos, File rows
  and files), Tabung LPG, Downtime Entry, the sample companies' DOs (Tabung Dikirim, Packed Item, items), Stock
  Entries, Stock Ledger Entries, Bins and Repost Item Valuations, and the sample BPTs' Workstations (their working
  hours and User Permissions); it resets `Plant Floor.bpt_operator_keliling` to the layout's and switches Retest Demo
  and SPBE Demo off. It says each count. Users, companies, Plant Floors, Alokasi, SPK and the SPBE gate data stay.
- Refused (exit 2, nothing deleted) without `HAPUS_CONTOH` equal to the site name, in any mode but tunggal, or while
  any Plant Floor is not sample data (`bpt_data_contoh` 0: a real bengkel). Also refused from 20:00 like the refresh
  (`PAKSA=1` overrides). `cd sites && ../env/bin/python /out/hapus_contoh.py --cek` in `tools` replays the refusals,
  rolled back.
- The scheduler and the queue are stopped while it runs and brought back on any exit with `docker compose up -d
  --no-deps scheduler queue` (not `start`, which refuses once `configurator` was removed and left them Exited for 8
  hours, 2026-11-18); on smagri (`/opt/monitor`) any `configurator` container is removed, elsewhere it is kept, and the
  script fails (non-zero) unless both run. A
  scheduler job writing beside the seed made MariaDB 11.8 fail it with error 1020 (2026-11-18). The web stays up;
  each BPT's BPT Live is empty until the seed reaches it.
- Before the seed it restarts `mariadb` and waits until it is healthy (the web loses the database for a few
  seconds): a MariaDB that had run a while sat near its 400 MB cap and was killed by the seed's bulk inserts, twice on
  the laptop from 320 MB, while a freshly started one (180 MB) peaked at 320 MB and passed (2026-11-18).
- Then `seed_panjang.py` (30 days took about 2.5 h for 34 BPTs; the 87 registered BPTs added 2026-12-09 hold about
  as many retests again, so expect about twice that), with the refresh's RAM guard (`ram-reseed.log`),
  then `peran.sinkron`, `kamera.isi_contoh`, clear-cache, `setup._check_seed` (its exit code counts, no pipe) and a
  ping. Exit 0 only when every step passed; read `reseed.log`. After a failed seed only `peran.sinkron` and
  clear-cache run: the camera's 5 retests on a BPT not seeded yet would make the rerun skip it.
- A seed that failed part way (on the laptop, 2026-11-18, MariaDB restarted at its 400 MB cap mid-seed and the BPT in
  flight was rolled back) keeps the BPTs it finished: run it again with `TANPA_HAPUS=1` (same `HAPUS_CONTOH`), which
  skips the wipe and seeds only the BPTs still empty.

### Retest Demo: live retests during the demo

Administrator, Developer icon (sidebar Sistem before v0.0.40), section Demo, **Retest Demo** (`bpt/retest_demo.py`; Mesin Demo before v0.0.33, renamed
by migrate, its settings kept): tick Aktif, Simpan. With **Semua BPT
contoh** ticked (the default) 204 retests a minute go round robin over every sample BPT (34 BPTs: 6 each; 121 since
2026-12-09: 1-2 each, the total stays 204; about 5 KB of database per
retest, so ~60 MB an hour, gone at the next refresh); untick it to pick one sample BPT and its Retest per menit (default
20). They are sent one by one, spread over each minute (Semua with 121 BPTs: each BPT +1 about every 35 s; one BPT at 20: +1 about
every 3 s). Within a minute BPT Live counts up without a reload (a map copy follows its template BPT, so it counts up too). This needs the scheduler to tick every minute:
`scheduler_tick_interval` 60, which the configurator sets (`docker-compose.yml`); Frappe's default of 4 minutes ran the
demo once every 2 to 4 minutes (2026-11-10). On a stack set up before v0.0.25:
`docker compose run --rm tools bench set-config -gp scheduler_tick_interval 60 && docker compose restart scheduler`. Untick Aktif and Simpan after the demo; it
also switches itself off after Nyala selama (30, 60, 120 or 180 menit, default 60, or Custom 10-720 menit) or at each BPT's daily retest cap (`bpt_retest_batas_harian`, default 4,000; `retest.batas_harian`). While on it holds the
stack's one worker about 56 s a minute, so other background jobs wait under a minute (the camera's `jaga` too: see above). Nothing is opened to the internet and no PC account
is needed: the scheduler job stores the retests through the retest core inside the site (`bpt/retest.py`). The retests (`id_mesin`
`mesin-demo:TIRUAN-…`, a kept stored key) stay until the next refresh, which restores the base backup.

Station 12 camera (v0.0.31, Abel 2026-11-16): the droplet has no camera, so store the sample camera reads (7 OK and 3 NG since v0.0.69; 7 OK and 5 NG, two unreadable, since v0.0.84; every NG unreadable since v0.0.86)
once, and again after every refresh: `docker compose run --rm tools bash -c 'bench --site "$SITE" execute
bpt.kamera.isi_contoh'` (PT BUDI GAS UTAMA; a rerun answers `sudah`, or `diperbarui` and rewrites a sample whose stored read text is older; since v0.0.73 it also moves every retest off the old 2026-11-16 photos and deletes them, so a refresh that restores them is cleaned by the same command). BPT Live then shows the camera card there, and
every Retest Demo retest borrows one of those photos and reads (`kamera.pinjam_foto`), so each sample BPT gets the card
while the switch runs. The old reads (`contoh-1..5`, and p03, p06 and p09 since v0.0.86) keep their retests but get a current photo; the card
and Retest Demo take the newest.

### SPBE Demo: live gate data during the demo

Administrator, Developer icon (sidebar Sistem before v0.0.40), section Demo, **SPBE Demo** (`bpt/spbe_demo.py`): tick Aktif, pick **Lokasi SPBE** (PT Chunur:
its gate row is made and linked when missing, code and MOR follow the site, so Chunur's owner and operator see the data too;
left empty, a test SPBE code and its MOR, linked to no site), Simpan. The first minute fills 10 hours of history on Data Kendaraan (invented companies, vehicles,
documents, a driver's name per visit, overrides); then every minute one truck leaves and another comes in, shown without a reload.
It switches itself off after Nyala selama. Each minute is one short step of the scheduler (under a second). The rows stay
until the next refresh. It fills the gate data of the DocType "SPBE" (Data Kendaraan), not an SPBE Plant Floor.

## New version

First, in the PR the release comes from, set `__version__` in `bpt/__init__.py` to `X.Y.Z`: it is the version
/login and Desk's user menus show (`bpt/versi.py`), `.github/workflows/image.yml` refuses a tag that differs, and
`deploy/check_image.sh` checks the image holds it. After the merge, tag `vX.Y.Z`, wait for the image, set `BPT_IMAGE` in `.env`, `docker compose pull && docker compose up -d && docker compose rm -f configurator`, then
`docker compose run --rm tools bash -c 'bench --site "$SITE" migrate'`. Only bpt's containers restart.

Then restart the web server and check that Desk links the new bundle. On v0.0.37 (2026-11-18) the fresh `backend`
kept the previous release's bundle list in memory after `up -d` and `clear-cache`: /desk linked
`bpt_live.bundle.5UHMIMZN.js`, a file the image no longer has, which Cloudflare still served from its cache, so
BPT Live showed the old twin with no error. A restart of `backend` fixed it (v0.0.36 had not hit it; why the new
container read the old list is not proven). The two hashes below must match; if not, restart `backend` again:

```bash
docker compose restart backend && docker compose restart frontend   # frontend after: it looks up backend once
docker compose exec -T backend grep -o 'bpt_live.bundle.js": *"[^"]*' sites/assets/assets.json
```

and the bundle Desk links, with a signed-in `sid` cookie (yours from the browser, or a temporary session made in
`bench console`, deleted afterwards): `curl -s -b "sid=<sid>" https://<domain>/desk/bpt-live | grep -o
'bpt_live\.bundle\.[A-Z0-9]*\.js'`. Then open BPT Live with Cmd+Shift+R.

When the
release changed a BPT's station layout, move the sample data next (Move sample data to new layouts, above).

Last, remove old local bpt images on the droplet, keeping the newest three (each is about 3.6 GB; 14 old ones filled the disk to 89 %,
2026-11-18, despite the weekly prune in `docs/deploy-prep.md`; why it did not catch them is not checked yet). Only `ghcr.io/delta-anugrah/bpt` tags, never another image, never `docker system prune` (the droplet
also runs AutoERP and the autograde demo). List them newest first, keep the running one (`BPT_IMAGE`) and the two
before it, and remove the rest by tag:

```bash
docker image ls ghcr.io/delta-anugrah/bpt --format '{{.CreatedAt}}  {{.Repository}}:{{.Tag}}  {{.Size}}' | sort -r
docker image rm ghcr.io/delta-anugrah/bpt:v0.0.NN   # one per old tag; Docker refuses one a container still uses
df -h /
```

GHCR keeps only the newest five package versions (one per tag) too: `image.yml`'s last step removes older ones
after each push (Abel 2026-11-30: 37 private tags of ~3.6 GB had piled up and storage is billed). A rollback below
those five needs that tag rebuilt: pushing the tag again starts nothing and a workflow run can only be re-run for
30 days, so build it from a checkout of the tag with `deploy/Containerfile` (`--platform linux/amd64`) and
`docker push` it by hand. The step needs the repository's Admin role on the package (GHCR, package bpt, Manage
Actions access); without it the step fails without failing the release, and old versions are removed by hand
(`gh api -X DELETE /orgs/delta-anugrah/packages/container/bpt/versions/<id>`, a token with `delete:packages`).

Going to v0.0.33 or later from an older version: the migrate renames Mesin Demo to Retest Demo and role Mesin BPT to
PC BPT (patches `retest_demo`, `peran_pc_bpt`, `jenis_pc_bpt`), and the site config keys and nginx header changed
(`docs/deploy-prep.md`, upgrade note 2026-11-17). Where the gate is installed, re-render and install the utama,
replikasi and (when installed) perangkat nginx blocks together (`nginx-bpt.sh`, below): an old block only empties the
old `X-BPT-Gerbang-Mesin` header.

## Demo on 2 GB (VM test 2026-12-02)

A 1 vCPU / 2 GB droplet ($12) carries the demo, tested in a Multipass VM of that size built with `deploy/ansible`:
`BPT_MEM_MARIADB=400m`, `BPT_MEM_QUEUE=300m`, `BPT_MEM_BACKEND=450m` (350m was full: backend peaked at 349 MB), a 2 GB
swapfile, and 30 days of sample data at `PER_HARI=500` (about a third of 1450).

- The seed of 34 BPTs took 29 minutes. The database ended at 1.3 GB, the RAM still free never went below 806 MB, and
  swap was not used. Not yet measured with the 87 registered BPTs added 2026-12-09 (121 in all, their `bagian` sum
  13.1 against the 34's 14.3): expect about twice the seed time and a database of about 2.5 GB.
- Load: Retest Demo on one BPT (20 a minute) plus 3 Pertamina users looping through Desk, the map, a twin, Dasbor
  Proses and Rekap Harian.
  - Result: 30,720 requests, no 5xx, no OOM kill.
  - Response times averaged 0.04-0.16 s. The RAM still free never went below 661 MB, and swap peaked at 25 MB.
  - The first calls after a restart took up to 35 s, but only because 3 users and Retest Demo hit the cold server at
    once on the single vCPU. One user alone after a full reboot (containers down, OS page cache dropped): Desk 2.9 s,
    Dasbor Proses 1.1 s, Status Stasiun 1.9 s, the rest under 0.3 s. No warm-up is needed.
- Retest Demo with Semua BPT contoh (34 BPTs) plus the same 3 users for 10 minutes:
  - 24,275 requests, no 5xx, no OOM kill; averages 0.03-0.11 s, slowest 2.1 s.
  - 1,746 retests, about 175 a minute rather than 204: the single vCPU falls slightly behind.
  - The RAM still free never went below 733 MB; swap peaked at 339 MB.
- BPT Live, 3 Pertamina tabs (the map twice, SMD's twin) for 5 minutes with Semua BPT contoh on: about 1,000 live
  updates per tab, no frame over 1 s, no console error. The server's CPU stayed about 70 % idle, RAM still free
  828-921 MB, no swap.
- A hard power-off brought every container back by itself (`restart: unless-stopped`), ping 200 within seconds.
- `docker compose start` after `stop` works only while the exited `configurator` container exists: the others wait for
  it (`service_completed_successfully`), and once it was removed `start` answers "missing dependency configurator" and
  leaves them Exited. The Ansible-built servers keep it (bpt-pantau ignores it); only smagri removes it, for sawit's
  monitor (`refresh-demo.sh` and `reseed-layout.sh` check `/opt/monitor`). `docker compose up -d` works either way.
- The frontend's nginx looks up backend and websocket once, at its start. After restarting backend or websocket on
  their own, restart frontend too, or it may answer 502 with the old address (seen in the VM after
  `stop`/`start mariadb backend`). Servers built with `deploy/ansible` restart a stuck frontend by themselves within
  about 2 minutes (`bpt-frontend-pulih`, `deploy/ansible/README.md`, Frontend guard); the old smagri stack had none.

## Rebuild the demo (its recovery plan)

Since 2026-12-02 the demo runs on its own 2 GB droplet built with `deploy/ansible` (inventory
`deploy/ansible/inventories/bptauto-demo`, out of git: keep a copy beside the vault password). Its data is sample
data, so a lost or broken demo is **rebuilt, not restored**: the monthly restore test is off there
(`cadangan_uji_pulih: false`; it needs 700 MB free, the demo has about 650), and the local restic backup only serves
a quick rollback after a bad upgrade. Done once on 2026-12-02 in about 1.5 hours:

1. A droplet: SGP1, Ubuntu 24.04, `s-1vcpu-2gb`, SSH key `bptauto-deploy` only. Check its IP from the office WiFi
   first (Moratel cannot reach some DigitalOcean blocks, `docs/TODO.md`).
2. The inventory's `ansible_host`, the `device-demo-bpt` DNS record (DNS only) and the Cloudflare token's IP filter
   all get the new IP.
3. From `deploy/ansible`: `ansible-playbook -i inventories/bptauto-demo/hosts.yml -e ansible_user=root site.yml
   --tags dasar` (a fresh droplet has only root), then as `deploy`
   `ansible-playbook -i inventories/bptauto-demo/hosts.yml site.yml -K --ask-vault-pass` (about 25 min; the vault's
   password is `[BPT Demo] Ansible vault password`, the sudo one `[BPT Demo] sudo deploy password`).
4. On the server everything goes through `sudo` (`deploy` is not in the docker group), in `/opt/bpt`: copy
   `refresh-demo.sh`, `seed_panjang.py`, `akun_demo.py` and `atur-sandi.sh` from this folder (owner `deploy`),
   `install -d -o deploy -g deploy -m 0750 dasar`, then the base backup of the empty site:
   `docker compose run --rm -T -v $PWD/dasar:/dasar tools bash -c 'bench --site demo-bpt.smagri.id backup && cp "$(ls -1t sites/demo-bpt.smagri.id/private/backups/*-database.sql.gz | head -1)" /dasar/'`.
5. `sudo bash -c 'PER_HARI=500 nohup setsid ./refresh-demo.sh 30 > refresh.log 2>&1 < /dev/null &'` (53 min for 34
   BPTs, roughly twice that for 121 (not measured); before 15:00, after midnight, or `PAKSA=1`). On a fresh droplet its demo-logins step prints "Sandi Administrator belum ada…"
   and the script carries on and brings bpt up; then `ssh -t <host> sudo /opt/bpt/atur-sandi.sh` sets the four logins,
   Administrator's included.
6. `sudo docker compose exec -T backend bench --site demo-bpt.smagri.id execute bpt.kamera.isi_contoh`, then the same
   with `bpt.setup._check_seed` (exit 0).
7. Cloudflare: `demo-bpt` **Proxied** to the new IP; Authenticated Origin Pulls (Global) and SSL/TLS Full (strict)
   stay on for `smagri.id`. Then the API keys in Desk, Developer > Sistem > Kunci API.

## Server size (100 users at once)

The compose file's sizes fit the shared droplet: one gunicorn worker (one Python process, so one core however many
threads), MariaDB on one core with a 128 MB buffer pool. A bigger server raises them in the compose `.env`, no file edit:

```sh
BPT_GUNICORN_WORKERS=3     # one per core given to the backend
BPT_CPU_BACKEND=3.0
BPT_MEM_BACKEND=1200m      # 3 workers held 320 MB in the load test; a PDF adds up to ~300 MB
BPT_CPU_MARIADB=2.0
BPT_INNODB_BUFFER=1G       # Jejak Proses Tabung alone is ~600 MB at 150k retests
BPT_MEM_MARIADB=1600m      # buffer pool plus ~500 MB
BPT_MEM_QUEUE=500m         # the default; Uji Model's job was killed out of memory at 140m (2026-11-20)
```

On a server built with `deploy/ansible/`, put the same keys in `app_env` in `vars.yml` (`deploy/ansible/README.md`)
instead of editing `.env` by hand.

Then `docker compose up -d` (recreates backend and mariadb). Unset, every value stays as above. Load test 2026-11-19
(`tools/uji_beban.mjs`, 100 users, local stack, 146k retests; `.claude/rules/tools.md`; never run it against this
droplet): v0.0.38 at the default sizes 6.7 requests/s, every screen's median ~13 s; v0.0.39 at the same sizes 61
requests/s, medians 20-45 ms, p95 under 1 s. The values above are headroom for more users, PDFs and the Asisten.

## Planned, not done yet (Abel 2026-10-30)

Done 2026-11-09: the User form's "Peran BPT" section on the first tab (role, Perusahaan/BPT or MOR, Kata Sandi and its confirmation; no
welcome e-mail by default; `bpt/pengguna.py`, mode tunggal; the cloud too since 2026-12-16, with a temporary password and no owner roles).

1. One Administrator and developer password for this demo and the AutoERP demo (`demo.smagri.id`), easier to remember.
   One leak then opens both; it stays out of git. This demo's half is `atur-sandi.sh` (above).
2. One table of every default and seeded user (email, password), kept beside `akun-demo.txt` (chmod 600) or in a
   password manager, never in git. Today `akun-demo.txt` holds only Administrator and the three `@example.test` users;
   the seed's `@contoh.test`, `@sumedang.test` and `@mebidangro.test` users are missing.

The demo stack is mode tunggal: do not run `make setup-cloud` / `make setup-onprem` on it. On a real Docker server they
run with `BENCH_CMD="docker compose -f deploy/droplet/docker-compose.yml exec backend bench"` (paths inside the container; run it from the repo root, the folder the `-f` path is relative to;
`docs/deploy-prep.md`).

## Gerbang replikasi (P4)

The replication gate (spec §6.2 layers 1-3): nginx on its own port `8443` for `sinkron-bpt.smagri.id`, TLS 1.3 with a
client certificate from our private CA (CRL on), an allowlist of the on-prem laptop's public IP, exactly the six
`bpt.replikasi.sumber` endpoints (each with its one HTTP method and body limit, 2m except `spk`'s 12m for one SPK PDF;
a `cmd` or `sid` query field 404), and the gate secret
sent upstream; the app's layer 0 refuses the rest nginx cannot see (a `cmd` or `sid` in the body). The same run
hardens the demo-bpt vhost (real client IP from Cloudflare only, replication endpoint paths (`bpt.replikasi.sumber.*` only: Desk's own `replikasi.akun`/`akun_pemilik` stay reachable, 2026-12-02) and device paths, the retired `bpt.mesin.kirim`, and `cmd` queries
naming them 404, `Authorization` 403). `nginx-bpt.sh` writes both into
one managed region (`# >>> bpt` ... `# <<< bpt`) at the end of `smagri.conf`, replacing certbot's two demo-bpt blocks
the first time (the certificate paths stay), and the include files into `/etc/nginx/bpt/`. Every other byte of
`smagri.conf`, sawit's, stays identical: `nginx_bpt.py` proves it on every write. A line in sawit's part (outside the region)
that is exactly a marker, `# <<< bpt` or the full opening line `# >>> bpt (dikelola ...)`, makes `nginx_bpt.py` refuse
every run (unbalanced markers; fails closed): remove or rename that line first. Each run validates every input first,
refuses if `nginx -t` already fails, keeps a backup folder `/root/bpt-nginx.bak-<time>.<x>` (smagri.conf and the
previous `/etc/nginx/bpt`), tests again and reloads (never restarts); any failure puts both back and prints
`GAGAL: ... dikembalikan`. Inputs are copied once into a root-only folder and only those copies are checked and
installed. Don't run it while a certbot run (`certbot renew`, `certbot --nginx`, the systemd timer's run) or a sawit edit
of `smagri.conf` is in progress: they write the same file (check `systemctl status certbot.timer` / ask sawit first).
Placeholders below: `<IP-LAPTOP>` the laptop's public IPv4 (`curl -4 -s
https://www.cloudflare.com/cdn-cgi/trace | grep ^ip=`), `<IP-DROPLET>` the droplet's address, `<ssh-droplet>` the SSH
alias that logs in as `deploy`. None of them, the secret or a key ever goes into git or a chat.

Before step 1 (on the laptop, repo root): the CA folder (once, Task 7: `tools/ca_replikasi.sh init ~/bpt-ca`, `server
~/bpt-ca sinkron-bpt.smagri.id`, `klien ~/bpt-ca laptop-abel`), the gate secret kept beside it (the cloud's
`bpt_replikasi_gerbang` needs the same value when it turns sumber), and the code bundle (the scripts, the templates and
the two files `render.py` reads its endpoint list from, in the repo's layout):

```bash
[ -f ~/bpt-ca/gerbang ] || (umask 077; openssl rand -hex 24 > ~/bpt-ca/gerbang)
git -c tar.umask=0022 archive --format=tar.gz -o /tmp/bpt-nginx.tgz HEAD deploy/droplet/nginx-bpt.sh \
  deploy/droplet/nginx_bpt.py deploy/nginx bpt/replikasi/sumber.py tools/gerbang_dev.py
shasum -a 256 /tmp/bpt-nginx.tgz
scp /tmp/bpt-nginx.tgz <ssh-droplet>:bpt/ && rm /tmp/bpt-nginx.tgz
```

Note the printed sha256 and give it to Abel together with the file.

On the droplet (Abel), root unpacks it into a root-owned folder, so root never runs code `deploy` could change
(`nginx-bpt.sh` refuses to run as root from a bundle that is not root's or is group/other writable). The same steps
update it later. First check the tarball against the sha256 from the laptop (compare by eye, or
`echo '<sha256>  /home/deploy/bpt/bpt-nginx.tgz' | sha256sum -c`: it must print `OK`); a mismatch means stop and ask:

```bash
sha256sum ~/bpt/bpt-nginx.tgz
sudo install -d -o root -g root -m 0755 /opt/bpt-nginx
sudo tar -xzf ~/bpt/bpt-nginx.tgz -C /opt/bpt-nginx --no-same-owner --no-same-permissions && rm ~/bpt/bpt-nginx.tgz
```

Undo (after the rollback below, when nothing uses it any more): `sudo mv /opt/bpt-nginx /root/bpt-nginx.lama`.

### 1. Firewall: port 8443 from the laptop only

Which firewall guards the droplet (ufw, a DigitalOcean Cloud Firewall, or both) is Task 1's fact
(`docs/deploy-prep.md`, Target server); open the port in each one that is active, and nowhere else.

ufw (on the droplet; check `sudo ufw status verbose` says `Status: active` first):

```bash
sudo ufw allow proto tcp from <IP-LAPTOP> to any port 8443 comment 'bpt replikasi'
```

Undo: `sudo ufw status numbered`, then `sudo ufw delete <number of the 8443 rule>`.

DigitalOcean Cloud Firewall (console, Networking > Firewalls > the droplet's firewall > Inbound Rules > New rule: Custom,
TCP, port `8443`, Sources `<IP-LAPTOP>/32`; nothing else), or with `doctl`:

```bash
doctl compute firewall add-rules <FIREWALL-ID> --inbound-rules "protocol:tcp,ports:8443,address:<IP-LAPTOP>/32"
```

Undo: delete that rule in the console, or the same command with `remove-rules`.

### 2. DNS: the name `sinkron-bpt.smagri.id`

Abel decides. Recommended: **no public record**, a line in the laptop's `/etc/hosts`. A Cloudflare record for this name
can only be DNS only (grey cloud: Cloudflare's proxy would end TLS and the client certificate would never reach nginx),
and a DNS only record publishes the droplet's IP, which today only Cloudflare knows. The certificate name is the same
either way.

```bash
echo '<IP-DROPLET> sinkron-bpt.smagri.id' | sudo tee -a /etc/hosts
```

Undo: `sudo sed -i '' '/ sinkron-bpt\.smagri\.id$/d' /etc/hosts`. A copy running in Docker on the laptop does not read
the Mac's `/etc/hosts`: give its containers `extra_hosts: ["sinkron-bpt.smagri.id:<IP-DROPLET>"]`.

Alternative: Cloudflare record `A sinkron-bpt` → `<IP-DROPLET>`, **DNS only**. Undo: delete the record.

### 3. Install the gate

On the laptop, the upload folder (the `replikasi-*` names `nginx-bpt.sh` expects):

```bash
U=$(mktemp -d)
cp ~/bpt-ca/ca.crt "$U/replikasi-ca.crt"
cp ~/bpt-ca/crl.pem "$U/replikasi-crl.pem"
cp ~/bpt-ca/server-sinkron-bpt.smagri.id.crt "$U/replikasi-server.crt"
cp ~/bpt-ca/server-sinkron-bpt.smagri.id.key "$U/replikasi-server.key"
cp ~/bpt-ca/gerbang "$U/gerbang"
printf '%s/32\n' '<IP-LAPTOP>' > "$U/izin"
ssh <ssh-droplet> 'mkdir -p -m 700 ~/bpt/gerbang && chmod 700 ~/bpt/gerbang && rm -f ~/bpt/gerbang/*'
scp "$U"/* <ssh-droplet>:bpt/gerbang/
rm "$U"/* && rmdir "$U"
```

On the droplet (Abel). The copies of the key and the secret are shredded only after a successful `pasang`; on a refusal
they stay for a corrected retry, and the second line removes them when you stop:

```bash
sudo bash /opt/bpt-nginx/deploy/droplet/nginx-bpt.sh pasang ~/bpt/gerbang && shred -u ~/bpt/gerbang/replikasi-server.key ~/bpt/gerbang/gerbang && rm -f ~/bpt/gerbang/* && rmdir ~/bpt/gerbang
```

```bash
shred -u ~/bpt/gerbang/replikasi-server.key ~/bpt/gerbang/gerbang; rm -f ~/bpt/gerbang/*; rmdir ~/bpt/gerbang
```

Expected: `OK: gerbang replikasi sinkron-bpt.smagri.id:8443 dan vhost demo-bpt.smagri.id terpasang ...` and the backup
folder. Note that folder: the first run's is the pre-P4 state. Undo: `sudo bash
/opt/bpt-nginx/deploy/droplet/nginx-bpt.sh balik /root/bpt-nginx.bak-<first run>` (certbot's demo-bpt blocks back,
`/etc/nginx/bpt` gone; refused if sawit changed their part since, then use `cabut-replikasi`, below).

### 4. certbot still renews demo-bpt

```bash
sudo certbot renew --dry-run --cert-name demo-bpt.smagri.id
```

Expected: `Congratulations, all simulated renewals succeeded`. If not: undo step 3.

### 5. Sawit still answers

```bash
curl -sS -o /dev/null -w '%{http_code}\n' https://app.smagri.id/
curl -sS -o /dev/null -w '%{http_code}\n' https://demo.smagri.id/
curl -sS -o /dev/null -w '%{http_code}\n' https://demo-autograde.smagri.id/
curl -sS -o /dev/null -w '%{http_code}\n' https://demo-bpt.smagri.id/login
```

Expected: `200`, `200`, `307`, `200`. Anything else: undo step 3 at once, then look.

### 6. Test the gate from the laptop

`uji_gerbang.sh` needs the negative-test fixtures in the CA folder: `tools/ca_replikasi.sh uji ~/bpt-ca` (once; the
folder stays 0700). That revokes `klien-dicabut` in `~/bpt-ca/crl.pem`, so publish that CRL first ("Renew the CRL",
below: `ganti-crl`), or the `dicabut` line fails. Then, on the laptop (repo root, the `/etc/hosts` line of step 2 in
place):

```bash
tools/uji_gerbang.sh https://sinkron-bpt.smagri.id:8443 ~/bpt-ca --klien laptop-abel --tanpa-batas --utama https://demo-bpt.smagri.id
```

Expected: every line `ok`, last `uji_gerbang: semua lulus`. A valid call reaches the app; while demo-bpt is still
mode tunggal it answers 403 `Ditolak. ID …` (layer 0 refuses every mode but sumber):

```bash
curl -sS --cacert ~/bpt-ca/ca.crt --cert ~/bpt-ca/klien-laptop-abel.crt --key ~/bpt-ca/klien-laptop-abel.key 'https://sinkron-bpt.smagri.id:8443/api/method/bpt.replikasi.sumber.tarik?versi=1&kursor=0'
```

From an address off the allowlist (a phone hotspot), the firewall drops the connection: curl exits `28` (timeout).

```bash
curl -sS --connect-timeout 10 --cacert ~/bpt-ca/ca.crt --cert ~/bpt-ca/klien-laptop-abel.crt --key ~/bpt-ca/klien-laptop-abel.key https://sinkron-bpt.smagri.id:8443/ ; echo "exit $?"
```

### When the laptop's public IP changes

The old IP stops working at all three layers (firewall drop, nginx 403, the cloud's layer 5): nothing opens, sync just
stops. Change all three, then test:

1. Firewall: add the rule for `<IP-BARU>` (step 1), then delete the old one.
2. nginx: `sudo bash /opt/bpt-nginx/deploy/droplet/nginx-bpt.sh ganti-ip <IP-BARU>/32` (replaces the whole allowlist; list
   several addresses to allow more than one).
3. The cloud's site config `bpt_replikasi_klien` (only once the cloud runs mode sumber): its `ip` list for the laptop's
   user, `cd ~/bpt && docker compose exec backend bench --site demo-bpt.smagri.id set-config -p bpt_replikasi_klien
   '<JSON with the new ip>'` (the JSON shape: `.claude/rules/replikasi.md`; keep the `sidik` as it is).

### Renew the CRL (once a year)

`crl.pem` is valid 365 days (`ca_replikasi.sh crl`; 30 before 2026-11-07, Abel); once it lapses nginx refuses every
client certificate (fails closed: replication stops, nothing else is affected). `pasang` and `ganti-crl` print the days
left. Set a calendar reminder 11 months after each install or renewal, and renew the server and client certificates
(also 365 days) in the same sitting. The CA itself lasts 825 days (`openssl x509 -enddate -noout -in ~/bpt-ca/ca.crt`;
the production CA of 2026-11-07 ends 2029-02-08): plan its replacement before that, since a leaf or CRL issued in the
CA's last year outlives it and nginx refuses every client the day the CA expires. On the laptop, then on the droplet:

```bash
tools/ca_replikasi.sh crl ~/bpt-ca
scp ~/bpt-ca/crl.pem <ssh-droplet>:bpt/crl.pem
```

```bash
sudo bash /opt/bpt-nginx/deploy/droplet/nginx-bpt.sh ganti-crl ~/bpt/crl.pem && rm ~/bpt/crl.pem
```

`ganti-crl` checks the CRL against the installed CA and its date, tests and reloads. After `ca_replikasi.sh cabut` the
same two steps publish the revocation. The server certificate (365 days) is renewed with step 3 again (a new
`server ~/bpt-ca sinkron-bpt.smagri.id` after moving the old pair aside; the same `gerbang`).

### Cloudflare's ranges

`deploy/nginx/cloudflare-ips.txt` is refreshed by hand (its header has the commands and the date). After a change: a new
bundle (before step 1), then `sudo bash /opt/bpt-nginx/deploy/droplet/nginx-bpt.sh cloudflare`.

### Rollback

- One change back: `sudo bash /opt/bpt-nginx/deploy/droplet/nginx-bpt.sh balik /root/bpt-nginx.bak-<that run>` (each run
  prints its folder; `sudo find /root -maxdepth 1 -name 'bpt-nginx.bak-*'` lists them). It refuses when sawit's part of `smagri.conf`
  changed since that backup, so their later edits are never undone.
- Close the gate, keep the demo: `sudo bash /opt/bpt-nginx/deploy/droplet/nginx-bpt.sh cabut-replikasi` (the region keeps
  only the demo-bpt vhost; the keys, the secret and the allowlist move to that run's backup folder). Then undo steps 1
  and 2.
- Prune old backups after rotating the server key or the gate secret (each `/root/bpt-nginx.bak-*` holds the
  `/etc/nginx/bpt` of its time: old keys and secrets). Keep the first one (pre-P4, `balik` needs it) and the latest; for
  each other one:

  ```bash
  sudo find /root -maxdepth 1 -name 'bpt-nginx.bak-*'
  sudo find /root/bpt-nginx.bak-<old> -type f -exec shred -u {} + && sudo rm -r /root/bpt-nginx.bak-<old>
  ```

- A parameter other than the default: `sudo PORT=<port> bash /opt/bpt-nginx/deploy/droplet/nginx-bpt.sh ...` (also `HOST`,
  `HULU`; `SITUS` must stay demo-bpt.smagri.id).

The dry run of every path is local only: `nginx-bpt.sh`'s header (`CONF`, `DIR_BPT`, `DIR_CADANGAN`, `NGINX_CMD` with
`uji/nginx_docker.sh`, refused as root).

## CA perangkat (integrasi lokasi, Fase 1)

The device CA signs the certificates of the site PCs that will reach the cloud's `perangkat.<domain>` host: an offline root
and a 2-year intermediate the cloud signs with. It is made with `tools/ca_perangkat.sh`, never on the server, in a folder
outside git (0700) on an offline laptop or an encrypted USB (APFS Encrypted, network off while it is plugged in;
bptauto cloud 2026-12-02: USB `BPTCA`, with a `BACA-DULU.md` on it). The root key never leaves that folder.

```bash
tools/ca_perangkat.sh root ~/bpt-ca-perangkat
tools/ca_perangkat.sh turunan ~/bpt-ca-perangkat
```

Three files leave the folder (the rest, `root/` and `turunan/`, stays offline):

- `bpt_ca_perangkat.pem` (0600: the intermediate's private key, its certificate, the root certificate) goes to the
  server as `sites/<site>/private/bpt_ca_perangkat.pem` (the sites volume, never the image, mode 0600), then
  `bench --site <site> set-config bpt_ca_perangkat <absolute path of that file>`.
- `perangkat-rantai.crt` and `perangkat-crl.pem` go to `/etc/nginx/bpt/` when the device host is installed (a later
  task; nginx's `ssl_crl` checks both levels, so the CRL file holds the root's and the intermediate's).

Yearly: `tools/ca_perangkat.sh crl ~/bpt-ca-perangkat`, then copy the new `perangkat-crl.pem` to nginx and reload.
nginx refuses every device certificate once that file passes its nextUpdate (365 days). The intermediate expires after
730 days; its renewal is not built yet. `tools/uji_ca_perangkat.sh <new scratch folder>` is the self-test.

### Host perangkat (not installed yet)

The device host (`mesin.<domain>` until v0.0.33) has its nginx block as a config source
(`deploy/nginx/bpt-perangkat.conf.in`, rendered by `deploy/nginx/render.py perangkat`) and a local harness
(`tools/nginx_lokal.sh naik ... --perangkat`, `tools/uji_gerbang_perangkat.sh`), but `nginx-bpt.sh` does not render or
install it yet. Site PCs post here: a PC BPT (station camera software and agen-lokasi: `lapor`, `perpanjang`, `retest.kirim`,
`kamera.unggah`) and a PC SPBE (also the `spbe.*` doors and, since v0.0.116, `unduh` for its update bundle). When it is installed:

- DNS: one name such as `perangkat-bpt.smagri.id` (was planned as `mesin-bpt.smagri.id`; DNS only, never
  Cloudflare-proxied: mTLS ends at our nginx); port 443 by SNI.
- A Let's Encrypt certificate for that name, linked in `/etc/nginx/bpt/` as `perangkat-server.crt` and `perangkat-server.key`.
- The five include files beside it: `perangkat-server.{crt,key}`, `perangkat-rantai.crt`, `perangkat-crl.pem` and
  `perangkat-gerbang.conf` (exactly `set $bpt_gerbang_perangkat "<48 hex>";`).
- `bpt_perangkat_gerbang` on the cloud must equal `perangkat-gerbang.conf`'s value; write it from a 0600 file, never on
  a command line. The cloud always requires it for a PC token (fail closed), and every device method also needs the
  `X-BPT-Sertifikat` header this host sends, else the app's layer 0 refuses it (`0m:gerbang-config`, `0m:gerbang`,
  `0m:sertifikat`).
- Render and install the utama, replikasi and perangkat blocks together: the header is now `X-BPT-Gerbang-Perangkat`,
  and a main or replication block rendered before v0.0.33 only empties the old `X-BPT-Gerbang-Mesin`.
- The code bundle `render.py` reads must also hold `bpt/perangkat_gerbang.py`, `bpt/spbe.py` and `bpt/perangkat.py`.

## Remove after the demo (deletes the demo's data)

1. Cloudflare: delete the `demo-bpt` record (and `sinkron-bpt`, if step 2 made one; else the laptop's `/etc/hosts` line).
2. Abel, with sudo: remove bpt's part of `/etc/nginx/sites-available/smagri.conf`: the managed region `# >>> bpt` ...
   `# <<< bpt` (or, if P4 was never installed, the `demo-bpt.smagri.id` blocks `nginx-demo-bpt.sh` appended; its backup
   is in `/root/smagri.conf.bak-*`), move `/etc/nginx/bpt` and `/opt/bpt-nginx` to `/root`, delete the firewall rule for 8443,
   `nginx -t && systemctl reload nginx`, `certbot delete --cert-name demo-bpt.smagri.id`.
3. `cd ~/bpt && docker compose --profile setup down -v && rm -rf ~/bpt`, as `deploy`.
4. Check that `app.`, `demo.` and `demo-autograde.smagri.id` still answer and `docker ps` shows only their containers.
