# Surat Perintah Kerja (SPK) per BPT

Request (Abel, 2026-11-15, from Pertamina): upload the SPK document per BPT next to Alokasi Tabung.

Decisions (Abel 2026-11-15):
- Upload only, no template: a scanned PDF of the signed letter.
- A history per BPT (option A): every SPK stays, with its number, date and period. Never overwritten.
- Pertamina uploads for every BPT, Pertamina MOR for its own MOR's BPTs. The owner (Pemilik BPT) only sees and
  downloads its own BPT's SPKs. Operators (BPT User) see nothing.
- In the hybrid split the SPK and its file reach the cloud, so owners (who sign in on the cloud) see them.

## DocType `Surat Perintah Kerja` (module BPT, not submittable, not in `skema.REPLIKA`)

Naming `SPK-.YYYY.-.#####` (`autoname`), title field `nomor`, sort `tanggal desc`, `track_changes` 1.

| fieldname | type | notes |
|---|---|---|
| `alokasi` | Link Alokasi Tabung, reqd, in list, standard filter | label "BPT". Fixed after insert. |
| `mor` | Data, read only, fetch_from `alokasi.mor`, in list, standard filter | label "MOR"; scope key |
| `plant_floor` | Link Plant Floor, read only, hidden, fetch_from `alokasi.plant_floor` | scope key for owners; push key |
| `nomor` | Data, reqd, in list | label "Nomor SPK", 1-140 chars, no control characters, no `<` or `>` |
| `tanggal` | Date, reqd, in list | label "Tanggal SPK" |
| `berlaku_dari` | Date, reqd | label "Berlaku dari" |
| `berlaku_sampai` | Date, reqd | label "Berlaku sampai"; >= `berlaku_dari` |
| `berkas` | Attach, reqd | label "Dokumen SPK (PDF)". Fixed after insert. |
| `keterangan` | Small Text | at most 1000 chars, no `<` or `>` |
| `dibatalkan` | Check | label "Dibatalkan" (instead of deleting) |
| `alasan_batal` | Small Text | `depends_on` and `mandatory_depends_on` `dibatalkan`; at most 1000 chars, no `<` or `>` |
| `sidik` | Data, read only, hidden | SHA-256 hex of the PDF, set by the controller |
| `diubah_salinan` | Datetime, read only, hidden | cloud only: the copy's `modified` last applied |

Permissions (DocPerm): System Manager all; Pertamina read, write, create, report, export; Pertamina MOR read,
write, create, report; Pemilik BPT read, report. Nobody but System Manager has delete. BPT User: none.

## Rules (module `bpt/spk.py`; names other modules rely on)

- `DT = "Surat Perintah Kerja"`, `BERKAS_MAKS = 10 * 1024 * 1024` (bytes), `TEKS_MAKS = 1000`.
- `periksa_pdf(isi: bytes) -> str`: raises `ValueError` unless `0 < len(isi) <= BERKAS_MAKS` and `isi` starts with
  `b"%PDF-"`; returns the SHA-256 hex. The only PDF check, used by the controller and the cloud endpoint.
- `KIRIM = ("nomor", "tanggal", "berlaku_dari", "berlaku_sampai", "keterangan", "dibatalkan", "alasan_batal")`:
  the metadata the copy pushes (plus `name`, `plant_floor`, `sidik`, `diubah`).
- `teks_sah(nilai, maks) -> bool`: str, length within `maks`, no control characters except `\n` `\r` `\t` in
  Small Text, no `<` or `>`. Shared by the controller and the endpoint.
- Scope, `kondisi` (permission_query_conditions) and `boleh` (has_permission), built on `alokasi._lingkup`:
  System Manager / Pertamina every row; Pertamina MOR rows of its MOR (read and write; create only for an Alokasi
  row of its MOR); Pemilik BPT read/report/print/export of rows whose `plant_floor` is one of its Plant Floors
  (never write); BPT User and everyone else nothing (an operator also holds no DocPerm). Guest nothing.
- Controller `validate`:
  - `alokasi` and `berkas` cannot change after insert (unless `frappe.flags.bpt_replikasi`).
  - `berkas` must be a File whose `file_url` equals it, private (`/private/files/`), and either attached to this
    document already or unattached and owned by the session user (no pointing at someone else's private file);
    its content goes through `periksa_pdf`; `sidik` is set from it. A non-private upload is refused with a plain
    Indonesian message (the form uploads private: `public/js/surat_perintah_kerja.js` sets the uploader private).
    No other File row may share that `file_url` ("Dokumen yang sama sudah dipakai SPK lain."; the cloud's push
    excepted).
  - date order (only when both dates are set), text rules, `alasan_batal` required when `dibatalkan`.
  - the scope once more at the end (`boleh`, create or write), after `mor`/`plant_floor` come from the Alokasi row:
    `Document.insert` checks create before the name is set, so a `name` of an own-MOR SPK could carry another
    MOR's `alokasi` past it.
- An SPK's `plant_floor` and `mor` follow its Alokasi row (`ikut_alokasi`, one SQL update, `modified` bumped so the
  push sends it): at the end of `alokasi.sinkron` and on Alokasi Tabung `on_update`.
- File guards (leak hunt 2026-11-15): `replikasi.kunci.jaga_url` (File `override_doctype_class`, before Frappe's own
  `before_insert`/`validate`, every File, not only SPK): a caller points a row at a local `file_url` only when it can
  already download that URL, and only a normalised flat path directly under `/files` or `/private/files` (`handle_is_private_changed` moves the file named by the URL's last part), and never changes `file_url` and `is_private` in one save (Frappe's `upload_file` took a bare `file_url` and handed the caller a row it owns on
  another user's private file), and makes a row public only when no other row shares its file; Administrator,
  System Managers and `frappe.flags.bpt_replikasi` pass. `spk.jaga_berkas`: no new File, nor a `file_url`/
  `is_private` change, on an SPK's URL or content, System Managers included; and no File attached to an SPK the caller cannot write (`frappe.client.insert` skips `upload_file`'s check). `spk.kondisi_berkas` (File
  permission_query_conditions): an SPK's File is listed only to who may read that SPK.
  `peran.saring` drops from `get_open_count`'s `items` the DocTypes the user may not read (an operator learned its
  BPT's SPK count from the Alokasi form).
- `on_trash`: refused in mode sumber and salinan (the copy pushed it; the cloud only mirrors) unless
  `frappe.flags.bpt_replikasi`; in tunggal only a System Manager (DocPerm) deletes.
- Mode sumber (the cloud): every insert, update or delete of an SPK, and every File attached to one, is refused
  unless `frappe.flags.bpt_replikasi` (like `alokasi.cek_tulis`); the screens are read-only there (no create
  button: DocPerm on the cloud is irrelevant because Pertamina accounts are refused on the cloud, and owners hold
  read only).
- Downloads: the file is private; Frappe serves `/private/files/...` only to a user with read on the attached
  document, so `boleh` is the download fence. Check it for owner (own BPT ok, other BPT refused), operator
  (refused), MOR user (other MOR refused), Guest (refused).

## Screens

- Alokasi sidebar (`workspace_sidebar/alokasi.json`): a second item "Surat Perintah Kerja" (DocType link).
- Alokasi Tabung form: a connections link to its SPKs (`links` in the DocType JSON).
- List: indicator Dibatalkan (red) / Berlaku (green, today within the period) / Kedaluwarsa (grey) /
  Belum berlaku (blue), `public/js/surat_perintah_kerja_list.js`.
- Indonesian labels only, no `__()`. No error dialog on a kept screen in normal use.
- Blocking/allow-lists (`bpt/blokir.py`, `bpt/peran.py`, skill `/blokir-access`): the new DocType reachable for
  System Manager, Pertamina, Pertamina MOR, Pemilik BPT; unreachable for BPT User.

## Hybrid push (copy -> cloud), the second write path after Alokasi

### Cloud endpoint `bpt.replikasi.sumber.spk` (POST, in `METODE`, every gate layer like `alokasi`)

- multipart form: `versi`, `baris` (JSON list, at most `SPK_BARIS = 200` rows, at most `SPK_BYTE = 400_000` bytes),
  and optionally one file part `berkas` with `berkas_untuk` = the name of the one row it belongs to.
- Each row exactly `{name, plant_floor, sidik, diubah, nomor, tanggal, berlaku_dari, berlaku_sampai, keterangan,
  dibatalkan, alasan_batal}`; validated whole (one bad row refuses the call, 417): name matches
  `SPK-\d{4}-\d{5,}`, `plant_floor` `nama_sah`, `sidik` 64 lowercase hex, `diubah` `diubah_sah`, dates ISO
  `YYYY-MM-DD` with `berlaku_dari <= berlaku_sampai`, texts `spk.teks_sah`, `dibatalkan` int 0/1, names unique.
  The file part, when present: `berkas_untuk` names a row of this call, `periksa_pdf` passes, and its SHA-256
  equals that row's `sidik`, else 417.
- Per row, answered as `hasil[name]` in `baru`, `diubah`, `lewat`, `perlu_berkas`, `tidak_ada`, `tolak`:
  - no Alokasi row with that `plant_floor` on the cloud: `tidak_ada`;
  - SPK not on the cloud and no matching file part: `perlu_berkas`; with it: inserted under the same `name`
    (private File `<name>-<12 random hex>.pdf`, never a guessable URL, attached to it, `berkas` set, `sidik`,
    `diubah_salinan` = `diubah`), `baru`;
  - SPK on the cloud with another `sidik`: `tolak` for that row only (a call-level 417 would block every later
    push); the copy counts it `tidak_sah`, audits it and moves past it (the daily full push sends it again);
  - SPK on the cloud, `diubah` newer than `diubah_salinan`: metadata updated, `diubah`; else `lewat`.
  Rows are read `for update`; writes carry `frappe.flags.bpt_replikasi`. Any unexpected error: rollback, generic
  417 "Gagal memproses", audit line with the class name only. Never a 500, never the file or the form in a log.
- nginx gate: `location = /api/method/bpt.replikasi.sumber.spk` POST with `client_max_body_size 12m` (the other
  locations stay at the server's 2m); `deploy/nginx/render.py` (METODE_SAH, the per-method body size and its
  self-checks), `tools/gerbang_dev.py` and every "five methods" check follow.

### Copy side `salinan.dorong_spk(klien)` (after `dorong_alokasi` in `_putaran`, same failure handling)

- Mode salinan only. Rows with a `plant_floor` whose `modified` is after `Status Replikasi.spk_terkirim`, or all of
  them once a day (`spk_penuh` not today), oldest first, cut in calls of at most `SPK_BARIS` rows / `SPK_BYTE`.
- Then for each row answered `perlu_berkas`, a call with just that row and its file (read from the File, its
  SHA-256 checked against `sidik`; a mismatch or a missing file is counted `tidak_sah` and skipped), at most
  `SPK_BERKAS_PUTARAN = 5` files a round; the rest wait for the next round.
- The watermark moves only over rows fully done (answered anything but `perlu_berkas`, or sent their file),
  in `modified` order, so a row whose file waits holds every later row back for the next round. Rows that fail
  the cloud's own row checks locally (`sumber` validators shared) are counted `tidak_sah`, left out.
- New `Status Replikasi` fields `spk_terkirim` (Datetime) and `spk_penuh` (Date), hand-edited JSON.
- `Klien.spk(baris, berkas=None, berkas_untuk=None)`: multipart POST through the same session (streamed, size cap,
  redirects off).

## Tests

- `bench --site bpt.localhost execute bpt.spk._check` (rolled back): fields, DocPerms, scope per role through
  get_list and has_permission (Pertamina, mor3, pemilik.smd own/other, operator.smd, Guest), the `berkas` rules
  (public file refused, someone else's file refused, non-PDF refused, over the cap refused, sidik set, fixed after
  insert), `alokasi` fixed, dates, texts, delete refused outside tunggal, cloud refusals in a faked sumber,
  private-file download decision (`File.is_downloadable`) per role.
- `sumber._check` / a new `sumber._check_spk` and `salinan._check_spk` (rolled back, faked klien) for the endpoint
  and the push: validation, every answer, replay, late push, sidik mismatch, file cap, watermark, file budget.
- `python3 deploy/nginx/render.py` self-checks; `tools/uji_gerbang.sh` where it runs.
- Two-site test `tools/e2e_salinan.sh` check 12: an SPK with a PDF on onprem.localhost reaches cloud.localhost
  with its file; the owner downloads it there.
- Playwright `node tools/spk_desk.mjs` on bpt.localhost (tunggal): Pertamina uploads a PDF SPK from the form; mor3
  sees only MOR 3's; pemilik.smd sees and downloads its own, gets 403 on another BPT's file; operator.smd sees no
  SPK screen; no error dialog.
