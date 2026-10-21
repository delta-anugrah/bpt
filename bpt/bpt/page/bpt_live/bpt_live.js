// BPT Live: the 3D twin of a BPT, fed from its Plant Floor, Workstations and Retest Tabung records. With two or more
// BPTs the page opens on the map of Jawa Barat and switches between them under clouds (bpt.live.halaman, in the bundle).
// Desk keeps a page's DOM for the whole session, so the view is paused while the page is hidden and resumed on show.
frappe.pages["bpt-live"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({
		parent: wrapper,
		title: "BPT Live",
		single_column: true,
		hide_sidebar: true,
	});
	page.page_head.hide();
	const host = $('<div class="bpt-live-host"></div>').appendTo(page.body)[0];
	// full-bleed under whatever Desk keeps on screen (navbar, app rail): fixed to the page body's top-left corner;
	// the map and the clouds are .bpt-live-host siblings, so they follow too
	wrapper.fit = () => {
		const r = page.body[0].getBoundingClientRect();
		if (r.width)
			for (const el of page.body[0].querySelectorAll(".bpt-live-host"))
				Object.assign(el.style, { top: `${Math.max(0, r.top)}px`, left: `${Math.max(0, r.left)}px` });
	};
	wrapper.fit();
	$(window).on("resize", () => wrapper.fit());
	$(wrapper).on("hide", () => wrapper.ctl?.jeda());

	const ro = frappe.route_options;
	frappe.route_options = {};   // not null: Frappe's sidebar reads route_options.sidebar on every route change
	frappe.require("bpt_live.bundle.js").then(() => {
		wrapper.ctl = bpt.live.halaman(host);
		wrapper.fit();
		wrapper.ctl.tampil(ro);
	});
};

frappe.pages["bpt-live"].on_page_show = function (wrapper) {
	wrapper.fit?.();
	if (!wrapper.ctl) return;            // still loading: on_page_load hands over its route options
	const ro = frappe.route_options;
	frappe.route_options = {};   // not null: Frappe's sidebar reads route_options.sidebar on every route change
	wrapper.ctl.tampil(ro);
};
