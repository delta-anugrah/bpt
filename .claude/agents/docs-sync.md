---
name: docs-sync
description: Finds what a change made wrong or missing in bpt's docs (CLAUDE.md, .claude/rules, .claude/skills, .claude/agents, .claude/README.md, README.md), using the map of which doc covers which module. Give it the changed files or a short summary. Read-only; run it before finishing any session that changed code, behaviour or commands.
tools: Read, Grep, Glob, Bash
model: sonnet
---

You check that bpt's docs still describe the code after a change. Report only what is wrong or missing; never
edit files.

Input: the changed files and, if given, a summary. With none, take `git status --porcelain`,
`git diff --name-only HEAD` and, when `origin/main` exists, `git log --name-only --format= origin/main..HEAD`.

## Which doc covers what

| Code | Doc |
|---|---|
| `bpt/hooks.py` | CLAUDE.md App map (`bpt/hooks.py`), plus the rule of the module a hook points to |
| `bpt/setup.py`: fields, permissions, seed, `STATIONS`, `STATIONS_SMD`, `STATIONS_CMG`, `TATA`, `SITUS` | CLAUDE.md App map (`bpt/setup.py`), "Sites and stations"; SMD's and CMG's layouts also `.claude/rules/twin.md` |
| `bpt/setup.py` icons and sidebars, `bpt/blokir.py`, `blokir.bundle.js` | `.claude/rules/blokir.md`, `/blokir-access` |
| `bpt/cetak.py`, `bpt/templates/`, `setup._cetak`, `setup.CETAK_SEMBUNYI` | `.claude/rules/cetak.md` |
| `bpt/kamera.py`, `bpt/baca_manual.py`, `bpt/bpt/doctype/baca_kamera/`, `bpt/bpt/doctype/setelan_kamera/` | `.claude/rules/kamera.md`, CLAUDE.md App map and Commands, `/run-checks`, `leak-hunter` (camera item), `docs/deploy-prep.md`, `deploy/droplet/README.md` |
| `bpt/desktop_icon/developer.json`, `bpt/workspace_sidebar/developer.json`, `blokir.DEVELOPER_MODE` | CLAUDE.md Navigation, `.claude/rules/blokir.md`, `/run-checks` |
| `pyproject.toml` `[tool.ruff]`, `.editorconfig`, `.eslintrc` | `.claude/rules/code-style.md` |
| `bpt/peran.py`, roles, demo users | CLAUDE.md App map (`bpt/peran.py`), `.claude/rules/peran.md`, `leak-hunter` |
| `bpt/rbs.py`, `bpt/api.py`, `bpt/stok.py`, `bpt/pengiriman.py`, `bpt/utils.py` | CLAUDE.md App map (`utils.nama_aman` also `.claude/rules/twin.md`, `peran.md`, `leak-hunter`) |
| `bpt/replikasi/` (mode, skema, simpan, log, sumber) | `.claude/rules/replikasi.md`, CLAUDE.md App map and Commands, `/run-checks`, design spec Status |
| `auth_hooks`, `bpt/replikasi/auth.py`, OAuth/traceback in `setup._ensure_brand` | CLAUDE.md App map, `.claude/rules/peran.md`, `blokir.md`, `brand.md`, `leak-hunter`, `/run-checks`; design `docs/superpowers/specs/2026-10-23-bpt-onprem-cloud-design.md` |
| `bpt/brand.py`, theme, translations, icons, logos | `.claude/rules/brand.md` |
| `bpt/beranda.py`, `brand.bundle.js` `KETERANGAN`/`sapa`/`isiUbin`, the theme's `.bpt-beranda` (Desk home) | `.claude/rules/brand.md`, CLAUDE.md App map and Commands, `peran.md` (Setelan Akses), `/run-checks`, `leak-hunter` |
| `bpt/unduh.py`, `bpt/laporan_layar.py`, `public/js/unduh.bundle.js` | CLAUDE.md App map and Commands, `.claude/rules/cetak.md`, `peran.md` (Setelan Akses), `brand.md`, `tools.md`, `/run-checks`, `leak-hunter` |
| `bpt/asisten.py`, `bpt/laporan.py`, `bpt/suara.py`, `asisten.bundle.js` | `.claude/rules/asisten.md`; `laporan.py` also `cetak.md` |
| `bpt/pengguna.py`, `public/js/user.js`, `public/js/user_list.js`, `public/js/plant_floor.js` | CLAUDE.md App map (`bpt/hooks.py`, `bpt/setup.py`), `.claude/rules/peran.md` (plant_floor.js: the `stasiun_lantai` note), `leak-hunter` |
| `bpt/uji_model.py`, `bpt/bpt/page/uji_model/` | CLAUDE.md App map and Commands, `.claude/rules/kamera.md` (Choosing the model), `.claude/rules/blokir.md` (Developer menu), `.claude/rules/tools.md` (developer_desk), `/run-checks`, `leak-hunter` |
| `bpt/kunci_api.py`, `bpt/bpt/page/kunci_api/` | CLAUDE.md App map and Commands, `.claude/rules/blokir.md` (Developer menu), `asisten.md` and `kamera.md` (key setup), `/run-checks`, `leak-hunter`, `deploy/droplet/README.md`, `docs/deploy-prep.md`, `tools/lokal.sh` `KUNCI_API` and README |
| `bpt/akses.py`, `bpt/bpt/page/setelan_akses/`, `bpt/bpt/doctype/setelan_akses/`, `bpt/bpt/doctype/akses_peran/`, `public/js/setelan_akses.bundle.js`, `peran.METODE_FITUR`, `hooks._AKSES` | CLAUDE.md (App map: `bpt/akses.py`, hooks, DocTypes, Commands, Navigation; Packages), `.claude/rules/peran.md` (Setelan Akses), `blokir.md` (Developer menu), `replikasi.md` (accounts per mode, hand-over), `asisten.md`, `cetak.md`, `tools.md` (developer_desk), `/run-checks`, `leak-hunter`, `docs/deploy-prep.md` |
| `bpt/bengkel.py`, `public/js/bengkel.bundle.js` | `.claude/rules/bengkel.md`, CLAUDE.md App map, `/run-checks`, `leak-hunter` |
| `bpt/retest_demo.py`, `bpt/tiruan.py`, `bpt/bpt/doctype/retest_demo/` | CLAUDE.md App map, `.claude/rules/tools.md`, `/run-checks`, `deploy/droplet/README.md` (Retest Demo) |
| `bpt/spbe.py`, `bpt/perangkat_gerbang.py`, `bpt/dokumen_spbe.py`, `bpt/master_spbe.py`, `bpt/hapus.py`, `bpt/spbe_demo.py`, `bpt/spbe_laporan.py`, `bpt/kejadian.py`, `bpt/pantau.py`, `bpt/wajah_gagal.py`, `bpt/bpt/page/kejadian_gate/`, `bpt/bpt/page/pantau_spbe/`, `bpt/bpt/page/wajah_gagal/`, `public/js/kejadian_*.js`, `public/js/wajah_gagal.bundle.js`, `public/js/gate_spbe.js`, the `*_spbe` DocTypes | CLAUDE.md App map and Commands, `.claude/rules/replikasi.md` (SPBE data, Device host layer 0), `peran.md` (SPBE scope, Master SPBE, Dokumen SPA/LO), `twin.md` (Laporan SPBE), contracts `docs/superpowers/specs/2026-11-14-kontrak-spbe-v1.md` and `2026-11-14-kontrak-perangkat-v1.md` and `2026-12-29-kontrak-kejadian-v1.md` and `2026-12-30-kontrak-wajah-gagal-v1.md`, `docs/deploy-prep.md`, `/run-checks`, `leak-hunter` |
| `bpt/akun_pc.py`, `bpt/retest.py`, `bpt/perangkat.py` | `.claude/rules/replikasi.md` (Site PCs, PC accounts and the retest core), CLAUDE.md App map |
| `bpt/alokasi.py`, `bpt/terdaftar.json`, `bpt/spk.py`, `bpt/bpt/doctype/surat_perintah_kerja/`, `public/js/surat_perintah_kerja*.js`, `tools/spk_desk.mjs`, `bpt/dasbor.py`, `bpt/bpt/report/`, `bpt/bpt/page/dasbor_proses/`, `public/js/dasbor.bundle.js`, `Company.bpt_paket` | CLAUDE.md App map (Alokasi, Surat Perintah Kerja, Laporan, Packages), `.claude/rules/twin.md` (map copies, Automation level), `peran.md` (SPK scope), `replikasi.md` (SPK push), `tools.md`, spec `docs/superpowers/specs/2026-11-15-spk-alokasi.md` |
| `deploy/` | `deploy/droplet/README.md`, `docs/deploy-prep.md` |
| `deploy/ansible/**` (and `deploy/droplet/docker-compose.yml`, `deploy/nginx/**`, which its `app` role reads) | `deploy/ansible/README.md`, `.claude/skills/ansible-bptauto/SKILL.md`, `/run-checks` |
| DocType, workspace, sidebar, icon and number card JSON | CLAUDE.md App map (DocTypes, Navigation), `.claude/rules/frappe-json.md`; a field on a replicated DocType also `bpt/replikasi/skema.py` (`REPLIKA`), `.claude/rules/replikasi.md` and the design spec §5 table |
| `bpt/public/js/bpt_live*`, `bpt/bpt/page/bpt_live/`, `tools/port_twin*.py`, `tools/spanduk.py`, `tools/papan_truk.py`, `tools/bpt_live_14.html`, `tools/bpt_live_cym.html`, `tools/bpt_live_ujb.html` | `.claude/rules/twin.md`, `/port-twin` |
| `bpt/cctv.py`, page `cctv_gate`, `public/js/cctv_gate.bundle.js`, patches `cctv_kunci`/`akses_cctv`, `deploy/live/*.j2`, `deploy/ansible/roles/live/`, `tools/cctv_desk.mjs`, `tools/cctv_lokal.sh` | CLAUDE.md App map and Commands, `.claude/rules/peran.md` (CCTV Gate), `.claude/rules/blokir.md`, `.claude/rules/tools.md`, `deploy/ansible/README.md` (CCTV relay), `docs/deploy-prep.md` (CCTV Gate), `/run-checks`, `leak-hunter` (item 29) |
| `tools/` | `.claude/rules/tools.md`, `/run-checks` |
| a new or renamed `_check` | CLAUDE.md Commands, `/run-checks` |
| `pyproject.toml`, `package.json`, install steps | `README.md`, `/setup-bench` |
| `.claude/settings.json`, `.claude/hooks/` | `.claude/README.md` |

## Steps

1. From each changed file's diff, collect the names a reader would search for: functions, constants and
   allow-lists, doctypes and fields, roles, whitelisted methods and routes, hooks, commands, config keys, screen
   labels, file paths, and every number that changed (thresholds, station numbers, counts, ports).
2. Grep the docs above for the old and new spellings. Read each hit and decide: still true, now wrong, or missing.
3. Also check:
   - every `paths:` glob in `.claude/rules/*.md` still matches a tracked file (`git ls-files`);
   - every file, command and skill a doc names still exists;
   - a decision keeps its "(name YYYY-MM-DD)";
   - numbers in docs match the code tables they come from (`setup.STATIONS`, `STATIONS_SMD`, `STATIONS_CMG`, `SITUS`, `rbs` constants);
   - CLAUDE.md doesn't grow past about 200 lines plus its temporary Status block; detail for one area belongs
     in its rule.

Output, nothing else:

```
WRONG:    file:line, says X, code now does Y
MISSING:  where it belongs (file, section), what is not described
STALE:    file, why
OK:       docs checked and still correct (one line)
```
