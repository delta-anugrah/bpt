---
paths:
  - "bpt/replikasi/**"
  - "bpt/public/js/pengguna.bundle.js"
  - "bpt/public/js/bpt_login.bundle.js"
  - "bpt/bpt/page/pengguna_pertamina/**"
  - "bpt/bengkel.py"
  - "bpt/perangkat_gerbang.py"
  - "bpt/perangkat.py"
  - "bpt/spbe.py"
  - "bpt/mesin.py"
  - "bpt/bpt/page/bengkel/**"
  - "bpt/public/js/bengkel.bundle.js"
  - "bpt/bpt/doctype/retest_tabung/**"
  - "bpt/bpt/doctype/tabung_lpg/**"
  - "bpt/bpt/doctype/jejak_proses_tabung/**"
  - "bpt/bpt/doctype/spbe/**"
  - "bpt/bpt/doctype/*_spbe/**"
  - "bpt/bpt/doctype/langkah_kunjungan/**"
  - "bpt/bpt/page/data_kendaraan/**"
  - "bpt/public/js/data_kendaraan.bundle.js"
  - "bpt/setup.py"
  - "bpt/pengiriman.py"
  - "bpt/stok.py"
  - "bpt/alokasi.py"
  - "bpt/bpt/doctype/alokasi_tabung/**"
  - "bpt/spk.py"
  - "bpt/bpt/doctype/surat_perintah_kerja/**"
  - "deploy/nginx/**"
  - "deploy/droplet/nginx*"
---

# Replication (hybrid cloud / on-prem)

Design: `docs/superpowers/specs/2026-10-23-bpt-onprem-cloud-design.md`; plan of P1 and P2:
`docs/superpowers/plans/2026-10-23-bpt-onprem-cloud-p1-p2.md`. Off by default: a site without `bpt_mode`
behaves as before. Built so far: the mode switch, the `REPLIKA` allowlist, `simpan`, the token gate (`auth.py`)
(P1); the change log (`log.py`: recorder, write scanner, sequencer, initial fill, retention) and the endpoint guard
(`sumber.py`: client, layers 0/4b/5, audit, `tarik`) (P2); content hashes per partition (`cocok.py`) and the
reconciliation endpoints `ringkasan`, `daftar`, `ambil` (P3, cloud side) and the Alokasi push (`sumber.alokasi`, `salinan.dorong_alokasi`, Task 11). The copy's archive (`arsip.py`, DocType
`Arsip Replikasi`) is built (P3, Task 4), the page applier (`salinan.terapkan`, Single `Status Replikasi`, Task 5) and the puller (`salinan.Klien`,
`salinan.putaran`, every minute, Task 6) and the copy's reconciliation (`cocok.cocokkan`, `malam`, `penuh`, Task 7) and the read-only fence (`kunci.py`, Task 8), then accounts per mode (Tasks 9-10), the Alokasi push (Task 11) and the two-site test (Task 13).

- **`periksa.py`** (`periksa.halaman`, Task 3): validates a pulled page before anything is written: types, lengths, the
  `REPLIKA` allowlist, child shape and HTML. It raises `HalamanDitolak` with a short `alasan`. Used by
  `salinan.terapkan` and by `cocok`.

- **Read-only fence of the copy** (`kunci.py`, §7, Task 8). `tolak_tulis` (doc_events `*`, events `kunci.EVENT`: before_insert, before_validate, validate, on_update, on_trash, before_rename) refuses a write to a `REPLIKA`/`ANAK` DocType in mode salinan, Administrator included, unless `frappe.flags.bpt_replikasi` is set. A `File` attached to a replicated row counts as a write to it (`is_private` toggles run `db.set_value` on that row): refused when its new or its previous attachment (the DB row) is a `REPLIKA`/`ANAK` DocType, so a retarget off such a row is refused too. Frappe has no `before_delete` event and File's own `on_trash` removes the file on disk before any hook runs, so `override_doctype_class` File -> `kunci.BerkasKunci` runs the fence first in `on_trash`, then `spk.jaga_berkas` (a saved SPK's PDF stays); its `before_insert` and `validate` (saved rows only) also run `kunci.jaga_url`, the File download-key guard, before Frappe's own (`.claude/rules/peran.md`, SPK scope) (restart workers after editing hooks.py). `on_update` closes `doc.flags.ignore_validate`. `hanya_baca()` feeds boot `bpt_hanya_baca`; `blokir.bundle.js` locks those forms and lists on the client first, so nobody sees the error. Rule: a new server write to a replicated DocType on a copy sets the flag (save and restore the previous value in `finally`) or uses SQL; a `_check` that writes `REPLIKA` while faking salinan does the same. Salinan also switches off: seed_demo, `stok.tutup_kemarin`, stock/DO screens (`blokir.SALINAN_TUTUP`) and the stock reports and the Stock/Users icons (`SALINAN_LAPORAN`, `SALINAN_IKON`, `blokir.md`), the Asisten, sign-up (`SALINAN_METODE`, Website Settings `disable_signup` via `setup._tanpa_daftar`), and `ensure_setup` sets up only the default company. Accepted, not closed: Frappe's raw social writes (`_user_tags`, `_liked_by`, `_assign`, `_comments`, `_seen`) still change on a copy (all `TERLARANG`, never replicated or hashed); renaming a non-replicated master rewrites link columns by SQL (`cocok` repairs); ERPNext Job Card's `db.set_value` on Workstation status is unreachable only while Job Card stays blocked, so keep it blocked on a copy. A crawl (not yet done: Task 13 covered BPT Live only, `tools/desk_crawl.mjs` is fixed to bpt.localhost) must cover kept screens as Pertamina, MOR and Administrator on a real copy: links to now-blocked Item/Customer/Warehouse/Delivery Note must not show "not found" or a dialog. "Data per" badge (Task 12, spec §7): `api.status_salinan()` (GET) reads `Status Replikasi` with no permission check and returns only `data_per` ("HH:MM" of the last applied page's `waktu_server`, "" when never pulled), `jeda_menit` and `tahap`; None outside mode salinan and for a signed-in user the `bpt-live` Page's roles don't cover (`Page.is_permitted`); Guest gets PermissionError. `bpt_live.bundle.js` (`halaman`) polls it every 60 s while the page shows (silent call, no dialog), writes the text with `textContent` into the UI shadow root, warns ("Data tertunda") above 10 minutes, and `jeda()` clears the interval and removes the badge. Check: `bpt.replikasi.kunci._check`.
- **Modes.** Site config `bpt_mode` is `tunggal` (or unset), `sumber` or `salinan`. Anything else fails closed:
  `pastikan_mode` (first in `setup.ensure_setup`) refuses migrate, and every check is written `mode() == "<value>"`,
  except the copy's fences: they ask `replikasi.salinan_atau_asing()` (mode not `tunggal`/`sumber`), so a typo such
  as "Salinan" or "salinan " on a copy that has not run migrate keeps them up: `kunci.tolak_tulis` and
  `hanya_baca` (boot `bpt_hanya_baca`), `asisten.aktif`, `blokir._salinan` (`SALINAN_TUTUP`; the copy-only Pengguna
  screen stays blocked too) and `SALINAN_METODE`, `akun.cek_login`'s OTP and expiry rules, `tolak_sesi`'s
  temporary-password gate with `perlu_ganti` and `ganti_sandi`, `auth.saring_token`'s header refusal,
  `api.status_salinan`, `stok.tutup_kemarin`, `seed_demo`. What the copy runs (puller, reconciliation, archive,
  Alokasi and SPK push, the Admin Pertamina methods) and the source's endpoints stay on the exact mode: a typo turns them off.
  `replikasi._check` and `kunci._check` replay both typos.
- Read config only through `replikasi.konfig()` and `mode()`, never `frappe.conf`, so `konfig_uji` can override it.
  Use `konfig_uji` only inside a `_check`, never in running code.
- **`skema.REPLIKA` / `ANAK`** is the only fence between a record and the wire (permlevel does not apply to raw SQL).
  Not listed means not sent. Every field of a replicated DocType is classified `field` (sent) or `tidak` (not sent);
  a new field fails `skema._check` until classified. When unsure, `tidak`. `TERLARANG` keys (owner, modified_by,
  `_comments`, `do_terakhir`, `warehouse`, costs, `operator`, ...) can never appear in `kolom()`.
- SQL is generated: column names only from `kolom()` (backticked), values only as `%s` parameters, no `select *`.
  `REPLIKA` is in dependency order (links exist before the record). Replicated: Workstation Type, Plant Floor,
  Workstation, Tabung LPG, Retest Tabung (with Jejak Proses Tabung; its five `kamera_*` fields are sent, `foto_kamera`
  is `tidak` until photo replication exists, plan kamera-stasiun-12 task D; `bpt/kamera.py`, a tunggal-only demo, also
  stores through `mesin._simpan` under the fixed sender `kamera-demo`, no PC account, no gate), and since Phase 4 SPBE, then Perusahaan, Kendaraan,
  Awak, Dokumen, Kunjungan (with Langkah Kunjungan), Transaksi and Override SPBE (`seq` is `tidak` on each). Not: Downtime Entry (design rev 3: the copy has no downtime screen; the
  Workstation's `status` and `bpt_mati_sejak` still replicate), Alokasi Tabung (the
  copy owns it and pushes it to the cloud, design §6.6: "Alokasi push" below), Surat Perintah Kerja (the copy owns
  it and pushes it with its PDF: "SPK push" below) and Company (`bpt_paket`).
- **`simpan(doctype, rekaman, oleh)`** is the on-prem writer: parameterised SQL upsert, never a Document. A controller
  or doc_event would repeat what the cloud already did (`RetestTabung.after_insert`, `utils.workstation_changed` ->
  `catat_downtime`, `peran.ubah`). It keeps the source's `creation`/`modified`, sets `owner`/`modified_by` to `oleh`,
  ignores keys outside `kolom()`, stores None in a numeric column as 0, and replaces children whole.
- `simpan` raises `ValidationError` for: a DocType not in `REPLIKA`, a row without `name`, a parent row missing a
  declared child key, a child row without `name`, duplicate names in one call, and (for `field:<x>` DocTypes) a `name`
  that differs from `<x>`. Child rows are plain INSERTs, so a child name owned by another parent fails at the DB.
- `simpan` does not commit or validate. The caller owns the transaction and must roll back all of it on any
  exception: the parent may already be written while its children are deleted.
- `pengiriman._pindah` must bump `modified`/`modified_by` of the Tabung LPG, or sync would miss a DO. It also moves only cylinders still at the DO company's BPTs (`bpt_terakhir in peran.bpt_dari(company)`): `mesin.kirim` lets another company's machine take a Beredar cylinder, which a return DO's cancel would otherwise pull back (leak hunt, mesin Task 3).
- Checks: `bpt.replikasi._check`, `.kunci._check`, `.skema._check`, `.simpan._check`, `.periksa._check`, `.arsip._check`, `.cocok._check`,
  `.cocok._check_salinan`, `.salinan._check_terapkan`, `.salinan._check_putaran`, `.salinan._check_alokasi`, `.salinan._check_spk` (all rolled back; the last four are
  function names, not `._check`; `periksa`, `arsip`, `cocok` and `salinan` ones need `seed_demo`), `.auth._check`
  (real HTTP, commits a throwaway user), `.sumber._check` (real HTTP, commits throwaway users), `.sumber._check_gerbang` (function name; real HTTP on a faked sumber, commits throwaway users and a session; tunggal or sumber `*.localhost` site other than bpt.localhost, or `bpt_cek_gerbang: 1`), `.log._check` (part 1 rolled back, part 2 commits), `.akun._check` (part 1 rolled back, part 2 real sign-ins, commits throwaway users), `.akun._check_admin` (function name; rolled back; needs migrate and seed_demo). `bpt.mesin._check` (part 3 real HTTP, commits throwaway machines), `bpt.mesin._check_kirim` (function name; rolled back). The committing checks
  (`log`, `sumber`, `auth`, `akun`, `mesin`) clean up after themselves; `log`, `sumber`, `akun` and `mesin` also refuse to run (assert) unless the real
  config is mode tunggal and Log Replikasi is empty, so they never number real data. `konfig_uji` is only for checks: the
  committing ones above plus `periksa`, `arsip`, `cocok._check_salinan`, `salinan._check_terapkan` and `._check_putaran`.
- **Endpoint guard** (`sumber.py`, §6.2). Layer 0 (`sumber.saring_gerbang`, before_request right after
  `tembolok.pasang`; leak-hunt R1 of P4, 2026-11-06): nginx pins the path but cannot see a body, and Frappe dispatches
  on a `cmd` field (query or body) and resumes a `sid` field before it looks at the path, so an allowed gate path
  could run any allow_guest method as Guest or any whitelisted method as a Desk user. A request is judged when it
  carries `X-BPT-Gerbang`, its path is in `JALUR_GERBANG` (`/api/method/` + `METODE`), or `blokir.panggilan()`
  resolves it to a `METODE` method by any spelling (`cmd`, v2, a trailing slash); it then needs mode sumber, the gate
  secret (`bpt_replikasi_gerbang` >= 32 chars, `hmac.compare_digest`; broken config refuses), exactly a gate path, no
  `cmd` anywhere in `form_dict`/query/form (a multipart `name*=utf-8''%63md` decodes to `cmd` too), no `sid` field or
  session cookie (an empty or Guest one is fine: the puller's case), a Guest session (the token is read later, in
  `validate_auth`), and `blokir.panggilan()` == the path's method (a `panggilan()` that raises is `0:metode` too, never
  a 500). Refusals `tolak_terbatas` with reasons `0:mode`, `0:gerbang-config`, `0:gerbang`, `0:jalur`, `0:cmd`,
  `0:sid`, `0:sesi`, `0:metode` (audit user Guest, or the resumed session's user). The throttle is per (reason, user)
  and nearly every layer-0 caller is Guest, so a flood of one reason shows as one line a minute whose next line
  carries the `ditahan` count, not one line per caller. Check: `sumber._check_gerbang` (WSGI on a faked sumber,
  commits throwaway users and a session, cleans up; refused unless the site is `*.localhost` other than
  bpt.localhost, or its real config holds `bpt_cek_gerbang: 1`, `sumber.cek_gerbang_boleh`). Layer 4b (`auth.saring_token`): a user with role `replikasi.PERAN`
  (never Administrator, `pengguna_replikasi`) may only call `sumber.METODE`, by `Authorization: token`, in mode sumber;
  every other request of it is refused: a session (a `sid` cookie other than Guest, or `frappe.session.sid` that
  is not the user, as a token login leaves it), a header that is not exactly `key:secret`, or a key that is not
  the user's own (Frappe keeps a cookie's user when a token header comes too, and silently ignores a token that
  does not split into `key:secret`; shared with machine accounts as `auth._token_sendiri`, which also refuses a
  `Frappe-Authorization-Source` other than User; the machine branch: Machine ingestion, below). Layer 5 (`_jaga()`, first in every endpoint): the caller is a replication
  user, else refused first with the same text and an audit line throttled to one per user per minute
  (`replikasi.audit_terbatas`, key `bpt_replikasi_tolak:<jenis>:<user>`, same incrby-then-expire), so a Desk user
  looping `tarik` cannot flush the audit log (every later refusal of layer 5, `tolak:batas` too, goes through `replikasi.tolak_terbatas`: one line per user and reason and minute, the next line of a reason carries `ditahan`); mode sumber; `X-BPT-Gerbang` equals config `bpt_replikasi_gerbang` (>= 32 chars, `hmac.compare_digest`); the user is in
  `bpt_replikasi_klien = {email: {"sidik": [sha256 hex], "ip": [CIDR]}}`; `sidik(X-BPT-Sertifikat)` (nginx's escaped
  PEM, DER hashed) is in that user's list; `X-BPT-IP` (never `X-Forwarded-For`) is in its networks; Redis rate limit
  per fingerprint (`BATAS_PANGGIL` 120/60 s, config `bpt_replikasi_batas_panggil`, not an integer refuses) gives 429; `incrby` first, then `expire` when the count is 1 or the key has no TTL, so a key never lives without one. nginx overwrites the three
  `X-BPT-*` headers (P4). Broken config refuses. Every refusal is `replikasi.tolak`: one text "Ditolak. ID <id>", the
  reason only in `replikasi.audit`'s JSON lines in `sites/<site>/logs/bpt.replikasi.log*` (10 MB x 10 rotated files; never the gate, a PEM or a
  record). `_jaga` logs `lolos`, the endpoint the one `ok` line per call. `buat_klien(email, keluar)` (mode sumber) creates or rotates the Website User and its key, written
  `key:secret` 0600 to `keluar`, which must be a new path (an existing file or symlink is refused before any write; a rotation names a new file or removes the old one first); then fill `bpt_replikasi_klien`. It refuses an existing user with any other role (never demotes a real account).
  The token gate's refusal of any other non-admin token caller (text `auth.TOLAK`, unchanged) logs through
  `audit_terbatas` too (jenis `token`): a Desk user can send a token header with its cookie in a loop. Every audit
  `path` is `replikasi.jalur()`, cut to 200 characters (the caller picks the path).
  **Revocation timing** (measured 2026-11-06 through the real nginx, `GERBANG=nginx` over a `ca_replikasi.sh` folder, the
  bench behind it): replacing the client's `sidik` in `bpt_replikasi_klien` (`bench set-config -p`) made `tarik` answer
  403 "Ditolak" after 9 s (polled every 2 s; the site_config cache holds at most 60 s), and the copy's next `putaran`
  stored `sumber:403 ditolak`; putting the right `sidik` back was accepted again within 37 s (still 403 a few seconds after). `ca_replikasi.sh cabut`
  plus copying `crl.pem` into the container and `nginx -s reload` gave HTTP 400 within 2 s of the reload (nginx's
  client-certificate check answers; the handshake completes, and no request reaches the bench). That `cabut` revokes the
  folder's `klien-onprem`, so the next nginx e2e run needs a fresh folder. Revoke by `sidik` for an urgent cut and by CRL as the
  permanent one; on the droplet the CRL needs the same `nginx -t` then `systemctl reload nginx`.
- **Device host layer 0** (`bpt/perangkat_gerbang.py`, integrasi-lokasi Phase 1 Task 1.2a): the twin of
  `sumber.saring_gerbang` for `mesin.<domain>`, keyed on `X-BPT-Gerbang-Mesin`; before_request right after it
  (restart `bench start` and clear-cache after pulling: `hooks.py` gained it). Tables: `METODE` (`bpt.mesin.kirim`,
  `bpt.spbe.kirim`, `bpt.perangkat.lapor`, `bpt.perangkat.perpanjang`, `bpt.perangkat.aktivasi`; nginx's `location =`
  list must match, `render.py periksa`), `JALUR` (`/api/method/` + each), `TANPA_SERTIFIKAT` (`aktivasi` only: a PC not
  yet activated has no certificate), `MODE` (tunggal, sumber). It judges a request that carries `X-BPT-Gerbang-Mesin`,
  uses a `JALUR` path, or resolves (`blokir.panggilan()`) to a `METODE` method by any spelling (`cmd` on any path, v2,
  a trailing slash); then, in this order, refusing `tolak_terbatas` with `0m:<alasan>`: mode in `MODE` (`0m:mode`),
  `bpt_mesin_gerbang` a string of 32+ (`0m:gerbang-config`), the header equal to it in constant time (`0m:gerbang`),
  exactly a `JALUR` path (`0m:jalur`), no `cmd` in form_dict/query/form (`0m:cmd`), no `sid` field or session cookie
  (`0m:sid`), a Guest session (`0m:sesi`), `blokir.panggilan()` equal to the path's method (`0m:metode`, a raising
  `panggilan` too, never a 500), and, except on `TANPA_SERTIFIKAT`, a PEM-shaped `X-BPT-Sertifikat` (`0m:sertifikat`).
  The certificate is only checked for shape here (`sumber.sidik` base64-decodes what sits between the PEM markers;
  nginx verifies the chain and the CRL); `sidik()` = `sumber.sidik(X-BPT-Sertifikat)`,
  trustworthy only on a request layer 0 passed, is what `perangkat.jaga` compares with a device row. The four new
  methods (`bpt/perangkat.py` `aktivasi` (allow_guest), `lapor`, `perpanjang`; `bpt/spbe.py` `kirim`; all POST,
  untyped parameters): the three of `perangkat` are real since Phase 2 (Site PCs, below), `spbe.kirim` since Phase 4
  (SPBE data, below). Check:
  `bench --site cloud.localhost execute bpt.perangkat_gerbang._check` (WSGI on a faked sumber, commits a throwaway Desk
  user `cek-gerbang-mesin-desk@contoh.invalid` and its session, cleans up; same site guard as `sumber._check_gerbang`,
  `sumber.cek_gerbang_boleh`): the hook order, the method table, every refusal code, `cmd`/`sid` in every form on the
  `aktivasi` path, the other doors (`/?cmd=`, v2, trailing slash, `/app?cmd=`), the throttle, no secret, body, sid or
  certificate in the log. Test helpers: `_sertifikat_uji()` (escaped PEM of a fresh self-signed P-256 certificate) and
  `_tanpa_saring()` (layer 0 off inside, for checks of the layers behind it).
- **Site PCs** (`bpt/perangkat.py`, DocType `Perangkat Lokasi`, integrasi-lokasi Phase 2, started in Task 2.1): a PC at
  a bengkel (`jenis` Mesin, account role Mesin BPT) or a SPBE plant (`jenis` SPBE, role `Gate SPBE`,
  `perangkat.PERAN_SPBE`, made by `perangkat.pastikan` from `ensure_setup`, `desk_access` 0, no 2FA flag) is one row,
  named `PL-.#####`, `in_create` (no New button). Tables: `JENIS` (kind -> role), `STATUS` (Menunggu aktivasi, Aktif,
  Dicabut). Fields: `jenis`, `plant_floor` (a BPT: required for jenis Mesin only, `mandatory_depends_on` plus the
  controller's `validate`, "BPT wajib untuk PC Mesin."; a SPBE row has none), `spbe` (Link SPBE, read only: a PC SPBE's
  plant; Phase 4 Task 1), `user` (its machine account), `status`, `kode_hash` and
  `kode_berlaku_sampai` (the activation code's hash and expiry; never the code), `sidik` and `sidik_lama` with
  `sidik_lama_sampai` (certificate fingerprint, the previous one valid for a grace window), `sertifikat_sampai`, and
  what `lapor` stores: `terakhir_lapor`, `antrian`, `tertua`, `karantina`, `karantina_dialarm`, `versi_agen`; every
  field `no_copy`. Identity is made in the cloud (the PC's key never leaves it). The only permission row is System
  Manager read; a row changes only through `bpt.perangkat` (tambah, aktivasi, lapor, perpanjang, cabut), which set
  `frappe.flags.bpt_perangkat`: the controller's `validate` and `on_trash` refuse every other insert, save or
  delete, Administrator included ("Perangkat Lokasi hanya diubah oleh sistem.", the Status Replikasi pattern). Not
  replicated: not in `skema.REPLIKA` or `ANAK` (`skema.kolom` refuses it), the copy holds the DocType empty and never
  sees a PC. Check: `bench --site bpt.localhost execute bpt.perangkat._check` (meta, field list, permissions, not
  sent, the role, the fence; inserts one row and rolls back); the Phase 2 methods have `_check_aktivasi` (Tambah PC
  and `aktivasi`) and `_check_umur` (`jaga`, `lapor`, `perpanjang`, `cabut`, the alarm), below. **Alarm** (Task 2.3b): cron `*/5 * * * *` → `perangkat.alarm()` (cloud only, else 0; never
  raises: an error is rolled back and audited `alarm:galat` with the class name). One read of the Aktif rows that are
  stale (`terakhir_lapor`, else `modified`, older than `MENIT_BASI` 5), queued above `ANTRIAN_MAKS` 1000, with a
  `tertua` older than `HARI_TERTUA` 3 days, or a `karantina` above `karantina_dialarm`; per row the reasons
  `lapor-basi`, `antrian`, `karantina`, `antrian-tua` in that order, then one Redis key `bpt_perangkat_alarm:<nama>`
  (`DETIK_ALARM` 3600, set with nx: only the winner writes) and (up to `ALARM_RINGKAS` 20 winners in a run) one Notification Log (type Alert, subject `PC <nama>
  (<jenis>, <bpt_kode or the SPBE's kode or ->>): <reasons>`) per enabled System Manager (own Has Role rows) plus Administrator once;
  `karantina_dialarm` is raised by `alarm` to `least(current karantina, the snapshot's)` in one locking UPDATE (a drain
  that `lapor` made after the snapshot is not overwritten) and lowered with `karantina` by `lapor` (`min`, under the
  row lock), so a quarantine alarms once per rise, also after the agent drained it. The hour keys a run sets are deleted when it
  fails (its logs are rolled back, so those PCs must alarm next run), the subject shows `-` for a PC with neither a BPT code nor a SPBE (`_check_umur` replays a SPBE PC).
  `blokir` keeps Notification Log on the bell and Perangkat Lokasi is not blocked (module BPT), so a System Manager
  opens the row from the bell. Aggregation: when more than `ALARM_RINGKAS` 20 PCs win their hour key in one run, each
  enabled System Manager (and Administrator once) gets one summary Notification Log instead of one per PC: no
  `document_name`, `link` `ALARM_LINK` (`/desk/perangkat-lokasi?status=Aktif`, the active PC list: without it the bell
  opens the log's own name as a Perangkat Lokasi form, "not found"), subject `<n> PC bermasalah: <counts>. <names>
  (+k lainnya)`, where `<counts>` is `<reason> <count>` joined by `, ` for each reason with a count above 0 in
  `ALASAN` order (e.g. `lapor-basi 21, antrian 1`), `<names>` the first `ALARM_NAMA` 10 names by `p.name` joined by
  `, ` (`SQL_ALARM` is `order by p.name`), and ` (+k lainnya)` only when more than 10. Up to 20 stays one log per PC.
  Hour keys and `karantina_dialarm` are set for every winner either way, and a failed run still deletes its keys.
  Check: `bpt.perangkat._check_umur` (alarm part, asserting on the test PCs' logs only; replays exactly 20 PCs
  (per-PC logs) and 21 (one summary, a second run writes nothing)).
- **Site PC methods** (Tasks 2.2a and 2.3a; contract `docs/superpowers/specs/2026-11-14-kontrak-perangkat-v1.md`).
  - **Config.** Cloud only, set by hand: `bpt_mode` sumber, `bpt_mesin_gerbang` (32+ characters, the device host's
    secret) and `bpt_ca_perangkat`, the path of the device intermediate's bundle (PKCS#8 key, intermediate certificate,
    root; 0600, no group or other bits, a regular file, the key must be the intermediate's), read on every call so a
    replaced bundle works at once. `bpt_mesin` gates `mesin.kirim` only; `aktivasi`, `lapor`, `perpanjang` and
    `spbe.kirim` do not need it. The Bengkel page's `daftar().mesin_aktif` is true with the secret and
    `perangkat.ca_siap()` alone (Phase 4 Task 2: a cloud with SPBE PCs only activates too), else it warns "Aktivasi PC
    belum aktif di server ini."; `bengkel._check` asserts it with `bpt_mesin` 0 and 1.
  - **`tambah(lokasi, jenis)`** (POST, System Manager or Administrator, mode sumber; `bengkel._jaga`): `jenis` Mesin
    takes a Plant Floor in `lokasi` (`bengkel._lantai`), `jenis` SPBE takes a SPBE name (else "SPBE tidak ada." on
    `lokasi`) and stores it in `spbe`, with no Plant Floor. A
    row Menunggu aktivasi with a code of 12 Crockford characters from `secrets` (60 bits, typed `O I L` read as `0 1 1`),
    valid `KODE_MENIT` 30 minutes, stored only as its SHA-256. The code is in this answer only, as `XXXX-XXXX-XXXX` and
    a QR (base64 SVG), never again.
  - **`aktivasi(kode, jenis, csr, versi_agen)`** (Guest, POST, untyped parameters; the PC has no identity yet). Order:
    mode not sumber then 503; the gate secret then 403 "Ditolak. ID" (`perangkat:mode`, `gerbang-config`, `gerbang`); the
    CA bundle then 503; a non-Guest session then 403 (`perangkat:sesi`: an Administrator token riding the call); the
    failure counters then 429 (`GAGAL_IP` 5 per 600 s per `X-BPT-IP`, `GAGAL_SITUS` 100 per 3600 s site-wide; the site cap
    has its own audit reason `tolak:batas-situs`); the fields then 417 "Parameter tidak valid." (not counted: it guesses
    no code); the code then 403 `TEKS_KODE` (counted; a wrong, expired, used or other-kind code is the same answer, and
    so is a deactivated bengkel's waiting code, audit `tolak:nonaktif`); the CSR then 400 `TEKS_CSR` (not counted, the
    code stays valid: EC P-256 or RSA 3072/4096, signature verified, subject ignored). Then one transaction: the account
    (a Mesin PC: `mesin.siapkan_mesin`, `rotasi=False`, role by `JENIS`; a SPBE PC: `perangkat.siapkan_spbe`,
    `spbe-<SPBE kode>-<nama>@mesin.invalid`, no BPT; both through the shared `mesin._buat_akun`), a leaf of `HARI_SERTIFIKAT` 90 days from `terbitkan`
    (CN = the row name, clientAuth, keyUsage digitalSignature, SKI and AKI), the row Aktif with its `sidik` (SHA-256 of
    the leaf's DER), the code cleared, and a commit; the answer has the key, secret, leaf, intermediate, name, kind and
    expiry. The row is found by the hash's index and then locked by primary key (two activations of one code: the loser
    gets the 403, not a deadlock 417). No 5xx by exception: Frappe stores every frame's locals (code, CSR) in Error Log
    for status >= 500, so the 503 is a plain response (`_belum`), the CA is loaded once before the code is looked at, and
    an unexpected error is rolled back and cut to a 417 "Gagal memproses. Coba lagi." (`_tanpa_galat`, the class name only
    in the audit line `galat`). The account step's own refusals (`siapkan_mesin`'s texts name the BPT's state or an
    e-mail: a BPT without `bpt_kode`, an e-mail taken) get the same 417: rolled back to a savepoint, Frappe's messages
    cleared, audit `galat` with the class name and `sebab: akun`, not counted, the code stays usable
    (`_check_aktivasi` replays it). `_kosongkan_form` empties `form_dict` first. `_aktivasi`'s account, leaf and row
    steps are factored into `_aktifkan(pl, jenis, permintaan, versi_agen, ca, baris)` (no commit, no `ok` audit line),
    shared with `_uji_massal`. `_check_aktivasi` also injects an unexpected error (`terbitkan` raising after the
    account step): 417 `TEKS_GAGAL`, account and row rolled back, no Error Log row, one audit line `galat`, the
    exception text nowhere in the log.
  - **`jaga(jenis)`** (first in `lapor`, `perpanjang`, `spbe.kirim` and, in mode sumber, `mesin.kirim`): the gate secret
    again inside (`_gerbang`, so no method leans on the cached hook alone, leak-hunter L1); the row by the caller's own
    `user` (an Administrator token with a PC's certificate finds none, L2); status Aktif; the kind when given; the BPT
    not deactivated (only a row with a `plant_floor`: a SPBE PC has none); the certificate: `sidik`, or `sidik_lama` while `sidik_lama_sampai` is ahead (the 7-day overlap,
    `HARI_SIDIK_LAMA`; the first call with the current sidik clears the old one). It returns the row's `plant_floor`
    and `spbe` (one is empty). Refusals `perangkat:<alasan>`
    (`mode`, `gerbang-config`, `gerbang`, `tidak-ada`, `status`, `jenis`, `nonaktif`, `sidik`), always "Ditolak. ID <id>".
  - **`lapor(antrian, tertua, versi_agen, karantina)`** (every 60 s): limit 5 per 60 s per account (429), values checked
    by exact type and range (417 `TEKS_PARAM`, audit `tolak:parameter`), stored on the row; answers `{perpanjang,
    waktu_server}` (the cloud's clock for the agent's skew check).
  - **`perpanjang(csr)`**: order `jaga`, the CA (503), the limit (5 per 3600 s), then 409 "Belum waktunya perpanjang."
    unless within `HARI_PERPANJANG` 30 days of `sertifikat_sampai` or still on `sidik_lama`, then the CSR (400), then a new
    leaf. The current sidik moves to `sidik_lama` for 7 days (a renewal from `sidik_lama` keeps it). Runbook note: a thief
    holding the token, the old leaf and the old key can renew inside that window, so retire old keys with the disk, and
    Cabut ends it.
  - **`cabut(nama)`** (POST, System Manager or Administrator): the row Dicabut, code cleared, the account disabled with a
    new random key and secret (never returned), its `bpt_nonaktif_bengkel` mark cleared (`bengkel.aktifkan(1)` must not
    bring it back) and its sessions ended; every device method then answers `perangkat:status`. nginx's CRL is the
    permanent cut at TLS.
  - **`METODE_PERAN`** (`perangkat.py`): role to the methods its token may call (Mesin BPT: `mesin.kirim`, `lapor`,
    `perpanjang`; Gate SPBE: `spbe.kirim`, `lapor`, `perpanjang`). `auth._saring_mesin` and `perangkat.pengguna_pc` read
    it; an account must hold exactly one of the two roles (both is `mesin:peran`).
  - **Audit and logs.** Two files. `bpt.perangkat.log` (`perangkat.audit`): `tambah`, `ok`, `perpanjang`, `cabut`,
    `tolak:kode`, `tolak:nonaktif`, `tolak:csr`, `tolak:dini`, lapor's `tolak:parameter`, `galat`, `alarm:galat`. The gate,
    session, rate-limit, parameter and 503 refusals of `aktivasi` (`tolak:belum`, `tolak:batas`, `tolak:batas-situs`,
    `tolak:parameter`) go to `bpt.replikasi.log` through `tolak_terbatas`/`audit_terbatas`: one line a minute per reason (per address
    for `tolak:batas`, site-wide for `tolak:batas-situs` and `tolak:parameter`) with `ditahan` (the calls held back), since any stranger behind the gate can loop them. `tolak:parameter` is throttled
    site-wide (one line a minute for the whole site; the line records the IP of the call that wrote it), not per address. Never logged
    (`LARANGAN_AUDIT`: `kode`, `csr`, `api_secret`, `kunci`, refused by `audit` itself): the code, the CSR, the key, the
    secret or a body.
  - **Deactivated bengkel.** `bengkel.aktifkan(0)` clears the waiting codes and disables the Mesin PC accounts (marked;
    found by `User.bpt_mesin_bpt`, so a SPBE PC follows no bengkel and only Cabut stops it);
    `aktifkan(1)` brings back only the marked ones, so a Dicabut PC stays off. Known limit: in a narrow race, an
    `aktivasi` that runs while `aktifkan(0)` is mid-commit can leave one enabled, unmarked Mesin PC account. Its data stays
    shut (`jaga` refuses it `perangkat:nonaktif` while `bpt_nonaktif` is set); the fix is `Cabut` on that PC.
  - **Checks.** `bpt.perangkat._check_aktivasi`, `_check_umur`, `_check_massal` and `bengkel._check` (rolled back, a faked sumber with a
    throwaway CA; on a site whose real mode is sumber they refuse unless `sumber.cek_gerbang_boleh` passes, since they
    clear throttle windows); `tools/uji_perangkat.sh` and e2e checks 8 and 10 run the real flow (`.claude/rules/tools.md`).
  - **Bulk activation and a limit** (integrasi-lokasi-lanjutan Task 1, load test 100 PCs LULUS, agen-lokasi PR #4):
    bench-only `perangkat._uji_massal(jumlah_mesin, jumlah_spbe, keluar)` (never whitelisted; guard `_uji_boleh()`:
    real mode sumber and `sumber.cek_gerbang_boleh`, plus the folder `_uji_siapkan` makes; `bench --site cloud.localhost
    execute bpt.perangkat._uji_massal --args "[<mesin>, <spbe>, '<new folder>']"`). Each count is 0..`MASSAL_MAKS`
    1200, `keluar` must not exist and must not lie under `sites/<site>/public` or `sites/assets` (`pasang._di_publik`),
    commit every `MASSAL_COMMIT` 50 PCs. It makes `tambah` then a fresh EC P-256 key and CSR then `_aktifkan` per PC,
    writes `<keluar>/mesin-NNN|spbe-NNN/` (0700) with `token`, `sertifikat.pem`, `kunci.pem`, `klien.pem`,
    `rantai.pem`, `nama` (0600, the same six files `pc_tiruan.py aktivasi` writes, `BERKAS_MASSAL`), lists every row in
    `BARIS_UJI`, puts SPBE PC i on test SPBE `UJI-B{i:04d}` (`SPBE_UJI`), and `_uji_bersihkan` removes them all. Mesin
    PCs go only to sample BPTs (`MASSAL_LANTAI`: `bpt_kode` set, `bpt_nonaktif` 0, `bpt_data_contoh` 1; none and
    `jumlah_mesin` > 0 is refused). A crash rolls back up to 49 PCs since the last commit while their folders stay
    (dead credentials; use a new folder). Check: `bpt.perangkat._check_massal`. **Real `aktivasi` is capped at about
    60 new PCs an hour per site** by Frappe's `throttle_user_limit` (User `before_insert`; the 61st gets the generic
    417 `galat`, `sebab: akun`, the code stays usable); `_uji_massal` raises it in its own process only (restored in
    `finally`, site_config untouched). Plan pilot and rollout activations around it, or raise `throttle_user_limit` in
    the cloud's site config for rollout days. The device config (`bpt_ca_perangkat`, `bpt_mesin_gerbang`) needs about
    1 minute (site_config cache) after `_uji_siapkan` before a run.
- **SPBE data** (`bpt/spbe.py` `kirim`, integrasi-lokasi Phase 4 Task 2, Abel 2026-11-14; contract
  `docs/superpowers/specs/2026-11-14-kontrak-spbe-v1.md` sections 1-7). `kirim(versi, kejadian)` (POST, untyped):
  `perangkat._kosongkan_form()` first, the rest inside `perangkat._tanpa_galat`. `_jaga()`: the caller's own Has Role
  rows exactly `{Gate SPBE}` (else `spbe:bukan-spbe`, throttled per user), the per-account limit (`bpt_spbe_batas:<user>`,
  `BATAS_PANGGIL` 60 per 60 s, config `bpt_spbe_batas_panggil`; malformed `spbe:batas-config`, over it 429), mode exactly
  sumber (`spbe:mode`: no tunggal path), `perangkat.jaga("SPBE")`, its row's `spbe` an existing SPBE (`spbe:spbe`), the
  daily cap (`BATAS_HARIAN` 20000 `baru` per SPBE per day, config `bpt_spbe_batas_harian`; malformed
  `spbe:harian-config`). Envelope: `versi` 1 or "1" (never a bool), 1..`BATAS_KEJADIAN` 500 items, body at most
  `mesin.BODY_MAKS`, else 417 "Parameter tidak valid. ID". Then a commit, the SPBE's named lock
  (`mesin.nama_kunci("spbe:" + spbe)`, 5 s, else 503 `{versi, id, kode: "sibuk", hasil: []}`), `proses`, a commit,
  the lock released in `finally`; any other error is rolled back, audited `galat` (class name) and answered 417
  "Gagal memproses. ID". `proses`: every item through `periksa_kejadian` (exact types per `SPEK`/`UMUM`, `GANTI_NAMA`
  `flags` -> `penanda`, `name` -> `nama`; `site_id` ignored; any other key `field-asing`; text with `<`, `>`, a control
  character, U+2028/9 or a lone surrogate `teks-tidak-aman`; writes nothing), `event_id-ganda`/`seq-ganda`, then
  ascending `seq`: after the first temporary code (`SEMENTARA`) every later item `tunda`, also one `periksa` refused
  (contract 3.3: not looked at; an item without a usable `seq` sorts first and keeps its permanent code); `updated_at` or `created_at` more than
  `MENIT_MAJU` 5 minutes ahead of the cloud's clock `waktu-depan` (temporary; every jenis, `max(updated_at, created_at) > depan`); the day's Redis count (`bpt_spbe_harian:<spbe>:<date>`) at the cap
  `batas-harian`; else an upsert by `data.id` in its own savepoint (`mesin._simpan`'s retry: `bentrok` after
  `mesin.TRIES`, another ValidationError `validasi`), committed per `baru`: another SPBE's row `id-spbe-lain`; `created_at-rentang` (permanent, `periksa`) for a `visit`, `transaksi` or `override` (`JENIS[jenis] in cocok.HARIAN`) whose `created_at` is more than `MENIT_MAJU` after its `updated_at` or older than `cocok.TAHUN_MAKS` 10 years: a row dated outside the copy's reconciliation windows would never be compared (masters have no lower bound; the 10-year bound applies to an update of an existing row too, accepted: pilot data is new); a stored
  `(updated_at, seq)` equal or newer `sudah`. `bongkar`/`qc` are `Langkah Kunjungan` rows of this SPBE's visit
  (`induk-tidak-ada` otherwise), compared per `id_sumber`, at most `LANGKAH_MAKS` 40 per visit (a new row past it
  `langkah-penuh`, permanent; an update of a held row applies: one record must stay far under the copy's `UKURAN_MAKS`,
  else `tarik` answers `terlalu-besar` for ever, and within `periksa.ANAK_MAKS` 40, else the copy refuses the page
  `anak-terlalu-banyak` and stops pulling; `spbe._check` asserts `LANGKAH_MAKS <= periksa.ANAK_MAKS`); the parent's `updated_at`/`seq` stay. `seq` is a Long Int (bigint) on every SPBE DocType, so the
  contract's 2^53 - 1 is stored exactly (`_check_kirim` case `seq-maks`); it is `tidak` in `skema`, never sent. Any `baru`:
  `utils.publish_spbe(spbe)` (event `bpt_spbe` on the SPBE's doc room, after commit). One audit line per batch in
  `logs/bpt.spbe.log`, never a payload. Writes are Documents only (`log._check` has no entry for it). Checks:
  `bpt.spbe._check` (read only: the tables against the contract's section 4 and the DocTypes) and
  `bpt.spbe._check_kirim` (rolled back: `proses` with hand-made `jaga` dicts, then `kirim` in tunggal and on a faked
  sumber); `tools/uji_perangkat.sh`'s `spbe` step posts a real batch. **Data Kendaraan** (Task 3): `spbe.data(spbe)` (GET;
  System Manager, Pertamina, Pertamina MOR, else "Tidak diizinkan."): every read through `frappe.get_list`, so the
  MOR hooks scope it; an unreadable `spbe` answers the same shape with `pilih` None and empty lists; overrides joined by
  the visit's `in_attempt_id`/`out_attempt_id`. The copy refreshes it too: `salinan.terapkan`'s result carries `spbe`,
  the SPBEs before and after: written, renamed or archived SPBE rows and the old and new `spbe` of written, renamed or
  archived SPBE data rows (`salinan._spbe`, read before and after each upsert in `tulis_rekaman`, around renames and
  before each archive), so a visit moved to another SPBE or archived refetches its old SPBE's Data Kendaraan page too;
  `setelah_commit` calls `utils.publish_spbe` once per name. Checks `bpt.spbe._check_data`, `salinan._check_terapkan`
  (steps 1b and 1c: a visit moved to a second SPBE publishes both, its archive publishes the new one),
  `tools/kendaraan_desk.mjs`. `data` leaves out rows with `deleted_at` (`HIDUP`). Dev helpers (bench only):
  `spbe.siapkan_uji` (cloud) and `spbe.isi_uji` (tunggal, a `*.localhost` site or `bpt_cek_gerbang` 1 only: the demo
  droplet is tunggal too; guards shared as `_jaga_uji`), `spbe.isi_demo(kode, mor, aksi)` (same guards, Abel 2026-11-16:
  every jenis filled with invented companies and plates, `riwayat` = masters plus 10 hours of visits, `masuk` one
  truck in, `keluar` the oldest demo truck inside completes; uuid5 ids, so `keluar` rebuilds the same document and
  children), `spbe.demo_langkah(kode, mor)` (the SPBE Demo switch's step, `bpt/spbe_demo.py`: the history first, then
  one truck out and one in every minute, two `_isi_demo` aksi `otomatis` calls; guarded by `_jaga_tunggal` only, no site guard, since the
  demo droplet is tunggal; `isi_uji` and `isi_demo` keep `_jaga_uji`), `tools/spbe_tiruan.py` (`tools.md`); e2e check 11 runs the whole path on two sites.
- **SPBE DocTypes** (Phase 4, all replicated, read by System Manager, Pertamina and Pertamina MOR, its MOR's:
  `peran.kondisi_spbe`/`kondisi_data_spbe`/`boleh_spbe`, `peran.md`): **SPBE** (named by `kode`, with `mor`; `kode`,
  `nama_spbe` and `kota` refuse HTML characters, `utils.NAMA_FIELD`/`TEKS_FIELD`; our team creates the rows in Desk), and per
  SPBE, named by the PC's `data.id`: **Perusahaan SPBE**, **Kendaraan SPBE**, **Awak SPBE**, **Dokumen SPBE**, **Kunjungan
  SPBE** (child **Langkah Kunjungan**: bongkar and qc rows), **Transaksi SPBE**, **Override SPBE**. Each data row keeps `seq`
  (Long Int, the PC's sync order, never replicated) and `deleted_at` (such a row is left off Data Kendaraan); `spbe` is
  indexed (the MOR subqueries). Two SPBE concepts coexist: this DocType "SPBE" (the gate data, scope Pertamina/MOR, PC
  role Gate SPBE) and Samuel's SPBE site, a Plant Floor with `bpt_jenis` SPBE (map, stations, downtime; roles Pemilik
  SPBE and SPBE User, `peran.md`). Known gap: the SPBE gate DocType and the SPBE Plant Floor are not linked yet.
- **Data Kendaraan page** (Abel 2026-11-09, released Phase 4 Task 3, 2026-11-14): `desktop_icon/data_kendaraan.json` (labelled "Data Kendaraan" like its sidebar: Frappe's `DesktopIcon.is_permitted` finds the sidebar by the icon's label, so the old "Vehicle Data" icon never showed; patch `ikon_data_kendaraan` drops it, Abel 2026-11-16), idx 9,
  a Link to the sidebar `workspace_sidebar/data_kendaraan.json` (in `blokir.SIDEBAR_TETAP`: Page `data-kendaraan` first,
  then the SPBE list), roles System Manager, Pertamina, Pertamina MOR only (owners and operators lost it: Samuel's
  decision), on every package. Page `data-kendaraan` (same roles) → `public/js/data_kendaraan.bundle.js`: one SPBE
  picked, its 200 newest visits (Plat, Perusahaan, Jenis, Status Di dalam/Selesai/Batal, Masuk, Keluar, Dokumen,
  Hold/Override, its codes and actions in plain words: the bundle's `HOLD`, `AKSI`) and its vehicles, on two tabs Kunjungan and Kendaraan with their counts (Abel 2026-11-16), from
  `spbe.data`; a visit's Dokumen cell opens "Detail Dokumen" (a Dialog: the document's `KOLOM_DOKUMEN`, read by `get_list`,
  so MOR-scoped, sent as each visit's `dokumen`). Gate data only (Samuel 2026-11-16): no product, quantity or GR/GI;
  cylinder figures belong to the SPBE's own system, BPT's to BPT (Transaksi SPBE is still received and replicated);
  every value through `textContent`; live by the SPBE's doc room
  (`bpt_spbe`, payload `{spbe}`, `utils.publish_spbe`; the copy publishes after each page, `salinan.setelah_commit`), left
  on page hide; a failed call is the inline "Data belum bisa dimuat.", never a dialog. Test: `node tools/kendaraan_desk.mjs`.
- **Writes that skip doc_events** (`db.set_value`, `db.delete`, `bulk_insert`, `bulk_update`, raw SQL on a replicated
  DocType) must call `log.catat`/`catat_banyak` right after. `log.tulis_tak_tercatat()` scans `bpt/**` and
  `deploy/**`: those calls with the DocType as a string or in a variable, `_bulk`, `frappe.qb.update` and SQL on a
  named or variable table; `log._check` fails on a new one. Once logged (or proven to touch no replicated DocType),
  add it to `log.TULIS_TERCATAT` with its count and the reason (`setup.isi_proses_contoh` was missed until
  2026-10-26). Patches under `bpt/patches/` are scanned too: one that writes a replicated DocType by SQL logs it
  and gets its entry (`jejak_tanpa_sudut`); a patch that must not run on a copy returns only for mode exactly
  `salinan` and calls `pastikan_mode()` first, so a typo'd mode fails migrate instead of marking the patch done.
- **No merge of a replicated record** outside mode tunggal (final review I2): doc_events `"*"` `before_rename` →
  `log.tolak_gabung` refuses a rename with merge of a `REPLIKA` DocType in mode sumber and in an unknown mode (fail
  closed, like the copy's fences); Desk's rename dialog offers "merge with existing" for Workstation, Workstation
  Type and Plant Floor, and the copy could never follow a `gabung` row (`periksa` refuses it, a second fence).
- **Sequencer** `log.urutkan()` numbers committed log rows (`urutan`) under a per-database `GET_LOCK(log._kunci(), 0)`:
  busy returns 0 without waiting. It commits the caller's transaction (twice), so call it only at the start of
  `tarik`; it refuses inside a doc_event (commit is a no-op there) and rolls back before releasing the lock on any
  error. It commits first for a fresh snapshot, reads unnumbered rows without locks, and updates them by
  primary key only. Never `update ... where urutan is null`: that range scan waits on an open transaction's rows.
  `log._check` part 2 proves it with a second DB connection and commits (standalone site, empty log; it deletes
  its rows in `finally`).
- **Initial fill and retention.** `log.isi_awal()` (mode sumber only) logs a `simpan` for every existing record in
  `REPLIKA` order; run it once when the cloud switches to sumber. `log.konfirmasi(user, kursor)` keeps a client's
  confirmed cursor in Redis (`bpt_replikasi_kursor:<user>`, never goes back; not `set_default`, which clears the whole
  site cache). Daily `log.bersihkan()` deletes rows below the lowest confirmed cursor of every client in
  `bpt_replikasi_klien` and older than `RETENSI_HARI` (30); the row AT that cursor stays (`tarik` checks the cursor
  against its fingerprint). No clients, or one without a confirmation, deletes
  nothing. The newest numbered row is never deleted, so numbering cannot restart. It skips when the sequencer lock is busy.
- **`tarik(versi, kursor, batas=500, tanda="")`** (§6.2): `_jaga()`, parameters (`versi == VERSI`, `kursor >= 0`,
  `1 <= batas <= BATAS_HALAMAN` 1000, `tanda` a string of at most `TANDA_MAKS` 64) else 417 "Parameter tidak valid. ID"; `max_statement_time = 30`; `urutkan()`
  (commits; a GET is rolled back at the end, so the numbers must be committed there), then every read shares one
  snapshot. `kursor > urutan_terakhir()` is 417 "Kursor di depan sumber" (cloud restored from an old backup: on-prem
  alarms and resyncs in full), checked before `konfirmasi` so a future cursor never lets `bersihkan` purge.
  `kursor < log.urutan_terendah() - 1`, or a `kursor > 0` below the oldest row (its own row is purged, so it cannot be
  checked), is 417 "Kursor terlalu lama" with an audit line: the rows after it are purged (a client added after a
  purge, or on-prem restored to an old cursor), so the page would silently miss them. **Restore check (final review
  I4):** a `kursor > 0` must come with `tanda` equal to `log.tanda(kursor)`, the fingerprint of the log row at that
  number (`<name>:<creation to the microsecond>`); a missing row or another fingerprint is 417 "Kursor di depan
  sumber" too (audit `kursor_tanda`): a cloud restored from a backup that numbered past the copy's cursor again
  reuses the autoincrement names with another `creation`. Every answer carries `tanda` of its `urutan_terakhir`; the
  copy stores it as `Status Replikasi.tanda_kursor` with the cursor and sends it on every `tarik` (also `cocokkan`'s
  probe). Cursor 0 has none.
  `halaman(kursor, batas)` (no auth, tested directly): log rows `urutan > kursor`, `batas + 1` read for `ada_lagi`;
  rows of a DocType outside `REPLIKA` are skipped but move the cursor. `ganti_nama` (applied first on-prem, `urutan`
  order), then `rekaman` (current rows via `skema.baca`) in `REPLIKA` order, then `hapus`. A touched name that is
  gone because a later (or not yet numbered) rename moved it away is skipped, not deleted: the rename's page carries
  the new name. `urutan_terakhir` is the page's last row, or `kursor` when empty. Names are compared folded
  (`_lipat`: casefold, trailing spaces dropped) like MariaDB's collation, because Frappe logs a rename's `old` as typed.
- Every endpoint runs inside `sumber._batas_waktu(jaga, metode)`: each statement under `max_statement_time`
  (`BATAS_DETIK` 30), and one 30 s budget per request that `cocok` spends query by query (`cocok._jatah`: before each
  query, refuse once the deadline passed, else limit the statement to what is left, 1 s to `JATAH_MAKS`), so the six
  scans of one `ringkasan` can't hold the database 6 x 30 s. A statement killed by the limit (MariaDB 1969, which
  Frappe passes on as the driver's raw OperationalError; its QueryTimeoutError is a lock wait) or a spent budget is
  417 "Waktu habis. ID" with a `tolak:waktu` audit line (`metode`, `sebab` kueri or anggaran), never a bare 500. The
  connection's old max_statement_time is put back afterwards. A broken parameter is 417 "Parameter tidak valid. ID"
  (`_tolak_parameter`, audit `tolak:parameter`, nothing echoed back); every success writes one `ok` audit line with
  `metode` and counts. `METODE` is `tarik`, `ringkasan`, `daftar`, `ambil`, `alokasi`, `spk` (nginx's `location =` list must match, P4;
  `spk`'s body may be 12m, the others 2m).
- **Content hashes** (`cocok.py`, §6.4): computed in MariaDB, the same SQL on both sides, no rows pulled into Python.
  Row hash = `CAST(CONV(LEFT(MD5(CONCAT_WS(0x1f, IFNULL(col, '')...)), 16), 16, 10) AS UNSIGNED)` over
  `skema.kolom()` in order (IFNULL: CONCAT_WS skips NULLs); a Jejak row hashes its `kolom()` plus `parent` and is
  XORed into its parent's. Partition = `BIT_XOR` of its rows (order-free), sent as `[jumlah, 16 hex]`, `jumlah`
  counting parents. Partitions (`PARTISI`, exactly `REPLIKA`): total `""` for Workstation Type and Plant Floor (always
  present, `[0, "000…"]` when empty), `"<plant_floor>"` for Workstation, `"<MOD(CRC32(name), 64)>"` (`EMBER`) for
  Tabung LPG, `"<plant_floor>|<YYYY-MM-DD>"` for Retest Tabung, and `"<spbe>|<YYYY-MM-DD>"` of the PC's own `created_at` for
  Kunjungan, Transaksi and Override SPBE (`cocok.HARIAN`, generic `"<place>,<date>"` in `PARTISI`; `created_at`, not
  `gate_in_at` or Frappe's `creation`, so a late PC backlog keeps its event day). A NULL place is ""; a NULL date is
  the key `"<place>|"`, part of every ringkasan whatever the range, so those rows are reconciled every run. SPBE is
  total `""`; the four master SPBE DocTypes (Perusahaan, Kendaraan, Awak, Dokumen) are `EMBER` like Tabung LPG. Known
  gap (marked shortcut in `cocok.PARTISI`): 64 buckets cap a master at 64 x `DAFTAR_MAKS` (320k rows) before a bucket
  answers `partisi-besar`; Dokumen SPBE (one per SPA/LO) is the next candidate for a date partition. Changing a
  formula, a key shape, a column in `kolom()` or `EMBER` changes every hash: cloud and copy must upgrade together (the
  2026-11-15 move of the three event DocTypes from buckets to days was such a change: an old copy answers the new
  cloud's keys `ringkasan-bentuk` and stops). `cocok.pastikan()` (called from `setup.ensure_setup`) indexes
  `created_at` (`bpt_cocok_tanggal`) and `(spbe, created_at)` (`bpt_cocok_tempat_tanggal`) on the three DocTypes;
  Retest Tabung uses `mesin.INDEKS`. `cocok.urai` parses a partition key into a WHERE with `%s` only (ValueError on a
  key not of the DocType's shape).
- **`ringkasan(versi, dari, sampai)`**: `cocok.ringkasan`: the `HARIAN` DocTypes (Retest Tabung by `tanggal`;
  Kunjungan, Transaksi, Override SPBE by the day of `created_at`) for `[dari, sampai]` plus their NULL-date rows
  (`"<place>|"` keys), the rest whole (YYYY-MM-DD, at most `RENTANG_MAKS` 400 days). On the seed site (72k retests,
  1.2M Jejak rows, 72k cylinders) 35 days take about 6 s (measured for Retest Tabung only); at 600 BPTs it would pass
  the 30 s limit (measure and split in P4).
  **`daftar(versi, doctype, partisi)`**: name -> row hash of one partition, at most `cocok.DAFTAR_MAKS` 5000 rows,
  more is 417 "Partisi terlalu besar. ID" (only `cocok.PartisiBesar`, a ValidationError subclass, maps to it). **`ambil(versi, doctype, nama)`**: `skema.baca` of a JSON list of at most
  `AMBIL_MAKS` 500 names (each a string, <= 140 characters); missing names are left out.
- Known gaps (P4): `BATAS_PANGGIL` counts
  a `ringkasan` (seconds of scans) the same as a `tarik` or `ambil`: its cost per call is not weighted. A PC
  `created_at` years back on the cloud only, beyond 3 empty 35-day windows, is not compared by `penuh`; spbe.kirim's
  `created_at-rentang` (older than `cocok.TAHUN_MAKS`) keeps it out of reach.

- **Archive instead of delete** (`arsip.py`, §6.3, A7). The copy never deletes what the cloud deleted: `arsipkan(doctype,
  nama, urutan)` (mode salinan only, `REPLIKA` DocTypes only, no commit) copies each parent and its children, every
  local column as JSON, into `Arsip Replikasi` (status Diarsip) and then deletes them with SQL; a missing name is
  skipped. `lewat_batas(doctype, n, izin, hari, dasar)` is the brake the puller checks first: more than `BATAS_JUMLAH` 100
  rows in one page, or the day's total (this page plus `Status Replikasi.arsip_harian`, rows archived today without
  an approval, reset at the day change) over `BATAS_PERSEN` 5 % of the DocType's rows (base: the smaller of its count recorded on the day's FIRST applied or held page, before that page's
  upserts, kept in `arsip_harian.awal`, and the live count, so no upsert of the day can inflate it; final leak-hunt
  RISK P). `dasar_hari()` reads the stored bases (`{}` on another day or a broken value); `dasar_baru()` counts every
  replicated DocType without one; `salinan.terapkan` takes `dasar = arsip.dasar_baru()` before writing anything, passes it
  to every `lewat_batas`, and `harian_baru(diarsip, izin, dasar)` stores it with the page (an upsert-only page too);
  a held page's stop (`_berhenti(..., dasar)`) stores it as well. Stops the page
  (`batas-arsip:<doctype>`, tahap Berhenti); up to `BATAS_LANTAI` 2 rows a day always pass (1 of 18 stations, 1 of 8
  BPTs or 1 of 2 Workstation Types is one ordinary delete), so small pages cannot add up to emptying a small table
  (final leak-hunt RISK L). The refusal carries `{kursor, sidik}` (`sidik_halaman`: SHA-256 of the page's sorted
  deletes and renames), which the stop stores in `Status Replikasi.arsip_ditahan`. **Approval runbook:** look at what
  the cloud deleted, then `bench --site <copy> execute bpt.replikasi.arsip.setujui --kwargs "{'doctype':
  'Workstation', 'jumlah': 18}"` (System Manager, mode salinan, not whitelisted, audit `arsip:setujui`, `IZIN_MAKS`
  1000, refused while a round holds the puller's lock). It is refused unless `alasan` is exactly
  `batas-arsip:<that doctype>` (any other stop: fix it, then `salinan.lanjutkan`), stores `izin_arsip` bound to the
  held page's cursor and `sidik` (RISK M: a cloud that rebuilds the page with other deletes gets no pass; a page that
  grew because new log rows arrived is held again and needs a new approval), clears the stop; approvals of several
  DocTypes for the same page add up, the next applied page spends it, and approved rows do not count in the day's
  total. The page must be pulled with the same page size again (`muat_awal`'s 1000 and a round's 500 differ). `pulihkan(arsip)` and `hapus_permanen(arsip)` are
  bench commands (not whitelisted) for System Managers on Pertamina's written approval; they commit and audit names
  only. `pulihkan` refuses when the name exists again and checks every archived column against the real table;
  `hapus_permanen` empties `isi` and keeps the row (status Dihapus). The DocType is read-only for System Manager;
  Admin Pertamina's read is added in code in Task 9 (its Role does not exist before). Its raw SQL deletes/inserts are in
  `log.TULIS_TERCATAT` (mode salinan has no change log). Check: `bpt.replikasi.arsip._check`.
- **Page applier** (`salinan.py`, §6.3, §15 item 3). `terapkan(h, kursor)` (mode salinan only, else ValidationError)
  applies one `tarik` page in the caller's transaction and never commits; the caller rolls back everything on any
  exception. Order: `periksa.halaman`; `kursor` must equal `Status Replikasi.kursor` (else `kursor-lokal`);
  `arsip.lewat_batas` per DocType (`batas-arsip:<doctype>`, with this page's `arsip.izin`) before any write; renames
  in page order through `frappe.model.rename_doc.rename_doc` (`merge=False`, `force`, `ignore_permissions`,
  `frappe.flags.bpt_replikasi`; it moves every local Link like the cloud's rename). When the old name exists and the
  new one belongs to another local row (decided by SQL, so a case- or accent-only rename of the same row is no
  collision), that row is archived first (final review I1: the cloud deleted B then renamed A -> B between two pulls,
  or `cocokkan` inserted B before the rename arrived), counted by the brake with the page's deletes, and listed in
  `hapus`; the page's `rekaman` brings B's current state. `ganti-nama` only for a rename onto itself or when
  `rename_doc` returns another name. A rename whose old name is missing locally is always skipped as a no-op: `sumber` sends every rename, also
  of a record created, renamed (and maybe deleted, or renamed again in a later page) between two pulls; the record,
  if it still exists, arrives in `rekaman`. The archive brake counts only `hapus` names the copy holds, once before any write and again
  (authoritative) right before each `arsipkan`, after the renames: rename A -> B plus hapus B is counted; then `arsipkan` for `hapus` (before
  the upserts, a deviation from the spec's order: `hapus` and `rekaman` never share a name, and a deleted parent's
  child names are free before a new record reuses them); a child name held by a local parent the page does not
  rewrite is refused (`anak-bentrok:<child doctype>`) instead of failing at the DB; `simpan` per DocType in `REPLIKA`
  order as `PENGGUNA` (Administrator); then every Link of a written row (and its children) to a `REPLIKA` DocType
  must exist (`link:<doctype>.<field>`, checked after the writes so SQL decides; Company is not checked); then, when
  `struktur`, `peran.sinkron()` + `alokasi.sinkron()` in the page's transaction (a crash between two commits must
  not leave an old MOR/company User Permission open: fail closed); last `kursor` = `urutan_terakhir` and `data_per`
  = the page's `waktu_server`, `tanda_kursor` = the page's `tanda`, and a spent `izin_arsip` cleared, via `tulis_status`. Returns
  `rekaman` {doctype: names}, `hapus`, `ganti_nama`, `plant_floor` (BPTs to publish, old and new), `spbe` (SPBEs to
  publish, before and after: written, renamed or archived SPBE rows and the old and new `spbe` of written, renamed or
  archived SPBE data rows, `salinan._spbe`) and `struktur` (a Plant Floor or Workstation was written, renamed or archived). `setelah_commit(hasil)`
  writes nothing: it clears the document caches and calls `utils.publish` once per BPT and `utils.publish_spbe` once
  per SPBE (sent at the next commit, `after_commit`). Every refusal
  is `periksa.HalamanDitolak` with a short `alasan`.
- `Status Replikasi` and `Arsip Replikasi` keep DocType-level `read_only` at 0: Frappe drops a `read_only` DocType from
  `boot.user.can_read`, so `/desk/status-replikasi` and `/desk/arsip-replikasi` were "not found" even for Administrator
  (Abel 2026-10-28). Read-only is kept by their DocPerms (System Manager read, plus Admin Pertamina read from
  `akun.BACA_ADMIN` on purpose: it watches the copy) and by their controllers, which refuse every document save, and
  Arsip's every delete too, Administrator included, unless `frappe.flags.bpt_replikasi` is set (`arsip.arsipkan` sets
  it around its insert; `pulihkan`/`hapus_permanen` write with `db.set_value`). `arsip._check` replays the refusal.
- **`Status Replikasi`** (Single, no controller save: read through `frappe.db.get_single_value`, written only
  through `salinan.tulis_status` in the caller's transaction): `tahap` (Normal, Gagal, Berhenti), `alasan`, `kursor`, `data_per`,
  `sukses_terakhir`, `gagal_terakhir`, `gagal_berturut`, `jeda_detik`, `jalan_lagi`, `rekaman_total`,
  `alokasi_terkirim`, `alokasi_penuh`, `spk_terkirim`, `spk_penuh` (the SPK push's watermark and last full day), `tanda_kursor` (the cursor's fingerprint), `izin_arsip` (`arsip.setujui`'s
  approval, JSON), `arsip_harian` (the day's archive count and each DocType's base, `awal`), `arsip_ditahan` (the page the brake held). Its
  controller (`StatusReplikasi.validate`) refuses EVERY document save, whatever the field (so `jalan_lagi`,
  `data_per` and the `alokasi_*` and `spk_*` marks too), unless `frappe.flags.bpt_replikasi`
  (final leak-hunt RISK N, O: Administrator's `frappe.client.set_value` or a Desk save would skip `setujui`'s and
  `setel_kursor`'s checks and audit); `tulis_status` writes with `set_single_value`, which runs no controller. Read: System Manager only (Frappe's `frappe.client.get_single_value` checks
  the doctype's read, not permlevel, so no Pertamina role reads it; BPT Live's badge gets three derived values server-side
  through `api.status_salinan`, Task 12); nobody writes from Desk. `alasan` holds
  a code only: `tulis_status` passes it through `alasan_aman` (`POLA_ALASAN` `^[a-z-]+(:[A-Za-z0-9 ._-]+)?$`, at most
  140 characters, else `ALASAN_LAIN` "galat"), never exception text; it also drops Frappe's per-transaction value
  cache of the Single (`set_single_value` leaves it stale). Admin Pertamina's read is added in code in Task 9. `terapkan` sets only `kursor`, `data_per`, `tanda_kursor`,
  `arsip_harian` and clears `izin_arsip`; the puller owns the rest. Check: `bpt.replikasi.salinan._check_terapkan` (new day: an upsert-only page records the bases, then a delete page is held at them; rolled back; savepoints only inside
  the check; asserts the touched tables' row counts are unchanged).

- **Puller** (`salinan.py`, §6.3, §6.5; nothing in the module is whitelisted, `_check_putaran` asserts it).
  `Klien()` reads `bpt_salinan_url` (https only), `bpt_salinan_token_file` (`key:secret`), `bpt_salinan_sertifikat`,
  `bpt_salinan_kunci_privat`, `bpt_salinan_ca` and optional `bpt_salinan_proxy` (http(s) URL, used for https).
  Every path must be a regular file; the token file and the private key must not be readable by group or others
  (0400/0600). Anything wrong raises `ConfigSalinan`, a ValidationError whose text is `config-salinan`. One
  `requests.Session`: `cert`, `verify` = our CA (never off, never a public bundle), `trust_env = False` (no environment
  proxy, CA bundle or netrc), `max_redirects = 0`, headers `Authorization: token key:secret` (`__repr__` hides it) and `Accept-Encoding:
  identity`; a body with any other `Content-Encoding` is refused (`terkompresi`: the size cap counts decoded bytes). The
  token file is at most `TOKEN_MAKS` 1024 bytes (longer is refused, never cut). Each
  call: `allow_redirects=False`, timeout (10, 60), streamed, body at most `UKURAN_MAKS` 20 MB and `WAKTU_TOTAL` 30 s,
  checked before JSON parsing; the answer's `message` must be a dict with `versi == sumber.VERSI`. A non-200 is
  `GagalSumber(status, kode)` with a fixed code from `_galat` (the body is searched for the cloud's texts, never
  kept): `kursor-di-depan`/`kursor-terlalu-lama` (417, as `KursorDitolak`), `waktu-habis`, `parameter`,
  `partisi-besar`, `ditolak`, `alih` (3xx, body unread), `batas` (429), `http`; a usable-looking 200 that is not is
  `json` or `versi`, an oversize body `terlalu-besar`. Methods `tarik`, `ringkasan`, `daftar`, `ambil` (GET; `ambil`
  sends the names as a JSON list in the query), `alokasi` (POST, form fields `versi` and `baris` as JSON) and `spk`
  (POST multipart: `versi`, `baris`, optionally `berkas_untuk` and the PDF part `berkas`; never chunked).
- **Alokasi push** (§6.6, T25, Task 11), the first write path copy → cloud (the second: SPK push, below). `salinan.dorong_alokasi(klien)` (mode
  salinan only; commits): only rows linked to a Plant Floor (registered BPTs' figures stay on the copy), whose
  `modified` is after `Status Replikasi.alokasi_terkirim`, or every such row when `alokasi_penuh` is not today (once
  a day: a cloud restored from an old backup, a save committed after a push read past it), oldest first, cut by
  `_potong_alokasi` (at most `sumber.ALOKASI_BARIS` 1000 rows and `ALOKASI_BYTE` 400 kB of `json.dumps`, which
  ASCII-escapes like `Klien.alokasi`), each exactly `{plant_floor, alokasi_harian, annealing, diubah}` (`diubah` =
  the copy's `modified`). Strict `>`, not the spec's `>=`: `>=` resends the newest row every minute and only adds a
  same-microsecond late commit, which the daily full push covers. A row the cloud would refuse for the whole call
  (a figure above `alokasi.ALOKASI_MAKS` 100000 or a link `sumber.nama_sah` refuses, both written past the
  controller; a `modified` past `sumber.batas_depan()`; the older of two rows of one Plant Floor) is left out and
  counted `tidak_sah`, so it cannot fail every round. Any failure or an answer of the wrong shape raises
  (`GagalSumber` `json`); the watermark moves only after every call succeeded. A non-empty `tidak_ada` sets alasan
  `alokasi-tidak-ada` (`ALASAN_TIDAK_ADA`; the puller's success keeps it, a full push that finds every BPT clears
  it; a failed round in between replaces it until the next push that misses one). **`sumber.alokasi(versi,
  baris)`** (POST, in `METODE`): `_jaga()`; `baris` validated whole (`_baris_alokasi`: at most `ALOKASI_BYTE` 400 kB
  before parsing, a list of at most 1000 dicts with exactly the four keys, `plant_floor` passing `nama_sah` (1-140
  characters, no control character, encodes as UTF-8: a lone surrogate would 500 in the query), `alokasi_harian` an
  int 0..100000 and `annealing` 0 or 1 (`type() is int`: no bool, float or string), `diubah` `diubah_sah` (`YYYY-MM-DD
  HH:MM:SS[.ffffff]` at most `ALOKASI_DEPAN` 300 s ahead of the cloud's clock), each Plant Floor once as MariaDB
  compares names (`_lipat`)); one bad row (or anything the parser throws) is 417 "Parameter tidak valid" and nothing
  is written. `_terapkan_alokasi` matches by the cloud row's `plant_floor` link (Plant Floor renames follow on both
  sides; the Alokasi row's name may differ), rows read `for update` (two pushes at once apply in order); a row is
  written only when `diubah` is newer than its `diubah_salinan` (Review Focus 2: a replay or a late push is `lewat`),
  by `db.set_value(update_modified=False)` with `frappe.flags.bpt_replikasi`, in `log.TULIS_TERCATAT` (Alokasi Tabung
  is not in `REPLIKA`). Plant Floors with no cloud row are `tidak_ada` (at most 50 returned); a registered BPT's row
  (no link) is never matched. An unexpected error in the write is rolled back and answered 417 "Gagal memproses. ID"
  with a `galat` audit line (class name only): a 500 would write the form to Frappe's log. Answer `{versi, id,
  diterima, lewat, tidak_ada}`; one `ok` audit line with counts. `Alokasi
  Tabung.diubah_salinan` (Datetime, hidden, read only, permlevel 1) holds the newest applied `diubah`. `otomasi` (the map's automation level, our team's) is in neither `DIKIRIM` nor `DIJAGA`: never pushed, and a level set on the cloud never reaches the copy (CLAUDE.md, Alokasi). **Cloud
  read-only:** `alokasi.baca_saja_cloud()` (from `ensure_setup`) sets Property Setter `read_only` on the two figures
  in mode sumber and removes them in every other mode; `alokasi.cek_tulis` (Alokasi Tabung `validate` and
  `on_update`) refuses, in mode sumber only and without the flag, a change of `alokasi_harian`, `annealing` or
  `diubah_salinan` on an existing row and a new row with any of them set (`sinkron` creates rows with zeros), so
  the form, the Report grid, `frappe.client.set_value`, bulk edit and import are all closed (a client's `flags`, e.g.
  `in_insert`, never reach the document: Frappe's RESERVED_KEYWORDS; `peran._check` and `_check_mode` replay it); `contoh()` is refused
  in sumber and `seed_demo` skips it there. The controller refuses `alokasi_harian` above 100000 everywhere (title "Alokasi
  tidak valid"), so the copy never stores a figure the cloud would refuse; the form stops it first with a toast
  (`public/js/alokasi_tabung.js`), the Report grid's in-place edit only meets the server's message. Known gaps: a row a System Manager deletes on the cloud comes
  back from `sinkron` with zeros until the next daily full push; cloud and copy must share a time zone (`diubah` is
  compared with the cloud's clock); a sample `contoh()` on a copy writes with `update_modified=False`, so it is not
  pushed. Checks: `bpt.replikasi.salinan._check_alokasi`, `bpt.alokasi._check_mode` (rolled back),
  `bpt.replikasi.sumber._check` part 13 (WSGI: the renamed-BPT case, a lone surrogate, a write that fails, an
  owner's own session; puts the rows it changed back after the users and key are gone).
- **SPK push** (spec `docs/superpowers/specs/2026-11-15-spk-alokasi.md`, Abel 2026-11-15), the second write path copy
  → cloud: the copy's Surat Perintah Kerja and their PDFs, so owners (who sign in on the cloud) see them. The DocType
  is not in `REPLIKA`: never pulled. `salinan.dorong_spk(klien, tenggat)` (mode salinan only; commits; run by the
  puller right after `dorong_alokasi`, only when time is left, with `tenggat` = the round's start + `DETIK_PUTARAN`:
  no call starts after it, so `WAKTU_PERMINTAAN`'s arithmetic holds): rows with a `plant_floor` whose `modified` is
  after `Status Replikasi.spk_terkirim`, or every such row once a day (`spk_penuh` not today), oldest first, as
  exactly the cloud's row (`name`, `plant_floor`, `sidik`, `diubah` = `modified`, plus `spk.KIRIM`), cut in calls of
  at most `sumber.SPK_BARIS` 200 rows / `SPK_BYTE` 400 kB. A row `sumber.baris_spk_sah` would refuse is counted
  `tidak_sah` and left out. Then each row answered `perlu_berkas` goes again alone with its PDF (`_berkas_spk`: the
  attached private File, its SHA-256 checked against `sidik`; a missing or changed file is `tidak_sah` and skipped),
  at most `SPK_BERKAS_PUTARAN` 5 files a round, the rest next round. A `tolak` answer is counted `tidak_sah`, audited
  (`dorong_spk`, `sebab` sidik) and done. The watermark moves only over the prefix of done rows in `modified` order
  (anything but `perlu_berkas`, a sent file, a skipped row), so the first row still waiting holds every later one back.
  Any failed call or an answer of the wrong shape raises; the puller rolls back and sets alasan `spk-gagal` (the pull
  stays committed). **`sumber.spk(versi, baris, berkas_untuk)`** (POST multipart, in `METODE`, every gate layer like
  `alokasi`): `baris` validated whole (`_baris_spk`: at most `SPK_BYTE` before parsing, at most `SPK_BARIS` rows, each
  exactly those keys, `name` `SPK-\d{4}-\d{5,}`, `plant_floor` `nama_sah`, `sidik` 64 lowercase hex, `diubah`
  `diubah_sah`, ISO dates with `berlaku_dari <= berlaku_sampai`, texts `spk.teks_sah`, `dibatalkan` int 0/1 with
  `alasan_batal` when 1, names unique); the optional file part (`_berkas_spk`) must be exactly one `berkas` for a row
  of the call, pass `spk.periksa_pdf` (at most 10 MB) and hash to that row's `sidik`; anything else 417 "Parameter
  tidak valid". `_terapkan_spk` (rows `for update`, writes under `frappe.flags.bpt_replikasi`) answers each row in
  `hasil`: `tidak_ada` (no Alokasi row with that Plant Floor here), `perlu_berkas` (new here, no file part for it),
  `baru` (a private File `<name>-<12 random hex>.pdf`, never a guessable URL, then the SPK inserted through its
  controller under the copy's name with `diubah_salinan`, the File attached), `diubah` (metadata newer than
  `diubah_salinan`), `lewat` (a replay or a late push), `tolak` (an SPK here with another `sidik`: that row only, a
  call-level 417 would block every later push). An unexpected error rolls back: 417 "Gagal memproses. ID", audit line
  with the class name only; never a 500, never the file or the form in a log. nginx's `location =` for `spk` has
  `client_max_body_size 12m` (`render.py` `UKURAN_BADAN`; the others keep the server's 2m), `gerbang_dev.py`
  `BODY_MAKS_METODE` the same. **Cloud read-only:** `spk.cek_tulis` (SPK validate, on_update, on_trash) refuses every
  write in mode sumber without the flag, and every delete outside tunggal; `spk.jaga_berkas` refuses a File attached
  to an SPK on the cloud. Checks: `bpt.spk._check`, `bpt.replikasi.salinan._check_spk` (rolled back, fake client),
  `bpt.replikasi.sumber._check` section 14 (`_cek_spk`, WSGI), e2e check 12.
- `putaran(klien=None)` (cron `* * * * *` → `putaran_terjadwal`, which never raises): `mode() == "salinan"` else
  `bukan-salinan`; `GET_LOCK("bpt_salinan:<db>", 0)` held elsewhere → `sibuk` (no wait, no write but one
  `audit_terbatas` line a minute, jenis `sibuk`; released in `finally`); then a commit for a fresh snapshot (a round that just finished moved the cursor); `tahap Berhenti` →
  `berhenti`; `now < jalan_lagi` → `jeda`. Then pages from the stored cursor (`HALAMAN` 500): `tarik` → `terapkan` →
  `rekaman_total` += records → commit → `setelah_commit` → commit, until `ada_lagi` is false, `HALAMAN_MAKS_PUTARAN`
  20 pages or `DETIK_PUTARAN` 50 s. Success: tahap Normal, alasan empty (`alokasi-tidak-ada` is kept), `gagal_berturut` 0, `sukses_terakhir`;
  then `dorong_alokasi(klien)` only when the pull ended before `DETIK_PUTARAN` (a failure only sets alasan
  `alokasi-gagal`; the next round sends the same rows), then `dorong_spk` the same way (alasan `spk-gagal`). Job timeout: a cron job runs under RQ's 300 s; one request is at most
  `WAKTU_PERMINTAAN` 160 s (10 + 60 + 30 + 60), so a round ends by 50 + 160 + ~30 s apply = `BATAS_JOB` 240 s
  (asserted). `putaran` commits whatever the caller has pending: never call it in a transaction you mean to roll back. On any exception
  a full `frappe.db.rollback()` (the page in flight; earlier pages stay committed), then the status in a fresh
  transaction, committed: `HalamanDitolak` and `KursorDitolak` → tahap Berhenti, alasan the code, return `ditolak`;
  `GagalSumber` → Gagal `sumber:<status> <kode>`, `requests.RequestException` → `jaringan`, `ConfigSalinan` →
  `config-salinan`, anything else → `galat`; Gagal adds one to `gagal_berturut` and waits `jeda_detik` = 60, 120,
  240 ... at most `JEDA_MAKS` 900 s, ±20 % (`jalan_lagi`). Every outcome writes one `replikasi.audit` line (`hasil`,
  `halaman`, `rekaman`, `ms`, the code; an exception's class name only, never its text, a body or a token).
- Bench only, System Manager, mode salinan: `lanjutkan()` clears a stop or backoff (Normal, no `jalan_lagi`) after the
  cause is fixed; `setel_kursor(kursor, tanda)` sets the cursor and its fingerprint (audit `setel_kursor`, refused
  while a round holds the lock; cursor 0 takes no fingerprint, every other one must have `log.tanda`'s shape), clears
  the stop, the backoff and any archive approval. **Cursor runbook** ("Kursor terlalu lama", or "Kursor di depan
  sumber" from a restored cloud): back up the copy; on the cloud `bench --site <cloud> execute
  bpt.replikasi.log.tanda_kursor` (System Manager, mode sumber: numbers pending rows, prints `{kursor, tanda}` of the
  newest row; `--kwargs "{'urutan': n}"` for another) and then `bench --site <cloud> execute
  bpt.replikasi.log.isi_awal`; on the copy `bench --site <copy> execute bpt.replikasi.salinan.setel_kursor --kwargs
  "{'kursor': K, 'tanda': 'T'}"`. The next round pulls every record from K; `cocokkan` reports what the copy holds
  and the cloud does not (`lebih`), never deleting it. A restored cloud's new timeline reuses RTB names, which then
  overwrite the copy's old records of those names: decide from the backup. The same pair upgrades a copy whose
  cursor predates `tanda_kursor` (its first tarik is refused: no fingerprint); `muat_awal(batas=1000)` (1 to `sumber.BATAS_HALAMAN`) is the initial load (§6.5): the same round
  without time or page limit and ignoring a backoff (not a stop), commit per page, so Ctrl-C loses at most one page
  and a rerun continues. Check: `bpt.replikasi.salinan._check_putaran` (rolled back: `_commit_semu` turns commits
  into a savepoint; a second DB connection holds the lock for `sibuk`).

- **Reconciliation on the copy** (`cocok.py`, §6.4, T16; nothing whitelisted, `_check_salinan` asserts it). The
  safety net for writes the change log misses (ERPNext's Job Card `db.set_value` on Workstation status, a lost page,
  a hand edit). `cocokkan(klien, dari, sampai, tenggat=None, utuh=True, tunggu=0)`: mode salinan only (else
  `bukan-salinan`); takes the puller's `GET_LOCK` (`salinan._kunci()`) for the whole run, waiting `tunggu` seconds
  (manual 0, scheduled `TUNGGU_KUNCI` 120), else `sibuk` (throttled audit, jenis `sibuk`, user `cocok`); commits for
  a fresh snapshot. It repairs only while tahap is **Normal** (Berhenti → `berhenti`, Gagal or empty → `lewat`, no
  request, no write). Then a **probe** `klien.tarik(stored kursor, 1)` (the page is never applied): an old cloud
  backup answers `KursorDitolak` → tahap Berhenti with the puller's code (`kursor-di-depan`/`kursor-terlalu-lama`),
  nothing repaired (§6.4 restore clause: similar counts would otherwise roll newer copy data back). Then the
  cloud's `ringkasan` is checked for shape (`REPLIKA` DocTypes only, keys that `urai` accepts, dated partitions of
  every `HARIAN` DocType inside the asked range (a NULL-date key `"<place>|"` is always allowed; a day outside the
  range or a bucket key on a `HARIAN` DocType is `ringkasan-bentuk`), `[int >= 0, 16 hex]`; a missing DocType counts as empty) and compared with the local one
  (`_ringkasan_lokal`: under `_jatah` statement limits, the connection's max_statement_time put back; a killed
  statement is `gagal`/`waktu-habis-lokal`). `utuh=False` compares the `HARIAN` DocTypes only (`ringkasan(..., hanya=HARIAN)`).
  **Collapse rule (Review Focus 4)**, before any repair: a compared DocType whose cloud total is below
  `ANJLOK_PERSEN` 50 % of the copy's (copy >= `ANJLOK_MIN` 20), or 0 while the copy has rows, stops everything: tahap
  Berhenti, alasan `cloud-anjlok` (a malformed summary: `ringkasan-bentuk`), until `salinan.lanjutkan`. Each
  partition whose `[jumlah, hash]` differs: `daftar` on both sides (the cloud's checked: <= `DAFTAR_MAKS`, names
  <= 140, 16 hex), names missing or with another hash fetched by `ambil` in `potong` batches (at most
  `AMBIL_POTONGAN` 100 names and `AMBIL_BYTE` 6000 bytes of encoded query: a GET, nginx's 8 KB buffer), every
  answer validated by `periksa.halaman` wrapped as a page (no way around the page rules), holding only names asked
  for (`ambil-asing`), and no parent or child name twice across the batches (`nama-ganda:<doctype>`: periksa sees
  one batch); written by `salinan.tulis_rekaman` (shared with `terapkan`: child-name check, `simpan`, link check),
  `peran.sinkron` + `alokasi.sinkron` in the same transaction when a Plant Floor or Workstation was written; one
  transaction per partition, committed, then `salinan.setelah_commit`. Names only the copy has go to `lebih`
  (minus names repaired anywhere in the run) and are never deleted. A refused partition (periksa's code,
  `ambil-asing`, `nama-ganda`, `daftar-bentuk`, the cloud's or the copy's `partisi-besar`, an IntegrityError or
  DataError as `db`) is rolled back, reported in `ditolak` with its code, and the run goes on. A cloud failure
  (`GagalSumber`, network, config) rolls back the partition in flight and returns `gagal` with the code; the
  puller's status is not touched. `tenggat` is checked before the probe, the summary, each partition, each `daftar`
  and each `ambil` batch: past it the partition in flight is rolled back, earlier ones stay, `selesai` False.
  Returns `hasil`, `alasan`, `diperbaiki`, `lebih`, `partisi_beda`, `ditolak`, `selesai`, `harian` (count of dated
  partitions of all `HARIAN` DocTypes on either side; the `"<place>|"` keys are excluded, since they are in every window); one `replikasi.audit` line with counts only (`metode` cocok). `cocokkan` commits:
  never call it in a transaction you mean to roll back (`_check_salinan` runs it under `salinan._commit_semu`).
- Scheduled reconciliation runs on the **long queue** (`daily_long` → `cocok.malam`, `weekly_long` → `cocok.penuh`;
  RQ timeout 1500 s), so the on-prem bench needs a worker that serves `long` (the dev Procfile's `bench worker` serves
  every queue; a production supervisor config must keep its long worker). Both run in mode salinan only, skip while
  Berhenti, never raise (rolled back, audit `galat` with the class name). `malam` (budget `DETIK_MALAM` 600 s): the
  last `HARI_MALAM` 35 days, whole DocTypes too. `penuh` (`DETIK_PENUH` 1200 s): `jendela_penuh`, 35-day windows from
  today back (a 400-day `ringkasan` would pass the cloud's 30 s budget at pilot scale), whole DocTypes in the first
  window only, until `JENDELA_KOSONG` 3 windows in a row with no dated row of any `HARIAN` DocType (`harian == 0`) on either side or `TAHUN_MAKS` 10
  years, so a cloud retest or SPBE event older than every local one is still compared. After the deadline at most one request
  (`salinan.WAKTU_PERMINTAAN` 160 s) and one partition's apply (`TULIS_DETIK` 60) run: budget + 220 <=
  `BATAS_JOB_PANJANG` 1440 < 1500 (asserted). A run cut short returns `belum-selesai`.
- Known gaps (P4) of reconciliation: the `lebih` names reach only the return value and the audit count (no screen or
  alarm yet, Task 12); `penuh` stops after `JENDELA_KOSONG` 3 consecutive empty 35-day windows (105 days with no
  retests or SPBE events on either side), so older data beyond such a gap is not compared; `TULIS_DETIK` 60 is an estimate, a full
  5000-row partition may take ~300 s (measure in P4); a `penuh` larger than its budget stops part way each week, newest windows first (measure the
  cost at pilot scale); the cloud's `ringkasan` always sends the whole DocTypes, so `penuh`'s later windows still
  cost the cloud those scans (the copy ignores them).

- **Accounts per mode and 2FA** (`akun.py`, §7.1, §7.2 A, T27, Task 9; the cloud's 2FA is the akun-cloud plan, 2026-10-29). Everything below that says "on a copy" about 2FA, the OTP gate, the QR and Administrator holds on the cloud too (`replikasi.wajib_2fa()`: every mode but tunggal, an unknown mode included: fail closed), except where the cloud is named: its issuer, its QR rule, its tokens, its reset. `terlarang(roles)`: on the cloud the copy's roles (`PERAN_SALINAN`: Pertamina, Pertamina MOR, Admin Pertamina), on the copy the cloud's (`PERAN_CLOUD`: Pemilik BPT, BPT User, Paket Max, Mesin BPT, Gate SPBE), none in tunggal; an unknown mode refuses both sets (fail closed). Layers, so one bypass does not open it: `cek_user` (User `validate` and `on_update`: after Frappe applied the Role Profiles; `on_update` closes `ignore_validate`), `cek_peran_baru` (Has Role inserted alone), `cek_login` (`on_session_creation`: every login ends in `make_session`, so password, OTP, OAuth, social, key-link; it answers Frappe's generic "Invalid login credentials", never the reason, which goes to the throttled audit as `tolak:akun-mode` or `tolak:akun-2fa`), `tolak_sesi` (before_request: a session open before the user became forbidden ends with 401, its Sessions row deleted; it and `cek_login` also refuse, outside tunggal, an owner or operator of a company with a deactivated BPT, `bengkel_nonaktif`, audit `tolak:akun-nonaktif`) and `auth.saring_token` (a forbidden user, admins included but never Administrator, has no token: a role written with SQL is stopped at login, per request and by token). On the copy `saring_token` refuses every token, bearer and Basic request, Administrator and System Manager included (a token skips the OTP; audit `tolak:token-salinan`, throttled). On the cloud it refuses them for Administrator, System Manager and every Desk user too (`tolak:token-sumber`, ruling R3: the cloud wants the OTP of every Desk user); only the replication user and PC accounts (Mesin BPT, Gate SPBE) keep a token there. Tunggal is unchanged; `auth._check` part 4 replays a System Manager's key and Basic over WSGI. Roles come from the user's own Has Role rows in the database, never `frappe.get_roles` (Administrator has all); Administrator and Guest are never refused a role, but on a copy and on the cloud Administrator still needs the verified-OTP sign-in; only a session the bench makes itself (`frappe.flags.bpt_sesi_bench`, which no request can set: `tools/desk_crawl.mjs`, `tools/e2e_salinan.sh crawl`) skips it, for every user, not Administrator alone. Patch `bpt.patches.sesi_admin_salinan` ended, once, the Administrator sessions of copies set up before this. `frappe.db.exists("Sessions", ...)` always answers None: count. Known gaps: `peran.atur` skips the role change of a forbidden user instead of failing migrate; a forbidden user's open realtime socket is not closed; the Activity Log gets no row per refused login. `pastikan()` (called by `ensure_setup` right after `pastikan_mode`, every mode): creates Role Admin Pertamina (`desk_access` 1) and gives it read only (export, print, email, report, share off) on `Arsip Replikasi` and `Status Replikasi` through Custom DocPerm (`add_permission` copies the DocType's own permissions first, so later edits of those DocTypes' JSON permissions are ignored: change Custom DocPerm instead); Pertamina and Pertamina MOR get no read of either. On a copy and on the cloud (`akun.setelan_2fa(mode)`): System Settings `enable_password_policy` 1, `minimum_password_score` "2", `enable_two_factor_auth` 1, `two_factor_method` OTP App, `bypass_2fa_for_retricted_ip_users` 0, `force_user_to_reset_password` 0 (not 90: Frappe checks password age BEFORE 2FA and returns a reset key whose `update_password` signs in with no OTP), `otp_issuer_name` per mode (`PENERBIT_OTP`: "PERTA PAS" on the copy, "PERTA PAS Cloud" on the cloud, so a phone holding both tells them apart), and `Role.two_factor_auth` 1 on `PERLU_2FA[mode]` (the copy: the three copy roles; the cloud: Pemilik BPT, BPT User, Paket Max; both plus System Manager and All). Frappe exempts Administrator from 2FA by name; on a copy `_2fa_admin` (installed when `akun` is imported, i.e. by the before_request hook, before any login) wraps `frappe.twofactor.two_factor_is_enabled_for_` to answer True for it, so Frappe's login asks Administrator for the OTP too (Abel 2026-10-29). Frappe signs in inside `HTTPRequest()`, before the before_request hooks, so a fresh worker would ask the unwrapped check: the `before_login` hook `pasang_2fa` installs it first, and the wrapper writes `frappe.flags.bpt_2fa_admin`, which `cek_login` requires for Administrator (read before `_otp_lolos`, whose own call would write it), so a late install fails closed (leak-hunter 2026-10-29, replayed in `_check`). Lost phone, any account: `akun.reset_otp(email)` (bench only, never whitelisted, modes sumber and salinan; `bench --site <site> execute bpt.replikasi.akun.reset_otp --args '["owner@example.id"]'`): forgets the enrolment, ends the sessions and in-progress sign-ins, and returns a new temporary password once (never logged; a machine account or the replication user is "no account"). Administrator keeps its password: on the copy its next sign-in shows the QR (returns None), on the cloud it returns `{uri, kunci}` to scan, since Administrator never enrols over the web there. `reset_otp_admin()` stays as a wrapper for the runbooks. First enrolment for every account: `_qr_login` wraps `frappe.twofactor.get_verification_obj` (installed with `_2fa_admin`), so an unenrolled user's OTP step returns `qrcode` {svg, kunci} instead of Frappe's QR e-mail, only when `_boleh_daftar` (no forbidden role, machine or expired temporary password; on the cloud also a FRESH temporary password, since every cloud account is unenrolled the day 2FA turns on and a known old password must not enrol a phone, leak-hunt R1, and never Administrator, which enrols from the bench; a copy with a mistyped `bpt_mode` gives Administrator no QR either: fail closed; and Frappe's allowed IPs and login hours pass: post_login checks them only after the enrolment mark); `bpt_login.bundle.js` (web_include_js) draws it. Frappe sets `_otplogin` on the first right code; until then `sandi_sementara` also clears `_otpsecret`, so a secret shown with an earlier password dies with it. Frappe's other side doors to a session skip the OTP too (reset key, e-mailed login key, invitation, social/OAuth/LDAP, impersonation, a role flag or IP bypass turned off later), so on the copy and the cloud `cek_login` refuses EVERY user, Administrator included (any desk user a System Manager adds, Website Users too: none exist, sign-up is off) unless the session comes from `/api/method/login` with a verified OTP: the request is that path, carries `otp` and `tmp_id`, and `should_run_2fa(user)` is true (`login()` returns before post_login unless the OTP was verified; no method check; form fields can't fake the path). Role "All" carries the 2FA flag (Frappe's `two_factor_is_enabled_for_` counts it for everyone), so ordinary users get the OTP step instead of being locked out. A refused reset-key `update_password` has already committed the NEW password (Session.start commits before `on_session_creation`): no session, `cek_login` clears and commits the reset key (no reuse), and the user signs in again normally with the OTP. When `pastikan` turns 2FA on (the first migrate on a copy or a cloud, or a mode switch), `_akhiri_sesi` ends every session but Guest's, Administrator's included (one opened by password before has no OTP behind it). Enrolment needs no e-mail (the QR is on /login, above); a lost phone is reset by an Admin Pertamina on its screen (or a System Manager), Administrator's by `reset_otp` (bench). Existing cloud accounts, the demo's included, need a `reset_otp` before their first sign-in: the QR shows only with a fresh temporary-password marker. **Self-service reset refused (leak hunt N1, task 5 fix round 1):** the marker only says a temporary password was issued, so whoever read an operator's mailbox could use Frappe's forgot-password and keep the fresh marker; wherever `wajib_2fa()`, `override_whitelisted_methods` sends `frappe.core.doctype.user.user.reset_password` to `akun.lupa_sandi` and `update_password` to `akun.perbarui_sandi`, which refuse (every e-mail alike, before any key is made or password set; a presented key is cleared) and call Frappe's own in tunggal (the demo keeps forgot-password). They answer like Frappe's own refusals, never a 403 (login.js has no 403 handler: a red English dialog on /login, final review I1): `lupa_sandi` returns "not allowed" (HTTP 200, which login.js writes into the button) plus `akun.RESET_DITOLAK` under the response key `TANDA_RESET` (`bpt_reset_ditolak`), which `bpt_login.bundle.js` writes into the button instead ("Reset sandi sendiri tidak tersedia. Hubungi admin akun Anda."); `perbarui_sandi` answers Frappe's 410 invalid link with that text, which /update-password shows. The User form's "Reset Password" button calls the same method, so it sends nothing. The refusal goes to the throttled audit (`alasan` `reset-mandiri`). Second layer: `beri_sandi_sementara` stores `ikat_sandi`, an HMAC (site encryption key) of the stored password hash, in Frappe's `__2fa` defaults (`SIDIK_SANDI`, never in boot); `_boleh_daftar` gives a marked account no QR unless the stored password is still that one (`_sandi_terikat`), so a password set any other way (the User form, SQL, a reset key) enrols nothing; `ganti_sandi` drops it (`lepas_sandi`). A marker issued before this round has no fingerprint: give a new temporary password. `ganti_sandi` is the only password change wherever 2FA is required. Restart `bench start` and clear-cache after pulling this (`hooks.py` gained the two overrides). `_check` part 1 asserts the QR on a first sign-in, none for an expired temporary password, none once enrolled. Demo (tunggal, no OTP): no Pertamina demo users on the cloud (`setup._pengguna_pertamina`, `_login_demo`), none at all on a copy (`seed_demo` refuses before it creates anyone). Check: `bpt.replikasi.akun._check` (asserts the hooks are registered, so a stale cache fails loudly; part 2 real WSGI (reset key, login_via_key, v2 path, wrong and made-up OTP replays; commits throwaway users), switches the System Settings and role 2FA flags on as a copy and restores them in `finally`; needs real mode tunggal and an empty Log Replikasi).

- **Admin Pertamina screen** (`akun.py`, page `pengguna-pertamina`, icon Pengguna, §7.1, T26, Task 10). Whitelisted POST methods `simpan_user(email, nama, peran, mor, aktif)`, `sandi_sementara(email)`, `reset_2fa(email)`, `ganti_sandi(pwd_lama, pwd_baru)` (named `pwd_*` so Frappe's log sanitizer masks them) and GET `daftar()`; every one starts with `_jaga_admin(aksi)` (mode salinan and a user whose own Has Role rows hold Admin Pertamina, Administrator for the bench, else "Tidak diizinkan."). A target is managed only when ALL its Has Role rows are among `PERAN_SALINAN` (`_kelola`): Administrator, Guest, System Manager, the replication user, an owner (even written with SQL), any other role and a user with no role are the same generic refusal. `simpan_user` validates (email regex <= 140, nama 1-140 without control characters or `utils.NAMA_HTML`, peran one of the three, `mor` exactly "MOR 1".."MOR 8" and required for Pertamina MOR, cleared with the MOR's Plant Floor/Workstation User Permissions for the others, `aktif` 0/1), replaces the roles with exactly `peran` (an Admin Pertamina holds Admin Pertamina + Pertamina, like `buat_admin`; role profiles cleared; the User row is locked and the marker put back from the database before `save()`, so a concurrent `sandi_sementara` is not undone), sets System User, no welcome mail (its reset key would skip the OTP), and refuses an admin deactivating itself or changing its own role; it is the only place `flags.ignore_permissions` is set. Deactivating ends the sessions. An admin managing another admin (password, 2FA, role) is allowed (the spec is silent) and audited with `peer: true`; no method can give System Manager or a role outside `PERAN_SALINAN`. `buat_admin(email)` is bench only (not whitelisted, mode salinan, Admin Pertamina + Pertamina roles, returns a temporary password). **Temporary password (ruling R10-a, replaces the brief's forced reset):** `sandi_sementara` sets `secrets.token_urlsafe(12)` (16 characters), `User.bpt_sandi_sementara` (Datetime, permlevel 1, hidden, read only: a self save or `frappe.client.set_value` can't clear it), clears the reset key and ends the user's sessions; the password is returned once and never logged. While the marker is set `tolak_sesi` -> `_gerbang_sandi` refuses (403 "Ganti sandi sementara dulu.") every request but `ganti_sandi`, `logout`/`frappe.auth.logout`, the sign-in itself (`login`: Frappe signs in inside `init_request`, so the OTP step's before_request already sees the marked user; `akun._check` part 2 replays a marked user's OTP sign-in, the refused Desk call and `ganti_sandi`), and the Desk shell (`/`, `/login`, `/desk*`, `/app*`, `/assets/`), judged by `blokir.panggilan`; an unclassifiable request is refused. `boot` sends `bpt_sandi_sementara` (peran.boot, never fails) and `blokir.bundle.js` shows a non-dismissable Indonesian dialog (old, new, repeat; "Keluar"), mutes `frappe.msgprint`/`throw` meanwhile, and reloads after the change. Only `ganti_sandi` clears the marker: old password checked (a wrong one is a 417 "Sandi sementara salah." while the marker is set, else "Sandi lama salah.", never a 401, which `app.py` answers by clearing the cookies; ten wrong in ten minutes stops), at least 10 characters, different, zxcvbn score >= `SKOR_MIN` 2 (or System Settings' `minimum_password_score` if higher) judged in the method itself, then `update_password`, `last_password_reset_date`, other sessions and in-progress OTP sign-ins ended, the cached boot dropped (`_bersih_boot`, else the reload brings the dialog back). `pastikan` on a copy also pins `enable_password_policy` 1 and `minimum_password_score` "2". `peran.saring` lets `ganti_sandi` through for every user (own password only, old one required, rate-limited, salinan only). `simpan_user` also puts back `reset_password_key`, `last_password_reset_date` and `last_reset_password_key_generated_on` from the locked row before `save()`. `_lupa_login_otp` scans the whole cache Redis for `????????_usr` keys (no cap; a scan error fails the action: `reset_2fa`, `sandi_sementara` and `ganti_sandi` run under `_tertutup`, which rolls back and answers 417), and the tmp_id keys carry no site name: a site sharing that Redis with the same e-mail loses an in-progress sign-in too (accepted). `sandi_sementara` refuses the admin itself (it uses `ganti_sandi`). A password set outside `beri_sandi_sementara`/`ganti_sandi` leaves the marker but loses the QR (`_sandi_terikat`, leak hunt N1); Frappe's reset paths are refused there anyway (`lupa_sandi`, `perbarui_sandi`). `sandi_sementara`, `ganti_sandi` and `buat_admin` run under `_tertutup`: an unexpected error rolls back to a savepoint, writes only its class name to `bpt.akun.log` and answers 417 "Gagal memproses"; it never calls `frappe.log_error`, which stores the request form (`Error Log.metadata`) and sends the raw one to Sentry Frappe's own `update_password` would sign in again, which the copy refuses without an OTP. A marker older than `JAM_SEMENTARA` 24 h: `cek_login` refuses the sign-in (generic text) and `_gerbang_sandi` ends an open session. `reset_2fa` clears `<user>_otplogin` and `<user>_otpsecret` (and the QR files), ends the sessions and the OTP sign-ins in progress (`_lupa_login_otp`: Frappe's raw `<tmp_id>_usr/_pwd/_otp_secret/_token` keys), sends no mail. Audit: `audit(aksi, target, **field)` -> one JSON line in `sites/<site>/logs/bpt.akun.log` (logger `bpt.akun`: `aksi`, `target`, `oleh`, `waktu`, `ip`, fields; `audit` raises on a password key). A refused attempt writes `aksi` "tolak" with `yang` (the method), the target and an `alasan` code (`mode`, `tamu`, `bukan-admin`, `standar`, `target`, `diri-sendiri`), one per user, method and reason per minute; `simpan_user` logs `sebelum` (peran, mor, aktif, nama) and `berubah`. The page exists on the copy only: `blokir._salinan` blocks `pengguna-pertamina` in every other mode (`blokir.HALAMAN_MODE`); the Pengguna sidebar and icon also serve the owner's `pengguna-bengkel` and our team's `bengkel` on the cloud (`blokir.md`, `bengkel.md`). Accepted: no per-user rate limit on the admin methods beyond Frappe's login limits; the Desk shell of a marked user loads boot (the user's own data, no more). Check: `bpt.replikasi.akun._check_admin` (rolled back; hooks need no restart: the gate lives in `tolak_sesi`, already hooked). `pengguna.bundle.js` calls `sandi_sementara` right after creating an active account and shows its password dialog (Abel 2026-10-29); a new inactive account gets only an alert to give it a temporary password once active; the form labels read "Surel / Email" and "MOR (Marketing Operation Region)".

- **Owner's Pengguna screen (cloud)** (`replikasi/akun_pemilik.py`, page `pengguna-bengkel`, icon Pengguna, spec §7.2 B, akun-cloud plan Task 3, 2026-10-29). A Pemilik BPT manages the operators of its own company without our team. Whitelisted methods `daftar()` (GET: the owner's BPTs and its operators), `simpan_user(email, nama, plant_floor, aktif)`, `sandi_sementara(email)`, `reset_2fa(email)` (POST; the last two under `akun._tertutup`). Every one starts with `_jaga(aksi)`: mode exactly sumber (a typo closes it), the caller's own Has Role rows hold Pemilik BPT (Administrator is not an owner: it has the bench), exactly one Company permission (its company), else "Tidak diizinkan." through `akun._tidak`, the reason only in `logs/bpt.akun.log`. A target is judged by `kelola(user, company)` from the database's own rows: roles all among `PERAN_OPERATOR` (BPT User, Paket Max) with BPT User among them, exactly one Company permission (the owner's), Plant Floor permissions only to that company's BPTs, no permission of another kind, and not marked by another company. Another company's operator, an owner, the owner itself, Administrator, a System Manager, a machine, the replication user, a user with no role or two companies are the same refusal. `simpan_user` makes a new account with exactly BPT User, System User, no welcome mail and no password, then `peran.atur(user, company, plant_floor)` writes the scope (the seed's call) and gives or takes Paket Max by the package. Accepted oracle: it creates an account for an unused e-mail and refuses one that exists, so an owner learns an e-mail has a cloud account; the creation limit keeps that slow. Leak hunt 2026-10-29 (H1-H5, round 2): an account made here carries `User.bpt_dibuat_pemilik` (Link Company, permlevel 1), and `akun.cek_user`, `akun.cek_peran_baru` and `peran.atur` keep it that company's operator for good (an owner can't pre-create an e-mail our team later makes an owner or System Manager; an unmarked operator the owner can manage is owner-controlled too, so promoting one means `reset_otp` first, leak hunt N3); `peran.jaga_izin` (User Permission `validate` and `on_update`) keeps every scope permission of a marked account inside its company. Limits per owner per hour (`BATAS`, `JENDELA`, Redis): 10 new accounts (counted for new accounts only: at the limit the owner still edits and deactivates) and 10 temporary passwords plus 2FA resets together, checked before the target lookup so the limit is no oracle. The password and its gate are `akun`'s (marker, `tolak_sesi`, 24 h, `ganti_sandi`); `reset_2fa` also issues a temporary password, because on the cloud only a fresh one sees the QR. `pengguna.bundle.js` asks `sandi_sementara` right after creating an active operator. Onboarding order: an owner needs exactly one Company permission and that company's Plant Floor permission, so create the BPT before the owner (the Bengkel page, below, does both in that order); an owner of a company with no BPT is refused everything (`peran.saring`), and an operator with only a Company permission gets no BPT (403). A User Permission edit re-scopes (`sinkron`) on insert and update; a deletion, or an `apply_to_all`/`is_default` edit, waits for the next sync (parked). Owners are reset by our team on the Bengkel page ("Reset OTP Pemilik", `bengkel.reset_pemilik`), developers with `akun.reset_otp` (bench). While any of the company's BPTs is deactivated (`Plant Floor.bpt_nonaktif`), `simpan_user` accepts only `aktif` 0 (audit `nonaktif`; with `aktif` 1 it locks the Company row first and reads the mark with a locking read, `bengkel.SQL_NONAKTIF`, so a deactivation committed while it waited is seen). Audit: `akun.audit` lines `pemilik:*` with the company, never a password. Restart `bench start` and clear-cache after pulling this: `hooks.py` gained the User Permission `validate`/`on_update` entries. Check: `bpt.replikasi.akun_pemilik._check` (part 1 rolled back on a faked cloud; part 2 `_check_http`, real requests on a faked cloud, commits a throwaway owner and cleans up; refuses unless the site is tunggal with an empty Log Replikasi).
- **Bengkel screen (cloud)** (`bpt/bengkel.py`, page `bengkel`, `public/js/bengkel.bundle.js`, Abel 2026-11-06; detail:
  `.claude/rules/bengkel.md`). Our team (Administrator, or a System Manager by its own Has Role rows) registers a bengkel
  (`setup.pasang_situs(contoh=False)`: Company, gudang, Plant Floor, its layout's Workstations (19 by default), logged by their doc_events), its
  one owner and its PCs from Desk; mode exactly sumber, every method behind `_jaga`. What touches this file: the
  owner's temporary password may be typed (`akun.beri_sandi_sementara(email, pwd)`, `akun.sandi_lemah`'s rule, never
  logged); a PC is added by `perangkat.tambah` (a one-time activation code and QR, shown once, valid 30 minutes; the
  PC makes its own account and key at `aktivasi`) and cut by `perangkat.cabut`; there is no key rotation on the cloud
  (`ganti_kunci` and `bengkel.buat_mesin` are gone): a replacement is Cabut plus a new PC;
  `aktifkan(company, aktif)` sets `Plant Floor.bpt_nonaktif`
  (permlevel 1, replicated, `skema` `field`) through the document: 0 disables the enabled owners, operators and
  Mesin PC accounts (found by `User.bpt_mesin_bpt`; a SPBE PC follows no bengkel, only Cabut stops it), marks them
  `User.bpt_nonaktif_bengkel`, ends their sessions and
  clears its PCs' waiting activation codes, 1 brings back only the marked owners and
  Mesin PC accounts (atomic: Company lock, locking reads, no commit mid-request; `bengkel.md`). While it is set `mesin.kirim`
  refuses the BPT's machines (`mesin:nonaktif` in tunggal, `perangkat:nonaktif` from `perangkat.jaga` on the cloud), `akun_pemilik.simpan_user` takes only `aktif` 0 (audit `nonaktif`,
  judged after the Company lock by a locking read), and `akun.cek_login`/`tolak_sesi` refuse its owners and operators
  (`akun.bengkel_nonaktif`, audit `tolak:akun-nonaktif`).
- **First accounts of a server** (`bpt/pasang.py`, `make setup-cloud` / `make setup-onprem`, `tools/pasang_server.sh`, 2026-10-29; bench only, not whitelisted). The cloud run makes the developer (System Manager), Administrator's OTP (`akun.reset_otp`), the owners of a CSV (`peran.atur`) and the replication user (`sumber.buat_klien`, token to `TOKEN_KE`, default `<site>/private/bpt_replikasi.token`, 0600, a NEW file: `buat_klien` creates it O_EXCL|O_NOFOLLOW and judges it by fstat before any write, and removes it if the commit fails); the on-prem run makes the developer and the first Admin Pertamina (`akun.buat_admin`) and checks `salinan.Klien()`. Administrator's and the developer's passwords are typed at the very end (`pasang.sandi_akhir`, Abel 2026-10-31): `getpass` on the terminal, only with a TTY (getpass would otherwise read stdin with the echo on), one commit per account, default `bpt_sandi_diketik:<hash>` under parent `__bpt_akun` (not in boot; counts only with a stored password) so a rerun asks only what is missing, `akun.sandi_lemah` as `ganti_sandi`'s rule, `akun.setel_sandi_bench` clears any temporary-password marker and ends the sessions. The developer has no password before that. `akun.daftar_otp_bench` enrols it once typed, on both servers: a typed password has no time limit, so it must not open the QR. An account left without one is BELUM, exit 3 (`sandi_belum`). Temporary passwords (owners, the first Admin Pertamina) last 24 h and a rerun never re-issues one (new: `akun.reset_otp`); an existing replication user is never rotated; the cloud fills Log Replikasi once for existing records, then sets default `bpt_isi_awal`. Secrets go once to `SANDI_KE` or the terminal, never inside `sites/*/public`; on the terminal each `<user> OTP (uri)` also gets a QR (`pasang._qr_teks`, never in the `SANDI_KE` file; `_check_sandi` asserts it); accounts are committed before the secrets are written, so a run that dies there is recovered with `akun.reset_otp` per account (`docs/deploy-prep.md`). `pasang.periksa` fails on a converted site that still holds an enabled user with a role the mode forbids or `bpt_demo_sandi` in its own site_config.json, or `ADMIN_PASSWORD` in the bench process's environment. Check: `bpt.pasang._check` (rolled back, on cloud.localhost or onprem.localhost).

- **Machine ingestion** (`bpt/mesin.py`, Tasks 1-3 of the mesin plan): role `Mesin BPT` (`mesin.PERAN`, no Desk, made by `ensure_setup` through `mesin.pastikan`), `User.bpt_mesin_bpt` (the machine's BPT, permlevel 1, read only, `ignore_user_permissions` 1: Frappe filled an empty Link of a new User from its creator's User Permissions, so every operator an owner made carried the owner's Plant Floor there, found by e2e check 10 and replayed in `akun_pemilik._check`; harmless, every reader also asks for the role Mesin BPT, and older rows keep the stray value) and `Retest Tabung.id_mesin` (unique idempotency key, in `skema` `tidak`: never replicated). Task 2: `buat_mesin(plant_floor, nama, keluar, ip=None)` (bench only, never whitelisted; mode tunggal or sumber; the Plant Floor needs a `bpt_kode`; since Bengkel Baru a wrapper over `mesin.siapkan_mesin(plant_floor, nama, rotasi)`, not whitelisted, which writes no file and never commits (create refuses an existing e-mail, rotate a missing one); refused in mode sumber with "Di cloud pakai Tambah PC di halaman Bengkel.": on the cloud our team adds a PC on the Bengkel page, `perangkat.tambah`, a one-time activation code instead of a key file (Site PCs, `bengkel.md`); `bengkel.buat_mesin`/`ganti_kunci` are gone since Task 2.2c) creates or rotates a Website User `mesin-<kode>-<slug>@mesin.invalid` (each slug `[a-z0-9-]`, at most 32, empty refused; the whole e-mail at most `EMAIL_MAKS` 75 so `<email>:<id_mesin 64>` fits `id_mesin`'s 140) with exactly the role Mesin BPT, `bpt_mesin_bpt`, no password (rotation deletes any, ends every session, the old key dies) and a key file `key:secret` at 0600 (`O_NOFOLLOW`, written before the commit: a bad path rolls the rotation back); it refuses an existing user whose roles are not exactly `{Mesin BPT}` or whose BPT differs, and only echoes `ip` for our team to put in site config `bpt_mesin_ip = {email: [CIDR]}`. The gate, `auth._saring_mesin` (called by `saring_token` right after the `akun-mode` and copy-token refusals, before the replication branch): its own `Authorization: token key:secret` (shared helper `_token_sendiri` with layer 4b: no cookie or `sid`, exact shape, own key), mode tunggal or sumber, Has Role rows exactly one PC role (`Mesin BPT` or `Gate SPBE`; both is `mesin:peran`), `blokir.panggilan()` in that role's `perangkat.METODE_PERAN` entry (Mesin BPT: `mesin.kirim`, `lapor`, `perpanjang`; Gate SPBE: `spbe.kirim`, `lapor`, `perpanjang`; `cmd` included), then the gate secret: when site config `bpt_mesin_gerbang` is set, or the user has a `bpt_mesin_ip` entry, `X-BPT-Gerbang-Mesin` (nginx's `mesin.<domain>` block will overwrite it; config source built, Device host layer 0 above, droplet install open) must equal it (`hmac.compare_digest`; a secret that is not a string of 32+, or an IP list without one, fails closed), so `X-BPT-IP` is never trusted from a caller; then, with an entry, `X-BPT-IP` inside it (a malformed list fails closed for every machine). Refusals: `replikasi.tolak("mesin:<alasan>")` (bukan-token, sumber-auth, sesi, bentuk-token, kunci-lain, mode, peran, metode, ip-config, gerbang-config, gerbang, ip-rusak, ip); in mode sumber `_jaga_mesin` calls `perangkat.jaga("Mesin")` right after `mesin:mode` (the device check: a PC row Aktif of kind Mesin and its certificate; a key-only machine account has no row and is refused `perangkat:tidak-ada`, a deactivated BPT `perangkat:nonaktif`); it adds `mesin:nonaktif` right after `mesin:bpt` (in tunggal; a machine of a deactivated BPT, `Plant Floor.bpt_nonaktif`, is refused even with a still-valid key; `bengkel.md`). `blokir.tolak` refuses a `Frappe-Authorization-Source` header other than User for everyone, before `validate_auth` (Frappe would look the key up in another DocType, or answer 500). Mesin BPT is in `akun.PERAN_CLOUD`, so the copy refuses it on save, login, session and token; `akun.cek_login` refuses a machine's password sign-in in every mode (`tolak:akun-mesin`). `kirim` (POST only, not Guest) starts with `_jaga_mesin()` (a machine, mode tunggal or sumber, site config `bpt_mesin` 1 or "1", else `mesin:mode`/`mati`, and a non-machine `mesin:bukan-mesin` through `audit_terbatas`, one line per user per minute: any signed-in user can loop it); then the per-account rate limit, before any mode check or write: Redis `bpt_mesin_batas:<user>` (`BATAS_PANGGIL_MESIN` 60 per `JENDELA_BATAS` 60 s, config `bpt_mesin_batas_panggil`, a positive int or its digits as a string, anything else (a bool, a float) refuses every call `mesin:batas-config`; incrby then expire like `sumber._jaga`), over it 429 "Ditolak. ID" with one `tolak:mesin:batas` audit line per user per minute (`audit_terbatas`, jenis `mesin-batas`); then `bpt_mesin_bpt` must name an existing Plant Floor (`mesin:bpt`). **The batch (Task 3, spec §6.7).** `kirim(versi, retest)` (untyped parameters, so Frappe's type check never answers first): `versi` 1 (int or "1", never a bool), `retest` a list of 1..`BATAS_RETEST` 200 dicts and the body at most `BODY_MAKS` 1 MB, else 417 "Parameter tidak valid. ID" (audit `tolak:parameter` in `bpt.mesin.log`). Each retest goes through `periksa_retest(r, plant_floor)` (writes nothing): keys `plant_floor`/`bpt` ignored, a derived key (`TURUNAN`: status, alasan_afkir, jumlah_plat, berat_akhir, jalur_pas, persen_pengembangan, tanggal, retest_ke, source; in the trail `stasiun`, `sumber`) is `field-turunan`, any other unknown key `field-asing` (versi 1; a later version may add keys, e.g. a seal per retest); `id_mesin` `[A-Za-z0-9._:-]{1,64}`; `waktu_baca` ISO 8601 with a zone (naive is `-tipe`), turned into the site's zone, not older than 30 days (`waktu_baca-rentang`, permanent: only for older ones) and at most 5 minutes ahead (`waktu-depan`, temporary: `SEMENTARA` = `batas-harian`, `bentrok`, `waktu-depan`, the per-item codes a PC agent keeps queued instead of quarantining, contract 7.1); `kelas` R1-R4, R4 only when the BPT's `Alokasi Tabung.annealing` is set (`kelas-annealing`); the cylinder's keys flat in the retest (spec §6.7; a nested `tabung` is `field-asing`): `kode` `[A-Za-z0-9][A-Za-z0-9._-]{0,63}`, `kode_pabrikan`, `no_seri` required, `tahun_pembuatan` 1970-this year, `berat_tertulis` 4-6 (on the new cylinder and the retest); measurements per `UKUR` with exact JSON types (a bool is no number, "35" and 35.0 are no Int, NaN/inf refused, -0.0 stored 0); `p1`/`p2` both or neither, neither only for R2 or `bocor_awal`, `p2 <= p1`; text at most 140 without `utils.NAMA_HTML`, control characters or a lone surrogate; `jejak` at most 18 rows, `langkah` 1-18 unique, `waktu` HH:MM:SS, `status` Lulus/Gagal, `bukti` `periksa.POLA_BUKTI`. Codes are `<field>-tipe`, `-rentang`, `-wajib`. The same `id_mesin` twice in a batch (case folded, like MariaDB) is `id_mesin-ganda`. The rest are stored oldest `waktu_baca` first (`retest_ke` follows time), each in its own savepoint (`_simpan`): key `<user>:<id_mesin>` (at most 140, ruling M6) already stored is `sudah` with its name (a key that differs only in case is `id_mesin-bentrok`); else the Tabung LPG row is read `for update` (fail closed: an existing cylinder is accepted only when its `bpt_terakhir` is the machine's BPT or its status is Beredar; anything else, an empty `bpt_terakhir` included, is `tabung-bpt-lain`, so a machine never takes another BPT's cylinder out of its stock; identity fields of an existing cylinder are never written; a Beredar cylinder coming from another BPT gets its `do_terakhir` (another company's DO, readable to Paket Max through the link) cleared by a document save, so the change log records it), a new one is created (Dalam Retest, the account's BPT), then `Retest Tabung` is inserted through the controller (`source` Mesin, `retest_ke` = `jumlah_retest` + 1, `id_mesin` the key, trail `stasiun` from the BPT's Workstation with that `bpt_stasiun`, else `setup.STATIONS`, `sumber` from `setup.SUMBER`), so rbs derives status, plates, lane and the change log records it. A UniqueValidationError or DuplicateEntryError (a parallel identical batch, or a cylinder created at the same moment) rolls the savepoint back, reads the key with a locking read (a plain read in REPEATABLE READ misses the other commit): `sudah`, else it is tried again (`TRIES` 4 attempts in all), else `bentrok`; any other ValidationError is `validasi`; Frappe's messages are cleared so none reaches the machine. `RetestTabung.after_insert` reads the cylinder `for_update` (else two side-by-side retests lose one `jumlah_retest`). First thing, before any query, `kirim` empties `frappe.local.form_dict` (only `cmd` stays; the batch lives in its bound arguments): Frappe's deadlock and timeout paths (`database.sql`) call `log_error`, which would store the request form (the whole batch) in Error Log, a deferred insert no rollback undoes, and send it to Sentry (final review RISK I). An unexpected error rolls back the retest in flight only and answers 417 "Gagal memproses. ID": the retests before it were committed one by one and stay, and a resend answers `sudah` for them. Its audit line `galat` carries the class name (or `indeks` for MariaDB error 1176, a FORCE INDEX on an index a migrate has not made yet) and `baru=<n>`, the retests stored before it. Answer `{versi, id, hasil: [{id_mesin, hasil, nama|alasan}]}` in the batch's order (`id_mesin` echoed only when it has the right shape); one audit line per batch in `logs/bpt.mesin.log` (logger `bpt.mesin`: `hasil`, `id`, `user`, `plant_floor`, `baru`, `sudah`, `tolak`, `tabung_baru`, `ms`; never a retest). **Close-out (Task 5 fix rounds 1 and 2, 2026-10-27).** (1) Every refusal of the gate (`auth.py`, layers 4b and `mesin:*`), of `_jaga_mesin` (`mesin:mode`/`mati`/`bpt`/`batas-config`/`harian-config`) and of layer 5 (`sumber._jaga`, `tolak:batas` included) goes through `replikasi.tolak_terbatas`: one audit line per user and FULL reason per minute (`audit_terbatas`, jenis `tolak:<alasan>`), so a decoy refusal cannot hide a different one (a foreign `X-BPT-IP` behind a wrong secret), and the next line of a reason carries `ditahan` (calls held back). The caller still gets the same answer with its own id; `replikasi.reset_tolak()` clears the windows for `_check`s. The held-back count of a reason keeps `TAHAN_TTL` (600 s) from its LAST hold, so it is never lost. (2) `bpt_mesin_gerbang` is required whenever `bpt_mesin` is 1, tunggal and sumber alike, no opt-out (`mesin:gerbang-config`): a machine token would otherwise work on any vhost forwarding `Authorization`, skipping nginx's body cap and one-path filter. (3) A daily cap per BPT (every account of it): site config `bpt_mesin_batas_harian`, default `BATAS_HARIAN` 4000, at most `cocok.DAFTAR_MAKS` minus 1000 (above it, or any malformed value, refuses every call `mesin:harian-config`; parsed by `mesin.batas_harian()`, which the Mesin Demo switch shares: None switches the demo off), so a flood cannot push a BPT-day past the copy's reconciliation limit nor squat cylinder codes without limit. `kirim` serialises the batches of one BPT with a MariaDB named lock (`GET_LOCK(mesin.nama_kunci(plant_floor), KUNCI_TUNGGU 5 s)`, the name `bpt_mesin:` + the first 40 hex of SHA-1 of `<db_name>:<plant_floor>` like `log._kunci()`: lock names are server-wide, so two sites on one MariaDB with the same seeded Plant Floors never make each other answer `sibuk`, and two long names never merge under the 64-character cap; released in a `finally`, so it never outlives the batch and dies with the connection). It is not a row lock and not `lock in share mode`: it blocks no other writer (a Desk save of the Plant Floor or of another BPT's retest, another BPT's batch, a migrate). The batch is committed right before the lock is taken (nothing written yet), so the counts read what the last batch of this BPT committed, with plain selects on the composite indexes `bpt_mesin_pf_creation` and `bpt_mesin_pf_tanggal` on `(plant_floor, creation)` / `(plant_floor, tanggal)` (`INDEKS`, made idempotently by `mesin.pastikan` in `ensure_setup`; `_check_kirim` EXPLAINs both counts: no `ALL`, no bare `creation`/`tanggal` index): machine retests inserted today (`creation`, so back-dating `waktu_baca` buys nothing) and, per claimed `tanggal`, those with that day; a resend (`sudah`) never counts; past the cap a retest is `tolak` `batas-harian` before any write. Each stored retest is committed on its own (otherwise the naming series row it locks would stall every other Retest Tabung insert on the site for the whole batch), and the lock is released after the last commit; a batch that dies half way keeps what it stored and the resend answers `sudah` for it. A deadlock (two new cylinders landing in one gap of the primary key) rolls back that one retest only and it is tried again (`TRIES` 4, then `tolak` `bentrok`). If the lock is still busy after `KUNCI_TUNGGU`, the whole batch answers HTTP 503 `{"versi", "id", "kode": "sibuk", "hasil": []}`, nothing written, one throttled audit line `sibuk`: the machine resends later (`tools/mesin_tiruan.py` counts it as a failed kiriman, exit 1, and does not advance its numbers, so the next run resends the same ones). Parallel batches of one BPT take turns, so the cap is not overshot. The batch audit line also counts `tabung_baru`. No tool releases a squatted cylinder code: a System Manager fixes the Tabung in Desk. (4) `RetestTabung.validate` drops an `id_mesin` unless `flags.bpt_mesin` (set only by `_tulis`) and keeps a stored one on a save, so nobody pre-stores a machine's key; the copy never receives `id_mesin`, and the seed and `simpan` never set it. Known gaps (accepted unless noted): two concurrent batches creating the same new cylinder may answer `bentrok` for one retest when the retry also collides (the machine resends); `tabung-bpt-lain` versus `baru` tells a machine that a non-shipped cylinder code exists at another BPT (needs the physical code, rate-limited); `nama` in answers shows the shared RTB numbering series (the spec mandates it); a late retest landing in an already closed stock day (`stok.tutup_hari`) is not reposted (P5); a refused retest's row lock is held until the batch ends (InnoDB keeps locks past a savepoint rollback); a deadlock between two batches is retried per retest (`TRIES` 4, then `bentrok`); the locking re-read after a unique clash runs outside the deadlock retry, so a deadlock there answers 417 `galat` (earlier retests kept, the resend recovers); Frappe's "Query deadlocked" or "Query timed out" Error Log row (System Manager read only) still carries the traceback with the frames' variables from `database.sql` down, so it can hold ONE retest's values (the statement in flight: its code, `id_mesin`, readings), never the rest of the batch (`_check_kirim` asserts it with the real `get_traceback(with_context=True)`); telemetry is off on every site (`setup._ensure_brand` sets System Settings `enable_telemetry` 0), so nothing goes to Sentry; trail text with "<" is refused (the copy's `periksa` would stop on it; the seed's old "< 1,905 → afkir" is now "di bawah 1,905", `bpt.patches.jejak_tanpa_sudut`); `jejak` rows are not checked against `rbs.TANPA` or the afkir step. `api.find` by serial returns the first match the caller may read (`get_list`), since a machine can create a cylinder with another BPT's serial. **Device layer 0 (Phase 1):** `kirim` is in `perangkat_gerbang.METODE`, so before any of the above a call needs that layer too (Device host layer 0, above): exactly the path `/api/method/bpt.mesin.kirim`, `X-BPT-Gerbang-Mesin` equal to `bpt_mesin_gerbang`, no `cmd`/`sid`/session, and a PEM-shaped `X-BPT-Sertifikat` header (nginx's escaped client certificate). `mesin._check` sends a test certificate (`perangkat_gerbang._sertifikat_uji`) on every passing call and runs the blocks that test the machine gate's own refusals (`gerbang-config`, `gerbang`, `metode`, `ip-config`, the decoy, `cmd` swaps, the private-file `cmd`, the cookie-session and replication-user cases) inside `perangkat_gerbang._tanpa_saring()`; `tools/mesin_tiruan.py --sertifikat-file <pem>` (only with `--gerbang-file`) sends the header for a bench reached without nginx. Checks: `bpt.mesin._check` (part 1 read only, part 2 rolled back, part 3 real WSGI: commits throwaway machines, a private file and, when absent, the role Replikasi BPT, cleans users, files, roles, throttle keys and Activity Log in `finally`; tunggal site with an empty Log Replikasi only; also a JSON batch over HTTP and 429, the throttled gate refusals, `gerbang-config` in sumber) and `bpt.mesin._check_kirim` (rolled back, `frappe.db.commit` a no-op inside it, row counts compared; Review Focus 1, 2, 4, 5 of the mesin plan, the type and range codes, another BPT's cylinder (empty `bpt_terakhir` refused, a foreign `do_terakhir` cleared and logged), `api.find` by a duplicated serial, the rate limit and its config, the daily cap and its config, parallel batches of two BPTs (both 200), a Desk insert and a Plant Floor save during a batch (< 2 s), `sibuk`, the EXPLAINs, `id_mesin` only from `kirim`, Desk retests storing `id_mesin` NULL).

- **Two-site test** (Task 13, §6.5, §6.6, §11 in part): `tools/e2e_salinan.sh` with `tools/ca_dev.sh` and
  `tools/gerbang_dev.py` (dev nginx stand-in), `.claude/rules/tools.md`. Check 8 (mesin plan Task 5, 2026-10-27) runs the
  machine path on the same two sites: since Task 2.3c (2026-11-14) from a real PC Mesin (`perangkat._uji_siapkan`,
  `_uji_tambah`, `tools/pc_tiruan.py aktivasi`), `mesin_tiruan.py` posts straight to the cloud's `kirim` with the PC's
  token and leaf (no replication gate, the device config on the cloud only), the copy then holds the machine's retests (without
  `id_mesin`, which `skema` never sends), `cocokkan` repairs 0 and the copy's Dasbor Proses counts them. Check 8 itself
  found no bug. Check 9 (akun-cloud plan Task 4, 2026-10-29) proves the cloud's accounts on the migrated sumber site,
  not `konfig_uji`: an owner's first sign-in by /login's QR key and OTP, the temporary-password dialog, the
  `pengguna-bengkel` screen, an operator made through `akun_pemilik` that signs in the same way and reads only its BPT,
  another company's BPT refused, a password alone making no session; it found no bug. Check 10 (Bengkel Baru, Abel
  2026-11-06) drives the Bengkel page in Desk as a cloud developer (System Manager signed in by QR + OTP): a PT picked
  from the registered list, its owner with a typed temporary password; the owner signs in by QR + OTP, is refused the
  page, makes an operator; "Tambah PC" shows a one-time code (text and QR, gone after Tutup), `pc_tiruan.py` activates
  the PC with it (Aktif, then its heartbeat on the row), its batch is `baru`, "Cabut" makes it Dicabut and refuses its
  next batch (Task 2.3c); after a puller round the copy holds the Plant Floor, its 19 Workstations and the retest;
  a second, live PC posts, then "Nonaktifkan" disables the accounts and refuses that live PC's next batch, and the copy's BPT Live shows the "Nonaktif" badge. Its cleanup deletes
  the bengkel on the copy first (flag `bpt_replikasi`, not archived: 19 Workstations of ~160 would trip the archive
  brake), then on the cloud. Check 11 (SPBE data, Phase 4 Task 4, 2026-11-14): `spbe.siapkan_uji` makes the test SPBE
  `UJI-E2E11` with an Aktif PC row and account on the cloud, `spbe_tiruan.py` posts 3 visits (`baru 15`), resends them
  (`sudah 15`) and an older IN_SITE state with a higher seq (`sudah 1`, still COMPLETED); after `putaran` the copy holds
  the 3 COMPLETED visits with one langkah row each, the `&` company name as sent and every `seq` 0 or empty (never replicated), and `cocokkan`
  repairs 0; cleanup deletes the SPBE on the copy first (flag `bpt_replikasi`), then `_uji_bersihkan` on the cloud.
  Check 12 (SPK push, 2026-11-15): an SPK with a PDF saved on the copy reaches the cloud after one puller round
  (`perlu_berkas`, then its file) under the same name and `sidik`, with one private File; a throwaway SMD owner
  downloads it over HTTP (200, same SHA-256), Guest gets 403/404.
  `crawl` also walks the cloud as that owner and operator and as a developer (System
  Manager: the Bengkel page is in its Pengguna sidebar). `tools/e2e_salinan.sh crawl` (Desk on the copy as Pertamina, Pertamina MOR and Administrator) found one:
  Beranda showed Administrator an error dialog for the Stock Entry and Delivery Note shortcuts the copy shuts
  (`blokir.beranda` now leaves them out). Task 13 itself found: Python 3.13+ refuses a certificate
  without an Authority Key Identifier (the client's `Klien` then fails as `jaringan`; `docs/deploy-prep.md`), and the
  seed's trail text "< 1,905 → afkir" stopped the copy at the first page (`html:Jejak Proses Tabung.hasil`; now words,
  `setup.TEBAL_AFKIR`, the patch rewrites stored rows on the cloud and logs their retests, `setup._check_seed` asserts
  no sample value has `<` or `>`). A cloud System Manager typing `<` or `>` into a replicated field still stops the
  copy (accepted: of the Desk roles only System Manager and Administrator have write on the replicated DocTypes;
  no owner, operator, Paket Max or Pertamina role does, and machines are refused it by `mesin.periksa_retest`. A
  write permission given to another role later reopens this). `skema.sudut_tersimpan()` lists stored sent text
  columns holding `<`/`>` and `skema._check` fails on any (run it on a site before it becomes the cloud). The
  Retest Tabung names are `RTB-` + 7 to 12 digits (`periksa.POLA_NAMA`; trail rows `-NN` or Frappe's 10-character
  hash): autoname pads to 7 digits and grows past them after RTB-9999999, which a 7-digit-only pattern refused.

## Notes for the rest of P3 / P4

Plans: `docs/superpowers/plans/2026-10-27-bpt-onprem-p3.md` (P3) and `docs/superpowers/plans/2026-10-27-bpt-mesin-api.md`
(machine ingestion). The page applier and the puller are built (sections above); P4 is the last section.

- Beware child-row name collisions when two parents swap names inside one page: child rows are plain INSERTs.
- `simpan` skips `peran.ubah`: after any page that wrote Plant Floor or Workstation (a `bpt_mor` or company move), call
  `peran.sinkron()` so the on-prem scope follows, and `alokasi.sinkron()` (a new or moved BPT's Alokasi row and MOR;
  `peran.ubah` does both on the cloud since PR #5).
- After a cloud restore from an old backup, `tarik` answers 417 "Kursor di depan sumber" (cursor ahead, or the
  fingerprint of the row at the cursor differs): alarm and resync in full. 417 "Kursor terlalu lama" means the cursor
  is below the purge line. Both: the cursor runbook above (`log.tanda_kursor`, `isi_awal`, `salinan.setel_kursor`).
- ERPNext's Job Card writes `frappe.db.set_value("Workstation", ..., "status", ...)` (`job_card.py` around lines 1335,
  1409, 1412). That skips doc_events, so no log row, and it is in ERPNext, outside the write scanner's `bpt/**`.
  Reconciliation (`cocok`) covers Workstation status for that reason.

## P4: the nginx mTLS gate

Plan `docs/superpowers/plans/2026-11-06-bpt-p4-nginx-replikasi.md`. Built and tested locally: the private CA
(`tools/ca_replikasi.sh`), the config source (`deploy/nginx/`: `bpt-replikasi.conf.in`, `bpt-utama.conf.in`,
`render.py`, `cloudflare-ips.txt`; `render.py periksa` proves the six-name `location =` list equals `sumber.METODE`
and `gerbang_dev.py`'s, each location's `limit_except` the HTTP method of that endpoint's
`@frappe.whitelist(methods=[...])` line, and each location's own `client_max_body_size`: `spk` 12m, the rest 2m), the local harness (`tools/nginx_lokal.sh`, `tools/uji_gerbang.sh`), the e2e
through the real nginx (`GERBANG=nginx tools/e2e_salinan.sh`) and the droplet installer and runbook
(`deploy/droplet/nginx-bpt.sh`, `nginx_bpt.py`, `deploy/droplet/README.md` "Gerbang replikasi (P4)"). The gate
secret's include (`replikasi-gerbang.conf`) is exactly `set $bpt_gerbang "<48 hex>";`; the location sends
`proxy_set_header X-BPT-Gerbang $bpt_gerbang;`, so an empty or missing include fails `nginx -t` (never passes the
caller's header), and `nginx_bpt.py` refuses a `smagri.conf` whose non-bpt part mentions `bpt_gerbang` (nginx
variables are global). The gate also 404s a `cmd` or `sid` query field (any case, letters percent-encoded),
fixes `X-Frappe-Site-Name`, turns `ssl_session_cache` off, and answers unknown paths by `try_files` (after the access
phase), so an address off the allowlist gets 403 everywhere. A body is beyond nginx: layer 0 (Endpoint guard, above)
refuses a body `cmd` or `sid`. The main vhost 404s a `cmd` query naming `bpt.replikasi`/`bpt.mesin` (the name or the
dot percent-encoded) and sends `X-Frappe-Site-Name $host`. Its regex misses a percent-encoded value (`cmd=%62pt...`)
and every body `cmd`: for `bpt.replikasi.*` layer 0 refuses those (it needs the gate secret, which that vhost
empties); for `bpt.mesin.kirim` it is `auth._saring_mesin` plus the machine's own token (and `bpt_mesin_gerbang`).
Still open: the rest of the droplet rollout (plan Task 7; the gate itself is installed since 2026-11-07, status in
`docs/deploy-prep.md`): the full `uji_gerbang.sh` run against it, then sumber on demo-bpt (sumber stays off an
internet-facing host until then), the droplet install of the machine host `mesin.<domain>` (machines stay off,
`bpt_mesin` unset). Built since integrasi-lokasi Phase 1: its app layer 0, keyed on `X-BPT-Gerbang-Mesin`
(`perangkat_gerbang.py`, Device host layer 0 above), its nginx config source and local harness
(`deploy/nginx/bpt-mesin.conf.in`, `render.py mesin`, `nginx_lokal.sh --perangkat`, `uji_gerbang_mesin.sh`) and the
device CA split, offline root + `pathlen:0` intermediate (`tools/ca_perangkat.sh`; the replication CA stays a single
CA). What is left: the device host's droplet install (`nginx-bpt.sh` does not render it yet; `deploy/droplet/README.md`,
CA perangkat), CRL automation for both CAs, and the load test at 600 BPTs.
