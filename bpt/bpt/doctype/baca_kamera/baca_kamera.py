# Copyright (c) 2026, Jesse Samuel and contributors

import frappe
from frappe.model.document import Document


def _tolak():
	if frappe.flags.bpt_baca_kamera:
		return
	frappe.throw("Baca Kamera hanya diubah oleh sistem.", frappe.PermissionError)


class BacaKamera(Document):
	# rows change only through bpt.baca_manual, which sets the flag: a Desk or API save would rewrite a cylinder's
	# identity past its checks (the Perangkat Lokasi pattern)
	def validate(self):
		_tolak()

	def on_trash(self):
		_tolak()
