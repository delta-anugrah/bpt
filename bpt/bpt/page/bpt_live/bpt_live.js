// BPT Live: the 3D twin of a BPT, fed from its Plant Floor, Workstations and Retest Tabung records.
// Desk keeps a page's DOM for the whole session, so the twin is paused while the page is hidden and resumed on show.
frappe.pages["bpt-live"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({
		parent: wrapper,
		title: "BPT Live",
		single_column: true,
		hide_sidebar: true,
	});
	page.page_head.hide();
	const host = $('<div class="bpt-live-host"></div>').appendTo(page.body)[0];
	// full-bleed under whatever Desk keeps on screen (navbar, app rail): fixed to the page body's top-left corner
	wrapper.fit = () => {
		const r = page.body[0].getBoundingClientRect();
		if (r.width) Object.assign(host.style, { top: `${Math.max(0, r.top)}px`, left: `${Math.max(0, r.left)}px` });
	};
	wrapper.fit();
	$(window).on("resize", () => wrapper.fit());
	$(wrapper).on("hide", () => wrapper.twin?.pause());

	const plant_floor = frappe.route_options?.plant_floor;
	frappe.route_options = null;
	Promise.all([
		frappe.require("bpt_live.bundle.js"),
		frappe.xcall("bpt.api.twin_snapshot", { plant_floor }, "GET"),
	]).then(([, snapshot]) => {
		wrapper.fit();
		const pf = snapshot.plant.name;
		wrapper.twin = bpt.live.mount(host, {
			assetBase: "/assets/bpt/images/",
			snapshot,
			onBack: () => (window.history.length > 1 ? window.history.back() : frappe.set_route("bpt")),
			onOpen: (doctype, name) => frappe.set_route("Form", doctype, name),
			onSearch: (q) =>
				frappe.xcall("bpt.api.find", { q }, "GET").then((hit) =>
					hit
						? frappe.set_route("Form", hit.doctype, hit.name)
						: frappe.show_alert({ message: `Tidak ditemukan: ${q}`, indicator: "orange" })
				),
		});
		// live refresh: bpt publishes "bpt_twin" to the plant floor's room after every relevant commit
		const refetch = frappe.utils.debounce(
			() =>
				frappe
					.xcall("bpt.api.twin_snapshot", { plant_floor: pf }, "GET")
					.then((s) => wrapper.twin.update(s)),
			400
		);
		frappe.realtime.doc_subscribe("Plant Floor", pf);
		setTimeout(() => frappe.realtime.doc_subscribe("Plant Floor", pf), 1100); // subscribe calls are throttled (1/s)
		frappe.realtime.on("bpt_twin", (msg) => msg?.plant_floor === pf && refetch());
	});
};

frappe.pages["bpt-live"].on_page_show = function (wrapper) {
	wrapper.fit?.();
	wrapper.twin?.resume();
};
