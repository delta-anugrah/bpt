# TODO

Open work that is agreed but not scheduled. Newest first. Remove an item when its PR is merged.

## Setelan Akses follow-ups (after PR #77, v0.0.48), Abel 2026-11-28

Before the demo deploy:

- Tag v0.0.48, then test the switches on the Docker stack (`make update`, `http://bpt-docker.localhost:8090`).
- Run `tools/e2e_salinan.sh` (two-site); not run on the Setelan Akses branch.

Local data: on bpt.localhost the base BPTs MBD, PTR, KDS, GKS, MHK, MMS, AMB and CMG still have stations of an old
layout, so `setup._check_seed` fails until they are wiped and reseeded (SMD was reseeded on 2026-11-28).

Parked, low:

- A Plant Floor save that clears `bpt_mor` while an SPBE gate row is linked shows a Frappe dialog.
- "A gate row with data doesn't move" can be bypassed by clearing `SPBE.plant_floor`, saving, then setting another.
- With `stok` off, opening `/desk/stock-entry` by URL shows a blank page instead of "not found" (no data shown).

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

## `akun._tertutup` can leak secrets to Error Log, leak hunt 2026-11-19

`bpt/replikasi/akun.py` `_tertutup` runs `frappe.db.savepoint` and the rollback outside its `try`, and Frappe's
`rate_limit` runs before it. If Redis or the database fails there, Frappe's error snapshot stores the frame locals and
`form_dict`, which still hold the typed key and password (`pwd_*` dict keys are not masked). Affects every method
under `_tertutup`, Kunci API's `simpan` included.

- Move the savepoint and rollback inside the `try`, and pop the `pwd_*` values from `form_dict` before any call that
  can fail.
- Replay a failing Redis and database in `kunci_api._check` and `replikasi.akun._check`.
