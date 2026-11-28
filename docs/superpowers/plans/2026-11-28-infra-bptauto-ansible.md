# bptauto cloud infra (Ansible) Implementation Plan

**Status:** built and merged in PR #81 (2026-11-29), tested in a local Multipass VM; not yet run on a real server
(open items: `docs/TODO.md`, "Production infra"). The step boxes below were not ticked.

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** One Ansible playbook that builds a bptauto cloud server from a bare Ubuntu 24.04 host the same way every time: a hardened base (`dasar`) and the bpt stack with nginx, the Pintu Device host and encrypted backups with a monthly restore test (`app`).

**Architecture:** `deploy/ansible/` in this repo, two roles. `dasar` owns the host (ufw, sshd, fail2ban, Docker, users, unattended upgrades, a small monitor). `app` owns `{{ bpt_dir }}` (the `deploy/droplet` compose stack), the site, one nginx file of its own rendered by `deploy/nginx/render.py` on the control machine, certificates, and restic backups driven by systemd timers. Domain names, the image, the backup repository and its credentials are variables; nothing names a real server.

**Tech Stack:** ansible-core 2.22 on the laptop; collections `ansible.posix` 2.2.2, `community.general` 14.0.1 (pinned in `requirements.yml`); Ubuntu 24.04; docker-ce + compose plugin from Docker's apt repo; nginx, restic, fail2ban from Ubuntu's archive; certbot with the Cloudflare DNS plugin for real domains; Multipass for the local test VM.

**Spec:** Abel's brief of 2026-11-28 (session), `docs/TODO.md` on PR #78 ("Production infra"), `deploy/droplet/README.md`, `docs/deploy-prep.md`, `~/Desktop/Projects/pertamina/testing/RENCANA-PINTU-DEVICE.md`.

## Research: R2 bucket lock and restic (2026-11-28)

- R2 has **bucket locks**, not S3 Object Lock (no `x-amz-object-lock-*` headers, no governance/compliance modes). A rule is a prefix plus a condition: `Age` (seconds), a date, or `Indefinite`. A locked object refuses DELETE and overwrite (HTTP 409 `ObjectLockedByBucketPolicy`; multi-delete answers 200 with that code per key). Lock rules beat lifecycle rules; a locked bucket cannot be emptied. Set by `PUT /accounts/{id}/r2/buckets/{bucket}/lock` (replaces the whole rule set) or `wrangler r2 bucket lock`. No plan restriction is documented. ([bucket locks](https://developers.cloudflare.com/r2/buckets/bucket-locks/))
- Tokens: **Object Read & Write** reads, writes and lists objects of chosen buckets; editing bucket configuration (locks) needs **Admin Read & Write**. ([R2 tokens](https://developers.cloudflare.com/r2/api/tokens/))
- restic on R2: `s3:https://<account>.r2.cloudflarestorage.com/<bucket>/<prefix>`, `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY`, region `auto` (`AWS_DEFAULT_REGION=auto`; Cloudflare: "required by the SDK but not used by R2"). ([aws-cli on R2](https://developers.cloudflare.com/r2/examples/aws/aws-cli/))
- restic has no object-lock support: every run writes and deletes `locks/`, and `forget --prune` deletes packs. An **age** lock does not protect a deduplicated repo (today's snapshot still points at old packs, which lose their lock first). Real protection is an **indefinite** lock on everything except `locks/`, with pruning done by someone holding an Admin token who lifts the lock briefly. ([restic forum](https://forum.restic.net/t/any-way-to-get-restic-to-work-with-s3-object-locking-or-a-read-only-key/6858))
- **Decision for this PR:** no lock automation. The server runs `forget --prune` itself with retention 14 daily / 8 weekly / 6 monthly, against any restic repository (a local folder in the test, R2 later). The lock model (indefinite lock + monthly prune from the laptop vs. this simple mode) is decided by Abel before real data, once the bucket exists and can be tested; it is listed in the PR body. Code that cannot be tested today is not written.

## Global Constraints

- Never touch `autoerpprod` (sawit) or demo-bpt. No inventory in this PR names them; no deploy. Tests run only in a local Multipass VM.
- Branch `infra/ansible-bptauto` from `main` (worktree `../bpt-infra`). PR #68 is not needed: a dedicated server uses the compose file's fixed `127.0.0.1:8090`.
- App in `/opt/bpt` (Abel 2026-11-18), owner `deploy:deploy`, mode 0750. Compose project `bpt`.
- Image `ghcr.io/delta-anugrah/bpt:vX.Y.Z`, exact tag; never built on a server. Test only: `app_image_arsip` (a local `docker save` tar) is loaded instead of a pull, because the published image is amd64-only and the VM on this Mac is arm64.
- Every container keeps the compose file's `mem_limit` and `oom_score_adj`; after every `up -d`: `docker compose rm -f configurator`.
- No secret in git or on a command line: secrets live in a gitignored vault file (`*.vault.yml`), `vault.example.yml` is committed; secrets land on the server as 0600 files; `no_log: true` on every task that handles one. The MariaDB root password is generated on the server and never leaves it.
- Ansible never sets Administrator's or the developer's password and never sets `bpt_mode`: Abel runs `make setup-cloud` after the playbook (`docs/deploy-prep.md`).
- ufw: deny incoming except 22 (from `dasar_ssh_izin`), 80, 443. Docker publishes only on 127.0.0.1, so it does not bypass ufw.
- Replication gate stays off (on-prem pending).
- Repo text in English; script output in Indonesian, professional wording.

## Review Focus

1. **SSH lock-out when sshd is hardened**: the drop-in is validated with `sshd -t`, ssh is reloaded (never restarted), and only after a task proves `deploy` logs in by key. Test: `periksa-dasar.sh` logs in as `deploy` after the run, and root and password logins are refused.
2. **A bad nginx render leaves nginx broken**: write inside block/rescue, `nginx -t`, restore the previous files and fail on error. Test: run with `-e app_uji_rusak=true`; play fails, `nginx -t` ok, site file sha256 unchanged.
3. **Backup "succeeds" but restores nothing** (empty dump, missing `site_config.json` and its `encryption_key`, wrong site): the restore test loads the dump into a throwaway MariaDB and compares `tabUser` and `tabFile` counts with the live site (restored > 0 and ≤ live), and checks `site_config.json` has `encryption_key`. Test: `periksa-cadangan.sh`.
4. **Second run changes things** (generated passwords regenerated, site recreated, certificates reissued): every generating task is `creates:`/read-guarded. Test: second `site.yml` run reports `changed=0`.
5. **Lost restic password = no restore**: the repo is encrypted; the password exists only in the vault and on the server. Test: `restic snapshots` without the password fails; the README says to keep it in the team password manager plus one offline copy.

---

### Task 1: Skeleton, test VM and the `dasar` role

**Files:**
- Create: `deploy/ansible/{ansible.cfg,requirements.yml,site.yml,vault.example.yml,README.md}`, `deploy/ansible/inventories/contoh/{hosts.yml,group_vars/all/vars.yml}`, `deploy/ansible/roles/dasar/{defaults,tasks,handlers,templates}/…`, `deploy/ansible/uji/{vm.sh,periksa-dasar.sh}`
- Modify: `.gitignore` (`deploy/ansible/**/*.vault.yml`, `deploy/ansible/inventories/uji/`)

**Interfaces (produces):**
- `site.yml`: play `hosts: all`, roles `dasar` then `app` (tags `dasar`, `app`).
- Variables: `dasar_users` (list of `{nama, kunci: [pubkey…]}`), `dasar_sandi_hash` (vault, sha512 crypt for sudo), `dasar_ssh_izin` (default `["0.0.0.0/0", "::/0"]`), `pantau_webhook` (vault, Discord-style JSON; empty = journal only).
- `uji/vm.sh naik|turun`: Multipass VM `bpt-infra-uji` (Ubuntu 24.04, 4 CPU, 6G, 40G), writes `inventories/uji/hosts.yml` (gitignored) with its IP, user `ubuntu`, and a throwaway vault. Never touches other VMs.

- [ ] **Step 1:** Write `uji/periksa-dasar.sh <ip>` (read-only, as `deploy`): ufw active, default deny incoming, only 22/80/443; `sshd -T` has `permitrootlogin no`, `passwordauthentication no`, `kbdinteractiveauthentication no`; password and root logins refused; `fail2ban-client status sshd` ok; `docker version` as `deploy`; `unattended-upgrades` enabled; `bpt-pantau.timer` active; `ss -tln` listens publicly only on 22/80/443.
- [ ] **Step 2:** `uji/vm.sh naik`, run `periksa-dasar.sh`: fails.
- [ ] **Step 3:** Implement `dasar` in lock-out-safe order: users + keys + sudo (password), Docker (official repo; `daemon.json` log rotation 20m × 3), unattended-upgrades, fail2ban (`sshd` jail, systemd backend, `bantime 1h`, `maxretry 5`), ufw, ping as `deploy`, then the sshd drop-in `/etc/ssh/sshd_config.d/10-bpt.conf` (`validate: sshd -t -f %s`, reload handler). Monitor `/usr/local/bin/bpt-pantau` + timer every 5 min: disk > 85 %, available RAM < 300 MB, a container not running (except `*configurator*`); one alert per condition per hour (state in `/var/lib/bpt-pantau`).
- [ ] **Step 4:** First run as `ubuntu`, then as `deploy -K`: `periksa-dasar.sh` passes; second run `changed=0`.
- [ ] **Step 5:** Commit `feat(ansible): skeleton, test VM and the dasar role`.

### Task 2: Role `app`: stack, site, certificates, nginx

**Files:** `deploy/ansible/roles/app/{defaults,tasks,handlers,templates,files}/…` (tasks `stack.yml`, `situs.yml`, `sertifikat.yml`, `nginx.yml`), `deploy/ansible/roles/app/files/wizard_id.py`, `deploy/ansible/uji/periksa-app.sh`.

**Interfaces:**
- Variables: `bpt_dir` (`/opt/bpt`), `bpt_image`, `app_image_arsip` (test only), `bpt_situs`, `bpt_perangkat_host`, `app_company`, `app_abbr`, `app_sertifikat` (`letsencrypt` | `sendiri`; `sendiri` = self-signed, test only), vault `vault_cloudflare_dns_token`, `vault_ghcr_token` (optional), `vault_perangkat_gerbang` (48 hex), local paths `app_ca_perangkat_bundle`, `app_perangkat_rantai`, `app_perangkat_crl` (from `tools/ca_perangkat.sh`).
- Produces: compose project `bpt` on `127.0.0.1:8090`; site `bpt_situs` (erpnext + bpt, Indonesian wizard, scheduler on, `host_name`, `bpt_perangkat_gerbang`, `bpt_ca_perangkat`); `/etc/nginx/sites-available/bpt.conf`; includes in `/etc/nginx/bpt/`; certificate folders `{{ app_sertifikat_dir }}/<name>/{fullchain,privkey}.pem`.
- `wizard_id.py`: run in the bench `sites` folder with env `SITE`, `COMPANY`, `ABBR`; prints `wizard sudah selesai` or `wizard selesai` (same body as `tools/lokal.sh`'s heredoc).

- [ ] **Step 1:** Write `uji/periksa-app.sh <ip> <situs> <perangkat_host> <ca folder>`: all compose services running, no configurator; `https://<situs>/login` 200 with `v<__version__>`; `/api/method/bpt.perangkat.lapor` on the main vhost 404; `Authorization: Basic x` 403; device host: unknown path 404, `GET aktivasi` 403, `lapor` without a client certificate 403 from nginx, `lapor` with `klien-uji` passes nginx (answer from Frappe, not nginx's page), `klien-liar` refused; `nginx -t` ok; installed `bpt.conf` equals a local render (sha256); `.env` 0600, `{{ bpt_dir }}` 0750 `deploy:deploy`, `perangkat-gerbang.conf` 0600.
- [ ] **Step 2:** Run it: fails.
- [ ] **Step 3:** `stack.yml`: dir, compose file copied from `deploy/droplet/docker-compose.yml`, `.env` (0600) from a template with `MARIADB_ROOT_PASSWORD` kept from the existing file or generated once; image load (test) or pull; `up -d`; `rm -f configurator`.
- [ ] **Step 4:** `situs.yml`, each step read-guarded: `bench new-site` (`--mariadb-user-host-login-scope="%"`, admin password random and never kept), `install-app erpnext`, `wizard_id.py`, `install-app bpt`, `migrate`, `host_name`, `enable-scheduler`, gate secret and CA bundle through 0600 files in the sites volume.
- [ ] **Step 5:** `sertifikat.yml`: `sendiri` = `openssl req -x509` per name (`creates:`); `letsencrypt` = certbot DNS-01 with `/etc/letsencrypt/bpt-cloudflare.ini` 0600, deploy hook `nginx -t && systemctl reload nginx`. Both modes provide `options-ssl-nginx.conf` and `ssl-dhparams.pem`, which `render.py utama` includes.
- [ ] **Step 6:** `nginx.yml`: render `utama` + `perangkat` on the control machine, `cloudflare.conf` from `deploy/nginx/cloudflare-ips.txt`, includes; block/rescue apply (Review Focus 2), reload never restart; default site removed.
- [ ] **Step 7:** Full `site.yml`; `periksa-app.sh` passes; the broken-render case passes; second run `changed=0`.
- [ ] **Step 8:** Commit `feat(ansible): app role, stack, site, certificates and nginx`.

### Task 3: Backups and the monthly restore test

**Files:** `deploy/ansible/roles/app/tasks/cadangan.yml`, templates `bpt-cadangan.sh.j2`, `bpt-uji-pulih.sh.j2`, units `bpt-cadangan.{service,timer}`, `bpt-uji-pulih.{service,timer}`, `deploy/ansible/uji/periksa-cadangan.sh`.

**Interfaces:**
- Variables: `cadangan_repo` (restic repository string; test `/var/backups/bpt-restic`), vault `vault_restic_password`, `vault_cadangan_env` (dict, e.g. `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_DEFAULT_REGION: auto`).
- Server: `/etc/bpt/restic.env` and `/etc/bpt/restic.pass` (0600 root); `/usr/local/bin/bpt-restic` (restic with that env, for a person restoring by hand).
- Retention: `--keep-daily 14 --keep-weekly 8 --keep-monthly 6`.

- [ ] **Step 1:** Write `uji/periksa-cadangan.sh <ip>`: `systemctl start bpt-cadangan` exits 0; latest snapshot holds the dump, `site_config.json`, `private/files`, `public/files` (not `.env`: its DB root password is per server); a new private file appears in the next snapshot; `systemctl start bpt-uji-pulih` exits 0 and its journal says `uji pulih: lulus`; with 20 fake old snapshots `forget` leaves the 14/8/6 shape; without the password `restic snapshots` fails.
- [ ] **Step 2:** Run it: fails.
- [ ] **Step 3:** restic from apt; `restic init` guarded by `restic cat config`.
- [ ] **Step 4:** `bpt-cadangan.sh` (timer daily 01:30 Asia/Jakarta, `Persistent=true`, idle IO): `flock`; `bench --site … backup` in `backend`; newest `*-database.sql.gz` by name; `restic backup` from the sites volume's host path; `forget --prune` with the retention; delete server dumps older than 2 days; alert via `pantau_webhook` on failure.
- [ ] **Step 5:** `bpt-uji-pulih.sh` (timer monthly, day 3, 04:30): refuse under 700 MB available; `restic check --read-data-subset=5%`; restore latest to `mktemp -d`; `mariadb:11.8.9` with `--memory 400m`, no port; load dump; compare counts; `encryption_key` present; file count > 0 when the live site has files; `trap` cleanup; alert on result.
- [ ] **Step 6:** Run the role and `periksa-cadangan.sh`: passes; second run `changed=0`.
- [ ] **Step 7:** Commit `feat(ansible): restic backups and the monthly restore test`.

### Task 4: Docs, review, PR

**Files:** `deploy/ansible/README.md` (first run, update, restore onto a new server, R2 notes, lost password), `deploy/droplet/README.md` and `docs/deploy-prep.md` (point to Ansible for new servers), `CLAUDE.md` (Tools line), `.claude/rules/tools.md`, skill `.claude/skills/ansible-bptauto/SKILL.md` (`disable-model-invocation: true`).

- [ ] **Step 1:** Write the docs; `docs-sync` and `docs-sweep`; fix findings.
- [ ] **Step 2:** Code review of the branch; fix findings; rerun the three `periksa-*` scripts.
- [ ] **Step 3:** `uji/vm.sh turun`.
- [ ] **Step 4:** PR `feat(ansible): bptauto cloud infra (dasar + app roles, restic backups)`, `--assignee marcoabelz --reviewer supportusahaai`; no co-authored lines.
