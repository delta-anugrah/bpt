// ERPNext's add_workstation (on every refresh of a saved Plant Floor) adds a primary "Create Workstation" without
// asking whether the user may create one: read-only roles got a button whose dialog fails on save. This handler runs
// right after it, on the same event.
frappe.ui.form.on("Plant Floor", {
	add_workstation(frm) {
		if (!frappe.model.can_create("Workstation")) frm.remove_custom_button(__("Create Workstation"));
	},
});
