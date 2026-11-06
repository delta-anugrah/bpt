#!/usr/bin/env python3
"""Edits bpt's part of the droplet's shared nginx file and proves nothing else in it changed.

On the droplet one file, /etc/nginx/sites-available/smagri.conf, holds every domain: another team's production apps
(sawit) and bpt's own demo-bpt.smagri.id blocks. P4 puts the replication gate (the mTLS server and its location
allow-list) in that file too. The rule is that sawit's bytes never change, so this script replaces only bpt's blocks:

- the first time, the certbot-shaped demo-bpt.smagri.id blocks are removed (exactly BLOCOS_BPT_ESPERADOS of them) and a
  region wrapped in MARCA_INI / MARCA_FIM is appended;
- later, only the text between the markers is replaced.

`sisa(text)` is the file without bpt's blocks and the region. `ganti` asserts `sisa(new) == sisa(old)` on every run, so
a bug here fails loudly instead of touching sawit. Any shape it does not recognise (a different block count, unbalanced
markers or braces) raises ValueError and nothing is written. Stdlib only, Python 3.9+ (the droplet's python3), run as
root by the installer: `nginx_bpt.py tulis --conf F --wilayah W`; `nginx_bpt.py periksa` is the self-test.
"""

from __future__ import annotations

import argparse
import contextlib
import io
import os
import re
import shutil
import sys
import tempfile
import time
from pathlib import Path

DOMAIN = "demo-bpt.smagri.id"
# certbot --nginx --redirect leaves two blocks with this exact server_name: the 443 one (the old block rewritten) and the
# port 80 redirect it adds. Retune this after the droplet's real file is read.
BLOCOS_BPT_ESPERADOS = 2
MARCA_INI = "# >>> bpt (dikelola deploy/droplet/nginx_bpt.py, jangan diedit manual)"
MARCA_FIM = "# <<< bpt"
CADANGAN_DIR = "/root"
CONTOH = Path(__file__).resolve().parent / "uji" / "smagri.contoh.conf"


_ESPACO = " \t\r\n"
_NOME_SERVER = re.compile(r"(?:^|[;{}])\s*server_name\s+([^;]*);")


def _fim_aspas(teks: str, ini: int) -> int:
	"""Index just after the quoted string that opens at `ini`."""
	aspas = teks[ini]
	j = ini + 1
	while j < len(teks):
		if teks[j] == "\\":
			j += 2
			continue
		if teks[j] == aspas:
			return j + 1
		j += 1
	raise ValueError("kutip tidak tertutup")


def _semua_blok(teks: str) -> list:
	"""Every top-level `server { ... }` block as (start, end, depth-1 text), in file order.

	Comments and quoted strings are skipped while counting braces (nginx starts both only at the start of a token).
	The depth-1 text is the block's own directives, without comments, with nested blocks cut to `{}`, so that
	`server_name` is read from the block itself and not from a comment or a location. Raises ValueError when the
	braces or a quote do not balance anywhere in the text: such a file is refused, never guessed at.
	"""
	blocos = []
	n = len(teks)
	i = 0
	nivel = 0
	ini_pernyataan = None
	cabecalho: list = []
	corpo: list = []
	eh_server = False
	ini_blok = 0
	while i < n:
		c = teks[i]
		inicio_token = i == 0 or teks[i - 1] in _ESPACO + ";{}"
		if c == "#" and inicio_token:
			j = teks.find("\n", i)
			i = n if j < 0 else j
			continue
		if c in "\"'" and inicio_token:
			j = _fim_aspas(teks, i)
			if nivel == 0:
				ini_pernyataan = i if ini_pernyataan is None else ini_pernyataan
				cabecalho.append(teks[i:j])
			elif nivel == 1:
				corpo.append(teks[i:j])
			i = j
			continue
		if c == "{":
			if nivel == 0:
				eh_server = "".join(cabecalho).split() == ["server"]
				ini_blok = ini_pernyataan if ini_pernyataan is not None else i
				corpo = []
			elif nivel == 1:
				corpo.append("{")
			nivel += 1
		elif c == "}":
			if nivel == 0:
				raise ValueError("kurung tutup tanpa pembuka")
			nivel -= 1
			if nivel == 0:
				if eh_server:
					blocos.append((ini_blok, i + 1, "".join(corpo)))
				cabecalho = []
				ini_pernyataan = None
				eh_server = False
			elif nivel == 1:
				corpo.append("}")
		elif nivel == 0:
			if c == ";":
				cabecalho = []
				ini_pernyataan = None
			else:
				if ini_pernyataan is None and c not in _ESPACO:
					ini_pernyataan = i
				cabecalho.append(c)
		elif nivel == 1:
			corpo.append(c)
		i += 1
	if nivel != 0:
		raise ValueError("kurung kurawal tidak seimbang")
	return blocos


def _nama_server_persis(corpo: str) -> bool:
	"""True when the block's own `server_name` is exactly DOMAIN (a longer name, like DOMAIN.example, is not)."""
	return any(m.group(1).split() == [DOMAIN] for m in _NOME_SERVER.finditer(corpo))


def _blok_bpt(teks: str) -> list:
	return [b for b in _semua_blok(teks) if _nama_server_persis(b[2])]


def _region(teks: str):
	"""(start, end) of the managed region, whole lines from the opening marker through the closing one, or None."""
	ini = []
	fim = []
	pos = 0
	for linha in teks.splitlines(keepends=True):
		if linha.strip() == MARCA_INI:
			ini.append(pos)
		elif linha.strip() == MARCA_FIM:
			fim.append(pos + len(linha))
		pos += len(linha)
	if not ini and not fim:
		return None
	if len(ini) != 1 or len(fim) != 1:
		raise ValueError("marker region tidak seimbang: harus satu pembuka dan satu penutup")
	if ini[0] >= fim[0]:
		raise ValueError("marker penutup region muncul sebelum pembuka")
	return ini[0], fim[0]


def _lebarkan(teks: str, ini: int, fim: int):
	"""Widen a block's span to whole lines (its indent, and the newline after the closing brace) when only blanks
	share those lines, so removing it leaves no stray whitespace behind."""
	k = ini
	while k > 0 and teks[k - 1] in " \t":
		k -= 1
	if k == 0 or teks[k - 1] == "\n":
		ini = k
	j = fim
	while j < len(teks) and teks[j] in " \t\r":
		j += 1
	if j == len(teks):
		fim = j
	elif teks[j] == "\n":
		fim = j + 1
	return ini, fim


def _hapus(teks: str, trechos: list) -> str:
	for ini, fim in sorted(trechos, reverse=True):
		teks = teks[:ini] + teks[fim:]
	return teks


def _akhiri_baris(teks: str) -> str:
	return teks if not teks or teks.endswith("\n") else teks + "\n"


def sisa(teks: str) -> str:
	"""The file without bpt's blocks and the managed region: what must never change.

	Only a missing newline at the very end of the file is normalised, so the region can start on its own line."""
	reg = _region(teks)
	if reg:
		teks = teks[: reg[0]] + teks[reg[1] :]
	trechos = [_lebarkan(teks, b[0], b[1]) for b in _blok_bpt(teks)]
	return _akhiri_baris(_hapus(teks, trechos))


def _bungkus(wilayah: str) -> str:
	if not wilayah.strip():
		raise ValueError("teks wilayah kosong")
	for linha in wilayah.splitlines():
		if linha.strip() in (MARCA_INI, MARCA_FIM):
			raise ValueError("teks wilayah tidak boleh memuat marker")
	_semua_blok(wilayah)
	return f"{MARCA_INI}\n{wilayah.rstrip(chr(10))}\n{MARCA_FIM}\n"


def ganti(teks: str, wilayah: str) -> str:
	"""bpt's blocks replaced by `wilayah` in the managed region at the end of the file.

	First run: the certbot-shaped demo-bpt blocks (exactly BLOCOS_BPT_ESPERADOS) are removed. Later runs: only the
	region is replaced, and any demo-bpt block outside it is refused. ValueError on any other shape, before anything is
	written; the result always has the same `sisa` as the input."""
	bungkus = _bungkus(wilayah)
	antes = sisa(teks)
	reg = _region(teks)
	if reg:
		base = teks[: reg[0]] + teks[reg[1] :]
		if _blok_bpt(base):
			raise ValueError(f"ada blok {DOMAIN} di luar region: bentuk file tidak dikenali")
		base = _akhiri_baris(base)
	else:
		blocos = _blok_bpt(teks)
		if len(blocos) != BLOCOS_BPT_ESPERADOS:
			raise ValueError(
				f"ditemukan {len(blocos)} blok server_name {DOMAIN}, diharapkan {BLOCOS_BPT_ESPERADOS}: bentuk file tidak dikenali"
			)
		base = _akhiri_baris(_hapus(teks, [_lebarkan(teks, b[0], b[1]) for b in blocos]))
	baru = base + bungkus
	_semua_blok(baru)
	if sisa(baru) != antes:
		raise ValueError("bagian di luar bpt berubah: dibatalkan")
	return baru


def tulis(conf: str, arsip_wilayah: str, cadangan_dir: str) -> str:
	"""Back up, then write the new file atomically; returns the backup path. ValueError writes nothing."""
	alvo = os.path.realpath(conf)
	if not os.path.isfile(alvo):
		raise FileNotFoundError(alvo)
	with open(alvo, "rb") as f:
		teks = f.read().decode("utf-8")
	with open(arsip_wilayah, "rb") as f:
		wilayah = f.read().decode("utf-8")
	baru = ganti(teks, wilayah)
	cadangan = os.path.join(cadangan_dir, "smagri.conf.bak-" + time.strftime("%Y%m%d-%H%M%S"))
	if os.path.exists(cadangan):
		raise FileExistsError(cadangan)
	shutil.copy2(alvo, cadangan)
	info = os.stat(alvo)
	fd, sementara = tempfile.mkstemp(dir=os.path.dirname(alvo), prefix=".smagri-", suffix=".tmp")
	try:
		with os.fdopen(fd, "wb") as f:
			f.write(baru.encode("utf-8"))
			f.flush()
			os.fsync(f.fileno())
		if os.geteuid() == 0:
			os.chown(sementara, info.st_uid, info.st_gid)
		# Mode only: copystat would also copy the old mtime onto changed content.
		shutil.copymode(alvo, sementara)
		os.replace(sementara, alvo)
	except BaseException:
		try:
			os.unlink(sementara)
		except OSError:
			pass
		raise
	return cadangan


def _periksa_contoh() -> str:
	return CONTOH.read_text(encoding="utf-8")


WILAYAH_A = (
	"server {\n"
	"\tlisten 8443 ssl;\n"
	"\tserver_name demo-bpt.smagri.id;\n"
	"\t# region A, with a brace { in a comment\n"
	'\tadd_header X-Contoh "kurung } dalam teks";\n'
	"}\n"
)
WILAYAH_B = "server {\n\tlisten 8443 ssl;\n\tserver_name demo-bpt.smagri.id;\n\t# region B\n\tlocation = /tarik { return 204; }\n}\n"


def _kasus_a_pertama() -> None:
	teks = _periksa_contoh()
	baru = ganti(teks, WILAYAH_A)
	assert baru.count(MARCA_INI) == 1 and baru.count(MARCA_FIM) == 1, "marker harus satu pasang"
	assert baru.endswith(MARCA_FIM + "\n"), "region harus di akhir file"
	assert "live/demo-bpt.smagri.id" not in baru, "blok sertifikat demo-bpt harus hilang"
	assert "if ($host = demo-bpt.smagri.id)" not in baru, "blok redirect demo-bpt harus hilang"
	assert "server_name demo-bpt.smagri.id.example;" in baru, "umpan harus tetap"
	assert "region A" in baru
	assert len(_blok_bpt(baru[: baru.index(MARCA_INI)])) == 0


def _kasus_b_kedua() -> None:
	baru = ganti(_periksa_contoh(), WILAYAH_A)
	kedua = ganti(baru, WILAYAH_B)
	assert "region B" in kedua and "region A" not in kedua, "region harus diganti"
	assert kedua.count(MARCA_INI) == 1 and kedua.count(MARCA_FIM) == 1
	assert ganti(baru, WILAYAH_A) == baru, "wilayah yang sama harus menghasilkan file yang sama"


def _kasus_c_sisa_sama() -> None:
	teks = _periksa_contoh()
	pertama = ganti(teks, WILAYAH_A)
	kedua = ganti(pertama, WILAYAH_B)
	assert sisa(teks) == sisa(pertama) == sisa(kedua), "sisa harus sama sebelum dan sesudah"
	for nama in ("app", "demo", "demo-autograde"):
		assert f"server_name {nama}.smagri.id;" in sisa(teks)
	for blok in _semua_blok(teks):
		if not _nama_server_persis(blok[2]):
			assert teks[blok[0] : blok[1]] in pertama, "blok sawit harus identik byte per byte"


def _kasus_d_blok_ketiga() -> None:
	teks = _periksa_contoh() + "\nserver {\n\tserver_name demo-bpt.smagri.id;\n\tlisten 81;\n}\n"
	_harus_tolak(lambda: ganti(teks, WILAYAH_A), "blok ketiga")
	nol = sisa(_periksa_contoh())
	_harus_tolak(lambda: ganti(nol, WILAYAH_A), "nol blok dan tanpa region")


def _kasus_e_marker_rusak() -> None:
	baru = ganti(_periksa_contoh(), WILAYAH_A)
	_harus_tolak(lambda: ganti(baru.replace(MARCA_FIM + "\n", ""), WILAYAH_B), "tanpa penutup")
	_harus_tolak(lambda: ganti(baru.replace(MARCA_INI + "\n", ""), WILAYAH_B), "tanpa pembuka")
	_harus_tolak(lambda: ganti(baru + MARCA_INI + "\n", WILAYAH_B), "pembuka dobel")
	terbalik = baru.replace(MARCA_INI, "@@").replace(MARCA_FIM, MARCA_INI).replace("@@", MARCA_FIM)
	_harus_tolak(lambda: ganti(terbalik, WILAYAH_B), "penutup sebelum pembuka")


def _kasus_f_baca_ulang() -> None:
	teks = _periksa_contoh()
	baru = ganti(teks, WILAYAH_A)
	assert sisa(baru) == sisa(teks), "hasil yang diparse ulang harus punya sisa yang sama"
	assert _semua_blok(sisa(baru)) == _semua_blok(sisa(teks))
	# A file whose last line has no newline is still handled, and the region starts on its own line.
	tanpa_baris = ganti(teks.rstrip("\n"), WILAYAH_A)
	assert sisa(tanpa_baris) == sisa(teks)


def _kasus_g_kurung_rusak() -> None:
	teks = _periksa_contoh()
	# A candidate block without its closing brace, a sawit block without one, and a stray closing brace.
	tanpa_tutup = teks.replace(
		"    return 404; # managed by Certbot\n}\n\n# Not ours", "    return 404;\n\n# Not ours", 1
	)
	assert tanpa_tutup != teks
	_harus_tolak(lambda: ganti(tanpa_tutup, WILAYAH_A), "blok bpt tanpa kurung tutup")
	_harus_tolak(
		lambda: ganti(teks.replace("server_name app.smagri.id;\n    client", "client", 1) + "}\n", WILAYAH_A),
		"kurung lebih",
	)
	_harus_tolak(lambda: ganti(teks + "server {\n\tlisten 1;\n", WILAYAH_A), "blok sawit tanpa kurung tutup")
	_harus_tolak(lambda: ganti(teks + 'add_header X "tanpa penutup;\n', WILAYAH_A), "kutip tidak tertutup")


def _kasus_h_wilayah_buruk() -> None:
	teks = _periksa_contoh()
	_harus_tolak(lambda: ganti(teks, ""), "wilayah kosong")
	_harus_tolak(lambda: ganti(teks, "server {\n\tlisten 1;\n"), "wilayah dengan kurung tidak seimbang")
	_harus_tolak(lambda: ganti(teks, WILAYAH_A + MARCA_FIM + "\n"), "wilayah memuat marker")


def _kasus_i_tulis() -> None:
	# main() prints the backup path and its refusals; keep the self-test's own output clean.
	with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
		_tulis_uji()


def _tulis_uji() -> None:
	with tempfile.TemporaryDirectory() as dir_uji:
		akar = Path(dir_uji)
		conf = akar / "smagri.conf"
		wilayah = akar / "wilayah.txt"
		cadangan = akar / "cadangan"
		cadangan.mkdir()
		asli = _periksa_contoh()
		conf.write_text(asli, encoding="utf-8")
		conf.chmod(0o640)
		wilayah.write_text(WILAYAH_A, encoding="utf-8")
		argumen = ["tulis", "--conf", str(conf), "--wilayah", str(wilayah), "--cadangan-dir", str(cadangan)]
		assert main(argumen) == 0, "tulis harus berhasil"
		salinan = list(cadangan.glob("smagri.conf.bak-*"))
		assert len(salinan) == 1 and salinan[0].read_text(encoding="utf-8") == asli, (
			"cadangan harus sama dengan asli"
		)
		assert conf.read_text(encoding="utf-8") == ganti(asli, WILAYAH_A)
		assert (conf.stat().st_mode & 0o777) == 0o640, "mode file harus tetap"
		assert [p.name for p in akar.iterdir() if p.name.startswith(".smagri-")] == [], (
			"file sementara harus hilang"
		)
		# A shape it does not recognise (markers unbalanced): refused, the file untouched, no new backup.
		rusak = conf.read_text(encoding="utf-8").replace(MARCA_FIM + "\n", "")
		conf.write_text(rusak, encoding="utf-8")
		wilayah.write_text(WILAYAH_B, encoding="utf-8")
		assert main(argumen) == 1, "tulis harus menolak marker rusak"
		assert conf.read_text(encoding="utf-8") == rusak, "file tidak boleh berubah saat ditolak"
		assert len(list(cadangan.glob("smagri.conf.bak-*"))) == 1, (
			"tidak boleh ada cadangan baru saat ditolak"
		)
		# A missing file is refused.
		hilang = ["tulis", "--conf", str(akar / "tidak-ada.conf"), "--wilayah", str(wilayah)]
		assert main([*hilang, "--cadangan-dir", str(cadangan)]) == 1


KASUS = (
	("a: run pertama membuang blok demo-bpt dan menambah region", _kasus_a_pertama),
	("b: run kedua hanya mengganti region", _kasus_b_kedua),
	("c: sisa sama sebelum dan sesudah", _kasus_c_sisa_sama),
	("d: blok demo-bpt ketiga atau nol ditolak", _kasus_d_blok_ketiga),
	("e: marker tidak seimbang ditolak", _kasus_e_marker_rusak),
	("f: hasil diparse ulang punya sisa sama", _kasus_f_baca_ulang),
	("g: kurung tidak seimbang ditolak", _kasus_g_kurung_rusak),
	("h: wilayah buruk ditolak", _kasus_h_wilayah_buruk),
	("i: tulis membuat cadangan, atomik, dan menolak tanpa menulis", _kasus_i_tulis),
)


def _harus_tolak(jalan, nama: str) -> None:
	try:
		jalan()
	except ValueError:
		return
	raise AssertionError(f"harus ValueError: {nama}")


def periksa() -> int:
	gagal = 0
	for nama, kasus in KASUS:
		try:
			kasus()
		except Exception as galat:
			gagal += 1
			print(f"periksa: gagal, kasus {nama}: {type(galat).__name__}: {galat}")
	if gagal:
		return 1
	print("periksa: lulus")
	return 0


def main(argv=None) -> int:
	pengurai = argparse.ArgumentParser(description=__doc__.split("\n")[0])
	sub = pengurai.add_subparsers(dest="perintah", required=True)
	sub.add_parser("periksa", help="self-test on the fixture")
	p_tulis = sub.add_parser("tulis", help="back up, then rewrite bpt's part of the file")
	p_tulis.add_argument("--conf", required=True)
	p_tulis.add_argument("--wilayah", required=True, help="file holding the region text")
	p_tulis.add_argument("--cadangan-dir", default=CADANGAN_DIR)
	args = pengurai.parse_args(argv)
	if args.perintah == "periksa":
		return periksa()
	try:
		cadangan = tulis(args.conf, args.wilayah, args.cadangan_dir)
	except ValueError as galat:
		print(f"Ditolak: {galat}. File tidak diubah dan tidak ada cadangan baru.", file=sys.stderr)
		return 1
	except OSError as galat:
		print(f"Gagal: {galat}.", file=sys.stderr)
		return 1
	print(cadangan)
	return 0


if __name__ == "__main__":
	sys.exit(main())
