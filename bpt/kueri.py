"""Frappe's query engine lets an alias reach a hidden column, closed from bpt (Frappe itself is never edited here).

`Engine._validate_and_parse_field_for_clause` takes a `group_by`/`order_by` name that equals a select alias as it is,
without the field's permission check, and MariaDB reads that bare name as the table's own column first. So
`fields=["spbe as plate_reader", {"COUNT": "name", "as": "n"}], group_by="plate_reader"` told Pertamina and a MOR which
gate events Claude had read (leak hunt 2027-01-03); the same for every field above permlevel 0, such as `photo_note`.

`pasang` (once per process, from `tembolok.pasang`) checks such a name first, on the DocType and on those its Link and
Table fields can join. To retire it once Frappe checks aliases: delete this module and its call.
"""

import frappe


def pasang():
	from frappe.database.query import Engine

	asli = Engine._validate_and_parse_field_for_clause
	if getattr(asli, "_bpt", False):
		return

	def _validate_and_parse_field_for_clause(self, field_name, clause_name):
		if self.apply_permissions and (field_name in self.field_aliases or field_name in self.function_aliases):
			nama = field_name.lower()  # MariaDB reads a column's name in any case
			if not nama.isascii():  # its own folding of other letters is not Python's
				frappe.throw(frappe._("Invalid field format in {0}: {1}").format(clause_name, field_name), frappe.PermissionError)
			meta = frappe.get_meta(self.doctype)
			lain = [(f.options, None) for f in meta.get_link_fields()] + [(f.options, self.doctype) for f in meta.get_table_fields()]
			for dt, induk in dict.fromkeys([(self.doctype, self.parent_doctype), *lain]):
				for f in frappe.get_meta(dt).fields:
					if f.permlevel and f.fieldname.lower() == nama:
						self._check_field_permission(dt, f.fieldname, induk)
		return asli(self, field_name, clause_name)

	_validate_and_parse_field_for_clause._bpt = True
	Engine._validate_and_parse_field_for_clause = _validate_and_parse_field_for_clause


def _check():
	"""bench --site bpt.localhost execute bpt.kueri._check: needs seed_demo's users; no writes."""
	from bpt import setup

	pasang()
	DT = "Kejadian Gate SPBE"
	hitung = {"COUNT": "name", "as": "n"}
	asal = frappe.session.user
	try:
		for user in (setup.PERTAMINA_USER, setup.MOR_USER):
			frappe.set_user(user)
			for cara in (
				{"fields": ["spbe as plate_reader", hitung], "group_by": "plate_reader"},
				{"fields": ["name", "plate_reader as plate_reader"], "order_by": "plate_reader desc"},
				{"fields": ["spbe as Plate_READER", hitung], "group_by": "Plate_READER"},
				{"fields": ["spbe as plate_reaſer", hitung], "group_by": "plate_reaſer"},
				{"fields": [{"COUNT": "name", "as": "plate_reader"}], "group_by": "plate_reader"},
			):
				try:
					frappe.get_list(DT, **cara)
				except frappe.PermissionError:
					frappe.clear_messages()
				else:
					raise AssertionError(f"{user} reaches plate_reader by {cara}")
			# an alias that is no hidden column works as before
			frappe.get_list(DT, fields=["spbe as tempat", hitung], group_by="tempat", order_by="n desc")
			frappe.get_list(DT, fields=["code as plate", hitung], group_by="plate")
	finally:
		frappe.set_user(asal)
	return "ok"
