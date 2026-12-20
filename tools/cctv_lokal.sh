#!/usr/bin/env bash
# Local gate CCTV chain on a developer machine (spec docs/superpowers/specs/2026-12-20-gate-cctv-live-design.md):
#   fake camera (ffmpeg test pattern, HEVC) -> "camera" MediaMTX 127.0.0.1:18554 (user/password, API 127.0.0.1:19997)
#   -> "PC" MediaMTX 127.0.0.1:8554 (deploy/live/pc.yml.j2, transcode to H.264)
#   -> "relay" MediaMTX HLS 127.0.0.1:18888 (deploy/live/relay.yml.j2, JWT against bpt.cctv.jwks)
# Usage: tools/cctv_lokal.sh naik | turun | kamera-mati | status
#   naik         downloads the pinned MediaMTX (SHA-256 checked), renders both templates, starts the three servers
#   turun        stops exactly the processes `naik` started (recorded PIDs); the work folder is left in place
#   kamera-mati  stops only the camera MediaMTX (and its ffmpeg), for the "camera unreachable" case
# Everything lives in one `mktemp -d` folder; its path is kept in $TMPDIR/bpt-cctv-lokal.dir.
# Needs ffmpeg (libx265, libx264), curl, uv (renders with jinja2, hashes with argon2-cffi), and the site's bench served
# with its site pinned, because MediaMTX fetches the JWKS from 127.0.0.1 without a Host header:
#   bench --site cloud2.localhost serve --port 8037
# Environment: CCTV_JWKS (default http://127.0.0.1:8037/api/method/bpt.cctv.jwks), CCTV_ORIGIN (the Desk origin
# allowed by CORS, default http://cloud2.localhost:8037), CCTV_SITE (default cloud2.localhost, only for the hint).
set -euo pipefail

VERSI=v1.22.1
# the release's checksums.sha256 (macOS ships bash 3.2: no associative arrays)
sha_untuk() {
	case "$1" in
		darwin_arm64) echo eb73011e3fc8ad2e709bf962e7101417cfcf700d465125d55686bbe6a50e85ce ;;
		darwin_amd64) echo f6b1df4e97b18c1e0ca1a76e4f687c2afcb78b4c49521680565b28262204ad51 ;;
		linux_amd64) echo 654fefeaefacec7af6b439ab918cddef24189111a50a6df23ee29aa0c0c31d13 ;;
		linux_arm64) echo 8e87db9faa4f875a1edbae708cfc817ded30ea24a0a249a7f30ae46015d53bf7 ;;
	esac
}
REPO="$(cd "$(dirname "$0")/.." && pwd)"
SEM="${TMPDIR:-/tmp}"; SEM="${SEM%/}"
PENUNJUK="$SEM/bpt-cctv-lokal.dir"
JWKS="${CCTV_JWKS:-http://127.0.0.1:8037/api/method/bpt.cctv.jwks}"
ORIGIN="${CCTV_ORIGIN:-http://cloud2.localhost:8037}"
SITE="${CCTV_SITE:-cloud2.localhost}"
KAMERA_PATH="Streaming/Channels/102"
SEMUA=(kamera pc relay)

gagal() { echo "cctv_lokal: $*" >&2; exit 1; }

# a recorded PID that still runs MediaMTX (a reused PID is left alone)
hidup() {
	local f="$1/$2.pid" pid
	[ -f "$f" ] || return 1
	pid="$(cat "$f")"
	ps -p "$pid" -o comm= 2>/dev/null | grep -q mediamtx
}

henti() {
	local dir="$1" nama="$2" pid anak
	hidup "$dir" "$nama" || return 0
	pid="$(cat "$dir/$nama.pid")"
	# its ffmpeg children (runOnInit/runOnDemand), taken now: after a forced kill they would belong to init
	anak="$(pgrep -P "$pid" || true)"
	kill -TERM "$pid"
	for _ in $(seq 1 50); do
		hidup "$dir" "$nama" || { echo "Stopped $nama (PID $pid)."; return 0; }
		sleep 0.1
	done
	kill -KILL "$pid" 2>/dev/null || true
	for a in $anak; do
		ps -p "$a" -o comm= 2>/dev/null | grep -q ffmpeg && kill -TERM "$a"
	done
	echo "Stopped $nama (PID $pid, forced; its ffmpeg children too)."
}

tunggu_port() {
	local port="$1" nama="$2"
	for _ in $(seq 1 100); do
		nc -z 127.0.0.1 "$port" 2>/dev/null && return 0
		sleep 0.1
	done
	gagal "$nama did not listen on 127.0.0.1:$port; see its log in $DIR"
}

# jinja2 with Ansible's defaults (trim_blocks) and its to_json filter; variables as JSON on stdin
render() {
	uv run --quiet --no-project --with 'jinja2>=3.1,<4' python3 -I -c '
import json, sys, jinja2
env = jinja2.Environment(loader=jinja2.FileSystemLoader(sys.argv[1]), trim_blocks=True, undefined=jinja2.StrictUndefined, keep_trailing_newline=True)
env.filters["to_json"] = json.dumps
sys.stdout.write(env.get_template(sys.argv[2]).render(**json.load(sys.stdin)))
' "$REPO/deploy/live" "$1"
}

naik() {
	if [ -f "$PENUNJUK" ]; then
		local lama
		lama="$(cat "$PENUNJUK")"
		for n in "${SEMUA[@]}"; do
			hidup "$lama" "$n" && gagal "already running in $lama; run: tools/cctv_lokal.sh turun"
		done
	fi
	command -v ffmpeg >/dev/null || gagal "ffmpeg not found"
	command -v uv >/dev/null || gagal "uv not found"
	curl -fsS -o /dev/null "$JWKS" || gagal "JWKS not reachable at $JWKS (serve the bench with its site pinned, see the header)"

	DIR="$(mktemp -d "$SEM/bpt-cctv-lokal.XXXXXX")"
	chmod 700 "$DIR"
	echo "$DIR" > "$PENUNJUK"

	local os arch plat tar sha
	os="$(uname -s | tr '[:upper:]' '[:lower:]')"
	arch="$(uname -m)"
	case "$arch" in x86_64) arch=amd64 ;; aarch64) arch=arm64 ;; esac
	plat="${os}_${arch}"
	sha="$(sha_untuk "$plat")"
	[ -n "$sha" ] || gagal "no pinned checksum for $plat"
	tar="mediamtx_${VERSI}_${plat}.tar.gz"
	echo "Downloading MediaMTX $VERSI ($plat)..."
	curl -fsSL -o "$DIR/$tar" "https://github.com/bluenviron/mediamtx/releases/download/$VERSI/$tar"
	echo "$sha  $DIR/$tar" | shasum -a 256 -c - >/dev/null || gagal "SHA-256 mismatch for $tar"
	mkdir "$DIR/bin"
	tar -xzf "$DIR/$tar" -C "$DIR/bin" mediamtx
	local mtx="$DIR/bin/mediamtx"

	local kam_pass relay_pass relay_hash
	kam_pass="$(openssl rand -hex 16)"
	relay_pass="$(openssl rand -hex 16)"
	relay_hash="$(printf '%s' "$relay_pass" | uv run --quiet --no-project --with 'argon2-cffi>=23,<26' python3 -I -c 'import sys, argon2; print("argon2:" + argon2.PasswordHasher().hash(sys.stdin.read()))')"

	umask 077
	# the fake camera: publishes its own test pattern (HEVC, like the gate camera's sub stream) and serves it with a
	# user/password; its API on localhost lets the test count readers
	cat > "$DIR/kamera.yml" <<-EOF
		logLevel: warn
		authMethod: internal
		authInternalUsers:
		  - user: kamera
		    pass: "$kam_pass"
		    ips: ["127.0.0.1"]
		    permissions: [{action: read, path: "$KAMERA_PATH"}, {action: publish, path: "$KAMERA_PATH"}]
		  - user: any
		    ips: ["127.0.0.1"]
		    permissions: [{action: api}]
		api: true
		apiAddress: 127.0.0.1:19997
		metrics: false
		pprof: false
		playback: false
		rtmp: false
		hls: false
		webrtc: false
		srt: false
		moq: false
		rtsp: true
		rtspTransports: [tcp]
		rtspAddress: 127.0.0.1:18554
		paths:
		  "$KAMERA_PATH":
		    runOnInit: ffmpeg -nostdin -loglevel error -re -f lavfi -i testsrc2=size=768x432:rate=10 -c:v libx265 -preset ultrafast -tune zerolatency -x265-params keyint=20:log-level=error -pix_fmt yuv420p -f rtsp -rtsp_transport tcp rtsp://kamera:$kam_pass@127.0.0.1:18554/$KAMERA_PATH
		    runOnInitRestart: yes
	EOF
	printf '{"kamera_url": "rtsp://kamera:%s@127.0.0.1:18554/%s", "listen_ip": "127.0.0.1", "relay_user": "relay", "relay_ip": "127.0.0.1", "relay_pass_hash": "%s", "transcode": true}' \
		"$kam_pass" "$KAMERA_PATH" "$relay_hash" | render pc.yml.j2 > "$DIR/pc.yml"
	printf '{"kamera": [{"path": "spbe/UJBS/gate", "source": "rtsp://relay:%s@127.0.0.1:8554/gate"}], "jwks_url": "%s", "hls_listen": "127.0.0.1:18888", "hls_allow_origins": ["%s"]}' \
		"$relay_pass" "$JWKS" "$ORIGIN" | render relay.yml.j2 > "$DIR/relay.yml"
	# for the test's own checks (a read without, or with a wrong, credential); never printed
	printf '%s\n' "$relay_pass" > "$DIR/relay_pass"

	local n port
	for n in "${SEMUA[@]}"; do
		nohup "$mtx" "$DIR/$n.yml" > "$DIR/$n.log" 2>&1 &
		echo $! > "$DIR/$n.pid"
		case "$n" in kamera) port=18554 ;; pc) port=8554 ;; relay) port=18888 ;; esac
		tunggu_port "$port" "$n"
	done
	echo "Chain is up in $DIR"
	echo "  relay HLS: http://127.0.0.1:18888/spbe/UJBS/gate/index.m3u8 (Bearer token required)"
	echo "The site needs (run by the developer, if not set yet):"
	echo "  bench --site $SITE set-config bpt_cctv_url http://127.0.0.1:18888"
	echo "  bench --site $SITE set-config --parse bpt_cctv_kamera '{\"UJBS\": [\"gate\"]}'"
}

perlu_dir() {
	[ -f "$PENUNJUK" ] || gagal "nothing started (no $PENUNJUK)"
	DIR="$(cat "$PENUNJUK")"
}

case "${1:-}" in
	naik) naik ;;
	turun)
		perlu_dir
		for n in relay pc kamera; do henti "$DIR" "$n"; done
		rm -f "$PENUNJUK"
		echo "Chain is down. Work folder kept: $DIR"
		;;
	kamera-mati) perlu_dir; henti "$DIR" kamera ;;
	status)
		perlu_dir
		for n in "${SEMUA[@]}"; do
			if hidup "$DIR" "$n"; then echo "$n: running (PID $(cat "$DIR/$n.pid"))"; else echo "$n: stopped"; fi
		done
		;;
	*) echo "Usage: $0 naik | turun | kamera-mati | status" >&2; exit 2 ;;
esac
