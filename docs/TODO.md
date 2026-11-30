# TODO

Open work that is agreed but not scheduled. Newest first. Remove an item when its PR is merged.

## SPBE: real scale data, then an Asisten for SPBE, Abel 2026-11-30

Laporan SPBE (PR #95) and SPBE Live show made-up figures (DATA CONTOH): no SPBE sends PERTA PAS scale readings yet.

- **Waiting on Samuel:** do the PERTA PAS scales at an SPBE connect to the PC SPBE (spbe-gate) or to a device of their own?
  If to spbe-gate, the readings (empty and full weight per cylinder, no ID) can go to the cloud through `spbe.kirim`, like
  Data Kendaraan's events, and Laporan SPBE and SPBE Live read real figures. Message to send:
  "Mas, timbangan PERTA PAS di SPBE nanti nyambung ke PC SPBE (spbe-gate) atau alat sendiri? Kalau ke spbe-gate, hasil
  timbang (kosong/isi per tabung) bisa ikut dikirim ke cloud lewat jalur Data Kendaraan, jadi Laporan SPBE pakai angka asli."
- Then an Asisten for SPBE (Abel 2026-11-30: "menarik"): Pertamina asks about SPBEs ("SPBE mana yang tolak kosongnya tinggi
  minggu ini"), read-only like Asisten BPT, scoped by the same rules as Laporan SPBE and Data Kendaraan. Worth it only on
  real scale data; on the sample figures it would answer made-up numbers.
- Not planned for SPBE: Alokasi, Persediaan, Surat Jalan (Pertamina's own systems cover them).
- v0.0.52 (Laporan SPBE, grouped Desk home) is live on the demo since 2026-12-01. Still to do by hand: open the
  Desk home and Laporan SPBE there as Pertamina and as an SPBE owner.

## Housekeeping after v0.0.50, Abel 2026-11-30

- Make the repository private again once GitHub billing is fixed. It was made public on 2026-11-29 only so the
  v0.0.48 image could build (Actions refused the job: failed payment or spending limit). The likely cause was GHCR
  storage (37 private image versions); cleaned to 5 on 2026-11-30.
- v0.0.51's `image.yml` run: "Remove old images (keep 5)" deleted v0.0.46 (GHCR holds v0.0.47-v0.0.51). The build
  took 5 min 45 s, the cache's first fill. v0.0.52's took 10 min 18 s, so the layer cache did not shorten it:
  check in that run's log whether the cache was read at all.
- Dev sites on the bench: `onprem.localhost` is deleted (2026-11-30). `cloud.localhost`'s change log is dirty from
  2026-10-27; keep it for the gladi and the checks that name it, or move those to `cloud2.localhost` and delete it.
- Done 2026-12-01: `tools/e2e_salinan.sh` checks 1-12 passed on a fresh `onprem2.localhost` against `cloud2.localhost`
  (main 5a2137e; check 1's `muat_awal` loaded to cursor 83641). A fresh copy beside a cloud that already holds SPKs
  needs its `SPK-<YYYY>-` counter moved past the cloud's (`docs/deploy-prep.md`, hand-over step 1), else check 12
  fails on `tolak`; here `tabSeries` was set by hand to 2. Optional: let `e2e_salinan.sh siapkan` do it.
- Optional: add `"Bash(tools/situs_dev.sh *)"` to `.claude/settings.json` `deny` (the developer's call; Claude does
  not edit its own permissions).
- Optional: rotate the bench's MariaDB root password (it was pasted in a chat on 2026-11-29; local only, 127.0.0.1).

## Renaming a sample site needs a hand step, Abel 2026-11-30

v0.0.49 renamed PT Patra Trading Ujung Berung to BPT Petras Ujung Berung. No patch renames an existing site, and
`reseed-layout.sh` keeps Plant Floors, so a plain reseed would have added a second site beside the old one. It was done
by hand on bpt.localhost, the local Docker stack and the demo (2026-11-30): rename the Company and Plant Floor
(`frappe.rename_doc`), wipe that site's sample records and stations, then `TANPA_HAPUS=1 reseed-layout.sh`.

- If a sample site is renamed again, add a rename step to `reseed-layout.sh` (or a patch) instead of a one-off script.
- Demo droplet cleanup, once v0.0.49 has run a few days without trouble: delete `~/bpt/ganti_ujb.py` (the one-off),
  the `.bak-v0.0.48` copies of `.env`, the compose file and the three reseed scripts, and the pre-deploy DB backup
  `20261130_103029`. Keep the last three images (47, 48, 49).

## Setelan Akses follow-ups (v0.0.48, live on the demo since 2026-11-29), Abel 2026-11-28

`tools/e2e_salinan.sh` passed checks 1-12 on 2026-11-30 on a fresh pair, `cloud2.localhost` and `onprem2.localhost`
(made with `tools/situs_dev.sh`; run it with `CLOUD=cloud2.localhost ONPREM=onprem2.localhost`).

Parked, low:

- A Plant Floor save that clears `bpt_mor` while an SPBE gate row is linked shows a Frappe dialog.
- "A gate row with data doesn't move" can be bypassed by clearing `SPBE.plant_floor`, saving, then setting another.
- With `stok` off, opening `/desk/stock-entry` by URL shows a blank page instead of "not found" (no data shown).

## bptauto cloud: what is left before real data, Abel 2026-11-24

Context: everyone signs in on the cloud for now. On-prem is pending, not cancelled (Samuel 2026-11-24: "kedepannya pasti
jadi"), so keep every salinan code path working. Setelan Akses (PR #77) covers Pertamina on the cloud.

**Waiting on Abel or Samuel (blocks the items below):**

- Final bptauto domain (for example `bptauto.id` or `bptauto.com`), and whether the Desk is `app.` or `cloud.`. Frappe ties the domain to the site name and to every site PC's device host. Until it is chosen: no real bengkel, PC or Pertamina account, only test data on a temporary subdomain.
- A Cloudflare R2 bucket (for example `bptauto-backup`) and an API token limited to it. The token is typed at a hidden prompt, never pasted in chat.
- Pertamina's answer on data location (Indonesia only, or Singapore allowed). This decides the provider (DigitalOcean has no Indonesian region; AWS, GCP or Biznet Jakarta do) and whether R2 backups are allowed.
- Questions for Samuel:
  - BPTs owned by Pertamina itself: run on the cloud like any bengkel (proposed), or required on Pertamina's servers?
  - Asisten on the future on-prem copy: today it is off in salinan, since it needs internet to Claude.

**Production infra (built in PR #81, not yet run on a real server):**

- The playbook is `deploy/ansible/` (roles `dasar` and `app`, restic backups to R2, monthly restore test), tested in a
  local Multipass VM; runbook `deploy/ansible/README.md`.
- Still open: the first real run (needs the domain, the R2 bucket and token, a Cloudflare DNS token and the Discord
  webhook); the restic password kept in two places (team password manager plus one offline copy); the R2 lock model
  (bucket locks, not S3 Object Lock; PR #81's notes).
- Check that `~/Desktop/Projects/pertamina/testing/RENCANA-PINTU-DEVICE.md` is fully covered by the `app` role's
  device host (`nginx.yml`), then drop this line.
- Later: a staging server before many bengkels; two app servers and a database replica only when an SLA demands it.

**Data paths not built yet:**

- **Retest data from a PC BPT to the cloud.** Today only the demo shortcut exists (`kamera.terima`, mode tunggal). The machine path was removed on 2026-11-17. Decide among automatic from the PC BPT, typed by the operator, or both: operators can only read today.
- **agen-lokasi for PC BPT** (`lapor`, `perpanjang`). agen-lokasi only supports PC SPBE today (rehearsal snag 1). This is another repo: ask Abel first.
- **spbe-gate "send everything again"** after a PC is replaced or re-activated (rehearsal snag 12). Also another repo.

**When on-prem returns:**

- Before the copy's first push, move Alokasi and SPK (with the SPK name counter) from the cloud to the copy once (`docs/deploy-prep.md`).
- Pertamina's cloud sign-in stops by itself once `bpt_replikasi_klien` is set.

**API for IT Pertamina:**

- Do not build it until Pertamina says which data, how often, and how they authenticate.
- Plan: a read-only `/api/v1/...` with documented, aggregated data (not raw tables), one integration account per client, changes-since cursors from the change log, rate limits and an audit log. Our nginx acts as the gateway (certificate plus IP allowlist, like the device host); a separate gateway such as Kong comes only with many consumers.

## English code names (stage 2), Abel 2026-11-19

The repo text is English (CLAUDE.md, "The repo is English"), but most of our own code names are Indonesian: about
1,600 function, variable and constant names in 114 files, and 143 file names (`peran.py`, `blokir.py`,
`kunci_api.simpan`, `KUNCI`, ...).

- Rename internal names to English one module per PR, each PR running that module's `_check`s and the Desk tests.
- Keep the names that live in databases or are called from outside: DocType and field names, whitelisted method
  paths called by site PCs (`perangkat.*`, `spbe.kirim`), site config keys and values (`bpt_mode` = tunggal / sumber
  / salinan), role names. Renaming those needs data migrations on the cloud and every on-prem copy, plus changes in
  agen-lokasi and spbe-gate.
- Update CLAUDE.md, `.claude/rules/` and the skills in the same PR as each rename.
