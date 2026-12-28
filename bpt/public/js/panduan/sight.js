// Panduan: reads the page for the light: where a part is, what is in sight, how far to scroll, whether the page is loaded.
import { clip, grow, scrollBy } from "./spot.js";

export const PAD = 6; // around the lit part
export const FAR = 24; // a move longer than this glides, a shorter one follows at once

export const boxOf = (el) => {
	const r = el.getBoundingClientRect();
	return { x: r.x, y: r.y, w: r.width, h: r.height };
};
export const sizeOf = (el) => ({ w: el.offsetWidth, h: el.offsetHeight });
export const list = (b) => [b.x, b.y, b.w, b.h];
export const unlist = ([x = 0, y = 0, w = 0, h = 0]) => ({ x, y, w, h });
export const far = (a, b) => list(a).some((v, i) => Math.abs(v - list(b)[i]) > FAR);

/** Drawn for the eye: has a size, is not hidden and not (still) see-through. */
export const visible = (el) => {
	if (!el?.isConnected || !el.checkVisibility({ visibilityProperty: true, opacityProperty: true })) return false;
	const { width, height } = el.getBoundingClientRect();
	return width > 1 && height > 1;
};

/** The first visible match; "host >>> inner" looks inside a shadow root (BPT Live, SPBE Live, the Asisten). */
export function find(target) {
	if (!target) return null;
	if (typeof target === "function") {
		const el = target();
		return visible(el) ? el : null;
	}
	const [first, ...inner] = target.split(">>>").map((s) => s.trim());
	let found = [...document.querySelectorAll(first)];
	for (const s of inner) found = found.flatMap((h) => [...(h.shadowRoot?.querySelectorAll(s) || [])]);
	return found.find(visible) ?? null;
}

/** The part of the window in sight: less an on-screen keyboard. */
export function sight() {
	const v = window.visualViewport;
	return v ? { x: v.offsetLeft, y: v.offsetTop, w: v.width, h: v.height } : { x: 0, y: 0, w: innerWidth, h: innerHeight };
}

/** A part of a wide table, brought into sight sideways first (the light scrolls up and down only). */
export const inTable = (css) => () => {
	const el = [...document.querySelectorAll(css)].find(visible);
	const box = el?.closest(".fio-gulir");
	if (box) {
		const [a, b] = [el.getBoundingClientRect(), box.getBoundingClientRect()];
		if (a.right > b.right) box.scrollLeft += a.right - b.right + 12;
		else if (a.left < b.left) box.scrollLeft -= b.left - a.left + 12;
	}
	return el;
};

const parent = (el) => el.parentElement || el.getRootNode().host || null;

function scrollerOf(el) {
	for (let at = parent(el); at && at !== document.body; at = parent(at)) {
		const { overflowY } = getComputedStyle(at);
		if ((overflowY === "auto" || overflowY === "scroll") && at.scrollHeight > at.clientHeight + 1) return at;
	}
	return document.documentElement;
}

const SEEN = 200; // px of an inner scroller that must be in sight before it is scrolled itself

// always in sight themselves, whatever scrolls under them
const STANDING = ".page-head, .modal-header, .modal-footer, .body-sidebar-bottom, .sidebar-header, #bpt-asisten";

/** Where a scroller has to be so that the part can be lit with its card beside it; null: fine as it is. */
export function scrollTo(el, card) {
	if (el.closest(STANDING)) return null;
	const scroller = scrollerOf(el);
	const inner = scroller !== document.documentElement;
	let view = inner ? clip(boxOf(scroller), sight()) : sight();
	// what stays on top while the rest scrolls under it: the page's or form's head, a table's own (sticky) one
	const page = [...document.querySelectorAll(el.closest(".modal") ? ".modal.show .modal-header" : ".page-head")].find(visible);
	// a table that scrolls inside a page that scrolls (a phone: it starts below the window): the page first
	if (inner && view.h < Math.min(SEEN, scroller.clientHeight)) {
		const outer = scrollerOf(scroller);
		const top = clampTop(outer, outer.scrollTop + scroller.getBoundingClientRect().top - (page?.getBoundingClientRect().bottom ?? 0) - PAD);
		if (Math.abs(top - outer.scrollTop) >= 2) return { scroller: outer, top };
	}
	const table = el.closest("tbody")?.parentElement.tHead?.rows[0]?.cells[0]; // its cells stick, not the row
	for (const head of [!el.closest(".body-sidebar") && page, table]) {
		if (!head || !visible(head)) continue;
		let { bottom, height } = head.getBoundingClientRect();
		if (head === table) bottom = Math.min(bottom, view.y + height); // still lower on the page: it scrolls along, up to the top
		if (bottom > view.y) view = clip({ ...view, y: bottom, h: view.y + view.h - bottom }, view);
	}
	// beside a menu or a form the card may stand outside it: only the part itself has to be in view
	const own = el.closest(".modal, .body-sidebar") ? { w: 0, h: 0 } : sizeOf(card);
	const by = scrollBy(grow(boxOf(el), PAD), own, view);
	const top = clampTop(scroller, scroller.scrollTop + by);
	return Math.abs(top - scroller.scrollTop) < 2 ? null : { scroller, top };
}
const clampTop = (s, top) => Math.min(Math.max(0, top), s.scrollHeight - s.clientHeight);

const LOADING = "#freeze.in, .bpt-memuat, .skeleton, .skeleton-item, .list-skeleton, .page-container .loading, .report-wrapper .loading-state";
const LOGO = [".bpt-live-host", ".spbe-live-host"]; // their opening logo covers the 3D while it is built
const SAYS = ".fio-kosong, .pesan"; // the pages' own "Memuat…" line

/** Whether the page is still fetching or drawing what it shows. */
export const loading = () =>
	document.readyState !== "complete" ||
	(window.frappe?.request?.ajax_count || 0) > 0 ||
	find(LOADING) !== null ||
	LOGO.some((host) => find(`${host} >>> .awan.tutup`)) ||
	[...document.querySelectorAll(SAYS)].some((el) => /^Memuat/.test(el.textContent.trim()) && visible(el));

/** Holds the lesson back while its screen loads: nothing of it shows, not even the shade (Abel 2026-12-25). */
const CALM = 300; // ms without any loading before a screen counts as loaded: one request often starts the next
const WAIT_LIT = 8000; // the part is there but the page keeps polling: go on after this
const WAIT_MAX = 30000;
export class LoadWait {
	from = null;
	free = null;
	constructor(layer) {
		this.layer = layer;
	}
	/** Whether to hold on at `now`; `there`: the part to light is already drawn. */
	holds(now, there) {
		if (loading()) this.free = null;
		else this.free ??= now;
		const ready = this.free !== null && now - this.free >= CALM;
		if (ready) this.from = null;
		else this.from ??= now;
		const wait = this.from !== null && now - this.from < (there ? WAIT_LIT : WAIT_MAX);
		this.layer.classList.toggle("wait", wait);
		return wait;
	}
}
