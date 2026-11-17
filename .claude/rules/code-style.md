---
paths:
  - "bpt/**/*.py"
  - "bpt/public/**/*.{js,css}"
  - "tools/**/*.{py,mjs,sh}"
---

# Code style

Match the code around you. What it does today:

- Python 3.14 (`pyproject.toml`), ruff for lint and format: tabs, double quotes, lines up to 110. The app's JS, CSS
  and HTML under `bpt/` use tabs too (`.editorconfig`); the scripts in `tools/` mostly use spaces, so match the file
  you are in. DocType JSON: 1-space indent.
- Names are Indonesian (`atur`, `sinkron`, `saring`, `tolak`, `boleh`, `tutup_hari`); comments, docstrings and
  docs are English. UI text is Indonesian, written directly (no `__()`).
- The modules that carry rules (`peran`, `blokir`, `asisten`, `rbs`, `stok`, `pengiriman`, `cetak`, `laporan`) open
  with a docstring that says what the module is for and why; give a new one the same. Decisions are cited with who
  and when, "(Jesse 2026-10-20)"; facts from the standard with `§x.y p.N`.
- Comments say why (the bug, the decision, the Frappe quirk), not what the line does.
- Behaviour hangs off module-level UPPER_CASE tables (`STATIONS`, `SITUS`, `TANPA`, `BOLEH`, `ERPNEXT_BOLEH`):
  change the table, not a special case in the code.
- A server module that guards something has a `_check()`, run with
  `bench --site bpt.localhost execute bpt.<module>._check`. It asserts with a message that says how to fix the
  setup ("run bpt.setup.seed_demo first") and rolls back what it writes. Exception: a check that drives a real
  HTTP request through the WSGI app must commit (the request opens its own DB connection), so it creates a
  throwaway user and cleans up in `finally` instead (`bpt.replikasi.auth._check`, `bpt.replikasi.sumber._check`,
  `bpt.replikasi.log._check` part 2). When you fix a bug or close a bypass,
  add it to that `_check` so it is replayed, and list a new `_check` in CLAUDE.md's Commands.
- Client code: bundles are `bpt/public/js/*.bundle.js` (built by `bench build --app bpt`); per-doctype scripts
  are `bpt/public/js/<doctype>.js`, wired in `hooks.py` (`doctype_js`, `doctype_list_js`).
- Commits follow Conventional Commits, as in the history: `feat: …`, `fix(bpt_live): …`, `chore: …`, `docs: …`.
