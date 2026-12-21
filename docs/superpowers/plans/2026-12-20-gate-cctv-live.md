# Gate CCTV Live View Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A "CCTV Gate" Desk page on BPT Auto cloud that plays an SPBE gate camera live, only while someone watches,
for System Manager, Pertamina and Pertamina MOR (its own MOR).

**Architecture:** bpt issues a short-lived ES256 JWT per camera path; a MediaMTX relay on the cloud verifies it
against bpt's JWKS, serves HLS on `live.<domain>` (DNS only, not proxied by Cloudflare) and pulls on demand over
Headscale from a MediaMTX on the PC SPBE, which pulls the camera on the device LAN and transcodes HEVC to H.264.

**Tech Stack:** Frappe (bpt app, PyJWT + cryptography from Frappe's env), hls.js (npm, pinned), MediaMTX (pinned
binary + checksum), ffmpeg (Ubuntu package on the PC), Tailscale client + Headscale policy, Ansible, nginx, certbot
DNS-01 (like the Pintu Device name).

**Spec:** `docs/superpowers/specs/2026-12-20-gate-cctv-live-design.md`

## Global Constraints

- Three repos: bpt (Tasks 1-5), spbe-gate `deploy/pc-spbe/` from `origin/dev` (Task 6), agen-lokasi `install.sh`
  from `origin/main` (Task 7). Each task on its own branch in that repo; PRs with assignee `marcoabelz`, reviewer
  `supportusahaai`, no Claude attribution, English.
- The camera password and the PC's relay secret never appear in argv, env files other services read, logs, URLs,
  the repo or chat. Typed with a hidden prompt; files 0600 owned by the MediaMTX user.
- No video through Cloudflare's proxy. `live.<domain>` is DNS only.
- Nothing recorded on the cloud. Streams only while a viewer is connected (`sourceOnDemand: yes` on both hops).
- Indonesian UI text, no `__()`. No error dialog on the page (`.claude/rules/blokir.md`).
- Token lifetime 600 s; path claim exactly `spbe/<KODE>/<kamera>`; read only.
- Test locally first, then merge, then deploy. No `_check` that writes on a server.
- bpt: DocType/page JSON edited by hand with `modified` bumped; bump `bpt/__init__.py` `__version__` in the feature PR.
- Restart `bench start` after `hooks.py` changes (none planned).

## Review Focus

- A Pertamina MOR user asks for an SPBE of another MOR (or a code that does not exist): refused, nothing logged as
  a view, same text as "no camera". Test in Task 1.
- A token for `spbe/UJBS/gate` used on `spbe/OTHER/gate`, or after 600 s: the relay answers 401. Test in Task 3.
- The camera is off or the PC is offline: the page shows "Kamera tidak terjangkau" within ~15 s, no dialog, and the
  gate keeps working. Test in Task 3 (fake camera stopped) and Task 8.
- The viewer closes the tab: the PC stops pulling the camera within `sourceOnDemandCloseAfter` (10 s). Test in Task 3.
- Setelan Akses `cctv` switched off for Pertamina while a viewer has a token: no new token; the current one dies at
  expiry (accepted, at most 600 s). Test in Task 1 (no new token).

---

### Task 1: `bpt/cctv.py`, tokens and keys

**Files:**
- Create: `bpt/cctv.py`
- Create: `bpt/patches/cctv_kunci.py`; Modify: `bpt/patches.txt`
- Modify: `bpt/setup.py` (`ensure_setup` calls `cctv.pastikan()` after `akses.pastikan`)

**Interfaces:**
- Consumes: `peran.lingkup_spbe(user)`, `akses.boleh(fitur)`, `replikasi.mode()` (or the existing mode helper),
  site config `bpt_cctv_url` (e.g. `https://live.example.com`), `bpt_cctv_kamera` (`{"UJBS": ["gate"]}`).
- Produces:
  - `pastikan() -> None`: if site config `bpt_cctv_kunci` is missing, generate an EC P-256 private key and write
    its PEM to site config (Frappe's `update_site_config`). Idempotent.
  - `daftar() -> list[dict]` (whitelisted, GET): `[{"kode", "nama", "kamera": [str]}]` the user may watch.
  - `tiket(spbe: str, kamera: str = "gate") -> dict` (whitelisted, POST): `{"token", "url", "berlaku": 600}` with
    `url = f"{bpt_cctv_url}/spbe/{KODE}/{kamera}/index.m3u8"`; or `{"pesan": "<Indonesian text>"}` when refused.
  - `jwks() -> None` (whitelisted, `allow_guest=True`, GET): sets `frappe.response.update({"keys": [jwk]})` and
    returns None, so the body is a bare JWKS (no `message` wrapper). `kid` = first 16 hex of SHA-256 of the DER
    public key.
  - JWT claims: `iss` "bpt", `sub` user, `iat`, `exp` = iat + 600, and the MediaMTX permission claim
    `mediamtx_permissions: [{"action": "read", "path": "spbe/<KODE>/<kamera>"}]`.

Rules for `daftar`/`tiket`: allowed only in mode sumber, or tunggal with `bpt_cctv_url` set (dev); roles
System Manager, Pertamina, Pertamina MOR (Administrator too); `akses.boleh("cctv")`; the SPBE in
`lingkup_spbe(user)` (None = all; a MOR string = the gate row's `mor` equals it; anything else refused); the camera
listed in `bpt_cctv_kamera`. One refusal text for every scope miss: "Kamera tidak tersedia untuk Anda.". Each issued
token writes one line to `frappe.logger("bpt.cctv")`: user, SPBE, kamera, exp. Never the token.

- [ ] **Step 1: Write `_check()` in `bpt/cctv.py`** (pattern of the other `_check`s, rolled back), asserting with
  seed_demo's users and a throwaway `bpt_cctv_kamera = {"UJBS": ["gate"]}` set in `frappe.local.conf` only:
  - `pertamina` gets a token; decoding it with `jwks()`'s key gives path `spbe/UJBS/gate`, action `read`,
    `exp - iat == 600`.
  - `mor3` gets one for UJBS (MOR 3); a MOR 3 user with `bpt_mor` "MOR 1" gets `{"pesan": ...}`.
  - `operator.cnr`, `pemilik.smd`, Guest: refused. Unknown SPBE code and unknown camera: the same refusal text.
  - Setelan Akses `cctv` off for Pertamina (in the rolled-back transaction): refused.
  - Mode salinan (faked) and tunggal without `bpt_cctv_url`: refused.
  - `jwks()` body has `keys` and no private parts (`d` absent).
  - The `bpt.cctv` log line holds no part of the token.
- [ ] **Step 2: Run it, expect failure**
  Run: `bench --site bpt.localhost execute bpt.cctv._check` → FAIL (functions missing).
- [ ] **Step 3: Implement** the functions above; PyJWT `jwt.encode(..., algorithm="ES256", headers={"kid": kid})`;
  `jwt.algorithms.ECAlgorithm.to_jwk` for the JWK. Patch `cctv_kunci` just calls `pastikan()`.
- [ ] **Step 4: Run** `bench --site bpt.localhost migrate` then the check → PASS.
- [ ] **Step 5: Commit** `feat(cctv): live view tokens and JWKS`.

### Task 2: Setelan Akses `cctv`, the page and navigation

**Files:**
- Modify: `bpt/akses.py` (`FITUR["cctv"] = "CCTV Gate (live)"`, after `spbe_live`; add to `_PERTAMINA`; GRUP SPBE;
  `HALAMAN_FITUR["cctv-gate"] = {"cctv"}`)
- Create: `bpt/patches/akses_cctv.py` (copy the shape of `bpt/patches/akses_dokumen_spbe_edit.py`: switch `cctv`
  on for the roles whose default has it, on sites with stored rows); Modify: `bpt/patches.txt`
- Modify: `bpt/peran.py` (`METODE_FITUR["bpt.cctv."] = "cctv"`; `boot`'s Pertamina SPBE sidebar list adds
  `("cctv-gate", "cctv")`)
- Modify: `bpt/blokir.py` (`HALAMAN_MODE["cctv-gate"] = ("sumber", "tunggal")`, and its `_check` assertion)
- Create: `bpt/bpt/page/cctv_gate/{__init__.py, cctv_gate.json, cctv_gate.js}` (shape of `dokumen_spa_lo`)
- Create: `bpt/public/js/cctv_gate.bundle.js`; Modify: `package.json` (add `"hls.js"` pinned to one exact version)
- Modify: `bpt/workspace_sidebar/spbe.json` (item "CCTV Gate" after Dokumen SPA/LO, `modified` bumped)
- Create: `tools/cctv_desk.mjs` (Playwright, pattern of `tools/dokumen_desk.mjs`)

**Interfaces:**
- Consumes: Task 1's `daftar()`, `tiket(spbe, kamera)`.
- Produces: page route `/desk/cctv-gate`.

Page behaviour: a select of `daftar()` entries; on pick, `tiket` then hls.js with
`xhrSetup: (xhr) => xhr.setRequestHeader("Authorization", "Bearer " + token)`; renew the token 60 s before expiry
(reload the source with the new token); on `visibilitychange` hidden or page leave, `hls.destroy()`. States, exact
text: "Pilih SPBE", "Menghubungkan...", "Kamera tidak terjangkau" (hls.js fatal error or no fragment in 15 s, retry
button "Coba lagi"), "Tidak ada kamera yang bisa Anda lihat.", "Fitur ini hanya ada di BPT Auto cloud." (no
`bpt_cctv_url`). `{"pesan"}` answers show as page text. Browsers without MSE/ManagedMediaSource (`Hls.isSupported()`
false): "Browser ini tidak didukung. Pakai Chrome, Edge, atau Safari terbaru."

- [ ] **Step 1: Extend checks**: `peran._check` asserts Pertamina's SPBE sidebar items are
  `["spbe-live", "dokumen-spa-lo", "cctv-gate"]` and `operator.cnr`'s boot has no `cctv-gate`; `akses._check`
  passes with the new feature (it asserts every FITUR key in one GRUP); `blokir._check` with the new HALAMAN_MODE.
- [ ] **Step 2: Run** `bench --site bpt.localhost execute bpt.peran._check` → FAIL on the sidebar.
- [ ] **Step 3: Implement** the files above; `bench build --app bpt` (new bundle).
- [ ] **Step 4: Run** `bpt.peran._check`, `bpt.akses._check`, `bpt.blokir._check` → PASS; `node tools/cctv_desk.mjs`
  → as `pertamina` the page lists UJBS and shows "Menghubungkan..." then "Kamera tidak terjangkau" (no relay yet);
  as `operator.cnr` the route is not found; no dialog in either.
- [ ] **Step 5: Docs**: CLAUDE.md App map (one bullet for `bpt/cctv.py` + page), `.claude/rules/peran.md` Setelan
  Akses (26 features), run `docs-sync`. Bump `__version__`. Commit `feat(cctv): CCTV Gate page behind Setelan Akses`.

### Task 3: Local chain test (fake camera, PC MediaMTX, relay MediaMTX)

**Files:**
- Create: `deploy/live/relay.yml.j2` (the relay's MediaMTX config; Task 4 renders it, this task renders it locally)
- Create: `deploy/live/pc.yml.j2` (the PC's MediaMTX config; Task 6 copies it into spbe-gate)
- Create: `tools/cctv_lokal.sh` (starts the chain on the Mac in a `mktemp -d`, stops it on `turun`)

**Interfaces:**
- Consumes: Task 1's `jwks` URL on bpt.localhost, Task 2's page.
- Produces: the two config templates with these variables: relay `{kamera: [{path, source}], jwks_url, hls_listen}`;
  pc `{kamera_url (with credentials, from a 0600 file), listen_ip, relay_user, relay_pass_hash, transcode: bool}`.

Pinned in both: one MediaMTX version (latest stable at build time, its SHA-256 written next to it), every listener
off except relay HLS on `hls_listen` and PC RTSP on `listen_ip:8554`, `sourceOnDemand: yes`,
`sourceOnDemandCloseAfter: 10s`, RTSP transport TCP. PC transcode via `runOnDemand` ffmpeg: `-rtsp_transport tcp`,
H.264 baseline, 768x432, 10 fps, GOP 20, no audio, `-loglevel error`, publishing to its own path. Verify every key
name against the pinned version's `mediamtx.yml` before writing (JWT claim key, JWKS option, on-demand keys).

- [ ] **Step 1: Write `tools/cctv_lokal.sh naik`**: ffmpeg test pattern encoded HEVC into a "camera" MediaMTX on
  127.0.0.1:18554 (with user/pass), the "PC" MediaMTX pulling it with transcode, the "relay" MediaMTX with JWT auth
  against `http://bpt.localhost:8001/api/method/bpt.cctv.jwks`, `bpt_cctv_url=http://127.0.0.1:18888` set on
  bpt.localhost by the developer (the script prints the command; `set-config` is the developer's).
- [ ] **Step 2: Extend `tools/cctv_desk.mjs`** with a `--lokal` mode asserting: video element plays (currentTime
  grows) as `pertamina`; a curl of the playlist with no token, a wrong-path token, and an expired token (issued with a
  test-only 1 s lifetime through `bench execute bpt.cctv._tiket_uji`, bench only, not whitelisted) → 401; after the
  tab closes, the camera MediaMTX shows no reader within 15 s (its API on localhost, only in this test).
- [ ] **Step 3: Run** `tools/cctv_lokal.sh naik && node tools/cctv_desk.mjs --lokal` → PASS in Chrome and WebKit;
  then stop the fake camera and assert "Kamera tidak terjangkau". `tools/cctv_lokal.sh turun`.
- [ ] **Step 4: Docs**: `.claude/rules/tools.md` (the two tools). Commit `test(cctv): local camera-PC-relay chain`.

### Task 4: Ansible role `live` on the cloud

**Files:**
- Create: `deploy/ansible/roles/live/{defaults,tasks,templates,handlers}/...` (templates: `relay.yml.j2` from
  `deploy/live/`, `mediamtx.service.j2`, `nginx-live.conf.j2`)
- Modify: `deploy/ansible/site.yml` (role `live`, only when `live_aktif`), inventory example, `vault.example.yml`
  (`live_kamera_pass` per site), `deploy/ansible/README.md`

Defaults: `live_aktif: false`, `live_domain`, `live_kamera: [{kode, kamera, pc_ip}]` (shortcut: static per site
in the inventory; generate from Perangkat Lokasi past a handful of sites), MediaMTX version + SHA-256,
`live_headscale_url`. Tasks: Tailscale from its apt repo, `tailscale up --login-server=... --hostname=<host>-relay
--accept-dns=false` with an auth key from the vault (one-time, reusable false); MediaMTX user + binary (checksum) +
config 0600 + systemd `Restart=always`, `NoNewPrivileges`, `ProtectSystem=strict`; certificate for `live_domain` by
the existing DNS-01 certbot flow (`roles/app/tasks/sertifikat.yml` pattern); nginx server on 443: only
`location ~ ^/spbe/[A-Z0-9-]+/[a-z0-9-]+/` proxied to `127.0.0.1:8888`, CORS for the Desk origin only, `Authorization`
allowed, `Cache-Control: no-store` on `.m3u8`, `limit_req` per IP, no access log of the `Authorization` header, 404
for every other path. JWKS URL: the Desk domain's public `.../api/method/bpt.cctv.jwks`.

- [ ] **Step 1: Run the role in the local Multipass VM** (`deploy/ansible/uji/`) twice → second run `changed=0`.
- [ ] **Step 2: Assert in the VM**: `ss -ltnp` shows MediaMTX on 127.0.0.1:8888 only; `curl https://live.<test>/x`
  → 404; playlist without token → 401.
- [ ] **Step 3: Commit** `feat(deploy): relay role for the gate CCTV live view`.

### Task 5: Headscale policy for the relay

**Files:** Modify `deploy/vpn/roles/headscale/{defaults/main.yml,templates/policy.hujson.j2}`, `deploy/vpn/uji/klien.sh`,
`deploy/vpn/README.md`.

Headscale user `relay` (default `headscale_user_relay: relay`); ACL: `relay@` → every `pc@` device on tcp 8554 only.
PCs still reach nothing; developers unchanged.

- [ ] **Step 1: Extend `uji/klien.sh`** with a third client as `relay`: reaches the PC client's 8554 (`nc -z`), not
  its 22; the PC client cannot reach the relay.
- [ ] **Step 2: Run** the VPN VM test (`deploy/vpn/README.md`) → all checks PASS.
- [ ] **Step 3: Commit** `feat(vpn): relay reaches site PCs on the video port only`.

### Task 6 (spbe-gate repo): MediaMTX on the PC SPBE

**Files** (branch from `origin/dev`): `deploy/pc-spbe/bundle.sh` (bundle the pinned MediaMTX binary + checksum),
`deploy/pc-spbe/install.sh` (apt `ffmpeg`; user `mediamtx`; config from `pc.yml.j2` copied from bpt `deploy/live/`;
hidden prompts for the camera IP (default `10.43.0.10`) and code, skipped with "Kamera CCTV dilewati" when empty;
random relay secret generated, printed once for the vault, stored only as MediaMTX's hash), a systemd unit
`spbe-cctv.service` `Restart=always`, `deploy/pc-spbe/README.md`, `.claude/skills/setup-pc-spbe/SKILL.md`, and a
`spbe-gate cek` line ("CCTV relay: aktif / tidak dipasang").

`listen_ip` = the PC's tailnet IPv4 (`tailscale ip -4`); the unit waits for `tailscaled` and restarts if the address
is not there yet. A reinstall keeps the existing secret and code file.

- [ ] **Step 1:** shellcheck + the repo's own checks on the changed scripts → PASS.
- [ ] **Step 2:** install on the Multipass Ubuntu VM used for the SPBE gladi (fake camera from Task 3's ffmpeg) →
  `spbe-cctv` active, 8554 bound to the tailnet IP only, gate services unaffected (`spbe-gate cek` all OK).
- [ ] **Step 3: Commit + PR** to `dev`; a tag `vX.Y.Z` before any installer goes to pc-spbe-01.

### Task 7 (agen-lokasi repo): firewall rule

**Files:** `install.sh` (branch from `origin/main`): on a PC SPBE, `ufw allow in on tailscale0 to any port 8554
proto tcp comment "CCTV relay"`; nothing on a PC BPT. README line.

- [ ] **Step 1:** run `install.sh` in the gladi VM twice → one rule, idempotent; `ufw status` shows 8554 on
  tailscale0 only.
- [ ] **Step 2: Commit + PR** to `main`.

### Task 8: Real camera, then deploy (with Abel)

Order: Task 3 config against the real camera from the Mac over the SSH tunnel (Abel types the code) → plays in
Chrome and Safari; merge bpt (release, cloud upgrade, `set-config` of `bpt_cctv_url` and `bpt_cctv_kamera` by Abel);
Headscale policy; relay role on the cloud; agen-lokasi + spbe-gate installer on pc-spbe-01 (Abel, sudo; warn that a
reinstall is not a wipe); watch from the cloud as `pertamina` and `mor3`; leak-hunter review of Tasks 1-2 before the
bpt merge; then close the camera's internet (`kamera-onvif` skill command).

- [ ] Record outcomes in `docs/TODO.md` "Gate CCTV" item 5 and memory `pc-spbe-01-operasi`.
