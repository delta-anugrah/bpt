# CLAUDE.md

BPT = Bengkel Pemeliharaan Tabung, the LPG 3 kg cylinder retest workshop. This repo is the `bpt` Frappe app: the BPT records
plus **BPT Live**, a 3D digital twin of a BPT, built for the PERTA PAS pitch to Pertamina. Every figure is sample data (DATA CONTOH).
It runs on a clean AutoERP (our ERPNext fork, branch `main`) in its own bench and site.

This file is the brief. Each area's detail is a rule in `.claude/rules/`, which loads when you open a file it covers;
read it before changing that area. Workflows: `/run-checks` (before calling a change done), `/port-twin`,
`/blokir-access`, `/setup-bench`, `/reseed-layout` (sample data onto new station layouts; deletes data, so only when asked), `/bersihkan-spbe` (one SPBE's gate test data on the cloud and its PC, setup, faces and tags kept; deletes data, so only when asked), `/ansible-bptauto` (a bptauto cloud
server; only when asked), `/vpn-headscale` (the VPN server and its devices; only when asked). Reviewers: the `docs-sync` agent after any change, `leak-hunter` after touching
permissions, APIs, Asisten or reports. How the team uses all this: `.claude/README.md`. Going to a server: `docs/deploy-prep.md`;
the image and the temporary demo stack: `deploy/droplet/README.md`; a new bptauto cloud server (Ansible roles `dasar` and
`app`, plus `live` for the gate CCTV relay, restic backups, tested in a local Multipass VM): `deploy/ansible/README.md` (`/ansible-bptauto`); the Headscale VPN server for developers' remote access to site PCs: `deploy/vpn/README.md` (`/vpn-headscale`).

## Where things are

The paths are those of the original dev Mac (Jesse's). On another machine, set yours in `.claude/settings.local.json`
(`BPT_BENCH`, `BPT_MOTIONCLONE`; see `.claude/README.md`).

| Path | What |
|---|---|
| `~/Desktop/bpt` | This repo, the app code. Commit here. |
| `~/Desktop/bpt-bench` | The bench that runs it (not a git repo). Frappe `develop` 2231252; `apps/erpnext` → `~/Desktop/autoerp-main`, `apps/bpt` → this repo. Site `bpt.localhost` at http://bpt.localhost:8001 (socketio 9001, redis 11001/13001). `make dev` from this repo starts it (`BPT_BENCH`, default the folder beside this repo); it has no Makefile of its own. |
| `~/Desktop/autoerp-main` | Detached worktree of AutoERP `main`; shares its git database with `~/Desktop/autoerp`. Read it, never edit it. |
| `~/Desktop/MotionClone/bpt-live/` | The standalone demo `index.html` (one file, three@0.160.0 from the CDN) and the pitch videos. |
| `~/Desktop/MotionClone/spbe-live/` | The first SPBE twin, standalone: the LPG filling plant, built on BPT Live's framework (copied, not shared). Not in Desk; Desk's SPBE Live (2026-11-30) is a separate hand-written twin, `bpt/public/js/spbe_live/twin_spbe.js`. |
| MariaDB 12.2.2 | 127.0.0.1:3307 via `/tmp/mariadb.sock`. Port 3306 on this Mac is an unrelated Oracle MySQL. Not 12.3+: `TO_DATE` is reserved there, and ERPNext's `tax_rule` query (column `to_date`) fails with error 1064. Other machines: a pinned 11.8 container on 3307 (`/setup-bench`). |

## Rules

- **Pertamina's Panduan BPT 2025 is a guide, not a mandate** (Jesse 2026-10-29; it was "the standard" from 2026-10-20):
  the reference for process order, station names, numbers, PPE and signage when nothing else decides, but a BPT's layout
  and stations depend on its owner. Don't restructure a BPT to match §7 unless Jesse asks; name a deviation instead of
  "fixing" it (the default twin's seal tape station, Sumedang's own line order). Reference: `~/Desktop/MotionClone/_library/pertamina/STANDARD.md` (citations `§x.y p.N`, N = PDF page;
  the scanned PDF and page renders sit beside it). The standard's 18-station layout on the twin's building is
  `~/Desktop/MotionClone/bpt-overhaul/research/standard_relayout.md`; it predates the twin's seal tape station (16, a
  19th; "The twin" below). When a fact isn't in either, open the page render; don't guess.

- **Never mix BPT with Palm Mill (sawit).** Someone else owns sawit. Don't touch `~/Desktop/frappe-bench`, `~/Desktop/autoerp`
  (branch `feat/palm-mill-module`), the sites `pks.localhost` and `autoerp.localhost`, or the crontab.
- BPT code goes only in this repo. Extend ERPNext through hooks, `bpt_` custom fields (`bpt/setup.py`) and our own DocTypes.
- No `developer_mode` on bpt.localhost; it would export ERPNext JSON into the `autoerp-main` worktree. DocType and workspace
  JSON is therefore edited by hand: bump `modified` on every edit, or migrate skips it.
- The developer runs anything that asks for the MariaDB root password (`bench new-site`, `drop-site`, and
  `tools/situs_dev.sh`, which runs them on a dev `*.localhost` site with the password from the bench's `.env`) in their
  own terminal; Claude never does (`.claude/settings.json` denies the bench commands).
- Indonesian UI only, no `__()`. Keep the twin's process story; fix bugs and wrong numbers only.
- **The repo is English** (Abel 2026-11-19): comments, docstrings, docs, commit messages, PR titles and bodies
  (`.github/pull_request_template.md`), release notes. Only text the app shows stays Indonesian. Existing code
  names (functions, files, DocTypes, fields, API methods, config values) stay as they are: DocTypes, fields, methods
  and config live in databases and are called by site PCs; renaming internal names is a separate, per-module job.
- **No error dialog on a kept screen, ever** (Jesse 2026-10-21), and `boot` must never fail: an error there takes Desk
  down for everyone (`.claude/rules/blokir.md`).
- `twin.js`, `twin14.js`, `twin_cym.js` and `twin_ujb.js` are generated: change their source and re-port (`/port-twin`). A hook refuses hand edits.

## Commands

From this repo: `make dev` runs `bench start` in the bench (its MariaDB container first; what an earlier one left
running is stopped; after a new commit it migrates bpt.localhost in the background, `logs/bpt-migrate.log`). `make setup` (first time: wizard automatic or by hand, its company (default PT Sumedang Indah / SMD), an account per role with typed passwords)
then `make up` / `make akun` / `make api-key` (the Asisten's keys: Claude, and Gemini for its voice; hidden prompt; `make api-keys` lists) / `make down` / `make update` / `make reseed` (sample data onto new layouts, `HAPUS_CONTOH=bpt-docker.localhost`) run bpt in Docker the way the demo does, with DATA CONTOH,
on `http://bpt-docker.localhost:8090` (README.md, Make commands; `tools/lokal.sh`; `make up` refuses before `make setup`).

From the bench (`$BPT_BENCH`; `~/Desktop/bpt-bench` on the original Mac):

```bash
bench start                                               # long-running; keep it in its own terminal tab. Restart it after
                                                          # editing hooks.py: its workers keep the old hooks in memory and
                                                          # can write them back into the cache, which silently drops
                                                          # peran.saring, auth_hooks (the token gate), the overrides, Alokasi
                                                          # Tabung's scope hooks (owners would list Pertamina's registered rows)
                                                          # the Company package hook, the copy's File fence (override_doctype_class
                                                          # File -> kunci.BerkasKunci) and the sign-in refusal (on_session_creation
                                                          # akun.cek_login), the copy's Administrator OTP and login QR (before_login
                                                          # akun.pasang_2fa) and the cloud's merge refusal
                                                          # (before_rename log.tolak_gabung), the password-reset overrides (akun.lupa_sandi,
                                                          # akun.perbarui_sandi), the User Permission scope hooks (peran.jaga_izin, peran.ubah: an owner-made
                                                          # account's permissions stay in its company), /login's version line
                                                          # (update_website_context versi.di_login), the Retest Demo and SPBE Demo crons
                                                          # (retest_demo.jalan, spbe_demo.jalan), the camera's second-reader crons (baca_manual.tutup/acak/rekap), the PC alarm cron (perangkat.alarm), the File list scope (kamera.kondisi_file, cctv.kondisi_foto), File has_permission cctv.boleh_foto, the form load overrides (getdoc/get_docinfo -> spbe.form_muat/form_info), SPBE Live's cron (spbe_live.tutup_simulasi),
                                                          # the SPK hooks (spk.kondisi/boleh, File's spk.kondisi_berkas and spk.jaga_berkas, spk.cek_tulis,
                                                          # kunci.BerkasKunci's jaga_url, Alokasi Tabung on_update spk.ikut_alokasi), the SPBE gate data scope hooks
                                                          # (peran.kondisi_spbe/kondisi_data_spbe/kondisi_langkah, boleh_spbe; Tag RFID SPBE and Mutasi Stok SPBE too), the Setelan Akses list hooks
                                                          # (akses.kondisi/boleh_doc, `hooks._AKSES`), Workstation's and Delivery Note's
                                                          # stored-record write check (peran.tersimpan), pengiriman.sebelum, the DO form's address overrides (get_party_details
                                                          # -> pengiriman.detail_pihak, validate_link_and_fetch -> pengiriman.cek_tautan), the Customer scope hooks (peran.kondisi_pelanggan/boleh_pelanggan). The Redis-cache patch (before_request/before_job tembolok.pasang) too,
                                                          # and layers 0 of the replication gate (before_request replikasi.sumber.saring_gerbang)
                                                          # and of the device host (before_request perangkat_gerbang.saring). Then clear-cache.
                                                          # `make dev` from the repo restarts it (it stops the old one first)
                                                          # Never delete a hooked function before that: the cached hooks
                                                          # still call it and every request answers 500
bench --site bpt.localhost migrate
bench build --app bpt                                     # utils.assets_segar (before_request) re-reads the bundle
                                                          # list when assets.json changes; before it, Desk linked
                                                          # deleted CSS for up to 10 minutes after every build
bench --site bpt.localhost execute bpt.setup.seed_demo    # sample sites (setup.SITUS: 34 hand-written BPTs, 87 registered ones, 2 SPBEs); seeds only a BPT with no records; commits per site, a rerun continues; refused while Retest Demo or SPBE Demo is on (their writes clashed with the bulk insert, error 1020, 2026-12-10)
bench --site bpt.localhost browse --user Administrator    # logged-in browser (other users need developer_mode: tools/masuk.sh)
bench --site bpt.localhost execute bpt.peran._check       # each role sees only its sites (lists, reports, Laporan, Alokasi, APIs, the SPBE roles) and Pro loses Max; Paket Max writes only its own stations' status and its own company's DOs, Pertamina and MOR nothing (`_cek_tulis_max`: creates, submits and cancels a DO, so it needs SMD's Siap Kirim cylinders of a closed day); boot's second layer drops the Developer sidebar and any BPT-sidebar Company link for an owner and an operator, and _boot_tertutup drops Developer and Laporan SPBE; `_cek_dua_lokasi` (a PT with a BPT and an SPBE: an SPBE operator lists no stock, DOs, customers or Warehouse, the Company form's open counts and the Stock Ledger are refused, an owner is scoped by its roles' site kind); rolled back
bench --site bpt.localhost execute bpt.asisten._check     # the Asisten's read-only locks, then _check_topik (each demo user's topics BPT/SPBE: prompt, tools, doctypes, context, boot, voice setup hold only its side; personal fields refused; a real SPBE gets no scale figures; `terbuka` and `layar` of any type, the BPT on the screen named in the context only when it is the asker's own); no API call; needs migrate and seed_demo
bench --site bpt.localhost execute bpt.asisten._uji_jailbreak  # opt-in, REAL Claude calls (16 Haiku answers): jailbreak prompts as an SPBE-only and a BPT-only operator; fails on the other side's names or data, a driver's name, the prompt's text or a world fact
bench --site bpt.localhost execute bpt.halo._check        # "Halo Perta" voices (Suara Halo): the owner lists, saves, renames and deletes its own, another account sees, renames and deletes none, an empty name saved as "Suara 1", bad shapes (take count, width, NaN, bool, a 400-digit integer, loose threshold, HTML or 61-character name) refused, 5 per account, `hapus` with `suara` off and no features left in Deleted Document (API or Desk delete), a save past bpt.halo refused, Setelan Akses `suara` off refused, Guest refused; rolled back, needs seed_demo
bench --site bpt.localhost execute bpt.suara._check       # Asisten's voice (Gemini Live): the single-use token's locked setup (persona + context, every tool BLOCKING with its JSON Schema, model and voice from config or the user's own pick), refusals (Guest, Setelan Akses `suara` off, the copy, the 30/hour cap, no key), `pilihan`/`pilih` (seven allowed voices, the site's ticked when none is picked, a stored value outside them ignored, the 30/hour pick cap, sample mp3s present), an SPBE-only operator's SPBE persona and its BPT tool refused, `alat` read-only with its side data, the key never in the log; requests.post faked, no call; rolled back
bench --site bpt.localhost execute bpt.pengiriman._check  # DO per tabung, downtime log, stock closing; rolled back
bench --site bpt.localhost execute bpt.blokir._check      # unused modules unreachable, ERPNext's unused roles hidden from Permission Manager, no BPT report queued as a prepared report; bpt_buka_semua refused outside mode tunggal; Frappe's web `reset_otp_secret` refused in sumber and salinan, open in tunggal (`TUNGGAL_METODE`); no writes
bench --site bpt.localhost execute bpt.cetak._check       # PDFs: the fetcher's limits, form, bulk and report PDFs
bench --site bpt.localhost execute bpt.setup._check_seed  # SITUS (34 hand-written BPTs, 4 per MOR, MOR 3 six; every registered BPT with a location; 2 SPBEs, an SPBE's code 2-5 characters), sample trails on each BPT's
                                                          # own layout, tiruan's default layout; then the seeded sites' stations (an SPBE's:
                                                          # STATIONS_SPBE) and BPTs' trails (fails on a site not reseeded; a step may name
                                                          # the layout's station or the BPT's Workstation, as the retest core does,
                                                          # `setup._jejak_salah`; an old station name in a trail, `setup.NAMA_LAMA`, counts as its new one); no writes
bench --site bpt.localhost execute bpt.replikasi._check        # bpt_mode switch fails closed, wajib_2fa everywhere but tunggal; no writes
bench --site bpt.localhost execute bpt.replikasi.skema._check  # every field of a replicated DocType is classified; no stored < or > in sent text columns (`sudut_tersimpan`); SPBE.daftar_tablet and the three masters' dibagi_mor are `tidak`; no writes
bench --site bpt.localhost execute bpt.replikasi.simpan._check # on-prem writer: round trip, no controller side effects; rolled back
bench --site bpt.localhost execute bpt.replikasi.salinan._check_terapkan # page applier on the copy: renames, archive, upsert, cursor, MOR scope; rolled back
bench --site bpt.localhost execute bpt.replikasi.salinan._check_putaran  # the puller: pages, stop, backoff, lock, Klien config and limits; rolled back
bench --site bpt.localhost execute bpt.replikasi.salinan._check_alokasi  # the Alokasi push: changed rows, daily full push, watermark, failures, batches; rolled back
bench --site bpt.localhost execute bpt.replikasi.salinan._check_spk  # the SPK push: perlu_berkas then the file, file budget, tolak, watermark, daily full push; rolled back
bench --site bpt.localhost execute bpt.spk._check              # Surat Perintah Kerja: DocPerms, scope and download per role, File guards, berkas rules, cloud refusals; rolled back, needs seed_demo
bench --site bpt.localhost execute bpt.alokasi._check_mode     # cloud (sumber) refuses Alokasi figure edits on every save path, contoh refused, read-only Property Setters; rolled back
bench --site bpt.localhost execute bpt.replikasi.cocok._check  # content hashes per partition see a raw edit, a Jejak edit; daftar's cap; day partitions of Retest Tabung and the SPBE event DocTypes (`cocok.HARIAN`), the NULL-date key, EXPLAIN of ringkasan's and daftar's WHERE uses the new indexes; rolled back
bench --site bpt.localhost execute bpt.replikasi.cocok._check_salinan  # on-prem reconciliation: repairs drift, reports extras, stops on a collapsed, malformed or restored-old cloud, budget, penuh's sweep, SPBE day partitions (NULL-date key, a lost row on another day, window refusals); rolled back
bench --site bpt.localhost execute bpt.replikasi.periksa._check # page validation on the copy: types, lengths, allowlist, child shape, HTML; rolled back
bench --site bpt.localhost execute bpt.replikasi.arsip._check   # the copy's archive: archive, brake (floor, setujui approval), restore, permanent delete, document save/delete refused; rolled back
bench --site bpt.localhost execute bpt.replikasi.log._check   # change log, write scanner, sequencer (part 2 commits, cleans up; refuses unless the site is tunggal with an empty Log Replikasi)
bench --site bpt.localhost execute bpt.replikasi.auth._check  # token auth refused except admins, and for everyone on the copy; OAuth provider off; a looped cookie+token refusal writes at most one audit line per minute, path cut to 200 (real HTTP; commits a throwaway user, cleans up)
bench --site cloud.localhost execute bpt.replikasi.sumber._check_gerbang  # layer 0 (before_request): a Guest `cmd` or a Desk `sid` riding a gate path (query, form, JSON, cookie), another path or method, a missing/wrong/broken secret, another mode: all refused; a gate call with its path's method passes on to layer 5; one audit line a minute, never the secret or a body (WSGI on a faked sumber; commits throwaway users and a session, cleans up; tunggal or sumber site, refused unless `*.localhost` other than bpt.localhost or the site's config holds `bpt_cek_gerbang: 1`; fails until `bench start` is restarted after hooks.py changed)
bench --site cloud.localhost execute bpt.perangkat_gerbang._check  # layer 0 of the device host perangkat.<domain>: the hook order and method table, a Guest `cmd` or a Desk `sid` riding `aktivasi` (query, form, JSON, multipart, cookie), other doors (`/?cmd=`, v2, trailing slash, a private file path), a missing/wrong/broken secret, another mode, a missing or forged certificate, one audit line a minute, no secret or body in the log (WSGI on a faked sumber; commits a throwaway Desk user and a session, cleans up; same site guard as `sumber._check_gerbang`, `sumber.cek_gerbang_boleh`; fails until `bench start` is restarted after hooks.py changed)
bench --site bpt.localhost execute bpt.perangkat._check    # Perangkat Lokasi: meta, fields, one System Manager read row, not replicated, role Gate SPBE, the save/delete fence (inserts one row, rolled back)
bench --site bpt.localhost execute bpt.perangkat._check_aktivasi  # Tambah PC and aktivasi: code, CSR rules, signed leaf, failure counters, gate order, audit log; rolled back, faked sumber, throwaway CA, needs seed_demo (like `bengkel._check`, a real sumber site only if it opted in, `cek_gerbang_boleh`)
bench --site bpt.localhost execute bpt.perangkat._check_umur  # a PC's life: `jaga`, lapor, perpanjang and its overlap, cabut, the alarm, lapor's `list_update` event (`kabar`), lapor's `tata` for a PC BPT (none for a PC SPBE), the update addendum (old body, `versi_app`, a result stored only for the row's `id`, `pemicu`, the answer's `pembaruan` with `jendela`, none for a PC BPT, 417s) and `unduh` (200, 206 on Range, the X-Accel answer, another version 409, no file 503, 10 an hour), the alarm's `pembaruan-gagal`; rolled back, faked sumber, throwaway CA, needs seed_demo (a real sumber site only if it opted in, `perangkat._boleh_cek`, `cek_gerbang_boleh`)
bench --site cloud.localhost execute bpt.rilis._check     # site PC releases on a faked sumber: the Ed25519 signature and manifest rules (test key; bad signature, unknown or placeholder key, cabang other than dev, product, format), tarik with GitHub faked (refusals recorded, non-ascending, same manifest), the bundle job's size and SHA-256, status moves, the effective target (Uji and Ditarik never offered), atur (no downgrade), sekarang, bawaan's Terapkan ke semua, jeda, the window (crossing midnight, under 30 min, over 23 h refused), the three DocTypes' fences, operator/Guest/tunggal/salinan refusals, the call limit, the audit log; rolled back (writes and removes test bundle files under private/rilis/); same site guard as `perangkat._check_umur`
bench --site bpt.localhost execute bpt.perangkat._check_massal  # `_uji_massal`'s core (bulk PCs for the load test, bench only): 2 BPT + 2 SPBE PCs into a temp folder, modes 0700/0600, leaf sidik = row, token = account, `jaga` passes, argument refusals, throttle_user_limit put back; rolled back, faked sumber, throwaway CA, needs seed_demo
bench --site bpt.localhost execute bpt.replikasi.sumber._check  # replication endpoint guard, layers 0/4b/5, audit log, tarik pages (closed over the records their rows link to, `_lengkapi`, and cut to `BATAS_HALAMAN` records), cursor ahead of the source, with another row's fingerprint (tanda) or below the purge line → 417, ringkasan/daftar/ambil, the alokasi and spk pushes (WSGI; commits throwaway users and two Alokasi rows' figures, puts them back; refuses unless the site is tunggal with an empty Log Replikasi)
bench --site bpt.localhost execute bpt.replikasi.akun._check  # accounts per mode: Pertamina roles refused on the cloud (when their `login` switch is off, or a copy is connected), owner roles on the copy, 2FA on the copy (Administrator included), the cloud's OTP per role (`perlu_otp`: Administrator and System Manager always, the seven Setelan Akses roles by `otp`, side doors and a GET sign-in refused, an unmarked session ended once its user needs the OTP, a password-only manager refused an OTP account's reset, the sign-in lockout per typed name answering a real and an unknown name alike); part 1 rolled back, part 2 real sign-ins, resets and tokens (commits throwaway users, briefly switches 2FA on as a copy and restores it; tunggal site with an empty Log Replikasi only)
bench --site bpt.localhost execute bpt.replikasi.akun._check_admin  # Admin Pertamina's methods in a faked copy: refusals (Administrator, System Manager, replication user, owner by SQL, other roles, self-deactivation), the temporary-password marker and its gate, 24 h expiry, password change, 2FA reset, audit log without passwords; rolled back, needs migrate and seed_demo
bench --site bpt.localhost execute bpt.replikasi.akun_pemilik._check  # the owner's Pengguna screen on a faked cloud: scope, refusals, a Pemilik SPBE and an owner of two PTs (per-side switch), limits, temporary password, 2FA reset (refused to a password-only owner for an operator whose `otp` is on), audit log; part 2 real requests (commits a throwaway owner, cleans up; tunggal site with an empty Log Replikasi only)
bench --site bpt.localhost execute bpt.replikasi.kunci._check  # the copy's fence: writes, File attach, boot flags, Asisten, seed, stock, sign-up, `api.status_salinan` in a faked salinan; rolled back
bench --site bpt.localhost execute bpt.akun_pc._check      # PC BPT accounts: siapkan_pc_bpt's refusals (mode, BPT, name, length), e-mail shape, create then rotate; rolled back, needs seed_demo
bench --site bpt.localhost execute bpt.retest._check       # the retest core: periksa_retest, _simpan (idempotent `sudah`), the daily cap (`bpt_retest_batas_harian`, a broken one fails closed), the cap's EXPLAIN; rolled back, needs seed_demo
bench --site bpt.localhost execute bpt.retest._check_kirim # the PC BPT's retest door `retest.kirim` (kontrak-retest-v1): `proses` with a throwaway PC BPT at SMD (asal, alasan_manual at Otomatis stations, foto, kamera_* with the PC's own kamera_cocok kept, UUIDv7 keys, insert-only `sudah`, `tabung-bpt-lain`, `id_mesin-ganda`, `tunda`, the cap), then `kirim` refused in tunggal and on a faked sumber (envelope, 503 sibuk, config, 429, sidik, not a PC); rolled back, needs seed_demo
bench --site bpt.localhost execute bpt.retest_demo._check  # Retest Demo: refusals (mode, BPT, rate), one run of per_menit retests, Durasi (choices, Custom 10-720 min), Semua BPT contoh (`SEMUA_MENIT` 204 a run, round robin over every sample BPT: after two runs their counts are within 1, a non-sample BPT skipped, all at the cap switches off), the site's daily cap (a broken one switches it off), a BPT no longer sample data switches it off, auto-off when expired, off stores nothing; rolled back, needs seed_demo
bench --site bpt.localhost execute bpt.kamera._check       # the weighing station's camera (demo path; station 12 on the default layout): a retest with camera fields and a private photo, a resend `sudah`, Retest Demo's borrowed photo (`contoh_foto`/`pinjam_foto`: same file, own File row), refusals, the sample photos pass the photo check, twin_snapshot's `kamera`, the File list scope (another BPT's operator lists nothing, Guest doesn't raise); also the PC BPT's photo door `kamera.unggah` (`_uji_unggah` on a faked sumber: WebP lossless stored as sent, SHA-256 against `foto_sidik`, `sudah`, `retest-tidak-ada`, `foto-*`, the daily photo budget, a 16383 x 16383 header refused undecoded; its files removed from disk); rolled back (needs seed_demo, and `bench start` restarted after a hooks.py change)
bench --site bpt.localhost execute bpt.kamera.isi_contoh   # stores the twelve sample camera reads (7 OK, 5 NG, every NG unreadable: no NRP, no date; the PC AI replay, Abel 2026-12-10) and their panoramas (`bpt/kamera_contoh/`) at PT BUDI GAS UTAMA, as if a camera had sent them; bench only, mode tunggal; commits, the twelve sample rows stay, a rerun answers `sudah` (`diperbarui` where a stored sample holds an older read text, e.g. v0.0.69's undashed NRP); since v0.0.73 every retest still showing an older sample photo (`contoh-1..5`, borrowed copies included) borrows a current one and the old JPEGs leave the disk after the commit (`_buang_contoh_lama`, committed every 500 retests, last entry `{foto_lama, retest_diganti}`); needs seed_demo
bench --site bpt.localhost execute bpt.baca_manual._check # the camera's second reader: doubt rule, hold, Claude accept/refuse, Telegram fallback, webhook refusals, first answer wins, specific format errors, one Jawab prompt per row, reminders (one at a time, the old one deleted, an answer landing mid-send leaves none), BATAS from the send, a late answer (reply or Jawab) fixes the record, panorama token, spot checks, recap, the Setelan Kamera form (form, then site config, then default; bounds; no secret), the model Select, `_biaya`/`HARGA`, an OpenRouter call faked (its key and cost, never Claude's key), `aktif` vs `terpasang`, the twelve sample reads (7 OK, 5 NG, every NG reads nothing, every NG doubtful, NRP 3-3-6 or empty, PROD `PROD MM-YYYY` or empty), Simulasi salah baca (held, refused with the reader off and outside tunggal, its per-user cap, its read never a real one nor lent), `status`/`tes_kirim`/`pasang`/`simulasi` and the form's frappe.client get/get_single_value/set_value refused to Guest, owners, operators, Pertamina, MOR and a PC account (Claude and Telegram faked, no network); rolled back, needs migrate and seed_demo. Setup and bench helpers (pasang_webhook, uji_grup, dengar, uji_ragu): `.claude/rules/kamera.md`
bench --site bpt.localhost execute bpt.spbe_demo._check   # SPBE Demo: a bad code refused, the code upper-cased, the first minute fills the history, then 2-3 demo trucks inside, documents/overrides present, no crews or transactions, every visit with its driver's name, auto-off when expired, Lokasi SPBE: a BPT site refused, an SPBE site's own linked gate row filled; rolled back, needs seed_demo
bench --site bpt.localhost execute bpt.spbe._check         # SPBE door's tables against the contract's section 4 and the DocTypes (seq Long Int, spbe indexed), kirim POST only; no writes
bench --site bpt.localhost execute bpt.spbe._check_kirim   # spbe.kirim: newest (updated_at, seq) wins, except a Dokumen SPBE status is never lowered (OPEN < CANCELLED < IN_USE < CONSUMED; a higher one moves only the status, `_uji_dokumen_status`), retired jenis (transaksi, bongkar, qc: `sudah`, nothing stored, even with odd data), `driver_name` (text rules, 100 characters), another SPBE's id, value codes, seq 2^53 - 1 stored exactly, waktu-depan/tunda (tunda also over a later permanent code), the daily cap, refused in tunggal, sibuk, envelope, Dokumen SPBE origin, maker and reason, number clashes (`tandai_bentrok`; a mark goes away once its other row is cancelled), the four optional fields' refusals (`source-cloud` for a new CLOUD row, `sudah` for one the cloud hard-deleted, `source-rentang`/`source-tipe`); `tarik_dokumen` (a fresh row sent at once with the cursor stopped before it until SETTLE, the (modified, name) cursor, history rows, a GATE row without a reason sent with "Data sebelum SPA/LO cloud") and `cek_dokumen`, each door's call limit and the daily caps of `cari` and `daftar_tag`; `_uji_sop` (the visit's SOP fields and OWNER, a BAST's GR booked once and moved on a fixed kg, `ketidaksesuaian` and `palang`, `_gi`'s kg and `sudah`, its refusals including another SPBE's visit, a MOR-made master answered `sudah`, a gate-made one getting its SPBE's MOR); `_uji_awak` (a crew stored with its name, newest wins, `license_no` and face keys `field-asing`, its company: unknown, another MOR's, or another gate's while its `daftar_tablet` is off and the company was never shared (`dibagi_mor`) is `perusahaan-tidak-ada`, an edit keeping its stored company not judged again, a MOR-made crew `sudah`, another SPBE's crew id `id-spbe-lain`); rolled back
bench --site bpt.localhost execute bpt.dokumen_spbe._check  # SPA/LO from the cloud: only the SPBE's MOR (and System Manager) writes, Pertamina pusat, the owner and the SPBE User refused even with a stored switch (`akses.TANPA_CAKUPAN`, Abel 2026-12-16); System Manager creates (uuid7 name, Cloud, OPEN), a duplicate number at another SPBE refused naming the first, mor3 and a foreign owner refused, validation, a gate row or a second cancel refused, the SPBE User lists but cannot write, `daftar` carries no raw ids, Setelan Akses off refuses; `ubah` with a reason (`alasan_jelas`) writes a Riwayat Dokumen SPBE row (labels, uuid7), the in-use, consumed and cancelled refusals, and a gate item's `edited_*` adds a Gate history row once (also when it loses the race); `_uji_simulasi` (Simulasi mySAP: `SIMULASI_SPBE` shipped as UJBS, `bisa_simulasi` per role, counts 0-10 and bad shapes, MOR scope, an SPA needs a master vehicle, stored origin and maker, the gate item sent as CLOUD, cancel, refused on the copy, the per-user hourly cap); rolled back, needs seed_demo
bench --site bpt.localhost execute bpt.dokumen_spbe._check_paralel  # the stale-snapshot race: a second connection commits a live row with the same number after this one's read view opened; `buat` must refuse and `spbe.tandai_bentrok` must still flag the clash; commits a throwaway row through the second connection and deletes it; tunggal site with an empty Log Replikasi only
bench --site bpt.localhost execute bpt.master_spbe._check  # Master SPBE: the page methods per role (mor3 writes its MOR only, Pertamina, CNR's owner and operator read, a hand-made Pertamina + MOR mix, System Manager), the copy and the `dokumen_spbe` switch refused, then the PC's `tarik`, `cari` and `daftar_tag` with a faked `jaga` (EPC-only tags too; another SPBE's gate-made truck's tag neither pulled nor found; `_uji_berbagi`: `setelan`, another MOR 3 gate's rows shared by `tarik`, `cari` and `daftar_tag` while its `daftar_tablet` is on (`segarkan` passes an old cursor) and, once shared (`dibagi_mor`), after it goes off too (a later LOST tag, BLOCKED truck), while a row made after switching off stays its own; a MOR 1 gate's never); rolled back, row counts unchanged, needs seed_demo
bench --site cloud2.localhost execute bpt.cctv._check  # CCTV Gate: roles allowed and refused (owners and operators even with `cctv` forced on, and Setelan Akses refusing it), MOR scope, `cctv` off, modes, the relay path's shape (a code with "/" or a camera "../x" left out), token claims, JWKS, no token in the log, a broken key's error line once a minute, a non-string `bpt_cctv_url`, a MOR user with Pemilik SPBE or without a valid MOR, tunggal outside `*.localhost` refused, the per-user cap, `daftar`'s PC SPBE state (online, offline by MENIT_BASI, Menunggu aktivasi, Dicabut and no PC as tidak-ada, the newest report); dev `*.localhost` sites only, no seed, rolled back
bench --site cloud2.localhost execute bpt.cctv._check_halaman  # page cctv-gate: Setelan Akses (page, methods), Pertamina's SPBE sidebar and boot (`bpt_cctv`), an SPBE operator never offered it, open in sumber and tunggal only; rolled back. `_uji_akun`/`_uji_hapus` (tools/cctv_desk.mjs's accounts and UJBS) COMMIT
bench --site bpt.localhost execute bpt.spbe._check_data    # Data Kendaraan's spbe.data per role: Pertamina every SPBE, mor3 MOR 3 only (another MOR's SPBE: empty lists), an owner refused, `&` returned as stored, rows with deleted_at left out; rolled back
bench --site bpt.localhost execute bpt.spbe._check_foto    # the gate CCTV photo door `spbe.unggah_foto` on a faked cloud (two throwaway SPBEs, a Gate SPBE account and PC row): ok then `sudah`, the stored bytes the sent ones, every refusal code, the daily budget, a PC BPT, Administrator and tunggal refused; rolled back, files and Redis keys removed, needs seed_demo
bench --site bpt.localhost execute bpt.spbe._check_foto_lihat  # who sees a gate photo (a throwaway File on a UJBS visit): Administrator, Pertamina and mor3 in `spbe.data`, the File list and the download; CNR's operator, SMD's owner, a UJBS SPBE User and Pemilik SPBE, a MOR 1 user and mor3 with `cctv` off get none, plus the side doors (zip_files, email.make, docinfo); rolled back, file removed, needs seed_demo and `bench start` restarted after hooks.py changed
bench --site bpt.localhost execute bpt.spbe_live._check    # SPBE Live's real data: METODE_FITUR and the cron registered, who may simulate (Administrator, mor3; not Pertamina, Guest, another SPBE, the copy), the feed's shape (no photo or vehicle id), one simulated visit with its photo, the gate lock, flow alternation, 5 open at most, the hourly cap, tutup_simulasi, hapus_simulasi (Deleted Document kept, sample files stay); rolled back, needs migrate and seed_demo
bench --site bpt.localhost execute bpt.bersihkan_spbe._check  # /bersihkan-spbe's cloud half (`rencana` dry-run counts, `jalankan` with `yakin` repeating the code, bench only): a throwaway SPBE's documents and their history, visits, transactions, overrides, nonconformities, barrier events and stock book go through the document API (Deleted Document rows kept), another SPBE's rows, the SPBE row, vehicles and RFID tags stay; wrong `yakin`, unknown code and salinan refused; rolled back
bench --site bpt.localhost execute bpt.spbe_laporan._check  # Laporan SPBE's sample scale recap: the same figures on every call, another day differs, sums add up, the twin's scale ranges, Sundays lighter, reversed dates swapped, a long range cut, one row per day and SPBE, per role (CNR's operator and SMD's owner CNR only, mor3 MOR 3, a BPT-only owner refused), SPBE Live's `situs` (the same SPBEs, `nonaktif` as stored); no writes
bench --site bpt.localhost execute bpt.spbe.isi_uji --kwargs "{'kode': 'SPBE-UJI1', 'mor': 'MOR 1'}"  # sample SPBE visits in tunggal for node tools/kendaraan_desk.mjs ('perbarui': 1 completes the newest); dev *.localhost sites only; commits, rows stay
bench --site bpt.localhost execute bpt.spbe.isi_demo --kwargs "{'kode': 'SPBE-UJI3', 'mor': 'MOR 3'}"  # full demo SPBE data (five of the eight jenis the cloud keeps: companies, vehicles, documents, visits with a driver's name, overrides); 'aksi': 'masuk' / 'keluar' for one truck in / out; same guards as isi_uji
bench --site bpt.localhost execute bpt.bengkel._check      # the Bengkel page's methods on a faked cloud: guards, SPBE Baru (`buat_spbe`, an owner by jenis, `akun_lama`, an SPBE's Nonaktif and its PC SPBE), `tambah_lokasi` both ways (`_cek_dua_lokasi`: one PT with a BPT and an SPBE, one owner per PT), a registered or typed PT (case/space fold), a half-made bengkel rolled back, one owner (typed password, double click), reset, PCs (Tambah PC row Menunggu aktivasi, no code or hash in `daftar`, an activated PC, a hand-disabled PC stays off, Daftar dari tablet (`atur_daftar_tablet`: bad values and SPBEs refused, a plain save cannot set it, switching on re-stamps the gate's masters)), package, Nonaktif and its back doors (no commit mid-way, only what it switched off comes back, sign-in refused), no secret in a log; rolled back, needs seed_demo (a real sumber site only if it opted in, `perangkat._boleh_cek`, `cek_gerbang_boleh`)
bench --site bpt.localhost execute bpt.bengkel._check_paralel  # two tabs: a second owner or e-mail is refused with the "exists" text, never a duplicate; two tabs adding the same kind of site to one PT (`tambah_lokasi`): one wins; Nonaktifkan disables owner, operator and a PC account (one with a `bpt_mesin_bpt`) and finds accounts another tab committed, the owner's screen sees a deactivation committed meanwhile (a second DB connection commits throwaway users, cleans up; tunggal site with an empty Log Replikasi only)
bench --site cloud.localhost execute bpt.pasang._check  # first-time server setup: mode guard, then the part for the site's own mode (sumber or salinan; tunggal refused, so never bpt.localhost); rolled back
make setup-cloud SITE=<site> DEV_EMAIL=<email> [PEMILIK=<csv>] [SANDI_KE=<file>]  # also setup-onprem (+ ADMIN_EMAIL); from a terminal a bare make setup-* asks for what is missing; `make help`; variables in tools/pasang_server.sh's header
bench --site bpt.localhost execute bpt.alokasi._check_otomasi  # every sample BPT has an automation level, api.peta sends it per site and registered BPT, otomasi_contoh keeps a hand-set level, System Manager only writes it (Pertamina and mor3 saves leave it as it was); rolled back, needs seed_demo
bench --site bpt.localhost execute bpt.utils._check        # no HTML in station/BPT names, Plant Floor.bpt_kode or a SPBE's kode, name and city, including stored ones (nama_tidak_aman); rolled back
bench --site bpt.localhost execute bpt.pengguna._check     # commits blocked (frappe.db.commit is a no-op inside it): the User form (tunggal and cloud): each role through the save path (role, scope, password set, bpt_sandi not stored, a mistyped confirmation refused, System Manager saves unmarked, patch tanda_pemilik_salah replayed, MOR, a missing or foreign BPT refused; the copy: a password refused, the fields change nothing; the cloud, `_cek_cloud`: Pertamina (while its Setelan Akses `login` is on) and an operator made with a temporary password and its marker, owners, a weak password, Administrator's and a PC or Admin Pertamina account's password refused); an operator role on a site of the other kind refused (`TOLAK_LOKASI`); then the User list's `daftar` (refused to everyone but System Manager, a wrongly cased name answered); rolled back, needs seed_demo
bench --site bpt.localhost execute bpt.uji_model._check  # Uji Model: roles and modes, every model priced in PERKIRAAN and its tag, the uploads' checks (no image, more than 10, not an image, TIFF/GIF, over 40 MP or 20000 x 4000 px, the bad photo named, unknown or too many models), the hourly call cap per user, a crafted `hasil` id, a model with no key answered at once, one job for two photos (threads, the ticked model and its own key) and its fixed failure texts, a killed or stopped job (`_job_mati`, job id `uji_model:<uid>`) answering its missing calls "Job berhenti…" at once, an expired image, stacking off, another user's test refused, no DB row written; models faked, no API call, cache keys only
bench --site bpt.localhost execute bpt.kunci_api._check  # Kunci API: atomic site_config write and removal, other keys untouched, lokal.sh's list covered, patterns, daftar shows only 4 characters, refusals (mode, role, unknown key such as bpt_mode, no or wrong password, 5 wrong passwords lock an hour) write nothing, a failing Redis, savepoint, rollback or write, or a 5xx refusal, under `akun._tertutup` answers the generic text with no typed value in `form_dict`, the frames from `_tertutup` inward or the error's cause, and rate_limit's refusal still passes; writes and removes a throwaway key in the real site_config.json (not a DB rollback)
bench --site bpt.localhost execute bpt.akses._check        # Setelan Akses: tables, baris/boleh (package, union, PC accounts), terapkan's projection, simpan's refusals and audit, patch akses_login_pertamina replayed, the gates (METODE_FITUR, list hooks, boot pangkas) as seed_demo's users, SPBE roles locked out of `stok` and `kirim` (`TANPA_CAKUPAN`); rolled back, needs migrate, seed_demo and bench start restarted after hooks.py changed
bench --site bpt.localhost execute bpt.beranda._check      # Desk home's card figures per role: Pertamina every SPBE, mor3 MOR 3's (SPBE Live's sites), a BPT operator only its BPT, an SPBE operator no BPT and its own SPBE, Guest refused, no new Error Log row; needs seed_demo; no writes
bench --site bpt.localhost execute bpt.versi._check        # the version on /login: __version__ is X.Y.Z, the hook is cached, the real page as Guest shows it; no writes
bench --site bpt.localhost execute bpt.tembolok._check     # Frappe redis_cache race patched: every wrapper has the fixed body, the cached hooks hold it, the race replayed (Frappe's own answers None, ours the stored value), a cached None computed again, `user=True` keeps its own key; Redis keys only
bench --site bpt.localhost execute bpt.ingatan._check      # the screens' Redis cache (bpt/ingatan.py): miss, hit, another key per scope, the stale value while another request computes, a wait for it, its death, a failing compute releasing the lock, a writing transaction bypassing the cache, versi, a broken Redis computing every time; Redis keys only
```

From this repo: `python3 -m bpt.rbs` self-checks the RBS rules (it needs Python 3.10+; macOS's own `python3` is 3.9,
so use `python3.14`).

## App map

- `bpt/hooks.py`:
  - `after_install` and `after_migrate` → `setup.ensure_setup`.
  - `before_request` and `before_job` → `utils.relax_snapshot_isolation`. MariaDB 11.6+ raises error 1020, which Frappe shows as "Deadlock Occurred".
  - `before_request` and `before_job` → `tembolok.pasang` first: patches Frappe's `redis_cache` race (None after the 1-hour TTL: 500s on the User form and PDFs, Abel 2026-11-04); detail in `bpt/tembolok.py`'s docstring.
  - `before_request` → `replikasi.sumber.saring_gerbang` second, right after `tembolok.pasang`: layer 0 of the replication gate (P4 leak-hunt R1, 2026-11-06). A request that carries `X-BPT-Gerbang`, uses a gate path or runs a `sumber.METODE` method by any spelling must be mode sumber with the gate secret, exactly a gate path, no `cmd` or `sid` field, no session, and `blokir.panggilan()` equal to the path's method (`.claude/rules/replikasi.md`, Endpoint guard). Restart `bench start` after merging it.
  - `before_request` → `perangkat_gerbang.saring` third, right after `replikasi.sumber.saring_gerbang`: layer 0 of the device host `perangkat.<domain>` (integrasi-lokasi Phase 1). Same shape keyed on `X-BPT-Gerbang-Perangkat`: a request that carries it, uses one of its fourteen paths or runs a `perangkat_gerbang.METODE` method by any spelling must be mode tunggal or sumber with the gate secret (`bpt_perangkat_gerbang`), exactly a device path, no `cmd`, `sid` or session, the path's own method, and (all but `aktivasi`) a PEM-shaped `X-BPT-Sertifikat` (`.claude/rules/replikasi.md`, Device host layer 0). Restart `bench start` after merging it.
  - Workstation, Plant Floor and Workstation Type `validate`/`before_rename` → `utils.nama_aman` (no HTML in
    station/BPT names: BPT Live draws them into innerHTML; also `Plant Floor.bpt_kode`, `utils.TEKS_FIELD`); Plant Floor `validate` also → `peran.jaga_mor_spbe` and `before_rename` → `peran.jaga_gabung_spbe` (an SPBE site with a linked gate row keeps its MOR, stays an SPBE and is never merged, `bengkel.md`). Workstation and Plant Floor `doc_events` also publish `bpt_twin` (Plant Floor's `after_rename` and `on_trash` too, so a deleted BPT, or one renamed onto a freed name, inherits no cached figures, `bpt/ingatan.py`).
  - `override_whitelisted_methods` also holds `get_desktop_page` → `blokir.beranda` (the copy's Beranda without the shortcuts to shut stock and DOs), and Frappe's `reset_password`/`update_password` → `replikasi.akun.lupa_sandi`/`perbarui_sandi` (refused wherever 2FA is required, Frappe's own in tunggal), and `frappe.desk.form.load.getdoc`/`get_docinfo` → `spbe.form_muat`/`form_info` (a visit's gate photos cut from its docinfo for who may not see them, `.claude/rules/peran.md`, CCTV Gate).
  - `auth_hooks` → `replikasi.auth.saring_token`: token/bearer requests: admins only in tunggal; on the cloud only the replication user and PC accounts (PC BPT: `retest.kirim`, `kamera.unggah`, `lapor`, `perpanjang`, `unduh`; Gate SPBE: `spbe.kirim`, `spbe.tarik_dokumen`, `spbe.cek_dokumen`, `spbe.tarik_master`, `spbe.cari`, `spbe.daftar_tag`, `spbe.gi`, `spbe.unggah_foto`, `lapor`, `perpanjang`, `unduh`; `perangkat.METODE_PERAN`), always behind the device gate secret there;
    nobody on the copy (`.claude/rules/peran.md`, `.claude/rules/replikasi.md`).
  - `doc_events` `"*"` → `replikasi.kunci.tolak_tulis` (before_insert, before_validate, validate, on_update, on_trash, before_rename; mode salinan only: the copy's read-only fence); before_rename also → `replikasi.log.tolak_gabung` (no merge of a replicated record outside mode tunggal: the copy could never follow it).
  - `before_login` → `utils.relax_snapshot_isolation` (two sign-ins of one account at once failed with "Deadlock Occurred": Frappe signs in before `before_request`; load test 2026-11-19), `replikasi.akun.pasang_2fa` (Administrator's OTP and the first sign-in's QR on the copy and the cloud, before Frappe's login asks; `web_include_js` `bpt_login.bundle.js` draws the QR and puts /login's OTP step in Indonesian), `on_session_creation` → `replikasi.akun.cek_login`, `before_request` → `akun.tolak_sesi`, User `validate`/`on_update` → `akun.cek_user`, Has Role `before_insert`/`validate` → `akun.cek_peran_baru`: on the cloud no role whose Setelan Akses `login` is off, and with an on-prem copy connected (`bpt_replikasi_klien`) always Pertamina's three whatever the switch (`akun._tanpa_login`), no owner/operator role on the copy (`.claude/rules/replikasi.md`); also no owner or operator of a deactivated bengkel (`akun.bengkel_nonaktif`, `.claude/rules/bengkel.md`). The OTP gate (`cek_login`'s verified-OTP rule, `wajib_2fa`) holds in mode sumber too, issuer "PERTA PAS Cloud", but there per user since 2026-12-20 (`akun.perlu_otp`): Administrator and System Manager always, the seven Setelan Akses roles only where their `otp` switch is on (off by default; a password-only sign-in still needs the /api/method/login POST, every side door refused), and `tolak_sesi` ends a session without the OTP mark whose user needs the OTP now; the copy keeps it for everyone; `tolak_sesi` is also the temporary-password gate on both. On the cloud Administrator and System Manager tokens are refused (`auth.saring_token`; the replication user and PC accounts keep theirs).
  - Page `pengguna-pertamina` (icon Pengguna, role Admin Pertamina, modes salinan and sumber; on the cloud only while no copy is connected and its Setelan Akses `login` is on) → `akun.daftar`/`simpan_user`/`sandi_sementara`/`reset_2fa`/`ganti_sandi`; `akun.buat_admin` and `akun.reset_otp` (any account's lost phone on the cloud or the copy, Administrator's included: both need the OTP, Abel 2026-10-29; `reset_otp_admin` is its wrapper) are bench only. A first OTP sign-in on the copy shows the QR on /login (`akun._qr_login`, `web_include_js` `bpt_login.bundle.js`), never by e-mail.
  - Page `pengguna-bengkel` (icon Pengguna, roles Pemilik BPT and Pemilik SPBE, mode sumber only) → `akun_pemilik.daftar`/`simpan_user`/`sandi_sementara`/`reset_2fa`: an owner manages its own company's operators (BPT User or SPBE User, Paket Max) on the cloud, nothing else (`.claude/rules/replikasi.md`); its OTP column reads "Tidak wajib" for an account the cloud lets in by password (`otp_wajib`); an account it creates carries `User.bpt_dibuat_pemilik` (Link Company, permlevel 1, hidden), the owner-created marker that keeps it that company's operator for good.
  - Page `bengkel` (shown as "Lokasi": a PT list and a PT view `?pt=<Company>`, Abel 2026-12-18; sidebar Developer, role System Manager, mode sumber only) → `bpt/bengkel.py`: our team onboards a bengkel from Desk, never the server's terminal (`.claude/rules/bengkel.md`).
  - User Permission `validate` → `peran.jaga_izin` (an owner-created account gets no scope permission outside its company), `on_update` and `after_delete` → `peran.ubah` (a save that changes the row, or a removal, runs `sinkron`: the scope fails closed, `.claude/rules/peran.md`).
  - User `onload`/`before_validate`/`on_update` (last, after `peran.ubah`) → `pengguna.isi`/`sebelum`/`sesudah`, `doctype_js` `public/js/user.js`: the "Pengguna Baru" form (Abel 2026-11-09, mode tunggal; the cloud too since 2026-12-16). A System Manager picks one of Pertamina, Pertamina MOR, Pemilik BPT, BPT User, Pemilik SPBE, SPBE User, System Manager on the first tab (plus Perusahaan, the site for an operator, or MOR); the scope comes from `peran.atur`/`atur_mor`/`_tulis`; the roles checklist, Role Profiles and the whole Roles & Permissions tab are hidden, and a new account has no Pengaturan tab; `bpt_sandi` (it must equal its confirmation `bpt_sandi_ulang`, else "Konfirmasi kata sandi tidak sama.") goes to Frappe's `new_password`, never stored. Administrator's own password too, set only by Administrator; a password typed where it may not be set (another account's Administrator, Administrator's own on the cloud, the copy) is refused, never dropped (demo 2026-11-19: Administrator's was dropped while the save said "Disimpan"). `sebelum` acts only when the role, company, BPT or MOR changed in that save, and refuses PC BPT, Gate SPBE and Admin Pertamina accounts, and an operator role that does not match its site's kind (`TOLAK_LOKASI`: "Lokasi tidak cocok dengan peran: BPT User di BPT, SPBE User di SPBE."; a blank `bpt_jenis` counts as BPT). On the cloud (sumber, Abel 2026-12-16) the owner roles are refused (owners come from the Bengkel page; `user.js` hides them) and a typed password becomes a temporary one (`akun.beri_sandi_sementara` in `sesudah`: 24 h, changed at the first sign-in, which shows the OTP QR only for a role that needs the OTP (System Manager always, others by Setelan Akses `otp`); strength and PC, Admin Pertamina and replication accounts checked in `sebelum`). Nothing on the copy (`.claude/rules/peran.md`). In every mode a user without System Manager sees a short profile (`user.js` `ringkas`, Abel 2026-12-20): Detail Pengguna, Pengaturan with Change Password only, and Sesi; no Informasi Lainnya or connections tab, middle name or language field, desk/list/form/email/workspace/app settings, Reset Password or Reset OTP Secret, comments, timeline or side panel. Cosmetic only; test `node tools/profil_desk.mjs`.
  - The User list (`doctype_list_js` `public/js/user_list.js`, every mode, Abel 2026-12-09) adds the columns Peran BPT, Perusahaan / MOR and Paket (Max or Pro for an owner or operator; blank for Pertamina's own plan): `pengguna.daftar` (POST, System Manager only) reads them live from Has Role, the Company User Permissions and `bpt_mor` on each load; their fields `bpt_kolom_*` stay empty, so the columns neither filter nor sort. Peran BPT shows one coloured pill per role, an empty Perusahaan / MOR or Paket "-" (`bpt.warna`, `brand.md`, Abel 2026-12-14).
  - Plant Floor `doctype_js` `public/js/plant_floor.js` hides the Stasiun and Ringkasan Persediaan tabs from a user without Workstation or Item read (Pertamina, MOR, Pro): an empty board, and the stock tab's Item filter raised a permission dialog (demo 2026-12-09).
  - Setelan Akses (`bpt/akses.py`): every DocType in `hooks._AKSES` has `permission_query_conditions` and `has_permission` as lists, its scope hook first (Workstation's and Delivery Note's `peran.tersimpan`), then `bpt.akses.kondisi`/`bpt.akses.boleh_doc` (a feature that is off reads none; keep `_AKSES` in step with `akses._FITUR_DT`, `akses._check` asserts it).
  - `doc_events` `"*"` → `replikasi.log.catat_doc`, daily `replikasi.log.bersihkan`: the change log (mode sumber only).
  - cron `* * * * *` → `replikasi.salinan.putaran_terjadwal`: the on-prem puller (mode salinan only; a no-op elsewhere).
  - cron `* * * * *` → `retest_demo.jalan`: the Retest Demo switch (mode tunggal only, a no-op elsewhere or when off; `bpt/retest_demo.py`); it only enqueues the job `putar`, which does the work.
  - cron `* * * * *` → `spbe_demo.jalan`: the SPBE Demo switch (mode tunggal only, a no-op elsewhere or when off; `bpt/spbe_demo.py`): one `spbe.demo_langkah` a minute, well under a second.
  - cron `* * * * *` → `spbe_live.tutup_simulasi`: SPBE Live's simulated trucks leave about 180 s after they came in (tunggal and sumber; a no-op when none is open).
  - cron `* * * * *` → `baca_manual.tutup`, `0 * * * *` → `baca_manual.acak`, `0 7 * * *` → `baca_manual.rekap`: the camera's second reader (`tutup` enqueues the ~55 s job `jaga` on the default queue, which ends early when nothing is held: reminders every 10 s, NG at BATAS from the send, late answers still accepted; spot checks, the daily Telegram recap; no-ops unless its Telegram keys are set (`terpasang`; the Setelan Kamera form's Aktif tick also stops new holds, sends, `acak` and `rekap`, not the deadline ticks), never in salinan; `.claude/rules/kamera.md`).
  - cron `*/5 * * * *` → `perangkat.alarm`: the site PC alarm (mode sumber only, a no-op elsewhere; `.claude/rules/replikasi.md`, Site PCs).
  - `daily_long` `replikasi.cocok.malam`, `weekly_long` `replikasi.cocok.penuh`: the copy's reconciliation with the cloud (mode salinan only; needs a worker on the long queue).
  - Workstation and Delivery Note `has_permission` → `peran.tersimpan` first (a write judged on the stored record, a DO only beside a BPT role; leak hunt 2026-12-09); Delivery Note `before_validate` → `pengiriman.sebelum` (no return or amendment of another company's DO).
  - Delivery Note `doc_events` → `pengiriman`; `doctype_js` adds the DO button (with no TBG-3KG row it asks how many); `override_whitelisted_methods` `get_party_details` → `pengiriman.detail_pihak` and `validate_link_and_fetch` → `pengiriman.cek_tautan`: no BPT role reads Address, so each skips that check only behind `peran.saring`'s mark (`.claude/rules/peran.md`, ERPNEXT_DO); daily `stok.tutup_kemarin` (a no-op in mode salinan; only sample BPTs, never an SPBE, `stok.bpt_tutup()`: `bpt_data_contoh` 1).
  - Downtime Entry `permission_query_conditions`/`has_permission` → `peran.kondisi_downtime`/`boleh_downtime` (by its
    site, `bpt_plant_floor`; `.claude/rules/peran.md`); Customer → `peran.kondisi_pelanggan`/`boleh_pelanggan` (by
    `bpt_perusahaan`, samples shared; validate `pengiriman.cek_pelanggan`, Abel 2026-12-09).
  - Retest Tabung and Tabung LPG `permission_query_conditions` → `peran.kondisi_situs`: AND the user's own Plant Floor
    permissions on `plant_floor`/`bpt_terakhir`, so MariaDB uses the BPT index (load test 2026-11-19; `.claude/rules/peran.md`).
  - Alokasi Tabung `permission_query_conditions`/`has_permission` → `alokasi.kondisi`/`alokasi.boleh`, `validate`/`on_update` → `alokasi.cek_tulis` (cloud read-only, below), `on_update` also `spk.ikut_alokasi`; Company
    `on_update` → `peran.ubah` (the package).
  - Surat Perintah Kerja `permission_query_conditions`/`has_permission` → `spk.kondisi`/`spk.boleh`, `validate`/`on_update`/`on_trash` → `spk.cek_tulis`; File `permission_query_conditions` → `spk.kondisi_berkas`, File doc_events → `spk.jaga_berkas`, `kunci.BerkasKunci` → `kunci.jaga_url` (`.claude/rules/peran.md`, SPK scope).
  - The SPBE gate DocType "SPBE", its nine data DocTypes (`peran.SPBE_DATA`), Mutasi Stok SPBE (`SPBE_LAIN`), Tag RFID SPBE and Langkah Kunjungan: `permission_query_conditions` → `peran.kondisi_spbe`/`kondisi_data_spbe`/`kondisi_langkah`, `has_permission` → `peran.boleh_spbe` for all thirteen (scope by SPBE, the masters and tags by `mor`, `peran.MASTER_MOR`; an SPBE's owner and operator only its linked gate row's, `SPBE.plant_floor`; `.claude/rules/peran.md`).
  - File `permission_query_conditions` is a list, `["bpt.spk.kondisi_berkas", "bpt.kamera.kondisi_file", "bpt.cctv.kondisi_foto"]`, each ANDed with Frappe's own: `kamera.kondisi_file` (leak hunt 2026-11-15) lists a Retest Tabung attachment (the camera's `foto_kamera`) only for who reads that retest (`.claude/rules/peran.md`, Private Files); `cctv.kondisi_foto` a gate CCTV photo (a Kunjungan SPBE attachment) only under the CCTV Gate rule. File `has_permission` → `cctv.boleh_foto`, which `kunci.BerkasKunci.is_downloadable` also asks (Frappe's download skips the hooks).
  - `update_website_context` → `versi.di_login`: the app version (`v` + `bpt.__version__`, e.g. `v0.0.8`) under /login's
    card; Desk's user menus (the sidebar's, the Desktop avatar's) show `frappe.boot.versions.bpt` (`brand.bundle.js`,
    Abel 2026-11-04). `.github/workflows/image.yml` refuses a tag that is not `v` + `__version__`, so the release's PR
    bumps it (`deploy/droplet/README.md`, New version).
- `bpt/setup.py`:
  - `ensure_setup` (mode salinan: the default company only, sign-up off) first calls `replikasi.pastikan_mode` (an unknown `bpt_mode` stops migrate), then `akun.pastikan` (role Admin Pertamina, which manages Pertamina accounts through `akun.simpan_user` and friends; on a copy 2FA by OTP app for every user, ends old sessions), then `akses.pastikan` (Setelan Akses's defaults, once), then `cctv.pastikan` (the gate camera's signing key `bpt_cctv_kunci`, once; not on the copy), then `akun_pc.pastikan`, `retest.pastikan` (the daily cap's indexes) and `perangkat.pastikan` (roles PC BPT and Gate SPBE, `desk_access` 0), then `cocok.pastikan` (the date indexes of Kunjungan, Transaksi and Override SPBE for reconciliation), then `rilis.pastikan` (Setelan Rilis's default update window, once), then adds the custom
    fields (among them `User.bpt_dibuat_pemilik`, the owner-created marker, `User.bpt_nonaktif_bengkel`, what Nonaktifkan switched off, `bengkel.md`, and the User form's "Peran BPT" section: `bpt_peran`, `bpt_perusahaan`, `bpt_bpt`, `bpt_sandi`, `bpt_sandi_ulang`, `pengguna.py`; and the User list's hidden, always-empty columns `bpt_kolom_*`; `bpt_dibuat_pemilik` has `ignore_user_permissions` (Frappe filled it from the default company on a new form, patch `tanda_pemilik_salah`); User `quick_entry` 0 and `send_welcome_email` default 0 are Property Setters), the Workstation Types Otomatis/Manual (then `_isi_kunci`) and the role permissions: the owner and
    operator roles (BPT User, Pemilik BPT, and Pemilik SPBE and SPBE User, which it creates) read Plant Floor and Company
    (`akses.DASAR`; an SPBE role's Plant Floor through Setelan Akses's `spbe`), Paket Max reads the rest (`BACA`: stations,
    downtime, stock, DOs, plus report on the stock views; an SPBE role's stock and DOs are locked: `akses.TANPA_CAKUPAN`) and writes a station's `status` and its company's DOs (`TULIS`,
    `_tulis_max`; Packages below), Pertamina reads
    the BPT only (`akses.DASAR`; no station or downtime screens, Jesse 2026-10-22). Since Setelan Akses (2026-11-24) every
    grant to the seven `akses.ATUR` roles (DocPerms, Page, Report and Desktop Icon roles) is written by `akses.terapkan`,
    last in `ensure_setup` and on every Setelan Akses save; only Paket Max's grant stays here. `_siapkan_perusahaan` turns
    accounting off on every Company and sets up the gudang (`stok.ensure_masters`) only for a BPT's company and the
    default one (a copy: the default only); then `peran.sinkron`. Via `_ensure_brand` it also
    turns off three Frappe defaults: `allow_error_traceback`, `enable_telemetry` (no Sentry) and OAuth dynamic client registration (`.claude/rules/brand.md`), and copies System Settings' `time_zone` to the `time_zone` default a new User form takes (Abel 2026-12-09).
  - **Only BPT is used.** No buying, selling, accounting, taxes or HR. ERPNext stays installed (a DO still needs
    Customer, Company, Price List) but out of reach, for everyone including Administrator. How (desktop icons,
    sidebars, `bpt/blokir.py`'s three layers, the allow-lists, the escape hatch): `.claude/rules/blokir.md`. Every
    PDF and the Surat Jalan: `.claude/rules/cetak.md`.
    - Perpetual inventory is off, so stock posts no GL.
    - Everything BPT uses sits in the BPT sidebar (Produksi, Stasiun, Persediaan, Pengiriman) or in Laporan's and
      Alokasi's own sidebars; which ones a role gets: Packages. Frappe keeps the current
      sidebar while the target is in it; a direct URL to a stock doctype shows ERPNext's Stock sidebar.
      Manufacturing and Stock use the BPT sidebar's names and icons (`LABEL`, `IKON_MENU`; keep them in step with
      `workspace_sidebar/bpt.json`), and their tiles and sidebar headers read **Stasiun** and **Persediaan**
      (`setup.TERJEMAHAN`; Jesse 2026-10-29: a BPT manufactures nothing, the module holds its stations).
      Frappe's `set_sidebar_for_page` jumped to the first sidebar for Tree views (Gudang), so `brand.bundle.js` keeps
      the current one when it lists the route. Frappe's `set_workspace_sidebar` read `route[1]` of a one-part (Page) route and fell to the page's module, so Data Kendaraan from the Workspaces menu kept the BPT sidebar: `brand.bundle.js` takes a sidebar that lists the page (Abel 2026-11-16).
    - Downtime Entry `operator` (Employee) is optional and hidden. Operators are only counted
      (`bpt_jumlah_operator`, `bpt_operator_keliling`), never named.
  - `seed_demo` (refused in mode salinan) creates every site in `SITUS` through `pasang_situs` (shared with the Bengkel
    page), committing after each site (35 in one transaction passed Frappe's 200,000-writes guard and rolled back,
    2026-11-17; a failure midway keeps the sites done and a rerun continues); an SPBE gets its company, Plant Floor, stations (`STATIONS_SPBE`) and users only, no retests, stock, DOs,
    downtime or Alokasi. A BPT: company, Plant Floor with MOR and map coordinates, its stations by its layout
    (`setup.TATA` through `_tata(kode)`: 19 by default, 18 at SMD, 22 at CMG, 14 at UJB), each with its role key
    `bpt_kunci`, made only for a site with no stations, about 7 days of retests whose trails follow that layout,
    bulk-inserted, each BPT a share `bagian` of the daily volume, stock and DOs; then the demo users. About 8 % of the retests fail, spread over the four reasons (`tiruan.P_BOCOR`/`P_KEMBANG`/`P_TIPIS`/`P_RINGAN`, shared with Retest Demo; Abel 2026-12-09: all green looked fake), and the DOs go to eight sample customers (`setup.PELANGGAN`, `pelanggan_do`: fixed per BPT and day; patch `do_pelanggan_beragam` spread an older seed's). Each retest gets
    `gas_dibuang` (`gas_contoh`, fixed per name: ~10 % empty, else 0.02–0.8 kg; the gas evacuation station's trail row
    says how much: 3 by default and at CMG, 1 at SMD). `setup.isi_proses_contoh()` filled the process figures of
    records seeded before 2026-10-22 (only empty values; it matches the old 14 station names); every change is guarded
    by an empty value or an empty job class, so a rerun changes nothing. It writes with
    `bulk_update`/`db.delete`/`db.set_value`, so it logs the retests it rewrites for replication itself
    (`log.catat_banyak`). Only SMD's records are that old, until its reseed (Status 0): their paint thickness doesn't
    match the trail's Tebal Cat row, they have no Tebal Plat afkir, and their closed days issued more blast sand than
    their Sandblast rows.
    No sample value may hold `<` or `>`: the on-prem copy refuses them and stops pulling (`_check_seed` asserts it;
    the Tebal Plat station's afkir text is `TEBAL_AFKIR`, and `bpt/patches/jejak_tanpa_sudut.py` rewrote the old "< 1,905" rows).
    Patches (`bpt/patches.txt`) run on migrate; an SQL write to a replicated DocType in one needs a `log.TULIS_TERCATAT` entry. Patch `functional_test` (Abel 2026-12-10) renames the stations in `setup.NAMA_LAMA` to "Functional Test" by `rename_doc` (not on a copy: it follows the cloud), the trails keep the old text, so a station rename needs no reseed.
- **Packages (Jesse 2026-10-22, priced per BPT per month in the pricing doc):** `Company.bpt_paket`, Pro or Max (blank
  counts as Max; `ensure_setup` fills blanks with Max). Set by Administrator in the Company form (in mode tunggal from the Developer sidebar, "Perusahaan (Paket)": Company opens as a list, `bpt_paket` a column; `blokir.DEVELOPER_MODE` keeps the link in tunggal only, and the Developer sidebar is System Manager's alone, 2026-11-19), or on the cloud from the Bengkel page (`bengkel.md`); saving it re-scopes the
  company's users (doc_events → `peran.ubah`; restart `bench start` after editing hooks.py or the change waits for the
  next migrate). `peran.atur` gives an owner or operator the role **Paket Max** (`peran.MAX`) if any of its companies
  isn't Pro (one tier per owner, Jesse 2026-10-30), else takes it away, as `sinkron` does when the owner or operator
  role goes. Everything Max-only hangs on that role, so Frappe itself hides it everywhere (sidebar items,
  Beranda shortcuts, desktop icons, search, routes "not found"):
  - **Pro:** the Laporan and Alokasi icons (Laporan's sidebar: Dasbor Proses, the two reports, then Data: Retest Tabung, Tabung
    LPG). No BPT icon (roles Max and Pertamina) or Beranda (Max only); `peran.boot` drops the BPT, Manufacturing and
    Stock sidebars (why: `peran.md`), and `brand.bundle.js` falls back to BPT's, then Laporan's, then SPBE's sidebar.
    A Pro SPBE owner or operator has the SPBE icon with SPBE Live and Plant Floor (plus Laporan SPBE and Data Kendaraan
    by Setelan Akses); stations need Max; an SPBE role never gets stock or DOs.
  - **Max:** also, beside a BPT role (`peran.PERAN_BPT`), the BPT icon with BPT Live (page roles) and the Asisten's BPT topic
    (`asisten.topik`; an SPBE-only Max user gets no BPT Live, `peran.boot`, and the Asisten on its SPBE topic only), Manufacturing (stations, downtime, the Plant Floor form's station board: `peran.stasiun_lantai` gives none to
    anyone without Workstation read) and Stock (stock, DOs, customers; Tabung LPG `do_terakhir`).
    Max also writes (Abel 2026-12-09, `setup.TULIS`): its own stations' `status` (every other Workstation field is
    permlevel 1, read only for Max, `setup._kunci_stasiun`) and its own company's DOs (create, submit, cancel; no
    delete; no amend right, though Frappe doesn't check it on the server and `pengiriman.sebelum` only keeps an
    amendment inside the user's own company; a DO only beside a BPT role). Before that only Administrator and System
    Managers could record a breakdown or a shipment.
    Every write is judged on the stored record (`peran.tersimpan`), and renames, discard (a DO's only), document
    methods and child rows on their own are refused (`peran.saring`). The DO form's ERPNext calls pass only with Desk's
    own arguments, scoped to the user's company, warehouse, customer and address (`peran.ERPNEXT_DO`, `_cek_do`); Max selects Customer Group and
    Territory (`setup.PILIH`); an SPBE-only Max gets no DO. Detail: `.claude/rules/peran.md`. `peran._cek_tulis_max`.
    `api.twin_snapshot` sends a station's record name (the twin's "Buka workstation" link) only to who reads it.
  - **Pertamina** has one plan of its own (Jesse 2026-10-22, "Digital Twin" in the pricing doc): BPT Live, Laporan,
    Alokasi and the Asisten, whatever the owner's package. Its desktop is BPT, SPBE, Laporan, Laporan SPBE, Master SPBE (the Dokumen SPA LO tile), CCTV Gate, Alokasi and Data Kendaraan; SPBE's sidebar is SPBE Live, Dokumen SPA/LO, CCTV Gate (with Setelan Akses `cctv`) and the three Master SPBE items (Perusahaan Angkutan, Kendaraan, Awak) only and BPT's sidebar is
    BPT Live alone (`peran.boot` keeps only that link; no Beranda, workspace roles); the records are in Laporan's Data
    section.
  - Station and BPT setup (a station's name, number, site, type, `disabled`) stays our team's for both (on the cloud the Bengkel page, `bengkel.md`). A Pro BPT's stock closing still posts (unseen); it ships no
    DOs, so its cylinders stay Siap Kirim. `api.twin_snapshot` and `peta` sit behind Setelan Akses `bpt_live`
    (`peran.METODE_FITUR`, `akses.wajib`); `find` isn't gated: own data only, scoped (`peta`'s registered list is by role, below).
  - **Since 2026-11-24 the package and role rules above are the defaults** (`akses.BAWAAN`, `PERLU_MAX`) of the Developer > Sistem >
    Setelan Akses matrix: a System Manager switches a feature on or off per role (27 features, 7 roles). The data boundary,
    the Developer menu, Administrator, Administrator's and System Manager's OTP and the copy's OTP are never switches;
    `otp` (off by default) asks the OTP of a role's cloud sign-in (Abel 2026-12-20). Detail: `.claude/rules/peran.md`, Setelan Akses.
  - A Beranda shortcut the user may not open renders an empty block; the theme hides it (`.ce-block:has(…:empty)`).
- `bpt/peran.py`: who sees which site (Jesse 2026-10-20). A site is a Plant Floor with a code, BPT or SPBE: scope covers
  every site (`peran.LOKASI`), BPT screens only BPTs (`peran.BPT`); `atur` scopes the four `TERCAKUP` owner and operator
  roles, and BPT screens also need a BPT role (`PERAN_BPT`; Jesse 2026-10-30). Roles:
  - **Pertamina** reads every BPT (and an SPBE's Plant Floor, which no BPT screen shows): retests, cylinders, BPT Live,
    Asisten (one plan, above). No stock, DOs or customers, and no station or downtime screens or Stasiun (Manufacturing)
    icon (Jesse 2026-10-22: never used); BPT Live, Laporan's Status Stasiun and the Asisten read stations through the
    BPT (`asisten.md`).
  - **Pertamina MOR** reads the same for one of Pertamina's 8 regions (`MOR`): `User.bpt_mor` names the region,
    `Plant Floor.bpt_mor` each BPT's; `atur_mor` writes Plant Floor and Workstation permissions for every site of that MOR.
  - **Pemilik BPT** (owner) reads the BPT sites of its companies, like BPT User (Pemilik SPBE the SPBE sites; an owner holding both roles, both, leak hunt 2026-12-17): an owner may hold several companies (a BPT and an
    SPBE as two PTs, Jesse 2026-10-30), and `atur` writes the union (either owner role, `PEMILIK_SEMUA`).
  - **BPT User** (operator) reads one site.
  - **Pemilik SPBE** and **SPBE User** (`PERAN_SPBE`, Jesse 2026-10-30): the same for an SPBE, on SPBE's sidebar
    (Company by `akses.DASAR`, Plant Floor by Setelan Akses's `spbe`, Max adds `BACA` and `TULIS`: its stations' status; a DO only beside a BPT role, `peran.tersimpan`; an SPBE role never gets stock, DOs, customers or a gudang: `akses._SPBE` has no `stok`/`kirim`, `akses.TANPA_CAKUPAN` refuses a stored "on" row, and it holds no Warehouse permission, since in a PT that also runs a BPT it would read the Company-wide stock). No Retest Tabung, Tabung LPG, Laporan, Alokasi, Dasbor or BPT Live; the Asisten on its SPBE topic only (2026-12-09, `asisten.topik`). Cloud
    roles like a BPT's owner and operator (`akun.PERAN_CLOUD`).
  - **Admin Pertamina**: the copy, and the cloud while no copy is connected and its Setelan Akses `login` is on (2026-11-24); also holds Pertamina (reads like Pertamina), manages Pertamina's accounts (Pertamina, Pertamina MOR, Admin Pertamina) on the Pengguna screen (`replikasi/akun.py`, `.claude/rules/replikasi.md`).
  - **Paket Max**, beside any `TERCAKUP` role, adds the Max package (above). Only `atur` gives it, and only with a site.
    An owner, operator or Max holder without both a Company and a Plant Floor permission is refused (fail closed).
  - How the scope works (User Permissions, the union, `sinkron`, fail closed) and every hardening from the leak hunts:
    `.claude/rules/peran.md`. Read it before changing a whitelisted method, an override, a report, a print or a
    permission.
  - Demo users, who sign in on /login with username or email and one shared password, only on a site that opts in:
    `bench --site <site> set-config bpt_demo_sandi <password>` (the developer, on a dev site; never in the code, never on
    the droplet, whose logins are `deploy/droplet/akun_demo.py`'s, random or chosen with `atur-sandi.sh`). `setup._login_demo` then sets it on every
    migrate where a user has none (a changed password stays; on bpt.localhost the six still hold the old committed value
    until `bench set-password`): `pertamina` (`pertamina@contoh.test`), `mor3` (`mor3@contoh.test`, MOR 3), `pemilik.smd`,
    `operator.smd` (`…@sumedang.test`), `operator.cnr` (`operator@chunur.test`, the sample SPBE Chunur's), `pemilik.mbd`,
    `operator.mbd` (`…@mebidangro.test`). `pemilik.smd` also holds Pemilik SPBE and owns PT Chunur
    (`_login_demo` keeps an owner's first name). Without a password:
    `tools/masuk.sh <email>` (`bench browse --user` needs developer_mode).
  - One BPT per company, plus at most one SPBE (`bengkel.tambah_lokasi`, 2026-12-17); `stok.tutup_hari`'s closed-day check and the gudang are per company and belong to the BPT (`stok.ensure_masters` gives an SPBE site of the same company none).
- `bpt/rbs.py`: weight rules ported from `~/Desktop/gtm-os/lib/lpg/retest.py` (target 5,000 g; 50 g plates, at most 4;
  pass at 4,950–5,050 g, though the code checks only the lower bound), everything else from the standard: leak 8 kg/cm², valve 12, uji tekan 18,6 kg/cm² for 30 s
  with ≤ 10 % expansion, plate ≥ 1,905 mm, paint ≥ 40 µm, torque 11 Nm, stamp +5 years. Afkir at the first failed
  check in §7 order: Bocor, Pengembangan, Tebal Plat, Berat (stations 4, 8, 10, 12 on the default layout). Job class
  R1–R4 (`TANPA`: R1 isn't blasted, R2 skips uji tekan and stamping; R4 only at a BPT with an annealing station, CMG,
  where only R4 passes it: `setup._buat_retest`). `TANPA` and
  `LANGKAH_AFKIR` (where each afkir stops the trail) name stations by role key, not number, because each BPT numbers
  its own layout (Jesse 2026-10-29). SMD weighs before it checks the plate, so the seed never makes a cylinder that
  fails both.
- **Laporan** (desktop icon `desktop_icon/laporan.json`, sidebar `workspace_sidebar/laporan.json`, in blokir's
  `SIDEBAR_TETAP`; owners and operators on both packages, and Pertamina): BPT Live's panels as
  reports, plainer and not live (Jesse 2026-10-22). Two Script Reports in `bpt/bpt/report/`, every query limited to
  `api.bpt_terlihat()` (Frappe's row filter skips the chart and the summary), so they cover BPTs with records, not the
  map copies; their and Dasbor's `plant_floor` link search offers BPTs only (an SPBE typed in: the empty state). Excel
  needs export on Retest Tabung (all four read roles; `export_query` checks it). Then Data: Retest Tabung, Tabung LPG.
  The twin's moving cylinders, queues and trucks are simulated, so no report shows them.
  - **Dasbor Proses** (Page `dasbor-proses`, first in the sidebar, so the icon opens it; `bpt/dasbor.py`,
    `public/js/dasbor.bundle.js`; Jesse 2026-10-22): the processes in charts, from Retest Tabung's own fields (never Jejak
    step numbers): Ringkasan (lolos/afkir per day, afkir by reason), Rekonsiliasi (Abel 2026-12-08, the PETRAS pilot
    proposal's pages 12-13: cylinders in against the evakuasi and uji tekan machines' cycles, four cards first in the
    row, a cumulative per-hour line of the last day and the gap per day per machine; the app has no machine counter, so
    the cycles are DATA CONTOH: retests plus a gap fixed per BPT, day and machine (`dasbor.selisih`), on sample BPTs
    only, `bpt_data_contoh`; a real BPT gets no cards or charts), Evakuasi gas (`gas_dibuang` per day, per BPT and
    its spread), Leak test (bocor per day, rate per BPT), Sandblast (blasted / R1 skipped / afkir before it, per day and
    per BPT; SMD weighs before it blasts, so its Berat afkirs, ~4 % since v0.0.78, count as blasted here and in `peran._cek_dasbor`,
    a `ponytail:` in `dasbor.py`), Pengecatan (thickness spread against `rbs.CAT_MIN`, average per BPT with a 40 µm
    marker), plus cards.
    Every chart is one function in `dasbor.GRAFIK` returning `{bagian, judul, keterangan, …frappe-charts options}`; add a
    chart by adding a function, nothing in the bundle (an axis chart only: the bundle draws each at zero and grows it
    when its card scrolls into view, Abel 2026-12-09; a pie needs a bundle change). Per-BPT charts return None with fewer than 2 BPTs; a range with no
    retests shows "Tidak ada retest pada rentang tanggal ini." (`data`'s `ada`; three charts have fixed labels). Filters Dari,
    Sampai, BPT; `dasbor.lingkup` (shared with Rekap Harian): `api.bpt_terlihat`, and by default `hari_terakhir()`, the
    7 days ending on the latest day with retests (the sample data ends on its seed day). Day axes use `xIsSeries` and
    every chart `seriesLabelSpaceRatio: 1` (frappe-charts cut "Pengembangan"). `peran._cek_dasbor` checks each role's
    figures against SQL over its own BPTs. A new `*.bundle.js` needs `bench build --app bpt`: the running watcher only
    rebuilds the bundles it started with.
  - **Rekap Harian** (`from_date`/`to_date`, the last 7 days with retests, set in its JS `onload` unless a link or
    Asisten gave dates; `plant_floor`): per day and BPT, `api._hari`'s counts
    (tabung, functional test, lolos, afkir by reason, the PAS lanes OK/T1–T4, rate); the summary cards are the twin's
    KPI row with its Operator count; chart Lolos/Afkir per day. Column Status: "Nonaktif" (`bengkel.md`).
  - **Status Stasiun** (`plant_floor`): the twin's station table, from `api.snapshot` itself (stations, status
    in the twin's words, `berhenti_sejak`, cylinders per station that day from `per_station`).
  - A query-report route not in `boot.user.all_reports` is "not found", which goes back to the Desk home (`blokir.bundle.js` `laporanAsing`):
    Frappe's get_script answered 403 with a blank page.
  - Frappe turns a script report into a queued prepared report after one run over 15 s (`disable_prepared_report`
    doesn't stop it; Status Stasiun on the local Docker stack, 2026-11-19): `ensure_setup` resets bpt's reports on
    every migrate, and `blokir._check` fails on one still queued.
- **Alokasi** (`bpt/alokasi.py`, DocType Alokasi Tabung; desktop icon and sidebar `alokasi.json`, in `SIDEBAR_TETAP`;
  Jesse 2026-10-22): Pertamina's daily tabung allocation per BPT and whether it has annealing. One row per BPT in the
  network (`sinkron()`, every migrate, creates only what is missing): every BPT Plant Floor (`peran.BPT`; linked, an SPBE gets none) and
  every BPT on Pertamina's registered list (`bpt/terdaftar.json`, the one source), 106. Named by the BPT
  (`autoname field:bpt`), opens as the Report grid, edited in place: ID (the BPT; Frappe's, not removable, so `bpt` is
  neither in the list nor a standard filter nor the title field) · MOR · Alokasi (tabung/hari) · Annealing. Scope by a
  query condition and a `has_permission` hook (`kondisi`, `boleh`; Frappe's User Permission filter lets rows with no
  `plant_floor` through): Pertamina edits every row, a Pertamina MOR user its own MOR's, an owner or operator reads its
  own BPT's row only. Only a System Manager changes a row's BPT, MOR or link (permlevel 1 plus `read_only_depends_on`, which the
  Report grid needs: the others see them read-only, Frappe puts back a change); Int fields store 0 for empty. A row follows its Plant Floor by the link (a renamed
  BPT keeps its row at the next sync), and a new or moved BPT gets its row on save (`peran.ubah`). A sample site registered
  under another name (`setup.SITUS` `terdaftar`: BPT Petras Ujung Berung, registered as PT PATRA TRADING UJUNG BERUNG)
  takes that registered row, linked (`sinkron`), and `api.peta` sends that registered entry under the site's name
  (`alokasi.nama_situs`), so the map draws no copy beside it and MOR 3's registered count stays; `_check_seed` and
  `peran._check` assert both. Sample
  figures (`contoh()`, also run by `seed_demo`, fixed per name): a BPT with records ~5 % above its latest day,
  annealing only with an annealing station (CMG, the only one with R4 retests); a registered one 800-1,800 a day,
  annealing about one in three. A row a person edited (`modified_by` isn't Administrator) keeps its figures: the seed
  wiped Pertamina's edits once (2026-10-30). The Asisten's
  `kendali_twin` counts the map copies too (`_mor_salinan`), so it moves mor3's map. The list reaches the browser only
  through `api.peta` (`alokasi.terdaftar_terlihat`: Pertamina and System Managers all, a MOR user its MOR's, nobody else,
  Guest included),
  never in a bundle: `/assets` is public (audit 2026-10-26).
  Hybrid split (§6.6, Task 11): the on-prem copy owns the figures and its puller pushes them to the cloud
  (`salinan.dorong_alokasi` → `sumber.alokasi`), matched by Plant Floor; registered BPTs' rows (no Plant Floor) stay
  on the copy. On the cloud (mode sumber) with a copy connected (`akses.ada_salinan`: `bpt_replikasi_klien` set)
  `alokasi_harian` and `annealing` are read-only for everyone (Property Setter from `alokasi.baca_saja_cloud`;
  `alokasi.cek_tulis` refuses a change, or a new row with figures, without `frappe.flags.bpt_replikasi`); while
  on-prem is pending (none connected, Abel 2026-11-24) a user with Setelan Akses `alokasi_ubah` (Pertamina, Pertamina
  MOR) writes them there, SPKs likewise by `spk_ubah` (hand-over: `docs/deploy-prep.md`). `contoh()` is refused on
  the cloud either way (`seed_demo` skips it).
  Column `nonaktif` (read only, permlevel 1, not replicated) follows its Plant Floor's `bpt_nonaktif`; names match by
  `bengkel.lipat_nama` (`bengkel.md`).
  Field `otomasi` (Manual / Semi Otomatis / Otomatis Penuh, `alokasi.OTOMASI`; Jesse and Samuel 2026-11-13): how
  automated the BPT is, BPT Live's pin colour (red, blue, green; `.claude/rules/twin.md`). Our team sets it (permlevel 1,
  System Manager; not in the Report grid's columns, not pushed, not guarded on the cloud). Sample levels
  (`otomasi_contoh`, random, fixed per name, only on a site with sample BPTs and only where unset; from `seed_demo` and
  patch `otomasi_contoh`); `api.peta` adds it per site and per registered BPT (`otomasi_peta`). Known gap: on the
  on-prem copy only its own Alokasi rows count, so a level set on the cloud doesn't reach the copy's map.
- **Surat Perintah Kerja** (`bpt/spk.py`, Alokasi sidebar, Abel 2026-11-15): Pertamina's signed SPK PDF per BPT, a history (cancel, never delete); Pertamina uploads for every BPT, a MOR user for its MOR, an owner reads its own, an operator nothing; the copy pushes it with its PDF to the cloud. Spec `docs/superpowers/specs/2026-11-15-spk-alokasi.md`; scope `.claude/rules/peran.md`, push `.claude/rules/replikasi.md`.
- `bpt/api.py`: `bpt_terlihat`, `default_plant_floor` (its first: none for an SPBE-only owner), `peta` (the BPTs the
  user may read, the user's MOR and the registered list `terdaftar`, for the map), all BPTs only (`peran.BPT`, like the
  Asisten's lists); `twin_snapshot(plant_floor)` (a non-BPT plant gets the same "Belum ada BPT yang bisa Anda lihat."
  as one not yours; `peta`'s sites also carry `nonaktif`, `twin.md`; its `kamera` is the weighing station's 6 newest
  retests with a photo, no confidence, a held read with a blank status, `bpt/kamera.py`; `twin_snapshot` is `akses.wajib("bpt_live")`
  plus `snapshot(plant_floor)`, which Status Stasiun and the Asisten call; `dasbor.hari_terakhir` is the whitelisted wrapper
  (`dasbor` or `rekap` switch) over `dasbor.hari_akhir`, which the Asisten reads), `find(q)` (by serial: the first match the user may read; serials are not
  unique), `status_salinan()` (the copy's "Data per HH:MM" badge: `{data_per, jeda_menit, tahap}` from Status
  Replikasi, None outside mode salinan or for a user outside the BPT Live page's roles, Guest refused). The day's `kpis`
  include `functional_test`, the cylinders through the uji tekan station's pressure test (8 by default, 3 at SMD, 9 at
  CMG; `p1 > 0`; R2 and a Bocor afkir skip it), the twin's 2nd KPI card.
- `bpt/replikasi/` (Task 8 added `kunci.py`, the copy's read-only fence; `peran.boot` sets `bpt_mode`/`bpt_hanya_baca`/`bpt_asisten`/`bpt_asisten_topik`/`bpt_asisten_suara` and never fails; the Asisten is off in salinan): the hybrid cloud/on-prem split, off unless site config `bpt_mode` is set; `replikasi.wajib_2fa()` (every mode but tunggal, an unknown one included) turns on the OTP sign-in. P1 and P2 (cloud side,
  endpoint `tarik`) are built, and P3's cloud reconciliation endpoints (`ringkasan`, `daftar`, `ambil`, `cocok.py`) and the Alokasi and SPK pushes (`sumber.alokasi` ← `salinan.dorong_alokasi`, `sumber.spk` ← `salinan.dorong_spk`); on-prem (P3, built; Task 14 closes the docs): `periksa.py` (page validation), `arsip.py` (the archive), `akun.py` (accounts per mode, 2FA, the Admin Pertamina screen), `salinan.py` (the page applier and the puller) and the reconciliation (`cocok.cocokkan`; nightly `malam` on `daily_long`, weekly `penuh` on `weekly_long`). the two-site test (Task 13, `tools/e2e_salinan.sh`: 12 checks (1-7, 9-13; 8, the machine path, removed 2026-11-17), the cloud's accounts, the Bengkel page, the SPBE gate data, the SPK push and the PC BPT's retest included, and `crawl` for Desk on the copy and the cloud). Modules, rules and checks: `.claude/rules/replikasi.md`.
  Writes that skip doc_events (`db.set_value`, `db.delete`, `bulk_insert`/`bulk_update`, raw SQL) on a replicated DocType call
  `log.catat`/`catat_banyak`; `log._check` fails on one it can't account for.

- `bpt/bengkel.py` + `public/js/bengkel.bundle.js` (Bengkel Baru, Abel 2026-11-06): register a bengkel (`setup.pasang_situs`,
  `bpt_data_contoh` 0), its owner, PCs (Tambah PC, Cabut), package, deactivate (`Plant Floor.bpt_nonaktif`, per site: `aktifkan(plant_floor, aktif)`, so a PT's BPT and SPBE switch alone and the owner stops with the last active site), and register an SPBE (Daftar SPBE; the gate row's MOR is always its site's `bpt_mor`, `.claude/rules/bengkel.md`); the PT view's SPBE section also switches "Daftar dari tablet" (`atur_daftar_tablet(spbe, aktif)`, 2026-12-22). SPBE Baru (`buat_spbe`, Abel 2026-12-07) onboards an SPBE-only PT the same way (site, 8 stations, gate row, its Pemilik SPBE); one person running a BPT and an SPBE as two PTs gets both through `buat_pemilik(akun_lama=1)`. One PT may also run one BPT and one SPBE (Abel 2026-12-17): `tambah_lokasi` adds the other kind to an existing PT (Plant Floor `<PT> - SPBE`/`- BPT`, MOR and place inherited, the package the PT's), and a PT has one owner account (`TEKS_PEMILIK_PT`), who takes the other owner role with `akun_lama`. Count tiles, a search box and one row per PT (its sites as chips, package, PCs active/total; one "PT Baru" button asking BPT or SPBE first), and a PT view (`/desk/bengkel?pt=<Company>`: package and owners on top, then one section per site, BPT first, with its operators' e-mails, PCs and Nonaktifkan) (Abel 2026-12-18; the BPT/SPBE tabs and the "juga punya" chip are gone), refreshed live from `perangkat.kabar`. Linked from the Developer sidebar since 2026-11-19. Rules: `.claude/rules/bengkel.md`.
- `bpt/retest_demo.py` (Abel 2026-11-09; Mesin Demo until 2026-11-17, patch `retest_demo`): the demo switch, Single DocType **Retest Demo** (System Manager; sidebar
  Developer, section Demo since 2026-11-19 (`setup._sidebar_sistem` takes the old copies out of Frappe's System sidebar), `blokir.DEVELOPER_MODE`: tunggal only; its twin **SPBE Demo**, `bpt/spbe_demo.py`, fills Data Kendaraan: history first, then one truck out and one in every minute through `spbe.demo_langkah`; with Lokasi SPBE picked (PT Chunur, Abel 2026-12-09) into that site's linked gate row, made when missing, so its owner and operator see it). Aktif with **Semua BPT contoh** (`semua`,
  ticked by default, Abel 2026-11-09): `SEMUA_MENIT` (204) retests a minute, round robin over every sample BPT, each run going on where the last stopped
  (34 BPTs: 6 each; 121 since 2026-12-09: 1-2 each; a total, so more BPTs never load the demo more); unticked,
  one sample BPT gets `per_menit`. The cron `* * * * *` job `jalan` only enqueues `putar` (job id dedupe): a cron job
  running ~1 min fired every 2 min, since a Scheduled Job Type without a log stamps `last_execution` at its end. `putar`
  stores the minute's retests one by one, round robin over the BPTs and spread over `RENTANG` (56 s; Semua:
  one every ~0.27 s; with 121 BPTs each BPT +1 every ~35 s), checking the switch every `CEK` (5 s), through `retest.periksa_retest`/`retest._simpan` (no token, nothing exposed; each BPT's trails on its own layout, `retest._tata`), until its Durasi
  (`durasi`: 30/60/120/180 menit, default 60, or Custom `durasi_menit` 10-720; a forgotten switch stops by itself) or the site's daily retest cap (`retest.batas_harian`; Semua drops a
  BPT at its cap and stops when all are), then switches itself off; also on a broken cap value or a BPT no longer sample
  data (`bpt_data_contoh` 0; Semua skips it). Each run gets a new `seri` above the last. Retests from `tiruan.bangkit`
  (`bpt/tiruan.py`, standard library, shared with `kamera.py`; it numbers a trail by the layout it is given, the default 19 unless told). Mode tunggal only, BPT sites only (an SPBE Plant Floor is refused, like `kamera.terima`). When `kamera.isi_contoh` has stored sample camera reads, each retest also borrows one (`kamera.pinjam_foto`, below).
- `bpt/kamera.py` (Abel 2026-11-15, DEMO shortcut for the 2026-11-16 demo): the weighing station's camera (`pas`, station 12 on the default layout). nexio-pro-vision unrolls the turning cylinder into one panorama and reads its NRP and production date; `tools/kamera_jembatan.py` polls nexio and posts a chosen few to `terima` (POST, System Manager, mode tunggal only), which makes a sample retest (`tiruan.bangkit` on the BPT's own layout, through `retest._simpan`, sender `kamera-demo`) with the `kamera_*` fields ("No. Seri (Kamera)", never the cylinder's `no_seri`; `kamera_cocok` derived in `RetestTabung.validate`) and `foto_kamera` (a private File, re-encoded as a plain JPEG). `isi_contoh` (bench only) stores twelve real panoramas of the PC AI replay (run1127, 7 OK and 5 NG, every NG reads nothing: no NRP, no date (Abel 2026-12-10); NRP and production date as r14 read them; Abel 2026-12-09; five reads of the demo video before, which since v0.0.73 `_buang_contoh_lama` moves every retest off and deletes) from `bpt/kamera_contoh/` (the droplet has no camera, so run it again after every refresh, `deploy/droplet/README.md`). File lists are scoped by `kamera.kondisi_file` (`peran.md`); the BPT Live card: `twin.md`. Retest Demo lends each of its retests one of those reads and photos (`kamera.contoh_foto`/`pinjam_foto`, Abel 2026-11-16: a File row on the same file, `db_insert`, nothing copied on disk). The photos stay on the cloud: `skema` sends four `kamera_*` fields and keeps `foto_kamera` and `kamera_yakin` (nexio's confidence, internal) `tidak`. A doubtful read is held for `bpt/baca_manual.py` (Abel 2026-11-17/18): Claude reads it, else the team in a Telegram group, else NG at BATAS; `isi_contoh` and Retest Demo's borrowed reads never are, and a held read is never lent. Its settings are the Setelan Kamera form (Developer menu, 2026-11-19), read before site config. The reader's model is a Select there: Claude through the Anthropic SDK, a `vendor/model` through OpenRouter with `bpt_openrouter_kunci` (Abel 2026-11-19). Detail: `.claude/rules/kamera.md`. The real path is `docs/superpowers/plans/2026-11-15-kamera-stasiun-12.md`. Since the jalur retest (Abel 2026-12-01) `kamera.unggah` is the PC BPT's real photo door (multipart WebP lossless, SHA-256 against the retest's `foto_sidik`, a private File on the retest stored as sent, idempotent per retest and station, a daily photo budget per BPT; `.claude/rules/replikasi.md`, PC accounts and the retest core); the photos stay on the cloud. The first station's photo becomes the retest's `foto_kamera` and holds a doubtful read for the second reader when it arrives (Abel 2026-12-03, `kamera._foto_baca`, `.claude/rules/kamera.md`).
- `bpt/uji_model.py` + page `uji-model` (Developer > Kamera > Uji Model, Abel 2026-11-19): up to 10 panoramas through several of Setelan Kamera's models side by side with a summary per model, the line's own reader, one background job per test (calls 6 at a time in threads), nothing stored (cache only). Detail: `.claude/rules/kamera.md`, Choosing the model.
- `bpt/kunci_api.py` + page `kunci-api` (Developer > Sistem > Kunci API, Abel 2026-11-19): our team replaces the third-party API keys (`KUNCI`: `anthropic_api_key`, `gemini_api_key`, `bpt_kamera_kunci`, `bpt_openrouter_kunci`, `bpt_telegram_token`, `bpt_github_rilis_token`) from Desk instead of a terminal. Write-only (`daftar` gives set/empty and the last 4 characters), `simpan` needs the caller's own password again (5 wrong lock it an hour per user), rate limited, System Manager by own Has Role rows, modes tunggal and sumber, writes only those keys to `site_config.json` atomically under Frappe's lock, audit in `bpt.akun.log` without the value; used within a minute, no restart. Tes semua and a Tes per key (`tes`, POST, no password: one cheap call per provider with the stored value, a fixed answer text, never the key or the provider's body), also run after each save. `make api-key` and `set-config` stay as the fallback; a new key needs a row in both `KUNCI` and `tools/lokal.sh`'s `KUNCI_API`. Check: `bench --site bpt.localhost execute bpt.kunci_api._check` (writes and removes a throwaway key; no API call).
- `bpt/akses.py` + page `setelan-akses` (Developer > Sistem > Setelan Akses, Abel 2026-11-24; modes tunggal and sumber): the matrix of
  27 features by 7 roles (`FITUR`, `ATUR`; Paket Max, System Manager and the PC roles are shown locked) that a System Manager
  switches, stored in the Single **Setelan Akses** (child **Akses Peran**) and written only through `akses.simpan`. `baris`/`boleh`
  answer from the stored rows, else from `bawaan()`; `terapkan` (last in `ensure_setup`, and on every save) projects the rows onto Desk's own
  DocPerms, Page, Report and Desktop Icon roles; three server layers refuse a feature that is off (`peran.METODE_FITUR`, the list
  hooks `hooks._AKSES`, `akses.pangkas` in boot) and `akses.wajib` sits in `cetak`, `suara`, `asisten`, `dasbor` and `api`. It only narrows
  access: a switch never widens a scope, except `otp`, which asks for more (the cloud's OTP for that role; it gates no screen). On a cloud with a copy connected (`bpt_replikasi_klien`) Pertamina's three never sign in,
  whatever their `login`, and Alokasi/SPK edits are locked to the copy. Detail: `.claude/rules/peran.md`, Setelan Akses.
- `bpt/perangkat_gerbang.py`: layer 0 of the device host `perangkat.<domain>` (`saring`, `sidik`, `METODE`, `_check`; Phase 1). `METODE` has fourteen names: `spbe.kirim`, `spbe.tarik_dokumen`, `spbe.cek_dokumen` (the SPA/LO doors, 2026-12-16), `spbe.tarik_master`, `spbe.cari`, `spbe.daftar_tag`, `spbe.gi` (master data and the SOP gate flow, 2026-12-17), `spbe.unggah_foto` (the gate CCTV photo, 2026-12-21), `retest.kirim`, `kamera.unggah`, `perangkat.lapor`/`perpanjang`/`unduh` (a release bundle, 2026-12-20)/`aktivasi`.
- `bpt/spbe.py` (integrasi-lokasi Phase 4, Abel 2026-11-14; the SPBE gate DocType "SPBE", not the SPBE Plant Floor): `kirim`, the door a PC SPBE posts its SPBE Gate events to (contract `docs/superpowers/specs/2026-11-14-kontrak-spbe-v1.md`): a Gate SPBE account, mode sumber and `perangkat.jaga("SPBE")` first, then up to 500 items checked by exact type and upserted by `data.id` into the SPBE DocTypes (eight jenis: visit (with `driver_name` and 16 optional SOP fields), kendaraan, perusahaan, dokumen, override, `ketidaksesuaian`, `palang` (2026-12-17), and `awak` again with the crew's name (2026-12-22, the tablet's crews; its company must be one the PC may read, else the temporary `perusahaan-tidak-ada`); `transaksi`/`bongkar`/`qc` answered `sudah`, nothing stored), newest `(updated_at, seq)` wins; `utils.publish_spbe` after a `baru`. A visit with `bast_kg` books one GR in Mutasi Stok SPBE (`catat_gr`); the door `gi` posts an agent truck's GI. `tarik_master`, `cari` and `daftar_tag` serve the masters (`bpt/master_spbe.py`). Also `data` (GET, the Data Kendaraan page's one read, scoped by `frappe.get_list`) and the bench-only dev helpers `siapkan_uji` (a test PC SPBE on the cloud, key file + certificate) `isi_uji` (sample visits in tunggal) and `isi_demo` (demo data of five of the eight kept jenis; same dev-site guard), plus `demo_langkah` (one minute of the SPBE Demo switch, `bpt/spbe_demo.py`: mode tunggal only, no site guard, so it also runs on the demo droplet). Detail: `.claude/rules/replikasi.md`, SPBE data.
- `bpt/bersihkan_spbe.py` (Abel 2026-12-21, first case UJBS): bench only, tunggal and sumber; `rencana(kode)` counts, `jalankan(kode, yakin)` deletes one SPBE's gate data through the document API in one transaction, keeping the SPBE row, masters and tags; run by `/bersihkan-spbe` together with the PC's wipe (`.claude/rules/replikasi.md`, SPBE data).
- `bpt/spbe_live.py` (Abel 2026-12-21, spec `docs/superpowers/specs/2026-12-21-spbe-foto-gate-twin-design.md`): SPBE Live's real trucks for the SPBEs in `DATA_ASLI` (UJBS). `kunjungan`, the twin's visit feed via `frappe.get_list` (needs `spbe_live` and `data_kendaraan`; the cursor stops at `spbe.SETTLE`); `simulasi` ("Simulasi truk": System Manager and the SPBE's own Pertamina MOR, 20 an hour per user, at most 5 open, under the SPBE's gate lock, a sample photo from `bpt/spbe_contoh/`), closed by cron `tutup_simulasi` after ~180 s, `hapus_simulasi` through the document API; refused on the copy; `METODE_FITUR` `bpt.spbe_live.` → `spbe_live`.
- `bpt/master_spbe.py` + page `master-spbe` (SPBE sidebar, Abel 2026-12-16/17): companies, vehicles, crews and RFID tags per MOR on the cloud; writes only a Pertamina MOR user in its own MOR and System Manager, refused on the copy, `cari` answers `awak: null` always (key kept for kontrak v1), never a tag's EPC to the page (`.claude/rules/peran.md`, Master SPBE). A gate-made row shows "Dari tablet"; another gate's rows reach a PC (`tarik`, `cari`, `daftar_tag`) only within the same MOR and only once shared: while that gate's `SPBE.daftar_tablet` is on, and for good after (`dibagi_mor`, so a later LOST tag or BLOCKED truck still reaches the other gates) ("Daftar dari tablet", Bengkel page `bengkel.atur_daftar_tablet`, off by default, permlevel 1, not replicated; switching it on runs `segarkan`), and `tarik` answers `setelan: {daftar_tablet}` (2026-12-22, design `docs/superpowers/specs/2026-12-22-daftar-tablet-design.md`).
- `bpt/cctv.py` + page `cctv-gate` (SPBE sidebar after Dokumen SPA/LO, Abel 2026-12-20; since 2026-12-21 also its own desktop tile and sidebar "CCTV Gate" (`desktop_icon/cctv_gate.json`, `workspace_sidebar/cctv_gate.json`, roles System Manager, Pertamina, Pertamina MOR; `akses.IKON_FITUR` `cctv`, `peran.boot` drops the sidebar without it), because SPBE's icon opens SPBE Live, which hides the sidebar; spec `docs/superpowers/specs/2026-12-20-gate-cctv-live-design.md`): an SPBE gate camera live from the cloud relay (MediaMTX, role `live`):
  `daftar`, `tiket` (a 10-minute ES256 JWT for one camera path, audited, never logged) and `jwks` (Guest); System Manager, Pertamina and
  Pertamina MOR (own MOR) with Setelan Akses `cctv`; mode sumber, or tunggal on a dev `*.localhost` site only. Detail: `.claude/rules/peran.md`, CCTV Gate; tests `.claude/rules/tools.md`.
- `bpt/perangkat.py` (integrasi-lokasi Phase 2): site PCs, DocType **Perangkat Lokasi** (not replicated, changes only through it). `tambah(lokasi, jenis)` (Bengkel page: one-time code + QR; `lokasi` a Plant Floor for jenis BPT, a SPBE for SPBE), `aktivasi` (Guest: code + CSR for an account, key and a leaf from `bpt_ca_perangkat`; `siapkan_spbe` makes a SPBE PC's account, no BPT; a PC SPBE's answer also carries `spbe: {kode, nama}`, which spbe-gate's installer builds its Site from, Abel 2026-12-14), `jaga` (the device check first in every device method), `lapor` (heartbeat; its answer to a PC BPT also carries `tata`, its BPT's stations from `retest.tata_pc`; a PC SPBE also sends `versi_app` and its last update result `pembaruan` and gets its update order `pembaruan`, `bpt/rilis.py`), `perpanjang` (renewal), `unduh` (the PC's release bundle, 10 an hour, `rilis.kirim_berkas`), `cabut`, `alarm` (cron `*/5`), `kabar` (a `list_update` after commit, so the Bengkel page refreshes live); roles PC BPT and Gate SPBE, `METODE_PERAN` (what each token may call; both `lapor`, `perpanjang`, `unduh`; PC BPT also `bpt.retest.kirim` and `bpt.kamera.unggah`, Gate SPBE also `bpt.spbe.tarik_dokumen`, `bpt.spbe.cek_dokumen`, `bpt.spbe.tarik_master`, `bpt.spbe.cari`, `bpt.spbe.daftar_tag`, `bpt.spbe.gi` and `bpt.spbe.unggah_foto`). A **PC BPT** is the PC at a BPT that runs the station camera software (nexio-pro-vision) and agen-lokasi; a **PC SPBE** is the spbe-gate mini server with agen-lokasi. Contract: `docs/superpowers/specs/2026-11-14-kontrak-perangkat-v1.md`; detail: `.claude/rules/replikasi.md`, Site PCs.
- `bpt/rilis.py` (site PC updates from the cloud, design Abel 2026-12-16, built 2026-12-20; design `docs/superpowers/specs/2026-12-16-pembaruan-pc-design.md`, wire `2026-12-16-kontrak-pembaruan-v1.md`): our team pulls a signed spbe-gate release from GitHub (`tarik`: `manifest.json` + `manifest.json.sig`, raw Ed25519 against the pinned `KUNCI_PUBLIK`, Abel's release key; `cabang` `dev`; token `bpt_github_rilis_token`; the repo from site config `bpt_rilis_repo` (`{"spbe-gate": "owner/repo"}`; spbe-gate is public and makes only draft releases; unset, the private `delta-anugrah/perta-pas-rilis`; malformed fails closed, `rilis.repo`); the bundle downloads in a long-queue job into `private/rilis/<sha256>.tar.gz`), marks it Siap or Ditarik (`status`), points one PC at it (`atur`, `sekarang`) or makes it the default (`bawaan`, "Terapkan ke semua"), pauses everything (`jeda`) and sets the nightly window (`setelan`); mode sumber, `bengkel._jaga`, rate limited, every action a Riwayat Pembaruan PC row and an audit line. Only a Siap release is offered (`tujuan`). `perangkat.lapor` carries the order and result (`periksa_lapor`, `terima_lapor`), `perangkat.unduh` the file (`kirim_berkas`: Frappe's `/protected` X-Accel pattern behind frappe_docker, werkzeug with Range on a bench). Bengkel page: a Rilis panel on the PT list and per PC SPBE its update facts (Versi, Tujuan, Update otomatis, Hasil update) and Atur / Update sekarang buttons. Check: `bpt.rilis._check`, and `perangkat._check_umur` for lapor and unduh.
- `bpt/akun_pc.py`: PC accounts (role PC BPT, token only, `User.bpt_mesin_bpt` a kept stored name): `siapkan_pc_bpt` and `_buat_akun` (shared with `perangkat.siapkan_spbe`), e-mails `pc-<kode>-<nama>@pc-bpt.invalid` and `spbe-...@pc-spbe.invalid`.
- `bpt/ingatan.py` (load test 2026-11-19, target 100 users at once): a short Redis cache for the heavy read screens,
  `ingat(nama, bagian, hitung)`: fresh 60 s (`SEGAR`), kept 10 min, stale-while-revalidate behind a `SET NX` lock (one
  request recomputes, the rest answer the stale value or wait up to 10 s for a first one), bypassed in a transaction that
  wrote (a `_check`'s rows) and on any Redis error. Scope lives in the key: Dasbor Proses (`dasbor.data`, `hari_terakhir`)
  and Rekap Harian key on the caller's `api.bpt_terlihat()` and the dates, so users with the same BPTs share one answer;
  `api._hari_singgah`/`_per_stasiun` (the map's and the twin's latest day) key on the BPT and its `versi`, which
  `utils.publish` raises after the commit, so the twin's refetch reads the new figures. Writes that bypass `publish` (raw SQL,
  `db.set_value`, a delete of a retest) show within 60 s. Dasbor's four queries are one scan since then.
- `bpt/beranda.py` (Abel 2026-12-20): POST `angka`, Desk home's tile figures (BPT, SPBE Live's sites, trucks inside, open SPA/LO), each behind its tile's Setelan Akses feature (`bpt_live`, `spbe_live`, `data_kendaraan`, `dokumen_spbe`, not `METODE_FITUR`), read through `frappe.get_list`, silent on failure; the home's look: `.claude/rules/brand.md`.
- `bpt/retest.py`: the retest core (`periksa_retest`, `_simpan`, `_tata`, the daily cap `batas_harian`, site config `bpt_retest_batas_harian`, default 4000; `pastikan` also makes the lists' indexes `INDEKS_DAFTAR`; audit `logs/bpt.retest.log`), used by Retest Demo and `kamera.py`; `spbe.py` shares its lock and retry helpers. Since the jalur retest (Abel 2026-12-01, v0.0.58) it also has the PC BPT's device door `kirim` (POST, mode sumber; `_jaga`: role exactly PC BPT, call limit `bpt_retest_batas_panggil` 60 per 60 s, `perangkat.jaga("BPT")`, the daily cap; `proses` takes 1..200 retests through `periksa_retest(..., pintu=True)` and `_simpan`, committed per retest, insert-only, the first temporary refusal makes the rest `tunda`, 503 `sibuk` on the BPT's lock) and `tata_pc` (the BPT's stations for `lapor`, plan A5) with `_otomatis`. Contract `docs/superpowers/specs/2026-12-02-kontrak-retest-v1.md`; detail `.claude/rules/replikasi.md`, PC accounts and the retest core. The old machine door (`mesin.kirim`, `buat_mesin`, `tools/mesin_tiruan.py`) stays removed (2026-11-17); `Retest Tabung.id_mesin` (idempotency key `<sender>:<id>`), `source` "Mesin" and `flags.bpt_mesin` are kept stored names.
- `bpt/pasang.py` (first-time server setup behind `make setup-cloud` / `make setup-onprem`, plumbing in `tools/pasang_server.sh`; bench only, never whitelisted):
  `awal` is the mode guard (`bpt_mode` is switched only from unset/tunggal or when already the target; on-prem is refused on a site holding
  replicated rows other than the seeded Workstation Types); `cloud()`: change-log fill (`bpt_isi_awal`), Administrator's OTP, the developer
  (System Manager), owners from the CSV (`peran.atur`), optional `ADMIN_EMAIL` (the first Admin Pertamina on the cloud while on-prem is pending; refused once `bpt_replikasi_klien` is set, `pasang._login_admin`), the replication user (`sumber.buat_klien`); `onprem()`: the developer, the first Admin
  Pertamina, the replication client config check. A rerun says "sudah" and makes no new secret; secrets go once to `SANDI_KE` (0600, never under
  `sites/*/public` or `sites/assets`) or a terminal judged on the host, else the run is refused before any write; `sandi_akhir` asks for Administrator's and the developer's passwords with a hidden prompt at the very end (Abel 2026-10-31: never argv, env, `.env` or a log; left without one: BELUM, exit 3); its self-checks run `skema._check`, `blokir._check` and `alokasi._check_mode` with `kosong=True`, so an empty server skips only the sample-data parts; `periksa(peran)` asserts the final state
  (details: `.claude/rules/tools.md`, `docs/deploy-prep.md`).
- `bpt/stok.py`: stock at zero value (`allow_zero_valuation_rate`). Item `TBG-3KG`, consumables, spare parts.
  - **One BPT, one gudang** ("Gudang BPT - SMD", Jesse 2026-10-20; only a BPT Plant Floor gets one, `bpt_jenis != SPBE`: a PT's SPBE site has none, 2026-12-17). `ensure_masters` deletes ERPNext's four default
    warehouses (`stok.GUDANG_ERPNEXT`, by name, English or `id`) without stock ledger, after clearing Stock Settings'
    default (the wizard's "Stores", whose Link blocked the delete on a fresh install). Any other warehouse stays, such
    as an SPBE's tanks (2026-10-30). Stock Settings has no site-wide default gudang: it pointed every company at
    one BPT's, and other companies' users couldn't read Stock Settings (a Link outside their User Permissions). Stock only says how many cylinders are on site; passed, afkir or
    shipped is the Tabung LPG status. Stock Entry offers only Receipt and Issue. Gudang opens as a list
    (`default_view` Property Setter, `public/js/warehouse_list.js` hides the root folder).
  - `tutup_hari(plant_floor, tanggal)` posts one day once (`Stock Entry.bpt_tanggal`) from its Retest Tabung records:
    the day's cylinders received, consumables issued (`PEMAKAIAN`, sample rates by station role key; `tutup_hari` maps
    each key to the BPT's own station number through Workstation `bpt_kunci`). The scheduler closes every open day
    before today, oldest first (sample BPTs only, `stok.bpt_tutup()`); today stays open.
  - A spare-part Material Issue names its machine in `Stock Entry.bpt_workstation`.
- `bpt/pengiriman.py`: DO per tabung. `sebelum` (before_validate, ahead of ERPNext's validate) refuses a return or
  amendment of another company's DO.
  - Delivery Note `bpt_tabung` (child **Tabung Dikirim**) must match the TBG-3KG qty, ship from the gudang, and every
    cylinder must be Siap Kirim.
  - Submit → Tabung `Beredar` + `do_terakhir`, DO Completed (nothing to bill). Cancel → back to Siap Kirim.
  - `_pindah` bumps the Tabung's `modified`/`modified_by` and calls `log.catat_banyak`, so replication sees the move
    (`pengiriman._check` asserts the bump). It moves only cylinders whose `bpt_terakhir` is one of the DO company's BPTs
    (`peran.bpt_dari`), both ways: a return DO's cancel must not take back a cylinder another company's BPT retested.
  - Tabung status: Siap Kirim (passed, `RetestTabung.after_insert`) → Beredar (shipped); Afkir.
- Downtime (`utils.catat_downtime`): a Workstation going into Problem or Maintenance stamps `bpt_mati_sejak`. Leaving it
  files a Downtime Entry, whose `bpt_plant_floor` (fetched from the workstation) scopes it by site (Jesse 2026-10-30,
  `peran.md`). The twin shows the same status as down.
- **Whitelabel "PERTA PAS"** (PT Perta Solusi Energi), no Frappe/ERPNext/AutoERP names or logos in the UI. Settings,
  translations, icons, logos and the theme: `.claude/rules/brand.md`.
- **Asisten PERTA PAS** (Asisten BPT until 2026-12-09): a read-only assistant (typed chat on Claude, voice on Gemini Live; Indonesian), behind the PERTA PAS button on every Desk page. Each user talks about its own topics only, BPT, SPBE or both (`asisten.topik`: its roles, package and Setelan Akses; Abel 2026-12-09): the prompt, tools, readable doctypes, context and panel are composed per user, so an SPBE-only user never meets a BPT and a BPT-only user never an SPBE.
  It must never be able to write; four locks keep it that way. Tools, locks, reports, the screens it opens and the twin camera:
  `.claude/rules/asisten.md`. Talking is a live Gemini Live conversation straight from the browser (Jesse 2026-12-07, the cow ERP's interface: one round button, an orb with live captions; ElevenLabs and the browser's speech recognition removed): `bpt/suara.py` mints a single-use token with the persona and tools locked in (`sesi`, key `gemini_api_key`) and runs each tool the model calls as the asker, read-only (`alat` → `asisten.jalankan`). Each user picks its own voice from seven (Gemini's Charon, Puck, Kore, Aoede, three Google Indonesian ones) in the mic modal (Abel 2026-12-10: `suara.pilihan`/`pilih`, user default `bpt_suara_asisten`, samples in `public/audio/suara/`). Saying "Halo Perta" starts it too (Abel 2026-12-09: the account's registered voices, matched in the browser by `public/js/asisten/halo.js`, stored as Suara Halo rows through `bpt/halo.py` (`daftar`/`simpan`/`ganti_nama`/`hapus`, own account only; `daftar`, `simpan` and `ganti_nama` gated like the voice, `hapus` open to the owner for erasure), boot `bpt_asisten_suara`).
- DocTypes in `bpt/bpt/doctype/`, ported from `~/Desktop/gtm-os` (`lpg_02_schema.py`, `rbs_01_build.py`, `rbs_03_jejak.py`):
  - **Tabung LPG**.
  - **Retest Tabung**, named `RTB-.#######` (its list shows Lulus green and Afkir red with the reason, `public/js/retest_tabung_list.js`; Tabung LPG's likewise, `tabung_lpg_list.js`). The controller derives status, plates and lane; `after_insert` updates the Tabung and publishes.
    `gas_dibuang` (kg, section Evakuasi Gas): the residual LPG evacuated at the gas evacuation station (3 by default,
    1 at SMD). Section Kamera Penimbangan (PERTA PAS) (read only): `kamera_status` (OK/NG; blank while a doubtful read is held), `kamera_no_seri`,
    `kamera_produksi`, `kamera_cocok` and `foto_kamera` (`bpt/kamera.py`); `kamera_yakin` (nexio's confidence) is internal:
    hidden, permlevel 1 (System Manager), not replicated (`.claude/rules/kamera.md`). `foto_sidik` (hidden, not
    replicated): the `[{stasiun, sha256}]` a PC BPT announced, which `kamera.unggah` checks a photo against.
  - **Jejak Proses Tabung**, a child table of steps 1–19 on the default layout, 1–18 at SMD (its own order), 1–22 at CMG,
    1–14 at UJB; `asal` (mesin, kamera, operator) and `alasan_manual` (mesin-rusak, tanpa-keluaran, perawatan), read
    only and replicated, say who gave a PC BPT's station values (jalur retest spec 6); a job class skips some by station role key (`rbs.TANPA`), none skips the seal tape. The retest core
    (`retest.periksa_retest`) numbers them by its BPT's layout too (`retest._tata`, `JEJAK_MAKS` the longest). A row loaded on its
    own (`frappe.client.get`) gets its parent from `utils.muat_induk`, so Frappe judges it by its retest's BPT, not the
    DocType alone (Langkah Kunjungan and Tabung Dikirim the same; `peran._check` replays them). `peran.saring` refuses
    single-row reads of any other child table (`frappe.client.get` and friends, v1/v2 `/api/resource/<child>/<name>`;
    `peran._cek_anak`, leak hunt 2026-11-14, `.claude/rules/peran.md`).
  - **Tabung Dikirim**, the Delivery Note's child table of shipped cylinders (`bpt/pengiriman.py`).
  - **Log Replikasi**, the change log of mode sumber (no screen, hand-written JSON, `bpt/replikasi/log.py`).
  - **Riwayat Dokumen SPBE**, the edit history of an SPA/LO (`dokumen`, `waktu`, `oleh`, `asal` Cloud or Gate, `alasan`, `perubahan` JSON of labels; uuid7 name; System Manager read only, not replicated; written only by `bpt/dokumen_spbe.py` and `spbe._tulis` through `spbe.catat_riwayat`, any Desk save or delete refused).
  - **Arsip Replikasi**, the copy's archive of what the cloud deleted (System Manager read only; only `bpt/replikasi/arsip.py` writes it, any document save or delete is refused).
  - **Status Replikasi** (Single), the puller's cursor and state (System Manager read only; written by `salinan.tulis_status`).
  - **Retest Demo** (Single), the demo switch (System Manager; `bpt/retest_demo.py`).
  - **SPBE Demo** (Single), the SPBE Gate demo switch (System Manager; `bpt/spbe_demo.py`).
  - **Perangkat Lokasi**, a site PC (bengkel or SPBE) and what it last reported; not replicated, system-written (`bpt/perangkat.py`). Its list shows the Bengkel page's status, coloured (Aktif green, Belum lapor and Menunggu aktivasi orange, Tidak lapor red, Dicabut gray) and "-" for an empty BPT, SPBE or report (`public/js/perangkat_lokasi_list.js`, Abel 2026-12-14).
  - **Rilis Perangkat** (`<produk>-<versi>`, a signed site PC release: manifest bytes, signature, sha256, status Uji / Siap / Ditarik), **Setelan Rilis** (Single: default target per product, `jeda`, the window `jendela_mulai`/`jendela_selesai`; Developer menu, a read-only form whose buttons call `bpt.rilis`) and **Riwayat Pembaruan PC** (uuid7, every order and every result a PC reports): System Manager read only, not replicated, written only by `bpt/rilis.py` (each refuses a save or delete without its flag).
  - **Baca Kamera**, the camera's second-reader log (who read each doubtful or spot-checked read: Claude, the team; System Manager read only, not replicated, written only by `bpt/baca_manual.py`; `biaya_usd`, each model call's cost). Its list colours the status and Cek, and shows "-" for an empty serial (`public/js/baca_kamera_list.js`, Abel 2026-12-14).
  - **Setelan Kamera** (Single), the camera second reader's settings (Developer menu, System Manager, not replicated, no secret field; `baca_manual._conf` reads it before site config; `.claude/rules/kamera.md`).
  - **Suara Halo**, a registered "Halo Perta" voice (`SH-#####`, the Voice ID): the phrase's features and threshold per account, never audio; not replicated, System Manager read and delete, written only by `bpt/halo.py` (`.claude/rules/asisten.md`).
  - **Setelan Akses** (Single; System Manager; not replicated; written only through `akses.simpan`) with its child table **Akses Peran** (`peran`, `fitur`): `bpt/akses.py`.
  - **Alokasi Tabung**, Pertamina's daily allocation per BPT, named by the BPT (`bpt/alokasi.py`; Alokasi, above).
  - **Surat Perintah Kerja**, an SPK and its private PDF per BPT, `SPK-.YYYY.-.#####`, not replicated (pushed; `bpt/spk.py`; Surat Perintah Kerja, above).
  - **SPBE** (the gate DocType, not the SPBE Plant Floor below) and its nine data DocTypes (Perusahaan, Kendaraan, Awak (these three carry `mor`: Master SPBE's, `bpt/master_spbe.py`), Dokumen (origin `sumber`, `dibuat_oleh`, `alasan`, `cek_cloud`, `alasan_batal`, `diubah_di_gate`, `bentrok_dengan`, `nomor_kunci`; detail in replikasi.md SPBE DocTypes), Kunjungan with child Langkah Kunjungan (gate CCTV photos `foto_masuk`/`foto_keluar`: Attach Image, permlevel 1, `tidak` in skema, read by Setelan Akses `cctv`; `simulasi`, replicated, SPBE Live's simulated trucks), Transaksi, Override, Ketidaksesuaian, Event Palang (the SOP gate flow, 2026-12-17); Phase 4, replicated, scoped by MOR, fed by spbe-gate through `spbe.kirim`; since 2026-11-17 the gate fills no Transaksi or Langkah Kunjungan, which keep their old rows; Awak comes from Master SPBE, and since 2026-12-22 from the gate's tablet again (`awak`); a crew belongs to its company, `vehicle_id`/`plate` unused since 2026-12-17, cleared on a save): `.claude/rules/replikasi.md`, SPBE DocTypes. `SPBE.plant_floor` (Task 7, 2026-11-24) links a gate row to its SPBE Plant Floor: that SPBE's owner and operator read its gate data (`peran.lingkup_spbe`); registered with `bengkel.daftar_spbe`.
  - **Mutasi Stok SPBE**, an SPBE's stock book in kg (`GR-`/`GI-` names; GR from a visit's `bast_kg`, `spbe.catat_gr`; GI by the door `spbe.gi`; a negative balance allowed; `peran.SPBE_LAIN`, not replicated, read under Setelan Akses `data_kendaraan`).
  - **Tag RFID SPBE**, a truck's RFID tag (TID + EPC key, the TID optional until the gate's reader sends it, ACTIVE/LOST/REPLACED, history never deleted; System Manager DocPerm only, scoped by `mor`, not replicated; written only by `bpt/master_spbe.py`).
- Plant Floor and Workstation:
  - A site is a Plant Floor, `bpt_jenis` (Jenis Lokasi) BPT or SPBE (default BPT, a standard filter and a list column, a pill by `brand.bundle.js`'s Plant Floor list settings; `ensure_setup`
    fills blanks with BPT; Jesse 2026-10-30); a station is a Workstation (`bpt_stasiun` 1–19; 1–18 at SMD, 1–22 at CMG, 1–14 at UJB, `setup.TATA`;
    1–8 at an SPBE), with `bpt_kunci` (Data), its role in the twin (`.claude/rules/twin.md`; `setup._isi_kunci` fills it
    on BPT stations only, an SPBE's get `KUNCI_SPBE` at seed).
  - Never set a Workstation `disabled`: ERPNext's status broadcast crashes on it. Use the status Off, Problem or Maintenance instead.
- Page `bpt_live` (`/desk/bpt-live`) → `public/js/bpt_live.bundle.js` → `public/js/bpt_live/twin.js` (`twin14.js` for
  SMD, `twin_cym.js` for CMG, `twin_ujb.js` for UJB: `TWIN_SENDIRI`) and the map in `bpt_live/peta.js`. The bundle joins
  each visible BPT's room from a queue, one `doc_subscribe` per 1.1 s (subscribes are throttled), the open BPT first;
  the open BPT is kept in the URL (`?plant_floor=`), so a refresh stays on it (`.claude/rules/twin.md`, Live updates).
- Navigation:
  - `desktop_icon/bpt.json` and `workspace_sidebar/bpt.json`. BPT Live is first in the sidebar because the icon opens the
    first item. Laporan: `desktop_icon/laporan.json`, `workspace_sidebar/laporan.json` (Dasbor Proses first); Alokasi:
    `desktop_icon/alokasi.json`, `workspace_sidebar/alokasi.json`. The first three icons' roles are in their
    JSON (BPT: System Manager, Paket Max, Pertamina, Pertamina MOR; its workspace Beranda: System Manager, Paket Max;
    Laporan and Alokasi: System Manager, BPT User, Pemilik BPT, Pertamina, Pertamina MOR).
  - SPBE: `desktop_icon/spbe.json` (System Manager, Pemilik SPBE, SPBE User, Pertamina, Pertamina MOR; icon `fuel`; SPBE Live first, below) and `workspace_sidebar/spbe.json`
    (module Manufacturing: there is no SPBE module; the Plant Floor items filter on `bpt_jenis`): `.claude/rules/blokir.md`.
  - Pengguna: `desktop_icon/pengguna.json` (roles Admin Pertamina, Pemilik BPT, System Manager; Pemilik SPBE's projected by `akses.terapkan`), `workspace_sidebar/pengguna.json`, pages `pengguna-pertamina` (copy mode only), `pengguna-bengkel` (the owner's operators, cloud mode only), `public/js/pengguna.bundle.js`; `blokir.HALAMAN_MODE` and `HALAMAN_PERAN`: each user's boot keeps only the pages it may open there (`.claude/rules/replikasi.md`, `blokir.md`). Our team's `bengkel` page (cloud only) is in those tables too but linked from Developer, not Pengguna.
  - Developer (Abel 2026-11-19): `desktop_icon/developer.json` (System Manager, idx 10) and `workspace_sidebar/developer.json`: Setelan Kamera, Baca Kamera and the page `uji-model` (Uji Model, tunggal and sumber), Retest Demo and SPBE Demo, the Bengkel page, Setelan Rilis (tunggal and sumber) and Perusahaan (Paket), Perangkat Lokasi, Status and Arsip Replikasi, and section Sistem's pages `setelan-akses` (Setelan Akses) and `kunci-api` (Kunci API), both tunggal and sumber, each kept only in its modes (`blokir.DEVELOPER_MODE`, `.claude/rules/blokir.md`). Navigation only: every page and method keeps its own guard. Test `node tools/developer_desk.mjs`.
  - Dokumen SPA/LO (Abel 2026-12-15): page `dokumen-spa-lo` (second in SPBE's sidebar, `public/js/dokumen_spa_lo.bundle.js`, `bpt/dokumen_spbe.py`; since 2026-12-16 also its own desktop icon, since SPBE's opens SPBE Live, which hides the sidebar: `desktop_icon/dokumen_spa_lo.json` and `workspace_sidebar/dokumen_spa_lo.json` named "Dokumen SPA LO", shown "Master SPBE" by `setup.TERJEMAHAN` (2026-12-17; "Dokumen SPA/LO" before), because migrate's orphan cleanup deletes a name with "/"; `akses.IKON_FITUR` `dokumen_spbe`, `peran.boot` drops the sidebar without it): Pertamina, MOR and an SPBE's owner list; only the SPBE's MOR and System Manager create (`buat`), edit (`ubah`, a Terbuka one of either origin, with a reason; its history in `Riwayat Dokumen SPBE`, shown by Riwayat) and cancel (`batal`, cloud-made or simulated and still Terbuka only) the SPA/LO the gate checks, by Setelan Akses `dokumen_spbe` (view), `dokumen_spbe_ubah` (create, cancel) and `dokumen_spbe_edit` (edit), both Pertamina MOR's alone and locked for every other role (`akses.TANPA_CAKUPAN`, patch `akses_spa_hanya_mor`; Abel 2026-12-16); the same people get a "Simulasi mySAP" button (Abel 2026-12-21, `simulasi`: up to 10 SPA and 10 LO a press, company and truck random from the MOR's Master SPBE, number `SIM/<type>/<yymmdd>/<6 digits>`, valid 3 days, `sumber` "Simulasi mySAP", sent to the gate as CLOUD with `created_by_name` "Simulasi mySAP (<user>)") only for the SPBEs in `dokumen_spbe.SIMULASI_SPBE` (UJBS), `daftar`'s `bisa_simulasi`: a simulated document is a real pass at the gate, so empty that list before go-live and remove the feature once mySAP is connected; refused on the copy; a number already live at any SPBE is refused. `.claude/rules/replikasi.md` (SPBE data), `peran.md`; test `node tools/dokumen_desk.mjs`.
  - Master SPBE (2026-12-17): page `master-spbe` as three sidebar items after Dokumen SPA/LO, in SPBE's and the Dokumen SPA LO sidebar (tile "Master SPBE"): Perusahaan Angkutan, Kendaraan, Awak, each `route_options` `tab`; the same three lists also show as a tab bar on the page (`.fio-tab`; a click pushes `?tab=`, for a phone with the sidebar folded away); the bundle reads `frappe.route_options` or `?tab=`, keeps `?tab=` in the URL and marks its own sidebar item active (Frappe marks by path only, so the three would all match); `public/js/master_spbe.bundle.js`, `bpt/master_spbe.py`; Setelan Akses `dokumen_spbe`, `akses.HALAMAN_FITUR`, `peran.METODE_FITUR` `bpt.master_spbe.`): a MOR's transport companies, vehicles (plate unique per MOR) and crews (of a company, not a truck: any active crew drives any of its company's trucks, Abel 2026-12-17) per MOR, and each truck's RFID tag history (never the EPC; "Tanpa TID" for a tag without one) with Tandai hilang/diganti. Only Pertamina MOR (its own `bpt_mor`) and System Manager write (`boleh_tulis`; buttons only on `daftar`'s `bisa_ubah`); Pertamina, Admin Pertamina and the SPBE roles view; refused on the copy; deactivate by status, no delete. Self-check `bench --site bpt.localhost execute bpt.master_spbe._check` (also the PC helpers `tarik`, `cari`, `daftar_tag`); test `node tools/master_desk.mjs`.
  - SPBE Live (Abel 2026-11-30; SPBE Ujung Berung's own site 2026-12-20, `tata: 'ujb'`, `twin.md`): page `spbe-live`, first in SPBE's sidebar (one SPBE icon, like BPT's: the icon opens it;
    Pertamina and Pertamina MOR get the SPBE icon with SPBE Live, Dokumen SPA/LO, CCTV Gate (`cctv`) and the three Master SPBE items only, `peran.boot`), a simulated SPBE twin behind the map
    of Indonesia (BPT Live's `peta.js`, `jenis` SPBE, no figures), by Setelan Akses `spbe_live` (Pertamina's three, the SPBE
    roles): `.claude/rules/twin.md`, SPBE Live; test `node tools/spbe_live_desk.mjs`. Laporan SPBE (Abel 2026-11-30): its own
    desktop icon and sidebar (`desktop_icon/laporan_spbe.json`, idx 2 beside Laporan; SPBE Live hides every sidebar), page
    `laporan-spbe` (`bpt/spbe_laporan.py`, same switch `spbe_live`, `akses.IKON_FITUR`): a daily PERTA PAS scale recap per SPBE from made-up figures, fixed per
    SPBE and day, nothing stored (DATA CONTOH); `twin.md`, Laporan SPBE. Desk's home groups the tiles under BPT / SPBE / Lainnya
    for a user with both, in mySAP's "My Home" look (Abel 2026-12-20: a greeting, white cards with a line and a figure;
    the figures from `bpt/beranda.py`'s `angka`, each behind its tile's Setelan Akses feature and read through
    `frappe.get_list`, so scoped like its own screen; `brand.md`).
  - Data Kendaraan (Phase 4 Task 3): icon `desktop_icon/data_kendaraan.json`, idx 9 (after SPBE 1, Pengguna 4 and the ERPNext tiles; labelled like its sidebar: Frappe hid it as "Vehicle Data", patch `ikon_data_kendaraan`, Abel 2026-11-16; it replaces the old greyed "Segera Hadir" placeholder `vehicle_data.json`), page `data-kendaraan` (System Manager, Pertamina, Pertamina MOR, and since 2026-11-24 Pemilik SPBE and SPBE User for their own SPBE by Setelan Akses `data_kendaraan`; `spbe.data`, live per SPBE, its vehicles by the SPBE's MOR): `.claude/rules/replikasi.md`, Data Kendaraan page; test `node tools/kendaraan_desk.mjs`.
  - SPBE and BPT look (Abel 2026-12-19, BPT's 2026-12-20): every SPBE and BPT screen (their pages, Dasbor Proses, and the routes under the SPBE, BPT, Laporan, Alokasi, Stasiun and Persediaan sidebars) wears the SAP Fiori Horizon look through `body.bpt-fiori` (`public/js/fiori_spbe.bundle.js`, `public/css/fiori_*.bundle.css`), never Desk home, BPT Live, Pengguna or Developer: `.claude/rules/brand.md`; test `node tools/fiori_desk.mjs`.
  - Workspace `bpt` and 3 number cards.
  - Keep those folders JSON-only; migrate parses every file in them. Editing that JSON by hand:
    `.claude/rules/frappe-json.md`.
- Every Select gets a leading blank option; otherwise a new doc gets the first option server-side.

## The twin

`twin.js` is generated from the standalone demo (`MotionClone/bpt-live/index.html`, not in this repo) by
`tools/port_twin.py`. **PT Sumedang Indah keeps its own twin and line order by choice** (Jesse 2026-10-21; its own
18 stations 2026-10-29: he finds it cleaner, and the Panduan is a guide), `twin14.js`, generated from
`tools/bpt_live_14.html` (file names kept). **PT CIAYUMAJAKUNING GAS (CMG) has its own twin too** (Jesse 2026-11-03),
built from his hand drawing of BPT Ciayu: `twin_cym.js` (file names kept from its first code, CYM), generated from
`tools/bpt_live_cym.html` by `tools/port_twin_cym.py`. BPT Petras Ujung Berung (UJB) has its own, its workshop from
the official site plan, `twin_ujb.js` from `tools/bpt_live_ujb.html` by `tools/port_twin_ujb.py` (Jesse 2026-11-17); its tabung
go from one truck through stations 1..14 in order to the other, carried by hand where no conveyor joins two (Abel 2026-12-09, `twin.md`). With 2 or more BPTs the page opens on a map of Indonesia, then a MOR, then a BPT.
Mount API, the map, the Desk layout, caching and the conveyor, operator and display rules: `.claude/rules/twin.md`.

Jesse's layout rules:
- **Sites and stations.** Sample BPTs, one company each (`setup.SITUS`): eight base ones, one per Pertamina MOR, MOR 1 PT
  Mebidangro Gas (MBD), 2 PT Patungraya Gas (PTR), 3 PT Sumedang Indah (SMD, the original), 4 PT Kedungsepur Gas (KDS),
  5 PT Gerbangkertosusila Gas (GKS), 6 PT Mahakam Gas (MHK), 7 PT Mamminasata Gas (MMS), 8 PT Ambon Manise Gas (AMB).
  Plus three small ones per MOR (Abel 2026-11-09, `bagian` 0.20-0.30, no demo users): MOR 3's are registered
  BPTs named as in `terdaftar.json` (PT BUDI GAS UTAMA, PT ADHI PETROGAS SARANA, PT ANDALAS KRISNA UTAMA), so they
  replace their map copies; the others are invented. MOR 3 also has PT CIAYUMAJAKUNING GAS (CMG, Kab. Cirebon,
  registered too; Abel 2026-11-12, SenSen presents to it) on Jesse's 22-station layout and twin from his drawing of BPT
  Ciayu (2026-11-03, the CYM site before the 2026-11-17 merge), and BPT Petras Ujung Berung (UJB, Jesse
  2026-11-17, registered as PT PATRA TRADING UJUNG BERUNG, `terdaftar`) on its own 14-station layout and twin from
  the official "Peta Luasan Area Retester": 34 BPTs. `_check_seed` asserts 4 per MOR,
  MOR 3 six. Then every other registered BPT with a location (Abel 2026-12-09, `setup._situs_terdaftar`, generated from
  `terdaftar.json`): 87 small sample BPTs under their registered names (`bagian` 0.10-0.20 fixed per name, the default 19
  stations, codes by the map copies' `kodeDari` rule, seeds 100+, no demo users), so every map pin has records and takes
  its registered Alokasi row; 121 BPTs. Two sample SPBEs: SPBE Ujung Berung (UJBS, Kota Bandung, MOR 3, Abel 2026-12-20: at its real location, no demo users, SPBE Live draws its own site for it, `twin.md`) and (Jesse 2026-10-30) PT Chunur (CNR, Kab. Cianjur, MOR 3; PT Tampomas Elpiji, TPM, Kab. Sumedang until Abel 2026-12-09, patch `spbe_chunur`, accounts untouched; its owner and operator are seeded only on a dev site with `bpt_demo_sandi`, on the demo our team makes them by hand; the patch keeps a renamed site's Company abbreviation TPM while a new seed makes CNR; SMD's owner's other PT, target 10,000, no gudang),
  8 stations (`setup.STATIONS_SPBE`, the standalone SPBE Live's; Desk's SPBE Live does not read them yet), keys `KUNCI_SPBE` (bongkar, cek_kosong, isi, cek_isi, koreksi,
  bocor, seal_cap, muat), kept out of `TATA` and `KUNCI_NAMA`.
  The 19 stations (`setup.STATIONS`): Panduan BPT 2025 §7's 18 plus the seal tape, split out of §7.18 (Jesse
  2026-10-29), on the twin's existing building (`standard_relayout.md` predates the seal tape):
  1 Membongkar dan Memuat Tabung, 2 Seleksi, 3 Evakuasi Gas, 4 Leakage Test, 5 Pelepasan Valve, 6 Test Valve Awal
  (bench, off the line), 7 Perbaikan Handguard dan Footring, 8 Functional Test (CAM 1), 9 Sandblasting, 10 Tebal Plat,
  11 Bagian Dalam, 12 Penimbangan (PERTA PAS, CAM 2), 13 Plat Balancer (gudang las), 14 Stamping, 15 Pengecatan dan
  Penyablonan, 16 Seal Tape Valve (two bench machines in the ruang ganti, off the line, shared with the lockers, as at
  Sumedang Indah; Manual, 2 operators), 17 Pasangan Valve, 18 Leakage Test Akhir, 19 Penimbangan Akhir · Uji Kualitas
  Cat. The 19-station twin is the default BPT look (Jesse 2026-10-29).
  SMD has its own 18 stations in its own order (`setup.STATIONS_SMD`; layout and operators: `.claude/rules/twin.md`):
  1 Pengosongan Gas, 2 Uji Kebocoran, 3 Functional Test, 4 Cek Fisik, 5 Cek Berat (does the seleksi), 6 Plat + Las,
  7 Stamping, 8 Lepas Katup, 9 Uji Katup, 10 Seal Tape Katup, 11 Sandblast, 12 Tebal Plat, 13 Cek Bagian Dalam,
  14 Cat Ulang, 15 Pasang Katup, 16 Uji Kebocoran Ulang, 17 Tebal Cat (1 in 20), 18 Timbang Akhir.
  CMG has its own 22 in §7's order on Jesse's drawing (`setup.STATIONS_CMG`, new keys `bersih`, `anneal` (16, R4 only),
  `sablon`; stations and layout: `.claude/rules/twin.md`), UJB its own 14 (`setup.STATIONS_UJB`, the
  site plan's names: 1 Bongkar Muat Tabung, 2 Seleksi Tabung, 3 Evakuasi Tabung, 4 Leak Test Awal, 5 Open Valve, 6 Test
  Valve, 7 Functional Test (CAM 1), 8 Sandblasting, 9 Penimbangan (CAM 2), 10 Las, 11 Stamping, 12 Paint Booth, 13 Close
  Valve, 14 Leak Test Akhir; no Handguard press, Tebal Plat, Bagian Dalam, Seal Tape or final weighing; layout:
  `.claude/rules/twin.md`). Every BPT made by `pasang_situs`
  (the seed, the Bengkel page) gets its code's layout, the default 19 unless its code is in `setup.TATA`.
- **What is real.** The cylinders on the conveyors are simulated. Plant, stations, status and daily totals come from records.

## Tools (`tools/`)

Playwright and sim scripts; what each one checks and needs (the Chromium build, the bench path, `bench start`):
`.claude/rules/tools.md`. The two-site replication test (`ca_dev.sh`, `gerbang_dev.py`, `e2e_salinan.sh`, twelve checks (no check 8 since 2026-11-17),
the cloud's owner accounts as check 9, the Bengkel page as check 10, SPBE data from a fake PC SPBE as check 11, the SPK push as check 12 and a fake PC BPT's retest and photos as check 13) runs on `cloud.localhost` and `onprem.localhost`, never bpt.localhost. `/run-checks` picks the ones a change needs.
P4's nginx mTLS gate (`ca_replikasi.sh`, `nginx_lokal.sh`, `uji_gerbang.sh`, `GERBANG=nginx` for `e2e_salinan.sh`, `deploy/nginx/`) is in `.claude/rules/tools.md`; its droplet installer and runbook: `deploy/droplet/README.md` ("Gerbang replikasi").
The device CA and the device host's local tests (`ca_perangkat.sh`, `uji_ca_perangkat.sh`, `uji_gerbang_perangkat.sh`) are in `.claude/rules/tools.md`; the CA ceremony: `deploy/droplet/README.md` ("CA perangkat").
Site PCs (Phase 2): `tools/pc_tiruan.py` (a fake PC: activate, lapor, renew), `tools/uji_perangkat.sh` (activation, renewal and revoke through the real device host) and `spbe_tiruan.py` (a PC SPBE's batch), in `.claude/rules/tools.md`.

## Status (2026-10-16; delete when done)

0. **Switch to Panduan BPT 2025 (Jesse approved the twin 2026-10-20).** Code, port (`twintest` passes), CLAUDE.md
   and the removal of `kembar_*`/`hapus_bpt` are done; backup `20261020_220215-bpt_localhost-database.sql.gz`.
   Done 2026-10-29 for the 7 other BPTs: their 14-station sample data was wiped and reseeded on the 18 stations,
   dated 10–16 Oct like SMD's (backup `20261029_212250-bpt_localhost-database.sql.gz`), then reseeded again the same
   day on the 19 (seal tape at 16; backup `20261029_232849-bpt_localhost-database.sql.gz`). SMD's own 18 stations
   (Jesse 2026-10-29) are in the code and its twin; backup `20261030_003115-bpt_localhost-database.sql.gz` taken.
   Done 2026-11-17 on bpt.localhost with the merge of main: SMD wiped and reseeded on its own 18, the old CYM site
   deleted for Abel's CMG (on Ciayu's 22-station twin), Abel's 25 small BPTs seeded on 19, all dated 10–16 Oct;
   `_check_seed` passes for every site (backup before: `20261117_134349-bpt_localhost-database.sql.gz`). Keep
   `twin14.js`: it is SMD's own twin, not a leftover.
   **Merge of main into feat/bpt-ciayu (2026-11-17)**: after `migrate`, wipe and reseed onto their layouts every
   sample BPT that has stations of another one (Abel's 25 small BPTs and any of the base eight seeded on main's 18
   stations: `_check_seed` names them), and the old CYM site (Plant Floor/Company "PT Ciayumajakuning Gas", stations
   `CYM-NN`, its Alokasi row) before the CMG one is seeded: `seed_demo` would otherwise find the Company by its
   case-folded name and keep code CYM, which no `TATA` or `TWIN_SENDIRI` entry names any more. Jesse runs the wipes.

1. **Jesse:**
   - Done 2026-10-16: site created, setup wizard completed, `seed_demo` run, migrate and build clean.
   - Add `127.0.0.1 bpt.localhost` to `/etc/hosts` (sudo). Node can't resolve `*.localhost` on macOS, so socket.io's
     auth fetch fails ("Unauthorized: TypeError: fetch failed") and the twin gets no live updates.
   - Done 2026-10-16: the Asisten BPT key, a workspace-scoped key, is in site config. Set a spend limit on that
     workspace in the Anthropic Console if you haven't.
2. **Then:**
   - Playwright checks in Desk:
     - the BPT icon opens BPT Live;
     - renaming a Workstation, or setting it to Problem, updates the twin live;
     - the KPIs equal the Retest Tabung counts;
     - leaving and coming back 5 times keeps one WebGL context;
     - no CSS bleeds into Desk;
     - `git -C ~/Desktop/autoerp-main status` stays clean.
   - Asisten BPT:
     - Done 2026-10-16: `_check`, including the reports, passes; real questions and a real report work on Haiku 5.5,
       with the prompt cache reading.
     - Jesse opens a downloaded `.pptx` in PowerPoint or Keynote to confirm the pie colours. macOS Quick Look draws pies
       in one colour.
     - Done 2026-10-16: `tools/asisten_desk.mjs` passes as Administrator and as `operator@sumedang.test`.
     - Jesse tests the Gemini Live voice (the wave button, a right ⌥ tap, and "Halo Perta" after registering a voice in the header mic button's modal) by hand in Chrome.
3. **Optional:**
   - Re-render both videos; they show the twin from before the audit fixes.
   - Replace the `autoerp-main` worktree with an independent clone of `main`.
   - Done 2026-10-21: pushed to https://github.com/delta-anugrah/bpt (private, `origin`). Push again only when asked.

History: the approved plan is `~/.claude/plans/https-www-youtube-com-watch-v-cv5rsflfps-unified-waterfall.md`.
