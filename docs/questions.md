# Open questions

Every question that waits on someone outside the team, in one place (Abel 2026-12-01). Each comes with our
suggestion; "agreed" is enough when it fits. Answered ones move to "Answered" at the bottom with the answer and date,
and the decision goes into the docs it changes. `docs/TODO.md` points here instead of repeating them.

Codes stay fixed once used (other docs cite them): K camera and cylinder identity, B PC BPT stations, P photos,
S SPBE, C bptauto cloud.

## Message ready to send to Samuel

```text
Mas, beberapa pertanyaan buat PC BPT dan SPBE:
1. Stempel NRP di tabung (contoh NP-P-106-002-170) isinya apa aja? Kode pabrikan + no seri? Tahun pembuatan dari PROD DATE?
2. Mesin di BPT: uji tekan (angka P1/P2 pemuaian, satuannya apa) dan timbangan PERTA PAS (di stasiun berapa) keluarannya
   lewat apa (USB, RS232, Modbus) atau cuma di layar? Timbangan di SPBE juga: ada berapa, di mana, keluarannya apa?
3. Kelas R1-R4 ditentuin operator di stasiun Seleksi kan?
4. Foto bukti tabung disimpan berapa lama? Ukuran aslinya 1 sampai 3 MB per foto, jadi ini yang paling menentukan biaya.
5. NRP resmi Pertamina itu 12 digit (113-002-211031) atau label lengkap di stempel (NPB 1-113-002-211031-6)? Angka 1 di depan dan angka terakhir artinya apa?
```

## K. Camera and cylinder identity

Context: the camera photographs a panorama of the cylinder shoulder, nexio-pro-vision reads the NRP and production
year from the stamp, and the photo is the cylinder's identity record (Samuel 2026-11-15: every cylinder has a photo, NG
is still reported, meaning the cylinder needs to be updated). Design: `docs/superpowers/specs/2026-11-28-jalur-retest.md`.

- **K1.** How is each station's data joined per cylinder? Abel 2026-12-01, for now: a camera at station 1 reads the
  NRP (the cylinder's id, opens its retest on the PC BPT) and one at the last station reads it again (closes it). The
  stations in between: B1.
- **K2.** Is the NRP format on the stamp (example `NP-P-106-002-170`) the same as the serial number recorded at
  station 2, or different? Suggestion: the camera's NRP is stored in its own column "No. Seri (Kamera)" and compared.
  Since B4 (2026-12-02): does the NRP hold `kode_pabrikan` and `no_seri`, and is PROD DATE `tahun_pembuatan`? If so, the
  camera fills all three and nobody types them.
- **K3.** What does "needs to be updated" mean when NG: re-stamp, change the identity, or the cylinder is held or
  rejected (afkir)? Suggestion: the system only flags and reports, the decision stays with the operator.
- **K5.** (Abel 2026-12-09, for Samuel or Vicki) Which NRP is Pertamina's official one: the 12 digits
  (`113-002-211031`) or the whole stamp label (`NPB 1-113-002-211031-6`), and what are the leading `1` and the last
  digit (a type code, a check digit)? Today nexio, the PC AI's register (`cyl200_replay.json` `label`) and bpt's
  "No. Seri (Kamera)" keep the 12 middle digits only; the demo's sample reads show `113-002-211031`. Suggestion: keep 12
  digits as the cylinder's id if that is what Pertamina's records use; if the whole label is official, nexio reads and
  sends it and bpt's format check (`baca_manual.normal_nrp`, 3-3-6) and `kamera_cocok` change, after the demo.
- **K4.** Is the webcam used in the field the same as in the demo (EMEET)? Is the cylinder rotated automatically or by
  the operator?

## B. PC BPT stations

- **B1.** Which stations between the first and the last have a machine whose figures are needed per cylinder (leak
  test, pressure test, scale)? The rest: typed by the operator on a tablet page served by the PC BPT (jalur retest
  D3), or not recorded? Suggestion: machine stations read automatically, the rest typed on the tablet.
- **B2.** Where is the PERTA PAS scale in a BPT (station 12 on the default layout?), and what is its output (USB,
  RS232, Modbus)? Plan: the scale feeds nexio-pro-vision, which pairs the weight with the camera read; nexio has no
  scale input yet (2026-12-01: it only sends results out, over Modbus server, TCP and MQTT, and takes a trigger).
- **B3.** Who typed a value: the tablet's station only, never a person's name (operators are counted, never named).
  Does Pertamina accept that? (jalur retest D5)
- **B4.** Who supplies the values the retest contract requires that two cameras and a scale cannot give: `kelas`
  (job class R1-R4), `kode` (the cylinder code), `kode_pabrikan`, `no_seri`, and `p1`/`p2` (pressure test, unless R2
  or a leak afkir)? Until then the PC BPT builds the retest and holds it (alarm `sesi-tertahan`, agen-lokasi PR #11). A test PC can set `kamera.json` `"sesi": {"uji": true}` (agen-lokasi #13): sample values (`kelas` R2, `kode` `UJI-<id>`, `kode_pabrikan` `UJI-AGEN`, `no_seri` the NRP or `UJI`) so the path can be tested; never on a bengkel's PC.
  Options: the operator's tablet at the stations that know them (A6), a machine output (A7), or a contract change
  (e.g. `kode` and `no_seri` from the camera's NRP). Suggestion: `no_seri` and `kode` from the camera's NRP once K2 says
  the stamp is the serial; `kelas` and `kode_pabrikan` typed once at the first station's tablet; `p1`/`p2` from the
  pressure test station (B1). `p1`/`p2` are the expansion readings (total, then permanent) at the fixed test pressure,
  not a pressure (`rbs.BATAS_PENGEMBANGAN`); their unit is asked in the Samuel message. `kelas` is the job class
  (Panduan Tabel 4.2 #18) chosen at Seleksi: asked there too.

## P. Photos

Measured 2026-12-01 on PC AI, Vicki's 20 November panoramas (4676 x 750 px, 20 panoramas; OCR model
`hasil_putaran15_latest`, 116 stamp lines):

| Format | Size | PSNR | OCR reads unchanged |
| --- | --- | --- | --- |
| PNG (today) | 7.6 MB | lossless | 116/116 |
| WebP lossless | 2.9 MB | lossless | 116/116 |
| WebP q90 | 1.2 MB | 40.9 dB | 112/116 |
| JPEG q90 | 1.3 MB | 38.7 dB | 111/116 |
| JPEG q95 | 1.8 MB | 42.2 dB | 115/116 |

The OCR runs on the PC BPT on the original frame, so the stored copy is for evidence and the second reader.

- **P1.** How long are photos kept? Volume at 1,000 cylinders a day x 600 BPTs x 2 cameras: WebP lossless about
  3.5 TB a day, WebP q90 about 1.4 TB a day. Suggestion: WebP lossless (no change at all, 62 % smaller than PNG),
  kept 1 year or until the cylinder's next retest; the text results kept for good.
- **P2.** Where in the cloud: object storage (R2/S3), never the server's disk. Suggestion: R2, with a lifecycle rule.
- **P3.** Does Pertamina's on-prem also store every photo? Suggestion: yes, with P1's retention.
- **P4.** Internet down for days: how many days must the PC BPT hold? Suggestion: 7 days (about 40 GB at 2 cameras
  and WebP lossless: size the PC's disk for it).
- **P5.** Who may see the photos? Suggestion: who may read that cylinder's retest.
- **P6.** (Vicki) nexio-pro-vision serves its snapshot only as JPEG quality 85 (re-encoded from the saved file), and no
  endpoint serves the original. So the agent's WebP lossless is lossless only against that JPEG. Suggestion (plan task
  N1): `snapshot?lossless=true` answering `frame.png_base64` at full size from a project that saves PNG, plus a bearer
  token and an image retention setting; the agent already asks for it and falls back to the JPEG (agen-lokasi PR #10).
  Abel 2026-12-02: nexio-pro-vision is a shared repo, we change it ourselves (no need to wait for Vicki). Built:
  nexio-pro-vision PR #17 (`lossless=true` answers the kept PNG byte for byte; the project must save PNG). The token
  is left out: nexio's reads are open to its own UI anyway (nexio `QUESTIONS.md` Q1).

## S. SPBE

- **S1.** The PERTA PAS scales at an SPBE: how many, where, and what output? Suggestion (Abel and Claude 2026-12-01):
  a source of its own, not spbe-gate (gate data is per truck, scale readings are per cylinder on the filling line):
  the scales feed a local reader with an outbox (nexio-pro-vision with the scale input of B2, one code base for BPT
  and SPBE), and agen-lokasi pulls from it as a second source beside spbe-gate. Then Laporan SPBE reads real figures.

## C. bptauto cloud

- **C1.** BPTs owned by Pertamina itself: run on the cloud like any bengkel (suggested), or required on Pertamina's
  servers?
- **C2.** The Asisten on the future on-prem copy: today it is off in mode salinan, since it needs internet to Claude.
  Keep it off there, or allow that egress?
- **C3.** (Pertamina) Data location: Indonesia only, or Singapore allowed? Decides the provider and whether R2 backups
  are allowed.
- **C4.** (Abel) The final domain (`bptauto.id` or `.com`, Desk on `app.` or `cloud.`), the R2 bucket and its token.
- **C5.** (Abel) Disk encryption on the PC BPT and PC SPBE. Without it, whoever takes the disk copies the PC's key
  and token and can send data as that BPT until it is cut (Cabut); with plain LUKS a person types a passphrase after
  every power cut. Suggestion: LUKS unlocked by the PC's TPM 2.0 (boots alone, unreadable in another computer), if the
  chosen mini PC has TPM 2.0. Abel 2026-12-02: thinks it is not needed; decide before the pilot.
- **C6.** (Pertamina, before the pilot) Our developers reach a PC BPT remotely (camera settings, OCR models,
  troubleshooting) through a VPN of our own (Headscale), developers only, a key per person, logged. Retest data and
  photos never go through it. Is that accepted, and must the VPN server be in Indonesia (follows C3)? Suggestion:
  state it in the system's security description rather than as a separate question.
  Update 2026-12-24 (Abel): named technicians too, SSH to the site PCs only (`headscale_teknisi`).
  Update 2026-12-16 (Abel): built before the pilot, covering the PC SPBE as well. The server is our own droplet in
  Singapore (`deploy/vpn/README.md`), so the C3 question about the location still stands. The gate tablet is
  reached through its site's mini PC with RustDesk. It shows drivers' faces, so the client must be told about this
  access in the SOP or contract (UU PDP).

## Answered

- 2026-12-01 (Abel): photos are all sent, compressed only without visible loss (P section measures it); for now a
  camera at the first and the last station (K1).
