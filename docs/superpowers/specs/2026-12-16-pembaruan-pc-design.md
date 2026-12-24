# Site PC updates controlled from the cloud (design, 2026-12-16)

Status: design agreed by Abel 2026-12-16 ("ikut saran" on the four decisions below). The cloud side is built in bpt v0.0.116 (`bpt/rilis.py`, the three
DocTypes, `perangkat.unduh`, nginx, the Bengkel page's Rilis panel); the agen-lokasi and spbe-gate sides are their own
PRs. Spans bpt (cloud),
agen-lokasi (site agent) and spbe-gate (PC SPBE). PC SPBE first, PC BPT later. Replaces the TODO entry "Site PC updates
controlled from the cloud" and spbe-gate T-63 once built.

## Goal

Every mini PC and its tablet sit at client sites and cannot be reached directly. Our team picks a target version per PC
(or a default) on the cloud's Bengkel page; each PC checks it every night, installs only a signed, newer release when
no vehicle is in a lane, backs up first, checks itself and rolls back on failure, and reports the result in its next
`lapor`.

## Decisions (Abel 2026-12-16)

1. Signing: Abel signs each release offline with `tools/tanda.py` (raw Ed25519 signature from `cryptography`; the key is a
   password-encrypted PEM, `~/.perta-pas/rilis-ed25519.pem`); the private key is on no server and not in CI. The public key is pinned in agen-lokasi (a tuple, so it can rotate) and in
   `bpt/rilis.py`.
2. A new PC has `update_otomatis` on; the default target moves only after the pilot PC has passed 48 h on a release.
3. Window: 02:00-04:45 WIB by default, retried every 15 min while a lane is busy, else the next night. "Update
   sekarang" waits up to 60 min for an empty lane, and since 2026-12-24 empties the lanes itself (passes whose barrier
   has not opened end, their trucks start again; agen-lokasi 1.6.0). Since 2026-12-20 the window is Setelan Rilis's `jendela_mulai` /
   `jendela_selesai` (Developer menu, 30 min to 23 h, may cross midnight) and reaches the PC in `lapor`'s answer.
4. No remote downgrade: fix forward with a new signed release; only the PC's own automatic rollback goes back.
5. Releases are tagged on spbe-gate's `dev` (2026-12-20): manifest `cabang` is `dev` (`CABANG_RILIS`).
6. A DEVELOPER on the spbe-gate tablet may press "Cek pembaruan" (2026-12-20): the PC asks the cloud now and installs
   the cloud's effective target outside the window, like "Update sekarang"; `jeda` still stops it. Its run reports
   `pemicu` `tablet` (`jadwal`, `cloud` for the other two).

## What the code allows today

- The agent runs as `pertapas` with `ProtectSystem=strict` and `NoNewPrivileges`: it cannot install. The installer is a
  separate root oneshot unit; the agent only passes on the cloud's answer.
- `Klien` caps an answer at `MAKS_BADAN` 2 MB and only posts JSON: a new streaming download is needed.
- The device host allows only `location =` POST on its `METODE`. Bundles go through a new device method that answers
  `X-Accel-Redirect` to an `internal` nginx location (layer 0 and `jaga` stay in the path; nginx serves Range, so a
  download resumes). Verified 2026-12-16: Frappe passes a returned werkzeug `Response` through (`frappe/handler.py`
  `handle`); nginx 1.24 serves a POST answered with `X-Accel-Redirect` from an `alias` location (200) and honours
  `Range` (206); the device host is DNS only (`deploy/ansible/README.md`), so no Cloudflare size limit. Wire format:
  `2026-12-16-kontrak-pembaruan-v1.md`. (2026-12-20: the internal location is the frappe_docker frontend's own
  `/protected/`, not a host `alias`; see the bpt section.)
- spbe-gate `install.sh` does `rm -rf $APP`, then `pnpm install`, `next build`, `uv sync` from the internet with the
  gate stopped: an update needs a mode that builds beside the running version, with no prompts.
- Production DB is the apt PostgreSQL (`spbe_edge`): backups with `pg_dump -Fc`.
- Lane state is `LaneController.machine.state` (`State.IDLE`); there is no hold today, so "lane empty" races with an
  arriving truck: the edge needs a maintenance hold.
- The web app has a manifest but no service worker: no PWA cache step; an open tablet page reloads itself (on an idle
  screen) when `APP_VERSION` changes.

## bpt (cloud)

- DocType **Rilis Perangkat** (name `<produk>-<versi>`): `produk` (spbe-gate, later pc-bpt), `versi`, `commit`,
  `sha256`, `ukuran`, `manifest` (the exact signed bytes), `tanda_tangan`, `berkas` (a path under `private/rilis/`, not a
  File row), `status` Uji / Siap / Ditarik. Not replicated, System Manager read only, changed only through `bpt.rilis`
  (the Perangkat Lokasi fence).
- Single **Setelan Rilis**: default target per product, global `jeda` (pause), the window `jendela_mulai` /
  `jendela_selesai` (`HH:MM` WIB, defaults 02:00 / 04:45). Linked from the Developer sidebar (System Manager, modes
  tunggal and sumber, `blokir.DEVELOPER_MODE`) beside the Bengkel page. Read-only form, like Setelan Akses: every
  field is written only by `bpt.rilis` (`setelan`, `jeda`, `bawaan`), the form's buttons call them, a Desk save is
  refused.
- Perangkat Lokasi fields: `versi_app`, `versi_tujuan` (Link), `update_otomatis`, `pembaruan_id` (Int, bumped on every
  order), `pembaruan_sekarang`, `pembaruan_hasil` / `_waktu` / `_pesan`.
- Audit: DocType **Riwayat Pembaruan PC** (uuid7, no Desk write, like Riwayat Dokumen SPBE): who set a target, pause or
  "Update sekarang", and every result `lapor` brings back; also lines in the existing audit log.
- `bpt/rilis.py`, POST, mode sumber only, `bengkel._jaga` (System Manager by own Has Role rows, OTP), rate limited:
  `tarik(produk, tag)` fetches the GitHub Release asset and its signature with a read-only token kept only on the
  cloud, from the product's release repo (default the private `delta-anugrah/perta-pas-rilis`, `rilis.REPO`; site
  config `bpt_rilis_repo`, `{"spbe-gate": "owner/repo"}`, overrides it; spbe-gate is public and its bundle holds the private agen-lokasi, so its CI makes only
  draft releases, which a read-only token cannot read: the published release lives in a private release repo), verifies the Ed25519 signature against the pinned key and the manifest (`cabang` dev, `produk`, sha256,
  size), makes the row Uji and queues the bundle's download (long queue job, size and SHA-256 checked); `atur(pc,
  versi, otomatis)`, `sekarang(pc)`, `jeda(on)`, `bawaan(produk, versi, semua)`, `status(rilis, status)` (Uji -> Siap only with
  the bundle on the server), `setelan(mulai, selesai)`. A PC's effective target is its own `versi_tujuan`, else the
  default; only a Siap release is ever offered (Ditarik never).
- Device method `bpt.perangkat.unduh(versi)` (POST): `jaga()`, the release must be this PC's effective target and its
  `jenis`, 10 per hour. Served by Frappe's `/protected` pattern (amended 2026-12-20): the cloud has two nginx layers
  (host device block, frappe_docker frontend) and only the frontend sees the site's files, so the app answers
  `X-Accel-Redirect: /protected/private/rilis/<sha256>.tar.gz` when the frontend's `X-Use-X-Accel-Redirect` is present
  and streams the file itself otherwise (a bench). Add it to `perangkat_gerbang.METODE` (twelve becomes thirteen),
  `METODE_PERAN` (both roles), `deploy/nginx/bpt-perangkat.conf.in` (a 1m `location =` with `proxy_buffering off`; no
  alias location), `render.py periksa`, the contract §4 and `.claude/rules/replikasi.md`.
- Alarm reason `pembaruan-gagal` in `perangkat.alarm` when a rollback failed.
- Bengkel page (`pcHtml`): installed version, target (Siap releases only), auto switch, last result and time, "Update
  sekarang" (empties the lanes since 2026-12-24); a Rilis panel with "Terapkan ke semua" and the pause switch.

## `lapor` contract: additive addendum, still v1 (dated, like 2026-12-02's)

- Request, both optional: `versi_app` (`POLA_VERSI`); `pembaruan: {id:int, versi, hasil ∈ selesai | dikembalikan |
  gagal | menunggu-lajur | ditolak | berjalan, langkah, waktu ISO, kode:str≤40, pemicu?: jadwal | cloud | tablet}`.
  Old agents send neither.
- Answer adds `pembaruan` (null when there is no target): `{id, produk, versi, sha256, ukuran, manifest (b64),
  tanda_tangan (b64), sekarang:bool, otomatis:bool, jeda:bool, jendela: {mulai, selesai}}`. Old agents read only their
  own keys.
- `id` makes "Update sekarang" idempotent; a result is stored only when its `id` equals the row's.

## Releases and signing

- spbe-gate CI: on a `v*.*.*` tag that is an ancestor of `origin/dev` (2026-12-20: releases are tagged on `dev`), run `bundle.sh` (extended to put the agen-lokasi
  tag in; agen-lokasi gets real tags, `__version__` is 1.0.0 today), write `manifest.json` (format and fields:
  `2026-12-16-kontrak-pembaruan-v1.md` section 1), attach bundle and manifest unsigned to a draft GitHub Release
  (the signed set, `setup-pc-spbe-X.Y.Z.tar.gz`, `manifest.json`, `manifest.json.sig`, is then published in the private
  `delta-anugrah/perta-pas-rilis`, `rilis.REPO`; `bpt_rilis_repo` can override it).
  spbe-gate has no tags yet (`.versi` is a `git describe` hash), so PCs installed before the first release report
  `versi_app` null.
- Abel signs `manifest.json` offline with `tools/tanda.py` and uploads the `.sig`.

## agen-lokasi

- `lapor.py`: reads `versi_app` and the last result from `/var/lib/perta-pas/pembaruan/{terpasang,hasil}.json` (root
  writes, pertapas reads); writes the answer's `pembaruan` to `tujuan.json`; a new `id` with `sekarang` touches
  `sekarang`.
- `agen/perbarui.py` (`python -m agen perbarui`, root): `tujuan.json` is untrusted; downloads with the identity in
  `/etc/perta-pas` through `Klien.unduh(metode, body, path, mulai)` (streamed, Range resume into a root-only
  `/var/lib/agen-pembaru/<sha>.part`); state saved to `keadaan.json` at every step.
- Units from `install.sh`: `agen-pembaru.service` (oneshot, root, `TimeoutStartSec=90min`), `agen-pembaru.timer`
  (2026-12-20: `OnCalendar=*:0/15`, all day, `OnBootSec=3min` to finish an interrupted update, `Persistent=false`;
  `perbarui` starts a scheduled run only inside the `jendela` from `tujuan.json`, default 02:00-04:45),
  `agen-pembaru.path` (`PathModified=` the `sekarang` file), and `agen-pembaru-cek.path` / `.service` for the tablet's
  "Cek pembaruan" request file (local wiring: `pembaruan-tambahan` C, folded here: group `pembaruan`, request dir
  `/var/lib/perta-pas/pembaruan-minta/`, status file `/var/lib/perta-pas/pembaruan/status.json`).

## spbe-gate

- Edge `POST /api/pemeliharaan {aktif, ttl, kosongkan?}` (serah-token bearer): while on, refuses a new `arrive` and `rfid` on an
  IDLE lane ("Sedang pembaruan, tunggu sebentar"), the tablet shows a banner; answers `{siap: every lane IDLE}`. TTL 20
  min, refreshed by the updater, so a crashed updater never locks the lanes.
- `install.sh --perbarui <versi>`, no prompts: builds into `/opt/spbe-gate/rilis/<versi>` while the old version runs;
  then stops the services, swaps the `app` symlink (the first run turns `app` into `rilis/<old>`), runs alembic and
  starts. Never touches config, keys, `edge.env` secrets or activation. agen-lokasi: `cp -a /opt/agen-lokasi` to
  `.lama`, then its `install.sh` (no `--url`). Verified 2026-12-16: the three units (`spbe-edge`, `spbe-web`,
  `spbe-tls`) point under `/opt/spbe-gate/app`, but Node is `/opt/spbe-gate/node`, outside `app`, and `install.sh`
  replaces it when the pinned version changes: `--perbarui` must install a new Node beside the old one (per release, or
  `node-<versi>` with a symlink swapped with `app`), never in place before the swap.
- `cek.sh --mesin`: `KODE|label` lines, so two runs diff.
- `deploy/pc-spbe/README.md`: the update path.
- Tablet, DEVELOPER only (2026-12-20): a "Pembaruan aplikasi" card (installed, cloud target, step and result, last
  check) and "Cek pembaruan"; the edge's `GET /api/pembaruan` and `POST /api/pembaruan/cek` write the request file that
  agen-lokasi's `agen-pembaru-cek.path` picks up (`perbarui --cek`: a fresh `lapor`, then the "sekarang" path with
  `pemicu` `tablet`). It never bypasses the cloud's target, the signature or `jeda`.

## One update on a PC

1. IDLE: nothing if `jeda`, or (`otomatis` off and no new `sekarang`), or target equals installed, or this `id`+versi
   was already rolled back.
2. VERIFIKASI (before and after download): signature against the pinned key; `produk` and `jenis` match; `versi`
   greater than installed; free disk ≥ 3 × `ukuran` + DB size + 1 GB; `ukuran` ≤ 1 GB. Failure: `ditolak` + code.
3. UNDUH: resume the `.part`, check sha256, delete the `.part` on a mismatch.
4. SIAPKAN: `tarfile` with `filter="data"`, `install.sh --perbarui` build stage; the gate still runs.
5. TUNGGU_LAJUR: hold on, poll every 10 s, up to 60 min ("Update sekarang", which also sends `kosongkan` to end the passes whose
   barrier has not opened, 2026-12-24) or the window's end. Timeout: hold off,
   `menunggu-lajur`, next run.
6. CADANGAN: baseline `cek.sh --mesin`, `pg_dump -Fc` into `/var/lib/spbe-gate/cadangan/` (keep 3), checked with
   `pg_restore -l`.
7. PASANG: swap, migrate, start.
8. PERIKSA: health for 3 min, then `cek.sh --mesin` diffed with the baseline. Roll back only when a line OK before now
   fails, or the services, edge or DB fail; hardware already broken does not count.
9. SELESAI: hold off, keep the current and previous releases, report `selesai`.

- Failure → KEMBALIKAN: stop, swap back, restore the old agen-lokasi, `pg_restore` into a fresh DB if `db_head`
  changed, start, check, release the hold, report `dikembalikan`, block that version locally until a new `id`.
- Rollback fails → `gagal`, the hold stays (TTL), the agent raises an alarm, the cloud raises `pembaruan-gagal`.
- Power loss: the boot run reads `keadaan.json`; in PASANG or PERIKSA it rolls back.

## Migrations

Lanes are held from CADANGAN to SELESAI, so the dump is the full truth; data already in agen-lokasi's own queue is never
touched. spbe-gate alembic migrations are expand-only where possible; `db_head` says whether a restore is needed.

## Security

- Only a System Manager on the cloud (OTP) sets a target or presses a button; every change is audited.
- A compromised cloud or certificate can only choose or hold back among signed, newer releases: no code injection.
- Replay and downgrade: the strict version check plus `produk`/`jenis` inside the signed manifest.
- The download door serves only the caller's own target; bundles are not secret.
- A partial or tampered download stays in a root-only `.part`, sha256 is checked before extraction, tar traversal is
  refused; disk is checked first and old releases and dumps are pruned.
- `pertapas` can trigger the root unit: accepted, it only installs signed newer releases and waits for an empty lane.
- The GitHub token is read-only and only on the cloud.
- Main remaining risk: the bundle still builds on the PC from npm, PyPI and nodejs.org at 02:00; an outage skips a
  night but never breaks the gate (the build is before anything stops). A prebuilt x86_64 bundle removes it later.

## Tests

- bpt: `perangkat._check_umur` (old lapor body still works, new fields, the `pembaruan` answer, an `id` mismatch
  ignored, `pemicu`, `jendela`); new `bpt.rilis._check` (test key, bad signature, a non-dev `cabang`, Ditarik, fence,
  roles, audit, the window's rules); `perangkat_gerbang._check` (thirteen methods, `unduh` without a certificate or for another PC's version);
  `replikasi.auth._check`, `render.py periksa`, `bengkel._check`, a Desk crawl of Bengkel; `tools/pc_tiruan.py`
  calls `unduh`.
- agen-lokasi pytest `test_perbarui.py`: `awan_palsu` (Range, 403, wrong sha), a fake edge hold, a fake `install.sh`;
  every state, a crash and resume at each step, the refusals (signature, downgrade, size, disk, tar traversal).
- spbe-gate: edge pytest for the hold (arrive refused, TTL); Multipass VM (as in `setup-pc-spbe`) against
  `cloud.localhost` with `nginx_lokal.sh --perangkat`: vN → vN+1 by "Update sekarang", a broken vN+2 rolls back, vN+3
  with a failing migration restores the DB, `systemctl kill` during PASANG plus a reboot rolls back, a truck arriving
  during the hold is refused.

## PRs, in order

1. bpt: contract addendum (lapor, `unduh`, manifest format), the shared reference.
2. bpt: Rilis Perangkat, Setelan Rilis, Riwayat Pembaruan PC, the new fields, `rilis.py`, lapor additions, the alarm.
3. bpt: the `unduh` door (layer 0, nginx, render.py, `METODE_PERAN`, checks); release to the cloud.
4. bpt: Bengkel page UI.
5. agen-lokasi: lapor additions, `Klien.unduh`, `perbarui.py`, the three units, the pinned key, real tags (on `dev`, like spbe-gate's).
6. spbe-gate: edge hold, tablet banner, reload on a version change.
7. spbe-gate: `install.sh --perbarui`, `cek.sh --mesin`, manifest in `bundle.sh`, `tools/tanda.py`, the release
   workflow.
8. spbe-gate: VM e2e; then one real PC (the pilot) for 48 h, then "Terapkan ke semua".

Bootstrap: PCs installed before this (PL-00007/8, `pc-spbe-01` of the 2026-12-17 trial) need one last manual bundle
install to get the updater.
