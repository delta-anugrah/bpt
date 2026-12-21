---
name: ansible-bptauto
description: Builds or updates a bptauto cloud server with the Ansible playbook in deploy/ansible (roles dasar and app, plus live for the gate CCTV relay; restic backups), or runs its local test in a Multipass VM. Use when asked to set up, update, back up or restore the bptauto cloud server, or to test the playbook. Also the demo's own droplet (inventories/bptauto-demo). Never for the sawit server (autoerpprod) or the shared smagri droplet.
argument-hint: "[uji | <inventory name>]"
disable-model-invocation: true
---

# bptauto cloud server (Ansible)

The runbook is `deploy/ansible/README.md`; read it first. This skill only fixes the order and the stops.

## Rules

- Never run it against `autoerpprod` (sawit) or the shared smagri droplet (it serves demo-bpt until DNS moves),
  whatever the inventory says. Stop and ask if a host looks like one of them. The demo's own droplet
  (`inventories/bptauto-demo`) is allowed.
- A real server only with Abel's explicit OK for that run. Show `--check --diff` first, then run.
- Secrets live in `inventories/<server>/group_vars/all/rahasia.vault.yml` (ansible-vault). Never print them, never put
  them on a command line, never commit the file.
- Ansible never sets Administrator's or the developer's password: Abel runs `pasang_server.sh cloud` on the server after the first run (README.md step 6; no repo or make there).
- Shell commands simple, one per call (no `$(...)` chains that trigger a permission prompt); in subagent briefs too.

## Local test (`uji`)

1. `deploy/ansible/uji/vm.sh naik` (`UJI_CPU=1 UJI_RAM=2G` for the demo's 2 GB size; VM `bpt-infra-uji`, state in `~/.cache/bpt-infra-uji`; needs a local arm64
   `bpt:local` image from `make up`).
2. First run with `-e ansible_user=ubuntu` (like root on a droplet; the inventory already says `deploy`), then rerun
   as deploy: `changed=0` expected. Then an upgrade rerun with a second local tag (README.md, Local test).
3. `uji/periksa-dasar.sh`, `uji/periksa-app.sh` (7th argument `$U/klien-desk`, the test client CA standing in for
   Cloudflare's origin-pull CA), `uji/periksa-cadangan.sh`: every line `ok` (`periksa-app.sh` needs a curl built on OpenSSL, `brew install curl`, else it exits 2: the server is TLS 1.3 only; it ends with the rate limits: wait a minute before rerunning it).
4. The rollback case: `-e app_uji_rusak=true` must fail with `nginx -t` still ok and `bpt.conf` unchanged.
5. Role `live` (the gate CCTV relay, off unless `live_aktif`) runs alone in its own small VM, not `bpt-infra-uji`:
   `--tags live` twice (`changed=0`), then `uji/periksa-live.sh` (README.md, Local test, the role `live` paragraph).
6. `deploy/ansible/uji/vm.sh turun`. Report each result with its output; a check not run is "not tested".

## Real server

1. Inventory from `inventories/contoh`, vault from `vault.example.yml` (README.md, First run). Abel fills it with
   `isi-vault.sh` in their own terminal (hidden prompts, clipboard); never run it, never ask for the values in chat.
2. DNS, device CA, R2 bucket and token (not for a local `cadangan_repo`, the demo), the Telegram alert bot's token and the group's chat id, the GHCR classic token of `vault_ghcr_user` and `app_le_email` ready (README.md); the restic password stored in the team password manager
   and one offline copy before the first backup. Cloudflare SSL/TLS Full (strict) and Authenticated Origin Pulls ON
   before the first run: Desk's 443 requires Cloudflare's client certificate (`app_klien_ca`); with AOP off Desk
   answers every visitor 400.
3. `--check --diff`, Abel's OK, run, then `sudo systemctl start bpt-cadangan` and `sudo systemctl start bpt-uji-pulih`
   on the server and read their journal; skip `bpt-uji-pulih` where the inventory sets `cadangan_uji_pulih: false`
   (the 2 GB demo, `inventories/bptauto-demo`: it refuses under 700 MB and alerts; its recovery plan is a rebuild,
   `deploy/droplet/README.md`, Rebuild the demo).
4. `tools/pasang_server.sh cloud` on the server with `BENCH_CMD` (README.md step 6), in Abel's own terminal (hidden
   password prompts); never run by Claude.
