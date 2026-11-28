"""Perangkat Lokasi.jenis "Mesin" -> "BPT" (2026-11-17), after the model sync gave the field its new options.
Perangkat Lokasi is not replicated (`skema` lists neither the DocType nor a field), so a direct SQL write needs no
change log (`log.TULIS_TERCATAT`)."""

import frappe


def execute():
	frappe.db.sql("update `tabPerangkat Lokasi` set jenis = 'BPT' where jenis = 'Mesin'")
