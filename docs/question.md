# Questions: cylinder camera at station 12

For Mas Samuel. Context: the webcam at station 12 (Penimbangan, the PERTA PAS machine) photographs a panorama of the cylinder
shoulder, nexio-pro-vision reads the NRP and production year from the stamp, then the photo is used as the cylinder's
identity (Mas Samuel's answer of 15 Nov: every cylinder has a photo from station 12, NG is still reported, meaning the
cylinder needs to be updated). Each question comes with our suggestion; just answer "agreed" if it fits.

## Cylinder identity

1. Before station 12, how is each station's data (gas, leak test, pressure test, etc.) joined per cylinder?
   The current PC BPT design assumes there is a QR on the cylinder that is scanned at station 1/2. Does the cylinder
   really have a QR/barcode/RFID? If not, the options are: the order on the conveyor, or an extra camera
   at station 1/2 that reads the NRP. Suggestion: use the QR/label if one already exists; if not, a camera at station 2.
2. Is the NRP format on the stamp (example `NP-P-106-002-170`) the same as the serial number recorded at station 2,
   or different? Suggestion: the NRP from the camera is stored in its own column "No. Seri (Kamera)" (since 2026-11-18; formerly "AI Kamera") and then compared.
3. What does "needs to be updated" when NG mean in the field: re-stamp, change the identity, or the cylinder
   is held/rejected (afkir)? Suggestion: the system only flags and reports, the decision stays with the operator.

## Photo size and storage

4. One panorama photo is about 300 KB. 1,000 cylinders/day x 600 BPTs = roughly 180 GB/day, 65 TB/year.
   How long are photos kept? Suggestion: the original photo for 1 year (or until the next retest), after that it is
   deleted; the text results (NRP, year, OK/NG) are kept forever.
5. May it be downsized before sending (e.g. width 1600 px, JPEG quality 80, about 100 KB)?
   Suggestion: yes, as long as the NRP is still clearly readable in the photo.
6. Where are photos stored in the cloud: ordinary server disk or object storage (S3/R2)? Suggestion: object storage,
   because server disk is not enough for 600 BPTs.
7. Does Pertamina's on-prem also store all the photos? That needs a large disk on Pertamina's server. Suggestion: copy them too,
   with the same retention as number 4. For the demo: all photos are sent.

## Operations

8. If the workshop's internet is down for days, photos pile up on the PC BPT. How many days must it hold?
   Suggestion: 7 days (about 2 GB per workshop).
9. Is the webcam used in the field the same as in the demo (EMEET)? Is the cylinder rotated automatically or by the operator?
10. Who may see the photos: the workshop owner and its operators, Pertamina, the MOR? Suggestion: the same as
    who may see that cylinder's retest data.
