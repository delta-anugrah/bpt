# Plan: kamera tabung stasiun 12 (webcam -> nexio-pro-vision -> agen-lokasi -> bpt -> BPT Live + on-prem)

Status: draft, 2026-11-15 (Abel). Open questions for Samuel: `docs/questions.md`. Demo target: every photo
is sent (no NG-only filter).

## Goal

Every cylinder gets one panorama photo from station 12 (PERTA PAS weighing), plus what the camera read: NRP
(serial) and production year, OK/NG. Samuel 2026-11-15: the photo is the cylinder's identity record; all
should be OK, an NG is still reported (the cylinder needs its identity renewed). The result is stored on the
cylinder's Retest Tabung in the cloud, shown in BPT Live's station 12 panel, and replicated with the photo to
the on-prem copy.

## Facts found (explore 2026-11-15)

- nexio-pro-vision (`~/Desktop/Projects/nexio-pro-vision`): webcam driver (OpenCV, proven on Windows only),
  OCR PP-OCRv6 small via ONNX Runtime (CPU ok, 0.5-1.6 s on a Mac), tools with regex `match_pattern`.
  Inspections in SQLite (`tool_results_json` holds OCR text and confidence); images saved only when the
  project's image saving is `all` or `ng` (jpg q92, `data/images/...`). API on 127.0.0.1:8000, reads open:
  `GET /api/inspections?project_id&since&limit`, `GET /api/inspections/{id}/snapshot` (JSON with
  `jpeg_base64`, q85). Outputs TCP JSON (9100), Modbus, MQTT; no inspection id or image path in them. The
  unroll/panorama feature is on Vicki's machine only (not on any branch here): pull it first.
- agen-lokasi: collector `POST /stasiun/v1/bacaan` keyed by `qr` (opened at station 1/2, closed at 18 or an
  afkir); station 12 accepts only `berat_aktual`; a second reading at a station replaces the first; the merge
  copies every station's `hasil` into the flat retest (an OCR `no_seri` would overwrite station 2's); no
  `bukti` sent; queue is JSON in SQLite, 1 MB per batch, nothing binary; https + client certificate only,
  activation only against a cloud (mode sumber).
- bpt: `mesin.kirim` versi 1 refuses unknown keys (`field-asing`), body 1 MB; `jejak[].bukti` is a file name
  `IMG-....jpg` only (`periksa.POLA_BUKTI`). Device host methods are a fixed list in three places
  (`perangkat_gerbang.METODE`, nginx `render.py`, `perangkat.METODE_PERAN`). The copy's fence refuses File
  writes on replicated rows unless `frappe.flags.bpt_replikasi`; replication never carried files. `twin.js` is
  generated from a standalone that is only on Jesse's Mac, so BPT Live additions go in `bpt_live.bundle.js`
  (pattern: `tandaNonaktif`, the twin's shadow root is open). Station 12's panel already lists "Retest terakhir
  · PERTA PAS" from `twin_snapshot.recent`.

## Decisions taken (Abel 2026-11-15)

- AI serial goes in its own fields, labelled as AI: "No. Seri (AI Kamera)", never `no_seri`.
- Demo: every photo sent. Production filter and retention: `docs/questions.md` P1-P5.
- On-prem gets the photos too.
- Open: how a cylinder is identified before station 12 (question 1). The plan keeps agen-lokasi's `qr`; the
  camera result is matched to the cylinder at station 12 (task B2).

## Tasks

### A. nexio-pro-vision (config, Vicki's branch)

- A1. Pull Vicki's unroll branch. Project for station 12: tools `nrp` (OCR, pattern of the NRP) and `prod`
  (OCR, year); image saving `all`, jpg. Note the tool ids: agen-lokasi reads `nrp`/`prod` by id.
- A2. Run on the demo Mac: `NEXIO_INFERENCE_DEVICE=cpu`, webcam or Vicki's recording. Confirm the API answers
  `GET /api/inspections` and `/snapshot` with the panorama.

### B. agen-lokasi (new module, PC BPT)

- B1. `agen/kamera.py`: poll `GET /api/inspections?since=` every second (127.0.0.1:8000, config
  `kamera.json`: url, project_id, tool ids), for each new inspection take status, `nrp` text and confidence,
  `prod` year, then `/snapshot` -> JPEG, scaled to at most 1600 px wide, q80, EXIF dropped, written 0600 to
  `<data>/foto/`. Remember the last inspection id (no double reads after a restart).
- B2. Match to a cylinder: the open cylinder whose station 12 reading (weight) is nearest in time, within
  `kamera.jendela_detik` (default 20 s), else table `kamera_yatim` (alarm `kamera-yatim`). Stored in its own
  table `kamera (qr, waktu, status, nrp, tahun, yakin, berkas)`, never in `bacaan`, so the scale's reading
  stays.
- B3. `_tutup` adds to the retest: `kamera_status`, `kamera_no_seri`, `kamera_tahun`, `kamera_yakin`, and jejak
  row 12 `bukti` = the photo's `IMG-<BPT>-12-<HHMMSS>-<n>.jpg` name.
- B4. Photo queue: after `mesin.kirim` answers `baru`/`sudah` for that `id_mesin`, queue `(id_mesin, file)`;
  sender posts multipart to `bpt.kamera.unggah` (https + client cert, same retry/backoff/quarantine as the
  retest queue; one photo per request). Delete the file 7 days after it was accepted. `lapor` adds the photo
  queue length.
- B5. Tests (unit + `tests/mesin` end to end with a fake nexio API), README, `tools/kamera_tiruan.py` (a fake
  nexio API serving sample panoramas, for demos without a webcam).

### C. bpt cloud

- C1. Retest Tabung fields, section "Kamera Stasiun 12" (hand-edited JSON, bump `modified`):
  `kamera_status` (Select: blank, OK, NG), `kamera_no_seri` "No. Seri (AI Kamera)", `kamera_tahun` "Tahun
  Buat (AI Kamera)", `kamera_yakin` (Percent), `kamera_cocok` (Check, derived in the controller: AI serial
  equals the cylinder's `no_seri` after folding spaces and dashes), `foto_kamera` (Attach Image, read only).
  All `field` in `skema.REPLIKA`; `kamera_cocok` in `mesin.TURUNAN`.
- C2. `mesin.kirim`: accept the four `kamera_*` keys (versi 1 stays: additive, old agents unaffected), types
  and ranges like `UKUR`; contract `2026-11-14-kontrak-perangkat-v1.md` gains them.
- C3. `bpt/kamera.py` `unggah(id_mesin, berkas)` (POST, Mesin PC token, `perangkat.jaga("Mesin")` first,
  `_kosongkan_form`, `_tanpa_galat` like `perangkat`): the retest by key `<user>:<id_mesin>` at the PC's BPT
  (else `retest-tidak-ada`, temporary: the retest may arrive later), JPEG magic and size <= 700 KB, decoded and
  re-encoded with Pillow (drops EXIF, refuses a non-image), saved as a private File attached to the retest's
  `foto_kamera` (replace on a resend: idempotent), change log through the document save, `utils.publish` for
  the twin. Rate limit per account. Add to `perangkat_gerbang.METODE`/`JALUR`, `perangkat.METODE_PERAN`
  (Mesin BPT), nginx `render.py` (location, body 1m) and `gerbang_dev.py`; audit line per call in
  `bpt.kamera.log`, never the image.
- C4. Who sees the photo: Frappe's private file check follows the attached retest (`peran` scope). Run
  `leak-hunter`: another BPT's photo by URL, File list/get_value, print, v1/v2 resource, the copy.
- C5. Laporan: NG kamera and "serial tidak cocok" counts in Rekap Harian and one Dasbor Proses chart
  (`dasbor.GRAFIK` function); Samuel: NG must be reported.
- C6. Sample data: `seed_demo`/Mesin Demo give sample BPTs camera fields and a few sample panoramas
  (`public/images/contoh_kamera_*.jpg`, generated, no real cylinder ids) so demo-bpt shows the panel.

### D. Replication of the photos to on-prem

- D1. `sumber.foto(versi, nama)` (GET, in `sumber.METODE`, nginx gate list, `_jaga()`): the JPEG of one
  retest's `foto_kamera` as base64 in JSON (<= 1 MB), only for a REPLIKA retest.
- D2. Copy: after `terapkan`, a retest written with a `foto_kamera` URL whose file is missing locally goes to
  a queue (`Status Replikasi` field or a small DocType `Antrian Foto`); `putaran` fetches up to N photos per
  round after the pages (budget inside `DETIK_PUTARAN`), saves them as private Files with
  `frappe.flags.bpt_replikasi` (the fence allows it), same file name. `cocok` compares the URL string as now;
  a missing local file is re-queued by `malam`.
- D3. Checks: `sumber._check` part for `foto`, `salinan._check_putaran` photo step, e2e check 12 (a PC Mesin
  with a fake nexio: retest + photo on the cloud, then the copy holds the photo and its BPT Live shows it).

### E. BPT Live

- E1. `api.twin_snapshot` adds `kamera`: the latest 6 retests of the BPT's day with a `foto_kamera` (name,
  tabung, waktu, status, AI serial, cocok, photo URL), only fields the caller may read.
- E2. `bpt_live.bundle.js`: a "Kamera Stasiun 12" card in the controller's shadow root, shown while the twin's
  station 12 panel is open (MutationObserver on the twin's open shadow root; fallback a "Kamera" button), with
  the newest photo large, the others as thumbnails, AI serial, OK/NG chip, "tidak cocok" warning; click opens
  the panorama full width and "Buka retest" goes to the form. Text via `textContent`, URLs only from the
  snapshot. Live through the existing `bpt_twin` refetch. Works on the copy (local files).
- E3. Tests: `tools/twintest`/a new `tools/kamera_desk.mjs` (card shows, live update after an upload, another
  BPT's photo 403), Desk crawl.

### F. Demo runbook (laptop)

`cloud.localhost` (sumber) + `onprem.localhost` (salinan) as in `tools/e2e_salinan.sh`, `gerbang_dev.py` in
front, Bengkel page Tambah PC -> `agen aktivasi`, `stasiun_tiruan.py` for stations 1-11 and 13-18 with the
same `qr`, nexio-pro-vision (webcam or recording) for station 12, BPT Live on both sites.

## Order

A1-A2 and C1-C3 first (they unblock everything), then B1-B4, E1-E2, D1-D3, C5-C6. Each repo on its own
branch (`feat/kamera-stasiun-12`). After each part: its `_check`s, `/run-checks`, `docs-sync`, `leak-hunter`
for C3/C4/D1/E1. Bump `__version__` in the PR.
