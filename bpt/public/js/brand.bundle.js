import * as hapus_spbe from "./hapus_spbe";

frappe.provide("bpt");
bpt.hapus_spbe = hapus_spbe; // spbe.js, a form script, cannot import
// the list Filter popover is our team's tool (bpt_theme.bundle.css hides its button from everyone else)
$(() => document.body.classList.toggle("bpt-tim", !!frappe.user?.has_role?.("System Manager")));

// PERTA PAS whitelabel. The Desktop page hard-codes Frappe's "About" and "Frappe Support" in its avatar menu,
// where Navbar Settings can't reach, so they are dropped from every menu here. The route help links that Frappe
// and ERPNext ship point at frappe/erpnext docs (AutoERP emptied ERPNext's base URL, so those point nowhere).
const HIDDEN = ["About", "Frappe Support"];
const create_menu = frappe.ui.create_menu;
frappe.ui.create_menu = (opts) => {
	const menu = create_menu({ ...opts, menu_items: (opts.menu_items || []).filter((i) => !HIDDEN.includes(i.label)) });
	// the Desktop page's avatar menu ends with the app version (below); make() redraws the menu on every open
	if (menu && $(opts.parent).is(".desktop-avatar")) {
		const make = menu.make;
		menu.make = function (...a) {
			make.apply(this, a);
			if (versi()) $('<div class="bpt-versi"></div>').text(versi()).appendTo(this.template);
		};
	}
	return menu;
};
frappe.help.help_links = {};

// The app version (`v0.0.8`, bpt.__version__ through Frappe's own boot.versions) at the foot of Desk's two user menus
// (Abel 2026-11-04): the Desktop page's avatar menu (above) and the sidebar's user dropdown, the one with My Settings
// and Log out. This Frappe has no Settings dialog, erp-internal's place for it; /login gets it from bpt/versi.py.
// Only an X.Y.Z version is written, as text.
function versi() {
	const v = frappe.boot?.versions?.bpt;
	return typeof v === "string" && /^\d+\.\d+\.\d+$/.test(v) ? `v${v}` : "";
}
$(document).on("show.bs.dropdown", ".dropdown-navbar-user", function () {
	const menu = $(this).find("#toolbar-user");
	if (!versi() || !menu.length || menu.children(".bpt-versi").length) return;
	menu.append('<div class="dropdown-divider"></div>', $('<div class="dropdown-item-text bpt-versi"></div>').text(versi()));
});

// Desk opens full width (Abel 2026-10-28): forms and lists centred in a narrow column looked untidy. Only the default
// changes: the avatar menu's "Lebar Penuh" still toggles it, and that choice is kept per browser.
try {
	if (localStorage.container_fullwidth === undefined) localStorage.container_fullwidth = "true";
} catch (e) {
	// storage blocked: Frappe's own default (narrow) stays
}

// Desktop tiles: bpt ships shadcn-style tiles (zinc + Lucide glyph) for the Frappe/ERPNext icons in
// public/icons/desktop_icons/{solid,subtle}/<label>.svg. Frappe only looks in the icon's own app, so bpt goes first.
const get_desktop_icon = frappe.utils.get_desktop_icon;
frappe.utils.get_desktop_icon = function (label, variant) {
	const url = `assets/bpt/icons/desktop_icons/${variant.toLowerCase()}/${frappe.scrub(label)}.svg`;
	if (frappe.boot.desktop_icon_urls?.bpt?.[variant.toLowerCase()]?.includes(url))
		return `/${url}?v=${frappe.boot.bpt_ikon_versi}`;
	return get_desktop_icon.call(this, label, variant);
};

// Desk's home grouped under headings, BPT then SPBE then Lainnya (Abel 2026-11-30: with both, users mixed them up), only
// when the user has tiles in both BPT and SPBE: an owner or operator of one sees the plain grid. Frappe draws one grid
// (`.icons`, one page: DesktopPage.prepare); its tiles (data-id = the icon's label) move into one grid per group. Not in
// Edit Layout, which works on that one grid.
const SEKSI_BERANDA = [
	["BPT", ["BPT", "Laporan", "Alokasi", "Manufacturing", "Stock"]],
	["SPBE", ["SPBE"]],
];
// Stasiun and Persediaan come with Paket Max on either side, so they don't make a user a BPT one: an SPBE-only Max owner
// saw them under a "BPT" heading (Abel 2026-12-09)
const BERSAMA = ["Manufacturing", "Stock"];
// Desk's home in mySAP's "My Home" look (Abel 2026-12-20): a greeting with the date, then each tile a white card with a
// line on what it holds and, where bpt.beranda.angka gives one, its figure (scoped like the tile's own screen).
const KETERANGAN = {
	BPT: "Digital twin bengkel", Laporan: "Dasbor dan rekap retest", Alokasi: "Alokasi tabung dan SPK",
	Manufacturing: "Stasiun dan catatan berhenti", Stock: "Stok dan pengiriman",
	Pengguna: "Akun dan akses", Developer: "Akun, lokasi, kamera, sistem",
};
// SPBE's line names only what this user has: an owner read "CCTV" and found none (Abel 2026-12-27)
const ISI_SPBE = [["spbe_live", "twin"], ["dokumen_spbe", "SPA/LO"], ["data_kendaraan", "kunjungan truk"], ["cctv", "CCTV"]];
function keterangan(label) {
	if (label !== "SPBE") return KETERANGAN[label];
	const isi = ISI_SPBE.filter(([f]) => frappe.boot.bpt_fitur?.includes(f)).map(([, t]) => t).join(", ");
	return isi && isi[0].toUpperCase() + isi.slice(1);
}
function sapa(desktop) {
	const jam = new Date().getHours();
	const waktu = jam < 11 ? "pagi" : jam < 15 ? "siang" : jam < 18 ? "sore" : "malam";
	const nama = frappe.session.user_fullname || frappe.boot.user?.first_name || "";
	const tanggal = new Date().toLocaleDateString("id-ID", { weekday: "long", day: "numeric", month: "long", year: "numeric" });
	const kepala = $('<div class="bpt-sapa"><h1></h1><div class="tanggal"></div></div>');
	kepala.find("h1").text(`Selamat ${waktu}${nama ? `, ${nama}` : ""}`);
	kepala.find(".tanggal").text(tanggal);
	desktop.wrapper.find(".bpt-sapa").remove();
	desktop.wrapper.find(".icons-container").first().prepend(kepala);
}
function isiUbin(desktop) {
	desktop.wrapper.find(".desktop-icon").each((_, t) => {
		const sub = $(t).find(".icon-subtitle");
		if (!sub.text().trim()) sub.text(keterangan(t.dataset.id) || "");
	});
	// silent: a figure that fails just isn't shown (the home is a kept screen)
	frappe.call({
		method: "bpt.beranda.angka", type: "POST", silent: true, error: () => {},
		callback: (r) => {
			for (const [label, a] of Object.entries(r?.message || {})) {
				const t = desktop.wrapper.find(`.desktop-icon[data-id="${CSS.escape(label)}"]`);
				t.find(".bpt-angka").remove();
				const el = $('<div class="bpt-angka"><span></span><small></small></div>').appendTo(t);
				el.find("span").text(a.n.toLocaleString("id-ID"));
				el.find("small").text(a.teks);
			}
		},
	});
}
$(document).on("desktop_screen", (e, { desktop }) => {
	desktop?.wrapper?.toggleClass("bpt-beranda", !desktop.edit_mode);
	if (desktop?.edit_mode) return;
	const grid = desktop?.wrapper?.find(".icons").first();
	if (!grid?.length) return;
	sapa(desktop);
	isiUbin(desktop);
	const tiles = grid.children(".desktop-icon").toArray();
	const kelompok = SEKSI_BERANDA.map(([nama, label]) => [nama, tiles.filter((t) => label.includes(t.dataset.id))]);
	if (kelompok.some(([, t]) => !t.some((x) => !BERSAMA.includes(x.dataset.id)))) return;
	kelompok.push(["Lainnya", tiles.filter((t) => !kelompok.some(([, k]) => k.includes(t)))]);
	for (const [nama, t] of kelompok) {
		if (!t.length) continue;
		$('<div class="bpt-seksi-beranda"></div>').text(nama).insertBefore(grid);
		grid.clone().empty().addClass("bpt-seksi-grid").css("display", "grid").append(t).insertBefore(grid);
	}
	grid.remove();
});

// The Developer menu's settings are one record each that nobody comments on, shares or tags: no side panel, comment box
// or activity on them (Abel 2026-12-26: simpler), only the fields. CSS: fiori_developer.bundle.css
const SETELAN = ["Setelan Kamera", "Setelan Rilis", "Retest Demo", "SPBE Demo", "Status Replikasi"];
$(document).on("form-refresh", (e, frm) => $(frm.wrapper).toggleClass("bpt-setelan", SETELAN.includes(frm.doctype)));

// A Float box showed 560 as "560,000", which reads as 560 thousand (Abel 2026-12-27): empty decimals are left out.
const format_float = frappe.ui.form.ControlFloat.prototype.format_for_input;
frappe.ui.form.ControlFloat.prototype.format_for_input = function (value) {
	const text = format_float.call(this, value);
	const koma = get_number_format_info(this.get_number_format()).decimal_str;
	if (this.df.fieldtype !== "Float" || !koma || !text.includes(koma)) return text;
	const [bulat, pecahan] = text.split(koma);
	const sisa = pecahan.replace(/0+$/, "");
	return sisa ? bulat + koma + sisa : bulat;
};

// A Tree view (Gudang) or a page picks the first sidebar that lists it, so Stock → Gudang jumped to the BPT sidebar.
// Keep the current sidebar when it lists the route too, as Frappe already does for lists and forms.
const set_sidebar_for_page = frappe.ui.Sidebar.prototype.set_sidebar_for_page;
frappe.ui.Sidebar.prototype.set_sidebar_for_page = function () {
	const route = frappe.get_route();
	if (this.get_workspace_sidebars(route.length == 2 ? route[1] : route[0]).includes(this.sidebar_title)) return;
	return set_sidebar_for_page.call(this);
};
// A screen in no sidebar the user has (Pelanggan or Company on a full page load, the own User form, Frappe's Role
// or Permission Manager) got an empty sidebar: fall back to BPT's, Laporan's on the Pro package (no BPT), or
// SPBE's for an SPBE-only owner or operator.
const set_workspace_sidebar = frappe.ui.Sidebar.prototype.set_workspace_sidebar;
frappe.ui.Sidebar.prototype.set_workspace_sidebar = function (...a) {
	// Frappe reads route[1] for a one-part route (a Page), finds no sidebar and falls to the page's module: Data
	// Kendaraan opened from Workspaces kept the BPT sidebar (Abel 2026-11-16). Use a sidebar that lists the page.
	const route = frappe.get_route();
	const punya = route.length == 1 ? this.get_workspace_sidebars(route[0]) : [];
	if (punya.length) {
		if (!punya.includes(this.sidebar_title)) this.setup(punya[0]);
		this.set_active_workspace_item();
		return;
	}
	const hasil = set_workspace_sidebar.apply(this, a);
	const ada = frappe.boot.workspace_sidebar_item || {};
	const ganti = ["BPT", "Laporan", "SPBE"].find((s) => ada[s.toLowerCase()]);
	if (!this.sidebar_title && ganti) this.setup(ganti);
	return hasil;
};
// Frappe matches the active sidebar entry by path only, so of several links to one page (Master SPBE's three, ?tab=)
// the last one won and the highlight jumped to Awak before the page corrected it (Abel 2026-12-20). Of the entries on
// the same path, prefer the one whose query matches the URL plus the route_options a sidebar click hands over.
const is_route_in_sidebar = frappe.ui.Sidebar.prototype.is_route_in_sidebar;
frappe.ui.Sidebar.prototype.is_route_in_sidebar = function () {
	let ada = is_route_in_sidebar.call(this);
	try {
		// a Single's link ends in its name (/desk/setelan-kamera/Setelan Kamera) while the open form's path does not, so
		// Frappe marked nothing for the Developer menu's settings (Abel 2026-12-25)
		if (!ada) {
			const kini = location.pathname.replace(/\/$/, "");
			const a = $(".item-anchor").filter((_, a) => {
				const [slug, nama] = String($(a).attr("href") || "").split("/").slice(-2);
				return nama && kini.endsWith("/" + slug) && frappe.router.slug(decodeURIComponent(nama)) === slug;
			});
			if (a.length) {
				$(this.active_item).removeClass("active-sidebar");
				this.active_item = a.first().parent();
				ada = true;
			}
		}
		// a highlight must never break the page: a sidebar error here left the whole page blank
		const href = ada ? $(this.active_item).find(".item-anchor").addBack(".item-anchor").attr("href") : null;
		if (typeof href !== "string" || !href.includes("?")) return ada;
		const kini = Object.fromEntries(new URLSearchParams(location.search));
		Object.assign(kini, frappe.route_options || {});
		const jalur = href.split("?")[0];
		$(".item-anchor").each((_, a) => {
			const [p, q] = String($(a).attr("href") || "").split("?");
			if (p !== jalur || !q) return;
			if ([...new URLSearchParams(q)].every(([k, v]) => String(kini[k] ?? "") === v)) {
				$(this.active_item).removeClass("active-sidebar");
				this.active_item = $(a).parent();
				return false;
			}
		});
	} catch (e) {
		console.warn("bpt: sidebar highlight", e);
	}
	return ada;
};
// Plant Floor's list follows the sidebar it opens under: BPT's lists the BPTs, SPBE's the SPBEs (bpt_jenis, a standard
// filter). The SPBE tile opens it with only {sidebar}, and the list kept its last filter: a dual owner saw its BPT under
// SPBE (review 2026-10-31). before_refresh runs on every show. Plant Floor's only list settings live here (a doctype_list_js
// assigning its own object would drop this onload): the Jenis column as a pill, BPT purple, SPBE cyan (Abel 2026-12-14)
frappe.listview_settings["Plant Floor"] = {
	formatters: { bpt_jenis: (value) => bpt.warna.pil(value, "bpt_jenis") },
	onload(lv) {
		hapus_spbe.pasang(lv, hapus_spbe.lokasi, (d) => d.bpt_jenis === "SPBE");
		// "Tambah SPBE" under SPBE's sidebar; on the cloud a site is registered on the Lokasi page, whose steps also make
		// its PT, stations and gate row (a bare Plant Floor has none)
		const tombol = lv.set_primary_action;
		const nama = (jenis) => jenis && lv.can_create && lv.page.set_primary_action(`Tambah ${jenis}`, () =>
			frappe.boot.bpt_mode === "sumber" ? frappe.set_route("bengkel") : lv.make_new_doc(), "add");
		lv.set_primary_action = function () {
			tombol.call(this);
			nama(this.bpt_sisi);
		};
		// the DocType reads "BPT" in Frappe's empty-list text, under SPBE too (Abel 2026-12-27)
		const kosong = lv.get_no_result_message;
		lv.get_no_result_message = function () {
			return this.bpt_sisi ? `<div class="msg-box no-border"><p>Belum ada ${this.bpt_sisi} yang bisa Anda lihat.</p></div>` : kosong.call(this);
		};
		const before_refresh = lv.before_refresh;
		lv.before_refresh = function (...a) {
			return Promise.resolve(before_refresh.apply(this, a)).then(() => {
				const jenis = frappe.app.sidebar?.sidebar_title, f = this.page.fields_dict.bpt_jenis;
				const sisi = ["BPT", "SPBE"].includes(jenis);
				f?.$wrapper.toggle(!sisi); // the sidebar decides: "BPT" picked under SPBE listed nothing
				if (!sisi) return void (this.bpt_sisi = null);
				this.page.set_title(`Daftar ${jenis}`); // the DocType itself reads "BPT"
				this.bpt_sisi = jenis;
				nama(jenis);
				if (f && f.get_value() !== jenis) return f.set_value(jenis);
			});
		};
	},
};
// the gate row's name is its Kode: no second ID column; the title as its sidebar link says
frappe.listview_settings["SPBE"] = {
	hide_name_column: true,
	onload(lv) {
		lv.page.set_title("Gate SPBE");
		hapus_spbe.pasang(lv, hapus_spbe.gerbang);
	},
};
// A list's late refresh sets route_options to null after the next route is parsed, and the Sidebar's own "change"
// handler reads route_options.sidebar unguarded. Registered before the Sidebar exists, so this one runs first.
frappe.router.on("change", () => {
	if (!frappe.route_options) frappe.route_options = {};
});

// Frappe's ListFilter writes the active saved filter's name into the group button it looks up by its English label,
// "Saved Filters"; translated, it found nothing and threw on every filter clear (the x beside Filter). A hidden alias
// takes that write; the visible group keeps "Filter Tersimpan".
const add_inner_button = frappe.ui.Page.prototype.add_inner_button;
frappe.ui.Page.prototype.add_inner_button = function (label, action, group, ...rest) {
	const hasil = add_inner_button.call(this, label, action, group, ...rest);
	if (group && group === __("Saved Filters") && group !== "Saved Filters" && !this.inner_toolbar.find('[data-label="Saved%20Filters"]').length)
		this.inner_toolbar.append('<div class="inner-group-button" style="display:none" data-label="Saved%20Filters"><button>Saved Filters</button></div>');
	return hasil;
};

// Search bar: Frappe labels a list or report result with the English name it matched and highlighted, then the suffix
// ("Stock Entry Daftar"; recent pages "Retest Tabung List"). Rebuild them from the route in Indonesian order with the
// translated name ("Daftar Entri Persediaan"); the match highlight goes.
const sebut = (o) => {
	if (o.type === "New" && o.value) return { ...o, label: o.value }; // "New Stock Entry" → "Entri Persediaan Baru"
	const r = typeof o.route === "string" ? o.route.split("/") : o.route;
	if (!Array.isArray(r) || !r[1] || (o.type && !["List", "Report"].includes(o.type))) return o;
	const lap = r[0] === "query-report" || (r[0] === "List" && r[2] === "Report");
	if (!lap && (r[0] !== "List" || (r.length > 2 && r[2] !== "List"))) return o; // recent pages: List/<doctype>/List
	const n = __(lap ? r[3] || r[1] : r[1]), f = lap ? "{0} Report" : "{0} List";
	return { ...o, label: __(f, [n.bold()]), value: __(f, [n]) };
};
for (const m of ["get_doctypes", "get_reports", "get_recent_pages", "get_frequent_links"]) {
	const asli = frappe.search.utils[m];
	frappe.search.utils[m] = function (...a) {
		return (asli.apply(this, a) || []).map(sebut);
	};
}

// A click on a list value filters on it, but Frappe hands the filter the raw "5.04", which the Float control reads in
// the site's #.###,## format: 504, and the list goes empty. Rewrite it in the user's format first (capture phase,
// before ListView's handler; ListView loads lazily, so its prototype can't be patched here).
document.addEventListener(
	"click",
	(e) => {
		const a = e.target.closest?.(".filterable[data-filter]");
		if (!a || !window.cur_list || a.dataset.filter.includes("|")) return;
		const [f, op, ...v] = a.dataset.filter.split(",");
		const df = frappe.meta.get_docfield(cur_list.doctype, f);
		if (df && ["Float", "Currency", "Percent"].includes(df.fieldtype) && v.length == 1 && v[0] !== "")
			a.dataset.filter = [f, op, format_number(+v[0], null, df.precision || null)].join(","); // a string would be misread too
	},
	true
);

// One live chart per element. A report page draws each new chart into the same element without destroying the last,
// and the old chart's ResizeObserver then redraws into nodes that are gone ("removeChild … not a child of this node")
// when two chart reports are switched within about a second, e.g. Laporan's two (desk_crawl 2026-10-22).
if (frappe.Chart) {
	const terakhir = new WeakMap();
	frappe.Chart = class extends frappe.Chart {
		constructor(parent, ...args) {
			const el = typeof parent === "string" ? document.querySelector(parent) : parent;
			terakhir.get(el)?.destroy?.();
			super(parent, ...args); // frappe-charts returns the typed chart, which becomes `this`
			terakhir.set(el, this);
		}
	};
}
