"""SPBE Gate data from PC SPBE, integrasi-lokasi plan Phase 4; contract
`docs/superpowers/specs/2026-11-14-kontrak-spbe-v1.md`. Phase 1 ships only the entry point, so the device host's method
table (`perangkat_gerbang.METODE`, nginx's `location =` list, `render.py periksa`) names a real function; it refuses
until Phase 4 fills it in. Reached only through `mesin.<domain>`: layer 0 (`perangkat_gerbang.saring`) refuses every
other door. Phase 4 keeps the device check first (`perangkat.jaga("SPBE")`, Task 2.3a)."""

import secrets

import frappe

BELUM = "Belum tersedia."


# untyped parameters, as mesin.kirim: Frappe's type check must never answer first
@frappe.whitelist(methods=["POST"])
def kirim(versi=None, kejadian=None, **kwargs):
	from bpt import perangkat

	# the batch lives on in the bound arguments only, and a stray error is a 417, never a 5xx with them in its frames
	perangkat._kosongkan_form()
	baris = {"id": secrets.token_hex(8), "ip": perangkat._info()["ip"]}
	return perangkat._tanpa_galat(baris, _kirim, versi, kejadian)


def _kirim(versi, kejadian):
	from bpt import perangkat

	perangkat.jaga("SPBE")
	frappe.throw(BELUM)
