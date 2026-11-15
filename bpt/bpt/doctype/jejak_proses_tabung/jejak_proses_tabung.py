# Copyright (c) 2026, Jesse Samuel and contributors

from frappe.model.document import Document


class JejakProsesTabung(Document):
	def load_from_db(self):
		from bpt import utils

		super().load_from_db()
		utils.muat_induk(self)  # judged by its retest's BPT, not the DocType alone
