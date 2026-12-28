// Panduan: moves the light and its card, frame by frame: the card fades out, the page loads and scrolls, the light
// glides, the card fades in. Nothing on screen jumps, and nothing shows before the page has loaded and the lit part
// stands still. Ported from SPBE Gate's stage.ts.
import { clip, ease, Glide, grow, holePath, placeCard, shrink } from "./spot.js";
import { boxOf, FAR, far, find, list, LoadWait, PAD, scrollTo, sight, sizeOf, unlist, visible } from "./sight.js";

const RADIUS = 12;
const FADE_MS = 160; // the card in or out
const OPEN_MS = 280; // the light open or shut
const GLIDE_MS = 450;
const SCROLL_MS = 360;
const STILL_FRAMES = 6; // the lit part has stopped moving: the menu or form has finished opening
const LOST_MS = 20000; // the page is loaded and the part still is not there: a 3D screen draws long after its requests
const SKIP_MS = 1200; // the same for a part that may be missing (an empty list)
const FRESH_MS = 4000; // no part is given up for missing this soon after a new screen: its first request may be late
const SETTLE_MS = 400; // out of place this long: scroll again
const MAX_SCROLLS = 3; // per step
const FRAME_MS = 32; // the most one frame may move things on: a busy PC shows it slower, never in leaps

export class Stage {
	phase = "out";
	since = 0;
	clock = 0; // runs with the frames shown, not with the wall
	last = 0;
	shown = null; // what the light is on
	side = null;
	box = { x: 0, y: 0, w: 0, h: 0 };
	openness = 0; // of the light: 0 shut, 1 open
	shade = 0; // of the card: 0 out of sight, 1 in full
	still = 0;
	before = null;
	scrolls = 0;
	scroll = null;
	url = "";
	routed = -FRESH_MS; // when the screen last changed
	missing = 0;
	misplaced = 0;
	reached = false; // this step's part has been lit
	at = [0, 0];

	/** parts: {layer, shade, block, ring, card}; scene: {target, done, open, optional, ready}; watcher: {swap, met, lost, skip}. */
	constructor(parts, scene, watcher) {
		Object.assign(this, { parts, scene, watcher });
		const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
		this.calm = calm;
		this.load = new LoadWait(parts.layer);
		this.light = new Glide(FAR, calm ? 0 : GLIDE_MS);
		this.place = new Glide(FAR, calm ? 0 : GLIDE_MS);
		this.fade = calm ? 1 : FADE_MS;
		this.open = calm ? 1 : OPEN_MS;
		const run = (now) => {
			this.frame = requestAnimationFrame(run);
			this.tick(now);
		};
		this.frame = requestAnimationFrame((now) => {
			this.last = now;
			this.go("find", 0);
			run(now);
		});
	}

	stop() {
		cancelAnimationFrame(this.frame);
	}

	/** The next step: the card leaves first, `swap` puts its new words in. */
	next(scene) {
		this.scene = scene;
		this.go("out", this.clock);
	}

	/** Whether a press may reach the page: the light rests on something to press and it is still there. */
	get live() {
		return this.phase === "on" && this.scene.open && this.shown !== null && find(this.scene.target) === this.shown;
	}

	go(phase, now) {
		Object.assign(this, { phase, since: now, still: 0, before: null, missing: 0, misplaced: 0 });
	}

	tick(at) {
		const step = Math.min(at - this.last, FRAME_MS);
		this.last = at;
		const now = (this.clock += step);
		if (this.url !== location.href) Object.assign(this, { url: location.href, routed: this.url ? now : this.routed });
		if (this.phase === "find") this.seek(now);
		else this[`do_${this.phase}`](now);
		this.draw(now, step);
	}

	/** Nothing of the lesson shows, not even its shade, until the page has loaded and has drawn the part to light. */
	seek(now) {
		const there = find(this.scene.target) !== null;
		if (this.load.holds(now, there)) this.since = now;
		else this.do_find(now);
		const awaited = this.scene.target && !this.scene.optional && !there && !this.reached;
		if (this.phase === "find" && awaited) this.parts.layer.classList.add("wait");
	}

	do_out(now) {
		if (this.shade > 0) return; // the card is still in sight
		this.scrolls = 0;
		this.reached = false;
		this.watcher.swap();
		this.go("find", now);
	}

	do_find(now) {
		const el = find(this.scene.target);
		if (el === null) return this.seekNothing(now);
		if (!this.rests(el)) return;
		const to = this.scrolls < MAX_SCROLLS ? scrollTo(el, this.parts.card) : null;
		if (to !== null) {
			this.scrolls += 1;
			this.scroll = { ...to, from: to.scroller.scrollTop };
			return this.go("shut", now);
		}
		if (el !== this.shown && this.openness > 0 && this.openness < 1) return; // it closes over the last part first
		this.shown = el;
		this.go("glide", now);
	}

	/** Nothing to light: none is asked for, the step got done as its part went, it may be missing, or it is lost. */
	seekNothing(now) {
		if (this.reached && this.judge()) return;
		const gone = now - this.since;
		if (!this.scene.target && (this.scene.ready?.() ?? true)) return this.go("glide", now);
		if (this.scene.optional && !this.reached && gone > SKIP_MS && now - this.routed > FRESH_MS) this.watcher.skip();
		else if (gone > LOST_MS) this.lose();
	}

	rests(el) {
		const box = boxOf(el);
		const was = this.before;
		this.before = box;
		const moved = was === null || list(box).some((v, i) => Math.abs(v - list(was)[i]) > 0.5);
		this.still = moved ? 0 : this.still + 1;
		return this.still >= STILL_FRAMES;
	}

	do_shut(now) {
		if (this.openness === 0) this.go("scroll", now);
	}

	do_scroll(now) {
		const s = this.scroll;
		if (s === null) return this.go("find", now);
		const t = this.calm ? 1 : Math.min(1, (now - this.since) / SCROLL_MS);
		s.scroller.scrollTop = s.from + (s.top - s.from) * ease(t);
		if (t < 1) return;
		this.scroll = null;
		this.go("find", now);
	}

	do_glide(now) {
		const el = find(this.scene.target);
		if (el !== this.shown && (el !== null || this.scene.target)) return this.go("find", now); // drawn anew on the way
		const there = el === null ? this.openness === 0 : this.openness === 1;
		if (!there || this.light.moving || this.shade > 0) return;
		this.reached = true;
		this.go("on", now);
	}

	/** Whether the step's `done` now holds and moved the lesson on. */
	judge() {
		if (!this.scene.done || find(this.scene.done) === null) return false;
		this.watcher.met();
		return true;
	}

	do_on(now) {
		if (this.judge() || !this.scene.target) return;
		const el = find(this.scene.target);
		if (el === null) {
			if (this.missing === 0) this.missing = now;
			if (now - this.missing > SETTLE_MS) this.go("find", now);
			return;
		}
		this.shown = el; // drawn anew by the page: the light follows it
		this.missing = 0;
		// a longer page or a resized window pushed it out of place: once it rests, put it right
		if (this.scrolls >= MAX_SCROLLS || scrollTo(el, this.parts.card) === null) this.misplaced = 0;
		else if (this.misplaced === 0) this.misplaced = now;
		else if (now - this.misplaced > SETTLE_MS) this.go("find", now);
	}

	get spot() {
		const light = this.scene.target && this.shown ? this.cardLight(this.shown) : null;
		return placeCard(light, sizeOf(this.parts.card), sight(), this.side);
	}

	lose() {
		this.scene = {};
		this.shown = null;
		this.watcher.lost();
		this.go("out", this.clock);
	}

	draw(now, step) {
		const toward = (from, on, ms) => Math.min(1, Math.max(0, from + (on ? step : -step) / ms));
		const lit = this.followLight(now, step / this.open);
		this.openness = toward(this.openness, lit, this.open);
		this.shade = toward(this.shade, this.phase === "on", this.fade);
		this.drawLight();
		this.drawCard(now);
	}

	/** The light's box on its way to the lit part; whether it should be open. */
	followLight(now, by) {
		const el = this.shown;
		if (!visible(el) || this.leaving(el)) return false;
		const goal = list(this.goal(el));
		if (this.openness <= by) this.light.jump(goal);
		this.box = unlist(this.light.next(goal, now));
		if (this.phase === "shut" || this.phase === "scroll") return false;
		return this.phase === "out" || this.phase === "find" || find(this.scene.target) === el;
	}

	/** Pressed and sliding away, or no longer asked for: the light closes where it is, it does not chase. */
	leaving(el) {
		return (this.phase === "out" || find(this.scene.target) !== el) && (this.openness < 1 || far(this.goal(el), this.box));
	}

	goal(el) {
		return clip(grow(boxOf(el), PAD), sight());
	}

	cardLight(el) {
		return visible(el) ? this.goal(el) : this.box;
	}

	drawLight() {
		const { shade, ring, block } = this.parts;
		const hole = shrink(this.box, this.openness);
		shade.style.clipPath = `path(evenodd, "${holePath({ w: innerWidth, h: innerHeight }, hole, RADIUS)}")`;
		ring.style.transform = `translate(${hole.x}px, ${hole.y}px)`;
		ring.style.width = `${hole.w}px`;
		ring.style.height = `${hole.h}px`;
		ring.style.opacity = String(this.openness);
		ring.classList.toggle("press", this.live);
		block.style.display = this.live ? "none" : "block";
	}

	drawCard(now) {
		const { card } = this.parts;
		const { spot } = this;
		// out of sight it goes straight to its place; in sight it follows, and stays put while it leaves
		if (this.shade === 0) this.place.jump([spot.x, spot.y]);
		if (this.phase === "on" || this.shade === 0) {
			this.side = spot.side;
			this.at = this.place.next([spot.x, spot.y], now);
		}
		card.style.transform = `translate(${Math.round(this.at[0])}px, ${Math.round(this.at[1])}px)`;
		card.style.opacity = String(this.shade);
		// pressable only once fully there: a late second click on the last part must not hit its "Keluar"
		const shown = String(this.phase === "on" && this.shade === 1);
		if (card.dataset.shown !== shown) {
			card.dataset.shown = shown;
			if (shown === "true") card.querySelector(".utama")?.focus({ preventScroll: true });
		}
	}
}
