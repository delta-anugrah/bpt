#!/usr/bin/env python3
"""Edits bpt's part of the droplet's shared nginx file and proves nothing else in it changed.

On the droplet one file, /etc/nginx/sites-available/smagri.conf, holds every domain: another team's production apps
(sawit) and bpt's own demo-bpt.smagri.id blocks. P4 puts the replication gate (the mTLS server and its location
allow-list) in that file too. The rule is that sawit's bytes never change, so this script replaces only bpt's blocks:

- the first time, the certbot-shaped demo-bpt.smagri.id blocks are removed (exactly BLOK_BPT_DIHARAPKAN of them) and a
  region wrapped in PENANDA_AWAL / PENANDA_AKHIR is appended;
- later, only the text between the markers is replaced.

A block is bpt's only when the names of all its server_name directives are exactly {DOMAIN}. A block that lists DOMAIN
together with any other name is refused, never removed: it would take someone else's hostname with it.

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
import shutil
import sys
import tempfile
import time
from pathlib import Path

DOMAIN = "demo-bpt.smagri.id"
# certbot --nginx --redirect leaves two blocks with this exact server_name: the 443 one (the old block rewritten) and the
# port 80 redirect it adds. Retune this after the droplet's real file is read.
BLOK_BPT_DIHARAPKAN = 2
PENANDA_AWAL = "# >>> bpt (dikelola deploy/droplet/nginx_bpt.py, jangan diedit manual)"
PENANDA_AKHIR = "# <<< bpt"
DIR_CADANGAN = "/root"
VARIABEL_GERBANG = "bpt_gerbang"  # the gate secret's nginx variable (deploy/nginx/bpt-replikasi.conf.in)
CONTOH = Path(__file__).resolve().parent / "uji" / "smagri.contoh.conf"

_SPASI = " \t\r\n"


def _akhir_kutip(teks: str, awal: int) -> int:
	"""Index just after the quoted string that opens at `awal`."""
	kutip = teks[awal]
	j = awal + 1
	while j < len(teks):
		if teks[j] == "\\":
			j += 2
			continue
		if teks[j] == kutip:
			return j + 1
		j += 1
	raise ValueError("kutip tidak tertutup")


def _selesaikan_kata(kata: list, pernyataan: list) -> None:
	if kata:
		pernyataan.append("".join(kata))
		kata.clear()


def _semua_blok(teks: str) -> list:
	"""Every top-level `server { ... }` block as (start, end, names), in file order.

	Comments and quoted strings are skipped while counting braces (nginx starts both only at the start of a token).
	`names` is every name of every `server_name` directive at the block's own depth, read statement by statement
	(a quoted string is one token, so text inside it can never form a directive; comments and nested blocks such
	as a location are not read). Raises ValueError when the braces or a quote do not balance anywhere in the text:
	such a file is refused, never guessed at.
	"""
	daftar_blok = []
	n = len(teks)
	i = 0
	kedalaman = 0
	awal_pernyataan = None
	kepala: list = []
	blok_server = False
	awal_blok = 0
	nama: list = []
	kata: list = []
	pernyataan: list = []
	while i < n:
		kar = teks[i]
		awal_kata = i == 0 or teks[i - 1] in _SPASI + ";{}"
		if kar == "#" and awal_kata:
			j = teks.find("\n", i)
			i = n if j < 0 else j
			continue
		if kar in "\"'" and awal_kata:
			j = _akhir_kutip(teks, i)
			if kedalaman == 0:
				awal_pernyataan = i if awal_pernyataan is None else awal_pernyataan
				kepala.append(teks[i:j])
			elif kedalaman == 1:
				pernyataan.append(teks[i + 1 : j - 1])
			i = j
			continue
		if kar == "{":
			if kedalaman == 0:
				blok_server = "".join(kepala).split() == ["server"]
				awal_blok = awal_pernyataan if awal_pernyataan is not None else i
				nama = []
				kata.clear()
				pernyataan.clear()
			elif kedalaman == 1:
				kata.clear()
				pernyataan.clear()
			kedalaman += 1
		elif kar == "}":
			if kedalaman == 0:
				raise ValueError("kurung tutup tanpa pembuka")
			kedalaman -= 1
			if kedalaman == 0:
				if blok_server:
					daftar_blok.append((awal_blok, i + 1, nama))
				kepala = []
				awal_pernyataan = None
				blok_server = False
			elif kedalaman == 1:
				kata.clear()
				pernyataan.clear()
		elif kedalaman == 0:
			if kar == ";":
				kepala = []
				awal_pernyataan = None
			else:
				if awal_pernyataan is None and kar not in _SPASI:
					awal_pernyataan = i
				kepala.append(kar)
		elif kedalaman == 1:
			if kar == ";":
				_selesaikan_kata(kata, pernyataan)
				if pernyataan and pernyataan[0] == "server_name":
					nama.extend(pernyataan[1:])
				pernyataan.clear()
			elif kar in _SPASI:
				_selesaikan_kata(kata, pernyataan)
			else:
				kata.append(kar)
		i += 1
	if kedalaman != 0:
		raise ValueError("kurung kurawal tidak seimbang")
	return daftar_blok


def _milik_bpt(nama: list) -> bool:
	"""True when the block's server_name names are exactly {DOMAIN} (DOMAIN.example is a different name).

	DOMAIN together with any other name, in one directive or several, in any order, raises ValueError: removing
	that block would delete the other hostname too."""
	himpunan = {satu.lower() for satu in nama}
	if DOMAIN not in himpunan:
		return False
	if himpunan != {DOMAIN}:
		lain = ", ".join(sorted(himpunan - {DOMAIN}))
		raise ValueError(
			f"ada blok yang memuat {DOMAIN} bersama nama lain ({lain}): bentuk file tidak dikenali"
		)
	return True


def _blok_bpt(teks: str) -> list:
	return [blok for blok in _semua_blok(teks) if _milik_bpt(blok[2])]


def _rentang_terkelola(teks: str):
	"""(start, end) of the managed region, whole lines from the opening marker through the closing one, or None."""
	daftar_awal = []
	daftar_akhir = []
	posisi = 0
	for baris in teks.splitlines(keepends=True):
		if baris.strip() == PENANDA_AWAL:
			daftar_awal.append(posisi)
		elif baris.strip() == PENANDA_AKHIR:
			daftar_akhir.append(posisi + len(baris))
		posisi += len(baris)
	if not daftar_awal and not daftar_akhir:
		return None
	if len(daftar_awal) != 1 or len(daftar_akhir) != 1:
		raise ValueError("penanda wilayah tidak seimbang: harus satu pembuka dan satu penutup")
	if daftar_awal[0] >= daftar_akhir[0]:
		raise ValueError("penanda penutup wilayah muncul sebelum pembuka")
	return daftar_awal[0], daftar_akhir[0]


def _lebarkan(teks: str, awal: int, akhir: int):
	"""Widen a block's span to whole lines (its indent, and the newline after the closing brace) when only blanks
	share those lines, so removing it leaves no stray whitespace behind."""
	k = awal
	while k > 0 and teks[k - 1] in " \t":
		k -= 1
	if k == 0 or teks[k - 1] == "\n":
		awal = k
	j = akhir
	while j < len(teks) and teks[j] in " \t\r":
		j += 1
	if j == len(teks):
		akhir = j
	elif teks[j] == "\n":
		akhir = j + 1
	return awal, akhir


def _hapus(teks: str, potongan: list) -> str:
	for awal, akhir in sorted(potongan, reverse=True):
		teks = teks[:awal] + teks[akhir:]
	return teks


def _akhiri_baris(teks: str) -> str:
	return teks if not teks or teks.endswith("\n") else teks + "\n"


def sisa(teks: str) -> str:
	"""The file without bpt's blocks and the managed region: what must never change.

	Only a missing newline at the very end of the file is normalised, so the region can start on its own line.
	nginx variables are global to `http {}`: a `bpt_gerbang` (the gate secret's variable) anywhere outside bpt's part,
	a `map` or a `set` of it in another block, could change what the gate sends upstream, so it raises ValueError."""
	rentang = _rentang_terkelola(teks)
	if rentang:
		teks = teks[: rentang[0]] + teks[rentang[1] :]
	potongan = [_lebarkan(teks, blok[0], blok[1]) for blok in _blok_bpt(teks)]
	hasil = _akhiri_baris(_hapus(teks, potongan))
	if VARIABEL_GERBANG in hasil:
		raise ValueError(
			f"{VARIABEL_GERBANG} disebut di luar bagian bpt (variabel nginx berlaku global): bentuk file tidak dikenali"
		)
	return hasil


def _bungkus(wilayah: str) -> str:
	if not wilayah.strip():
		raise ValueError("teks wilayah kosong")
	for baris in wilayah.splitlines():
		if baris.strip() in (PENANDA_AWAL, PENANDA_AKHIR):
			raise ValueError("teks wilayah tidak boleh memuat penanda")
	_semua_blok(wilayah)
	return f"{PENANDA_AWAL}\n{wilayah.rstrip(chr(10))}\n{PENANDA_AKHIR}\n"


def ganti(teks: str, wilayah: str) -> str:
	"""bpt's blocks replaced by `wilayah` in the managed region at the end of the file.

	First run: the certbot-shaped demo-bpt blocks (exactly BLOK_BPT_DIHARAPKAN) are removed. Later runs: only the
	region is replaced, and any demo-bpt block outside it is refused. ValueError on any other shape, before anything is
	written; the result always has the same `sisa` as the input."""
	bungkus = _bungkus(wilayah)
	sebelum = sisa(teks)
	rentang = _rentang_terkelola(teks)
	if rentang:
		dasar = teks[: rentang[0]] + teks[rentang[1] :]
		if _blok_bpt(dasar):
			raise ValueError(f"ada blok {DOMAIN} di luar wilayah terkelola: bentuk file tidak dikenali")
		dasar = _akhiri_baris(dasar)
	else:
		daftar_blok = _blok_bpt(teks)
		if len(daftar_blok) != BLOK_BPT_DIHARAPKAN:
			raise ValueError(
				f"ditemukan {len(daftar_blok)} blok server_name {DOMAIN}, diharapkan {BLOK_BPT_DIHARAPKAN}: "
				"bentuk file tidak dikenali"
			)
		dasar = _akhiri_baris(_hapus(teks, [_lebarkan(teks, blok[0], blok[1]) for blok in daftar_blok]))
	baru = dasar + bungkus
	_semua_blok(baru)
	if sisa(baru) != sebelum:
		raise ValueError("bagian di luar bpt berubah: dibatalkan")
	return baru


def tulis(conf: str, berkas_wilayah: str, dir_cadangan: str) -> str:
	"""Back up, then write the new file atomically; returns the backup path. ValueError writes nothing."""
	target = os.path.realpath(conf)
	if not os.path.isfile(target):
		raise FileNotFoundError(target)
	with open(target, "rb") as f:
		teks = f.read().decode("utf-8")
	with open(berkas_wilayah, "rb") as f:
		wilayah = f.read().decode("utf-8")
	baru = ganti(teks, wilayah)
	cadangan = os.path.join(dir_cadangan, "smagri.conf.bak-" + time.strftime("%Y%m%d-%H%M%S"))
	if os.path.exists(cadangan):
		raise FileExistsError(cadangan)
	shutil.copy2(target, cadangan)
	stat_asli = os.stat(target)
	fd, sementara = tempfile.mkstemp(dir=os.path.dirname(target), prefix=".smagri-", suffix=".tmp")
	try:
		with os.fdopen(fd, "wb") as f:
			f.write(baru.encode("utf-8"))
			f.flush()
			os.fsync(f.fileno())
		if os.geteuid() == 0:
			os.chown(sementara, stat_asli.st_uid, stat_asli.st_gid)
		# Mode only: copystat would also copy the old mtime onto changed content.
		shutil.copymode(target, sementara)
		os.replace(sementara, target)
	except BaseException:
		try:
			os.unlink(sementara)
		except OSError:
			pass
		raise
	return cadangan


def _contoh() -> str:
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
# The first demo-bpt block of the fixture: the line to add another server_name next to.
NAMA_BPT_443 = "    server_name demo-bpt.smagri.id;\n    client_max_body_size 50m;\n"


def _kasus_a_pertama() -> None:
	teks = _contoh()
	baru = ganti(teks, WILAYAH_A)
	assert baru.count(PENANDA_AWAL) == 1 and baru.count(PENANDA_AKHIR) == 1, "penanda harus satu pasang"
	assert baru.endswith(PENANDA_AKHIR + "\n"), "wilayah harus di akhir file"
	assert "live/demo-bpt.smagri.id" not in baru, "blok sertifikat demo-bpt harus hilang"
	assert "if ($host = demo-bpt.smagri.id)" not in baru, "blok redirect demo-bpt harus hilang"
	assert "server_name demo-bpt.smagri.id.example;" in baru, "umpan harus tetap"
	assert "region A" in baru
	assert len(_blok_bpt(baru[: baru.index(PENANDA_AWAL)])) == 0


def _kasus_b_kedua() -> None:
	baru = ganti(_contoh(), WILAYAH_A)
	kedua = ganti(baru, WILAYAH_B)
	assert "region B" in kedua and "region A" not in kedua, "wilayah harus diganti"
	assert kedua.count(PENANDA_AWAL) == 1 and kedua.count(PENANDA_AKHIR) == 1
	assert ganti(baru, WILAYAH_A) == baru, "wilayah yang sama harus menghasilkan file yang sama"


def _kasus_c_sisa_sama() -> None:
	teks = _contoh()
	pertama = ganti(teks, WILAYAH_A)
	kedua = ganti(pertama, WILAYAH_B)
	assert sisa(teks) == sisa(pertama) == sisa(kedua), "sisa harus sama sebelum dan sesudah"
	for nama in ("app", "demo", "demo-autograde"):
		assert f"server_name {nama}.smagri.id;" in sisa(teks)
	for blok in _semua_blok(teks):
		if not _milik_bpt(blok[2]):
			assert teks[blok[0] : blok[1]] in pertama, "blok sawit harus identik byte per byte"


def _kasus_d_blok_ketiga() -> None:
	teks = _contoh() + "\nserver {\n\tserver_name demo-bpt.smagri.id;\n\tlisten 81;\n}\n"
	_harus_tolak(lambda: ganti(teks, WILAYAH_A), "blok ketiga")
	nol = sisa(_contoh())
	_harus_tolak(lambda: ganti(nol, WILAYAH_A), "nol blok dan tanpa wilayah")


def _kasus_e_penanda_rusak() -> None:
	baru = ganti(_contoh(), WILAYAH_A)
	_harus_tolak(lambda: ganti(baru.replace(PENANDA_AKHIR + "\n", ""), WILAYAH_B), "tanpa penutup")
	_harus_tolak(lambda: ganti(baru.replace(PENANDA_AWAL + "\n", ""), WILAYAH_B), "tanpa pembuka")
	_harus_tolak(lambda: ganti(baru + PENANDA_AWAL + "\n", WILAYAH_B), "pembuka dobel")
	terbalik = (
		baru.replace(PENANDA_AWAL, "@@").replace(PENANDA_AKHIR, PENANDA_AWAL).replace("@@", PENANDA_AKHIR)
	)
	_harus_tolak(lambda: ganti(terbalik, WILAYAH_B), "penutup sebelum pembuka")


def _kasus_f_baca_ulang() -> None:
	teks = _contoh()
	baru = ganti(teks, WILAYAH_A)
	assert sisa(baru) == sisa(teks), "hasil yang diparse ulang harus punya sisa yang sama"
	assert _semua_blok(sisa(baru)) == _semua_blok(sisa(teks))
	# A file whose last line has no newline is still handled, and the region starts on its own line.
	tanpa_baris = ganti(teks.rstrip("\n"), WILAYAH_A)
	assert sisa(tanpa_baris) == sisa(teks)


def _kasus_g_kurung_rusak() -> None:
	teks = _contoh()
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
	teks = _contoh()
	_harus_tolak(lambda: ganti(teks, ""), "wilayah kosong")
	_harus_tolak(lambda: ganti(teks, "server {\n\tlisten 1;\n"), "wilayah dengan kurung tidak seimbang")
	_harus_tolak(lambda: ganti(teks, WILAYAH_A + PENANDA_AKHIR + "\n"), "wilayah memuat penanda")


def _kasus_j_nama_campuran() -> None:
	"""A block that lists DOMAIN together with another hostname must be refused, never removed with it."""
	teks = _contoh()
	assert NAMA_BPT_443 in teks
	setelah = NAMA_BPT_443.replace(
		"demo-bpt.smagri.id;\n", "demo-bpt.smagri.id;\n    server_name app2.smagri.id;\n", 1
	)
	sebelum = "    server_name app2.smagri.id;\n" + NAMA_BPT_443
	satu_arah = NAMA_BPT_443.replace("demo-bpt.smagri.id;", "demo-bpt.smagri.id app2.smagri.id;", 1)
	arah_lain = NAMA_BPT_443.replace("demo-bpt.smagri.id;", "app2.smagri.id demo-bpt.smagri.id;", 1)
	for nama, ganti_baris in (
		("direktif kedua sesudah", setelah),
		("direktif kedua sebelum", sebelum),
		("satu direktif, nama lain sesudah", satu_arah),
		("satu direktif, nama lain sebelum", arah_lain),
	):
		campuran = teks.replace(NAMA_BPT_443, ganti_baris, 1)
		assert campuran != teks, nama
		_harus_tolak(lambda campuran=campuran: ganti(campuran, WILAYAH_A), nama)
		_harus_tolak(lambda campuran=campuran: sisa(campuran), "sisa: " + nama)
	# The same shape outside the region on a later run is refused too.
	baru = ganti(teks, WILAYAH_A)
	asing = "server {\n\tserver_name demo-bpt.smagri.id app2.smagri.id;\n\tlisten 82;\n}\n"
	_harus_tolak(
		lambda: ganti(baru.replace(PENANDA_AWAL, asing + PENANDA_AWAL, 1), WILAYAH_B), "di luar wilayah"
	)
	# Text inside a quoted string, or a comment, is never a directive: this sawit block is not bpt's.
	kutipan = (
		"server {\n\tserver_name tamu.smagri.id;\n"
		'\tadd_header X-Uji "a; server_name demo-bpt.smagri.id;";\n'
		"\t# server_name demo-bpt.smagri.id;\n}\n"
	)
	dengan_kutipan = teks + kutipan
	assert len(_blok_bpt(dengan_kutipan)) == BLOK_BPT_DIHARAPKAN
	hasil = ganti(dengan_kutipan, WILAYAH_A)
	assert kutipan in hasil, "blok dengan kutipan harus tetap utuh"
	assert sisa(hasil) == sisa(dengan_kutipan)
	# A quoted hostname is still a hostname: bpt's own name quoted counts, a quoted other name mixes.
	_harus_tolak(
		lambda: ganti(
			teks.replace(
				NAMA_BPT_443, NAMA_BPT_443.replace("smagri.id;", 'smagri.id "app2.smagri.id";', 1), 1
			),
			WILAYAH_A,
		),
		"nama lain dalam kutip",
	)


def _kasus_k_variabel_gerbang() -> None:
	"""`bpt_gerbang` outside bpt's part (a sawit `map` or `set` of it) is refused: nginx variables are global."""
	teks = _contoh()
	baru = ganti(teks, WILAYAH_A + 'map $host $bpt_gerbang {\n\tdefault "x";\n}\n')
	assert ganti(baru, WILAYAH_B), "bpt_gerbang inside the region is bpt's own"
	asing = "server {\n\tserver_name tamu.smagri.id;\n\tset $bpt_gerbang palsu;\n}\n"
	_harus_tolak(lambda: ganti(teks + asing, WILAYAH_A), "set $bpt_gerbang di blok sawit, run pertama")
	_harus_tolak(
		lambda: ganti(baru.replace(PENANDA_AWAL, asing + PENANDA_AWAL, 1), WILAYAH_B), "run berikutnya"
	)
	_harus_tolak(lambda: sisa("map $uri $bpt_gerbang { default 1; }\n" + teks), "map di tingkat http")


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
		asli = _contoh()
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
		rusak = conf.read_text(encoding="utf-8").replace(PENANDA_AKHIR + "\n", "")
		conf.write_text(rusak, encoding="utf-8")
		wilayah.write_text(WILAYAH_B, encoding="utf-8")
		assert main(argumen) == 1, "tulis harus menolak penanda rusak"
		assert conf.read_text(encoding="utf-8") == rusak, "file tidak boleh berubah saat ditolak"
		assert len(list(cadangan.glob("smagri.conf.bak-*"))) == 1, (
			"tidak boleh ada cadangan baru saat ditolak"
		)
		# A missing file is refused.
		hilang = ["tulis", "--conf", str(akar / "tidak-ada.conf"), "--wilayah", str(wilayah)]
		assert main([*hilang, "--cadangan-dir", str(cadangan)]) == 1


KASUS = (
	("a: run pertama membuang blok demo-bpt dan menambah wilayah", _kasus_a_pertama),
	("b: run kedua hanya mengganti wilayah", _kasus_b_kedua),
	("c: sisa sama sebelum dan sesudah", _kasus_c_sisa_sama),
	("d: blok demo-bpt ketiga atau nol ditolak", _kasus_d_blok_ketiga),
	("e: penanda tidak seimbang ditolak", _kasus_e_penanda_rusak),
	("f: hasil diparse ulang punya sisa sama", _kasus_f_baca_ulang),
	("g: kurung tidak seimbang ditolak", _kasus_g_kurung_rusak),
	("h: wilayah buruk ditolak", _kasus_h_wilayah_buruk),
	("i: tulis membuat cadangan, atomik, dan menolak tanpa menulis", _kasus_i_tulis),
	("j: nama campuran ditolak, kutipan dan komentar bukan direktif", _kasus_j_nama_campuran),
	("k: bpt_gerbang di luar bagian bpt ditolak", _kasus_k_variabel_gerbang),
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
		except Exception as kesalahan:
			gagal += 1
			print(f"periksa: gagal, kasus {nama}: {type(kesalahan).__name__}: {kesalahan}")
	if gagal:
		return 1
	print("periksa: lulus")
	return 0


def main(argumen=None) -> int:
	pengurai = argparse.ArgumentParser(description=__doc__.split("\n")[0])
	sub_perintah = pengurai.add_subparsers(dest="perintah", required=True)
	sub_perintah.add_parser("periksa", help="self-test on the fixture")
	p_tulis = sub_perintah.add_parser("tulis", help="back up, then rewrite bpt's part of the file")
	p_tulis.add_argument("--conf", required=True)
	p_tulis.add_argument("--wilayah", required=True, help="file holding the region text")
	p_tulis.add_argument("--cadangan-dir", default=DIR_CADANGAN)
	arg = pengurai.parse_args(argumen)
	if arg.perintah == "periksa":
		return periksa()
	try:
		cadangan = tulis(arg.conf, arg.wilayah, arg.cadangan_dir)
	except ValueError as kesalahan:
		print(f"Ditolak: {kesalahan}. File tidak diubah dan tidak ada cadangan baru.", file=sys.stderr)
		return 1
	except OSError as kesalahan:
		print(f"Gagal: {kesalahan}.", file=sys.stderr)
		return 1
	print(cadangan)
	return 0


if __name__ == "__main__":
	sys.exit(main())
