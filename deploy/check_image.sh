#!/usr/bin/env bash
# Checks a built bpt image before it is pushed: the apps and their pinned commits, Python, Node 24.22.1, the bundles Desk loads,
# PDFs (WeasyPrint needs Pango), no credentials baked in, and bpt.__version__ equal to a release tag. Each of these fails
# silently on the droplet otherwise.
#
#   deploy/check_image.sh ghcr.io/delta-anugrah/bpt:v0.0.8
#   deploy/check_image.sh bpt:local                        (make setup's image: the version is printed, not compared)
set -euo pipefail

IMAGE="${1:?usage: $0 <image>}"
TAG=${IMAGE##*:}

docker run --rm -e TAG="$TAG" --entrypoint bash "$IMAGE" -c '
	set -euo pipefail
	cd /home/frappe/frappe-bench
	gagal() { echo "GAGAL: $*"; exit 1; }

	[ "$(tr "\n" " " < sites/apps.txt | xargs)" = "frappe erpnext bpt" ] || gagal "apps.txt: $(cat sites/apps.txt)"
	grep -qx "frappe 2231252fe8caf420e89914b2209d510d6de5aa9f" BUILD_INFO || gagal "frappe commit: $(cat BUILD_INFO)"
	grep -qx "erpnext 83f5c0349474ed26b067097b749ee05fe4e59209" BUILD_INFO || gagal "erpnext commit: $(cat BUILD_INFO)"
	env/bin/python --version | grep -q "^Python 3\.14\." || gagal "python: $(env/bin/python --version)"
	# 24.22.1 fixes CVE-2026-111497 (Brotli RCE); the Containerfile replaces 24.21.0 from the base image.
	[ "$(node -v)" = "v24.22.1" ] || gagal "node: $(node -v)"

	# assets/ is what the entrypoint links sites/assets to; every bundle hooks.py loads must be there.
	env/bin/python - <<-PY || gagal "bundles"
		import json, os, sys
		peta = json.load(open("assets/assets.json"))
		for kunci in ("bpt_live.bundle.js", "asisten.bundle.js", "brand.bundle.js", "blokir.bundle.js", "bpt_theme.bundle.css"):
		    berkas = peta.get(kunci)
		    if not berkas or not os.path.exists(berkas.replace("/assets/", "assets/", 1)):
		        sys.exit(f"{kunci}: {berkas}")
	PY

	# The websocket container runs apps/frappe/socketio.js: its npm deps must be in the image.
	(cd apps/frappe && node -e "for (const m of [\"socket.io\", \"cookie\"]) require.resolve(m)") || gagal "socketio deps"

	env/bin/python -c "import weasyprint; weasyprint.HTML(string=\"<p>x</p>\").write_pdf()" || gagal "weasyprint"

	# File names only, never the match itself: a real token must not reach the CI log.
	kena=$(grep -rlE "x-access-token:|gh[po]_[A-Za-z0-9]{20}|sk-ant-[A-Za-z0-9]" apps sites BUILD_INFO 2>/dev/null || true)
	[ -z "$kena" ] || gagal "kredensial di dalam image? $(echo "$kena" | head -20 | tr "\n" " ")"

	# A release tag (vX.Y.Z) must be the version /login and the user menus show (bpt/versi.py)
	versi=$(env/bin/python -c "import bpt; print(bpt.__version__)") || gagal "bpt.__version__"
	[[ ! "$TAG" =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]] || [ "v$versi" = "$TAG" ] || gagal "tag $TAG, bpt.__version__ $versi"
	echo "OK: $(tr "\n" " " < BUILD_INFO) versi v$versi"
'
