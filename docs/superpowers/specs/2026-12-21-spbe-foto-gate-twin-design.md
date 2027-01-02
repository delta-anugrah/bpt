# Gate photo per truck, real trucks in SPBE Live, and a simulation button

Abel, 2026-12-21. Status: design, not built.

## Intent

Every truck that passes an SPBE gate gets one CCTV photo as proof: one on the way in, one on the way out.
The photo is stored with that truck's visit on the cloud (BPT Auto). When the cloud has a visit, SPBE Live shows
that truck, with its real plate, driver and company, driving in from the road and through the gate. When the
visit closes, the truck drives out. It does not have to be real time. It must never pop up in the middle of the
road. A button on SPBE Live plays the whole chain end to end for a demo: the truck arrives, the gate checks it,
the CCTV takes a photo, the data reaches the cloud, the truck moves in the twin and later leaves.

## Goals

- One photo per gate pass (in and out), taken by the PC SPBE from the gate CCTV at the moment the gate accepts
  the truck, sent to the cloud after the visit data.
- Small files: WebP, 960 px wide, about 50 KB (target at most 80 KB; the cloud refuses over 200 KB).
- The photo follows the CCTV Gate rule (Abel 2026-12-21): System Manager, Pertamina every SPBE, Pertamina MOR the
  SPBEs of its MOR, behind Setelan Akses `cctv`. An SPBE's owner and operator see the visit and its truck in
  SPBE Live, never the photo. Read only for everyone.
- SPBE Live draws real visits for the SPBEs in the real-data list (UJBS first). Every other SPBE keeps its
  simulated twin.
- A "Simulasi truk" button on SPBE Live (System Manager, Pertamina MOR for its own MOR) and a
  "Hapus data simulasi" button beside it.

## Non-goals

- Deleting old photos (no retention job for now, Abel 2026-12-21). It is a known gap, below.
- Real-time animation, or the twin matching the exact number of trucks inside.
- Photos from the plate (ANPR) camera or of the driver's face.
- Sending commands from the cloud to the PC. The simulation is cloud only.

## Anti-goals (a failure even if it works)

- The barrier waits for the photo, or a failed photo blocks a truck.
- A truck appears mid-road or inside the site out of nowhere while the page is open.
- Simulated data that cannot be told apart from real data, or cannot be removed.
- The owner of SPBE A sees a photo or a truck of SPBE B.

## Approaches considered

Who takes the photo:
- **PC SPBE (picked).** The edge grabs one frame from the gate CCTV when the gate accepts the truck, shrinks it
  and uploads it later. The photo is from the moment of the pass even when the internet is down.
- Cloud grabs a frame from the CCTV relay when the data arrives. Less code, but with late data it photographs
  the wrong truck: worthless as proof.

Where the simulation runs:
- **Cloud only (picked, "keep it simple").** The button writes a visit through the same writer as real gate
  data, with a sample CCTV photo, and closes it a few minutes later. Needs no PC online.
- Cloud tells the PC to run a fake gate. Closer to real, but needs a command channel to the PC and a PC online.

## Design

### 1. PC SPBE (spbe-gate edge)

- The gate CCTV is already on the PC: MediaMTX pulls it (`deploy/pc-spbe/cctv.sh`, `cctv/pc.yml.j2`,
  `kamera_url`), and ffmpeg is installed for the transcode.
- On a valid gate-in (the decision that opens the barrier, override "Izinkan" included) and a valid gate-out
  (RFID read and an open visit), the edge grabs one frame (ffmpeg `-frames:v 1`), scales it to 960 px wide and
  encodes WebP (quality about 70). It runs beside the decision, never in its way: a timeout of a few seconds, and
  on any failure the pass goes on without a photo and the failure is logged.
- The photo is kept in the edge's outbox with the visit id and `jenis` (`masuk` or `keluar`) and its SHA-256.
- The edge never calls the cloud: agen-lokasi does (it holds the PC's certificate, token and backoff, and reads the
  edge's outbox over loopback, `edge/spbe_edge/serah.py`). So the serah API gains a photo list and a photo ack, and
  agen-lokasi uploads each photo after the visit event it belongs to was acked by `spbe.kirim`, with its usual retry
  and backoff (my call: it follows the existing split). The edge deletes the file after agen-lokasi acks it
  (cloud answered `ok` or `sudah`). A permanent refusal is logged and acked. Three repos change: spbe-gate,
  agen-lokasi, bpt; release order bpt (door), then agen-lokasi, then spbe-gate.
- One camera: UJB is a single alternating lane, so the PC's one `kamera_url` serves both in and out.

### 2. Cloud door `spbe.unggah_foto`

- POST multipart from a PC SPBE (role Gate SPBE, token only, behind the device host layer 0). Form fields
  `visit_id`, `jenis` (`masuk` | `keluar`), `sha256`, file part `berkas`. Same guards as `kamera.unggah` and
  `spbe.kirim`: mode sumber, `perangkat.jaga("SPBE")` first, a call limit, a daily photo budget per SPBE.
- Checks: the visit exists and belongs to the PC's own SPBE; the file decodes as WebP (Pillow), at most 200 KB and
  at most 1920 x 1920 px (the header is checked before decoding); the SHA-256 matches. Answers: `ok`, `sudah`
  (already stored for that visit and `jenis`: idempotent), `visit-tidak-ada` (temporary: the PC retries later,
  since the visit may still be in its queue), `foto-*` (permanent).
- Stored as a private File attached to the Kunjungan SPBE, as sent (no re-encode). New fields on Kunjungan SPBE:
  `foto_masuk`, `foto_keluar` (Attach Image, read only) and `simulasi` (Check, read only, default 0).
- Wiring, like the other Gate SPBE doors: `perangkat_gerbang.METODE` (14 names), `perangkat.METODE_PERAN`
  (Gate SPBE), `auth.saring_token`'s list, the contract `docs/superpowers/specs/2026-11-14-kontrak-spbe-v1.md`
  (a new section, the shape of kontrak-retest-v1 section 6).
- Replication: `foto_masuk` and `foto_keluar` are `tidak` in `replikasi/skema.py` (photos stay on the cloud, as
  with the weighing camera); `simulasi` is sent.

### 3. Who sees the photo

- The CCTV Gate rule, not the visit's scope: a reader needs the visit's scope AND the roles and switch of
  `cctv.py` (System Manager, Pertamina, Pertamina MOR of that MOR, Setelan Akses `cctv`; the SPBE roles never,
  `akses.TANPA_CAKUPAN`). Reuse `cctv.py`'s own role/MOR check as one helper (e.g. `cctv.boleh_lihat(spbe)`).
- Frappe's File must not leak the photos: a File attached to a Kunjungan SPBE in `foto_masuk`/`foto_keluar` is
  listed (File `permission_query_conditions`) and opened (private URL through `kunci.BerkasKunci.jaga_url` /
  File `has_permission`) only under that rule. Plain visit read is not enough: an SPBE owner reads the visit but
  must get 403 on its photo.
- `spbe.data` returns `foto_masuk`/`foto_keluar` only to who passes the rule (empty otherwise). Data Kendaraan
  shows "Foto masuk" and "Foto keluar" on each visit (a thumbnail that opens the full image) when present, and a
  "Simulasi" pill on a simulated visit. The SPBE Live feed never carries the photos. (My call: Data Kendaraan is
  where a visit's details already live.)

### 4. SPBE Live with real trucks

- Real-data list: `spbe_live.DATA_ASLI = ("UJBS",)` (my call: one list, like `dokumen_spbe.SIMULASI_SPBE`, rather
  than guessing from the PC's state). For these SPBEs the twin's random trucks are off: a truck appears only
  from a visit.
- Feed: a new whitelisted GET `spbe_live.kunjungan(spbe, sejak)` returns the visits changed since a cursor
  (`modified`, `name`) through `frappe.get_list` (so scoped like Data Kendaraan): name, flow, state, plate,
  driver_name, company_name, gate_in_at, gate_out_at, simulasi. Behind Setelan Akses `spbe_live`; its
  `get_list` also needs `data_kendaraan` (Kunjungan SPBE's own switch), so a role with that off keeps the
  simulated twin for UJBS instead of an empty one (my call: no widening of Kunjungan SPBE's read). The page
  listens to the existing `bpt_spbe` realtime event (`utils.publish_spbe`, the SPBE doc room) and also polls
  every 30 s as a fallback.
- Mapping: `RECEIVING` drives the unload truck (skid tank), `DISPATCH` the load truck (agent), `OWNER` (v0.0.168) the load truck too.
- A new IN_SITE visit joins an entry queue. Its truck starts at the road's start and runs the twin's existing
  entry sequence (RFID, plate camera, Face ID, APD, barrier) with the visit's plate, driver and company on its
  board. One truck per flow inside at a time; the rest wait in the queue at the road.
- A visit turning COMPLETED or CANCELLED queues its truck's exit: the exit sequence (RFID, the check from the
  stairs at UJB, barrier), then off down the road. An exit for a truck still in the entry queue waits for its entry.
- On page open, visits already IN_SITE are placed at their dock as the starting state (not an animation), then the
  feed takes over. That is the only time a truck is drawn without driving in.
- The twin source: SPBE Live's twin is hand-written (`bpt/public/js/spbe_live/twin_spbe.js`, not a port).

### 5. "Simulasi truk" button

- On SPBE Live, shown only for an SPBE in `DATA_ASLI`, to System Manager (our developers) and a Pertamina MOR user
  of that SPBE's MOR (`spbe_live.bisa_simulasi`). Modes tunggal and sumber; refused on the copy.
- A press calls POST `spbe_live.simulasi(spbe, flow)` (flow RECEIVING or DISPATCH, my call: a small choice in the
  button's menu, default alternating). It writes one Kunjungan SPBE through the same writer as the gate
  (`spbe._tulis`), state IN_SITE, `simulasi` 1, a plate, driver and company taken from the MOR's Master SPBE (like
  Simulasi mySAP; made up when the MOR has none), and `foto_masuk` from a bundled sample CCTV photo
  (`bpt/spbe_contoh/`, a few WebP frames of the UJB gate, a File row per visit on the same file as
  `kamera.pinjam_foto` does). It publishes `bpt_spbe`, so the twin plays the entry.
- About 3 minutes later the visit closes: a minute cron (`spbe_live.tutup_simulasi`, a no-op when no simulated
  visit is open) sets COMPLETED, `gate_out_at` and `foto_keluar`, and publishes, so the twin plays the exit.
- Limits: at most 20 presses per user per hour, at most 5 open simulated visits per SPBE.
- No stock is booked (no `bast_kg`), no document is consumed.
- "Hapus data simulasi" (same roles, a confirm dialog naming the count) deletes that SPBE's `simulasi` 1 visits
  through the document API (Deleted Document rows kept, `bersihkan_spbe`'s way) with their File rows; the sample
  photo itself stays on disk. The twin removes their trucks.

## Tests

- bpt: `spbe._check_foto` (the door: refusals, `sudah`, another SPBE's visit, size and pixel caps, SHA mismatch,
  budget), `spbe_live._check` (feed scope per role: Pertamina, mor3, CNR's owner sees no UJBS; simulasi and hapus
  refusals per role and mode; the close cron; nothing left after hapus), `skema._check` (new fields classified),
  `perangkat_gerbang._check` (14 names), `kamera.kondisi_file` scope for the new attachments, leak-hunter on the
  diff.
- Browser: `node tools/spbe_live_desk.mjs` extended: press Simulasi, see a truck enter from the road, wait for the
  exit, press Hapus.
- spbe-gate: edge pytest for the capture (ffmpeg faked: success, timeout, failure never blocks the decision) and the
  outbox upload (ok, sudah, temporary, permanent).

## Known gaps and risks

- No retention: photos grow forever. 200 trucks a day at 2 photos of 50 KB is about 20 MB per SPBE per day; at 600
  SPBEs about 12 GB a day. Needs a delete job before rollout, and a DPIA line (driver faces are personal data).
- Out-of-order data: a visit's close can reach the cloud before the twin drew its entry; the queue handles it.
- The twin draws one truck per flow inside, so with many trucks it lags behind the real count.
- Simulated visits are real records; until "Hapus" they appear in Data Kendaraan (with the pill) and in the
  SPBE's reconciliation counts.

## Left to the builder

- Function names, the exact ffmpeg arguments, the WebP quality that lands near 50 KB, the queue's look on the road.
