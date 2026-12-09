---
name: port-twin
description: Changes the BPT Live 3D twin the only way that lasts, by editing its source (the standalone demo, tools/bpt_live_14.html for PT Sumedang Indah's 18-station twin, tools/bpt_live_cym.html for PT CIAYUMAJAKUNING GAS's 22-station twin, or tools/bpt_live_ujb.html for BPT Petras Ujung Berung's 14-station twin) and regenerating bpt/public/js/bpt_live/twin.js, twin14.js, twin_cym.js or twin_ujb.js with tools/port_twin.py / port_twin14.py / port_twin_cym.py / port_twin_ujb.py, then rebuilding and running the twin tests. Use for any change to what the twin draws, how it moves or its Desk layout.
argument-hint: "[what to change]"
---

# Change the twin

`twin.js`, `twin14.js`, `twin_cym.js` and `twin_ujb.js` are generated, and a hook refuses hand edits. Background: `.claude/rules/twin.md`.
Keep the twin's process story (CLAUDE.md, Rules): fix bugs and wrong numbers; anything else only when asked.

## 1. Find the source

| Twin | Used by | Source | Port |
|---|---|---|---|
| `twin14.js` | SMD (`TWIN_SENDIRI`, `bpt_live.bundle.js`) | `tools/bpt_live_14.html` (in this repo) | `tools/port_twin14.py` |
| `twin_cym.js` | CMG (`TWIN_SENDIRI`) | `tools/bpt_live_cym.html` (in this repo) | `tools/port_twin_cym.py` |
| `twin_ujb.js` | UJB (`TWIN_SENDIRI`) | `tools/bpt_live_ujb.html` (in this repo; tabung go through stations 1..14 with carriers and trucks, `twin.md`) | `tools/port_twin_ujb.py` |
| `twin.js` | every other BPT | `MotionClone/bpt-live/index.html` (not in this repo) | `tools/port_twin.py` |

```bash
MC="${BPT_MOTIONCLONE:-$HOME/Desktop/MotionClone}"; ls "$MC/bpt-live/index.html"
```

No standalone means no way to change `twin.js`: stop and ask the developer for the MotionClone folder.

## 2. Change the source

- Station names, numbers and order follow Panduan BPT 2025 plus the seal tape at 16, 19 stations by default
  (`setup.STATIONS`); SMD's twin has its own 18 in its own order (`setup.STATIONS_SMD`), CMG's its own 22 (`setup.STATIONS_CMG`), UJB's its own 14 (`setup.STATIONS_UJB`). Layout rules are in `twin.md`.
  The twin matches records by `kunci`, so a new station needs its key in `setup.KUNCI`, and in `setup.KUNCI_SMD`,
  `setup.KUNCI_CMG` or `setup.KUNCI_UJB` too if that layout has it.
- Mount API, data mode and the Desk layout are added by the port script. If the change is there, edit the port
  script's substitutions, not the output.
- With the standalone at hand, check the sim first: `node tools/probe.mjs 3` and `node tools/probe2.mjs`.

## 3. Port

The scripts read and write fixed paths: `~/Desktop/MotionClone/bpt-live/index.html` in, `~/Desktop/bpt/bpt/public/js/bpt_live/`
out. When this repo is somewhere else, run them under a throwaway HOME that points there, from the repo root:

```bash
MC="${BPT_MOTIONCLONE:-$HOME/Desktop/MotionClone}"
T=$(mktemp -d) && mkdir "$T/Desktop" && ln -s "$PWD" "$T/Desktop/bpt" && ln -s "$MC" "$T/Desktop/MotionClone"
HOME="$T" python3 tools/port_twin.py        # or tools/port_twin14.py, tools/port_twin_cym.py, tools/port_twin_ujb.py
git status --short bpt/public/js/bpt_live/  # the port must show up here
```

Every substitution must match exactly once; an exit 1 means the source changed where the script patches it.
The port does not copy textures: when the standalone's images changed, copy them into `bpt/public/images/`.

## 4. Build and test

1. `cd "${BPT_BENCH:-$HOME/Desktop/bpt-bench}" && bench build --app bpt`
2. `node tools/twintest.mjs` and `node tools/petatest.mjs`; for `twin_cym.js` and `twin_ujb.js` also `node tools/peta_desk.mjs`
   (needs `bench start` and CMG and UJB seeded): the stub tests never mount it
3. In Desk, open `/desk/bpt-live` (`tools/masuk.sh <email>` for another role). If `bpt_live.js` (the page script)
   changed, run `bench clear-cache` first: Desk keeps page scripts in localStorage.
4. Update `.claude/rules/twin.md` when behaviour or layout changed.
