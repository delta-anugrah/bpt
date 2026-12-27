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
	if (dialog) dialog.at_once = true; // the lesson starts now, it does not wait for the list to fade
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

const still = () => matchMedia("(prefers-reduced-motion: reduce)").matches || !Element.prototype.animate;

/** A group opens and closes by growing and shrinking; a press halfway turns it around from where it is. */
function fold(e) {
	const box = e.currentTarget.parentElement, list = box.querySelector("ol");
	if (still()) return; // the browser's own jump
	e.preventDefault();
	const opening = !box.open || box.classList.contains("closing");
	const from = box.open ? list.getBoundingClientRect().height : 0;
	box.open = true;
	box.classList.toggle("closing", !opening);
	list.getAnimations().forEach((a) => a.cancel());
	const full = list.offsetHeight;
	const to = opening ? full : 0;
	list.animate(
		[{ height: `${from}px`, opacity: from / full, overflow: "hidden" }, { height: `${to}px`, opacity: to / full, overflow: "hidden" }],
		{ duration: 240, easing: "cubic-bezier(0.2, 0, 0, 1)" },
	).onfinish = () => {
		if (opening) return;
		box.open = false;
		box.classList.remove("closing");
	};
}

/** The dialog's way out: held for a short fade, then closed for real. */
function leave(e) {
	const d = dialog;
	if (e.target !== d.$wrapper[0] || d.at_once || still()) return;
	e.preventDefault();
	d.at_once = true; // the second call, and an impatient second press, close it
	d.$wrapper.addClass("leaving");
	setTimeout(() => d.hide(), 150);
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
	// no Bootstrap fade: it ignores a hide while a dialog fades in, and a quick "Mulai" left the list over the lesson.
	// The CSS plays the way in, `leave` the way out
	dialog = new frappe.ui.Dialog({ title: "Panduan", animate: false, fields: [{ fieldtype: "HTML", fieldname: "isi" }] });
	const isi = dialog.fields_dict.isi.$wrapper.addClass("bpt-panduan");
	isi.html(`<p class="pengantar">Belajar memakai BPT Auto langsung di layarnya. Kerjakan dari nomor 1. Tidak ada data yang berubah.</p>
		<div class="maju">${missions.filter((m) => done.includes(m.id)).length} dari ${missions.length} misi selesai</div>
		${groups.map(group).join("")}`);
	dialog.$wrapper.addClass("bpt-panduan-dialog").on("hide.bs.modal", leave);
	isi.on("click", "summary", fold);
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
