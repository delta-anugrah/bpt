from frappe.model.document import Document


class MesinDemo(Document):
	def validate(self):
		from bpt import mesin_demo

		mesin_demo.periksa(self)
