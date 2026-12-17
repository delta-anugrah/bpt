# SPBE gate flow from SOP-OPS-002: design

Status: cloud side implemented in bpt v0.0.102 (PR #197, merged; menu v0.0.103, crews of a company v0.0.105) (Abel, 2026-12-17). Source: the PDF "Alur Gate Keeper SPBE dari SOP-OPS-002" (2026-12-15),
which replaces Samuel's 2026-12-07 "gate only, exit checks off". Builds on `2026-12-16-master-spbe-cloud-design.md`.
Repos: bpt (cloud, "PAS ERP"), spbe-gate (PC SPBE + tablet), agen-lokasi (relay).

## 1. Decisions (Abel 2026-12-17)

1. The PDF is the gate flow. SPA/LO stay MOR-only on the cloud. A crew (AMT or driver) drives any truck of its own PT (Abel 2026-12-17; was 1 truck = 1 crew).
2. A held vehicle (any failed check, a crew of another PT than the truck's, a truck of another MOR) opens only by the Manager SPBE with a
   PIN on the tablet, "izinkan" or "tolak", with a reason. The gate keeper reports, never decides. Changed 2026-12-17 (Abel): for now the gate has two roles, Gate Keeper and
   Developer; one operator runs the gate, so the Gate Keeper decides a hold with a reason (spbe-gate `manager_hold` off).
3. "PAS ERP" is the BPT Auto cloud: bpt posts the Good Issue.
4. BAST: the scan upload, and a manual BAST form as a fallback, both on the gate (works offline); the cloud only shows.
5. The tablet shows each visit as a checklist of steps, in process order, so anyone sees what is missing and how far
   the vehicle got.
6. One tablet per SPBE, at the gate post, for gate in and gate out. The Gate Keeper stays signed in for the shift; the
   Kepala Regu, Manager and Administrasi act on the same tablet with their own code + PIN per action (no sign-out).
   The facility-ready switch is the Manager's (PIN). The BAST "scan" is a photo taken with the tablet camera.
8. Keep everything as simple as possible (Abel). Stock is "dynamic": the balance is kept in kg (one item), and every
   GI also records its product and cylinder count, so a report shows kg or cylinders per size without a negative
   cylinder stock (filling happens inside the SPBE and never passes the gate).
7. Bon printer: not bought yet. Build the template and the print path now (80 mm thermal, ESC/POS, plugged into the
   PC SPBE by USB, the tablet asks the PC to print), plus a preview on the tablet, so a printer only needs plugging in.

## 2. Tablet: the visit checklist

One card per vehicle at the gate. Each step is one row with a state:

| State | Shown | Meaning |
| --- | --- | --- |
| Lolos | green tick | passed by the system |
| Manual | blue tick + "manual" + gate keeper's name | typed or confirmed by a person (RFID/face failed) |
| Menunggu | grey clock | not reached yet, or waiting on someone (BAST, Kepala Regu, GI) |
| Gagal | red cross | failed: the vehicle is held, a Ketidaksesuaian row is made |
| Override | orange tick + Manager's name | the Manager allowed it with PIN |

The barrier opens only when every row is ticked (Lolos, Manual or Override). Rejected by the Manager: the card closes
as "Ditolak".

### Gate in

| # | Skid tank (6.2) | Truk agen (6.5) | Owner |
| --- | --- | --- | --- |
| 1 | Plat (ANPR) and RFID: same truck, skid tank, company active | Same, truk agen, agent active | RFID owner sticker |
| 2 | SPA active for this truck (LPG curah) | LO active for this truck, not used before | - |
| 3 | Face ID of the AMT + liveness (a crew of another PT: held, see 2) | Face ID of the driver + liveness | - |
| 4 | Checklist: APD (helm, rompi), tank seal intact | Checklist: APD, cylinders on the truck = LO | - |
| 5 | Facility ready to receive (6.1.5); not ready: wait | - | - |
| 6 | Jam datang recorded, barrier opens | Same | Same |

### Gate out

| # | Skid tank (6.9) | Truk agen (6.9) | Owner |
| --- | --- | --- | --- |
| 1 | RFID: an open visit found | Same | Same |
| 2 | BAST: scan uploaded, or manual BAST form | Kepala Regu verified the loading (6.9.2) | - |
| 3 | - | Gate keeper counts full cylinders = LO (6.9.3) | - |
| 4 | - | Good Issue confirmed by the cloud (GI number) | - |
| 5 | Jam BAST + jam keluar recorded, barrier opens | Jam keluar, bon printed, barrier opens | Jam keluar, barrier opens |

The PDF says nothing on the owner's exit: proposed RFID only.

## 3. Roles on the tablet (login: code + name, e.g. GK-001 Marco Abel)

| Role | Does |
| --- | --- |
| Gate Keeper | Sees the checks, fills the checklist, manual input, counts cylinders, reports a hold |
| Kepala Regu | Verifies the loading before a truk agen leaves; gets the hold notices |
| Manager SPBE | The only one who opens for a held vehicle (PIN); reports |
| Petugas Administrasi | Uploads the BAST scan or fills the manual BAST form (PC Admin: the tablet's web app in a browser) |
| Developer | Our team: setup, RFID registration |

One person may hold several roles. HSSE gets no account: it decides the checklist's items.

## 4. Cloud (bpt)

- **Masters** (master-spbe design, adjusted): vehicle type `OWNER`; company `status` ACTIVE/INACTIVE; the crew is the
  existing `Awak SPBE` (role AMT/DRIVER) with `mor` and its company (no truck since 2026-12-17), not a new DocType.
- **SPBE stock for the GI** (decision 3). Proposed: one item "LPG" counted in kg per SPBE gudang. Good Receive = the
  BAST's kg in (skid tank); Good Issue = cylinders x their size out (560 x 3 kg = 1,680 kg), each a zero-valued Stock
  Entry like a BPT's, named by the visit (sent twice, posted once). The GI number is the Stock Entry's name.
- **GI door** `spbe.gi` (Gate SPBE, device host, like `tarik_dokumen`): the PC sends visit id, LO, counted cylinders,
  product; the cloud posts and answers the GI number. Target < 2 s, the gate waits 10 s, then manual mode: the event
  stays queued on the PC and the GI is posted when the link is back.
- **Visit fields** (contract update, optional keys): checklist results, BAST (number, time, kg, manual flag, by whom;
  the scan file through an upload door like `kamera.unggah`), Kepala Regu verification (who, when), counted cylinders
  in and out, GI number, manual flag, approver (Manager code and name).
- **New gate data**: `Ketidaksesuaian SPBE` (visit, failed check, reported to, decision, by whom, time; IX.11) and
  `Event Palang SPBE` (gate, open/close, basis otomatis/override/manual/listrik, user, time; VIII.7).
- **Reports**: Data Kendaraan gets the in/out times log and the Ketidaksesuaian list with decisions.

## 5. spbe-gate

- The visit checklist screen (section 2) for gate in and gate out, live.
- Roles and PIN login; the Manager's PIN dialog on a hold.
- Gate out: BAST upload and the manual BAST form, Kepala Regu verification, cylinder count, GI call with the 10 s
  timeout and manual mode, bon printer.
- Gate in: checklist APD/seal, facility-ready switch (set by the SPBE inside), owner sticker.
- Barrier events: automatic, override, manual (detected), power loss (fail-open, logged when power is back).
- Notifications of a hold to Kepala Regu and Manager (on the tablet; Telegram later).

## 6. Order

1. Cloud phase 1 (masters by MOR, RFID tags, device doors) with the master changes above.
2. Cloud: SPBE gudang + `spbe.gi` + new visit keys + Ketidaksesuaian + Event Palang (contract first).
3. spbe-gate: roles/PIN, then the checklist screen, then gate out (BAST, Kepala Regu, GI), then gate in extras.
4. agen-lokasi: relay for the GI and the BAST upload.

## 7. Open points

- Bon printer model (none in the current hardware list; any ESC/POS 80 mm USB).
- SPBE opening stock in kg, and whether stock in kg is enough for Pertamina's reports (vs per cylinder size).
- The PDF contradicts itself on who decides at the exit (p.3 "Kepala Regu atau Manager", p.6/8 "only Manager"):
  taken as only Manager.
