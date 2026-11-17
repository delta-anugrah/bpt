"""Replication: one image, three roles (standalone, source, copy), picked by the site config key `bpt_mode`.

This module only holds the switch. A site with no `bpt_mode` is standalone and behaves as before; any value
that is not in `MODE` fails closed (migrate refuses it; the copy's fences ask `salinan_atau_asing()`, so an unknown
value counts as the copy, while the source's endpoints compare against the exact mode `sumber`).
"""

import json
import logging
import secrets
from contextlib import contextmanager
from typing import NoReturn

import frappe

MODE = ("tunggal", "sumber", "salinan")
PERAN = "Replikasi BPT"  # the replication client's only role (Website User, no Desk, no DocType permission)

_UJI: dict = {}  # test overrides, set only by `konfig_uji` inside a `_check`


def konfig(kunci: str, bawaan=None):
	"""A site config value; a test override wins (an override of None counts as not set)."""
	if kunci in _UJI:
		nilai = _UJI[kunci]
		return bawaan if nilai is None else nilai
	return frappe.conf.get(kunci, bawaan)


def mode() -> str:
	"""The site's mode; unset means standalone. An unknown value is returned as is."""
	return konfig("bpt_mode") or "tunggal"


def salinan_atau_asing() -> bool:
	"""True on a copy and on any unknown mode: every copy fence (write lock, read-only Desk, the Asisten off, the
	temporary-password gate, no token sign-in) asks this, so a typo like "Salinan" or "salinan " in site_config.json
	on a copy that has not run migrate yet keeps the fences up. Standalone (unset or empty) and the source answer
	False. The source's own endpoints stay on `mode() == "sumber"` exactly: a typo turns them off."""
	return mode() not in ("tunggal", "sumber")


def wajib_2fa() -> bool:
	"""True wherever every Desk sign-in needs the OTP: the cloud (sumber), the copy (salinan) and any unknown
	mode (fail closed). Only standalone (unset or empty) answers False, so the demo keeps its password
	sign-in. Unlike `salinan_atau_asing()`, the source answers True here: the cloud is as strict about sign-in
	as the copy (spec §7.2 A, Abel 2026-10-29), while its writes, tokens and screens stay the cloud's own."""
	return mode() != "tunggal"


def pastikan_mode() -> None:
	"""Refuse an unknown `bpt_mode` (a typo must not become a standalone site)."""
	if mode() not in MODE:
		frappe.throw(
			f"bpt_mode {mode()!r} tidak dikenal. Pakai salah satu dari {', '.join(MODE)} di site_config.json.",
			frappe.ValidationError,
		)


def pengguna_replikasi(user: str) -> bool:
	"""True for a replication client. Administrator has every role, so it is never one (its own token path stays)."""
	if not user or user in ("Administrator", "Guest"):
		return False
	return PERAN in frappe.get_roles(user)


def audit(**isi) -> None:
	"""One JSON line per replication call or refusal in sites/<site>/logs/bpt.replikasi.log. Callers pass counts,
	names, ids, fingerprints and IPs only: never a record, a secret or a PEM."""
	# Frappe's default (100 KB x 20) keeps only hours of calls; 10 MB x 10 keeps weeks
	log = frappe.logger("bpt.replikasi", max_size=10_000_000, file_count=10)
	log.setLevel(logging.INFO)  # Frappe's default is ERROR outside the dev server
	log.info(json.dumps(isi, separators=(",", ":"), default=str))


TAHAN_TTL = 600  # seconds the held-back count of a reason lives after its last hold (a check shortens it)
JENDELA_TOLAK = 60  # seconds: at most one throttled audit line per user and kind in this window
PANJANG_JALUR = 200  # a path in an audit line is cut to this many characters


def jalur() -> str:
	"""This request's path for an audit line, cut short: a caller picks the path, and a long one bloats the log."""
	return (frappe.request.path or "")[:PANJANG_JALUR]


def kunci_tolak(jenis: str, user: str) -> str:
	return frappe.cache.make_key(f"bpt_replikasi_tolak:{jenis}:{user}")


def audit_terbatas(jenis: str, user: str, /, **isi) -> bool:
	"""`audit`, but at most one line per `user` and `jenis` per JENDELA_TOLAK; True when it wrote. For refusals
	any logged-in user can trigger in a loop: one line each would flush the rotated audit log before any rate
	limit. Count first, then give the window (INCRBY creates a missing key without a TTL): whoever sees 1, or a
	key with no TTL (-1), sets it, so a key never lives without one. What the window held back is counted and
	carried into the next line of the same kind as `ditahan` (calls never logged)."""
	kunci = kunci_tolak(jenis, user)
	tahan = kunci_tolak(jenis + ":ditahan", user)
	n = frappe.cache.incrby(kunci, 1)
	if n == 1 or frappe.cache.ttl(kunci) == -1:
		frappe.cache.expire(kunci, JENDELA_TOLAK)
	if n > 1:
		frappe.cache.incrby(tahan, 1)
		frappe.cache.expire(tahan, TAHAN_TTL)  # renewed on every hold: a held count is never lost
		return False
	lalu = int(frappe.cache.get(tahan) or 0)
	if lalu:
		frappe.cache.delete(tahan)
		isi["ditahan"] = lalu
	audit(**isi)
	return True


def tolak(alasan: str, **info) -> NoReturn:
	"""Refuse a replication request with one generic text for every reason; the reason goes to the audit log only,
	under the id the caller sees."""
	id = secrets.token_hex(8)
	audit(hasil=f"tolak:{alasan}", id=id, **info)
	frappe.throw(f"Ditolak. ID {id}", frappe.PermissionError)


def tolak_terbatas(alasan: str, galat=frappe.PermissionError, **info) -> NoReturn:
	"""`tolak`, but the audit line is throttled per user and full reason (`audit_terbatas`, with the held-back count
	in the next line): whoever holds a valid key can loop a refused call, and an unthrottled line each flushes the
	rotated log, while a different reason of the same caller (a wrong address behind a decoy) still gets its line.
	The caller gets the same answer with its own id."""
	id = secrets.token_hex(8)
	audit_terbatas(f"tolak:{alasan}", str(info.get("user") or ""), hasil=f"tolak:{alasan}", id=id, **info)
	frappe.throw(f"Ditolak. ID {id}", galat)


def reset_tolak() -> None:
	"""For `_check`s only: forget every throttle window, so the next refusal writes its line."""
	frappe.cache.delete_keys("bpt_replikasi_tolak:*")


@contextmanager
def konfig_uji(**nilai):
	"""Override config keys inside a `_check`; may be nested, restores the previous overrides on exit."""
	lama = dict(_UJI)
	_UJI.update(nilai)
	try:
		yield
	finally:
		_UJI.clear()
		_UJI.update(lama)


def _check():
	"""Self-check, no writes: `bench --site bpt.localhost execute bpt.replikasi._check`."""
	from bpt import blokir

	assert mode() in MODE, f"bpt_mode {mode()!r} is not one of {MODE}: fix site_config.json"
	with konfig_uji(bpt_mode=None):
		assert mode() == "tunggal"
		with konfig_uji(bpt_mode="sumber"):
			assert mode() == "sumber"
		assert mode() == "tunggal"  # a nested value comes back
	with konfig_uji(bpt_mode="sumbr"):
		assert not blokir.buka()  # a typo fails closed
		try:
			pastikan_mode()
			raise AssertionError("an unknown bpt_mode passed pastikan_mode")
		except frappe.ValidationError:
			frappe.clear_messages()
	# the copy fences fail closed on a typo; standalone (unset or empty) and the source keep them down
	for m in ("salinan", "Salinan", "salinan ", "sumbr", "Tunggal"):
		with konfig_uji(bpt_mode=m):
			assert salinan_atau_asing(), f"mode {m!r} dropped the copy fences"
	for m in (None, "", "tunggal", "sumber"):
		with konfig_uji(bpt_mode=m):
			assert not salinan_atau_asing(), f"mode {m!r} raised the copy fences"
	# the OTP sign-in: every mode but standalone, a typo included (fail closed)
	for m in (None, "", "tunggal"):
		with konfig_uji(bpt_mode=m):
			assert not wajib_2fa(), f"mode {m!r} requires the OTP: standalone must keep its password sign-in"
	for m in ("sumber", "salinan", "Salinan", "sumbr"):
		with konfig_uji(bpt_mode=m):
			assert wajib_2fa(), f"mode {m!r} lets a Desk user sign in without the OTP"
	with konfig_uji(bpt_buka_semua=1, bpt_mode=None):
		assert blokir.buka()
		for m in ("sumber", "salinan"):
			with konfig_uji(bpt_mode=m):
				assert not blokir.buka(), f"bpt_buka_semua lifted the blocks in mode {m}"
	return "ok"
