"""Alokasi Tabung gained `otomasi` (Manual / Semi Otomatis / Otomatis Penuh), BPT Live's pin colour (Samuel 2026-11-13).
A site already seeded gets random levels once, as `seed_demo` now gives them; a site with no sample BPT gets none
(`alokasi.otomasi_contoh` checks). Alokasi Tabung is not replicated."""

from bpt import alokasi


def execute():
	alokasi.otomasi_contoh()
