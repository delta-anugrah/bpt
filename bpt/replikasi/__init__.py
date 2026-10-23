"""Replication: one image, three roles (standalone, source, copy), picked by the site config key `bpt_mode`.

This module only holds the switch. A site with no `bpt_mode` is standalone and behaves as before; any value
that is not in `MODE` fails closed (migrate refuses it, and every check compares against an exact mode).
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


def tolak(alasan: str, **info) -> NoReturn:
	"""Refuse a replication request with one generic text for every reason; the reason goes to the audit log only,
	under the id the caller sees."""
	id = secrets.token_hex(8)
	audit(hasil=f"tolak:{alasan}", id=id, **info)
	frappe.throw(f"Ditolak. ID {id}", frappe.PermissionError)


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
	with konfig_uji(bpt_buka_semua=1, bpt_mode=None):
		assert blokir.buka()
		for m in ("sumber", "salinan"):
			with konfig_uji(bpt_mode=m):
				assert not blokir.buka(), f"bpt_buka_semua lifted the blocks in mode {m}"
	return "ok"
