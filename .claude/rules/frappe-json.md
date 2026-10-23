---
paths:
  - "bpt/bpt/doctype/**"
  - "bpt/bpt/workspace/**"
  - "bpt/bpt/number_card/**"
  - "bpt/bpt/page/**"
  - "bpt/workspace_sidebar/**"
  - "bpt/desktop_icon/**"
---

# Editing Frappe JSON by hand

The site runs without `developer_mode` (CLAUDE.md, Rules), so DocType, page, workspace, sidebar, icon and number
card JSON is written by hand, never exported from Desk. When you change one:

- Bump its `"modified"` (format `"2026-10-22 10:00:00.000000"`, later than the current value), or `bench migrate`
  skips the file.
- Every Select gets a leading blank option (`"options": "\nLulus\nAfkir"`); otherwise a new doc gets the first
  option server-side.
- `workspace_sidebar/` and `desktop_icon/` hold JSON only: migrate parses every file in them. BPT Live stays first
  in `workspace_sidebar/bpt.json` (the icon opens the first item), and the Manufacturing and Stock sidebars reuse its
  names and icons (`setup.LABEL`, `setup.IKON_MENU`): change both together.
- A field on an ERPNext doctype is a `bpt_` custom field in `setup.ensure_setup`, not a JSON edit.
- A new DocType needs its folder with `__init__.py`, `<name>.json` and `<name>.py`, like the four in `bpt/bpt/doctype/`.
- Then `bench --site bpt.localhost migrate` (plus `bench clear-cache` if Desk still shows the old one) and open the
  form or list in Desk.
