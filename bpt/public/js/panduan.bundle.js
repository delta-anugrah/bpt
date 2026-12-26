// Panduan (Abel 2026-12-26): a tutorial on the real screens, a light on one part at a time with a short card beside it,
// as on SPBE Gate's tablet. Every account gets the missions of the screens it may open (panduan/missions.js). Ways in:
// a card on Desk's home until it is used or put away, a button beside the greeting, a link at the foot of the sidebar.
import { context, mine } from "./panduan/missions.js";
import { run } from "./panduan/lesson.js";

frappe.provide("bpt.panduan");

// shortcut: kept in this browser, not in the database; move it to the User once people switch computers often
const KEY = () => `bpt-panduan:${frappe.session.user}`;
const SEEN = "seen";
const words = () => {
	try {
		return (localStorage.getItem(KEY()) || "").split(",").filter(Boolean);
	} catch {
		return []; // storage blocked: the guide still works, it just forgets
	}
};
const add = (word) => {
	if (words().includes(word)) return;
	try {
		localStorage.setItem(KEY(), [...words(), word].join(","));
	} catch {}
};

let running = null;
let dialog = null;
const esc = frappe.utils.escape_html;

function start(mission) {
	dialog?.hide();
	running?.stop();
	add(SEEN);
	$(".bpt-panduan-ajak").remove();
	const missions = mine();
	running = run(mission, context(), {
		following: missions[missions.indexOf(mission) + 1] || null,
		onEnd: (m) => add(m.id),
		onList: () => {
			running = null;
			open(mission.group);
		},
		onOpen: start,
	});
}

/** The mission list, a group to open and close per product. Open at first: `from` (the group just practised), the group of
    the next mission, and an account's only group beside Kenalan. */
function open(from) {
	const missions = mine();
	const done = words();
	const next = missions.find((m) => !done.includes(m.id));
	const groups = [...new Set(missions.map((m) => m.group))];
	const row = (m) => {
		const finished = done.includes(m.id);
		return `<li ${finished ? "data-done" : ""}><span class="nomor">${finished ? "✓" : missions.indexOf(m) + 1}</span>
			<div><div class="judul">${esc(m.title)}</div><div class="guna">${esc(m.about)}</div></div>
			<button type="button" class="btn btn-sm ${m === next ? "btn-primary" : "btn-default"}" data-misi="${m.id}"
				aria-label="${finished ? "Ulangi" : "Mulai"}: ${esc(m.title)}">${finished ? "Ulangi" : "Mulai"}</button></li>`;
	};
	const group = (g) => {
		const inside = missions.filter((m) => m.group === g);
		const shown = g === from || g === next?.group || (groups.length === 2 && g === groups[1]);
		return `<details ${shown ? "open" : ""}><summary><span class="grup">${esc(g)}</span>
			<span class="hitung">${inside.filter((m) => done.includes(m.id)).length} dari ${inside.length} selesai</span>
			${frappe.utils.icon("chevron-down", "sm", "", "", "current-color", true)}</summary><ol>${inside.map(row).join("")}</ol></details>`;
	};
	dialog?.$wrapper.remove();
	// no fade: Bootstrap ignores a hide while a dialog fades in, and a quick "Mulai" left the list over the lesson
	dialog = new frappe.ui.Dialog({ title: "Panduan", animate: false, fields: [{ fieldtype: "HTML", fieldname: "isi" }] });
	const isi = dialog.fields_dict.isi.$wrapper.addClass("bpt-panduan");
	isi.html(`<p class="pengantar">Belajar memakai BPT Auto langsung di layarnya. Kerjakan dari nomor 1. Tidak ada data yang berubah.</p>
		<div class="maju">${missions.filter((m) => done.includes(m.id)).length} dari ${missions.length} misi selesai</div>
		${groups.map(group).join("")}`);
	isi.on("click", "[data-misi]", (e) => start(missions.find((m) => m.id === e.currentTarget.dataset.misi)));
	dialog.show();
}
Object.assign(bpt.panduan, { open, start: (id) => start(mine().find((m) => m.id === id)), missions: () => mine().map((m) => m.id) });

const button = (text, cls, onclick) => $(`<button type="button" class="btn btn-sm ${cls}"></button>`).text(text).on("click", onclick);

$(document).on("desktop_screen", (e, { desktop }) => {
	const sapa = desktop?.edit_mode ? null : desktop?.wrapper?.find(".bpt-sapa");
	if (!sapa?.length) return;
	button("Panduan", "btn-default bpt-panduan-buka", () => open()).appendTo(sapa);
	if (words().length) return;
	const ajak = $(`<div class="bpt-panduan-ajak"><div><b>Baru pertama kali di sini?</b>
		<span>Ikuti panduan singkat, langsung di layarnya. Tidak ada data yang berubah.</span></div></div>`);
	ajak.append(
		button("Nanti saja", "btn-default", () => {
			add(SEEN);
			ajak.remove();
		}),
		button("Mulai", "btn-primary", () => start(mine()[0])),
	).appendTo(sapa);
});

const make_dom = frappe.ui.Sidebar.prototype.make_dom;
frappe.ui.Sidebar.prototype.make_dom = function () {
	make_dom.call(this);
	$(`<button type="button" class="bpt-panduan-link" title="Panduan">${frappe.utils.icon("book-open", "sm", "", "", "current-color", true)}<span>Panduan</span></button>`)
		.on("click", () => open())
		.prependTo(this.wrapper.find(".body-sidebar-bottom"));
};
