#!/usr/bin/env bash
# Local gate CCTV chain on a developer machine (spec docs/superpowers/specs/2026-12-20-gate-cctv-live-design.md):
#   fake camera (ffmpeg test pattern, HEVC) -> "camera" MediaMTX 127.0.0.1:18554 (user/password, API 127.0.0.1:19997)
#   -> "PC" MediaMTX 127.0.0.1:8554 (deploy/live/pc.yml.j2, transcode to H.264)
#   -> "relay" MediaMTX HLS 127.0.0.1:18888 (deploy/live/relay.yml.j2, JWT against bpt.cctv.jwks)
# Usage: tools/cctv_lokal.sh naik [--kamera-asli] | turun | kamera-mati | status   (run it directly: it needs bash, not `zsh file`)
#   naik         downloads the pinned MediaMTX (SHA-256 checked), renders both templates, starts the three servers
#   naik --kamera-asli  the REAL gate camera instead of the fake one (manual test, never in /run-checks): no fake camera;
#                the camera is reached through an SSH tunnel you open yourself in another terminal first
#                  ssh -o ExitOnForwardFailure=yes -N -L 18554:10.43.0.10:554 pc-spbe-01   (Mac on the Headscale VPN)
#                naik checks that 127.0.0.1:18554 listens, asks for the camera's admin code (hidden prompt, read from the
#                terminal or stdin; never argv, env or a log), and renders it, percent-encoded, into the PC config
#                (pc.yml in the work folder, 0600). `turun` deletes that file. The first 401 from the camera stops the
#                whole chain at once (a camera may lock its account after a few wrong codes), and a failure or Ctrl-C
#                after pc.yml exists does the same. `kamera-mati` and `cctv_desk.mjs --lokal` are for the fake camera
#                only. Step by step: .claude/rules/tools.md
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

# EXIT trap of the real-camera mode: after an abnormal end, take the chain down (idempotent, `turun_semua` removes the pointer)
sapu() {
	local rc=$?
	if [ "$rc" != 0 ] && [ -f "$PENUNJUK" ]; then turun_semua; fi
	return 0
}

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
		hidup "$dir" "$nama" || { echo "Dihentikan: $nama (PID $pid)."; return 0; }
		sleep 0.1
	done
	kill -KILL "$pid" 2>/dev/null || true
	for a in $anak; do
		ps -p "$a" -o comm= 2>/dev/null | grep -q ffmpeg && kill -TERM "$a"
	done
	echo "Dihentikan paksa: $nama (PID $pid), ffmpeg-nya juga."
}

tunggu_port() {
	local port="$1" nama="$2"
	for _ in $(seq 1 100); do
		nc -z 127.0.0.1 "$port" 2>/dev/null && return 0
		sleep 0.1
	done
	gagal "$nama tidak mendengar di 127.0.0.1:$port; lihat lognya di $DIR"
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
	local asli=0
	case "${1:-}" in "") ;; --kamera-asli) asli=1 ;; *) gagal "opsi tidak dikenal: $1 (hanya --kamera-asli)" ;; esac
	if [ -f "$PENUNJUK" ]; then
		local lama
		lama="$(cat "$PENUNJUK")"
		for n in "${SEMUA[@]}"; do
			hidup "$lama" "$n" && gagal "rantai sudah berjalan di $lama; jalankan: tools/cctv_lokal.sh turun"
		done
	fi
	command -v ffmpeg >/dev/null || gagal "ffmpeg tidak ditemukan"
	command -v uv >/dev/null || gagal "uv tidak ditemukan"
	curl -fsS -o /dev/null "$JWKS" || gagal "JWKS tidak terjangkau di $JWKS (jalankan bench dengan situsnya, lihat bagian atas skrip)"
	local kode=""
	if [ "$asli" = 1 ]; then
		nc -z 127.0.0.1 18554 2>/dev/null || gagal "Tunnel ke kamera belum aktif: tidak ada yang mendengar di 127.0.0.1:18554. Mac harus tersambung ke VPN Headscale. Buka di terminal lain: ssh -o ExitOnForwardFailure=yes -N -L 18554:10.43.0.10:554 pc-spbe-01"
		IFS= read -r -s -p "Kode kamera (user admin, tidak tampil): " kode || true
		echo >&2
		[ -n "$kode" ] || gagal "kode kamera kosong"
	fi

	DIR="$(mktemp -d "$SEM/bpt-cctv-lokal.XXXXXX")"
	chmod 700 "$DIR"
	echo "$DIR" > "$PENUNJUK"
	# real camera: a failure or Ctrl-C from here on stops the chain and deletes pc.yml (the code), as `turun` does
	[ "$asli" = 1 ] && trap 'sapu' EXIT && trap 'exit 130' INT TERM

	local os arch plat tar sha
	os="$(uname -s | tr '[:upper:]' '[:lower:]')"
	arch="$(uname -m)"
	case "$arch" in x86_64) arch=amd64 ;; aarch64) arch=arm64 ;; esac
	plat="${os}_${arch}"
	sha="$(sha_untuk "$plat")"
	[ -n "$sha" ] || gagal "tidak ada checksum untuk $plat"
	tar="mediamtx_${VERSI}_${plat}.tar.gz"
	echo "Mengunduh MediaMTX $VERSI ($plat)..."
	curl -fsSL -o "$DIR/$tar" "https://github.com/bluenviron/mediamtx/releases/download/$VERSI/$tar"
	echo "$sha  $DIR/$tar" | shasum -a 256 -c - >/dev/null || gagal "SHA-256 $tar tidak cocok"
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
	[ "$asli" = 1 ] || cat > "$DIR/kamera.yml" <<-EOF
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
	if [ "$asli" = 1 ]; then
		echo asli > "$DIR/mode"
		# the code travels by stdin only (printf is a builtin: never in argv); percent-encoded for the URL, JSON-escaped by json
		printf '%s' "$kode" | uv run --quiet --no-project python3 -I -c '
import json, sys, urllib.parse
url = "rtsp://admin:" + urllib.parse.quote(sys.stdin.read(), safe="") + "@127.0.0.1:18554/" + sys.argv[1]
print(json.dumps({"kamera_url": url, "listen_ip": "127.0.0.1", "relay_user": "relay", "relay_ip": "127.0.0.1", "relay_pass_hash": sys.argv[2], "transcode": True}))
' "$KAMERA_PATH" "$relay_hash" | render pc.yml.j2 > "$DIR/pc.yml"
		kode=""
		chmod 600 "$DIR/pc.yml"
	else
		printf '{"kamera_url": "rtsp://kamera:%s@127.0.0.1:18554/%s", "listen_ip": "127.0.0.1", "relay_user": "relay", "relay_ip": "127.0.0.1", "relay_pass_hash": "%s", "transcode": true}' \
			"$kam_pass" "$KAMERA_PATH" "$relay_hash" | render pc.yml.j2 > "$DIR/pc.yml"
	fi
	printf '{"kamera": [{"path": "spbe/UJBS/gate", "source": "rtsp://relay:%s@127.0.0.1:8554/gate"}], "jwks_url": "%s", "hls_listen": "127.0.0.1:18888", "hls_allow_origins": ["%s"]}' \
		"$relay_pass" "$JWKS" "$ORIGIN" | render relay.yml.j2 > "$DIR/relay.yml"
	# for the test's own checks (a read without, or with a wrong, credential); never printed
	printf '%s\n' "$relay_pass" > "$DIR/relay_pass"

	local n port semua=("${SEMUA[@]}")
	[ "$asli" = 1 ] && semua=(pc relay)
	for n in "${semua[@]}"; do
		nohup "$mtx" "$DIR/$n.yml" > "$DIR/$n.log" 2>&1 &
		echo $! > "$DIR/$n.pid"
		case "$n" in kamera) port=18554 ;; pc) port=8554 ;; relay) port=18888 ;; esac
		tunggu_port "$port" "$n"
	done
	echo "Rantai berjalan di $DIR"
	if [ "$asli" = 1 ]; then
		# one on-demand pull of the PC's raw camera path proves the tunnel, the code and the stream. The FIRST 401 in the PC's
		# log ends everything at once: MediaMTX retries a failing on-demand source (~5 s apart) while a reader waits, and a
		# camera may lock its account after a few wrong codes
		echo "Memeriksa kamera asli lewat tunnel (maksimal 20 detik)..."
		ffprobe -v error -rw_timeout 15000000 -rtsp_transport tcp "rtsp://127.0.0.1:8554/kamera" >/dev/null 2>&1 &
		local fp=$! rc=0 salah=0
		while kill -0 "$fp" 2>/dev/null; do
			if grep -q "401 (Unauthorized)" "$DIR/pc.log"; then salah=1; kill "$fp" 2>/dev/null || true; break; fi
			sleep 0.2
		done
		{ wait "$fp" || rc=$?; } 2>/dev/null
		grep -q "401 (Unauthorized)" "$DIR/pc.log" && salah=1
		if [ "$salah" = 1 ]; then
			turun_semua
			gagal "kamera menolak kode itu (401). Kode salah. Jangan coba berulang kali: kamera bisa mengunci akun setelah beberapa kali salah. Periksa kode di stiker kamera dulu, lalu jalankan naik --kamera-asli sekali lagi. Rantai sudah dihentikan dan pc.yml dihapus."
		fi
		if [ "$rc" = 0 ]; then
			echo "  kamera: OK (aliran menjawab)"
			echo "  Tarikan pertama lewat VPN dan tunnel bisa lambat: bila halaman menulis 'Kamera tidak terjangkau', klik 'Coba lagi' sekali."
		else
			echo "  kamera: TIDAK MENJAWAB dalam 20 detik. Tunnel ke host lain, kamera mati, atau VPN putus; lihat $DIR/pc.log. Jangan coba kode lain berulang kali." >&2
		fi
		trap - EXIT INT TERM  # the chain stays up for the browser: `turun` ends it
	fi
	echo "  relay HLS: http://127.0.0.1:18888/spbe/UJBS/gate/index.m3u8 (perlu token Bearer)"
	echo "Situs butuh (dijalankan developer, jika belum diatur):"
	echo "  bench --site $SITE set-config bpt_cctv_url http://127.0.0.1:18888"
	echo "  bench --site $SITE set-config --parse bpt_cctv_kamera '{\"UJBS\": [\"gate\"]}'"
}

# the real camera's code sits in pc.yml: it goes with the chain
turun_semua() {
	for n in relay pc kamera; do henti "$DIR" "$n"; done
	[ -f "$DIR/mode" ] && rm -f "$DIR/pc.yml" && echo "pc.yml (berisi kode kamera) dihapus."
	rm -f "$PENUNJUK"
}

perlu_dir() {
	[ -f "$PENUNJUK" ] || gagal "belum ada yang dijalankan (tidak ada $PENUNJUK)"
	DIR="$(cat "$PENUNJUK")"
}

case "${1:-}" in
	naik) naik "${2:-}" ;;
	turun)
		perlu_dir
		turun_semua
		echo "Rantai mati. Folder kerja disimpan: $DIR"
		;;
	kamera-mati) perlu_dir; henti "$DIR" kamera ;;
	status)
		perlu_dir
		for n in "${SEMUA[@]}"; do
			[ "$n" = kamera ] && [ -f "$DIR/mode" ] && continue
			if hidup "$DIR" "$n"; then echo "$n: running (PID $(cat "$DIR/$n.pid"))"; else echo "$n: stopped"; fi
		done
		;;
	*) echo "Pemakaian: $0 naik [--kamera-asli] | turun | kamera-mati | status" >&2; exit 2 ;;
esac
