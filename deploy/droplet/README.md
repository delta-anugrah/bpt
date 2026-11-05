# The temporary demo on the smagri droplet

`https://demo-bpt.smagri.id`, for a client demo, on the droplet that runs AutoERP (`app.` and `demo.smagri.id`) and
the autograde demo. Those must keep running: nothing here touches `/opt/autoerp`, `/opt/autograde-demo` or their
containers. Server facts: `docs/deploy-prep.md`, Target server. The plan:
`docs/superpowers/plans/2026-10-22-demo-bpt-smagri.md`.

| File | What |
|---|---|
| `docker-compose.yml` | `/home/deploy/bpt/docker-compose.yml`: bpt's own stack on `127.0.0.1:8090`, capped at about 1.3 GB (always-on; backend 450m after the load test). On a laptop `make setup` / `make up` run the same file as project `bpt-local` with a locally built image (README.md, Make commands). |
| `nginx-demo-bpt.sh` | Run with sudo: backs up `smagri.conf`, appends the demo-bpt block (port 8090), reloads only if `nginx -t` passes, else restores the backup. |
| `seed_panjang.py` | seed_demo's steps committed per BPT (30 days pass Frappe's 200,000-write guard otherwise); called by `refresh-demo.sh`. |
| `refresh-demo.sh`, `akun_demo.py` | Fresh sample data and demo logins for the demo day (below). |
| `.env.example` | The shape of `/home/deploy/bpt/.env` (chmod 600, created on the droplet, never in git). |

The image comes from `.github/workflows/image.yml` (tag `vX.Y.Z` → `ghcr.io/delta-anugrah/bpt:vX.Y.Z`). The droplet
pulls it with its GHCR login, account `supportusahaai` (AutoERP's deploys depend on it; never `docker logout ghcr.io`).
That account needs read access to the `delta-anugrah/bpt` repo, or the pull is denied.

⚠️ Sawit's monitor (`/opt/monitor/resource-check.sh`) alerts Discord on any Exited container except
`autoerp-configurator`. `configurator` runs once and exits 0, so after every `docker compose up -d` or `restart`:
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
peaks near 370 MB and mariadb near its 400m cap (300m then). Don't run it during an AutoERP deploy.

HTTPS (Abel, with sudo): Cloudflare record `A demo-bpt` **Proxied** first (the origin's 80/443 are closed to the
internet, only Cloudflare reaches them, so HTTP-01 on a DNS only record times out), then `sudo bash ~/bpt/nginx-demo-bpt.sh` and
`sudo certbot --nginx -d demo-bpt.smagri.id --redirect` (that domain only).

The Administrator password: `grep ^ADMIN_PASSWORD /home/deploy/bpt/.env`, read by the person who needs it, never pasted.
The Asisten key, typed by its owner: `read -rs K; export K; docker compose exec -T -e K backend bash -c
'bench --site demo-bpt.smagri.id set-config anthropic_api_key "$K"'; unset K`.

## Refresh the sample data (the morning of the demo)

`seed_demo` counts back from the day it runs, so "today" is empty the day after a seed. `./refresh-demo.sh 30`
(as `deploy`, in `~/bpt`) removes bpt's web containers, restores the base backup in `dasar/` and migrates it to the image's version, seeds 30 days (falls back
to 7 if that fails), recreates the demo logins (`akun_demo.py`: `pertamina@`, `mor3@` and `operator@example.test`,
fresh passwords in `akun-demo.txt`, chmod 600, with Administrator's) and brings bpt back up. 30 days (≈310,000 retests) took 85 min, 7 days about 20 min. A RAM guard stops the seed
below 300 MB available; `ram-refresh.log` keeps the samples. Unattended, e.g. at 04:30:
`nohup setsid bash -c 'sleep $(( $(date -d "tomorrow 04:30" +%s) - $(date +%s) )); ./refresh-demo.sh 30 > refresh.log 2>&1' &`.
Logins: `cat ~/bpt/akun-demo.txt`, read by the presenter on the server, never pasted. Never set `bpt_demo_sandi` here
(site or common config): it gives the seeded users one shared password on every migrate, and this refresh migrates.

## New version

First, in the PR the release comes from, set `__version__` in `bpt/__init__.py` to `X.Y.Z`: it is the version
/login and Desk's user menus show (`bpt/versi.py`), `.github/workflows/image.yml` refuses a tag that differs, and
`deploy/check_image.sh` checks the image holds it. After the merge, tag `vX.Y.Z`, wait for the image, set `BPT_IMAGE` in `.env`, `docker compose pull && docker compose up -d && docker compose rm -f configurator`, then
`docker compose run --rm tools bash -c 'bench --site "$SITE" migrate'`. Only bpt's containers restart.

## Planned, not done yet (Abel 2026-10-30)

1. User form: move "Set New Password" (`new_password`) from the Settings tab to the user details tab and leave "Send
   Welcome Email" unchecked by default, so an admin sets the password while creating the account. The droplet sends no
   mail, so the welcome email only shows "Please setup default outgoing Email Account". Demo only: the hybrid servers
   use the Pengguna screens' temporary passwords.
2. One Administrator and developer password for this demo and the AutoERP demo (`demo.smagri.id`), easier to remember.
   One leak then opens both; it stays out of git.
3. One table of every default and seeded user (email, password), kept beside `akun-demo.txt` (chmod 600) or in a
   password manager, never in git. Today `akun-demo.txt` holds only Administrator and the three `@example.test` users;
   the seed's `@contoh.test`, `@sumedang.test` and `@mebidangro.test` users are missing.

The demo stack is mode tunggal: do not run `make setup-cloud` / `make setup-onprem` on it. On a real Docker server they
run with `BENCH_CMD="docker compose -f deploy/droplet/docker-compose.yml exec backend bench"` (paths inside the container; run it from the repo root, the folder the `-f` path is relative to;
`docs/deploy-prep.md`).

## Remove after the demo (deletes the demo's data)

1. Cloudflare: delete the `demo-bpt` record.
2. Abel, with sudo: remove the `demo-bpt.smagri.id` server blocks from `/etc/nginx/sites-available/smagri.conf` (the ones
   `nginx-demo-bpt.sh` appended; its backup is in `/root/smagri.conf.bak-*`),
   `nginx -t && systemctl reload nginx`, `certbot delete --cert-name demo-bpt.smagri.id`.
3. `cd ~/bpt && docker compose --profile setup down -v && rm -rf ~/bpt`, as `deploy`.
4. Check that `app.`, `demo.` and `demo-autograde.smagri.id` still answer and `docker ps` shows only their containers.
