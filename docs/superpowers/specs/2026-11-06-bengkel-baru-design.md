# Bengkel Baru: register a BPT, its owner and its machine from Desk (cloud)

> Superseded for machines by Phase 2 (site PCs): a machine key and "Ganti kunci" no longer exist on the cloud. See
> `.claude/rules/bengkel.md` (Tambah PC, Cabut) and `docs/superpowers/specs/2026-11-14-kontrak-perangkat-v1.md`.
>
> Update 2026-12-20: "QR + OTP" below now holds only where `akun.perlu_otp` asks for it. On the cloud an owner signs in
> by password alone unless Setelan Akses `otp` is on for its role (`.claude/rules/replikasi.md`, Accounts per mode and 2FA).

Date: 2026-11-06. Owner: Abel. Status: design approved in chat (Abel 2026-11-06), this document awaiting review.

## Why

After deploy, our team never goes into the server's terminal again: the terminal is only for `make setup-*`
(Abel 2026-11-06, memory `semua-dari-ui-setelah-setup`). Today three routine jobs on the cloud are bench only:

- a new bengkel's Company, gudang, Plant Floor and 18 Workstations exist only through the sample path
  `setup._pastikan_situs` + `_seed_situs` (DATA CONTOH);
- its owner (Pemilik BPT) exists only through `make setup-cloud`'s CSV (`pasang.cloud`) or by hand in Desk plus
  `akun.reset_otp` on the bench;
- its machine account only through `bench execute bpt.mesin.buat_mesin` (key written to a file on the server).

Success: our Administrator (or the developer, a System Manager) signs in to the cloud, opens one screen, fills one
form, and hands the owner a temporary password and the machine its key. The owner then signs in (QR + OTP),
changes the password and creates its operators on the existing `pengguna-bengkel` screen. No terminal at any step.

## Goals

1. **Register a bengkel** (one form): PT name, abbreviation, BPT code, MOR, location (map coordinates), package
   Pro/Max. Creates the Company (no accounting, one gudang: `setup._tanpa_akuntansi`, `stok.ensure_masters`), the
   Plant Floor and the 18 Workstations of `setup.STATIONS`.
2. **Owner account**: name and e-mail. A temporary password is shown once; at the first sign-in the owner scans
   the OTP QR on /login and changes the password (the existing `akun` machinery: marker, 24 h, `ganti_sandi`).
3. **Machine account**: replaces bench-only `bpt.mesin.buat_mesin` for routine use. The key (`key:secret`) is shown
   and downloadable once; a "Ganti kunci" button rotates it (old key dies at once).
4. **Bengkel list**: per bengkel its package, owner, machines and when each machine last sent, with actions:
   reset the owner's OTP (new temporary password shown once), deactivate.

## Non-goals

- Deleting a bengkel (records replicate to Pertamina's copy; deletion would hit the copy's archive brake and is a
  contract question, memory `keputusan-hapus-jadi-arsip`).
- Changing a BPT code (machine e-mails, Workstation names and the twin all derive from it).
- Changing the owner's operators (the owner does that on `pengguna-bengkel`).
- Anything on the on-prem copy (mode salinan): Pertamina's side has its own Admin Pertamina screen.
- Sample data: the new bengkel gets no retests, stock or DOs (`bpt_data_contoh` 0).

## Anti-goals (a failure even if it works)

- A secret (temporary password, API secret) in a log, an Error Log row, boot, an e-mail or the URL. Shown once in
  the response, then gone.
- An error dialog on a kept screen, or a broken `boot` (CLAUDE.md rules).
- A second, diverging copy of the setup logic: the screen and `seed_demo` must create a BPT through the same code.
- A new way around the tenant scope or the token gate (`leak-hunter` must pass): the screen must not let a System
  Manager mint an account with a role this mode forbids, or a machine for another BPT.
- Touching the Palm Mill (sawit) bench, sites or droplet config.

## Constraints

- Mode **sumber only** (the cloud), like `pengguna-bengkel` is: `blokir.HALAMAN_MODE` gets the new page with
  `"sumber"`. In tunggal and salinan the page is blocked and every method refuses (`mode() == "sumber"`, a typo
  closes it). Checks fake the cloud with `replikasi.konfig_uji`, like `akun_pemilik._check`.
- Caller: Administrator or a user whose own Has Role rows hold System Manager (`akun.peran_user`, never
  `frappe.get_roles`). On the cloud both already sign in only with a verified OTP (`akun.cek_login`), and their
  tokens are refused (`auth.saring_token`), so every call is a cookie session with OTP behind it.
- Indonesian UI, no `__()`. Names, BPT code and abbreviation pass `utils.nama_aman`'s rule (no `` < > " ' & ` ``):
  BPT Live draws them into innerHTML; no `<`/`>` in any replicated field (the copy stops on one).
- One BPT per company (`stok.tutup_hari`, gudang). The Plant Floor is named after the PT, as the seed does
  (`pf == company`).
- Writes go through documents (doc_events), so the change log records the Plant Floor and the Workstations and the
  copy receives them. Any `db.set_value`/SQL on a replicated DocType calls `log.catat` and gets a
  `log.TULIS_TERCATAT` entry.
- `hooks.py` edits need a `bench start` restart (CLAUDE.md); DocType/page JSON is hand-edited with `modified`
  bumped (no developer_mode).
- Code style: `.claude/rules/code-style.md` (Indonesian names, English docstrings, UPPER_CASE tables, a `_check`).

## Decided (Abel, in chat 2026-11-06)

- One Administrator screen on the cloud with three parts: bengkel, owner, machine; plus the bengkel list.
- Owner: name and e-mail; temporary password shown once; first sign-in changes it and scans the OTP QR. The owner
  makes its own operators afterwards.
- Machine: key shown/downloaded once; "Ganti kunci".
- List columns/actions: package, owner, machine last sent, reset OTP, deactivate.
- Out: deleting a bengkel, changing a BPT code.

## How it works

### Server: `bpt/bengkel.py` (new module)

Docstring says what it is for and why (the rule above). Whitelisted methods, each starting with `_jaga(aksi)`
(mode sumber, caller System Manager by own Has Role rows or Administrator, else `akun._tidak`'s generic refusal
with the reason in `logs/bpt.akun.log`):

| Method | HTTP | Does |
| --- | --- | --- |
| `daftar()` | GET | Every bengkel: Company (abbr, `bpt_paket`), its Plant Floor (code, MOR, coordinates), owner(s) (e-mail, name, enabled, enrolled or not, temporary password pending), machines (e-mail, name, enabled, last sent), counts of operators. Also whether machine ingestion is switched on (`bpt_mesin`, `bpt_mesin_gerbang` set; values never sent). |
| `buat_bengkel(nama_pt, singkatan, kode, mor, lintang, bujur, paket, kota="", wilayah="")` | POST | Validates, then creates Company + gudang + Plant Floor + 18 Workstations in one transaction (below). Returns the new Plant Floor. |
| `buat_pemilik(plant_floor, email, nama)` | POST | New System User with exactly Pemilik BPT, no welcome mail, `peran.atur(user, company)`, then `akun.beri_sandi_sementara`. Returns the password once. Refuses an existing e-mail (same oracle as the owner screen, accepted: only System Managers reach it). |
| `reset_pemilik(email)` | POST | `akun.reset_otp(email)` for an owner of a BPT company (target judged: own Has Role rows ⊆ {Pemilik BPT, Paket Max}, holds Pemilik BPT, exactly one Company permission). Returns the new temporary password once. |
| `buat_mesin(plant_floor, nama)` | POST | Creates a machine account (shared core with the bench `mesin.buat_mesin`, below). Returns `key:secret` once. |
| `ganti_kunci(email)` | POST | Rotates a machine's key (same core; target must be exactly `{Mesin BPT}` with a `bpt_mesin_bpt`). Returns the new `key:secret` once. |
| `aktifkan(company, aktif)` | POST | Deactivate / reactivate a bengkel (see below). |

Every method that returns a secret runs under `akun._tertutup` (rollback, class name only in the log, 417 "Gagal
memproses", never `frappe.log_error`) and writes one `akun.audit` line `bengkel:<aksi>` with the target and
company, never a secret. Parameters named so Frappe's log sanitiser has nothing to mask (no secret goes in).

**Shared BPT creation (no second copy).** Split `setup._pastikan_situs` + the Workstation loop of `_seed_situs`
into one function (proposed `bengkel.pasang_situs(s, contoh: bool)` or kept in `setup`, builder's call) that both
`seed_demo` and `buat_bengkel` call. `contoh` sets `bpt_data_contoh`. Output for the seed must stay byte-for-byte
what it is today (`setup._check_seed` passes unchanged).

**Validation of `buat_bengkel`** (each a short Indonesian `frappe.throw`, shown inline on the form, not as a
dialog):

- `nama_pt` 1-140, no HTML characters, no Company or Plant Floor of that name yet; a typed name matching a
  registered PT is refused (answer A below).
- `singkatan` 2-5 uppercase letters/digits (my call; ERPNext's abbr feeds the gudang name "Gudang BPT - X"),
  unique among Company abbr.
- `kode` same shape, unique among `Plant Floor.bpt_kode`; default in the form = `singkatan` (the seed uses the
  same value for both).
- `mor` one of `peran.MOR`; `lintang` -11..6 and `bujur` 95..141 (Indonesia's box, my call); `paket` Pro or Max.
- `kota`, `wilayah` optional text (the Plant Floor has them; the map's label uses them).
- `bpt_target_harian` 2000 and `bpt_operator_keliling` 0 like the seed (my call; editable later in the Plant Floor
  form by Administrator).

After the inserts `peran.ubah` (Plant Floor doc_event) gives the BPT its Alokasi row; on the cloud its figures stay
zero until the copy pushes them (§6.6). The copy receives the Plant Floor and the Workstations on its next pull;
`salinan.terapkan` runs `peran.sinkron` + `alokasi.sinkron` there.

**Machine core.** Refactor `mesin.buat_mesin` into a core that creates or rotates the account and returns
`(email, key, secret)` without writing a file, plus the existing bench wrapper that writes `keluar` 0600 (kept for
`tools/` and checks; its behaviour and refusals unchanged). The screen's `buat_mesin` refuses an existing e-mail
(no silent rotation from "Buat"); rotation only via `ganti_kunci`. Machine IP lists and the gate secret stay in site
config (set at server setup); the list shows whether ingestion is on, so a team member sees a machine that cannot
send yet.

**Last sent.** Per machine: the newest `creation` of a Retest Tabung whose `id_mesin` starts with `<email>:`
(indexed: `bpt_mesin_pf_creation` covers `plant_floor, creation`; query per BPT, then match the prefix). Shown as a
date-time, "belum pernah" when none.

**Deactivate**: sets `Plant Floor.bpt_nonaktif` (Abel's answer B below) and disables every account of the company
(owner, operators, machines: `enabled` 0, sessions ended, machine keys stop working because a disabled user fails
auth). Records, the Plant Floor and the Workstations stay, so BPT Live and Pertamina's copy keep the history, with
a "Nonaktif" marker. Reactivate clears the field and re-enables owner and machines only, and only those the
deactivation switched off (`User.bpt_nonaktif_bengkel`; one disabled on purpose before stays off, leak hunt
2026-11-06); operators stay disabled until the owner turns them back on. The package
(`Company.bpt_paket`) is edited in the list (Pro/Max select) and saves through the Company document, so
`peran.ubah` re-scopes Paket Max as today.

### Client: page `bengkel` (new)

- Page `bengkel` (route `/desk/bengkel`, title "Bengkel"), role System Manager, `public/js/bengkel.bundle.js`, mode
  sumber only (`blokir.HALAMAN_MODE`). Reached from a "Bengkel" link in the Pengguna sidebar for System Managers on
  the cloud, or its own desktop icon (builder's call; `_pengguna_terlihat` today hides the Pengguna icon from anyone
  without Pemilik BPT on the cloud, so that rule needs extending either way). The `/blokir-access` skill covers the
  allow-lists (`HALAMAN_BOLEH`, `METODE_BOLEH` if needed).
- Layout follows `pengguna.bundle.js` (same look, theme tokens): a list (table) of bengkel; button "Bengkel Baru"
  opens a dialog with the form; each row has "Tambah Pemilik" (when none), "Reset OTP Pemilik", "Tambah Mesin",
  "Ganti kunci" per machine, the package select, "Nonaktifkan"/"Aktifkan" (with a confirm).
- After "Bengkel Baru" succeeds the dialog moves straight on to the owner step, then the machine step (each
  skippable), so one sitting gives everything the bengkel needs.
- A secret appears in a non-dismiss-by-accident dialog: the value, a copy button, for a machine a download button
  (`.txt` built client-side from the response, never fetched again), and the line "Simpan sekarang, tidak
  ditampilkan lagi" (`pasang.KOP_RAHASIA`). Closing clears it from memory.
- Errors from validation come back as messages the bundle writes under the field (no `frappe.msgprint` dialog).
  Names are written with `textContent`/escaped.

### Checks

- `bpt.bengkel._check` (faked cloud through `konfig_uji`, rolled back; Company insert included): every refusal
  (mode tunggal/salinan/typo, Guest, an owner, an operator, a Pertamina-less cloud user, bad inputs incl. HTML
  characters and duplicate abbr/code/name), a full create (Company, gudang, Plant Floor with `bpt_data_contoh` 0,
  18 Workstations, Alokasi row, change-log rows for the Plant Floor and Workstations), owner create + `peran.atur`
  scope + marker, reset, machine create/rotate (old key gone), deactivate/reactivate, no secret in
  `bpt.akun.log` or Error Log. Add it to CLAUDE.md's Commands and `/run-checks`.
- `setup._check_seed` unchanged (the refactor must not change the seed).
- `mesin._check` still passes (bench wrapper unchanged).
- `blokir._check` (page blocked outside sumber), `peran._check`, `leak-hunter` on the diff.
- Browser: `tools/e2e_salinan.sh` gets a check (or an extension of check 9): on cloud.localhost create a bengkel
  from the screen, its owner signs in by QR + OTP and makes an operator, a machine posts with the shown key
  (`tools/mesin_tiruan.py`), the copy receives the Plant Floor, stations and the retest. Plus a Desk crawl of the
  page with no dialog and no 4xx/5xx.

### Docs to update

CLAUDE.md (App map, Commands), `.claude/rules/replikasi.md` (owner and machine sections: the UI path),
`.claude/rules/blokir.md` (new page in `HALAMAN_MODE`), `.claude/rules/peran.md` (who may create owners),
`docs/deploy-prep.md` (onboarding a bengkel now via the screen), README if it lists bench commands for this.
Run `docs-sync` after.

## Left to the builder

- Module/function names beyond those above, where the shared BPT creation lives, page JSON details.
- Exact table layout and wording of the screen within the rules above.
- Whether the bengkel list paginates (8 sample + pilot BPTs today; 600 is the ceiling).
- How the e2e check is split.

## Calls I made (Abel to check while reading)

1. Abbreviation and BPT code: 2-5 uppercase letters/digits, code defaults to the abbreviation.
2. Coordinates limited to Indonesia's box (lat -11..6, lon 95..141).
3. New BPT gets target 2000/day and 0 roaming operators like the seed; kota/wilayah optional.
4. Machine IP lists and the gate secret stay in site config (server setup), not on the screen.
5. "Buat mesin" never rotates an existing machine silently; only "Ganti kunci" does.
6. Deactivate disables every account of the bengkel and keeps all data; reactivate brings back owner and machines,
   operators stay off for the owner to decide. (Open: see "Waiting for Abel".)
7. Stock closing (`stok.tutup_kemarin`/`tutup_hari`) skips a Plant Floor with `bpt_data_contoh` 0: its consumable
   issue uses sample rates (`PEMAKAIAN`) and would fail every day on an empty gudang, with an Error Log row each
   time (`stok.py` ~123, 147-161). Real stock input is a later feature.
8. BPT Live's map copies (`denganSalinan`, `bpt_live.bundle.js` 44-54) take their template only from sample BPTs
   (`bpt_data_contoh` 1), so a real bengkel's figures never appear, scaled, under another company's name.
9. One owner per bengkel: `buat_pemilik` refuses a company that already has an enabled Pemilik BPT; a lost phone or
   a new person goes through "Reset OTP Pemilik" (or deactivate the old owner first).
10. Who runs the screen: any System Manager on the cloud (the developer made by `make setup-cloud`), Administrator
    too. The Pengguna/Bengkel icon rule (`blokir._pengguna_terlihat`) is extended to show the Bengkel page to System
    Managers on the cloud; the e2e check signs in as the developer.
11. Per-machine IP lists (`bpt_mesin_ip`) are optional (`docs/deploy-prep.md`); the cloud runs on the shared gate
    secret and nginx's `mesin.<domain>` block. A machine with no IP entry needs no terminal step.

## Answered by Abel (2026-11-06, after the builder check)

- **A. Name: both ways.** The form offers Pertamina's registered list (`bpt/terdaftar.json`, ~113 PTs, sent by the
  server like `api.peta` does, never in a bundle) as a searchable pick that pre-fills name, MOR, kota/wilayah and
  coordinates, or a typed name for a PT not on the list. If a typed name matches a registered PT, or an existing
  Company/Plant Floor, it is refused with "PT ini sudah ada di daftar, pilih dari daftar." (resp. "sudah
  terdaftar sebagai bengkel"). Matching is the same fold `alokasi.sinkron` and `denganSalinan` use (upper-case,
  spaces trimmed and collapsed; builder confirms the exact rule there and shares one helper), so a pick and a
  match always land on the same Alokasi row and the map shows one dot. A picked PT is stored under exactly the
  registered spelling.
- **B. Deactivated stays visible, marked.** New field `Plant Floor.bpt_nonaktif` (Check, permlevel 1, written only
  by `bengkel.aktifkan` through the document so the change log records it; classified `field` in `skema` so the
  copy shows it too). It is the stored state behind "Aktifkan" (call 6). Marker "Nonaktif" on: the Bengkel list,
  BPT Live's map dot and the BPT's header in the twin, the Alokasi grid (a column), Laporan's BPT filter label.
  Data stays in every view. While set, `akun_pemilik.simpan_user` refuses to enable an operator of that company
  and `mesin.kirim` refuses its machines (besides the disabled users), so nothing comes back by another door.
- **C. Owner's first password: random by default, or typed by our team.** `akun.beri_sandi_sementara(email,
  pwd=None)` takes an optional typed password, judged by `akun.sandi_lemah` (at least 10 characters, zxcvbn score
  rule), still the temporary password: marker, 24 h, must change at first sign-in, QR bound to it
  (`ikat_sandi`). The typed value is sent once in the POST body (field named `pwd_*` so Frappe's sanitiser masks
  it), never echoed back or logged. The same choice is offered on "Reset OTP Pemilik".
