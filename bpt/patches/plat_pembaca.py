"""Gate events stored before 2027-01-03 said "claude" in `data`, which Pertamina and a MOR read raw: the truth moves to
`plate_reader` (`kejadian.NETRAL`). A passing whose plate only the tag gave gets its truck's company too. A rerun finds
nothing left to change."""

import frappe

from bpt import kejadian


def execute():
	tabel = f"`tab{kejadian.DT}`"
	# `_data` stores the JSON without spaces
	for kunci, netral in kejadian.NETRAL.items():
		lama = f'"{kunci}":"claude"'
		frappe.db.sql(
			f"update {tabel} set data = replace(data, %s, %s), plate_reader = 'claude' where locate(%s, data)",
			(lama, f'"{kunci}":"{netral}"', lama),
		)
	for r in frappe.db.sql(
		f"select distinct e.spbe, e.tag_plate, s.mor from {tabel} e join `tabSPBE` s on s.name = e.spbe"
		" where ifnull(e.plate, '') = '' and ifnull(e.tag_plate, '') != '' and ifnull(e.vehicle_id, '') = ''",
		as_dict=True,
	):
		if (truk := kejadian._truk(r.mor, r.tag_plate))["vehicle_id"]:
			frappe.db.sql(
				f"update {tabel} set vehicle_id = %(vehicle_id)s, company_name = %(company_name)s where spbe = %(spbe)s"
				" and tag_plate = %(tag_plate)s and ifnull(plate, '') = '' and ifnull(vehicle_id, '') = ''",
				{**truk, **r},
			)
