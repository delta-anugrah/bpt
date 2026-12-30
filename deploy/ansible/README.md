# bptauto cloud server (Ansible)

One playbook builds a bptauto cloud server from a bare Ubuntu 24.04 host, the same way every time. It does not deploy
anywhere by itself: it runs only against the inventory you give it. Never point it at the sawit server (`autoerpprod`)
or the shared smagri droplet that still serves demo-bpt next to AutoERP; those keep their own setup
(`deploy/droplet/README.md`). The demo's own droplet (`inventories/bptauto-demo`, out of git) is built with it: 2 GB
(`app_env`), its own device CA (`~/bpt-ca-perangkat-demo`, never the cloud's) and device host
`device-demo-bpt.smagri.id`, backups in a local restic repository (`cadangan_repo: /var/backups/bpt-restic`: sample
data, seeded again if the droplet is lost). `demo-bpt.smagri.id` moves to it only after it passes.

| Role | What it owns |
|---|---|
| `dasar` | The host: ufw (22 from `dasar_ssh_izin`, 80, 443, nothing else), SSH by key only (no root, no password), fail2ban (sshd), Docker from Docker's repo (log rotation 20m × 3), a 2 GB swapfile (`dasar_swap_mb`), the operator account (`deploy`, sudo with a password, not in the `docker` group: that group is root without a password, so Docker runs through `sudo`), security updates, and `bpt-pantau` (every 5 min: disk > 85 %, available RAM < 300 MB, a container not running, a pending reboot, plus the checks other roles drop in `/etc/bpt/pantau.d/`; alerts to a Telegram group through a bot, `pantau_telegram_token` and `pantau_telegram_chat`). `bpt-gagal@<unit>` alerts when a unit with `OnFailure=` fails, times out or is killed. |
| `app` | `/opt/bpt` (the `deploy/droplet/docker-compose.yml` stack, project `bpt`, `127.0.0.1:8090`), the site (erpnext + bpt, Indonesian wizard, scheduler, `host_name`, the Pintu Device secret and CA), certificates (Let's Encrypt by Cloudflare DNS-01), bpt's own nginx file `/etc/nginx/sites-available/bpt.conf` (the main vhost and the Pintu Device host from `deploy/nginx/render.py`) with its includes in `/etc/nginx/bpt/` (among them `pemeliharaan.html`, Desk's page for 502/503/504), the backups (restic, daily, plus a monthly restore test), the frontend guard (`bpt-frontend-pulih`, below), and `pantau.d/app.conf`: alerts on a backup older than 26 h, a certificate within 21 days of expiry, the device CA within 90, its CRL within 30, and Desk's client CA within 180. |
| `live` | Only with `live_aktif: true` (off by default): the gate CCTV relay (CCTV relay, below). Tailscale joined to Headscale as user `relay`, MediaMTX (pinned, checksum, its own user, HLS on `127.0.0.1:8888` only, `deploy/live/relay.yml.j2`), and nginx's `/etc/nginx/sites-available/live.conf` on `live_domain`. |

What it never does: set Administrator's or the developer's password, or `bpt_mode`. After the first run, Abel runs
`pasang_server.sh cloud` on the server (step 6; `make setup-cloud` where the repo is), which asks for those passwords at the end. The
replication gate (on-prem) is not installed: on-prem is pending.

## First run on a new server

On the laptop (control machine), from `deploy/ansible/`:

```bash
ansible-galaxy collection install -r requirements.yml
cp -R inventories/contoh inventories/<server>          # fill hosts.yml and group_vars/all/vars.yml
cp vault.example.yml inventories/<server>/group_vars/all/rahasia.vault.yml   # fill it, then:
ansible-vault encrypt inventories/<server>/group_vars/all/rahasia.vault.yml
```

Or, once `dasar_sandi_hash` (`openssl passwd -6`) is in the plain file and `vars.yml` is filled (`cadangan_repo` decides the R2 prompts), run `./isi-vault.sh inventories/<server> "[BPT
Cloud]"` in your own terminal (macOS: it uses `pbcopy`; never through Claude). It asks for the Cloudflare DNS token,
the R2 key id and secret (skipped for a local `cadangan_repo: /path`, the demo: `vault_cadangan_env: {}`), the Telegram monitor token and a GHCR classic `read:packages` token (`ghp_`) of the account `vault_ghcr_user` (default `supportusahaai`), all required (by hand an empty Telegram or GHCR token is allowed),
at hidden prompts (pasted from Bitwarden), generates the restic password, the device gate secret and the vault
password (each put on the clipboard once, for Bitwarden, then cleared), writes every key and encrypts the file. It
refuses a file that is already encrypted (`ansible-vault edit` then).

1. DNS (Cloudflare): `bpt_situs` **Proxied**, `bpt_perangkat_host` **DNS only** (mTLS ends at our nginx), both to the
   server. The Cloudflare token in the vault needs only Zone DNS Edit on that domain (certbot DNS-01).
   SSL/TLS mode **Full (strict)**, and **Authenticated Origin Pulls** on (SSL/TLS > Origin Server) **before** the run:
   Desk's 443 requires Cloudflare's client certificate (`app_klien_ca`, `deploy/nginx/cloudflare-origin-pull-ca.pem`,
   valid to 2029-11-01). The DNS-only device name makes the origin IP public; without this a caller could reach Desk
   directly and skip Cloudflare's WAF. Left off in Cloudflare, Desk answers every visitor 400. That certificate is
   Cloudflare's shared one, so it proves Cloudflare, not this zone; a zone-level certificate of our own (upload it to
   Cloudflare, point `app_klien_ca` at its CA) is the stronger option.
2. Alerts: a Telegram bot from BotFather, added to the alert group (BotFather `/setjoingroups` must be Enable while
   you add it, then Disable; a bot added while it is Disable never joins and every send answers 400 "chat not found"); its token in the vault as
   `pantau_telegram_token`, the group's chat id (`-100...`) in `vars.yml` as `pantau_telegram_chat` (both empty:
   the journal only). A bot of its own per server: the demo's shared passwords must not reach the cloud's alerts.
3. The device CA on the offline laptop (`deploy/droplet/README.md`, CA perangkat); point `app_ca_perangkat_bundle`,
   `app_perangkat_rantai` and `app_perangkat_crl` at its three files.
   `app_le_email` in `vars.yml` is certbot's contact address for expiry notices; with `app_sertifikat: letsencrypt`
   the role refuses to run while it is empty.
4. First run, as root on a fresh droplet (the operator account does not exist yet):
   `ansible-playbook -i inventories/<server> site.yml -e ansible_user=root --ask-vault-pass`.
   Role `dasar` turns root SSH off at its end, only after the laptop has logged in as `deploy` by key (a real `ssh`
   from the laptop, not through the root connection). A task failing after the hardening (later in `dasar`, or in
   role `app`) still reloads sshd (`force_handlers: true` in `site.yml`), so root SSH is off: rerun as `deploy` (step 5).
5. Every later run: `ansible-playbook -i inventories/<server> site.yml -K --ask-vault-pass` (as `deploy`). Look
   first with `--check --diff`.
6. First-time site setup (mode, developer, replication user, self-checks; `docs/deploy-prep.md`, Data and users).
   The server has no repo and no `make`, so copy the script there and point it at the stack (`sudo`: `deploy` is
   not in the `docker` group; `-t`: the hidden password prompts need a terminal), from the repo root:
   `scp tools/pasang_server.sh <ssh-host>:`, then on `ssh -t <ssh-host>`:
   `cd /opt/bpt && sudo env BENCH_CMD="docker compose -f /opt/bpt/docker-compose.yml exec backend bench" bash ~/pasang_server.sh cloud`.
   It asks for the site, the developer and the rest one at a time; `TOKEN_KE` and `SANDI_KE` are paths inside the
   backend container. Then sign in once.

The server's size: `app_env` in `vars.yml` writes compose `.env` keys (`BPT_MEM_MARIADB`, `BPT_MEM_QUEUE`,
`BPT_MEM_BACKEND`, `BPT_GUNICORN_WORKERS`, `BPT_CPU_*`; `deploy/droplet/docker-compose.yml` has the defaults). A key
removed from `app_env` stays in `.env` until removed by hand.

A second run with nothing changed reports `changed=0`; anything else is worth reading before you go on.

## New version

Set `bpt_image` to the new tag in the inventory and run the playbook. It pulls the image (only when missing), then,
while the old image still serves: a backup (`bpt-cadangan`), maintenance mode on (Desk answers 503 with the maintenance page,
below; the scheduler enqueues nothing), queue and scheduler stopped. Then the new image starts without them, `migrate` runs once per image
in the `tools` container (1400 MB; it remembers the last in `/opt/bpt/.dimigrasi`), maintenance mode goes off, queue
and scheduler start, and the web processes restart (gunicorn otherwise keeps serving deleted assets,
`deploy/droplet/README.md`), frontend last: its nginx looks up backend and websocket once, at its start. The newest 3 images stay, older ones are removed.

A failed migrate stops the play with the site still in maintenance mode, so nobody writes to a half-migrated
database. Rollback: the previous tag in the inventory, restore the backup just taken (Restore, below; `sudo bpt-restic
snapshots`), then `sudo docker compose --project-directory /opt/bpt exec backend bench --site <site>
set-maintenance-mode off` and run the playbook.

## nginx

`deploy/nginx/render.py` runs on the laptop (it reads the method tables from `bpt/*.py`), so nothing but the rendered
text goes to the server. The file and its include folder are applied as one unit: if `nginx -t` fails, the previous
files come back and nginx is not reloaded (the play fails). nginx is reloaded, never restarted. Ubuntu's default
site is removed. Cloudflare's ranges come from `deploy/nginx/cloudflare-ips.txt`. Desk's vhost is rendered `--tls13`
(TLS 1.3 only): the device host shares port 443 and nginx takes the TLS versions from the port's default server, Desk's;
the old smagri demo droplet keeps certbot's options. With `app_klien_ca` set (default Cloudflare's origin-pull CA,
`deploy/nginx/cloudflare-origin-pull-ca.pem`; empty turns it off) it is also rendered `--klien-ca`: Desk's 443 block
requires that client certificate (`ssl_verify_client on`), the device host's block keeps its own mTLS (`optional`).

Maintenance page (Abel 2026-12-02): Desk's vhost has `proxy_intercept_errors on` and `error_page 502 503 504`, so
while the app is down, restarting or in maintenance mode it answers with `deploy/nginx/pemeliharaan.html` (copied to
`/etc/nginx/bpt/`, an internal location, status kept, `Retry-After 30`, `no-store`; ID/EN, it polls
`/api/method/ping` every 15 s and reloads once the app is back). Every other code passes as sent. The device host
and the replication gate never get it: a PC reads 503 `sibuk` as JSON (`render.py periksa` asserts both). After the
backend stops suddenly the first request takes 10-60 s, because the Frappe frontend container waits on the dead
backend address; an upgrade turns maintenance mode on first, so its page shows at once. A server Cloudflare cannot
reach at all still shows Cloudflare's own 52x page. `deploy/droplet/nginx-bpt.sh` (the old smagri installer) does
not install the page: its include folder is 0700, so there an outage would answer 404/403; use Ansible.

## Frontend guard

Frappe's frontend container (nginx 1.22, `upstream` blocks) resolves `backend` once, at its start. After a host reboot
that starts it before the backend, or a backend back with another address, it kept the old one and Desk answered 502
until `docker compose restart frontend` (found on the test VM, 2026-12-02). `bpt-frontend-pulih.timer` (every minute,
90 s after boot) runs `/usr/local/bin/bpt-frontend-pulih`: when both containers run, the backend answers its own
`ping` with 200 and the frontend's port (`127.0.0.1:8090`, not the host's nginx) answers 502, 504 or nothing within
20 s, twice 10 s apart, it restarts the frontend and alerts through `bpt-pantau` (key `frontend`). Maintenance mode
(the backend answers 503), a stopped service (an upgrade, a person) and a healthy frontend are left alone. The root
fix, the frontend's nginx resolving per request, would change Frappe's image template; not done.

## Backups

- Daily at 01:30 WIB (`bpt-cadangan.timer`): `bench backup` (database), then restic stores that dump,
  `site_config.json` (its `encryption_key` decrypts stored secrets: no restore works without it), `private/files` and
  `public/files`, without the photos of failed face scans (`wajah-*.webp`: 30 days only). Then `forget --prune` with 14 daily, 8 weekly and 6 monthly (grouped by host and tag, since the
  dump's name changes daily). Dumps older than 2 days are removed from the server.
- Monthly, the 3rd at 04:30 WIB (`bpt-uji-pulih.timer`): `restic check` of 5 % of the data, restore of the latest
  snapshot into a temporary folder, its dump loaded into a throwaway MariaDB 11.8.9 (400 MB, no network), `tabUser` and
  `tabFile` compared with the live site, `encryption_key` checked. Refused under 700 MB of available RAM. The result,
  pass or fail, goes to Telegram: a month without a message means it did not run. Its timer is off where
  `cadangan_uji_pulih: false`: the 2 GB demo, which never has 700 MB free and is rebuilt rather than restored
  (`deploy/droplet/README.md`, Rebuild the demo). Production-grade target for the cloud: run this test on another
  machine, not beside the live site (`docs/TODO.md`).
- A failure of either alerts through `bpt-pantau` (Telegram): the script's own alert names the step;
  `OnFailure=bpt-gagal@…` covers a run killed or past its 3-hour limit; and a good backup touches
  `/var/lib/bpt-cadangan/terakhir`, so a backup that never ran or hung alerts once it is 26 h old.
- The restore test refuses a latest snapshot older than 2 days, and removes its throwaway MariaDB with its volume
  (`docker rm -fv`): no plaintext copy of the database stays on disk.
- By hand: `sudo bpt-restic snapshots`, `sudo systemctl start bpt-cadangan`, `sudo systemctl start bpt-uji-pulih`.
- The repository is encrypted with `vault_restic_password`. **Losing it loses every backup.** Keep it in the team
  password manager and one offline copy, besides the vault.

### Cloudflare R2 (research 2026-11-28)

- Repository: `s3:https://<account>.r2.cloudflarestorage.com/<bucket>/<prefix>`, keys in `vault_cadangan_env`
  (`AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_DEFAULT_REGION: auto`). The token: **Object Read & Write**,
  limited to the bucket.
- R2 has bucket locks (by age, until a date, or indefinite), not S3 Object Lock. A locked object refuses delete and
  overwrite (409 `ObjectLockedByBucketPolicy`). Only an **Admin Read & Write** token can change the rules.
- restic deletes `locks/` on every run and packs on prune, so it cannot run on a fully locked bucket, and an **age**
  lock does not protect a deduplicated repository (old packs that today's snapshot needs lose their lock first). Real
  protection against a stolen server key: an indefinite lock on everything except `locks/`, and pruning done from the
  laptop with an Admin token that lifts the lock briefly. That is not built. The cloud's bucket `bptauto-cloud-backup` (2026-12-02) has no lock; decide before real
  data goes in.
  Today the server prunes itself (works with any repository, no lock).

## Restore onto a new server

1. Run the playbook on the new server (same inventory values, its own address).
2. `sudo bpt-restic restore latest --target /var/tmp/pulih` (the new server has the same repository settings).
3. Copy the dump into the sites volume and restore it:
   `sudo docker compose exec backend bench --site <site> restore <dump> --db-root-password ...` (the root password is in
   `/opt/bpt/.env`; type it, never paste it into a shared log), then put the old `site_config.json` keys back,
   at least `encryption_key`, and the `private/files` and `public/files` folders (owner 1000:1000).
4. `bench --site <site> migrate`, restart the stack.
5. After a cloud restore: delete the Redis keys `bpt_replikasi_kursor:*` (`docs/deploy-prep.md`, Replication).

## CCTV relay

Spec: `docs/superpowers/specs/2026-12-20-gate-cctv-live-design.md`. The browser plays a gate camera as HLS from
`https://<live_domain>/spbe/<KODE>/<kamera>/index.m3u8`; MediaMTX checks bpt's ES256 token (Authorization header) against
`live_jwks_url` (default `https://<bpt_situs>/api/method/bpt.cctv.jwks`), then pulls the PC SPBE's RTSP over the tailnet
only while someone watches.

- Inventory (`vars.yml`): `live_aktif: true`, `live_domain` (DNS only at Cloudflare, grey cloud: Let's Encrypt by the
  same DNS-01 flow as role `app`), `live_headscale_url`, and `live_kamera`, one `{kode, kamera, pc_ip}` per camera
  (`pc_ip` the PC's tailnet address in 100.64.0.0/10). shortcut: a static list; generate it from Perangkat Lokasi past a
  handful of sites. bpt's `bpt_cctv_kamera` site config must list the same cameras.
- Vault (`ansible-vault edit`; `isi-vault.sh` does not ask for them): `vault_live_tailscale_authkey`, a one-time
  Headscale key of user `relay` (`headscale preauthkeys create --user relay --expiration 1h`; needed only
  while the node is not joined: a rerun does nothing while Tailscale is Running, runs `tailscale up` without a key
  when it is Stopped, and otherwise (NeedsLogin: new, or expired by Headscale) joins with the key, failing with
  "kunci pre-auth sudah dipakai atau kedaluwarsa" when it is used or expired: make a new one), and `live_kamera_pass`, `{KODE: password}`, the read
  password each PC's `pc.yml.j2` holds as an argon2id hash (16-128 letters or digits). They land only in
  `/etc/mediamtx/relay.yml` (0600, user `mediamtx`); every task that holds them is `no_log`.
- The play prints the relay's tailnet address: that is each PC's `relay_ip`.
- Order on a new server, two runs. Run 1 with `live_kamera: []` (the default) and only `vault_live_tailscale_authkey`
  set: the relay joins Headscale, MediaMTX (no paths) and nginx start, and the play prints `relay_ip`. Then the PC
  SPBE's `cctv.sh` takes that `relay_ip` and prints the PC's read password. Run 2 (`--tags live`) after adding
  `{kode, kamera, pc_ip}` to `live_kamera` and that password to `live_kamera_pass`; no key is needed while Tailscale
  is Running. On a PC SPBE updated from the cloud, first `sudo apt-get install -y ffmpeg python3-jinja2
  python3-argon2`: only spbe-gate's full install adds them, and `cctv.sh` failed without `python3-argon2`
  (`ModuleNotFoundError: argon2`, pc-spbe-01 on v0.1.12, 2026-12-21). Drop this once spbe-gate's update installs them.
- nginx proxies only `^/spbe/[A-Z0-9-]{1,32}/[a-z0-9_-]{1,32}/` (GET and OPTIONS), 404 for the rest, `limit_req` per
  IP, CORS preflights (OPTIONS) not counted (`live_rate` 60 r/s, `live_burst` 200: one viewer is ~10 r/s, ~20 while
  the page swaps in a renewed player, several share an office NAT), `Cache-Control: no-store` on playlists, HSTS, TLS 1.3. CORS comes from
  MediaMTX alone (`hlsAllowOrigins` = `live_desk_origin`, preflight included); nginx adds no Access-Control-* header
  (two would break the browser). Its access log (`/var/log/nginx/bpt-live.access.log`) keeps `$uri` only: the HLS
  session secret travels as `?session=` and the token as Authorization, neither is logged. Its error log
  (`bpt-live.error.log`) is at `crit`: nginx's error lines carry the request line, query included, so upstream
  failures are read in MediaMTX's journal (`journalctl -u mediamtx`). nginx's own 429 (limit_req) carries the Desk
  origin's Access-Control-Allow-Origin (`error_page 429`), so the player sees the 429, not a CORS error.
- `/etc/bpt/pantau.d/live.conf`: bpt-pantau (role `dasar`) alerts when the live certificate is within 21 days of expiry.
- Local test: `uji/periksa-live.sh` (below).

## Local test (Multipass)

Everything is tested in a throwaway Multipass VM on the laptop, never on a server. The VM is 2 CPU / 4 GB / 40 GB,
like the cloud droplet (`UJI_CPU=1 UJI_RAM=2G uji/vm.sh naik` for the demo's 2 GB, `deploy/droplet/README.md`, Demo on 2 GB;
there add `-e cadangan_uji_pulih=false`, as the demo does, and expect `periksa-cadangan.sh`'s restore test to refuse under 700 MB):

```bash
deploy/ansible/uji/vm.sh naik     # VM bpt-infra-uji + key, inventory, test vault, device CA, image tar in ~/.cache/bpt-infra-uji
U=~/.cache/bpt-infra-uji
cd deploy/ansible
ansible-playbook -i $U/hosts.yml -e @$U/rahasia.yml -e ansible_user=ubuntu site.yml   # first run, like root on a droplet
ansible-playbook -i $U/hosts.yml -e @$U/rahasia.yml -e ansible_become_password=$(cat $U/sandi-deploy) site.yml   # rerun as deploy: changed=0
IP=$(uji/vm.sh ip)
uji/periksa-dasar.sh $IP $U/kunci $U/sandi-deploy
uji/periksa-app.sh $IP $U/kunci $U/sandi-deploy bpt.uji.test perangkat.uji.test $U/ca-perangkat $U/klien-desk
uji/periksa-cadangan.sh $IP $U/kunci $U/sandi-deploy bpt.uji.test
deploy/ansible/uji/vm.sh turun    # delete the VM and ~/.cache/bpt-infra-uji
```

`periksa-app.sh` stops the backend once (2026-12-02): Desk must answer 502 or 504 with the maintenance page and the
device host without it, then the backend and the frontend start again and Desk answers 200. It also checks the
frontend guard (2026-12-03): `bpt-frontend-pulih.timer` is enabled, and one run on the healthy stack leaves the
frontend untouched (same `StartedAt`). Its restart path was tested by hand on the VM: the backend moved to a new
address (`docker network disconnect`, then `connect --alias backend` with another container holding the old one),
Desk answered 502, and the guard restarted the frontend within 108 s with its `frontend` alert.
`periksa-app.sh` also runs, on the real stack with Desk and the Pintu Device host sharing port 443 (2026-12-01): each
SNI name gets its own certificate, TLS 1.2 to either name fails at the handshake and 1.3 passes (nginx 1.24 takes
the TLS versions from Desk's block, the port's default server, so Desk is rendered `--tls13` too: it found the device
host taking TLS 1.2 before; Cloudflare reaches the origin over TLS 1.3). The script needs a curl built on OpenSSL
(`brew install curl`, keg-only; `CURL` overrides it): macOS's own curl has no TLS 1.3, so it cannot reach this
server at all. Then the nginx
checks of `tools/uji_gerbang_perangkat.sh` that need no echo upstream (an expired certificate, other paths, `cmd`/`sid`
queries, GET/PUT, a 2 MB body), the `/api/v1` heartbeat path (403 without a certificate, the app's JSON with one), Desk's client certificate (400 without it or with a device certificate), Desk's
`perangkat.tambah` on the main vhost answering 403 JSON from the app, not nginx's 404 (2026-12-07), one
`bpt-pantau` run with no certificate or CRL alert, and last the rate limits (wait a minute before a rerun). The forged-header checks need
nginx's echo: they are covered by the installed `bpt.conf` equalling the local render that script tested.

The VM uses `bpt:local` (a `make up` image, arm64) because the published image is amd64-only; self-signed
certificates (`app_sertifikat: sendiri`), a test client CA (`$U/klien-desk`, for Cloudflare's origin-pull CA) and a
local restic folder stand in for Let's Encrypt, Cloudflare and R2. The upgrade path: rerun with `-e bpt_image=<another
local tag>` (for example `docker tag bpt:local bpt:local2` and its tar as `app_image_arsip`). Not covered by
the local test: the image pull from GHCR, Let's Encrypt, R2, and the Telegram alert.
Role `live` needs neither the stack nor role `dasar`, so its test runs alone in its own small VM (2026-12-21, VM
`cctv-live-uji`: `multipass launch 24.04 --name cctv-live-uji --cpus 1 --memory 1G --disk 8G --cloud-init <a key>`),
with an inventory holding `bpt_situs: bpt.uji.test`, `app_sertifikat: sendiri`, `live_aktif: true`,
`live_tailscale: false` (no Headscale in the test: the package is installed, `tailscale up` skipped),
`live_domain: live.uji.test`, one `live_kamera` entry and its `live_kamera_pass`:

```bash
ansible-playbook -i <inventory> site.yml --tags live   # twice: the second run changed=0
uji/periksa-live.sh <ip> <key> live.uji.test https://bpt.uji.test - ubuntu   # "-": the VM's ubuntu has passwordless sudo
```

It checks MediaMTX listens on `127.0.0.1:8888` only, the unit's hardening and user, `relay.yml` 0600, 404 for other
paths, 403 for POST, 401 for a playlist without or with a forged token, the preflight (one Access-Control-Allow-Origin,
Authorization allowed, none for another origin), HSTS, `server_tokens off`, one `Cache-Control: no-store`, and that
neither log holds a request's `?session=` or Authorization, also on a 502 (it stops MediaMTX for one request), the
error log at `crit`, `pantau.d/live.conf` (and a clean `bpt-pantau` run where role `dasar` installed it), and last a
burst that must get 429s with exactly one Access-Control-Allow-Origin. Not covered: Tailscale joining Headscale, Let's Encrypt,
and a real token (the JWKS fetch needs the Desk name; `tools/cctv_lokal.sh` with `tools/cctv_desk.mjs --lokal` covers
the token path on the laptop).
The broken-nginx rollback: `-e app_uji_rusak=true` must fail the play with nginx still passing `nginx -t` and
`bpt.conf` unchanged.
