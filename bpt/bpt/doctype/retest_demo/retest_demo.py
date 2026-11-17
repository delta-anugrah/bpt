from frappe.model.document import Document


class RetestDemo(Document):
	def validate(self):
		from bpt import retest_demo

		retest_demo.periksa(self)
