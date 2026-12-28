// SPBE Live: the 3D twin of an SPBE filling floor (public/js/spbe_live.bundle.js). Desk caches page scripts, so everything
// but the page shell lives in the bundle. Desk keeps a page's DOM for the whole session: paused while hidden.
frappe.pages["spbe-live"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: "SPBE Live", single_column: true }); // with SPBE's sidebar: its icon opens this page (Abel 2026-12-25)
	page.page_head.hide();
	const host = $('<div class="spbe-live-host"></div>').appendTo(page.body)[0];
	// full-bleed under whatever Desk keeps on screen (navbar, app rail): fixed to the page body's top-left corner; the map
	// and the Kembali overlay are .spbe-live-host siblings, so they follow too
	wrapper.fit = () => {
		const r = page.body[0].getBoundingClientRect();
		if (r.width)
			for (const el of page.body[0].querySelectorAll(".spbe-live-host"))
				Object.assign(el.style, { top: `${Math.max(0, r.top)}px`, left: `${Math.max(0, r.left)}px` });
	};
	wrapper.fit();
	new ResizeObserver(() => wrapper.fit()).observe(page.body[0]); // the window, or the sidebar folding
	$(wrapper).on("hide", () => wrapper.ctl?.jeda());
	const ro = frappe.route_options;
	frappe.route_options = {}; // not null: Frappe's sidebar reads route_options.sidebar on every route change
	frappe.require("spbe_live.bundle.js").then(() => {
		wrapper.ctl = bpt.spbe_live.halaman(host);
		wrapper.fit();
		wrapper.ctl.tampil(ro);
	});
};

frappe.pages["spbe-live"].on_page_show = function (wrapper) {
	wrapper.fit?.();
	if (!wrapper.ctl) return; // still loading: on_page_load hands over its route options
	const ro = frappe.route_options;
	frappe.route_options = {};
	wrapper.ctl.tampil(ro);
};
