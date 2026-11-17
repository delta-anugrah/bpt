---
paths:
  - "bpt/bpt/doctype/**"
  - "bpt/bpt/workspace/**"
  - "bpt/bpt/number_card/**"
  - "bpt/bpt/page/**"
  - "bpt/bpt/report/**"
  - "bpt/workspace_sidebar/**"
  - "bpt/desktop_icon/**"
---

# Editing Frappe JSON by hand

The site runs without `developer_mode` (CLAUDE.md, Rules), so DocType, page, report, workspace, sidebar, icon and
number card JSON is written by hand, never exported from Desk. When you change one:

- Bump its `"modified"` (format `"2026-10-22 10:00:00.000000"`, later than the current value), or `bench migrate`
  skips the file.
- Every Select gets a leading blank option (`"options": "\nLulus\nAfkir"`); otherwise a new doc gets the first
  option server-side.
- `workspace_sidebar/` and `desktop_icon/` hold JSON only: migrate parses every file in them. BPT Live stays first
  in `workspace_sidebar/bpt.json` (the icon opens the first item), and the Manufacturing and Stock sidebars reuse its
  names and icons (`setup.LABEL`, `setup.IKON_MENU`): change both together. A sidebar item's `filters` is a JSON
  string: `"filters": "[[\"Plant Floor\", \"bpt_jenis\", \"=\", \"SPBE\"]]"` (the Plant Floor items of `bpt.json`
  and `spbe.json`).
- A DocPerm row at permlevel 1 or more needs a permlevel-0 row for the same role, or Role Permission Manager refuses
  every later change (Tabung LPG's Paket Max row, 2026-10-26). Make that level-0 row `select` only when the role
  shouldn't read the doctype (Tabung LPG's Paket Max row since 2026-10-30: `read` let an SPBE-only Max user read
  the doctype). A field only some roles may change goes on permlevel 1,
  with read-only level-1 rows for the rest, plus `read_only_depends_on` for the Report grid, which ignores permlevel
  (Alokasi Tabung's `bpt`, `mor`); a `validate` that throws shows an error dialog on a kept screen.
- A field on an ERPNext doctype is a `bpt_` custom field in `setup.ensure_setup`, not a JSON edit.
- A new DocType needs its folder with `__init__.py`, `<name>.json` and `<name>.py`, like the six in `bpt/bpt/doctype/`.
- A new field on a replicated DocType (a Retest Tabung, Tabung LPG or Jejak Proses Tabung field, a `bpt_` custom
  field on Plant Floor or Workstation, or any field ERPNext adds to Workstation Type or Downtime Entry) must be
  classified in `bpt/replikasi/skema.py`, in `REPLIKA` (Jejak Proses Tabung is in `ANAK`): `field` = sent to on-prem,
  `tidak` = not. Otherwise `bpt.replikasi.skema._check` fails (Retest Tabung `gas_dibuang`, 2026-10-26).
- Then `bench --site bpt.localhost migrate` (plus `bench clear-cache` if Desk still shows the old one) and open the
  form or list in Desk.
