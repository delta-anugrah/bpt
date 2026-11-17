#!/usr/bin/env python3
"""Station 12 camera bridge for the demo (Abel 2026-11-15): polls nexio-pro-vision's inspections and sends a chosen
few, with their panorama, to bpt (`bpt.kamera.terima`, mode tunggal, an Administrator or System Manager API key).

shortcut: demo only. The real path is agen-lokasi on the BPT's PC (plan kamera-stasiun-12, task B).

nexio inspects about once a second while the cylinder turns and most turns come out NG (short panorama), so the
bridge sends an OK at most every --jeda-ok seconds and an NG only after --jeda-ng seconds without any send.

    python3 tools/kamera_jembatan.py --bpt http://bpt-docker.localhost:8090 --kunci-file ~/.bpt-kamera.key \\
        --plant-floor "<Plant Floor>" --project <nexio project id> [--no-seri-asli 106-002-170315]

--kunci-file holds `api_key:api_secret` (mode 0600). Standard library only.
"""

from __future__ import annotations  # macOS's own python3 is 3.9

import argparse
import json
import os
import re
import stat
import sys
import time
import urllib.error
import urllib.request

AMAN = re.compile(r"[^A-Za-z0-9 .\-/]")  # bpt refuses HTML and control characters; OCR text can carry anything


def bersih(teks) -> str | None:
	t = AMAN.sub("", str(teks or "")).strip()[:140]
	return t or None


def ambil(url: str, data: dict | None = None, kunci: str | None = None, waktu: int = 30) -> dict:
	kepala = {"Accept": "application/json"}
	body = None
	if data is not None:
		body = json.dumps(data).encode()
		kepala["Content-Type"] = "application/json"
	if kunci:
		kepala["Authorization"] = f"token {kunci}"
	req = urllib.request.Request(url, data=body, headers=kepala, method="POST" if body else "GET")
	with urllib.request.urlopen(req, timeout=waktu) as r:
		return json.loads(r.read())


def baca_kunci(path: str) -> str:
	st = os.stat(path)
	if st.st_mode & (stat.S_IRWXG | stat.S_IRWXO):
		sys.exit(f"{path} must be mode 0600")
	kunci = open(path).read().strip()
	if kunci.count(":") != 1:
		sys.exit(f"{path} must hold api_key:api_secret")
	return kunci


def hasil_alat(insp: dict, tool_id: str) -> dict:
	for t in insp.get("tool_results") or []:
		if t.get("tool_id") == tool_id:
			return t
	return {}


def teks_alat(t: dict) -> tuple[str | None, float | None]:
	"""The accepted text and its confidence; on NG the line with the most digits (then the most confident), so the
	card shows the closest read of the number rather than a stray word."""
	d = t.get("data") or {}
	if d.get("text"):
		return d["text"], d.get("confidence")
	angka = lambda x: sum(c.isdigit() for c in str(x.get("text") or ""))  # noqa: E731
	baris = sorted(d.get("lines") or [], key=lambda x: (angka(x), x.get("confidence") or 0), reverse=True)
	return (baris[0].get("text"), baris[0].get("confidence")) if baris else (None, None)


def kirim(a, kunci: str, insp: dict) -> dict:
	snap = ambil(f"{a.nexio}/api/inspections/{insp['id']}/snapshot")
	foto = (snap.get("frame") or {}).get("jpeg_base64")
	nrp, yakin = teks_alat(hasil_alat(insp, a.tool_nrp))
	prod, _ = teks_alat(hasil_alat(insp, a.tool_prod))
	data = {
		"plant_floor": a.plant_floor,
		"id_kamera": f"{a.project[:12]}-{insp['id']}",
		"status": "OK" if insp.get("status") == "OK" else "NG",
		"no_seri": bersih(nrp),
		"produksi": bersih(prod),
		"yakin": round(yakin * 100, 1) if isinstance(yakin, (int, float)) else None,
		"foto": foto,
		"no_seri_asli": a.no_seri_asli,
	}
	return ambil(f"{a.bpt}/api/method/bpt.kamera.terima", data, kunci, waktu=60).get("message") or {}


def main() -> None:
	p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
	p.add_argument("--nexio", default="http://127.0.0.1:8000")
	p.add_argument("--project", required=True, help="nexio project id")
	p.add_argument("--bpt", required=True, help="bpt site URL, e.g. http://bpt-docker.localhost:8090")
	p.add_argument("--kunci-file", required=True)
	p.add_argument("--plant-floor", required=True, help="the BPT (Plant Floor name) the photos belong to")
	p.add_argument("--no-seri-asli", help="the cylinder's registered serial (the demo cylinder), feeds the stored kamera_cocok")
	p.add_argument("--tool-nrp", default="ocr-nrp")
	p.add_argument("--tool-prod", default="ocr-prod")
	p.add_argument("--jeda-ok", type=float, default=8, help="seconds between two OK sends")
	p.add_argument("--jeda-ng", type=float, default=45, help="seconds without a send before an NG is sent")
	p.add_argument("--selang", type=float, default=1, help="poll interval (s)")
	a = p.parse_args()
	a.nexio, a.bpt = a.nexio.rstrip("/"), a.bpt.rstrip("/")
	kunci = baca_kunci(os.path.expanduser(a.kunci_file))

	terakhir_id, terakhir_kirim = None, 0.0
	print(f"Jembatan kamera: {a.nexio} project {a.project} -> {a.bpt} ({a.plant_floor})", flush=True)
	while True:
		try:
			daftar = ambil(f"{a.nexio}/api/inspections?project_id={a.project}&limit=50")
			daftar = sorted(daftar, key=lambda x: x["id"])
			if terakhir_id is None:  # start from now: never backfill old inspections
				terakhir_id = daftar[-1]["id"] if daftar else 0
				daftar = []
			baru = [x for x in daftar if x["id"] > terakhir_id]
			if baru:
				terakhir_id = baru[-1]["id"]
				sekarang = time.monotonic()
				ok = [x for x in baru if x.get("status") == "OK"]
				pilih = None
				if ok and sekarang - terakhir_kirim >= a.jeda_ok:
					pilih = ok[-1]
				elif not ok and sekarang - terakhir_kirim >= a.jeda_ng:
					pilih = baru[-1]
				if pilih:
					h = kirim(a, kunci, pilih)
					terakhir_kirim = time.monotonic()
					print(f"inspeksi {pilih['id']} {pilih.get('status')} -> {h.get('hasil')} {h.get('nama', h.get('alasan', ''))} cocok={h.get('cocok')}", flush=True)
		except urllib.error.HTTPError as e:
			print(f"HTTP {e.code} dari {e.url}: {e.read()[:300]!r}", flush=True)
			time.sleep(5)
		except (urllib.error.URLError, OSError, ValueError) as e:
			print(f"gagal: {type(e).__name__}: {e}", flush=True)
			time.sleep(5)
		time.sleep(a.selang)


if __name__ == "__main__":
	try:
		main()
	except KeyboardInterrupt:
		pass
