---
name: vpn-headscale
description: Builds, updates or uses the Headscale VPN server (droplet bptauto-vpn, vpn.smagri.id) with the Ansible playbook in deploy/vpn (roles dasar without Docker and headscale), runs its local Multipass test, or joins or removes a device (PC SPBE, PC BPT, a developer laptop). Use when asked about the VPN server, its config, remote access to a site PC, or a pre-auth key. Not for the bptauto cloud or demo servers (/ansible-bptauto).
argument-hint: "[uji | jalankan | perangkat]"
disable-model-invocation: true
---

# VPN server (Headscale)

The runbook is `deploy/vpn/README.md`. Read it first. This skill sums up what is on the server, where each setting
lives, and the order of the steps and where to stop.

## What it is

| Item | Value |
| --- | --- |
| Droplet | `bptauto-vpn`, DigitalOcean SGP1, Ubuntu 24.04, 1 vCPU / 1 GB, $6/mo, project BPT Auto, no DO backup (Abel 2026-12-16) |
| Name | `vpn.smagri.id`, Cloudflare A record, **DNS only** (Cloudflare's proxy cannot carry Tailscale's protocol or STUN) |
| Laptop shortcut | `ssh bptautovpn` (`~/.ssh/config`): `User root` until the first playbook run, then `User abel` |
| Software | Headscale `.deb` from GitHub, version and SHA-256 pinned in `roles/headscale/defaults/main.yml` |
| Ports | 22 SSH (key only, fail2ban), 80 Let's Encrypt HTTP-01, 443 Headscale, 3478/udp STUN |
| Data | `/var/lib/headscale/`: `db.sqlite` (users, nodes, keys), `noise_private.key`, `derp_server_private.key`, `cache/` (certificate) |
| Config | `/etc/headscale/config.yaml` and `policy.hujson`, written by Ansible from `roles/headscale/templates/`. Never edit them on the server: the next run overwrites them |

Settings in `config.yaml.j2`, and why each one is set that way:

- `listen_addr 0.0.0.0:443` with Let's Encrypt (`headscale_sertifikat: letsencrypt`); Headscale renews the
  certificate itself. `sendiri` is a self-signed certificate for the VM test only.
- `derp.server.enabled` with `urls: []`: we run our own relay and never use Tailscale's DERP servers.
- `node.expiry: 0`: a site PC's key never expires, because nobody is on site to log it in again.
- `dns.override_local_dns: false`: a PC keeps its own DNS (spbe-gate resolves its LAN itself). MagicDNS names are
  `<device>.vpn.bptauto`.
- `database.type: sqlite`: Headscale's own recommendation. PostgreSQL is in maintenance mode.
- `taildrop: false`, `logtail: false`, `disable_check_updates: true`: no file sending, nothing reported to outside
  servers.
- Metrics (9090) and gRPC (50443) listen on 127.0.0.1 only.

Policy (`policy.hujson.j2`): denied unless allowed. `group:developer` (the `headscale_developer` list) reaches
everything (`*:*`). `group:teknisi` (the `headscale_teknisi` list) opens only SSH on the site PCs. User `pc` has no rule, so a PC reaches no other PC and no developer. Tablets are not on the VPN:
a developer reaches one through its site's mini PC (SSH tunnel, then RustDesk by direct IP).

Variables live in `inventories/bptauto-vpn/` (gitignored; the address and domain stay out of git). The vault
`group_vars/all/rahasia.vault.yml` holds only `dasar_sandi_hash` and `pantau_telegram_token`, which is empty while the
Telegram bot is on hold.

## Rules

- A real run only with Abel's OK for that run. Show `--check --diff` first, then run.
- Passwords (sudo hash, vault) are typed by Abel in his own terminal. Prepare the command in a code block, never
  run it with the secret.
- A pre-auth key is single-use and short-lived (`--expiration 30m`, never `--reusable`): whoever holds it can put a
  device on our VPN. Give it only to the person who is installing the device, and never put it in a log, a commit or
  a ticket.
- Deleting a node or a user cuts that device off. Ask before doing it.
- Shell commands simple, one per call; in subagent briefs too.

## `uji`: local test

Follow `deploy/vpn/README.md`, "Test locally first": `uji/vm.sh naik`, the first run as `ubuntu`, a rerun with
`changed=0`, `uji/periksa-dasar.sh` once (a second run trips fail2ban: recreate the VM), and `uji/klien.sh naik`
(four client VMs: the developer reaches the PC, the PC reaches nobody, the relay only port 8554, the technician only SSH, only our own DERP relay). Clean up with
`uji/klien.sh turun` and `uji/vm.sh turun`.

## `jalankan`: the real server

1. The first time only: Abel fills in `dasar_sandi_hash` and runs `./isi-vault.sh inventories/bptauto-vpn "[BPT Auto VPN]"`.
2. `--check --diff`, show the summary, and wait for the OK. The very first run on a blank droplet
   (`-e ansible_user=root`) cannot be checked: check mode stops at the first missing package or account. Its
   preview is a fresh-VM run (`uji`).
3. Run the playbook. After the first run, change the shortcut to `User abel`.
4. Check: `curl -s https://vpn.smagri.id/health` answers `{"status":"pass"}`, `ssh bptautovpn sudo headscale users list`
   lists the developers and `pc`, and a rerun shows `changed=0`.

New Headscale version: change `headscale_versi` and both `headscale_sha256` values from the release's
`checksums.txt` (`gh release download v<ver> -R juanfont/headscale -p checksums.txt -O -`). Read the release notes
for config changes, test in the VM, then run on the real server.

## `perangkat`: devices

The README's "Devices" section: make a key for user `pc` (a site PC) or for the developer's own user (a laptop), run
`tailscale up --login-server https://vpn.smagri.id --authkey <key> --hostname <site code> --accept-dns=false` on the
device, and check that it shows in `headscale nodes list`. To remove one: `headscale nodes delete -i <id>`, after
Abel's OK.

Not built yet (`docs/TODO.md`, remote access): joining the PC from `install.sh`, the Bengkel page's PC info and
SSH-command copy button, and RustDesk on the tablet.
