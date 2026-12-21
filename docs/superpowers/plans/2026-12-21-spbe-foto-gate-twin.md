# Gate photo, real trucks in SPBE Live, simulation button: Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** One CCTV photo per gate pass stored with its visit on the cloud, SPBE Live drawing real visits (UJBS) driving in and out, and a cloud-only "Simulasi truk" button with "Hapus data simulasi".

**Architecture:** spbe-gate's edge grabs a frame and keeps it in its outbox; agen-lokasi reads it over the loopback serah API and posts it to a new bpt door `spbe.unggah_foto`; bpt stores it on Kunjungan SPBE behind the CCTV Gate rule. SPBE Live reads a scoped visit feed (`spbe_live.kunjungan`) and animates queued arrivals and departures; the simulation writes visits through `spbe._tulis` and a minute cron closes them.

**Tech Stack:** Frappe (bpt, Python 3.14, hand-edited DocType JSON), three.js (twin_spbe.js, hand-written), FastAPI + SQLAlchemy + Alembic (spbe-gate edge), Python stdlib agent (agen-lokasi), ffmpeg on the PC.

**Spec:** `docs/superpowers/specs/2026-12-21-spbe-foto-gate-twin-design.md`

## Global Constraints

- Repo text English; UI text Indonesian, no `__()`. No em dash anywhere.
- No `developer_mode`: DocType JSON edited by hand, bump `modified` on every edit.
- Photo: WebP, 960 px wide, about 50 KB (aim at most 80 KB); cloud refuses over 200 KB or over 1920 x 1920 px, header checked before decode.
- Photo visibility = CCTV Gate rule: System Manager, Pertamina, Pertamina MOR of that SPBE's MOR, Setelan Akses `cctv` on. SPBE owner/operator never see a photo (403), though they read the visit.
- `spbe_live.DATA_ASLI = ("UJBS",)`; simulation only for SPBEs in it.
- Simulation roles: System Manager, Pertamina MOR of that SPBE's MOR. Modes tunggal and sumber; refused in salinan. At most 20 presses per user per hour, at most 5 open simulated visits per SPBE; a simulated visit closes about 3 minutes after it opens.
- A photo failure never delays or blocks the barrier.
- No error dialog on a kept screen; boot never fails.
- bpt `__version__` bumped in the PR (0.0.129 or the next free one: check `git tag` first).
- Every shell command in agent briefs: one simple command per call, no `$(...)`, loops or subshells; Read/Grep tools for reading.

## Review Focus

- An SPBE owner (pemilik.smd owns CNR; a UJBS owner made in the test) reading a visit with a photo: the visit shows, `foto_*` empty in `spbe.data`, the private file URL answers 403. Test in Task 1.
- A photo uploaded before its visit reached the cloud: `tunda` (`visit-tidak-ada`), the agent retries, never drops. Tests in Tasks 2 and 6.
- The twin page opened while trucks are inside, then a close event: the truck is parked at its dock at load and drives out, never pops mid-road. Test in Task 4.
- Two presses of Simulasi within a second, and a 6th open simulated visit: 5 open max refused with a text, no duplicates. Test in Task 3.
- ffmpeg hanging or the camera offline at gate-in: the decision and barrier proceed on time, the failure logged, no photo row. Test in Task 5.

---

### Task 1 (bpt): fields, photo rule, File scope, `spbe.data`

**Files:**
- Modify: `bpt/bpt/doctype/kunjungan_spbe/kunjungan_spbe.json` (add `foto_masuk`, `foto_keluar` Attach Image read only; `simulasi` Check read only default 0; bump `modified`)
- Modify: `bpt/replikasi/skema.py` (`foto_masuk`, `foto_keluar` `tidak`; `simulasi` sent)
- Modify: `bpt/cctv.py` (new helper), `bpt/kamera.py` or a sibling in File's `permission_query_conditions` and the private-file guard (`bpt/replikasi/kunci.py` `BerkasKunci.jaga_url` / File has_permission path already used by `spk`), `bpt/spbe.py` (`data`, `KOLOM_KUNJUNGAN`), `bpt/hooks.py` if a new hook entry is needed
- Test: `spbe._check_foto_lihat` (new, in `bpt/spbe.py` or `bpt/cctv.py` beside `_check`)

**Interfaces:**
- Produces: `cctv.boleh_lihat(spbe: str, user: str | None = None) -> bool` (True for Administrator/System Manager; Pertamina; Pertamina MOR whose `bpt_mor` equals the SPBE's `mor`; all only with `akses.boleh("cctv", user)`; False for the SPBE roles and everyone else; never raises). Field names `foto_masuk`, `foto_keluar`, `simulasi` on Kunjungan SPBE.

- [ ] Step 1: write `_check_foto_lihat`: attach a throwaway private File to a UJBS visit's `foto_masuk`; assert per user: Administrator, `pertamina`, `mor3` see it in `spbe.data` and in `frappe.get_list("File")`; `operator.cnr`, `pemilik.smd` and a throwaway UJBS SPBE User get empty `foto_masuk` from `spbe.data`, no row from File list, and `frappe.has_permission` on the File False; `mor3` with Setelan Akses `cctv` off: empty. Rolled back.
- [ ] Step 2: run `bench --site bpt.localhost execute bpt.spbe._check_foto_lihat`, expect FAIL.
- [ ] Step 3: implement the JSON fields, skema entries, `cctv.boleh_lihat` (reuse `daftar`'s role, `akses.boleh` and `peran.lingkup_spbe` logic, refactor `daftar` to share it), the File scope and guard, `spbe.data` blanking.
- [ ] Step 4: `bench --site bpt.localhost migrate`, then the new check, `bpt.replikasi.skema._check`, `bpt.cctv._check` (on cloud2.localhost as documented), `bpt.spbe._check_data`, `bpt.kamera._check`: all PASS.
- [ ] Step 5: commit `feat(spbe): gate photo fields and the CCTV rule for who sees them`.

### Task 2 (bpt): door `spbe.unggah_foto`

**Files:**
- Modify: `bpt/spbe.py` (door), `bpt/perangkat_gerbang.py` (`METODE` +1 = 14), `bpt/perangkat.py` (`METODE_PERAN` Gate SPBE), `bpt/replikasi/auth.py` (token list), `docs/superpowers/specs/2026-11-14-kontrak-spbe-v1.md` (new section: the photo door)
- Test: `spbe._check_foto` (new)

**Interfaces:**
- Consumes: Task 1 fields.
- Produces: `POST /api/method/bpt.spbe.unggah_foto`, multipart fields `visit_id` (uuid string), `jenis` (`masuk`|`keluar`), `sha256` (64 lowercase hex), file part `berkas`. Answer `{"versi": 1, "id": <request id>, "hasil": "ok"|"sudah"|"tunda"|"tolak", "alasan"?: str}`. `alasan` values: `visit-tidak-ada` (tunda), `batas-harian` (tunda), `sibuk` (tunda), `parameter`, `foto-besar`, `foto-piksel`, `foto-format`, `foto-sidik`, `spbe-lain` (tolak). Same guard order as `kamera.unggah`: `perangkat._kosongkan_form`, mode sumber, Gate SPBE role exact, call limit, `perangkat.jaga("SPBE")`. Daily budget `bpt_spbe_foto_harian` (site config, default 2000 per SPBE). Stored as a private File (`attached_to_doctype` Kunjungan SPBE, field set), bytes as sent; `sudah` when the field already holds a file; `publish_spbe` after commit.

- [ ] Step 1: write `_check_foto` on a faked sumber like `kamera._uji_unggah` (reuse its fakes): ok then `sudah`; unknown visit `tunda/visit-tidak-ada`; another SPBE's visit `tolak/spbe-lain`; 201 KB `foto-besar`; header 1921 px wide `foto-piksel` without decoding; PNG `foto-format`; wrong sha `foto-sidik`; bad jenis `parameter`; budget at cap `tunda/batas-harian`; a PC BPT token refused; tunggal refused. Files removed from disk afterwards.
- [ ] Step 2: run `bench --site bpt.localhost execute bpt.spbe._check_foto`, expect FAIL.
- [ ] Step 3: implement the door and wiring, contract section.
- [ ] Step 4: run `_check_foto`, `bpt.spbe._check_kirim`, `bpt.perangkat._check_umur`, `bench --site cloud.localhost execute bpt.perangkat_gerbang._check`, `bpt.replikasi.auth._check`: PASS (restart `bench start` first: hooks/auth lists).
- [ ] Step 5: commit `feat(spbe): photo door for the PC SPBE (spbe.unggah_foto)`.

### Task 3 (bpt): `bpt/spbe_live.py` feed, simulation, close cron, delete

**Files:**
- Create: `bpt/spbe_live.py`, `bpt/spbe_contoh/` (3 to 4 WebP CCTV-like gate frames, each at most 80 KB; take them from the UJB gate test footage if available, else render a plain placeholder frame labelled "CONTOH CCTV")
- Modify: `bpt/hooks.py` (cron `* * * * *` `bpt.spbe_live.tutup_simulasi`), `bpt/peran.py` `METODE_FITUR` (`bpt.spbe_live.` under `spbe_live`), `bpt/blokir.py` allow-lists if the method needs it
- Test: `spbe_live._check`

**Interfaces:**
- Consumes: Task 1 fields, `spbe._tulis(jaga, d)` (visit data dict as the gate sends it, kontrak-spbe-v1), `utils.publish_spbe`, Master SPBE rows (as `dokumen_spbe.simulasi` picks them).
- Produces:
  - `DATA_ASLI = ("UJBS",)`
  - `kunjungan(spbe: str, sejak: str | None = None) -> dict` GET, `{"data_asli": bool, "bisa_simulasi": bool, "kursor": str, "kunjungan": [{"id", "flow", "state", "plate", "driver_name", "company_name", "gate_in_at", "gate_out_at", "simulasi"}]}`; without `sejak` the IN_SITE visits plus those changed in the last 10 minutes; cursor = `"<modified>|<name>"`; scoped by `frappe.get_list` (so `data_kendaraan` also applies); `akses.wajib("spbe_live")`; an SPBE the user cannot read answers `data_asli: false` and an empty list.
  - `simulasi(spbe: str, flow: str = "") -> dict` POST, flow `RECEIVING`|`DISPATCH`|"" (alternate), returns `{"id": visit id}`; refusals as `frappe.throw` with Indonesian text ("Simulasi hanya untuk SPBE uji.", "Maksimal 5 truk simulasi di dalam.", "Terlalu sering, coba lagi nanti.").
  - `hapus_simulasi(spbe: str) -> dict` POST, `{"dihapus": n}`; document API delete (Deleted Document kept) of `simulasi` 1 visits and their File rows; the sample photo on disk stays.
  - `tutup_simulasi()` cron: open simulated visits older than 180 s become COMPLETED with `gate_out_at` and `foto_keluar`, then `publish_spbe`. No-op when none.
  - `bisa_simulasi(spbe: str, user: str | None = None) -> bool`.
- [ ] Step 1: write `_check`: per role feed (Pertamina UJBS rows; mor3 UJBS; `operator.cnr` and `pemilik.smd` UJBS empty, `data_asli` false); `data_kendaraan` off for mor3: empty; simulasi refused for Pertamina, owners, operators, Guest, a non-DATA_ASLI SPBE, salinan; System Manager and mor3 ok; 6th open refused; 21st press refused; visit has `simulasi` 1, `foto_masuk`, no `bast_kg`, no Mutasi Stok SPBE row; `tutup_simulasi` with time moved 181 s closes it with `foto_keluar`; `hapus_simulasi` leaves no simulated visit and no File row, Deleted Document rows present, a real visit untouched. Rolled back.
- [ ] Step 2: run `bench --site bpt.localhost execute bpt.spbe_live._check`, expect FAIL.
- [ ] Step 3: implement.
- [ ] Step 4: run it, plus `bpt.akses._check`, `bpt.blokir._check`, `bpt.spbe._check_kirim`, `bpt.replikasi.log._check` (writes through `_tulis` are logged): PASS. Restart `bench start` (hooks).
- [ ] Step 5: commit `feat(spbe-live): visit feed, simulation button backend and its cleanup`.

### Task 4 (bpt): SPBE Live twin and Data Kendaraan UI

**Files:**
- Modify: `bpt/public/js/spbe_live/twin_spbe.js`, `bpt/public/js/spbe_live.bundle.js`, the Data Kendaraan bundle (`bpt/public/js/data_kendaraan*.js`, find by page name `data-kendaraan`)
- Test: `tools/spbe_live_desk.mjs` (extend), `tools/kendaraan_desk.mjs` (extend)

**Interfaces:**
- Consumes: Task 3 `kunjungan`, `simulasi`, `hapus_simulasi`; realtime `bpt_spbe` on doc room SPBE/<code> (`frappe.realtime.doc_subscribe`); Task 1 fields in `spbe.data`.
- Produces (twin API inside twin_spbe.js): `twin.dataAsli(aktif: bool)` stops the random trucks; `twin.kunjungan(list)` merges visits: new IN_SITE → entry queue; COMPLETED/CANCELLED → exit queue; first call places IN_SITE trucks at their dock without animation.
- Behaviour: RECEIVING → unload truck, DISPATCH → load truck; truck board shows plate, driver, company; entry starts at the road start and runs the existing entry steps; one truck per flow inside, others queue at the road; an exit for a truck still queued for entry waits. Poll every 30 s and on each `bpt_spbe` event with the last cursor. Buttons "Simulasi truk" (menu: Truk bongkar / Truk muat) and "Hapus data simulasi" (confirm dialog with the count) only when `bisa_simulasi`. Data Kendaraan: thumbnails "Foto masuk"/"Foto keluar" opening the full image, pill "Simulasi". All values escaped.
- [ ] Step 1: extend `tools/spbe_live_desk.mjs`: as Administrator on UJBS press Simulasi, assert a truck appears at the road start (its x within the road's first 10 % ) and later past the barrier; reload mid-visit: truck at dock, not mid-road; run `bpt.spbe_live.tutup_simulasi` via bench after moving time or wait, assert exit; press Hapus, assert no simulated truck; as `operator.cnr` no buttons; no console error, no dialog. Extend `tools/kendaraan_desk.mjs`: photo thumbnail for mor3, none for an owner, pill shown.
- [ ] Step 2: run them, expect FAIL.
- [ ] Step 3: implement; `bench build --app bpt`.
- [ ] Step 4: run both tests and `node tools/fiori_desk.mjs`: PASS.
- [ ] Step 5: commit `feat(spbe-live): real trucks drive in and out, simulation buttons, photos in Data Kendaraan`.

### Task 5 (spbe-gate, branch from `origin/dev`): capture and outbox photos

**Files:**
- Create: `edge/spbe_edge/foto_gate.py` (capture), Alembic migration (next number after the latest on dev) for table `gate_photos` (`photo_id` uuid pk, `visit_id` uuid, `jenis` text check in masuk/keluar, `sha256` text, `path` text, `size` int, `created_at`, `sent_at` null), tests `edge/tests/test_foto_gate.py`, `edge/tests/test_serah_foto.py`
- Modify: the orchestrator where gate-in is decided and gate-out accepted (`edge/spbe_edge/orchestrator/controller.py`), `edge/spbe_edge/serah.py`, config (`config.example.yaml`, `config.dev.yaml`: `cctv.url` default empty = off, `cctv.timeout_s` 4, `foto_dir`), `docs/SPEC-EDGE.md`, `docs/SPEC-SYNC-BPT.md` if present, `deploy/pc-spbe` installer to pass the camera URL from `cctv/setelan` to the edge config.

**Interfaces:**
- Produces: `async def ambil_foto(url: str, timeout_s: float) -> bytes | None` (ffmpeg `-rtsp_transport tcp -i <url> -frames:v 1 -vf scale=960:-2 -c:v libwebp -quality 70 -f webp pipe:1`, kill on timeout, None on any failure, logged). Fired as a background task on gate-in accept and gate-out accept; never awaited by the decision. Serah: `GET /v1/outbox/photos?limit=50` → `{"photos": [{"photo_id", "visit_id", "jenis", "sha256", "size"}]}` unsent only; `GET /v1/outbox/photos/{photo_id}` → `image/webp` bytes; `POST /v1/outbox/photo-acks {"photo_ids": [...]}` → marks sent and deletes the file. Same bearer as the other serah routes.
- [ ] Step 1: tests: ffmpeg faked success stores one row and a file; timeout returns None within timeout + 1 s and the decision path's barrier command is emitted without waiting; failure leaves no row; serah list/get/ack with and without token; ack deletes the file; unknown id 404.
- [ ] Step 2: run `uv run pytest edge/tests/test_foto_gate.py edge/tests/test_serah_foto.py -q` from `edge/`, expect FAIL.
- [ ] Step 3: implement.
- [ ] Step 4: run the two files, then the whole edge suite `uv run pytest -q`: PASS; `uvx ruff check --select F`.
- [ ] Step 5: commit `feat(edge): one CCTV photo per gate pass in the outbox`.

### Task 6 (agen-lokasi, branch from `origin/main`): upload the photos

**Files:**
- Modify: `agen/sumber_spbe.py` (read `/v1/outbox/photos`, fetch bytes, post), `agen/kirim.py` or the multipart helper `kamera.unggah` already uses, tests `tests/test_sumber_spbe_foto.py` (with `tests/serah_palsu.py` and `tests/awan_palsu.py` extended), `README.md`
- **Interfaces:** Consumes Task 5 serah routes and Task 2 door. After each events batch is acked, list photos; for each: GET bytes, check sha256 locally, POST `bpt.spbe.unggah_foto` multipart; `ok`/`sudah`/`tolak` → photo-ack (tolak logged); `tunda` or network error → keep, retry with the existing backoff; at most 20 photos per cycle.
- [ ] Step 1: tests: ok → acked; sudah → acked; tunda visit-tidak-ada → not acked, retried next cycle; tolak → acked and logged; sha mismatch from serah → not posted, logged; cloud down → not acked.
- [ ] Step 2: run `uv run pytest tests/test_sumber_spbe_foto.py -q`, expect FAIL.
- [ ] Step 3: implement.
- [ ] Step 4: full `uv run pytest -q` and `uvx ruff check --select F agen`: PASS.
- [ ] Step 5: commit `feat(spbe): upload gate photos to bpt.spbe.unggah_foto`.

### Task 7: integration, review, release

- [ ] Run agents `docs-sync` (bpt) and `docs-sweep` (spbe-gate, agen-lokasi); fix what they name (CLAUDE.md App map: `spbe_live.py`, the door, the cron; `.claude/rules/replikasi.md` SPBE data, `peran.md` photo rule, `twin.md` SPBE Live real data, `tools.md`).
- [ ] Run `leak-hunter` on the bpt diff; fix findings in the same branch.
- [ ] `/run-checks` for the touched areas; `tools/e2e_salinan.sh` check 11 (SPBE data from a fake PC SPBE) extended with one photo, on cloud.localhost/onprem.localhost.
- [ ] Bump `bpt/__init__.py` `__version__`; open PRs (bpt to main, spbe-gate to dev, agen-lokasi to main) with assignee `marcoabelz`, reviewer `supportusahaai`, no Claude attribution.
- [ ] After tests pass: merge, tag bpt `v<version>` (image builds), deploy cloud with the playbook (Abel runs it: needs sudo and vault), verify `/login` version. Release agen-lokasi and spbe-gate the way their repos do; installing on pc-spbe-01 waits for Abel's OK.
