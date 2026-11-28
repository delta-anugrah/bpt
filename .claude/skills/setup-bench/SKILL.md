---
name: setup-bench
description: Walks a developer through a local bench that runs the bpt app (Frappe develop, AutoERP as erpnext, MariaDB, site bpt.localhost with the sample BPTs), checking each step. Use when someone is new to the repo or their machine has no bench yet.
disable-model-invocation: true
argument-hint: "[bench folder]"
---

# Set up a bench for bpt

Go one step at a time and check each before the next. The developer runs every step that asks for a password
(MariaDB root, sudo) in their own terminal; never ask for a password or a key in the chat.

What the original Mac runs (CLAUDE.md, "Where things are"): Frappe `develop` at 2231252, AutoERP `main` as
`apps/erpnext`, this repo soft-linked as `apps/bpt`, MariaDB 11.8 LTS (Frappe's tested version; the original Mac runs 12.2.2), site `bpt.localhost` on port 8001.

## 1. Prerequisites

```bash
python3.14 --version; node --version; yarn --version; redis-server --version; mariadb --version; bench --version
```

Missing ones on macOS: `brew install python@3.14 node yarn redis mariadb pango` and `pipx install frappe-bench`
(Pango is for WeasyPrint, which prints every PDF). Stop if `mariadb --version` says 12.3 or newer (Homebrew's
`mariadb` is 12.3+): `TO_DATE` is reserved there and ERPNext's tax rules fail (error 1064 near `to_date`). Use
11.8 LTS (what Frappe tests against) or 12.2.x. Safest: a pinned container in the bench folder, `docker-compose.yml`
with `image: mariadb:11.8.9`, `ports: ["127.0.0.1:3307:3306"]`, a named volume, the root password in a `chmod 600`
`.env` as `MARIADB_ROOT_PASSWORD=` (`tools/situs_dev.sh` reads that name), and the utf8mb4 flags below as `command:` args. Then `new-site` takes `--db-host 127.0.0.1 --db-port 3307 --db-root-username root
--mariadb-user-host-login-scope='%'` (the container sees Docker's gateway, not localhost). MariaDB needs utf8mb4 (`character-set-server = utf8mb4`,
`collation-server = utf8mb4_unicode_ci`) and a running server. Ask which port it listens on; the original Mac uses
127.0.0.1:3307 because 3306 holds another MySQL.

## 2. Bench and apps

Ask the developer for the bench folder (`$ARGUMENTS`, default `~/Desktop/bpt-bench`) and the AutoERP git URL; both
are theirs to give.

```bash
bench init --frappe-branch develop --python python3.14 <bench>
cd <bench>
bench get-app --branch main <AutoERP git URL>   # installs as the app "erpnext"
bench get-app --soft-link <this repo>
bench set-config -g webserver_port 8001 && bench setup procfile   # the tools expect :8001
```

If a later Frappe `develop` breaks something, pin `apps/frappe` to 2231252 and run `bench setup requirements`.

AutoERP `main` has carried the Palm Mill (sawit) module since 2026-09-12. To keep a bench sawit-free, use upstream
ERPNext at AutoERP's base instead; it differs from AutoERP only in brand names, which bpt handles (`.claude/rules/brand.md`).
A shallow clone can't fetch a short hash, so use the full ones:

```bash
bench get-app --branch develop https://github.com/frappe/erpnext   # its build fails on the old Frappe; pin, then build
git -C apps/frappe fetch --depth 1 upstream 2231252fe8caf420e89914b2209d510d6de5aa9f
git -C apps/frappe checkout 2231252fe8caf420e89914b2209d510d6de5aa9f
git -C apps/erpnext fetch --depth 1 upstream 83f5c0349474ed26b067097b749ee05fe4e59209
git -C apps/erpnext checkout 83f5c0349474ed26b067097b749ee05fe4e59209
bench setup requirements && bench build
```

The original Mac's ports: `bench set-config -g -p socketio_port 9001`, `redis_cache`/`redis_socketio`
`redis://127.0.0.1:13001`, `redis_queue` `redis://127.0.0.1:11001`, then `bench setup redis` and `bench setup procfile`.

## 3. Site (the developer runs it: it asks for the MariaDB root password)

```bash
bench new-site bpt.localhost --db-host 127.0.0.1 --db-port <port> --install-app erpnext
```

Not `--install-app bpt` here: bpt's `after_install` saves System Settings, which have no language or time zone
until the setup wizard runs (`MandatoryError: language, time_zone`). Install bpt after the wizard (below).
`new-site` also needs Redis up, so `bench start` runs first. With Homebrew MariaDB, whose root has a password
you may not know, `--db-socket /tmp/mysql.sock` and your macOS user name as the super user (empty password)
work instead of `--db-host`/`--db-port`.

Then, also theirs: `127.0.0.1 bpt.localhost` in `/etc/hosts` (sudo; Node can't resolve `*.localhost` on macOS, so
without it the twin gets no live updates), and `bench start` in its own terminal tab: `make dev` from the repo (the
bench beside the repo, or `BPT_BENCH`; it starts the bench's MariaDB container first).

Don't use the browser wizard: it only offers enabled Languages and `id` is off by default, so it runs in English and
names the roots "All Warehouses - SMD", "All Departments"; `seed_demo` then creates its companies in Indonesian and
fails on "Semua Departemen". Run it from `bench --site bpt.localhost console` instead (checked 2026-10-22):

```python
frappe.db.set_value("Language", "id", "enabled", 1); frappe.db.commit()
frappe.local.lang = "id"
from frappe.desk.page.setup_wizard.setup_wizard import setup_complete
setup_complete({"language": "Indonesia", "country": "Indonesia", "timezone": "Asia/Jakarta", "currency": "IDR",
  "full_name": "<name>", "email": "<email>", "company_name": "PT Sumedang Indah", "company_abbr": "SMD",
  "chart_of_accounts": "Indonesia - Chart of Accounts", "fy_start_date": "2026-01-01", "fy_end_date": "2026-12-31",
  "setup_demo": 0})
frappe.db.commit()
```

The user gets no password; the developer sets one with `bench --site bpt.localhost set-password <email>`. Then
`bench --site bpt.localhost install-app bpt`. Never turn on `developer_mode` (CLAUDE.md, Rules).

This console wizard is for bpt.localhost (mode tunggal). For a site in `bpt_mode sumber` leave out `full_name` and
`email` (section 6): the wizard gives its user every role, and a sumber site refuses the Pertamina roles on save.

## 4. Sample data and checks

```bash
bench --site bpt.localhost migrate
bench --site bpt.localhost execute bpt.setup.seed_demo
bench build --app bpt
```

The demo users have no password unless the developer opts this dev site in, before `seed_demo`:
`bench --site bpt.localhost set-config bpt_demo_sandi <password>` (their own choice, never committed). Otherwise
`tools/masuk.sh <email>` opens BPT Live as one.

Then `/run-checks all`. Asisten BPT needs an Anthropic key that the site's owner sets:
`bench --site bpt.localhost set-config anthropic_api_key …`. Its spoken voice (ElevenLabs), optionally,
`elevenlabs_api_key` the same way.

## 5. Tools and Claude Code on this machine

- `cd tools && npm ci`, then `npx playwright-core install chromium` (the build the scripts launch; env
  `BPT_CHROME` overrides it). They also look for `~/Desktop/bpt-bench` (`.claude/rules/tools.md`): set
  `BPT_BENCH` where the script reads it, or symlink it.
- `desk_crawl.mjs` needs `<bench>/logs/bench-start.log` to exist: `touch` it, or run
  `bench start 2>&1 | tee logs/bench-start.log` (`make dev` writes it: this run only, mode 600, without the
  debugger PIN).
- Without Pango (`brew install pango`) `cetak._check` and `asisten._check` fail: WeasyPrint can't load libgobject.
- Put this machine's paths in `.claude/settings.local.json` (not committed):

```json
{ "env": { "BPT_BENCH": "<bench>", "BPT_MOTIONCLONE": "<MotionClone folder, if you have it>" } }
```

## 6. Two test sites for the replication test (optional)

Only for `tools/e2e_salinan.sh` (`.claude/rules/tools.md`), never bpt.localhost. The developer runs `new-site` (it
needs the MariaDB root password, which for the pinned container is in the bench folder's `chmod 600` `.env`).
`tools/situs_dev.sh buat|hapus <name>.localhost` does `new-site` (with the flags below) and `drop-site` with that
password read from the `.env`, so nothing is typed but Administrator's password; it refuses any name not ending in
`.localhost`, a `hapus` of bpt.localhost and a database other than 127.0.0.1:3307 (dev only, never a server). By hand:

```bash
bench new-site cloud.localhost  --db-host 127.0.0.1 --db-port 3307 --db-root-username root \
  --mariadb-user-host-login-scope='%' --install-app erpnext
bench new-site onprem.localhost --db-host 127.0.0.1 --db-port 3307 --db-root-username root \
  --mariadb-user-host-login-scope='%' --install-app erpnext
bench --site cloud.localhost  set-config bpt_mode sumber
bench --site onprem.localhost set-config bpt_mode salinan
```

Then on each site the console wizard of section 3 WITHOUT `full_name` and `email` (Administrator only; the onprem
copy used company "PT Pertamina Patra Niaga", PPN), and only after it `bench --site <site> install-app bpt` (as for
bpt.localhost: bpt's `after_install` needs the wizard's language and time zone) and `migrate`. Then, from the repo:

```bash
tools/ca_dev.sh <folder outside any git repo>      # test CA, server and client certificates, gate secret
tools/e2e_salinan.sh siapkan <folder>               # seed, change log, client, config, schedulers off
tools/e2e_salinan.sh uji <folder>                   # the eleven checks (1-7, 9-12)
```

Python 3.13+ (the bench's 3.14) refuses a certificate without an Authority Key Identifier; `ca_dev.sh` adds it, and
a real CA's certificates need it too (`docs/deploy-prep.md`).
