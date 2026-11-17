from frappe.model.document import Document


class SPBEDemo(Document):
	def validate(self):
		from bpt import spbe_demo

		spbe_demo.periksa(self)
