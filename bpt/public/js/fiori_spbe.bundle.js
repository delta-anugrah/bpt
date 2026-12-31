// SPBE screens in the look of SAP Fiori Horizon (Abel 2026-12-19: Pertamina's people use mySAP every day). This only
// sets `body.bpt-fiori` while an SPBE screen is open; the look itself is fiori_*.bundle.css. An SPBE screen is one of
// the SPBE pages, or any route opened under one of the SPBE sidebars (Plant Floor, Workstation and Downtime lists under
// SPBE's sidebar). Since 2026-12-20 the BPT screens too (Abel: "supaya sama seperti di SPBE"): Dasbor Proses
// and every route under the BPT, Laporan, Alokasi, Stasiun (Manufacturing) and Persediaan (Stock) sidebars; since 2026-12-25 the
// Developer sidebar and its pages (Abel), since 2026-12-26 the two Pengguna screens. Desk home and BPT Live keep their own.
frappe.provide("bpt.fiori");

const HALAMAN = ["spbe-live", "dokumen-spa-lo", "master-spbe", "data-kendaraan", "kejadian-gate", "wajah-gagal", "laporan-spbe", "dasbor-proses", "cctv-gate",
	"pantau-spbe", "bengkel", "uji-model", "setelan-akses", "kunci-api", "pengguna-pertamina", "pengguna-bengkel"];
const SIDEBAR = ["SPBE", "BPT", "Laporan", "Alokasi", "Manufacturing", "Stock", "Developer"];

bpt.fiori.aktif = function () {
	const r = frappe.get_route?.() || [];
	if (HALAMAN.includes(r[0])) return true;
	if (!r.length || ["", "desktop", "bpt-live"].includes(r[0])) return false; // Desk home holds both sides' tiles; BPT Live keeps its own dark 3D look (its panels are not in a shadow root)
	return SIDEBAR.includes(frappe.app?.sidebar?.sidebar_title);
};

function terapkan() {
	document.body.classList.toggle("bpt-fiori", !!bpt.fiori.aktif());
}
// the sidebar is set up after the route changes, so look again once it has settled
frappe.router.on("change", () => {
	terapkan();
	setTimeout(terapkan, 150);
	setTimeout(terapkan, 600);
});
$(document).on("page-change app_ready", terapkan);
$(terapkan);

/** The page header card (title, one muted line under it) for a page built from DOM nodes: the Developer pages. */
bpt.fiori.kepala = function (judul, teks) {
	const k = $('<div class="fio-kepala"><div><h2 class="fio-judul"></h2><div class="fio-subjudul"></div></div></div>');
	k.find(".fio-judul").text(judul);
	k.find(".fio-subjudul").text(teks);
	return k[0];
};

// Every field in a dialog on an SPBE screen gets a placeholder when its code gave none (Abel 2026-12-20): "Pilih …"
// for a choice, "Ketik …" for typing, from its label without the "(boleh kosong)" note. A Select shows it while empty.
const KATA = { Select: "Pilih", Link: "Cari", "Small Text": "Tulis", Text: "Tulis" };
const WAKTU = { Date: "Pilih tanggal", Datetime: "Pilih tanggal dan jam", Time: "Pilih jam" };
const KETIK = ["Data", "Int", "Float", "Currency", "Small Text", "Text", "Password"];
bpt.fiori.placeholder = function (df) {
	if (df.placeholder || !df.label || df.read_only) return;
	if (WAKTU[df.fieldtype]) return void (df.placeholder = WAKTU[df.fieldtype]);
	if (!(df.fieldtype in KATA) && !KETIK.includes(df.fieldtype)) return;
	let nama = df.label.replace(/\s*\(.*?\)\s*/g, " ").trim();
	if (/^[A-Z][a-z]/.test(nama)) nama = nama[0].toLowerCase() + nama.slice(1); // keep SPBE, MOR, RFID as written
	df.placeholder = frappe.utils.escape_html(`${KATA[df.fieldtype] || "Ketik"} ${nama}`);
};
const make = frappe.ui.FieldGroup.prototype.make;
frappe.ui.FieldGroup.prototype.make = function (...a) {
	if (bpt.fiori.aktif()) (this.fields || []).forEach(bpt.fiori.placeholder);
	return make.apply(this, a);
};

// One dropdown for every select on an SPBE screen (Abel 2026-12-20): a rounded list with a search box on top
// (`.fio-pilihan`, fiori_dasar.bundle.css). The native select stays in the page and keeps its value and change event;
// only its list is replaced. Touch screens keep the native list, which phones draw well.
let terbuka = null; // { sel, el }

function tutup(fokus) {
	if (!terbuka) return;
	const { sel, el } = terbuka;
	terbuka = null;
	el.remove();
	if (fokus) sel.focus();
}

function bisa(sel) {
	return (
		sel instanceof HTMLSelectElement &&
		sel.classList.contains("form-control") &&
		!sel.disabled &&
		!sel.multiple &&
		sel.size <= 1 &&
		!sel.closest(".grid-body") &&
		document.body.classList.contains("bpt-fiori") &&
		!matchMedia("(hover: none)").matches
	);
}

function letakkan(sel, el) {
	const r = sel.getBoundingClientRect();
	const lebar = Math.max(r.width, 192);
	el.style.width = `${lebar}px`;
	el.style.left = `${Math.max(8, Math.min(r.left, innerWidth - lebar - 8))}px`;
	const tinggi = el.offsetHeight;
	const bawah = innerHeight - r.bottom - 8;
	el.style.top = `${bawah >= tinggi || bawah >= r.top ? r.bottom + 4 : Math.max(8, r.top - tinggi - 4)}px`;
}

function buka(sel) {
	tutup();
	const el = document.createElement("div");
	el.className = "fio-pilihan";
	el.innerHTML = '<input class="fio-pilihan-cari" type="text" placeholder="Cari..." aria-label="Cari pilihan"><ul role="listbox"></ul>';
	const cari = el.firstChild;
	const ul = el.lastChild;
	let baris = [];
	let aktif = -1;

	const tandai = (i) => {
		ul.children[aktif]?.classList.remove("aktif");
		aktif = i;
		const li = ul.children[i];
		if (li && baris[i]) {
			li.classList.add("aktif");
			li.scrollIntoView({ block: "nearest" });
		}
	};
	const pilih = (o) => {
		if (!o || o.disabled) return;
		if (sel.value !== o.value) {
			sel.value = o.value;
			sel.dispatchEvent(new Event("change", { bubbles: true }));
			$(sel).trigger("select-change"); // Frappe hides a Select's placeholder on this
		}
		tutup(true);
	};
	const gambar = () => {
		const kata = cari.value.trim().toLowerCase();
		baris = [...sel.options].filter((o) => !o.hidden && o.text.toLowerCase().includes(kata));
		ul.textContent = "";
		aktif = -1;
		for (const o of baris) {
			const li = document.createElement("li");
			li.setAttribute("role", "option");
			li.setAttribute("aria-selected", o.selected);
			li.textContent = o.text.trim() || "–";
			li.classList.toggle("dipilih", o.selected);
			li.classList.toggle("mati", o.disabled);
			li.classList.toggle("tanpa-nilai", !o.text.trim());
			li.addEventListener("mousedown", (e) => e.preventDefault()); // keep the focus in the search box
			li.addEventListener("click", () => pilih(o));
			ul.appendChild(li);
		}
		if (!baris.length) ul.innerHTML = '<li class="kosong">Tidak ada hasil</li>';
		tandai(Math.max(0, baris.findIndex((o) => o.selected)));
	};

	cari.addEventListener("input", gambar);
	cari.addEventListener("keydown", (e) => {
		if (e.key === "ArrowDown" || e.key === "ArrowUp") {
			e.preventDefault();
			if (baris.length) tandai((aktif + (e.key === "ArrowDown" ? 1 : -1) + baris.length) % baris.length);
		} else if (e.key === "Enter") {
			e.preventDefault();
			e.stopPropagation(); // pick, never the dialog's primary action
			pilih(baris[aktif]);
		} else if (e.key === "Escape") {
			e.preventDefault();
			e.stopPropagation(); // close the list, not the dialog under it
			tutup(true);
		} else if (e.key === "Tab") {
			tutup(true);
		}
	});

	// inside a dialog, or Bootstrap's focus trap would take the focus back from the search box
	(sel.closest(".modal") || document.body).appendChild(el);
	terbuka = { sel, el };
	gambar();
	letakkan(sel, el);
	cari.focus();
}

document.addEventListener(
	"mousedown",
	(e) => {
		if (terbuka?.el.contains(e.target)) return;
		const sel = e.target;
		if (bisa(sel)) {
			e.preventDefault(); // no native list
			if (terbuka?.sel === sel) tutup(true);
			else {
				sel.focus();
				buka(sel);
			}
			return;
		}
		tutup();
	},
	true
);
document.addEventListener(
	"keydown",
	(e) => {
		// Escape closes the open list and nothing under it (Frappe's and Bootstrap's own handlers close the dialog)
		if (terbuka && e.key === "Escape") {
			e.preventDefault();
			e.stopPropagation();
			return tutup(true);
		}
		if (!terbuka && bisa(e.target) && [" ", "Enter", "ArrowDown", "ArrowUp"].includes(e.key) && !e.ctrlKey && !e.metaKey) {
			e.preventDefault();
			buka(e.target);
		}
	},
	true
);
// the list sits fixed over the page: close it when the page under it moves
addEventListener("scroll", (e) => terbuka && !terbuka.el.contains(e.target) && tutup(), true);
addEventListener("resize", () => tutup());
frappe.router.on("change", () => tutup());
$(document).on("hide.bs.modal", () => tutup());

// A script report's table fills its card (Abel 2026-12-26): Frappe keeps each column's fixed width and leaves the rest
// blank. The spare width goes to the columns in proportion. Not the table's own "fluid" layout: that one also squeezes
// the columns on a phone and turns the sideways scroll off.
function penuhi(dt) {
	const kolom = dt.getColumns().filter((k) => k.resizable && k.width);
	const badan = dt.bodyScrollable;
	const ruang = dt.datatableWrapper.clientWidth - (badan.offsetWidth - badan.clientWidth); // minus its scrollbar
	if (ruang <= 0 || !kolom.length) return; // hidden: the observer calls again once it shows
	for (const k of kolom) k.width = k.bpt_asal = k.bpt_asal || k.width;
	dt.style.refreshColumnWidth();
	const sel = dt.header.querySelector(".dt-row-header")?.children;
	if (!sel?.length) return;
	const sisa = Math.floor(ruang - (sel[sel.length - 1].getBoundingClientRect().right - sel[0].getBoundingClientRect().left));
	if (sisa > 0) {
		const jumlah = kolom.reduce((a, k) => a + k.bpt_asal, 0);
		let bagi = 0;
		for (const k of kolom) {
			const tambah = Math.floor((sisa * k.bpt_asal) / jumlah);
			k.width += tambah;
			bagi += tambah;
		}
		kolom[kolom.length - 1].width += sisa - bagi; // the rounding
		dt.style.refreshColumnWidth();
	}
	dt.style.setBodyStyle();
	// it leaves 10 px for a scrollbar; a Windows one is wider and the table would slide a few px sideways
	if (sisa > 0) badan.style.width = `${dt.datatableWrapper.clientWidth}px`;
}
const gambarTabel = frappe.views.QueryReport.prototype.render_datatable;
frappe.views.QueryReport.prototype.render_datatable = function (...a) {
	const hasil = gambarTabel.apply(this, a);
	const dt = this.datatable;
	if (!dt?.datatableWrapper) return hasil;
	penuhi(dt);
	if (!dt.bpt_amati) {
		// the window or the sidebar changed the width (only the width: penuhi itself changes the height)
		let lebar = dt.datatableWrapper.clientWidth;
		dt.bpt_amati = new ResizeObserver(() => {
			const kini = dt.datatableWrapper.clientWidth;
			if (kini === lebar) return;
			lebar = kini;
			penuhi(dt);
		});
		dt.bpt_amati.observe(dt.datatableWrapper);
	}
	return hasil;
};
