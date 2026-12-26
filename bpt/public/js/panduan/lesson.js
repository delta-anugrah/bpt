// Panduan: one mission over the real screen: its cards, its layer and what a hand may do beside it. stage.js moves the light.
import { find } from "./sight.js";
import { Stage } from "./stage.js";

const NOTHING = { target: null, done: null, open: false, optional: false };
const BURST_MS = 1000; // quick clicks on something else must not hit the card's "Keluar panduan" that came up there

/** The page the browser is on is the one the step is about. */
function onRoute({ route, query }) {
	if (!route) return true;
	const now = (frappe.get_route() || []).map((r) => String(r ?? "").toLowerCase());
	if (!route.every((r, i) => (now[i] ?? "") === String(r).toLowerCase())) return false;
	if (route[0] === "" && now[0]) return false;
	const at = new URLSearchParams(location.search);
	return Object.entries(query || {}).every(([k, v]) => [String(v), JSON.stringify(v)].includes(at.get(k)));
}

/** Holds the page still under the lesson: scroll, keys and presses only where it asks for them. */
function guard(layer, lit) {
	const held = new AbortController();
	const on = { capture: true, passive: false, signal: held.signal };
	const own = (e) => e.composedPath().some((el) => el.classList?.contains("bpt-tour-card"));
	const refuse = (e) => {
		e.preventDefault();
		e.stopPropagation();
	};
	const hold = (e) => own(e) || e.preventDefault();
	window.addEventListener("wheel", hold, on);
	window.addEventListener("touchmove", hold, on);
	// Desk's shortcuts (Ctrl+S, Escape closing a form, right ⌥ opening the Asisten) sleep while a mission runs
	const key = (e) => {
		e.stopPropagation();
		const act = e.key === "Enter" || e.key === " ";
		if (e.key === "Tab" || (act && (own(e) || lit(e)))) return;
		e.preventDefault();
	};
	for (const name of ["keydown", "keypress", "keyup"]) window.addEventListener(name, key, on);
	let last = -Infinity;
	const press = (e) => {
		const leave = e.composedPath().some((el) => el.classList?.contains("bpt-tour-leave"));
		const stray = leave && e.detail > 0 && e.timeStamp - last < BURST_MS;
		last = e.timeStamp;
		if (stray) refuse(e);
	};
	window.addEventListener("click", press, on);
	return held;
}

const button = (text, cls, onclick) => {
	const b = document.createElement("button");
	b.type = "button";
	b.className = `btn btn-sm ${cls}`;
	b.textContent = text;
	b.addEventListener("click", onclick);
	return b;
};
const words = (title, body) => {
	const h = document.createElement("h2");
	h.textContent = title;
	const p = document.createElement("p");
	p.innerHTML = body; // our own constants only (missions*.js), never a record's text
	return [h, p];
};

/** Runs `mission` with its context `c`. hooks: {onEnd, onList, onOpen(mission), following}. Returns {stop}. */
export function run(mission, c, { onEnd, onList, onOpen, following }) {
	const steps = mission.steps(c).flat(Infinity).filter(Boolean);
	const absent = new Set(); // optional steps passed over: "Langkah 2 dari 9" counts only what is shown
	let page = { kind: "step", at: 0 };
	let coming = page;

	const layer = document.createElement("div");
	layer.className = "bpt-tour wait";
	layer.popover = "manual"; // the top layer: over Desk's forms and menus
	layer.innerHTML = `<div class="bpt-tour-parts"><div class="bpt-tour-shade" aria-hidden="true"></div><div class="bpt-tour-block" aria-hidden="true"></div>
		<div class="bpt-tour-ring" aria-hidden="true"></div><section class="bpt-tour-card" role="dialog" aria-live="polite" data-shown="false"></section></div>`;
	const [shade, block, ring, card] = layer.firstElementChild.children;
	// a press on the lesson is none on the page: an open menu stays open, a form does not take the focus back
	for (const name of ["click", "mousedown", "mouseup", "pointerdown", "touchstart", "focusin"])
		layer.addEventListener(name, (e) => e.stopPropagation());
	for (const el of [shade, block])
		el.addEventListener("click", () => {
			ring.replaceChildren(document.createElement("span")); // a press beside the light: it pulses once
		});

	const stepAt = (p) => (p.kind === "step" ? steps[p.at] : undefined);
	const sceneOf = (p) => {
		const step = stepAt(p);
		if (!step) return NOTHING;
		const there = (sel) => sel && (() => (onRoute(step) ? find(sel) : null));
		// a centred card of a page waits for that page too
		const target = step.target ? there(step.target) : null;
		return { target, done: step.done || null, open: step.act === "tap", optional: !!step.optional, ready: () => onRoute(step) };
	};
	const enter = (p) => {
		const step = stepAt(p);
		if (!step) {
			tidy();
			if (p.kind === "end") onEnd(mission);
			return;
		}
		if (step.route && !onRoute(step)) {
			frappe.route_options = step.query ? { ...step.query } : null;
			frappe.set_route(...step.route);
		}
	};
	const turn = (to) => {
		if (coming !== page) return; // the card is already leaving
		stepAt(page)?.leave?.();
		coming = to;
		stage.next(sceneOf(to));
	};
	const skip = () => {
		if (coming === page) absent.add(page.at);
		forward();
	};
	const forward = () => {
		if (page.kind !== "step") return;
		const at = page.at + 1;
		turn(at < steps.length ? { kind: "step", at } : { kind: "end" });
	};

	const draw = () => {
		const acts = document.createElement("div");
		acts.className = "bpt-tour-acts";
		const step = stepAt(page);
		if (step) {
			const head = document.createElement("div");
			head.className = "bpt-tour-head";
			const nth = page.at + 1 - absent.size;
			const of = steps.length - absent.size;
			for (const t of [mission.title, `Langkah ${nth} dari ${of}`]) head.append(Object.assign(document.createElement("span"), { textContent: t }));
			const bar = Object.assign(document.createElement("progress"), { max: of, value: nth, ariaHidden: "true" });
			acts.append(button("Keluar panduan", "btn-link bpt-tour-leave", leave));
			if (step.act === "tap") acts.append(Object.assign(document.createElement("span"), { className: "bpt-tour-ask", textContent: "Tekan yang menyala" }));
			else acts.append(button("Lanjut", "btn-primary utama", forward));
			card.replaceChildren(head, bar, ...words(step.title, step.body), acts);
		} else if (page.kind === "end") {
			acts.append(button("Daftar misi", following ? "btn-default" : "btn-primary utama", leave));
			if (following) acts.append(button(`Lanjut: ${following.title}`, "btn-primary utama", () => go(following)));
			const done = typeof mission.done === "function" ? mission.done(c) : mission.done;
			card.replaceChildren(...words("Misi selesai", done), acts);
		} else {
			acts.append(button("Daftar misi", "btn-default", leave), button("Ulangi misi", "btn-primary utama", () => go(mission)));
			card.replaceChildren(...words("Panduan terhenti", "Bagian layar yang mau ditunjukkan tidak muncul. Ulangi misi ini dari awal, tidak ada data yang berubah."), acts);
		}
		card.setAttribute("aria-label", mission.title);
		card.dataset.kind = page.kind;
		card.dataset.step = step?.id || "";
	};

	/** Leave Desk as it was: forms and menus the mission opened go away, unsaved. */
	const tidy = () => {
		$(".modal.show").modal("hide");
		if (frappe.is_mobile() && frappe.app.sidebar?.sidebar_expanded) frappe.app.sidebar.close();
	};
	const stop = () => {
		stepAt(page)?.leave?.();
		held.abort();
		stage.stop();
		layer.remove();
		delete document.documentElement.dataset.tour;
		tidy();
	};
	const leave = () => {
		stop();
		onList();
	};
	const go = (m) => {
		stop();
		onOpen(m);
	};

	document.body.append(layer);
	layer.showPopover();
	document.documentElement.dataset.tour = mission.id;
	draw();
	enter(page);
	const stage = new Stage({ layer, shade, block, ring, card }, sceneOf(page), {
		swap: () => {
			page = coming;
			draw();
			enter(page);
		},
		met: forward,
		skip,
		lost: () => {
			coming = { kind: "lost" };
		},
	});
	const lit = (e) => stage.live && e.composedPath().includes(stage.shown);
	const held = guard(layer, lit);
	window.addEventListener("click", (e) => {
		const step = stepAt(page);
		if (step?.act === "tap" && !step.done && lit(e)) forward();
	}, { capture: true, signal: held.signal });
	return { stop };
}
