// Blokir (bpt/blokir.py): what BPT doesn't use stays unreachable. A route to a blocked doctype, report, page or
// workspace shows "not found", and a button or menu item named after one is never added, whichever form adds it.
(() => {
	const b = frappe.boot.bpt_blokir;
	if (!b || !Object.values(b).some((v) => v.length)) return; // bpt_buka_semua

	const kecil = (a) => a.map((n) => n.toLowerCase());
	const halaman = new Set(kecil(b.page)); // a page is a route's first segment
	// the rest its second: List/Sales Invoice; Frappe infrastructure (File, ToDo, Comment…) has no screens either
	const lain = new Set(kecil([...b.doctype, ...b.report, ...b.workspace, ...(b.layar || [])]));
	// views of a kept list that only exist as blocked doctypes (Kanban Board, Dashboard): List/Retest Tabung/Kanban
	const VIEW_TOLAK = new Set(["kanban", "dashboard"]);
	const POHON_TOLAK = new Set(["warehouse", "company"]); // one gudang, one company per BPT (stok.py): no Tree view
	// Desk's own records, whose list views the server refuses for everyone (blokir.INFRA)
	const INFRA = new Set(["workspace", "workspace sidebar", "number card", "desktop icon"]);
	// button labels to refuse; generic words that are also blocked doctypes would hit unrelated menu items
	const UMUM = new Set(["Report", "Page", "Dashboard"]);
	const nama = [...b.doctype, ...b.report, ...b.page, ...b.workspace].filter((n) => !UMUM.has(n));
	// ERPNext buttons that lead into blocked modules without naming the doctype
	const LAIN = [
		"Quality Inspection(s)", "Credit Note", "Add / Edit Prices", "Make Lead Time", "Show Variants",
		"Item Variant Settings", "Variant Details Report", "Single Variant", "Multiple Variants", "Variant",
		"Get Customer Group Details", "Link with Supplier", "Accounting Ledger", "Cost Centers", "Chart of Accounts",
		"Sales Tax Template", "Purchase Tax Template", "Create Tax Template", "Delete Transactions", "Expired Batches",
		"Transit Entry", "Bill of Materials", "Sample Retention Stock Entry", "Excise Invoice", "Alternate Item",
		"Serial / Batch Nos", "Customize", "Edit DocType", "Setup Auto Email", "Remind Me", "View Stock Balance",
		"Save As", "Session Defaults", "Stock Summary", "View Permitted Documents", "View Doctype Permissions",
	];
	const label = new Set([...nama, ...LAIN].map((n) => __(n)));
	// list menu items whose labels carry a translation context (frappe/list/list_view.js)
	for (const [l, c] of [
		["Import", "Button in list view menu"], ["List Settings", "Button in list view menu"],
		["Customize Quick Filters", "Customize qucik filters of List View"],
		["Apply Assignment Rule", "Button in list view actions menu"],
	])
		label.add(__(l, null, c));
	// with the Warehouse context; one gudang per BPT (stok.py), so no group/ledger conversion either
	for (const l of ["General Ledger", "Convert to Group", "Convert to Ledger"]) label.add(__(l, null, "Warehouse"));
	frappe.model.can_email = () => false; // email isn't part of BPT (Email Account is blocked): no Email menu or New Email
	// mobile menu items arrive as "Group > Label"
	const buruk = (l) => typeof l === "string" && (label.has(l) || label.has(l.split(" > ").pop()));

	// bulk writes in a list's Actions menu, offered without a permission check (frappe/list/list_view.js)
	const BULK = new Set([__("Edit"), ...["Assign To", "Clear Assignment", "Add Tags"]
		.map((l) => __(l, null, "Button in list view actions menu"))]);
	const tulisTolak = (l) => {
		const r = frappe.get_route() || [];
		return BULK.has(l) && r[0] === "List" && r[1] && !frappe.model.can_write(r[1]);
	};
	// the list's bulk Export (Data Import's exporter). Only in the Actions menu: it translates to the same "Ekspor" as
	// the report menus' Export, which stays
	const EKSPOR_MASSAL = __("Export", null, "Button in list view actions menu");

	const P = frappe.ui.Page.prototype;
	for (const m of ["add_inner_button", "add_menu_item", "add_action_item", "add_actions_menu_item"]) {
		const asli = P[m];
		P[m] = function (l, ...rest) {
			if (buruk(l) || (m === "add_actions_menu_item" && (tulisTolak(l) || l === EKSPOR_MASSAL))) return $();
			// a group item that already exists comes back undefined: a list's Saved Filters, set up twice when lists
			// change fast, then threw on .parent()
			return asli.call(this, l, ...rest)
				?? this.get_inner_group_button(rest[1] || "").find(`[data-label="${encodeURIComponent(l)}"]`);
		};
	}

	// Frappe's has_role answers undefined instead of false, and list/report menus hide an item only on false, so the
	// query report's "Edit" and "User Permissions" reached everyone (and a red "Tidak diperbolehkan")
	const peran = frappe.user?.has_role;
	if (peran)
		frappe.user.has_role = function (...a) {
			return !!peran.apply(this, a);
		};

	// dropdowns built with create_menu (the sidebar header, the Desktop avatar): no blocked tool behind an item
	const MENU_TOLAK = new Set(["Session Defaults", "Reset Desktop Layout", "Reset Layout", "Edit Layout"]);
	const admin = () => (frappe.user_roles || []).includes("System Manager");
	const saringMenu = (items) => (items || [])
		.filter((i) => !(MENU_TOLAK.has(i.label) || buruk(i.label) || (i.label === "System Health" && !admin())))
		.map((i) => (i.items ? { ...i, items: saringMenu(i.items) } : i));
	const buatMenu = frappe.ui.create_menu;
	frappe.ui.create_menu = function (opts = {}) {
		return buatMenu.call(this, { ...opts, menu_items: saringMenu(opts.menu_items) });
	};
	// Alt+H clicks a Help dropdown this Desk doesn't have (brand.bundle.js drops it)
	try {
		frappe.ui.keys.off("alt+h");
		const sc = frappe.ui.keys.standard_shortcuts || [];
		const i = sc.findIndex((x) => x.shortcut === "alt+h");
		if (i > -1) sc.splice(i, 1);
	} catch (e) {
		/* cosmetic */
	}

	// links to a screen the user can't open (a timeline change's Version, another user's record, a Single's
	// missing owner) are shown as plain text
	const formLink = frappe.utils.get_form_link;
	frappe.utils.get_form_link = function (dt, name, html, text, ...rest) {
		const orangLain = dt === "User" && name !== frappe.session.user && !admin(); // only System Managers read others
		if (html && (!name || orangLain || lain.has(String(dt).toLowerCase()) || !frappe.model.can_read(dt)))
			return text || frappe.utils.escape_html(String(name || ""));
		return formLink.call(this, dt, name, html, text, ...rest);
	};

	// a form's Connections: no counts of Frappe infrastructure without screens (ToDo, Route History), nor of the own
	// User form's Contact (counted without permissions; the list then shows none), nor a DO's Stock Entry (a BPT DO
	// makes none). No dashboard graph: the only one is
	// Company's sales goal over Sales Invoice, drawn in a hidden tab (an <svg> width of -30 in the console)
	const D = frappe.ui.form.Dashboard?.prototype;
	if (D) {
		const izin = D.filter_permissions;
		D.filter_permissions = function () {
			const tanpa = { User: admin() ? null : "Contact", "Delivery Note": "Stock Entry" }[this.frm?.doctype];
			for (const g of this.data?.transactions || [])
				g.items = g.items.filter((d) => !lain.has(String(d).toLowerCase()) && d !== tanpa);
			return izin.call(this);
		};
		D.setup_graph = () => {};
	}

	// a form the user may only read: no Attach, Tag, Assign or Share in its sidebar, no Duplicate (Customer's
	// timeline has no "New Event" either: blokir.rapikan_form, Event is blocked)
	const FS = frappe.ui.form.Sidebar?.prototype;
	if (FS) {
		const segar = FS.refresh;
		FS.refresh = function (...a) {
			const hasil = segar.apply(this, a);
			if (this.frm && !frappe.model.can_write(this.frm.doctype, this.frm.docname))
				this.sidebar?.find(".add-attachment-btn, .add-tags-btn, .share-doc-btn, .add-assignment-btn").hide();
			return hasil;
		};
	}
	const F = frappe.ui.form.Form?.prototype;
	if (F) {
		const tombol = F.add_custom_button;
		F.add_custom_button = function (l, ...rest) {
			if (l === __("Duplicate") && !frappe.model.can_create(this.doctype)) return $();
			return tombol.call(this, l, ...rest);
		};
	}

	// exports: no "Export in Background" (it promises an email, and BPT sends none)
	const RU = frappe.report_utils;
	if (RU?.get_export_dialog) {
		const ekspor = RU.get_export_dialog;
		RU.get_export_dialog = function (...a) {
			const d = ekspor.apply(this, a);
			if (d?.fields_dict?.export_in_background) d.set_df_property("export_in_background", "hidden", 1);
			return d;
		};
	}

	// the print page's note about the footer links to Print Settings, which is blocked; the footer is off on purpose
	document.head.insertAdjacentHTML("beforeend", "<style>.print-preview-sidebar .form-message.yellow{display:none}</style>");

	// report and list filters on a doctype the user may not read (Brand for an owner, Item for Pertamina) can't be used:
	// they aren't shown (the link search would answer nothing anyway, bpt.blokir.cari_tautan); blocked doctypes are in
	// nobody's can_read, Administrator's included
	const u = frappe.boot.user || {};
	const bisa = new Set([...(u.can_read || []), ...(u.can_select || [])]);
	// a filter with one BPT, SPBE, MOR, company or gudang to choose isn't shown either (Abel 2026-12-28): `bpt_satu`
	// (peran.satu_pilihan) holds each kind this user has at most one of
	const satu = frappe.boot.bpt_satu || {};
	const HANYA_BPT = new Set(["Retest Tabung", "Tabung LPG", "Rekap Harian", "Status Stasiun", "dasbor-proses"]);
	const jenisSaring = (df) => {
		if (["mor", "bpt_mor"].includes(df.fieldname)) return "MOR";
		if (!["Link", "MultiSelectList"].includes(df.fieldtype)) return null;
		const r = frappe.get_route() || [];
		return df.options === "Plant Floor" ? (HANYA_BPT.has(r[1] || r[0]) ? "BPT" : "Lokasi") : df.options;
	};
	const tambahField = P.add_field;
	P.add_field = function (df, ...rest) {
		const jenis = df && jenisSaring(df);
		if (typeof jenis === "string" && Object.hasOwn(satu, jenis)) {
			// a list goes without the field: a value from a link or an earlier visit then shows as a filter the user can clear
			if (df.is_filter) return;
			// a report or page reads its field's value: kept, hidden, and a required one filled with the only choice
			df.hidden = 1;
			if (df.reqd && !df.default) df.default = satu[jenis];
		}
		if (df && ["Link", "MultiSelectList"].includes(df.fieldtype) && typeof df.options === "string"
			&& df.options && !bisa.has(df.options)) {
			// hidden, and a saved or URL value isn't checked against the server (a 403 dialog on the next visit)
			df.hidden = 1;
			df.ignore_link_validation = 1;
		}
		return tambahField.call(this, df, ...rest);
	};

	// ERPNext marks "Create" primary after adding its items; with every item refused that call would add an empty group
	const primer = P.set_inner_btn_group_as_primary;
	P.set_inner_btn_group_as_primary = function (l) {
		if (this.get_inner_group_button(l).length) primer.call(this, l);
	};

	// the list's view switcher: no Kanban or Dashboard view
	const LVS = frappe.views.ListViewSelect?.prototype;
	if (LVS) {
		const tambah = LVS.add_view_to_menu;
		LVS.add_view_to_menu = function (view, ...rest) {
			const v = String(view).toLowerCase();
			const pohon = v === "tree" && POHON_TOLAK.has(String(this.doctype || "").toLowerCase());
			return VIEW_TOLAK.has(v) || pohon ? undefined : tambah.call(this, view, ...rest);
		};
	}

	// a route (["List", "File"], ["Tree", "Account"], "/desk/selling") that leads to something blocked
	const diblok = (route) => {
		const r = (Array.isArray(route) ? route.join("/") : String(route || "")).split("/") // ["Tree/Account"] too
			.filter(Boolean).map((x) => decodeURIComponent(x).toLowerCase());
		if (r[0] === "desk" || r[0] === "app") r.shift();
		return r.length > 0 && (halaman.has(r[0]) || (r.length > 1 ? lain.has(r[1]) : lain.has(r[0]))
			|| (r[0] === "list" && (VIEW_TOLAK.has(r[2]) || INFRA.has(r[1]))) || (r[0] === "tree" && POHON_TOLAK.has(r[1]))
			|| (r[0] === "list" && r[1] === "user" && !admin()) // only System Managers open other users; the own form stays
			// another user's form typed as a URL: the server refuses it, Desk showed a permission dialog (Abel 2026-12-20)
			|| (r[0] === "form" && r[1] === "user" && r[2] && r[2] !== String(frappe.session.user).toLowerCase() && !admin()));
	};
	// a search option that leads nowhere the user may go
	const buang = (o) => o && ((o.route && diblok(o.route))
		|| (o.type === "New" && typeof o.match === "string" && (lain.has(o.match.toLowerCase()) || INFRA.has(o.match.toLowerCase())))
		|| (o.icon_data && o.icon_data.hidden)); // hidden desktop icons (Administrator's boot has them)

	// a route Frappe would hand to a Page that this user doesn't have (a typed /desk/company for Pertamina, which can't
	// read Company, is taken for a page): Frappe asks the server and shows "Tidak ada izin untuk Halaman"
	const halamanAsing = (route) => {
		const r0 = route?.[0];
		if (!r0 || (route[1] && frappe.views[frappe.utils.to_title_case(r0) + "Factory"])) return false;
		return !(frappe.standard_pages?.[r0] || frappe.boot.page_info?.[r0] || locals.Page?.[r0] || r0 === window.page_name);
	};
	// a report this user may not run, typed or from history (Laporan's for Pertamina, 2026-10-22): Frappe's get_script
	// answered 403 and left a blank page with a JS error. boot.user.all_reports is what the user may run
	const laporanAsing = (route) => route?.[0] === "query-report" && route[1] && !frappe.boot.user?.all_reports?.[route[1]];
	// a screen the user may not open goes back to the Desk home, no "Mohon Maaf!" page (Abel 2026-12-01). replaceState, so
	// Back doesn't land on it again; on the home itself Frappe's page stays, else it would loop
	for (const nama of ["show_not_found", "show_not_permitted"]) {
		const asli = frappe[nama];
		frappe[nama] = function (...a) {
			if (/^\/(desk|app)\/?$/.test(window.location.pathname)) return asli.apply(this, a);
			setTimeout(() => {
				frappe.route_flags.replace_route = true;
				frappe.router.push_state("/desk");
				delete frappe.route_flags.replace_route;
			});
		};
	}
	// a list or tree of a DocType the user may not read, typed (/desk/stock-entry with Setelan Akses `stok` off, 2026-12-01):
	// Frappe opened it and the server refused its rows, a blank page. Forms are left to Frappe: a user's own User form is
	// readable without User in can_read
	const dtAsing = (route) =>
		["List", "Tree"].includes(route?.[0]) && route[1] && Array.isArray(frappe.boot.user?.can_read) && !frappe.boot.user.can_read.includes(route[1]);
	const render = frappe.router.render;
	frappe.router.render = function (...args) {
		if (diblok(this.current_route) || halamanAsing(this.current_route) || laporanAsing(this.current_route) || dtAsing(this.current_route))
			return frappe.show_not_found((this.current_route || []).join("/"));
		return render.apply(this, args);
	};

	// the search bar and the full search dialog offer no blocked screen (their entries come from many places)
	const AB = frappe.search.AwesomeBar?.prototype;
	if (AB) {
		const dedup = AB.deduplicate;
		AB.deduplicate = function (options) {
			return dedup.call(this, (options || []).filter((o) => !buang(o)));
		};
	}
	const SU = frappe.search.utils;
	if (SU?.get_nav_results) {
		const nav = SU.get_nav_results;
		SU.get_nav_results = function (...a) {
			return (nav.apply(this, a) || []).map((s) => (s && s.results ? { ...s, results: s.results.filter((o) => !buang(o)) } : s));
		};
	}
})();

// The on-prem copy (bpt_mode salinan) holds the cloud's records read-only (bpt/replikasi/kunci.py, the server's last
// fence). Desk stops the same writes first, so nobody sees its error: the replicated doctypes have no New, Save,
// Delete or Rename, and their forms are disabled (frappe.boot.bpt_hanya_baca; empty everywhere else).
(() => {
	const baca = new Set((frappe.boot.bpt_hanya_baca || []).map((d) => d.toLowerCase()));
	if (!baca.size) return;
	const kunci = (dt) => baca.has(String(dt || "").toLowerCase());
	// no create, write or delete: Frappe then draws no New button, no Save, no Delete and no bulk edit/delete,
	// and opens a doc disabled
	for (const fn of ["can_create", "can_write", "can_delete", "can_submit", "can_cancel", "can_import"]) {
		const asli = frappe.model[fn];
		if (typeof asli !== "function") continue;
		frappe.model[fn] = function (doctype, ...rest) {
			return kunci(doctype) ? false : asli.call(this, doctype, ...rest);
		};
	}
	$(document).on("form-refresh", (e, frm) => {
		if (!frm || !kunci(frm.doctype)) return;
		frm.disable_form();
		frm.page.clear_primary_action?.();
		frm.page.clear_actions_menu?.();
		for (const m of ["Rename", "Delete", "Duplicate", "Import", "Copy to Clipboard"])
			frm.page.menu?.find(`[data-label="${encodeURIComponent(__(m))}"]`).parent().hide();
	});
})();

// A temporary password (bpt/replikasi/akun.py, Admin Pertamina's "Sandi sementara"): until the user changes it the server
// refuses every request but `ganti_sandi` and logout, so Desk shows one dialog nobody can close and keeps the refused
// requests quiet. The marker is the server's; frappe.boot.bpt_sandi_sementara only tells Desk to ask.
(() => {
	if (!frappe.boot.bpt_sandi_sementara) return;
	// the refused startup calls would each pop a dialog under ours
	frappe.msgprint = () => {};
	frappe.throw = () => {};
	$(document).on("app_ready", () => {
		const d = new frappe.ui.Dialog({
			title: "Ganti Sandi",
			fields: [
				{ fieldtype: "HTML", options: "<p>Sandi Anda masih sementara. Buat sandi baru sebelum memakai aplikasi (minimal 10 karakter).</p>" },
				{ fieldname: "lama", label: "Sandi sementara", fieldtype: "Password", reqd: 1 },
				{ fieldname: "baru", label: "Sandi baru", fieldtype: "Password", reqd: 1 },
				{ fieldname: "ulang", label: "Ulangi sandi baru", fieldtype: "Password", reqd: 1 },
				{ fieldtype: "HTML", options: '<div class="text-danger galat-sandi"></div>' },
			],
			primary_action_label: "Ganti sandi",
			secondary_action_label: "Keluar",
			secondary_action: () => frappe.app.logout(),
			primary_action: (v) => {
				const galat = (t) => d.$wrapper.find(".galat-sandi").text(t);
				if (v.baru !== v.ulang) return galat("Sandi baru dan ulangannya tidak sama.");
				d.get_primary_btn().prop("disabled", true);
				frappe.call({
					method: "bpt.replikasi.akun.ganti_sandi",
					type: "POST",
					args: { pwd_lama: v.lama, pwd_baru: v.baru }, // "pwd" in the names: Frappe masks them in its logs
					silent: true,
					callback: () => window.location.reload(),
					error: (r) => {
						// the parsed body of a 417 (or an xhr): the server's reason, never a 401 (it would log the user out)
						let t = "Gagal mengganti sandi. Periksa sandi sementara dan coba lagi.";
						try {
							let o = typeof r === "string" ? JSON.parse(r) : r;
							let pesan = o?._server_messages || o?.responseJSON?._server_messages;
							if (!pesan && o?.responseText) pesan = JSON.parse(o.responseText)._server_messages;
							const m = JSON.parse(pesan || "[]")[0];
							const x = m && frappe.utils.html2text(JSON.parse(m).message);
							if (x) t = x;
						} catch (e) {}
						galat(t);
						d.get_primary_btn().prop("disabled", false);
					},
				});
			},
		});
		// not dismissable: no close button, Escape and a click outside do nothing
		const hide = d.hide.bind(d);
		d.hide = () => {};
		d.$wrapper.find(".btn-modal-close, .modal-header .close").hide();
		d.$wrapper.modal({ backdrop: "static", keyboard: false });
		d.show();
		d.$wrapper.off("hide.bs.modal").on("hide.bs.modal", (e) => e.preventDefault());
		d.__hide = hide;
	});
})();
