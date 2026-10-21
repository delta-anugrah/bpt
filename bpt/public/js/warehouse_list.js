// One BPT, one gudang (stok.py): list the gudang, not ERPNext's root folder above it.
frappe.listview_settings["Warehouse"] = { filters: [["is_group", "=", 0]] };
