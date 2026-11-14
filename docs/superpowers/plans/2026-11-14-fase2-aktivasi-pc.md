# Phase 2, PC activation: Perangkat Lokasi, aktivasi, renewal, revoke and alarm (Implementation Plan)

> **Status: done (v0.0.30).** Docs: `.claude/rules/replikasi.md` (Site PCs), `.claude/rules/bengkel.md`, contract
> `docs/superpowers/specs/2026-11-14-kontrak-perangkat-v1.md` (section 11, changes after freeze).

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Our team adds a site PC on the Bengkel page ("Tambah PC", jenis Mesin or SPBE), gets a one-time code shown
once as QR and text, the PC activates itself with that code and a CSR and receives its own token and a 90-day client
certificate, then reports every 60 s, renews from 30 days before expiry, and can be revoked at once ("Cabut").

**Architecture:** One new DocType `Perangkat Lokasi` (one row per PC, not replicated) and one module `bpt/perangkat.py`
that replaces Phase 1's stubs: `tambah`/`cabut` (System Manager, Bengkel page), `aktivasi` (Guest, code + CSR, signs
with the device intermediate `bpt_ca_perangkat` through `cryptography`), `lapor`/`perpanjang` (the PC's own token and
certificate) and `jaga(jenis)`, the device check every device method runs first. The token gate
(`auth._saring_mesin`) learns the second PC role `Gate SPBE` and the two shared methods. In mode sumber
`mesin.kirim` requires an Aktif PC row, so the cloud's key-only machines (Bengkel "Tambah Mesin" / "Ganti kunci") are
retired and the two-site tests move to PCs. A cron job every 5 minutes raises Notification Logs for stale or
backlogged PCs.

**Tech Stack:** Frappe app `bpt` (Python 3.14), `cryptography` 46.0.7 (bench env, already installed: checked
2026-11-14), Frappe's `frappe.twofactor.get_qr_svg_code` (pyqrcode, already used by `akun._qr_login`) for the QR,
Redis counters, nginx harness of Phase 1 (`tools/nginx_lokal.sh --perangkat`, port 8445), Playwright (check 10 of
`tools/e2e_salinan.sh`).

**Spec:** `docs/superpowers/specs/2026-11-14-kontrak-perangkat-v1.md` (authoritative: shapes, codes, texts, limits),
master plan `docs/superpowers/plans/2026-11-14-integrasi-lokasi-cloud.md` (Phase 2, Global Constraints, Review Focus 2,
3, 5), Phase 1 plan `docs/superpowers/plans/2026-11-14-fase1-fondasi-cloud.md` ("Decisions fixed here": assumed done).

## Global Constraints

- Contract wins over the master plan wherever they differ (no `X-BPT-Sidik` header; `aktivasi` takes `jenis`; fields
  `sidik_lama`, `sidik_lama_sampai`, `tertua`, `karantina`; names `PL-.#####`; `lapor` answers `waktu_server`).
- Activation code: 12 Crockford base32 characters (60 bits, `secrets`), shown as `XXXX-XXXX-XXXX`, stored only as
  lowercase hex SHA-256 of the normalised 12 characters, valid 30 minutes, single use, bound to one row (site + jenis).
- Leaf certificate: CN = row name, 90 days, `notBefore` = now - 5 min, `basicConstraints CA:FALSE` (critical),
  `keyUsage digitalSignature` (critical), `extendedKeyUsage clientAuth`, SKI and AKI (Python 3.13+ refuses a chain
  without AKI). CSR key EC P-256, or RSA 3072 or 4096; subject and extensions ignored; signature must verify.
- `bpt_ca_perangkat`: path of a 0600 PEM (PKCS#8 intermediate key, intermediate cert, root cert). Group- or
  world-readable, missing or unparseable: `aktivasi` and `perpanjang` answer 503 `Aktivasi belum tersedia.`.
- Never in a log, an audit line, an error or the form dict that Frappe may store: the code, the CSR, a key, the API
  secret. Device methods empty `frappe.local.form_dict` first (the `mesin.kirim` pattern).
- Every refusal of a device request: 403 `Ditolak. ID <16 hex>` through `replikasi.tolak_terbatas("perangkat:<alasan>")`.
- Modes: `aktivasi`, `lapor`, `perpanjang`, `tambah`, `cabut` and the alarm work in mode `sumber` only. `mesin.kirim`
  keeps today's behaviour in `tunggal` (no device check). `salinan` refuses everything (unchanged).
- bpt code: `.claude/rules/code-style.md` (tabs, Indonesian names, English comments, UPPER_CASE tables, `_check()` per
  guarding module, Conventional Commits). DocType JSON by hand: `.claude/rules/frappe-json.md` (1-space indent, leading
  blank Select option, bump `modified`).
- Agent commands: one simple command per shell call; no `$(...)`, backticks, loops or subshells; no `rm -rf`; bench
  commands from cwd `/Users/nexiomacbookpro/Desktop/Projects/pertamina/bpt-bench` (a separate `cd` call first); scratch
  folders from a separate `mktemp -d` call. Sites: `bpt.localhost` (tunggal), `cloud.localhost` (sumber),
  `onprem.localhost` (salinan). Never touch `~/Desktop/frappe-bench`, `~/Desktop/autoerp`, `pks.localhost`,
  `autoerp.localhost`, the crontab. No `developer_mode` on bpt.localhost.
- After editing `bpt/hooks.py`: restart `bench start` (`make dev` from the repo) and `clear-cache` on every site tested.
- No em dashes anywhere. No AI attribution in commits. `__version__` becomes `0.0.30` (Task 2.4).
- Branch `feat/perangkat-aktivasi`, created from `feat/perangkat-gerbang` (Phase 1).

## Decisions fixed here (later phases rely on them)

| What | Value |
|---|---|
| A PC's site | `Perangkat Lokasi.plant_floor` (Link Plant Floor, required) for **both** jenis in Phase 2: the bengkel row the PC was added on. Task 4.2 adds `spbe` (Link SPBE) and `spbe.kirim` then requires it (`perangkat:spbe` when empty); a PC SPBE's data never takes its BPT from `plant_floor` |
| PC accounts | Website User, no password, exactly one role: `Mesin BPT` (jenis Mesin) or `Gate SPBE` (jenis SPBE); e-mail `mesin-<kode>-<row slug>@mesin.invalid` / `spbe-<kode>-<row slug>@mesin.invalid` (e.g. `mesin-smd-pl-00012@mesin.invalid`), `User.bpt_mesin_bpt` = `plant_floor` for both, made by `mesin.siapkan_mesin(plant_floor, nama, rotasi=False, peran=...)` |
| Role table | `perangkat.METODE_PERAN = {"Mesin BPT": ("bpt.mesin.kirim", "bpt.perangkat.lapor", "bpt.perangkat.perpanjang"), "Gate SPBE": ("bpt.spbe.kirim", "bpt.perangkat.lapor", "bpt.perangkat.perpanjang")}`; `perangkat.pengguna_pc(user)` = its own Has Role rows are exactly one of those keys |
| Device check | `perangkat.jaga(jenis: str | None) -> frappe._dict` first in `mesin.kirim` (mode sumber only, jenis `Mesin`), `spbe.kirim` (jenis `SPBE`; Phase 4 keeps the call), `lapor` and `perpanjang` (None). Audit reasons `perangkat:mode`, `tidak-ada`, `status`, `jenis`, `sidik`, `nonaktif` (the row's Plant Floor `bpt_nonaktif`) |
| Key-only machines on the cloud | refused in mode sumber (`perangkat:tidak-ada`). Bengkel's `buat_mesin` / `ganti_kunci` and their buttons are deleted; `mesin.buat_mesin` (bench) refuses mode sumber ("Di cloud pakai Tambah PC di halaman Bengkel."). Rotating a PC = Cabut + Tambah PC |
| QR | server side: `tambah` returns `qr` = base64 SVG from `frappe.twofactor.get_qr_svg_code(kode_berstrip)`, the bundle draws it as `<img src="data:image/svg+xml;base64,...">` after checking `^[A-Za-z0-9+/=]+$` (the `bpt_login.bundle.js` pattern). No new JS library |
| Temporary refusal codes | `mesin.SEMENTARA = ("batas-harian", "bentrok", "waktu-depan")`; `waktu-depan` = `waktu_baca` more than `MENIT_MAJU` (5) minutes ahead, never permanent. Older than 30 days, or a date Python cannot convert, stays `waktu_baca-rentang` |
| Alarm | cron `*/5 * * * *` -> `bpt.perangkat.alarm`; one Notification Log per System Manager per row per hour (Redis `SET NX EX 3600`), reasons `lapor-basi` (no `lapor` for 5 min), `antrian` (> 1000), `karantina` (above `karantina_dialarm`), `antrian-tua` (`tertua` older than 3 days) |
| Fake PC | `tools/pc_tiruan.py aktivasi|lapor|perpanjang` (standard library + the `openssl` binary for key and CSR), state folder with `kunci.pem`, `sertifikat.pem`, `rantai.pem`, `klien.pem` (leaf + intermediate), `token` (`key:secret`), all 0600, plus `nama`. Direct-to-bench mode (`--gerbang-file`, sends its own leaf as `X-BPT-Sertifikat`) and nginx mode (`--ca`, mTLS) |
| `mesin_tiruan.py` | gains `--klien-cert <pem> --klien-key <pem>` (mTLS through nginx); `--sertifikat-file` (Phase 1) keeps the dev stand-in |
| Bench-only test helpers | `perangkat._uji_siapkan(folder)`, `_uji_tambah(kode_bpt, jenis, keluar)`, `_uji_bersihkan(folder)`: refused unless `sumber.cek_gerbang_boleh` passes for the site and the real mode is sumber |

## Review Focus

1. Two activations racing with one code (the agent retried after a timeout while the first is still running): exactly
   one 200, the other 403, one user. Test: `tools/uji_perangkat.sh` "balapan" (Task 2.3c).
2. A PC of a bengkel deactivated on the Bengkel page keeps an Aktif row and a valid certificate: `lapor`, `perpanjang`
   and `spbe.kirim` must refuse it too (`mesin.kirim` already does). Test: `_check_umur` "nonaktif" (Task 2.3a).
3. During the 7-day overlap after a renewal the agent may still send with the old leaf: `mesin.kirim` accepts it and
   the first call with the new leaf ends the overlap. Test: `_check_umur` "tumpang" (Task 2.3a).
4. A code typed from paper with lowercase, spaces, `O`, `I`, `L` normalises to the right row; a code that does not
   normalise is the generic 403, not a 417. Test: `_check_aktivasi` "ketik" (Task 2.2a).
5. "Cabut" on a row still `Menunggu aktivasi` kills its code at once. Test: `_check_umur` "cabut-menunggu" (Task 2.3a).

---

## File map

| File | Task | Responsibility |
|---|---|---|
| `bpt/mesin.py` (modify) | 2.0, 2.2a, 2.3a | `waktu-depan`, `SEMENTARA`; `siapkan_mesin(..., peran=PERAN)`; `_jaga_mesin` runs `perangkat.jaga("Mesin")` in sumber; `buat_mesin` refuses sumber |
| `bpt/bpt/doctype/perangkat_lokasi/` (create) | 2.1 | DocType JSON, controller refusing saves without `frappe.flags.bpt_perangkat`, `__init__.py` |
| `bpt/perangkat.py` (replace Phase 1 stub) | 2.1-2.3b | tables, `_check*`, `tambah`, `aktivasi`, CA signer, `jaga`, `lapor`, `perpanjang`, `cabut`, `alarm`, bench test helpers |
| `bpt/spbe.py` (modify) | 2.3a | stub calls `perangkat.jaga("SPBE")` before `BELUM` |
| `bpt/setup.py` (modify) | 2.1 | `perangkat.pastikan()` after `mesin.pastikan()` (role `Gate SPBE`) |
| `bpt/replikasi/auth.py`, `bpt/replikasi/akun.py`, `bpt/pengguna.py` (modify) | 2.2b | PC role table in the token gate; `Gate SPBE` in `PERAN_CLOUD`, refused password sign-in, never chosen on the User form |
| `bpt/bengkel.py`, `bpt/public/js/bengkel.bundle.js` (modify) | 2.2c, 2.3b | PC list, Tambah PC dialog with QR, Cabut; key-only machine methods and buttons deleted |
| `bpt/hooks.py` (modify) | 2.3b | cron `*/5 * * * *` |
| `bpt/replikasi/log.py` (modify `TULIS_TERCATAT`) | 2.2a, 2.3a | the `db.set_value` calls on Perangkat Lokasi (not replicated) |
| `tools/pc_tiruan.py`, `tools/uji_perangkat.sh` (create); `tools/mesin_tiruan.py`, `tools/e2e_salinan.sh` (modify) | 2.3c | fake PC, real-HTTP test through nginx, checks 8 and 10 on PCs |
| `bpt/__init__.py`, `CLAUDE.md`, `.claude/rules/replikasi.md`, `.claude/rules/bengkel.md`, `.claude/rules/tools.md`, `.claude/skills/run-checks/SKILL.md` | each task + 2.4 | version and docs |

---

### Task 2.0: `waktu-depan` is temporary in `mesin.kirim`

**Files:**
- Modify: `bpt/mesin.py:229-236` (constants), `bpt/mesin.py:334-355` (`_waktu_baca`), `bpt/mesin.py:1970-1971` (`_uji_kirim`)
- Docs: `.claude/rules/replikasi.md` (Machine ingestion: the `waktu_baca` sentence)

**Interfaces:**
- Produces: `mesin.SEMENTARA: tuple[str, ...] = ("batas-harian", "bentrok", "waktu-depan")` (the temporary per-item
  codes, contract 7.1; the agent program mirrors it). Code `waktu-depan`.

- [ ] **Step 1: Write the failing assertions in `_uji_kirim`**

Replace line 1971 and add the boundary cases right after it (`iso(m)` is "m minutes ago" in that function):

```python
		h7 = kirim_oleh(m1, [contoh(waktu_baca=iso(31 * 24 * 60)), contoh(waktu_baca=iso(-10))])
		# older than 30 days is permanent; ahead of the clock is temporary (a PC with a fast clock must not
		# quarantine good retests forever, contract 7.1, master plan Review Focus 5)
		assert [x["alasan"] for x in h7["hasil"]] == ["waktu_baca-rentang", "waktu-depan"], h7
		h7 = kirim_oleh(m1, [contoh(waktu_baca=iso(-6)), contoh(waktu_baca="9999-12-31T00:00:00+07:00")])
		assert [x["alasan"] for x in h7["hasil"]] == ["waktu-depan"] * 2, h7
		assert satu(kirim_oleh(m1, [contoh(waktu_baca=iso(-4))]))["hasil"] == "baru"
		assert SEMENTARA == ("batas-harian", "bentrok", "waktu-depan")
```

Line 2093's `0001-01-01T00:00:00+14:00` case stays `waktu_baca-rentang` (Python cannot convert it).

- [ ] **Step 2: Run it and see it fail**

Run (cwd bench): `bench --site bpt.localhost execute bpt.mesin._check_kirim`
Expected: FAIL, `AssertionError` showing `['waktu_baca-rentang', 'waktu_baca-rentang']`.

- [ ] **Step 3: Implement**

Add `SEMENTARA` under `MENIT_MAJU` with a comment naming the contract section. In `_waktu_baca` split the window test:
older than `HARI_MUNDUR` days raises `_Tolak("waktu_baca-rentang")`, later than `sekarang + MENIT_MAJU` raises
`_Tolak("waktu-depan")`. Update the docstring of `kirim` or the module comment above `HARI_MUNDUR` in one line.

- [ ] **Step 4: Run it**

Run: `bench --site bpt.localhost execute bpt.mesin._check_kirim`
Expected: `ok` (or the function's usual return, no AssertionError).

- [ ] **Step 5: Docs and commit**

`.claude/rules/replikasi.md`, Machine ingestion: "within 30 days back (`waktu_baca-rentang`, permanent) and 5 minutes
ahead (`waktu-depan`, temporary: `SEMENTARA`)".

```bash
git add bpt/mesin.py .claude/rules/replikasi.md
git commit -m "fix(mesin): a waktu_baca ahead of the clock is the temporary code waktu-depan"
```

---

### Task 2.1: DocType Perangkat Lokasi and role Gate SPBE

**Files:**
- Create: `bpt/bpt/doctype/perangkat_lokasi/__init__.py`, `perangkat_lokasi.json`, `perangkat_lokasi.py`
- Modify: `bpt/perangkat.py` (module docstring, tables, `pastikan`, `_check`), `bpt/setup.py:126`
- Docs: `.claude/rules/replikasi.md` (new section "Site PCs", started here)

**Interfaces:**
- Consumes: Phase 1 `bpt/perangkat.py` stubs (keep their decorators and signatures until 2.2a/2.3a replace bodies).
- Produces: DocType `Perangkat Lokasi`; `perangkat.PERAN_SPBE = "Gate SPBE"`, `perangkat.JENIS = {"Mesin": "Mesin BPT",
  "SPBE": "Gate SPBE"}`, `perangkat.STATUS = ("Menunggu aktivasi", "Aktif", "Dicabut")`, `perangkat.pastikan() -> None`,
  `perangkat._check() -> str`; the flag `frappe.flags.bpt_perangkat` (the only way to save or delete a row).

- [ ] **Step 1: Write the failing `perangkat._check`**

Read only. Assert, each with a fix hint ("run bench --site bpt.localhost migrate"):

```text
meta      frappe.get_meta("Perangkat Lokasi") exists; autoname "PL-.#####"; issingle 0; istable 0
fields    exactly (name: fieldtype, extra):
          jenis Select "\nSPBE\nMesin" reqd; plant_floor Link "Plant Floor" reqd; user Link "User" read_only;
          status Select "\nMenunggu aktivasi\nAktif\nDicabut"; kode_hash Data 64 hidden read_only;
          kode_berlaku_sampai Datetime read_only; sidik Data 64 read_only; sidik_lama Data 64 read_only;
          sidik_lama_sampai Datetime read_only; sertifikat_sampai Datetime read_only; terakhir_lapor Datetime read_only;
          antrian Int read_only; tertua Datetime read_only; karantina Int read_only; karantina_dialarm Int hidden
          read_only; versi_agen Data 20 read_only
          every field no_copy 1; nothing else but layout fields (Section/Column Break)
perms     DocPerm rows: exactly one, role System Manager, read 1, every other right 0; in_create 1
not sent  "Perangkat Lokasi" not in skema.REPLIKA, not in skema.ANAK; skema.kolom("Perangkat Lokasi") raises or is ()
          (whatever skema does for an unlisted DocType today; assert that behaviour)
role      Role "Gate SPBE" exists, desk_access 0, two_factor_auth 0
fence     frappe.get_doc({"doctype": "Perangkat Lokasi", "jenis": "Mesin", "plant_floor": <SMD>}).insert(
          ignore_permissions=True) raises frappe.PermissionError "Perangkat Lokasi hanya diubah oleh sistem."
          (rolled back); same for save and delete of a row made with the flag
tables    JENIS, STATUS, PERAN_SPBE equal the values above
```

Return `"ok"`.

- [ ] **Step 2: Run it and see it fail**

Run (cwd bench): `bench --site bpt.localhost execute bpt.perangkat._check`
Expected: FAIL, `AttributeError: module 'bpt.perangkat' has no attribute '_check'`.

- [ ] **Step 3: Write the DocType**

JSON: copy the header keys of `bpt/bpt/doctype/mesin_demo/mesin_demo.json` (module, engine, owner, creation) with
`"name": "Perangkat Lokasi"`, `"autoname": "PL-.#####"`, `"in_create": 1`, `"track_changes": 0`, `"sort_field":
"creation"`, list view columns `jenis`, `plant_floor`, `status`, `terakhir_lapor`; the fields of Step 1 in that order
in two sections ("PC", "Laporan"); `"modified": "2026-11-14 12:00:00.000000"`. Controller:

```python
class PerangkatLokasi(Document):
	# rows change only through bpt.perangkat (tambah, aktivasi, lapor, perpanjang, cabut), which set the flag;
	# a Desk or API save would skip their checks and audit (the Status Replikasi pattern, replikasi.md)
	def validate(self):
		_tolak()

	def on_trash(self):
		_tolak()
```

`_tolak()` raises `frappe.PermissionError("Perangkat Lokasi hanya diubah oleh sistem.")` unless
`frappe.flags.bpt_perangkat`.

- [ ] **Step 4: `perangkat.pastikan` and setup**

`pastikan()` creates Role `Gate SPBE` (`desk_access` 0) when missing, idempotent, the `mesin.pastikan` pattern. In
`bpt/setup.py` add `perangkat.pastikan()  # the role Gate SPBE (bpt/perangkat.py)` right after line 126, import
`perangkat` with the others. Module docstring of `bpt/perangkat.py`: what a site PC is, why identity is made in the
cloud (master plan Architecture), the contract path, that rows are not replicated (the copy never sees PCs).

- [ ] **Step 5: Migrate and run**

Run (cwd bench): `bench --site bpt.localhost migrate`
Expected: ends without error.
Run: `bench --site cloud.localhost migrate`, then `bench --site onprem.localhost migrate`
Expected: both end without error (the copy gets the DocType too, empty).
Run: `bench --site bpt.localhost execute bpt.perangkat._check`
Expected: `ok`.
Run: `bench --site bpt.localhost execute bpt.replikasi.skema._check`
Expected: `ok`.

- [ ] **Step 6: Commit**

```bash
git add bpt/bpt/doctype/perangkat_lokasi bpt/perangkat.py bpt/setup.py .claude/rules/replikasi.md
git commit -m "feat(perangkat): DocType Perangkat Lokasi and role Gate SPBE"
```

---

### Task 2.2a: Tambah PC and aktivasi

**Files:**
- Modify: `bpt/perangkat.py`, `bpt/mesin.py:121-164` (`siapkan_mesin`), `bpt/replikasi/log.py` (`TULIS_TERCATAT`)
- Test: `perangkat._check_aktivasi` in `bpt/perangkat.py`

**Interfaces:**
- Consumes: `bengkel._jaga(aksi) -> str`, `bengkel._lantai(plant_floor, aksi, target="") -> frappe._dict`,
  `bengkel.Salah`, `akun._tertutup(aksi)`, `akun._tidak`, `replikasi.mode()`, `replikasi.konfig()`,
  `replikasi.konfig_uji()`, `mesin.siapkan_mesin`, `frappe.twofactor.get_qr_svg_code`.
- Produces:
  - `mesin.siapkan_mesin(plant_floor, nama, rotasi, peran=PERAN) -> (email, key, secret)`: e-mail prefix `mesin` for
    `PERAN`, `spbe` for `perangkat.PERAN_SPBE`, any other role refused; the rotate check compares against `{peran}`.
  - `perangkat.tambah(lokasi, jenis) -> dict` (`@frappe.whitelist(methods=["POST"])`, under `akun._tertutup`):
    `{nama, kode: "XXXX-XXXX-XXXX", qr: <base64 svg>, berlaku_sampai: "YYYY-MM-DD HH:MM:SS"}`.
  - `perangkat.aktivasi(kode=None, jenis=None, csr=None, versi_agen=None, **kwargs) -> dict` (decorator unchanged:
    `allow_guest=True, methods=["POST"]`): contract 2.3 answer.
  - `perangkat.normal_kode(teks) -> str | None`, `perangkat.cek_csr(pem) -> CertificateSigningRequest`,
    `perangkat.terbitkan(csr, nama) -> tuple[str, datetime, str]` (leaf PEM, naive `notAfter` in the site zone,
    sidik), `perangkat.rantai() -> str` (intermediate PEM), `perangkat.ca_siap() -> bool`.
  - Exceptions: `CsrTidakSah(frappe.ValidationError)` 400, `BelumTersedia(frappe.ValidationError)` 503,
    `BelumWaktunya(frappe.ValidationError)` 409 (used by 2.3a), each with `http_status_code`.
  - Texts: `TEKS_KODE = "Kode aktivasi tidak sah atau sudah tidak berlaku."`, `TEKS_CSR = "CSR tidak sah."`,
    `TEKS_PARAM = "Parameter tidak valid."`, `TEKS_BATAS = "Terlalu banyak percobaan. Coba lagi nanti."`,
    `TEKS_BELUM = "Aktivasi belum tersedia."`, `TEKS_DINI = "Belum waktunya perpanjang."`.
  - Tables: `ABJAD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"`, `KODE_PANJANG = 12`, `KODE_MENIT = 30`, `KODE_MAKS = 40`,
    `CSR_MAKS = 8192`, `POLA_KODE`, `POLA_VERSI = r"[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}"`, `HARI_SERTIFIKAT = 90`,
    `MENIT_MUNDUR = 5`, `RSA_BOLEH = (3072, 4096)`, `GAGAL_IP = (5, 600)`, `GAGAL_SITUS = (100, 3600)` (count, seconds).
  - Audit: `perangkat.audit(**isi)` -> one JSON line in `logs/bpt.perangkat.log` (logger `bpt.perangkat`, 10 MB x 10,
    the `mesin.audit` pattern); `audit` raises `ValueError` on a key in `("kode", "csr", "api_secret", "kunci")`.
  - Test helpers (not whitelisted): `_ca_uji(folder) -> str` (throwaway root + intermediate in Phase 1's bundle format,
    0600, returns the bundle path; also writes `root.crt`), `_csr_uji(jenis="ec"|"rsa1024"|"rsa3072", rusak=False)
    -> tuple[key, str]`, `_tanpa_commit()` (context manager: `frappe.db.commit` a no-op inside, the swap
    `mesin._check_kirim` uses).

- [ ] **Step 1: Write the failing `_check_aktivasi`**

Rolled back; needs `seed_demo` (SMD). Inside `konfig_uji(bpt_mode="sumber", bpt_ca_perangkat=<_ca_uji(tempfile.mkdtemp())>)`
and `_tanpa_commit()`; the temp folder removed with `shutil.rmtree` in `finally` (Python, not a shell `rm -rf`); Redis
keys `bpt_perangkat_gagal:*` deleted before and after; `frappe.set_user` back to Administrator in `finally`. Cases
(`pf` = SMD's Plant Floor, `as_guest()` = `frappe.set_user("Guest")`):

```text
tambah guard     mode "tunggal" -> akun._tidak refusal "Tidak diizinkan."; a BPT User caller -> same;
                 jenis "X" -> Salah on "jenis"; lokasi of a deactivated bengkel (set bpt_nonaktif in the check) -> refused
tambah           as Administrator: t = tambah(pf, "Mesin"); t.kode matches ^[0-9A-HJKMNP-TV-Z]{4}(-[0-9A-HJKMNP-TV-Z]{4}){2}$;
                 base64.b64decode(t.qr) starts with b"<?xml" or b"<svg"; row t.nama matches ^PL-[0-9]{5,9}$, status
                 "Menunggu aktivasi", jenis Mesin, plant_floor pf, user empty, kode_hash == sha256(normal).hexdigest(),
                 kode_berlaku_sampai - now within 29..31 min; the 12 characters appear in no column of the row
ketik            (Review Focus 4) normal_kode(" 7kq4-m2zd 9xht ") == "7KQ42MZD9XHT"; "OIL" maps to "011";
                 normal_kode("U" * 12) is None (U is not Crockford); normal_kode("x" * 41) is None
aktivasi Mesin   as_guest(); a = aktivasi(kode=<t.kode lowercased, dashes as spaces>, jenis="Mesin", csr=<ec>,
                 versi_agen="1.0.0"): keys exactly {api_key, api_secret, sertifikat, rantai, nama, jenis,
                 sertifikat_sampai}; api_key ^[0-9a-f]{32}$, api_secret ^[0-9a-f]{64}$; nama == t.nama;
                 sertifikat_sampai ends "+07:00"; row Aktif, kode_hash "", versi_agen "1.0.0",
                 sidik == sha256(leaf DER).hexdigest() == sumber.sidik(quote(a.sertifikat, safe=""));
                 user: roles {Mesin BPT}, user_type Website User, bpt_mesin_bpt pf, enabled 1,
                 email "mesin-smd-" + t.nama.lower() + "@mesin.invalid"; get_password("api_secret") == a.api_secret
leaf             CN == t.nama; not_valid_after - not_valid_before == 90 days + 5 min; BasicConstraints ca False
                 critical; ExtendedKeyUsage == [CLIENT_AUTH]; AKI present; issuer == intermediate subject;
                 x509.verification.PolicyBuilder().store(Store([root])).build_client_verifier().verify(leaf,
                 [intermediate]) passes; a.rantai == the intermediate PEM only
replay           the same code again -> PermissionError TEKS_KODE; User and Perangkat Lokasi counts unchanged
salah            a well-formed unknown code -> TEKS_KODE; "pendek" -> TEKS_KODE (not 417)
kedaluwarsa      t2 = tambah(pf, "Mesin"); set its kode_berlaku_sampai to now - 1 s (db.set_value) -> TEKS_KODE
jenis lain       t3 = tambah(pf, "Mesin"); aktivasi with jenis "SPBE" -> TEKS_KODE; row still Menunggu
csr              with t3's code and jenis Mesin: "bukan pem" -> CsrTidakSah (http 400) TEKS_CSR; _csr_uji("rsa1024")
                 -> CsrTidakSah; _csr_uji("ec", rusak=True) (a signature byte flipped) -> CsrTidakSah; a CSR of 8193
                 characters -> ValidationError TEKS_PARAM; after each: row t3 still Menunggu, no new User
csr ok           _csr_uji("rsa3072") with t3's code -> Aktif (the code survived the CSR failures)
spbe             t4 = tambah(pf, "SPBE"); aktivasi jenis SPBE -> roles {Gate SPBE},
                 email "spbe-smd-" + t4.nama.lower() + "@mesin.invalid"
parameter        jenis None / "mesin"; versi_agen "1.0" / 1; csr 5; kode 7 -> ValidationError TEKS_PARAM each,
                 and none counted as a failed code (the ip counter unchanged)
batas            reset counters; 5 unknown codes -> TEKS_KODE each; the 6th, even a fresh good code ->
                 frappe.RateLimitExceededError TEKS_BATAS and that row still Menunggu; reset; set the site counter to
                 20 -> TEKS_BATAS
belum            bpt_ca_perangkat unset; a path that does not exist; the bundle chmod 0644 (restored); mode "tunggal"
                 -> BelumTersedia (http 503) TEKS_BELUM, nothing written, the code still usable afterwards
audit            the lines bpt.perangkat.log gained during the check: each JSON with hasil, id, ip, jenis; the
                 refused ones hasil "tolak:<alasan>"; no line contains any issued code (with or without dashes), any
                 api_secret, "BEGIN CERTIFICATE REQUEST" or the base64 body of a CSR used; audit(kode="x") raises
form             after aktivasi returns, frappe.local.form_dict has no "kode" and no "csr"
```

- [ ] **Step 2: Run it and see it fail**

Run (cwd bench): `bench --site bpt.localhost execute bpt.perangkat._check_aktivasi`
Expected: FAIL, `AttributeError` (no `_check_aktivasi`), then after adding it, `AttributeError: ... 'tambah'`.

- [ ] **Step 3: Implement `siapkan_mesin(..., peran=PERAN)`**

Add the keyword; `_email` takes the prefix; rotation compares `akun.peran_user(email) != {peran}`. Existing callers
unchanged. Run `bench --site bpt.localhost execute bpt.mesin._check` and expect `ok` before going on.

- [ ] **Step 4: Implement the signer**

- `_muat_ca() -> tuple[key, intermediate cert]`: path from `replikasi.konfig("bpt_ca_perangkat")`; refuse
  (`BelumTersedia`) a non-string, a missing or non-regular file, `st_mode & 0o077`, fewer than one key block and two
  certificates, a key that does not match the intermediate's public key. Read on every call (no module cache: a
  replaced bundle takes effect at once).
- `ca_siap() -> bool`: `_muat_ca()` succeeds and mode is sumber (for `bengkel.daftar`'s warning).
- `cek_csr(pem)`: a `str` of at most `CSR_MAKS` else ValidationError `TEKS_PARAM`; `x509.load_pem_x509_csr` (any
  exception -> `CsrTidakSah`), `csr.is_signature_valid`, public key `ec.EllipticCurvePublicKey` on `SECP256R1` or
  `rsa.RSAPublicKey` with `key_size in RSA_BOLEH`, else `CsrTidakSah`.
- `terbitkan(csr, nama)`: builder as in Global Constraints (`x509.random_serial_number()`, `hashes.SHA256()`, SKI from
  the CSR's key, AKI from the intermediate's SKI); sidik = `hashlib.sha256(leaf.public_bytes(DER)).hexdigest()`;
  `notAfter` converted to the site zone and made naive (the `mesin._waktu_baca` pattern).

- [ ] **Step 5: Implement `tambah`**

`aksi = "perangkat:tambah"`; `bengkel._jaga(aksi)`; `pf = bengkel._lantai(lokasi, aksi)` (refuses a deactivated
bengkel); `jenis` in `JENIS` else `bengkel.Salah("jenis", "Pilih jenis PC.")`; code from `secrets.choice(ABJAD)` x 12;
insert the row with `frappe.flags.bpt_perangkat` set and restored in `finally`; answer with the dashed code and
`qr = frappe.safe_decode(base64.b64encode(get_qr_svg_code(dashed)))` (check what `get_qr_svg_code` returns: bytes
already base64 or raw SVG; `akun._qr_login` shows the usage, line 378). Audit `hasil="tambah"`, `nama`, `jenis`,
`plant_floor`, `oleh`. Under `@akun._tertutup("perangkat:tambah")`.

- [ ] **Step 6: Implement `aktivasi`**

Order exactly contract 2.2. First line empties `frappe.local.form_dict` (keep only `cmd`, the `mesin.kirim` lines
718-719). Then: `id = secrets.token_hex(8)`, `ip = _ip()` (`X-BPT-IP` cut to 64, "" without a request); mode sumber
and `_muat_ca()` else `BelumTersedia` (audit `tolak:belum`); rate limit: read both counters (`frappe.cache.get`), at
or over `GAGAL_IP[0]` / `GAGAL_SITUS[0]` -> `frappe.RateLimitExceededError(TEKS_BATAS)` (audit `tolak:batas`, through
`replikasi.audit_terbatas` so a flood writes one line a minute); fields (`jenis` in `JENIS`, `versi_agen` matches
`POLA_VERSI`, `kode` a str of at most `KODE_MAKS`, `csr` a str of at most `CSR_MAKS`) else `TEKS_PARAM` 417; code:
`normal_kode`, then `select name, jenis, plant_floor, status, kode_berlaku_sampai from tabPerangkat Lokasi where
kode_hash = %s for update`; any mismatch -> `_gagal()` (incrby both counters, `expire` when the count is 1 or the TTL
is -1, the `mesin._jaga_mesin` pattern) and `frappe.PermissionError(TEKS_KODE)`; then `cek_csr` (not counted); then
`siapkan_mesin(pf, nama, rotasi=False, peran=JENIS[jenis])`, `terbitkan`, the row (flag set): `user`, `sidik`,
`sertifikat_sampai`, `versi_agen`, `kode_hash` "", `kode_berlaku_sampai` None, `status` Aktif; `frappe.db.commit()`;
audit `ok`; answer. `sertifikat_sampai` in the answer: the naive value with the site zone's offset, ISO seconds.

- [ ] **Step 7: Register the writes**

Run: `bench --site bpt.localhost execute bpt.replikasi.log._check`
Expected: FAIL naming the new `frappe.db.set_value`/SQL sites in `bpt/perangkat.py`. Add each to `log.TULIS_TERCATAT`
with its count and the reason "Perangkat Lokasi is not replicated (skema)". Run again, expect `ok`.

- [ ] **Step 8: Run the checks**

Run: `bench --site bpt.localhost execute bpt.perangkat._check_aktivasi`
Expected: `ok`.
Run: `bench --site bpt.localhost execute bpt.perangkat._check`
Expected: `ok`.
Run: `bench --site cloud.localhost execute bpt.perangkat_gerbang._check`
Expected: FAIL on Phase 1's "pass" rows for `aktivasi` (they expect 417 "Belum tersedia."). Update them: `aktivasi`
through layer 0 now answers 503 `Aktivasi belum tersedia.` (no `bpt_ca_perangkat` in that check) or 417
`Parameter tidak valid.`; what the row proves stays the same: no new `tolak:0m` line. The table row "the four stubs
called directly raise Belum tersedia." keeps only `lapor`, `perpanjang`, `spbe.kirim` until Task 2.3a. Run again,
expect `ok`; add `bpt/perangkat_gerbang.py` to this task's commit.

- [ ] **Step 9: Commit**

```bash
git add bpt/perangkat.py bpt/mesin.py bpt/replikasi/log.py bpt/perangkat_gerbang.py
git commit -m "feat(perangkat): one-time code and activation with a signed client certificate"
```

---

### Task 2.2b: Token gate for both PC roles

**Files:**
- Modify: `bpt/replikasi/auth.py:72-76,136-160` (`saring_token`, `_saring_mesin`), `bpt/replikasi/akun.py`
  (`PERAN_CLOUD`, `cek_login`'s machine refusal), `bpt/pengguna.py` (the accounts it refuses), `bpt/perangkat.py`
- Test: `bpt.replikasi.auth._check`, `bpt.mesin._check` (real WSGI), `bpt.replikasi.akun._check`, `bpt.pengguna._check`

**Interfaces:**
- Consumes: Task 2.2a accounts.
- Produces: `perangkat.METODE_PERAN` (Decisions table), `perangkat.pengguna_pc(user: str) -> bool` (never
  Administrator or Guest; own Has Role rows exactly one key of `METODE_PERAN`). `auth._saring_mesin(user)` keeps its
  name and audit codes (`mesin:*`) and now admits `METODE_PERAN[the role]`.

- [ ] **Step 1: Write the failing assertions**

In `auth._check` (real HTTP, existing harness and throwaway users): a throwaway `Gate SPBE` Website User with its own
key (made like the existing throwaway machine) on a faked tunggal with `bpt_mesin` 1 and `bpt_mesin_gerbang` set
(header sent): `POST bpt.spbe.kirim` -> 417 "Belum tersedia." (passed the gate; Phase 1 stub) or 403 with audit
`perangkat:mode` once 2.3a lands (accept either, assert not `mesin:metode`); `POST bpt.mesin.kirim` -> 403 audit
`mesin:metode`; `GET bpt.perangkat.lapor` -> 403 (POST only); `POST frappe.auth.get_logged_user` -> 403
`mesin:metode`; the Mesin BPT throwaway: `POST bpt.perangkat.lapor` passes the gate (not `mesin:metode`),
`bpt.spbe.kirim` -> `mesin:metode`. A user holding both roles -> `mesin:peran`.
In `akun._check` part 1: `"Gate SPBE" in akun.PERAN_CLOUD`; a Gate SPBE password sign-in is refused like a machine's
(`tolak:akun-mesin`). In `pengguna._check`: an account holding Gate SPBE is refused on the User form like Mesin BPT.

- [ ] **Step 2: Run them and see them fail**

Run (cwd bench): `bench --site bpt.localhost execute bpt.replikasi.auth._check`
Expected: FAIL, the Gate SPBE call answers `tolak:token` (not judged as a machine).

- [ ] **Step 3: Implement**

- `saring_token`: `if perangkat.pengguna_pc(user): _saring_mesin(user)`.
- `_saring_mesin`: roles `akun.peran_user(user)`; refuse `mesin:peran` unless it equals `{r}` for one `r` in
  `perangkat.METODE_PERAN`; `mesin:metode` unless `nama in perangkat.METODE_PERAN[r]`; everything else unchanged.
  Docstring: both roles, the table's home.
- `akun.PERAN_CLOUD` gains `perangkat.PERAN_SPBE`; the place `cek_login` refuses a machine's password sign-in asks
  `perangkat.pengguna_pc` (find it: `grep -n "akun-mesin" bpt/replikasi/akun.py`).
- `bpt/pengguna.py`: the refusal of Mesin BPT accounts also covers Gate SPBE (find it: `grep -n "mesin.PERAN" bpt/pengguna.py`).
- `bengkel._akun_bengkel` (deactivation) and `mesin.pengguna_mesin` callers: `grep -rn "mesin.PERAN" bpt/bengkel.py
  bpt/replikasi/akun_pemilik.py`; where the code means "a machine account" use `perangkat.pengguna_pc` or the set
  `set(perangkat.JENIS.values())`, so `aktifkan(0)` disables PC SPBE accounts too.

- [ ] **Step 4: Run the checks**

Each its own call (cwd bench), each expected `ok`:
`bench --site bpt.localhost execute bpt.replikasi.auth._check`,
`bench --site bpt.localhost execute bpt.mesin._check`,
`bench --site bpt.localhost execute bpt.replikasi.akun._check`,
`bench --site bpt.localhost execute bpt.pengguna._check`,
`bench --site bpt.localhost execute bpt.replikasi.akun_pemilik._check`,
`bench --site bpt.localhost execute bpt.bengkel._check`.

- [ ] **Step 5: Commit**

```bash
git add bpt/replikasi/auth.py bpt/replikasi/akun.py bpt/pengguna.py bpt/perangkat.py bpt/bengkel.py
git commit -m "feat(auth): token gate admits PC SPBE and the shared device methods"
```

---

### Task 2.2c: Bengkel page: PCs instead of key-only machines

**Files:**
- Modify: `bpt/bengkel.py` (`daftar`, `_mesin`, delete `buat_mesin`, `ganti_kunci`, `SQL_ADA`, `SQL_TERAKHIR`,
  `_pola_terakhir`, `_cek_terakhir`, `TEKS_MESIN_ADA`, `TEKS_MESIN_MATI`; rewrite the machine parts of `_check` and
  `_check_paralel`), `bpt/public/js/bengkel.bundle.js` (lines 58-72 `panggil`, 125-175 `tampilRahasia`, 199, 213-230,
  the Tambah Mesin / Ganti kunci handlers), `bpt/mesin.py` (`buat_mesin` refuses sumber)
- Docs: `.claude/rules/bengkel.md`

**Interfaces:**
- Consumes: `perangkat.tambah`, `perangkat.ca_siap`.
- Produces: `bengkel.daftar()` rows carry `pc: list[{nama, jenis, status, kode_berlaku_sampai, sertifikat_sampai,
  terakhir_lapor, antrian, karantina, versi_agen}]` (newest first) instead of `mesin`; top-level `mesin_aktif` =
  `bpt_mesin` 1, the gate secret set and `perangkat.ca_siap()`. Whitelisted in `bengkel`: `daftar`, `buat_bengkel`,
  `buat_pemilik`, `reset_pemilik`, `ubah_paket`, `aktifkan`. Bundle: `panggil(metode, ...)` uses a dotted name as is
  (`bpt.perangkat.tambah`), a bare one as `bpt.bengkel.<metode>`; `tampilRahasia({..., qr})` draws the QR above the
  text when `qr` passes `^[A-Za-z0-9+/=]+$`.

- [ ] **Step 1: Write the failing `_check` changes**

In `bengkel._check`: the "nothing else whitelisted" list becomes the six above; `daftar()`'s row keys hold `pc` and
not `mesin`; a `tambah(BENGKEL_UJI, "Mesin")` row shows in that bengkel's `pc` with status "Menunggu aktivasi" and no
code or hash in the whole `daftar()` JSON; the deactivation scenarios that used `buat_mesin(BENGKEL_UJI, "Timbang 2")`
use a PC activated in-process (`perangkat.tambah` + `perangkat.aktivasi` with `_csr_uji()` inside `_ca_uji` config):
`aktifkan(0)` disables its user and marks it, `aktifkan(1)` brings it back, a PC user disabled by hand before stays off.
`_check_paralel`: the "Buat mesin twice" race is deleted (a PC has no name to collide); the machine committed by
`db2` after the snapshot is a `Gate SPBE` user with `bpt_mesin_bpt` of `BENGKEL_TIGA` and `aktifkan(0)` disables it.
In `mesin._check_buat`: `buat_mesin` in a faked sumber -> ValidationError "Di cloud pakai Tambah PC di halaman Bengkel.".

- [ ] **Step 2: Run them and see them fail**

Run (cwd bench): `bench --site bpt.localhost execute bpt.bengkel._check`
Expected: FAIL on the whitelist list or `KeyError: 'pc'`.

- [ ] **Step 3: Implement the server side**

Delete the listed names (deletion first: `grep -rn "buat_mesin\|ganti_kunci\|SQL_TERAKHIR\|_cek_terakhir" bpt/
tools/` and fix each hit; `mesin.buat_mesin` the bench command stays for tunggal). `_mesin(plant_floor)` becomes
`_pc(plant_floor)`: `frappe.get_all("Perangkat Lokasi", filters={"plant_floor": pf}, fields=[...], order_by="creation
desc")`. `mesin._alamat` refuses `mode() == "sumber"` only for `buat_mesin`'s path (not for `siapkan_mesin` called by
`aktivasi`): put the refusal in `buat_mesin` itself.

- [ ] **Step 4: Implement the page**

- Column header "Mesin" becomes "PC". Each PC: `${esc(nama)} · ${esc(jenis)}`, a status chip (`Menunggu aktivasi`
  with "sampai HH:MM", `Aktif`, `Dicabut` greyed), small text "sertifikat s.d. <tanggal>", "lapor <waktu()>",
  "antrian <n>" and, when `karantina > 0`, "karantina <n>"; a "Cabut" button (`data-a="cabut" data-pc="<nama>"`) on
  rows not Dicabut. Every value through `esc`.
- Row actions: "Tambah Mesin" and "Ganti kunci" go; "Tambah PC" (`data-a="pc"`) opens `dialog` with one Select field
  `jenis` (options `Mesin`, `SPBE`, default Mesin, label "Jenis PC"), primary "Buat kode": `panggil("bpt.perangkat.tambah",
  {lokasi: b.plant_floor, jenis})`, then `tampilRahasia({judul: "Kode aktivasi PC", untuk: "<nama> · <jenis> · berlaku
  30 menit (sampai HH:MM)", nilai: kode, qr})` (no Unduh), then `muat()`.
- `tampilRahasia`: when `qr` is given, `$('<img class="qr" alt="QR kode aktivasi">').attr("src",
  "data:image/svg+xml;base64," + qr)` before the input; dropped with the dialog (the `onhide` already clears
  `frappe.last_response`). The Cabut handler is Task 2.3b.

- [ ] **Step 5: Build and run the checks**

Run (cwd bench): `bench build --app bpt`
Expected: ends with the bundle list, no error.
Each expected `ok`: `bench --site bpt.localhost execute bpt.bengkel._check`,
`bench --site bpt.localhost execute bpt.bengkel._check_paralel`, `bench --site bpt.localhost execute bpt.mesin._check`,
`bench --site bpt.localhost execute bpt.blokir._check`.

- [ ] **Step 6: Docs and commit**

`.claude/rules/bengkel.md`: Whitelisted list; "Machines" bullet rewritten as "PCs" (Tambah PC, the code once as QR and
text, no rotation: Cabut + Tambah PC; key-only machines refused on the cloud); `daftar`'s `pc`; Checks.

```bash
git add bpt/bengkel.py bpt/public/js/bengkel.bundle.js bpt/mesin.py .claude/rules/bengkel.md
git commit -m "feat(bengkel): Tambah PC with a one-time code; retire key-only machines on the cloud"
```

---

### Task 2.3a: Device check, lapor, perpanjang, cabut

**Files:**
- Modify: `bpt/perangkat.py`, `bpt/mesin.py:171-212` (`_jaga_mesin`), `bpt/spbe.py`, `bpt/replikasi/log.py`
- Test: `perangkat._check_umur`

**Interfaces:**
- Consumes: `perangkat_gerbang.sidik() -> str` (Phase 1), Task 2.2a signer and texts.
- Produces:
  - `perangkat.jaga(jenis: str | None = None) -> frappe._dict(nama, jenis, plant_floor, lama: bool,
    sertifikat_sampai)`; refusals `replikasi.tolak_terbatas("perangkat:<alasan>", user=, path=)`; when the caller
    presents the current `sidik` and the row has `sidik_lama`, it clears `sidik_lama` and `sidik_lama_sampai`.
  - `perangkat.lapor(antrian=None, tertua=None, versi_agen=None, karantina=None, **kwargs) -> {"perpanjang": bool,
    "waktu_server": str}` (ISO, milliseconds, site offset).
  - `perangkat.perpanjang(csr=None, **kwargs) -> {"sertifikat", "rantai", "sertifikat_sampai"}`.
  - `perangkat.cabut(nama: str) -> None` (`@frappe.whitelist(methods=["POST"])`, `bengkel._jaga`, under
    `akun._tertutup("perangkat:cabut")`).
  - Tables: `HARI_PERPANJANG = 30`, `HARI_SIDIK_LAMA = 7`, `BATAS_LAPOR = (5, 60)`, `BATAS_PERPANJANG = (5, 3600)`,
    `ANGKA_MAKS = 1_000_000_000`.
  - Test seam: `perangkat._sidik_uji(nilai: str)` (context manager: swaps the module attribute
    `perangkat_gerbang.sidik` for `lambda: nilai`, puts it back in `finally`). `jaga` must call
    `perangkat_gerbang.sidik()` through the module, never a `from ... import sidik`.
  - `spbe.kirim` body: `perangkat.jaga("SPBE")` then `frappe.throw(BELUM)`. Phase 4 keeps the first line.

- [ ] **Step 1: Write the failing `_check_umur`**

Rolled back, same harness as `_check_aktivasi` (faked sumber, throwaway CA, `_tanpa_commit`, counters cleared). Make
`m` (Mesin) and `s` (SPBE) PCs at SMD through `tambah` + `aktivasi`, keep each one's leaf sidik. Call methods with
`frappe.set_user(<pc user>)` inside `_sidik_uji(<sidik>)`. Cases:

```text
jaga         m with its sidik: lapor(antrian=3, tertua=<iso 2 h ago +07:00>, versi_agen="1.0.1", karantina=0)
             -> {"perpanjang": False, "waktu_server": <matches \d{4}-..T..:..:..\.\d{3}\+07:00>}; row antrian 3,
             karantina 0, versi_agen "1.0.1", tertua stored naive, terakhir_lapor within 5 s of now
             wrong sidik "0" * 64 -> PermissionError "Ditolak. ID", audit perangkat:sidik
             empty sidik -> perangkat:sidik
             m calling spbe.kirim -> perangkat:jenis; s calling mesin.kirim -> perangkat:jenis
             a key-only Mesin BPT user (siapkan_mesin, no row) calling mesin.kirim -> perangkat:tidak-ada
             mode "tunggal": mesin.kirim of m is NOT refused by perangkat (today's behaviour); lapor -> perangkat:mode
lapor param  antrian True / -1 / 10**9 + 1 / "3"; karantina None; tertua "2026-11-14T09:00:00" (naive) / "kemarin";
             versi_agen "1.0" -> ValidationError TEKS_PARAM each; tertua None with antrian 0 -> ok
batas        6th lapor within 60 s -> RateLimitExceededError "Ditolak. ID"; 6th perpanjang within the hour -> same
dini         perpanjang(<new ec csr>) with 89 days left -> BelumWaktunya (http 409) TEKS_DINI
jendela      set sertifikat_sampai = now + 29 days; lapor -> perpanjang True; perpanjang(csr2) -> new leaf;
             row sidik = new, sidik_lama = old, sidik_lama_sampai within 7 days +- 1 min, sertifikat_sampai ~ now + 90 d
tumpang      (Review Focus 3) with the OLD sidik: mesin.kirim of one valid retest -> hasil baru; lapor -> perpanjang True;
             perpanjang(csr3) with the old sidik -> another fresh leaf, row sidik = the third, sidik_lama still the old
             one; with the third sidik: lapor ok and sidik_lama now empty; the old sidik -> perangkat:sidik
lama habis   another renewal, then sidik_lama_sampai = now - 1 s; the old sidik -> perangkat:sidik
nonaktif     (Review Focus 2) bpt_nonaktif 1 on SMD (rolled back): lapor, perpanjang of m, spbe.kirim of s ->
             perangkat:nonaktif; mesin.kirim of m -> refused (mesin:nonaktif or perangkat:nonaktif)
cabut        as Administrator cabut(m.nama): row Dicabut, user enabled 0, api_key differs from before, no Sessions row
             for the user; then as m with its CURRENT valid sidik: lapor, perpanjang, mesin.kirim -> perangkat:status;
             as s after cabut(s.nama): spbe.kirim -> perangkat:status (master plan Review Focus 3, all four methods)
cabut-menunggu (Review Focus 5) t = tambah(pf, "Mesin"); cabut(t.nama) -> Dicabut, kode_hash ""; aktivasi with t's
             code -> TEKS_KODE
cabut lagi   cabut of a Dicabut row -> returns None, nothing changes; cabut("PL-99999") -> refused
             "Tidak diizinkan."; a BPT User caller -> refused
audit        the lines bpt.perangkat.log gained: none holds an api_secret, a CSR body or "BEGIN" (a sidik is not a
             secret and may appear)
```

- [ ] **Step 2: Run it and see it fail**

Run (cwd bench): `bench --site bpt.localhost execute bpt.perangkat._check_umur`
Expected: FAIL, the Phase 1 stub's "Belum tersedia." on the first `lapor`.

- [ ] **Step 3: Implement `jaga`**

Order: mode sumber (`perangkat:mode`); row by `user` (`frappe.db.get_value(..., {"user": user}, [...], as_dict=True)`)
(`tidak-ada`); status Aktif (`status`); `jenis` when given (`jenis`); Plant Floor `bpt_nonaktif` (`nonaktif`);
`s = perangkat_gerbang.sidik()`: equal (`hmac.compare_digest`) to `sidik` -> `lama=False` (and clear `sidik_lama`
by `db.set_value(..., update_modified=False)` when set), else equal to `sidik_lama` with `sidik_lama_sampai > now` ->
`lama=True`, else `sidik`. In `mesin._jaga_mesin`, right after the `mesin:mode` check: `if replikasi.mode() ==
"sumber": perangkat.jaga("Mesin")`.

- [ ] **Step 4: Implement `lapor`, `perpanjang`, `cabut`**

All three empty `form_dict` first like `aktivasi`. `lapor`: `jaga()`, the per-account counter (`_batas(kunci, n,
detik)`, the same incrby-then-expire, over it `frappe.RateLimitExceededError` through `audit_terbatas`), field checks
(`type(x) is int`, ranges, `tertua` ISO with a zone converted to the site zone or None, `POLA_VERSI`), one
`db.set_value` with `terakhir_lapor`, `antrian`, `tertua`, `karantina`, `versi_agen`, `update_modified=False`; answer.
`perpanjang`: `jaga()`, counter, window (`lama` or `now >= sertifikat_sampai - 30 d`, else `BelumWaktunya`), `cek_csr`,
`terbitkan`, then the row (flag): when not `lama` move `sidik` to `sidik_lama` with `now + 7 d`; set the new `sidik`
and `sertifikat_sampai`; commit; audit `perpanjang` with `lama`. `cabut`: `bengkel._jaga`, row `for_update` (missing
-> `akun._tidak`), already Dicabut -> return; row `status` Dicabut, `kode_hash` "", `kode_berlaku_sampai` None; when a
user exists: under `bengkel._TanpaLogout` set `enabled` 0, new random `api_key`/`api_secret` never returned, save
(`ignore_permissions`), `clear_sessions(user, force=True)`; audit `cabut` with `oleh`, `status_lama`.

- [ ] **Step 5: `spbe.kirim` and the write register**

`bpt/spbe.py`: `perangkat.jaga("SPBE")` before `frappe.throw(BELUM)`; docstring line "Phase 4 keeps the device check
first". Run `bench --site bpt.localhost execute bpt.replikasi.log._check`; add any new write site to `TULIS_TERCATAT`
as in Task 2.2a; expect `ok`.

- [ ] **Step 6: Run the checks**

Each its own call, each expected `ok`: `bench --site bpt.localhost execute bpt.perangkat._check_umur`,
`bench --site bpt.localhost execute bpt.perangkat._check_aktivasi`,
`bench --site bpt.localhost execute bpt.mesin._check_kirim`, `bench --site bpt.localhost execute bpt.mesin._check`,
`bench --site cloud.localhost execute bpt.perangkat_gerbang._check` (the Phase 1 table check expected the four stubs
to raise "Belum tersedia." when called directly; update that assertion to: `lapor`/`perpanjang`/`spbe.kirim` called as
Administrator raise `frappe.PermissionError` (`perangkat:tidak-ada`), `aktivasi` with no arguments raises
ValidationError `TEKS_PARAM`).

- [ ] **Step 7: Commit**

```bash
git add bpt/perangkat.py bpt/mesin.py bpt/spbe.py bpt/replikasi/log.py bpt/perangkat_gerbang.py
git commit -m "feat(perangkat): device check, heartbeat, renewal and revoke"
```

---

### Task 2.3b: Alarm and the page's Cabut

**Files:**
- Modify: `bpt/perangkat.py` (`alarm`, `_check_umur` part "alarm"), `bpt/hooks.py:171-175`,
  `bpt/public/js/bengkel.bundle.js` (Cabut handler)

**Interfaces:**
- Produces: `perangkat.alarm() -> int` (Notification Logs written; 0 outside mode sumber; never raises: any error
  rolled back and audited `alarm:galat` with the class name). Tables `MENIT_BASI = 5`, `ANTRIAN_MAKS = 1000`,
  `HARI_TERTUA = 3`, `DETIK_ALARM = 3600`. Redis key `bpt_perangkat_alarm:<nama>`.

- [ ] **Step 1: Write the failing alarm cases in `_check_umur`**

```text
alarm basi   row m Aktif, terakhir_lapor = now - 6 min -> alarm() == number of enabled System Managers (own Has Role
             rows; Administrator counted once); each new Notification Log: for_user, document_type "Perangkat Lokasi",
             document_name m.nama, subject contains m.nama and "lapor-basi", no "<" or ">"
sekali       alarm() again at once -> 0 new rows
jam lewat    delete the Redis key -> alarm() writes again
alasan       fresh terakhir_lapor and antrian 1001 -> subject has "antrian"; karantina 2 with karantina_dialarm 0 ->
             "karantina" and afterwards karantina_dialarm 2; tertua = now - 4 days -> "antrian-tua"; each after
             clearing the key
diam         Dicabut row, Menunggu row, a fresh Aktif row with antrian 0 -> 0; mode "tunggal" -> 0
```

- [ ] **Step 2: Run it and see it fail**

Run (cwd bench): `bench --site bpt.localhost execute bpt.perangkat._check_umur`
Expected: FAIL, `AttributeError: ... 'alarm'`.

- [ ] **Step 3: Implement `alarm` and the hook**

One SQL read of Aktif rows matching any condition (`coalesce(terakhir_lapor, modified) < now - 5 min`, `antrian >
1000`, `karantina > karantina_dialarm`, `tertua < now - 3 d`); per row reasons in that order, then
`frappe.cache.set(frappe.cache.make_key(...), 1, ex=DETIK_ALARM, nx=True)`: only a True result writes; one
`Notification Log` (`type` "Alert", subject `PC <nama> (<jenis>, <bpt_kode>): <alasan, ...>`) per System Manager;
`karantina_dialarm` = `karantina` (flag, `db.set_value`). `hooks.py` `scheduler_events["cron"]` gains `"*/5 * * * *":
["bpt.perangkat.alarm"]` with a comment line. If `blokir` keeps Notification Log off the bell for System Managers
(check `bpt/blokir.py` `LAYAR`), the row still exists and the Bengkel page shows the state; note it, do not unblock.

- [ ] **Step 4: Cabut on the page**

Handler for `data-a="cabut"`: `frappe.confirm("Cabut PC <nama>? Sertifikat dan kuncinya langsung ditolak.")` (text
escaped), then `panggil("bpt.perangkat.cabut", {nama})`, alert "PC dicabut.", `muat()`. A refusal goes to the screen's
error line, never a dialog.

- [ ] **Step 5: Restart, build, run**

From the repo run `make dev` in the background; wait until `curl -s http://127.0.0.1:8001/api/method/ping` prints
`{"message":"pong"}`; then (cwd bench) `bench --site bpt.localhost clear-cache`, `bench --site cloud.localhost
clear-cache`, `bench build --app bpt`.
Run: `bench --site bpt.localhost execute bpt.perangkat._check_umur`
Expected: `ok`.
Run: `bench --site cloud.localhost execute frappe.get_hooks --args "['scheduler_events']"`
Expected: the `cron` map holds `*/5 * * * *` with `bpt.perangkat.alarm`.

- [ ] **Step 6: Commit**

```bash
git add bpt/perangkat.py bpt/hooks.py bpt/public/js/bengkel.bundle.js
git commit -m "feat(perangkat): stale and backlog alarm every 5 minutes; Cabut on the Bengkel page"
```

---

### Task 2.3c: Fake PC, real HTTP through nginx, Desk end to end

**Files:**
- Create: `tools/pc_tiruan.py`, `tools/uji_perangkat.sh`
- Modify: `tools/mesin_tiruan.py` (`--klien-cert`, `--klien-key`), `tools/e2e_salinan.sh` (checks 8 and 10),
  `bpt/perangkat.py` (`_uji_siapkan`, `_uji_tambah`, `_uji_bersihkan`)
- Docs: `.claude/rules/tools.md`, `.claude/skills/run-checks/SKILL.md`

**Interfaces:**
- Consumes: Phase 1 `tools/nginx_lokal.sh naik <rep> --perangkat <per>` (device host `https://localhost:8445`,
  upstream the bench as `cloud.localhost`), `<per>/gerbang_mesin`, `<per>/bpt_ca_perangkat.pem`, `<rep>/ca.crt`.
- Produces:
  - `python3.14 tools/pc_tiruan.py aktivasi --url U --jenis Mesin|SPBE --kode-file F --dir D [--ca PEM] [--gerbang-file
    G --host H]`: `openssl ecparam -genkey -name prime256v1 -noout` + `openssl req -new -subj /CN=pc` (the
    `OPENSSL` env or `/opt/homebrew/bin/openssl`), POST JSON per contract 2.1 (`versi_agen` "1.0.0"); writes the
    Decisions files 0600 (`os.open` with `O_CREAT|O_EXCL|O_NOFOLLOW`; refuses a non-empty `D`); prints `aktif <nama>
    <jenis>` and exit 0; HTTP error: prints `gagal <status> <first _server_messages text>`, exit 1; usage error exit 2.
    With `--gerbang-file` (dev, straight to the bench) it sends `X-BPT-Gerbang-Mesin` and, after activation, its own
    leaf as `X-BPT-Sertifikat`; with `--ca` it verifies the server and presents `klien.pem` + `kunci.pem`.
  - `pc_tiruan.py lapor --url U --dir D [...]` prints `perpanjang <true|false> waktu_server <iso>`;
    `pc_tiruan.py perpanjang --url U --dir D [...]` writes `*.baru`, renames over the old after a 200, prints
    `diperpanjang <sertifikat_sampai>`. Never prints the token, a key, a CSR or the code.
  - `tools/uji_perangkat.sh <rep folder> <per folder>`: real HTTP through the nginx harness; last line
    `uji_perangkat: semua lulus`, exit 1 on any failure, 2 on usage.
  - `perangkat._uji_siapkan(folder) -> str`, `_uji_tambah(kode_bpt, jenis, keluar) -> str` (the row name; the dashed
    code written to `keluar`, 0600, `O_EXCL|O_NOFOLLOW`), `_uji_bersihkan(folder) -> str`: refuse unless
    `sumber.cek_gerbang_boleh(frappe.local.site, <real conf>)` passes and the real `bpt_mode` is `sumber`.
    `_uji_siapkan` saves the current `bpt_ca_perangkat`, `bpt_mesin`, `bpt_mesin_gerbang` to
    `<folder>/uji_perangkat_lama.json` (0600), sets `bpt_ca_perangkat` = `<folder>/bpt_ca_perangkat.pem`, the gate secret
    from `<folder>/gerbang_mesin` (read from the file, never an argument), `bpt_mesin` 1, through
    `frappe.installer.update_site_config`. `_uji_bersihkan` deletes the rows the run made (names listed in
    `<folder>/uji_perangkat_baris`, flag set), their users and their retests' rows only if that file says so, and puts
    the old config back.

- [ ] **Step 1: Write `tools/uji_perangkat.sh` (the failing test)**

Bash, `set -euo pipefail`, the helpers style of `tools/uji_gerbang_mesin.sh` (`ok`/`GAGAL`, never prints secrets).
`B=/Users/nexiomacbookpro/Desktop/Projects/pertamina/bpt-bench` (or `$BPT_BENCH`), `U=https://localhost:8445`,
`CA=<rep>/ca.crt`, scratch `S=$(mktemp -d)` inside the script is fine (scripts may; the plan's own calls may not).
Steps (bench calls `(cd "$B" && bench --site cloud.localhost execute ...)` inside the script):

```text
siapkan       perangkat._uji_siapkan <per>
mesin         _uji_tambah SMD Mesin $S/kode_m; pc_tiruan aktivasi --jenis Mesin -> exit 0, "aktif PL-"; the 6 files
              0600 (stat -f %Lp = 600)
replay        a second dir, same kode file -> exit 1, "gagal 403 Kode aktivasi tidak sah"
balapan       (Review Focus 1) a new code; two aktivasi in the background on two dirs, wait -> exactly one exit 0 and
              one "gagal 403"; the row has one user
lapor         pc_tiruan lapor -> "perpanjang false"
kirim         mesin_tiruan.py --url $U --ca $CA --kunci D/token --klien-cert D/klien.pem --klien-key D/kunci.pem --n 2
              --seed <random> -> "baru 2"
spbe          _uji_tambah SMD SPBE; aktivasi --jenis SPBE -> ok; its token on bpt.spbe.kirim with its cert -> HTTP 417
              "Belum tersedia." (gate and jaga passed); its token on bpt.mesin.kirim -> 403
silang        the Mesin PC's token with the SPBE PC's certificate on lapor -> 403 (perangkat:sidik)
tanpa cert    lapor without a client certificate -> 403 from nginx
jenis lain    a Mesin code used with --jenis SPBE -> "gagal 403"; then with --jenis Mesin -> ok
cabut         bench execute bpt.perangkat.cabut --kwargs "{'nama': '<PL>'}" (Administrator); lapor -> 401 or 403;
              mesin_tiruan --n 1 -> exit 1
bersihkan     perangkat._uji_bersihkan <per> (also from a trap on EXIT)
```

- [ ] **Step 2: Run it and see it fail**

Fixtures (each its own call, repo cwd): `mktemp -d` (path `<S>`); `tools/ca_replikasi.sh init <S>/rep`;
`tools/ca_replikasi.sh server <S>/rep localhost`; `tools/ca_perangkat.sh root <S>/per`;
`tools/ca_perangkat.sh turunan <S>/per`. Docker must run (`docker info`), else record "belum dites: Docker mati".
Run: `tools/nginx_lokal.sh naik <S>/rep --perangkat <S>/per`
Expected: the device host line for `https://localhost:8445`.
Run: `tools/uji_perangkat.sh <S>/rep <S>/per`
Expected: FAIL at `mesin` (`pc_tiruan.py: No such file`).

- [ ] **Step 3: Implement `pc_tiruan.py`, `mesin_tiruan.py` flags and the bench helpers**

`mesin_tiruan.py`: `--klien-cert`/`--klien-key` both or neither (else `gagal_pakai`), loaded with
`konteks.load_cert_chain`. `pc_tiruan.py`: standard library only (runs on macOS `python3.14`), header comment with
usage, `subprocess.run([...], check=True)` with argument lists (no shell), keys never on argv (openssl writes them to
the 0600 path itself; `-out` into the state dir created 0700).

- [ ] **Step 4: Run it**

Run: `tools/uji_perangkat.sh <S>/rep <S>/per`
Expected: every line `ok`, last line `uji_perangkat: semua lulus`.
Run: `tools/uji_gerbang_mesin.sh https://127.0.0.1:8445 <S>/rep <S>/per`
Expected: still `uji_gerbang_mesin: semua lulus` (needs `tools/ca_perangkat.sh uji <S>/per` first, its own call, and a
minute after the previous run: the aktivasi rate).
Run: `tools/nginx_lokal.sh turun`
Expected: `Kontainer bpt-nginx-uji dihapus.`

- [ ] **Step 5: Move e2e checks 8 and 10 to PCs (Playwright included)**

Find the code: `grep -n "buat_mesin\|Tambah Mesin\|bengkel_mesin.key\|mesin.key" tools/e2e_salinan.sh` and the
Playwright file it runs for check 10 (`grep -rln "Tambah Mesin" tools/`).
- Check 8: the machine account becomes a PC: `perangkat._uji_tambah SMD Mesin <folder>/kode8` on the cloud, then
  `pc_tiruan.py aktivasi --url $WEB --host cloud.localhost --gerbang-file <folder>/gerbang_mesin --jenis Mesin --kode-file
  <folder>/kode8 --dir <folder>/pc8`; `mesin_tiruan.py` uses `--kunci <folder>/pc8/token --sertifikat-file
  <folder>/pc8/sertifikat.pem` (the real leaf, so the device check passes). `_uji_siapkan`/`_uji_bersihkan` need a
  device CA folder: `siapkan` makes one in `<folder>/per` with `tools/ca_perangkat.sh root` + `turunan` when missing.
- Check 10 (Playwright, the developer already signed in on `/desk/bengkel`): click "Tambah PC" on the new bengkel's
  row, keep jenis Mesin, "Buat kode"; read the code from `.bpt-rahasia input` and assert `.bpt-rahasia img.qr` is
  visible; write the code to `<folder>/kode10` (0600) from the test process; click Tutup; assert the code is gone from
  the DOM, `frappe.last_response` and `frappe.last_request`; run `pc_tiruan.py aktivasi` (dev mode) with it; reload
  the page: the row's PC shows "Aktif" and "lapor belum pernah"; run `pc_tiruan.py lapor`; reload: "antrian 0";
  `mesin_tiruan.py` posts one retest (`baru 1`); click "Cabut" and confirm; the PC shows "Dicabut"; `mesin_tiruan.py`
  then exits 1. The later Nonaktifkan steps stay, using this PC's account in place of the old machine. Screenshot
  `e2e_bengkel_pc.png` in the folder.
- Cleanup of both checks: `_uji_bersihkan`, the PC folders, the code files.

Run (repo cwd): `MULAI=8 tools/e2e_salinan.sh uji <e2e folder>`
Expected: checks 8, 9 and 10 pass, exit 0 (check 8 prints `sudah 10` on the resend).

- [ ] **Step 6: Docs and commit**

`.claude/rules/tools.md`: bullets for `pc_tiruan.py` (subcommands, the two modes, files, never prints a secret),
`uji_perangkat.sh` (fixtures, Docker, what each step proves, a minute between runs), the new `mesin_tiruan.py` flags,
checks 8 and 10 rewritten. `.claude/skills/run-checks/SKILL.md`: a row for `bpt/perangkat.py` (`perangkat._check`,
`_check_aktivasi`, `_check_umur`, then `uji_perangkat.sh`), and `bengkel.bundle.js` -> check 10.

```bash
git add tools/pc_tiruan.py tools/uji_perangkat.sh tools/mesin_tiruan.py tools/e2e_salinan.sh bpt/perangkat.py .claude/rules/tools.md .claude/skills/run-checks/SKILL.md
git commit -m "test(perangkat): fake PC, real HTTP through the device host, e2e checks 8 and 10 on PCs"
```

If check 10's Playwright code lives in its own `tools/*.mjs`, add that file to the `git add` line.

---

### Task 2.4: Version, docs, review

**Files:**
- Modify: `bpt/__init__.py`, `CLAUDE.md`, `.claude/rules/replikasi.md`, `.claude/rules/bengkel.md`

- [ ] **Step 1: Version**

`bpt/__init__.py`: `__version__ = "0.0.30"`.
Run (cwd bench): `bench --site bpt.localhost execute bpt.versi._check`
Expected: `ok`.

- [ ] **Step 2: CLAUDE.md**

- App map: `bpt/perangkat.py` (one paragraph: Perangkat Lokasi, `tambah`/`aktivasi`/`lapor`/`perpanjang`/`cabut`,
  `jaga`, the alarm cron, `bpt_ca_perangkat`, the contract path); the DocTypes list gains Perangkat Lokasi; hooks list
  gains the `*/5` cron; the `bpt/mesin.py` bullet says key-only machines are refused on the cloud; Bengkel bullet says
  "PCs" instead of "machines"; the restart list under `bench start` names `perangkat.alarm`.
- Commands: `perangkat._check`, `perangkat._check_aktivasi`, `perangkat._check_umur` (one line each in the existing
  style: rolled back, faked sumber, throwaway CA, needs seed_demo), and `tools/uji_perangkat.sh` in the Tools paragraph.

- [ ] **Step 3: Rules**

`.claude/rules/replikasi.md`: the "Site PCs" section completed (fields, the flag, codes and texts, the order of
`aktivasi`, `jaga` and its reasons, the 7-day overlap, renewal window, rate limits, alarm, audit file, what is never
logged, checks); Machine ingestion: device check in sumber, `SEMENTARA`, key-only machines refused on the cloud; token
gate paragraph: `METODE_PERAN`. `.claude/rules/bengkel.md` already updated in 2.2c: add Cabut and the status column.

- [ ] **Step 4: Review agents**

Run the `leak-hunter` agent on `bpt/perangkat.py`, `bpt/replikasi/auth.py`, `bpt/bengkel.py`, `bpt/mesin.py`,
`bpt/spbe.py`, `bpt/replikasi/akun.py`, `bpt/pengguna.py`, `bpt/hooks.py`, `bpt/public/js/bengkel.bundle.js` (focus:
Guest `aktivasi` as an oracle or a flood, a code or secret reaching a log or `form_dict`, a PC token reaching any other
method, a revoked or deactivated PC passing, stored HTML through `versi_agen` or a subject). Every finding: fix plus a
replay in the owning `_check` or `uji_perangkat.sh`, in this task. Then the `docs-sync` agent with the changed files
(`git diff --stat feat/perangkat-gerbang...HEAD`); fix what it reports.

- [ ] **Step 5: Final checks (each its own call; record the exact result)**

| Command (cwd) | Expected |
|---|---|
| `bench --site bpt.localhost execute bpt.perangkat._check` (bench) | `ok` |
| `bench --site bpt.localhost execute bpt.perangkat._check_aktivasi` (bench) | `ok` |
| `bench --site bpt.localhost execute bpt.perangkat._check_umur` (bench) | `ok` |
| `bench --site bpt.localhost execute bpt.mesin._check` (bench) | `ok` |
| `bench --site bpt.localhost execute bpt.mesin._check_kirim` (bench) | `ok` |
| `bench --site bpt.localhost execute bpt.bengkel._check` (bench) | `ok` |
| `bench --site bpt.localhost execute bpt.bengkel._check_paralel` (bench) | `ok` |
| `bench --site bpt.localhost execute bpt.replikasi.auth._check` (bench) | `ok` |
| `bench --site bpt.localhost execute bpt.replikasi.akun._check` (bench) | `ok` |
| `bench --site bpt.localhost execute bpt.pengguna._check` (bench) | `ok` |
| `bench --site bpt.localhost execute bpt.replikasi.skema._check` (bench) | `ok` |
| `bench --site bpt.localhost execute bpt.replikasi.log._check` (bench) | `ok` |
| `bench --site bpt.localhost execute bpt.blokir._check` (bench) | `ok` |
| `bench --site cloud.localhost execute bpt.perangkat_gerbang._check` (bench) | `ok` |
| `bench --site cloud.localhost execute bpt.replikasi.sumber._check_gerbang` (bench) | `ok` |
| `python3 deploy/nginx/render.py periksa` (repo) | `periksa: lulus` (decorators unchanged) |
| `tools/uji_perangkat.sh <S>/rep <S>/per` with the harness up (repo) | `uji_perangkat: semua lulus` |
| `MULAI=8 tools/e2e_salinan.sh uji <folder>` (repo) | exit 0 |

- [ ] **Step 6: Commit**

```bash
git add bpt/__init__.py CLAUDE.md .claude/rules/replikasi.md .claude/rules/bengkel.md
git commit -m "chore: v0.0.30, docs for site PC activation"
```

Before pushing (not part of this plan): `git log --format=%B feat/perangkat-gerbang..HEAD | grep -i co-authored` must
print nothing.
