// Asisten BPT: the floating read-only AI assistant on every Desk page. bpt/asisten.py does the reading;
// this is only the panel, voice in (Web Speech, id-ID) and voice out. Everything renders in a shadow root so
// no style leaks into Desk, and key events stop at the host so typing never fires Frappe's shortcuts.

// Styled after shadcn/ui's chat components (Message, Bubble, Marker, InputGroup, Button) on the Desk theme
// tokens, which reach into the shadow root; the fallbacks are shadcn's zinc values. User turns are a "default"
// bubble, answers a "ghost" one (full width, no surface), errors "destructive", progress a shimmering Marker.
const CSS = `
:host{all:initial;display:block;font:14px/1.5 var(--font-stack,system-ui,-apple-system,"Segoe UI",sans-serif);
  --bg:var(--modal-bg,#fff);--fg:var(--text-color,#09090b);--muted:var(--surface-gray-2,#f4f4f5);
  --muted-fg:var(--text-muted,#71717a);--border:var(--border-color,#e4e4e7);--primary:var(--btn-primary,#18181b);
  --primary-fg:var(--fg-color,#fff);--ring:var(--ink-gray-4,#a1a1aa);--destructive:var(--red-500,#e7000b);
  --r:var(--border-radius,8px);color:var(--fg)}
*{box-sizing:border-box}
[hidden]{display:none!important}
button{font:inherit;color:inherit;cursor:pointer;outline:none}
button:focus-visible{box-shadow:0 0 0 3px color-mix(in srgb,var(--ring) 50%,transparent)}
/* the PERTA PAS mark on a white disc (Jesse 2026-10-20); red with a mic while listening */
.fab{width:60px;height:60px;border-radius:999px;border:1px solid var(--border);background:var(--bg);color:var(--fg);
  box-shadow:var(--shadow-lg,0 10px 15px -3px rgb(0 0 0/.1),0 4px 6px -4px rgb(0 0 0/.1));display:grid;place-items:center;
  transition:transform .15s,box-shadow .15s}
.fab:hover{transform:translateY(-1px);box-shadow:var(--shadow-xl,0 20px 25px -5px rgb(0 0 0/.1),0 8px 10px -6px rgb(0 0 0/.1))}
.fab img{width:34px;height:34px;display:block}
.fab svg{width:24px;height:24px}
.fab.on{background:var(--destructive);border-color:var(--destructive);color:#fff}
/* voice with the chat closed: what is heard and what the server is doing, beside the button */
.pill{position:absolute;right:72px;bottom:14px;max-width:min(320px,calc(100vw - 100px));padding:6px 12px;border-radius:999px;
  border:1px solid var(--border);background:var(--bg);color:var(--fg);font-size:13px;line-height:1.4;white-space:nowrap;
  overflow:hidden;text-overflow:ellipsis;box-shadow:var(--shadow-lg,0 10px 15px -3px rgb(0 0 0/.1),0 4px 6px -4px rgb(0 0 0/.1))}
/* a spoken answer with the chat closed: up to two lines, for a few seconds */
.pill.jawab{white-space:normal;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;border-radius:14px}
.pill:empty,.panel.open~.pill{display:none}
.panel{position:absolute;bottom:72px;right:var(--bpt-asisten-right,0);left:var(--bpt-asisten-left,auto);
  width:min(480px,calc(100vw - 32px));height:min(760px,calc(100vh - 124px));height:min(760px,calc(100dvh - 124px));display:none;flex-direction:column;
  background:var(--bg);border:1px solid var(--border);border-radius:var(--border-radius-xl,14px);
  box-shadow:var(--shadow-xl,0 20px 25px -5px rgb(0 0 0/.1),0 8px 10px -6px rgb(0 0 0/.1));overflow:hidden}
.panel.open{display:flex}
header{display:flex;align-items:center;gap:4px;padding:12px 12px 12px 16px;border-bottom:1px solid var(--border)}
header .t{flex:1;min-width:0;font-size:14px;font-weight:600;line-height:1.3}
header .t small{display:block;margin-top:2px;font-weight:400;color:var(--muted-fg);font-size:12px}
.ib{border:0;background:transparent;width:32px;height:32px;border-radius:var(--r);display:grid;place-items:center;
  color:var(--muted-fg);transition:background-color .15s,color .15s}
.ib:hover{background:var(--muted);color:var(--fg)}
.ib svg{width:16px;height:16px}
.log{flex:1;overflow-y:auto;overscroll-behavior:contain;scrollbar-width:thin;padding:16px;display:flex;flex-direction:column;gap:20px;
  -webkit-mask-image:linear-gradient(to bottom,#000 calc(100% - 24px),transparent);mask-image:linear-gradient(to bottom,#000 calc(100% - 24px),transparent)}
.log::after{content:"";flex:0 0 4px}
.msg{min-width:0;overflow-wrap:anywhere;font-size:14px;line-height:1.625}
.u{align-self:flex-end;max-width:80%;padding:8px 12px;border-radius:12px;background:var(--primary);color:var(--primary-fg);white-space:pre-wrap}
.b{align-self:stretch;max-width:100%}
.b.err{align-self:flex-start;max-width:80%;padding:8px 12px;border-radius:12px;color:var(--alert-text-danger,#b91c1c);
  background:color-mix(in srgb,var(--destructive) 10%,transparent)}
.b p{margin:0 0 10px}.b p:last-child{margin-bottom:0}
.b h1,.b h2,.b h3,.b h4{font-size:14px;font-weight:600;line-height:1.4;margin:16px 0 6px}
.b>:first-child{margin-top:0}
.b ul,.b ol{margin:0 0 10px;padding-left:20px}
.b li{margin:2px 0}
.b strong{font-weight:600}
.b table{display:block;overflow-x:auto;scrollbar-width:thin;scrollbar-color:var(--border) transparent;width:fit-content;max-width:100%;margin:6px 0 12px;font-size:13px;border:1px solid var(--border);
  border-radius:var(--r);border-collapse:separate;border-spacing:0;font-variant-numeric:tabular-nums}
.b th,.b td{padding:8px 10px;text-align:left;white-space:nowrap;border-bottom:1px solid var(--border)}
.b th{font-weight:500;color:var(--fg)}
.b tbody tr:hover td{background:color-mix(in srgb,var(--muted) 50%,transparent)}
.b tr:last-child td{border-bottom:0}
.b code{font:12.5px/1.4 ui-monospace,SFMono-Regular,Menlo,monospace;background:var(--muted);border-radius:4px;padding:1px 4px}
.b .ket{margin:-2px 0 6px;color:var(--muted-fg);font-size:12px;line-height:1.5}
.b svg{display:block;width:100%;height:auto;margin:6px 0;border:1px solid var(--border);border-radius:var(--r)}
.b section{margin-top:12px}
.b section h2{font-size:13px;margin:10px 0 4px}
.b .catatan{color:var(--muted-fg);font-size:12px}
/* a report section in the chat: a chart alone, a table's first 10 rows; a click opens it large with every row */
.log section svg+table,.log section svg~.catatan,.log section tbody tr:nth-child(n+11){display:none}
.log section .perbesar{cursor:zoom-in}
.log section .perbesar:hover{border-color:var(--ring)}
.lebar{position:fixed;inset:0;z-index:1;display:grid;place-items:center;padding:16px;background:rgb(0 0 0/.5)}
.lebar .isi{position:relative;width:min(1100px,100%);max-height:100%;overflow:auto;overscroll-behavior:contain;scrollbar-width:thin;
  padding:16px 20px 20px;background:var(--bg);border:1px solid var(--border);border-radius:var(--border-radius-xl,14px);
  box-shadow:var(--shadow-xl,0 20px 25px -5px rgb(0 0 0/.1),0 8px 10px -6px rgb(0 0 0/.1))}
.lebar #lebarTutup{position:sticky;top:0;float:right;margin:-8px -12px 0 8px;background:var(--bg);z-index:1}
.lebar section{margin:0}
.lebar section h2{font-size:15px;margin:0 0 4px}
.lebar svg{max-height:60vh}
.lebar table{display:table;width:100%;max-width:none;overflow:visible}
.lebar thead th{position:sticky;top:-16px;background:var(--bg);box-shadow:inset 0 -1px var(--border)}
.acts{display:flex;flex-wrap:wrap;gap:4px;margin-top:8px}
.acts button{height:24px;padding:0 8px;border-radius:var(--r);font-size:12px;font-weight:500;
  border:1px solid var(--border);background:var(--bg);color:var(--fg);box-shadow:0 1px 2px 0 rgb(0 0 0/.05);transition:background-color .15s}
.acts button:hover{background:var(--muted)}
.acts button:first-child{border-color:transparent;background:transparent;box-shadow:none;color:var(--muted-fg);margin-left:-8px}
.acts button:first-child:hover{background:var(--muted);color:var(--fg)}
.hint{color:var(--muted-fg);font-size:14px}
.chips{display:flex;flex-direction:column;gap:8px;align-items:flex-start;margin-top:12px}
.chips button{border:1px solid var(--border);background:var(--bg);border-radius:var(--r);padding:8px 12px;
  text-align:left;font-size:13px;font-weight:500;line-height:1.4;box-shadow:0 1px 2px 0 rgb(0 0 0/.05);transition:background-color .15s}
.chips button:hover{background:var(--muted)}
.prog{padding:0 16px 8px;font-size:13px;color:var(--muted-fg)}
.prog:empty{display:none}
.prog:not(:empty){background:linear-gradient(90deg,var(--muted-fg) 35%,var(--fg) 50%,var(--muted-fg) 65%) 0 0/250% 100%;
  -webkit-background-clip:text;background-clip:text;color:transparent;animation:kilau 2s linear infinite}
@keyframes kilau{from{background-position:100% 0}to{background-position:0 0}}
@media (prefers-reduced-motion:reduce){.prog:not(:empty){animation:none;background:none;color:var(--muted-fg)}}
.langkah{display:flex;flex-direction:column;gap:4px;padding:0 16px 8px;font-size:13px;color:var(--muted-fg)}
.langkah:empty{display:none}
.langkah .ok::before{content:"✓";display:inline-block;width:16px;color:var(--fg)}
.langkah .kini::before{content:"";display:inline-block;width:8px;height:8px;margin:0 8px 1px 2px;border-radius:50%;
  background:var(--fg);animation:denyut 1.2s ease-in-out infinite}
.langkah .kini .teks{background:linear-gradient(90deg,var(--muted-fg) 35%,var(--fg) 50%,var(--muted-fg) 65%) 0 0/250% 100%;
  -webkit-background-clip:text;background-clip:text;color:transparent;animation:kilau 2s linear infinite}
.langkah .dtk{margin-left:6px;font-variant-numeric:tabular-nums}
@keyframes denyut{50%{opacity:.25}}
@media (prefers-reduced-motion:reduce){.langkah .kini::before,.langkah .kini .teks{animation:none;background:var(--fg)}
  .langkah .kini .teks{background:none;color:var(--muted-fg)}}
form{display:flex;flex-wrap:wrap;justify-content:flex-end;align-items:center;gap:4px;margin:0 12px 12px;padding:8px;
  border:1px solid var(--border);border-radius:var(--border-radius-lg,10px);background:color-mix(in srgb,var(--muted) 30%,var(--bg));
  box-shadow:0 1px 2px 0 rgb(0 0 0/.05);transition:border-color .15s,box-shadow .15s}
form:focus-within{border-color:var(--ring);box-shadow:0 0 0 3px color-mix(in srgb,var(--ring) 50%,transparent)}
textarea{flex:1 1 100%;resize:none;font:inherit;font-size:14px;color:inherit;background:transparent;border:0;padding:4px 6px;
  min-height:44px;max-height:140px;outline:none;field-sizing:content}  /* ponytail: grows in Chrome/Edge; Safari/Firefox keep 44px and scroll */
textarea::placeholder{color:var(--muted-fg)}
.mic.on{background:var(--destructive);color:#fff}
.send{border-radius:999px;background:var(--primary);color:var(--primary-fg)}
.send:hover{background:var(--primary);color:var(--primary-fg);opacity:.9}
[disabled]{opacity:.5;cursor:default;pointer-events:none}
@media (max-width:480px){.panel{position:fixed;left:12px;right:12px;bottom:108px;width:auto;height:calc(100vh - 134px);height:calc(100dvh - 134px)}.kb{display:none}}
`;

const ICON = {
	mic: '<rect x="9" y="3" width="6" height="11" rx="3" fill="none" stroke="currentColor" stroke-width="2"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>',
	send: '<path d="M4 12l16-8-6 16-2-7z" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/>',
	x: '<path d="M6 6l12 12M18 6L6 18" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>',
	baru: '<path d="M4 12a8 8 0 1 0 3-6.2M4 4v5h5" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>',
	suara: '<path d="M4 9h4l5-4v14l-5-4H4z" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/><path d="M16 9a4 4 0 0 1 0 6" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>',
	senyap: '<path d="M4 9h4l5-4v14l-5-4H4z" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/><path d="M16 9l5 6M21 9l-5 6" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>',
};
const svg = (name) => `<svg viewBox="0 0 24 24" aria-hidden="true">${ICON[name]}</svg>`;
const MARK = '<img src="/assets/bpt/images/perta-pas-mark.svg" alt="" aria-hidden="true">'; // the button's face (bpt/brand.py MARK)

const CONTOH = [
	"Berapa tabung diretest hari ini, dan berapa yang afkir?",
	"Stasiun mana yang sedang tidak jalan?",
	"Bandingkan jumlah afkir per alasan selama seminggu terakhir.",
];

const FORMAT_UNDUH = [["xlsx", "Excel"], ["pdf", "PDF"], ["pptx", "PowerPoint"]];

// "download excel", "unduh pdf dan ppt", spoken or typed (Abel 2026-11-09). Alone it downloads the last report in the
// chat, with no question to the server; inside a question ("buat laporan … terus download excel") the files come once
// that report is made. Returns null, or {format: [...], saja: true when nothing but the command was said}.
const UNDUH_KATA = /\b(?:down\s?load\w*|donlot\w*|(?:di|meng)?unduh\w*)\b/gi;
const UNDUH_FORMAT = [
	["xlsx", /\b(?:excel|eksel|xlsx?|spreadsheet)(?:nya)?\b/gi],
	["pdf", /\bpdf(?:nya)?\b/gi],
	["pptx", /\b(?:pptx?|power\s?point|powerpoin|slide)(?:nya)?\b/gi],
];
// words that may sit around the command alone; any other word makes it a question for the server
const UNDUH_SISA =
	/\b(?:tolong|coba|dong|ya|yah|aja|saja|deh|sih|bro|bang|kak|pak|bu|mas|mbak|lagi|juga|sekarang|semua\w*|dan|sama|serta|terus|lalu|file\w*|berkas\w*|laporan\w*|report\w*|nya|tadi|itu|ini|yang|terakhir|dalam|dlm|sebagai|format|jadi|ke|versi|bentuk|please|pakai|pake|pakek|dengan|lewat|via|suara|suarakan|bacakan)\b/gi;
function mintaUnduh(text) {
	const ada = (re) => text.search(re) >= 0; // search ignores a /g regex's lastIndex
	if (!ada(UNDUH_KATA)) return null;
	const format = UNDUH_FORMAT.filter(([, re]) => ada(re)).map(([f]) => f);
	if (!format.length) return null;
	let sisa = text.replace(UNDUH_KATA, " ");
	for (const [, re] of UNDUH_FORMAT) sisa = sisa.replace(re, " ");
	sisa = sisa.replace(UNDUH_SISA, " ").replace(/[\s,.!?&+/-]+/g, "");
	return { format, saja: !sisa };
}

// voice: a tap of the right Option key (right Alt elsewhere) on its own, labelled with the key's own symbol on a Mac
const KEY = window.frappe?.utils?.is_mac?.() ? "ketuk ⌥ kanan" : "ketuk Alt kanan";

const HTML = `
<div class="panel" role="dialog" aria-label="Asisten BPT">
  <header>
    <div class="t">Asisten BPT<small>hanya membaca data<span class="kb"> · ${KEY} untuk bicara</span></small></div>
    <button class="ib" id="mute"></button>
    <button class="ib" id="baru" title="Percakapan baru" aria-label="Percakapan baru">${svg("baru")}</button>
    <button class="ib" id="tutup" title="Tutup" aria-label="Tutup">${svg("x")}</button>
  </header>
  <div class="log" id="log" aria-live="polite"></div>
  <div class="langkah" id="langkah" aria-live="polite"></div>
  <div class="prog" id="prog"></div>
  <form id="form">
    <textarea id="q" rows="2" maxlength="8000" placeholder="Tanya data BPT…"></textarea>
    <button class="ib mic" id="mic" type="button" title="Bicara (${KEY})" aria-label="Bicara">${svg("mic")}</button>
    <button class="ib send" id="kirim" type="submit" title="Kirim" aria-label="Kirim">${svg("send")}</button>
  </form>
</div>
<div class="lebar" id="lebar" role="dialog" aria-modal="true" aria-label="Laporan diperbesar" hidden>
  <div class="isi" tabindex="-1"><button class="ib" id="lebarTutup" type="button" title="Tutup" aria-label="Tutup">${svg("x")}</button><div class="b" id="lebarIsi"></div></div>
</div>
<div class="pill" id="pill" aria-live="polite"></div>
<button class="fab" id="fab" title="Asisten BPT · ${KEY} untuk bicara" aria-label="Asisten BPT">${MARK}</button>`;

function mount() {
	const host = document.createElement("div");
	host.id = "bpt-asisten";
	const outer = document.createElement("style");
	outer.textContent =
		// bottom-right everywhere, BPT Live included: in Desk the twin keeps its panels on the left (tools/port_twin.py)
		"#bpt-asisten{position:fixed;right:20px;bottom:32px;z-index:1030}" +
		// a minimized Frappe dialog docks bottom-right; keep its buttons clickable
		"body:has(.modal.modal-minimize.show) #bpt-asisten{bottom:76px}" +
		// phones: tighter to the corner, and the last rows and cards can scroll out from under the button. Desk scrolls
		// inside these (lists, workspaces), not the body (Frappe forces body{padding-bottom:0 !important}); a list's paging
		// bar stays pinned at the bottom, so there the button sits above it
		"@media (max-width:480px){#bpt-asisten{right:12px;bottom:16px}.result-container,.main-section:not(:has(.result-container)){padding-bottom:88px !important}body:has(.list-paging-area:not(:empty)) #bpt-asisten{bottom:46px}}";
	document.head.appendChild(outer);
	document.body.appendChild(host);
	for (const t of ["keydown", "keyup", "keypress"]) host.addEventListener(t, (e) => e.stopPropagation());

	const root = host.attachShadow({ mode: "open" });
	root.innerHTML = `<style>${CSS}</style>${HTML}`;
	const $ = (id) => root.getElementById(id);
	const panel = root.querySelector(".panel");
	const log = $("log"), prog = $("prog"), q = $("q"), mic = $("mic"), mute = $("mute"), kirim = $("kirim"), fab = $("fab"), pill = $("pill");

	const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
	const bisaDengar = !!SR && window.isSecureContext;
	if (!bisaDengar) mic.hidden = true;

	// terakhir: the last report's buttons; detached once the chat is cleared, so isConnected tells if it is still there
	let history = [], busy = false, reqId = null, rec = null, muted = false, terakhir = null;
	try {
		muted = localStorage.getItem("bpt-asisten-senyap") === "1";
	} catch (e) {}

	let audio = null, akhirBicara = null; // akhirBicara: ends bicara's promise when the voice stops for any reason
	const diam = () => {
		akhirBicara?.();
		akhirBicara = null;
		if (window.speechSynthesis) speechSynthesis.cancel();
		if (audio) {
			audio.pause();
			URL.revokeObjectURL(audio.src);
			audio = null;
		}
	};
	const scroll = () => (log.scrollTop = log.scrollHeight);
	const status = (t) => (pill.classList.remove("jawab"), (prog.textContent = pill.textContent = t));
	// While an answer is on its way (Samuel via Abel 2026-11-09: people didn't know what it was doing): the steps so far,
	// ticked, the current one pulsing with the seconds since the question. The clock runs even when realtime is down.
	const langkahEl = $("langkah");
	let jalan = null;
	const gambarLangkah = () => {
		if (!jalan) return langkahEl.replaceChildren();
		const dtk = Math.floor((Date.now() - jalan.mulai) / 1000);
		langkahEl.replaceChildren(
			...jalan.daftar.map((t, i) => {
				const el = document.createElement("div");
				const kini = i === jalan.daftar.length - 1;
				el.className = kini ? "kini" : "ok";
				const s = document.createElement("span");
				s.className = "teks";
				s.textContent = kini ? t : t.replace(/…$/, "");
				el.append(s);
				if (kini && dtk) {
					const d = document.createElement("span");
					d.className = "dtk";
					d.textContent = `· ${dtk} dtk`;
					el.append(d);
				}
				return el;
			})
		);
		scroll();
	};
	const langkah = (t) => {
		if (!t) return;
		pill.classList.remove("jawab");
		pill.textContent = t; // the pill shows the current step when the chat is closed (a spoken question)
		if (!jalan) {
			jalan = { daftar: [t], mulai: Date.now(), jam: setInterval(gambarLangkah, 1000) };
		} else if (jalan.daftar.at(-1) !== t) jalan.daftar.push(t);
		gambarLangkah();
	};
	const langkahSelesai = () => {
		if (jalan) clearInterval(jalan.jam);
		jalan = null;
		gambarLangkah();
	};
	const dengarTampil = (on) => {
		mic.classList.toggle("on", on);
		fab.classList.toggle("on", on);
		fab.innerHTML = on ? svg("mic") : MARK;
	};
	const showMute = () => {
		mute.innerHTML = svg(muted ? "senyap" : "suara");
		mute.title = muted ? "Suara mati" : "Suara hidup";
		mute.setAttribute("aria-label", mute.title);
	};

	function bubble(cls, text) {
		const d = document.createElement("div");
		d.className = `msg ${cls}`;
		d.textContent = text;
		log.appendChild(d);
		scroll();
		return d;
	}

	function kosong() {
		log.innerHTML = "";
		const d = bubble("b", "");
		const p = document.createElement("p");
		p.className = "hint";
		p.textContent = "Saya hanya membaca data BPT, produksi dan stok, sesuai izin Anda. Coba tanya:";
		const chips = document.createElement("div");
		chips.className = "chips";
		for (const c of CONTOH) {
			const b = document.createElement("button");
			b.type = "button";
			b.textContent = c;
			b.onclick = () => kirimTanya(c, false);
			chips.appendChild(b);
		}
		d.append(p, chips);
	}

	function jawaban(r) {
		const d = bubble("b", "");
		d.innerHTML = r.html; // sanitized on the server (nh3 allow-list: no links, images or styles beyond text-align)
		// a report's sections (laporan.pratinjau): the chart, or else the table, opens the section large
		for (const s of d.querySelectorAll("section")) {
			const el = s.querySelector("svg") || s.querySelector("table");
			if (!el) continue;
			el.classList.add("perbesar");
			el.tabIndex = 0;
			el.setAttribute("role", "button");
			el.setAttribute("aria-label", "Perbesar " + (s.querySelector("h2")?.textContent || "bagian"));
			const n = el.tagName === "TABLE" ? el.tBodies[0]?.rows.length || 0 : 0;
			if (n > 10) {
				const p = document.createElement("p");
				p.className = "catatan lagi";
				p.textContent = `10 dari ${n} baris · klik tabel untuk melihat semua`;
				el.after(p);
			}
		}
		const acts = document.createElement("div");
		acts.className = "acts";
		const salin = document.createElement("button");
		salin.type = "button";
		salin.textContent = "Salin";
		salin.onclick = () => frappe.utils.copy_to_clipboard(r.markdown); // also works on a plain-http Desk
		acts.appendChild(salin);
		if (r.laporan) {
			for (const [format, label] of FORMAT_UNDUH) {
				const b = document.createElement("button");
				b.type = "button";
				b.textContent = label;
				b.dataset.format = format;
				b.onclick = () => unduh(b, r.laporan, format);
				acts.appendChild(b);
			}
			terakhir = acts;
		}
		d.appendChild(acts);
		scroll();
		// a long answer is read from its question down, not from its end (short ones stay at the bottom)
		const tanya = d.previousElementSibling;
		if (tanya) log.scrollTop += tanya.getBoundingClientRect().top - log.getBoundingClientRect().top - 16;
	}

	// The file is built on the server from the same read-only queries and comes back as a download; nothing is saved.
	async function unduh(btn, laporan, format) {
		const label = btn.textContent;
		btn.disabled = true;
		btn.textContent = "Menyiapkan…";
		try {
			const res = await fetch("/api/method/bpt.asisten.unduh", {
				method: "POST",
				headers: { "X-Frappe-CSRF-Token": frappe.csrf_token, "Content-Type": "application/json", Accept: "application/json" },
				body: JSON.stringify({ laporan, format }), // the server sends the spec as a string; it goes back untouched
			});
			if (!res.ok) throw new Error(await pesanServer(res));
			const nama = (res.headers.get("Content-Disposition") || "").match(/filename="?([^";]+)/)?.[1] || `laporan.${format}`;
			const a = document.createElement("a");
			a.href = URL.createObjectURL(await res.blob());
			a.download = nama;
			a.click();
			setTimeout(() => URL.revokeObjectURL(a.href), 10000);
		} catch (e) {
			bubble("b err", e instanceof Error && e.message ? e.message : "Gagal mengunduh.");
		} finally {
			btn.disabled = false;
			btn.textContent = label;
		}
	}

	// Camera moves for BPT Live: open the page when elsewhere (on the BPT a move names), wait for its twin, then one
	// move after another. A move with `bpt` makes the page switch to that BPT first (bpt.live.twin queues the moves).
	async function kendaliTwin(gerak) {
		if (frappe.get_route_str() !== "bpt-live") {
			const pf = gerak.find((g) => g.bpt)?.bpt;
			if (pf) frappe.route_options = { plant_floor: pf };
			frappe.set_route("bpt-live");
		}
		let twin = null;
		for (let i = 0; i < 75 && !(twin = window.bpt?.live?.twin); i++) await new Promise((ok) => setTimeout(ok, 200));
		// the chat may be closed (a spoken move): it opens so the failure is seen
		const gagal = (t) => (bubble("b err", t), buka());
		if (!twin) return gagal("BPT Live belum siap; coba lagi sebentar.");
		if (!twin.perintah) return gagal("BPT Live perlu dimuat ulang: tekan Cmd+Shift+R, lalu coba lagi.");
		gerak.forEach((g, i) => setTimeout(() => twin.perintah(g), i * 1300));
	}

	// buka_halaman: a list with filters, a query report with filter values or a record's form, all checked on the server
	// as this user (bpt.asisten.buka_halaman). Desk's list and report views read frappe.route_options when they show.
	// set_route also re-shows the screen already open when there are options: it drops the URL query the list or report
	// wrote (which they would read before route_options)
	function bukaHalaman(b) {
		if (Object.keys(b.route_options || {}).length) frappe.route_options = b.route_options;
		frappe.set_route(...b.route);
	}

	async function pesanServer(res) {
		try {
			const j = await res.json();
			if (j.session_expired || res.status === 403) return "Sesi berakhir atau akses ditolak; muat ulang halaman.";
			const m = JSON.parse(JSON.parse(j._server_messages)[0]).message;
			// Frappe messages can carry markup; DOMParser builds an inert document, so this only reads the text
			return (m && new DOMParser().parseFromString(m, "text/html").body.textContent.trim()) || "Gagal mengunduh.";
		} catch (e) {
			return "Gagal mengunduh.";
		}
	}

	function suaraBrowser(text, selesai) {
		if (!window.speechSynthesis) return selesai();
		const u = new SpeechSynthesisUtterance(text);
		u.lang = "id-ID";
		u.onend = u.onerror = selesai;
		speechSynthesis.speak(u);
	}

	// The voice of an answer's token (the server has an ElevenLabs key: bpt.suara.ucap, Abel 2026-11-08), streamed: an
	// Audio ready once CADANGAN seconds are buffered (Abel 2026-11-09; a shorter answer once whole) while the rest keeps
	// loading, or null (no token, a refused or failed call, nothing within SIAP_MAKS). ElevenLabs makes audio ~3x faster
	// than it plays, so a started voice doesn't stall. Without MediaSource for MP3: the whole file, as before.
	const CADANGAN = 10;
	const SIAP_MAKS = 20000;
	async function siapkanSuara(token) {
		if (!token || muted) return null;
		const res = await fetch("/api/method/bpt.suara.ucap", {
			method: "POST",
			headers: { "X-Frappe-CSRF-Token": frappe.csrf_token, "Content-Type": "application/json" },
			body: JSON.stringify({ token }),
		}).catch(() => null);
		if (!res?.ok || !(res.headers.get("Content-Type") || "").startsWith("audio/")) return null;
		const habis = (x) => new Promise((ok) => setTimeout(() => ok(x), SIAP_MAKS));
		if (!res.body || !window.MediaSource?.isTypeSupported?.("audio/mpeg")) {
			const utuh = res.blob().then((b) => new Audio(URL.createObjectURL(b)));
			return Promise.race([utuh, habis(null)]).catch(() => null);
		}
		const ms = new MediaSource();
		const a = new Audio();
		a.src = URL.createObjectURL(ms);
		const terisi = () => (a.buffered?.length ? a.buffered.end(a.buffered.length - 1) : 0);
		return new Promise((siap) => {
			const jaga = setTimeout(() => siap(terisi() > 0 ? a : null), SIAP_MAKS); // a stalled stream: what came
			const beres = () => (clearTimeout(jaga), siap(terisi() > 0 ? a : null));
			ms.addEventListener(
				"sourceopen",
				async () => {
					try {
						const sb = ms.addSourceBuffer("audio/mpeg");
						const baca = res.body.getReader();
						for (;;) {
							const { done, value } = await baca.read();
							if (done) break;
							sb.appendBuffer(value);
							await new Promise((ok) => sb.addEventListener("updateend", ok, { once: true }));
							if (terisi() >= CADANGAN) beres();
						}
						ms.endOfStream();
					} catch (e) {
						try {
							ms.endOfStream(); // broken midway (or cut off by diam): what came still plays to its end
						} catch (e2) {}
					}
					beres();
				},
				{ once: true }
			);
		});
	}

	// Resolves when the voice has finished, was cut off (mute, close, a new question) or never started: a download
	// asked by voice starts then (Abel 2026-11-09). BICARA_MAKS: a voice that never reports its end.
	// `eleven` (the site speaks with ElevenLabs) but no audio: a failed call or the hourly cap, so no voice at all, never
	// the browser's (female) one (Abel 2026-11-09); a site without the key: the browser's voice, as before.
	const BICARA_MAKS = 90000;
	function bicara(text, a, eleven) {
		if (muted || !text) {
			if (a) URL.revokeObjectURL(a.src); // muted while the audio loaded: nothing plays
			return Promise.resolve();
		}
		diam();
		return new Promise((selesai) => {
			const jaga = setTimeout(selesai, BICARA_MAKS);
			akhirBicara = () => (clearTimeout(jaga), selesai());
			const habis = () => akhirBicara?.();
			if (!a) return eleven ? habis() : suaraBrowser(text, habis);
			a.onended = () => audio === a && diam();
			audio = a;
			a.play().catch(() => audio === a && diam()); // autoplay refused: silent, like a failed call
		});
	}

	// the answer's bubble says the voice is missing, so a silent spoken answer isn't a mystery
	function tanpaSuara(bubbleEl) {
		const p = document.createElement("p");
		p.className = "catatan";
		p.textContent = "Suara tidak tersedia saat ini.";
		bubbleEl?.appendChild(p);
	}

	const klikUnduh = (acts, format) => {
		for (const f of format) acts.querySelector(`[data-format="${f}"]`)?.click();
	};

	// "jawab pakai suara", "bacakan": a typed question asking for a spoken answer (Abel 2026-11-09)
	const MINTA_SUARA = /\b(?:pake|pakai|pakek|dengan|lewat|via)\s+suara\b|\bsuarakan\b|\bbacakan\b/i;

	// The pill shows a short answer for a few seconds when the chat is closed (a spoken question)
	function sekilas(t) {
		if (!t) return;
		pill.textContent = t;
		pill.classList.add("jawab");
		setTimeout(() => pill.textContent === t && status(""), 6000);
	}

	// "download excel" alone: the last report's own buttons, so the file is the one on screen. Spoken: the voice says
	// "Mengunduh laporan sebagai …" first (bpt.suara.ucapan_unduh: fixed text, ElevenLabs), then the download starts.
	async function unduhTerakhir(format, suara) {
		const tutupan = !panel.classList.contains("open");
		if (!terakhir?.isConnected) {
			const t = "Belum ada laporan di chat ini. Minta dulu, misalnya: buat laporan retest minggu ini.";
			bubble("b", t);
			if (suara) buka();
			return;
		}
		const acts = terakhir;
		const nama = format.map((f) => FORMAT_UNDUH.find(([k]) => k === f)[1]);
		// the same words as the voice (suara.teks_unduh)
		const daftar = `${nama.length > 1 ? nama.slice(0, -1).join(", ") + " dan " : ""}${nama.at(-1)}`;
		const t = `Mengunduh laporan sebagai ${daftar}. Rinciannya ada di layar dan di file ${daftar} yang diunduh.`;
		bubble("b", t);
		if (suara && tutupan) sekilas(t);
		if (suara && !muted) {
			// fetch, not frappe.xcall: a refusal must stay silent, never a dialog
			const token = await fetch("/api/method/bpt.suara.ucapan_unduh", {
				method: "POST",
				headers: { "X-Frappe-CSRF-Token": frappe.csrf_token, "Content-Type": "application/json", Accept: "application/json" },
				body: JSON.stringify({ format: format.join(",") }),
			})
				.then((res) => (res.ok ? res.json() : {}))
				.then((j) => j.message ?? null) // "": the site has ElevenLabs but no voice now
				.catch(() => "");
			const pemutar = await siapkanSuara(token);
			if (typeof token === "string" && !pemutar) tanpaSuara(log.lastElementChild);
			await bicara(t, pemutar, typeof token === "string");
		}
		klikUnduh(acts, format);
	}

	async function kirimTanya(text, suara) {
		text = (text || "").trim();
		if (!text || busy) return;
		suara = suara || MINTA_SUARA.test(text);
		if (rec) {
			q.value = ""; // sent by hand (Enter, a chip) while listening: stop, and send nothing more
			rec.abort();
		}
		diam();
		bubble("u", text);
		const minta = mintaUnduh(text);
		if (minta?.saja) return unduhTerakhir(minta.format, suara); // not in history: it is no question for the model
		history.push({ role: "user", content: text });
		let h = history.slice(-12);
		if (h[0].role !== "user") h = h.slice(1);
		busy = true;
		kirim.disabled = mic.disabled = true;
		reqId = Math.random().toString(36).slice(2);
		status("");
		langkah("Memahami pertanyaan…");
		let pendek = "";
		try {
			// the BPT open in BPT Live: a station move without a BPT runs there, so its names and count come from there
			const terbuka = window.bpt?.live?.twin?.terbuka?.() || "";
			// bicara: only a spoken question is answered aloud, so only then the server summarizes and asks for a voice token
			const args = { messages: JSON.stringify(h), request_id: reqId, terbuka, bicara: suara ? 1 : 0 };
			if (minta) args.unduh = minta.format.join(","); // a spoken report then ends with "Mengunduh laporan sebagai …"
			const r = await frappe.xcall("bpt.asisten.tanya", args, "POST");
			// a spoken question, maybe asked with the chat closed: it opens only for something to read (an error, a report,
			// a table or chart). A move, a screen or a plain answer is spoken, and the pill shows it for a few seconds.
			if (suara && (r.error || r.laporan || /<table|<svg/.test(r.html || ""))) buka();
			else if (suara && !panel.classList.contains("open")) pendek = r.ucapan || "";
			if (r.error) throw new Error(r.error);
			// the text and the voice come together (Abel 2026-11-09: the voice started ~5 s after the text, it felt broken)
			let pemutar = null;
			if (suara && r.suara && !muted) {
				langkah("Menyiapkan suara…");
				pemutar = await siapkanSuara(r.suara);
			}
			history.push({ role: "assistant", content: r.markdown });
			jawaban(r);
			// r.suara: a token, or "" when the site has ElevenLabs but no voice now (the hourly cap); absent without a key
			const eleven = typeof r.suara === "string";
			if (suara && eleven && !muted && !pemutar) tanpaSuara(log.lastElementChild);
			// "… terus download pdf": the file starts once the voice has said so and finished (at once when typed)
			const selesai = suara ? bicara(r.ucapan, pemutar, eleven) : Promise.resolve();
			if (minta && r.laporan) {
				const acts = terakhir;
				selesai.then(() => klikUnduh(acts, minta.format));
			}
			if (r.twin?.length) kendaliTwin(r.twin);
			if (r.buka?.route) bukaHalaman(r.buka);
		} catch (e) {
			history.pop(); // keep the history valid: it must end with an answered question
			if (suara) buka();
			bubble("b err", e instanceof Error ? e.message : "Gagal menghubungi server.");
		} finally {
			langkahSelesai();
			busy = false;
			reqId = null;
			kirim.disabled = mic.disabled = false;
			status("");
			sekilas(pendek);
		}
	}

	// Listens until the speaker pauses for HENING ms (or taps the key again), then sends what was heard. Continuous, so the
	// browser doesn't end it at the first short pause; nothing heard for SEPI ms ends it unsent.
	const HENING = 2000, SEPI = 8000;
	let jeda = null;
	function dengar() {
		if (rec) return rec.stop();
		if (!bisaDengar || busy) return q.focus();
		diam();
		rec = new SR();
		rec.lang = "id-ID";
		rec.interimResults = true;
		rec.continuous = true;
		const r0 = rec;
		let terdengar = false; // only words heard are sent: a typed draft in the box stays there
		const tunggu = (ms) => (clearTimeout(jeda), (jeda = setTimeout(() => rec === r0 && r0.stop(), ms)));
		rec.onresult = (e) => {
			q.value = pill.textContent = Array.from(e.results, (x) => x[0].transcript).join("");
			terdengar = true;
			tunggu(HENING);
		};
		const selesai = () => {
			clearTimeout(jeda);
			rec = null;
			dengarTampil(false);
			pill.textContent = "";
		};
		rec.onerror = (e) => {
			if (e.error === "no-speech" || e.error === "aborted") return; // nothing heard, or closed: onend resets
			selesai(); // Safari sends no "end" after a permission or service error
			buka(); // the message shows in the chat, also when listening started with it closed
			prog.textContent =
				e.error === "not-allowed"
					? "Izinkan mikrofon di browser untuk bicara. Di Mac, izinkan juga di Pengaturan Sistem → Privasi & Keamanan → Mikrofon."
					: e.error === "service-not-allowed" // Safari: Siri and Dictation are off, or speech recognition is denied
						? "Pengenalan suara tidak tersedia. Di Safari (Mac), nyalakan Siri atau Dikte di Pengaturan Sistem, atau pakai Chrome."
						: "Suara tidak terbaca, coba lagi.";
		};
		rec.onend = () => {
			if (rec !== r0) return; // Chrome ends after an error too: onerror already reset, and its hint stays
			selesai();
			if (prog.textContent === "Mendengarkan…") prog.textContent = "";
			const t = q.value.trim();
			// sent as heard, final or not: Safari may never mark a result final
			if (terdengar && t && !busy) {
				q.value = "";
				kirimTanya(t, true);
			} else if (t) buka();
		};
		dengarTampil(true);
		status("Mendengarkan…");
		rec.onstart = () => tunggu(SEPI); // from when it listens: a first-use mic prompt can take longer
		rec.start();
	}

	function buka() {
		panel.classList.add("open");
		if (!log.childElementCount) kosong();
		q.focus();
	}

	// One report section large, every row of its table (the chat shows 10); Esc, the X or a click outside closes it
	const lebar = $("lebar"), lebarIsi = $("lebarIsi");
	let asal = null;
	function perbesar(s) {
		const c = s.cloneNode(true);
		c.querySelector(".lagi")?.remove();
		for (const el of c.querySelectorAll(".perbesar")) {
			el.classList.remove("perbesar");
			el.removeAttribute("tabindex");
			el.removeAttribute("role");
			el.removeAttribute("aria-label");
		}
		lebarIsi.replaceChildren(c);
		lebar.hidden = false;
		lebar.querySelector(".isi").scrollTop = 0;
		asal = s.querySelector(".perbesar");
		$("lebarTutup").focus();
	}
	function kecilkan() {
		if (lebar.hidden) return;
		lebar.hidden = true;
		lebarIsi.replaceChildren();
		asal?.focus();
		asal = null;
	}
	log.addEventListener("click", (e) => {
		const el = e.target.closest?.(".perbesar");
		if (el) perbesar(el.closest("section"));
	});
	log.addEventListener("keydown", (e) => {
		if ((e.key === "Enter" || e.key === " ") && e.target.classList?.contains("perbesar")) {
			e.preventDefault();
			perbesar(e.target.closest("section"));
		}
	});
	lebar.addEventListener("click", (e) => e.target === lebar && kecilkan());
	lebar.addEventListener("keydown", (e) => e.key === "Escape" && (e.preventDefault(), kecilkan()));
	$("lebarTutup").onclick = kecilkan;

	function tutup() {
		kecilkan();
		panel.classList.remove("open");
		diam();
		if (rec) {
			q.value = ""; // closing while listening cancels; onend must not reopen the chat with the words
			rec.abort();
		}
	}

	$("fab").onclick = () => (panel.classList.contains("open") ? tutup() : buka());
	$("tutup").onclick = tutup;
	$("baru").onclick = () => {
		if (busy) return;
		history = [];
		diam();
		kosong();
		q.focus();
	};
	mute.onclick = () => {
		muted = !muted;
		if (muted) diam();
		try {
			localStorage.setItem("bpt-asisten-senyap", muted ? "1" : "0");
		} catch (e) {}
		showMute();
	};
	mic.onclick = dengar;
	$("form").onsubmit = (e) => {
		e.preventDefault();
		if (busy) return; // keep the typed follow-up until the answer is in
		const t = q.value;
		q.value = "";
		kirimTanya(t, false);
	};
	q.onkeydown = (e) => {
		if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
			e.preventDefault();
			$("form").requestSubmit();
		}
	};
	frappe.realtime.on("bpt_asisten", (m) => m && m.id === reqId && langkah(m.langkah));
	// Voice: tap the right Option/Alt key on its own to start listening, tap again to stop (it also stops by itself after
	// a pause). Only a tap counts: another key or a click while it is down (⌥ shortcuts, ⌥+e accents), or holding it
	// longer than a second, doesn't. Listens with the chat closed; it opens for an answer to read (see kirimTanya).
	// Without speech input it opens to type. Capture phase on window, so it sees keys before Frappe's handlers.
	// ponytail: AltGr layouts (right Alt is AltGraph, or sends Ctrl too) don't get the tap; add another key if one is ever used
	let ketuk = 0;
	window.addEventListener(
		"keydown",
		(e) => {
			if (e.code === "AltRight" && e.key === "Alt" && !e.isComposing && !e.repeat && !e.ctrlKey && !e.metaKey && !e.shiftKey) ketuk = e.timeStamp;
			else if (!e.repeat || e.code !== "AltRight") ketuk = 0;
		},
		true
	);
	window.addEventListener("pointerdown", () => (ketuk = 0), true);
	window.addEventListener("blur", () => (ketuk = 0));
	window.addEventListener(
		"keyup",
		(e) => {
			if (e.code !== "AltRight") return;
			const tap = ketuk && e.timeStamp - ketuk < 1000;
			ketuk = 0;
			if (!tap) return;
			e.preventDefault(); // Windows: a lone Alt tap would focus the browser's menu
			if (!bisaDengar || busy) buka();
			dengar();
		},
		true
	);
	showMute();
}

$(document).on("app_ready", () => {
	// the same users as bpt.asisten._penanya: Pertamina, or Paket Max beside a BPT role (an SPBE-only owner or operator on
	// Max has no Asisten yet); what each reads is bpt/peran.py's scope
	// the on-prem copy has no Asisten (bpt.asisten.aktif): its data must not reach the Anthropic API. Unknown flag = off
	if (!frappe.boot.bpt_asisten) return;
	const punya = (r) => frappe.user.has_role(r);
	const boleh = punya(["Pertamina", "Pertamina MOR"]) || (punya("Paket Max") && punya(["Pemilik BPT", "BPT User"]));
	if (boleh && !document.getElementById("bpt-asisten")) mount();
});
