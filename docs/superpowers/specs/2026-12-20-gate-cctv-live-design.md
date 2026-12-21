# Gate CCTV live view in BPT Auto cloud (design)

Date: 2026-12-20. Asked by Abel. Status: approved by Abel 2026-12-20.

## Intent

People who supervise SPBE gates want to look at a gate's CCTV live from BPT Auto cloud, without the EZVIZ app and
without sharing a vendor account. First site: SPBE Ujung Berung (code `UJBS`, MOR 3), camera EZVIZ CS-C8C at
`10.43.0.10` on the device LAN behind its PC SPBE (`pc-spbe-01`, Headscale `100.64.0.1`).

Viewers (Abel 2026-12-20): Pertamina, Pertamina MOR (only SPBEs of its own MOR), and our team (System Manager;
"developer" means our team's System Manager accounts). Not the SPBE's owner or operator for now.

The snapshot per RFID event (TODO "Gate CCTV" items 3-4) is a separate, later project. SD-card playback (item 6)
may reuse this path later; it is out of scope here.

## Goals

- A Desk page "CCTV Gate" on the cloud: pick an SPBE you may see, watch its gate camera live in the browser
  (Chrome, Edge, Safari, Android Chrome).
- Video flows only while at least one person watches. Nothing is recorded on the cloud.
- Every view is allowed by BPT Auto (role, MOR scope, Setelan Akses switch) and logged (who, which SPBE, when).

## Non-goals

- No recording, clips or playback on the cloud.
- No PTZ, audio, or talk-back. The sub stream's audio is dropped.
- No live view on the demo (mode tunggal) or the on-prem copy (salinan); the page says it is not available there.
  Mode tunggal serves it only on a dev `*.localhost` site (the local relay test); the server checks this itself.
- No camera config from the cloud (IP, codec, password).

## Anti-goals (a failure even if it plays)

- The camera password leaves the site PC, or appears in a URL, a log, argv, the repo or chat.
- The video passes through Cloudflare's proxy (its CDN terms forbid video not hosted on Cloudflare; the account may
  be limited).
- Anyone can watch without a BPT Auto session, or watch an SPBE outside their scope, or a link keeps working after
  its token expires.
- The cloud server, if compromised, can reach more on a site PC than the video port.
- A stream runs 24 hours (site upload ~9 Mbps, shared with the gate's own traffic).
- An error dialog on the page, or the page breaking Desk (`.claude/rules/blokir.md`).

## Constraints

- The PC SPBE is reachable only over Headscale (`vpn.smagri.id`). Today's policy: developers reach every device;
  PCs reach nothing (`deploy/vpn/roles/headscale/templates/policy.hujson.j2`). PCs' own traffic to the cloud does not
  go over the VPN.
- The camera sends HEVC (sub stream `/Streaming/Channels/102`, 768x432, 10 fps, AAC). Chrome and hls.js do not play
  HEVC reliably. Whether the C8C can switch to H.264 is not confirmed.
- The cloud (`bptauto.smagri.id`) sits behind Cloudflare; its ufw opens 80/443 to all (`deploy/ansible/roles/dasar`).
- PC changes ship only through the spbe-gate installer (`setup-pc-spbe.run`, `spbe-gate update`); sudo on the PC is
  Abel's.
- Test locally first, then merge, then deploy (global rule).

## Approaches considered

| | A. Cloud relay pulls over the VPN (picked) | B. PC pushes to the cloud | C. EZVIZ cloud / app |
|---|---|---|---|
| Runs | Only while someone watches | 24 h, or a start/stop signal path | Always, vendor side |
| Site upload | ~0.5-1 Mbps per watched camera | ~250 GB/month if always on | Vendor's |
| Access control | BPT Auto roles and scope | BPT Auto roles and scope | Shared vendor account |
| Data | Our servers only | Our servers only | Leaves to the vendor |

Abel picked A (2026-12-20). B needs either an always-on stream or a new signalling path to the PC; C fails access
control and data residency.

## Design

```
Browser (Desk page, hls.js)
   | HTTPS, Bearer token (JWT from BPT Auto)
   v
live.<domain>  (DNS only, grey cloud; nginx, Let's Encrypt)  -- cloud server
   | 127.0.0.1:8888 HLS
   v
MediaMTX "relay" on the cloud  -- verifies the JWT itself against bpt's JWKS
   | RTSP over TCP, on demand, through Headscale (cloud joined as user `relay`)
   v
MediaMTX on the PC SPBE (listens on the tailnet address only, read user/password)
   | RTSP/TCP on the device LAN, camera password kept on the PC; HEVC -> H.264 if needed
   v
EZVIZ C8C 10.43.0.10 /Streaming/Channels/102
```

### On the PC SPBE (spbe-gate repo, installer)

- MediaMTX, pinned version with checksum, as a systemd unit with `Restart=always`, unprivileged user.
- One path per camera (today `gate`): source the camera's sub stream over RTSP/TCP, `sourceOnDemand: yes` (the PC pulls from the camera
  only while the cloud pulls from the PC).
- If the camera stays HEVC: transcode to H.264 on demand (ffmpeg via MediaMTX `runOnDemand`, sub stream size, no
  audio). If the camera can be switched to H.264: plain relay, no ffmpeg. The installer supports both by a setting.
- RTSP listener bound to the PC's tailnet address only; every other MediaMTX listener (RTMP, HLS, WebRTC, SRT, API,
  metrics) off. Firewall: 8554 from `tailscale0` only, added in agen-lokasi's firewall (`agen-lokasi/install.sh` owns
  the PC's firewall rules); MediaMTX itself ships in the spbe-gate installer.
- Read access by one user/password per PC (`relay` + a random secret). Camera password and that secret: typed at
  install (hidden prompt), stored in a 0600 file readable only by the MediaMTX user. Never in env files that other
  services read, never in logs.
- A camera that is off or unreachable changes nothing for the gate.

### Headscale (bpt `deploy/vpn`)

- New Headscale user `relay` for the cloud server. Policy: `relay` reaches every PC on tcp/8554 only. PCs still
  reach nothing; developers unchanged.
- `uji/klien.sh` extended: relay reaches a PC's 8554, not its 22, and a PC cannot reach the relay.

### On the cloud server (bpt `deploy/ansible`, new role, e.g. `live`)

- Tailscale client joined to Headscale as `relay` (`--accept-dns=false`, no subnet routes, no exit node).
- MediaMTX pinned with checksum, systemd, unprivileged. Only the HLS listener, on `127.0.0.1:8888`; RTSP/RTMP/
  WebRTC/SRT/API/metrics listeners off. Muxer: low-latency HLS if it plays in hls.js and Safari, else plain HLS
  (2-6 s delay is fine).
- One path per camera, `spbe/<KODE>/<kamera>` (today one camera, `gate`; a second one at the OUT barrier is a new
  path, not a redesign), source `rtsp://<PC tailnet IP>:8554/gate` with the PC's read
  credential, `sourceOnDemand: yes`, a short `sourceOnDemandCloseAfter`. The list of SPBEs comes from the Ansible
  inventory (vault holds each PC's read secret). shortcut: static list per site in the inventory; generate it from
  Perangkat Lokasi when there are more than a handful of sites.
- `authMethod: jwt`, JWKS URL = bpt's public-key method over localhost. Read only; no publish permission exists.
- nginx server `live.<domain>`: DNS only at Cloudflare, Let's Encrypt, HSTS, proxies only the HLS paths to
  `127.0.0.1:8888`, CORS allowing only the cloud's Desk origin, no caching of playlists, rate limits per IP.

### bpt app

- `bpt/cctv.py`:
  - `tiket(spbe)` (POST, whitelisted): mode sumber only. Allowed: System Manager, Pertamina, Pertamina MOR for an SPBE
    of its own MOR (same scope rule as the SPBE gate DocTypes, `peran.kondisi_spbe`), Setelan Akses feature `cctv`
    on. Returns a short-lived JWT (about 10 minutes) whose claims allow `read` on exactly one camera path `spbe/<KODE>/<kamera>`, plus
    the stream URL. Writes one audit line (user, SPBE, time) to its own log, never the token.
  - `jwks()` (Guest, GET): the public key(s) only. Private key in site config (`bpt_cctv_kunci`), made by `pastikan`
    on migrate when missing; rotation = add a new key, keep the old in JWKS until tokens expire.
  - `_check()`: every role allowed and refused, MOR scope, Setelan Akses off, other modes, token claims (path bound,
    expiry), no token in the log.
- Setelan Akses: new feature `cctv` (default on for Pertamina, Pertamina MOR, System Manager; off for owner/operator
  roles). `peran.METODE_FITUR` gates `cctv.tiket`.
- Page `cctv-gate`: in SPBE's sidebar and Pertamina's SPBE icon set (`peran.boot`), roles as above, mode sumber
  only (`blokir.HALAMAN_MODE`). Lists the SPBEs the user may see that have a camera, plays with hls.js (Safari
  native HLS), renews the token before expiry, sends it as a Bearer header from hls.js on every browser including Safari and
  iPhone/iPad (hls.js runs on iOS 17.1+ through ManagedMediaSource; older iOS is not supported, so the token never
  goes in a URL or a log), stops loading when the tab is hidden or the user leaves. Plain
  Indonesian states: "Menghubungkan...", "Kamera tidak terjangkau", "Tidak ada kamera di SPBE ini". Never an error
  dialog.
- Which cameras exist: shortcut: a site-config list of SPBE codes in step with the relay's inventory; move to a
  field on the SPBE gate row when a second site gets one.

### Privacy and audit

- The video shows drivers' faces: personal data under UU PDP. Only the roles above; each token issue logged.
- The camera's own SD card keeps recording; nothing extra is stored.

### Tests (local before anything goes to a server)

1. Local chain on the Mac: a fake camera (ffmpeg test pattern, HEVC, into a local MediaMTX as "PC"), a second
   MediaMTX as "relay" with JWT auth against bench's `cctv.jwks`, the page in Chrome and Safari.
2. Real camera from the Mac over Headscale (SSH tunnel), same relay config: plays, and stops pulling after the last
   viewer leaves (check the PC's traffic).
3. `bench --site bpt.localhost execute bpt.cctv._check`, `akses._check`, `blokir._check`; leak-hunter review.
4. VPN policy test in the Multipass VMs (`deploy/vpn/uji/klien.sh`).
5. Ansible role in the local Multipass VM before the cloud.

## Calls made in the write-up (Claude's, check them)

- Paths per camera, not per SPBE: a second gate camera costs config, not a redesign.
- iPhone/iPad only through hls.js (iOS 17.1+); no native-HLS fallback, because it would need the token in the URL.
- The 8554 firewall rule lives in agen-lokasi's firewall; MediaMTX in the spbe-gate installer.
- Known gap: once an on-prem copy is connected, Pertamina's three roles cannot sign in to the cloud
  (`akun._tanpa_login`), so only System Manager could watch. On-prem is pending (2026-11-24), so this is accepted
  for now; revisit (a view path on the copy, or a cloud exception) when the copy is connected.

## Left to the builder

- MediaMTX version, its exact config keys (JWT claim name, on-demand timeouts, LL-HLS) for that version.
- ffmpeg flags for the transcode; whether the PC CPU copes (expected easily at 768x432 10 fps).
- Headscale policy syntax for the `relay` rule.
- JWT algorithm (ES256 or RS256) and library (PyJWT is already in Frappe's env).
- hls.js bundling into a Desk bundle and its version.
- The subdomain name.

## Open questions

- Resolved 2026-12-20: the EZVIZ app on this C8C shows no encoding setting and no firmware-update setting (Abel).
  So the PC transcodes HEVC to H.264 by default. The plan may still try ONVIF `GetVideoEncoderConfigurationOptions`
  once; if the camera offers H.264 there, switching it (a device change, Abel runs it) removes the transcode.
- Close the camera's internet after aiming on 2026-12-21? This design does not need the EZVIZ app afterwards.
