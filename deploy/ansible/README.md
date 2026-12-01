# bptauto cloud server (Ansible)

One playbook builds a bptauto cloud server from a bare Ubuntu 24.04 host, the same way every time. It does not deploy
anywhere by itself: it runs only against the inventory you give it. Never point it at the sawit server (`autoerpprod`)
or demo-bpt; those keep their own setup (`deploy/droplet/README.md`).

| Role | What it owns |
|---|---|
| `dasar` | The host: ufw (22 from `dasar_ssh_izin`, 80, 443, nothing else), SSH by key only (no root, no password), fail2ban (sshd), Docker from Docker's repo (log rotation 20m × 3), the operator account (`deploy`, sudo with a password), security updates, and `bpt-pantau` (every 5 min: disk > 85 %, available RAM < 300 MB, a container not running; alerts to a Discord webhook). |
| `app` | `/opt/bpt` (the `deploy/droplet/docker-compose.yml` stack, project `bpt`, `127.0.0.1:8090`), the site (erpnext + bpt, Indonesian wizard, scheduler, `host_name`, the Pintu Device secret and CA), certificates (Let's Encrypt by Cloudflare DNS-01), bpt's own nginx file `/etc/nginx/sites-available/bpt.conf` (the main vhost and the Pintu Device host from `deploy/nginx/render.py`) with its includes in `/etc/nginx/bpt/`, and the backups (restic, daily, plus a monthly restore test). |

What it never does: set Administrator's or the developer's password, or `bpt_mode`. After the first run, Abel runs
`make setup-cloud` (`docs/deploy-prep.md`, Data and users), which asks for those passwords at the end. The
replication gate (on-prem) is not installed: on-prem is pending.

## First run on a new server

On the laptop (control machine), from `deploy/ansible/`:

```bash
ansible-galaxy collection install -r requirements.yml
cp -R inventories/contoh inventories/<server>          # fill hosts.yml and group_vars/all/vars.yml
cp vault.example.yml inventories/<server>/group_vars/all/rahasia.vault.yml   # fill it, then:
ansible-vault encrypt inventories/<server>/group_vars/all/rahasia.vault.yml
```

1. DNS (Cloudflare): `bpt_situs` **Proxied**, `bpt_perangkat_host` **DNS only** (mTLS ends at our nginx), both to the
   server. The Cloudflare token in the vault needs only Zone DNS Edit on that domain (certbot DNS-01).
2. The device CA on the offline laptop (`deploy/droplet/README.md`, CA perangkat); point `app_ca_perangkat_bundle`,
   `app_perangkat_rantai` and `app_perangkat_crl` at its three files.
3. First run, as root on a fresh droplet (the operator account does not exist yet):
   `ansible-playbook -i inventories/<server> site.yml -e ansible_user=root --ask-vault-pass`.
   It refuses root SSH at the end, after `deploy` has logged in by key.
4. Every later run: `ansible-playbook -i inventories/<server> site.yml -K --ask-vault-pass` (as `deploy`). Look
   first with `--check --diff`.
5. `make setup-cloud` on the server (`docs/deploy-prep.md`), then sign in once.

A second run with nothing changed reports `changed=0`; anything else is worth reading before you go on.

## New version

Set `bpt_image` to the new tag in the inventory and run the playbook. It pulls the image (only when missing), restarts
the stack, runs `bpt-cadangan` (a backup) and then `migrate` once per image (it remembers the last in
`/opt/bpt/.dimigrasi`), and restarts the web processes (gunicorn otherwise keeps serving deleted assets,
`deploy/droplet/README.md`). Rollback: the previous tag plus that backup (`sudo bpt-restic snapshots`).

## nginx

`deploy/nginx/render.py` runs on the laptop (it reads the method tables from `bpt/*.py`), so nothing but the rendered
text goes to the server. The file and its include folder are applied as one unit: if `nginx -t` fails, the previous
files come back and nginx is not reloaded (the play fails). nginx is reloaded, never restarted. Ubuntu's default
site is removed. Cloudflare's ranges come from `deploy/nginx/cloudflare-ips.txt`. Desk's vhost is rendered `--tls13`
(TLS 1.3 only): the device host shares port 443 and nginx takes the TLS versions from the port's default server, Desk's;
the demo droplet keeps certbot's options.

## Backups

- Daily at 01:30 WIB (`bpt-cadangan.timer`): `bench backup` (database), then restic stores that dump,
  `site_config.json` (its `encryption_key` decrypts stored secrets: no restore works without it), `private/files` and
  `public/files`. Then `forget --prune` with 14 daily, 8 weekly and 6 monthly (grouped by host and tag, since the
  dump's name changes daily). Dumps older than 2 days are removed from the server.
- Monthly, the 3rd at 04:30 WIB (`bpt-uji-pulih.timer`): `restic check` of 5 % of the data, restore of the latest
  snapshot into a temporary folder, its dump loaded into a throwaway MariaDB 11.8.9 (400 MB, no network), `tabUser` and
  `tabFile` compared with the live site, `encryption_key` checked. Refused under 700 MB of available RAM. The result,
  pass or fail, goes to the webhook: a month without a message means it did not run.
- A failure of either alerts through `bpt-pantau` (webhook `pantau_webhook`).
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
  laptop with an Admin token that lifts the lock briefly. That is not built: decide it once the bucket exists.
  Today the server prunes itself (works with any repository, no lock).

## Restore onto a new server

1. Run the playbook on the new server (same inventory values, its own address).
2. `sudo bpt-restic restore latest --target /var/tmp/pulih` (the new server has the same repository settings).
3. Copy the dump into the sites volume and restore it:
   `docker compose exec backend bench --site <site> restore <dump> --db-root-password ...` (the root password is in
   `/opt/bpt/.env`; type it, never paste it into a shared log), then put the old `site_config.json` keys back,
   at least `encryption_key`, and the `private/files` and `public/files` folders (owner 1000:1000).
4. `bench --site <site> migrate`, restart the stack.
5. After a cloud restore: delete the Redis keys `bpt_replikasi_kursor:*` (`docs/deploy-prep.md`, Replication).

## Local test (Multipass)

Everything is tested in a throwaway Multipass VM on the laptop, never on a server:

```bash
deploy/ansible/uji/vm.sh naik     # VM bpt-infra-uji + key, inventory, test vault, device CA, image tar in ~/.cache/bpt-infra-uji
U=~/.cache/bpt-infra-uji
cd deploy/ansible
ansible-playbook -i $U/hosts.yml -e @$U/rahasia.yml site.yml                       # first run (as ubuntu)
sed -i '' 's/ansible_user: ubuntu/ansible_user: deploy/' $U/hosts.yml
ansible-playbook -i $U/hosts.yml -e @$U/rahasia.yml -e ansible_become_password=$(cat $U/sandi-deploy) site.yml   # rerun: changed=0
IP=$(uji/vm.sh ip)
uji/periksa-dasar.sh $IP $U/kunci $U/sandi-deploy
uji/periksa-app.sh $IP $U/kunci $U/sandi-deploy bpt.uji.test perangkat.uji.test $U/ca-perangkat
uji/periksa-cadangan.sh $IP $U/kunci $U/sandi-deploy bpt.uji.test
deploy/ansible/uji/vm.sh turun    # delete the VM and ~/.cache/bpt-infra-uji
```

`periksa-app.sh` also runs, on the real stack with Desk and the Pintu Device host sharing port 443 (2026-12-01): each
SNI name gets its own certificate, TLS 1.2 to either name fails at the handshake and 1.3 passes (nginx 1.24 takes
the TLS versions from Desk's block, the port's default server, so Desk is rendered `--tls13` too: it found the device
host taking TLS 1.2 before; Cloudflare reaches the origin over TLS 1.3). The script needs a curl built on OpenSSL
(`brew install curl`, keg-only; `CURL` overrides it): macOS's own curl has no TLS 1.3, so it cannot reach this
server at all. Then the nginx
checks of `tools/uji_gerbang_perangkat.sh` that need no echo upstream (an expired certificate, other paths, `cmd`/`sid`
queries, GET/PUT, a 2 MB body) and last the rate limits (wait a minute before a rerun). The forged-header checks need
nginx's echo: they are covered by the installed `bpt.conf` equalling the local render that script tested.

The VM uses `bpt:local` (a `make up` image, arm64) because the published image is amd64-only; self-signed
certificates (`app_sertifikat: sendiri`) and a local restic folder stand in for Let's Encrypt and R2. Not covered by
the local test: the image pull from GHCR, Let's Encrypt, R2, and the webhook.
The broken-nginx rollback: `-e app_uji_rusak=true` must fail the play with nginx still passing `nginx -t` and
`bpt.conf` unchanged.
