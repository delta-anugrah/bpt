#!/usr/bin/env python3
"""PreToolUse guard (.claude/settings.json): refuse hand edits to the generated twin files.

twin.js is written by tools/port_twin.py from the standalone demo, twin14.js by tools/port_twin14.py from
tools/bpt_live_14.html, twin_cym.js by tools/port_twin_cym.py from tools/bpt_live_cym.html, twin_ujb.js by
tools/port_twin_ujb.py from tools/bpt_live_ujb.html; a hand edit is lost on the next port (.claude/rules/twin.md).
The port scripts run through Bash, so this guard never stops them.
"""

import json
import sys

GENERATED = (
	"bpt/public/js/bpt_live/twin.js",
	"bpt/public/js/bpt_live/twin14.js",
	"bpt/public/js/bpt_live/twin_cym.js",
	"bpt/public/js/bpt_live/twin_ujb.js",
)

try:
	path = (json.load(sys.stdin).get("tool_input") or {}).get("file_path") or ""
except (ValueError, AttributeError):
	sys.exit(0)  # a broken guard must never block work

if path.replace("\\", "/").endswith(GENERATED):
	print(
		f"{path} is generated and a hand edit is lost on the next port. Change the standalone demo "
		"(tools/bpt_live_14.html for twin14.js, tools/bpt_live_cym.html for twin_cym.js, tools/bpt_live_ujb.html for twin_ujb.js) "
		"and re-port: see the /port-twin skill.",
		file=sys.stderr,
	)
	sys.exit(2)
