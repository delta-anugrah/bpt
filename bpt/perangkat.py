"""Device activation, heartbeat and certificate renewal for the site PCs (PC Mesin, PC SPBE), integrasi-lokasi plan
Phase 2. Phase 1 ships only the entry points, so the device host's method table (`perangkat_gerbang.METODE`, nginx's
`location =` list, `render.py periksa`) names real functions; each refuses until Phase 2 fills it in. Reached only
through `mesin.<domain>`: layer 0 (`perangkat_gerbang.saring`) refuses every other door."""

import frappe

BELUM = "Belum tersedia."


@frappe.whitelist(allow_guest=True, methods=["POST"])
def aktivasi(kode=None, csr=None, versi_agen=None, **kwargs):
	frappe.throw(BELUM)


@frappe.whitelist(methods=["POST"])
def lapor(antrian=None, tertua=None, versi_agen=None, **kwargs):
	frappe.throw(BELUM)


@frappe.whitelist(methods=["POST"])
def perpanjang(csr=None, **kwargs):
	frappe.throw(BELUM)
