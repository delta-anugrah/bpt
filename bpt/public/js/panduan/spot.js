// Panduan: where the light and its card go, plain geometry in the window's pixels. Ported from SPBE Gate's tablet
// (spbe-gate apps/web/src/lib/learn/spot.ts), so both products' guides look and move alike.
const GAP = 16; // between the light and the card
const EDGE = 10; // between the card and the window's edge
const SIDES = ["below", "above", "right", "left"];

const clamp = (v, min, max) => Math.min(Math.max(v, min), Math.max(min, max));

export const grow = (b, by) => ({ x: b.x - by, y: b.y - by, w: b.w + by * 2, h: b.h + by * 2 });

/** `b` closed onto its middle: 1 whole, 0 a point. */
export const shrink = (b, open) => ({
	x: b.x + (b.w * (1 - open)) / 2, y: b.y + (b.h * (1 - open)) / 2, w: b.w * open, h: b.h * open,
});

/** The part of `b` inside `view`. */
export function clip(b, view) {
	const x = Math.max(b.x, view.x);
	const y = Math.max(b.y, view.y);
	return {
		x, y,
		w: Math.max(0, Math.min(b.x + b.w, view.x + view.w) - x),
		h: Math.max(0, Math.min(b.y + b.h, view.y + view.h) - y),
	};
}

/** The room each side of the light has beyond what the card needs; below 0 it does not fit. */
function spare(light, card, view) {
	const need = GAP + EDGE;
	const tall = view.h - card.h - EDGE * 2;
	return {
		below: view.y + view.h - (light.y + light.h) - card.h - need,
		above: light.y - view.y - card.h - need,
		right: Math.min(tall, view.x + view.w - (light.x + light.w) - card.w - need),
		left: Math.min(tall, light.x - view.x - card.w - need),
	};
}

/** The card beside the light: the side it was on while that has room, else the first that has, else the roomiest. */
export function placeCard(light, card, view, was) {
	const midX = view.x + (view.w - card.w) / 2;
	if (!light) return { x: midX, y: Math.max(view.y + EDGE, view.y + (view.h - card.h) / 2), side: null, fits: true };
	const room = spare(light, card, view);
	const fitting = (was ? [was, ...SIDES] : SIDES).find((s) => room[s] >= 0);
	const side = fitting ?? SIDES.reduce((a, b) => (room[b] > room[a] ? b : a));
	const [x, y] = {
		below: [light.x + (light.w - card.w) / 2, light.y + light.h + GAP],
		above: [light.x + (light.w - card.w) / 2, light.y - card.h - GAP],
		right: [light.x + light.w + GAP, light.y + (light.h - card.h) / 2],
		left: [light.x - card.w - GAP, light.y + (light.h - card.h) / 2],
	}[side];
	return {
		x: clamp(x, view.x + EDGE, view.x + view.w - card.w - EDGE),
		y: clamp(y, view.y + EDGE, view.y + view.h - card.h - EDGE),
		side,
		fits: fitting !== undefined,
	};
}

/** How far to scroll (down is positive) so the light is in `view` with room for the card; 0: leave it. */
export function scrollBy(light, card, view) {
	const inView = light.y >= view.y && light.y + light.h <= view.y + view.h;
	if (inView && placeCard(light, card, view, null).fits) return 0;
	return light.y - (view.y + Math.max(EDGE, (view.h - (light.h + GAP + card.h + EDGE)) / 2));
}

/** The dimmed layer's outline: the window less a rounded hole (even-odd), so a press passes only through the hole. */
export function holePath(win, { x, y, w, h }, radius) {
	const all = `M0 0H${win.w}V${win.h}H0Z`;
	if (w <= 0 || h <= 0) return all;
	const r = Math.min(radius, w / 2, h / 2);
	const c = (dx, dy) => `a${r} ${r} 0 0 1 ${dx} ${dy}`;
	return `${all}M${x + r} ${y}h${w - r * 2}${c(r, r)}v${h - r * 2}${c(-r, r)}h${r * 2 - w}${c(-r, -r)}v${r * 2 - h}${c(r, -r)}Z`;
}

/** Slow, fast, slow: 0 to 1. */
export const ease = (t) => (t < 0.5 ? (t * 2) ** 3 / 2 : 1 - ((1 - t) * 2) ** 3 / 2);

const near = (a, b, by) => a.every((v, i) => Math.abs(v - (b[i] ?? v)) <= by);

/** Numbers that follow a moving goal: a small step at once (the page scrolling under the light), a leap eased over `ms`. */
export class Glide {
	from = null;
	goal = [];
	startedAt = 0;
	at = [];
	constructor(leap, ms) {
		this.leap = leap;
		this.ms = ms;
	}
	get moving() {
		return this.from !== null;
	}
	/** Put it somewhere at once (nothing is shown yet). */
	jump(to) {
		this.at = this.goal = to;
		this.from = null;
	}
	/** Where it is at `now` on its way to `to`, which may itself move meanwhile. */
	next(to, now) {
		if (!this.at.length) this.jump(to);
		if (!near(to, this.goal, this.leap)) {
			this.from = this.at; // a second leap starts again from where it is, so it never snaps
			this.startedAt = now;
		}
		this.goal = to;
		if (!this.from) return (this.at = to);
		const t = this.ms <= 0 ? 1 : (now - this.startedAt) / this.ms;
		if (t >= 1) {
			this.from = null;
			return (this.at = to);
		}
		const k = ease(Math.max(0, t));
		return (this.at = to.map((v, i) => this.from[i] + (v - this.from[i]) * k));
	}
}
