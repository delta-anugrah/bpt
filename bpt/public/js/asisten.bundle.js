// Asisten PERTA PAS (Asisten BPT until 2026-12-09): the floating read-only AI assistant on every Desk page. Typed questions go to Claude (bpt/asisten.py
// `tanya`); talking is a live conversation with Gemini Live straight from this browser (bpt/suara.py mints a single-use
// token and relays each tool call; Jesse 2026-12-07, after the cow ERP's assistant). Everything renders in a shadow
// root so no style leaks into Desk, and key events stop at the host so typing never fires Frappe's shortcuts.

// Styled after shadcn/ui's chat components (Message, Bubble, Marker, InputGroup, Button) on the Desk theme tokens,
// which reach into the shadow root; the fallbacks are shadcn's zinc values. The talking view is the cow ERP's (one round
// button: wave to talk, arrow to send, cross to stop; the thread fades out, an orb and live captions take its place).

import { Fitur, Pemicu, Perekam, kalibrasi, potong } from "./asisten/halo.js";
import { mountOrb } from "./asisten/orb.js";
const EASE = "cubic-bezier(.3,.9,.3,1)";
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
/* the PERTA PAS mark on a white disc (Jesse 2026-10-20, kept 2026-12-07); a ring while a voice session runs */
.fab{width:60px;height:60px;border-radius:999px;border:1px solid var(--border);background:var(--bg);color:var(--fg);
  box-shadow:var(--shadow-lg,0 10px 15px -3px rgb(0 0 0/.1),0 4px 6px -4px rgb(0 0 0/.1));display:grid;place-items:center;
  transition:transform .15s,box-shadow .15s}
.fab:hover{transform:translateY(-1px);box-shadow:var(--shadow-xl,0 20px 25px -5px rgb(0 0 0/.1),0 8px 10px -6px rgb(0 0 0/.1))}
.fab img{width:34px;height:34px;display:block}
.fab.on{box-shadow:0 0 0 3px var(--primary),var(--shadow-lg,0 10px 15px -3px rgb(0 0 0/.1))}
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
/* "Halo Perta": on, and a pulsing dot while the microphone listens for it */
.ib.halo-on{color:var(--fg)}
.ib.dengar{position:relative}
.ib.dengar::after{content:"";position:absolute;top:6px;right:6px;width:6px;height:6px;border-radius:50%;background:#16a34a;
  animation:denyut 1.6s ease-in-out infinite}
/* "Halo Perta" voices: a modal over the panel (Abel 2026-12-10): the list, the 5 takes, the name */
.hm{position:absolute;inset:0;z-index:2;display:grid;place-items:center;padding:16px;background:rgb(0 0 0/.4);animation:redup .2s ease both}
.hm[hidden]{display:none}
@keyframes redup{from{opacity:0}}
.hm-kartu{width:min(400px,100%);max-height:100%;overflow:auto;overscroll-behavior:contain;scrollbar-width:thin;outline:none;
  background:var(--bg);border:1px solid var(--border);border-radius:var(--border-radius-xl,14px);
  box-shadow:var(--shadow-xl,0 20px 25px -5px rgb(0 0 0/.1),0 8px 10px -6px rgb(0 0 0/.1));animation:naik .28s ${EASE} both}
.hm-kepala{display:flex;align-items:center;gap:8px;padding:14px 12px 2px 20px}
.hm-judul{flex:1;min-width:0;font-size:15px;font-weight:600}
.hm-isi{padding:10px 20px 20px;display:flex;flex-direction:column;gap:14px;font-size:14px;line-height:1.5}
.hm-isi p{margin:0}
.hm-ket{color:var(--muted-fg);font-size:13px}
.hm-tombol{display:flex;gap:8px;justify-content:flex-end;flex-wrap:wrap}
.btn{height:36px;padding:0 14px;border-radius:var(--r);font-size:14px;font-weight:500;border:1px solid var(--border);background:var(--bg);
  color:var(--fg);box-shadow:0 1px 2px 0 rgb(0 0 0/.05);display:inline-flex;align-items:center;justify-content:center;gap:6px;
  transition:background-color .15s,opacity .15s}
.btn:hover{background:var(--muted)}
.btn svg{width:16px;height:16px}
.btn.p{background:var(--primary);color:var(--primary-fg);border-color:transparent}
.btn.p:hover{opacity:.9}
.btn.d{background:var(--destructive);color:#fff;border-color:transparent}
.btn.d:hover{opacity:.9}
.btn.penuh{width:100%}
.ib.d:hover{color:var(--alert-text-danger,#b91c1c)}
.hm-saklar{display:flex;align-items:center;gap:12px;padding:12px 14px;border:1px solid var(--border);border-radius:var(--r)}
.hm-saklar>div{flex:1;min-width:0}
.hm-saklar b{display:block;font-weight:500}
.sk{flex:0 0 36px;width:36px;height:20px;border-radius:999px;border:0;padding:2px;background:color-mix(in srgb,var(--muted-fg) 35%,transparent);
  transition:background-color .15s}
.sk::after{content:"";display:block;width:16px;height:16px;border-radius:50%;background:#fff;box-shadow:0 1px 2px rgb(0 0 0/.2);transition:transform .15s}
.sk[aria-checked=true]{background:var(--primary)}
.sk[aria-checked=true]::after{transform:translateX(16px)}
.hm-sub{font-size:12px;font-weight:500;color:var(--muted-fg);margin-bottom:-6px!important}
.hm-daftar{display:flex;flex-direction:column;border:1px solid var(--border);border-radius:var(--r)}
.hm-baris{display:flex;align-items:center;gap:8px;padding:10px 8px 10px 12px;min-height:58px}
.hm-baris+.hm-baris{border-top:1px solid var(--border)}
.hm-baris .btn{height:32px;padding:0 10px;font-size:13px}
.inisial{flex:0 0 32px;height:32px;border-radius:50%;display:grid;place-items:center;background:var(--muted);font-weight:600;font-size:13px}
.hm-nama{flex:1;min-width:0;line-height:1.35}
.hm-nama b{display:block;font-weight:500;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.hm-nama small{color:var(--muted-fg);font-size:12px;font-variant-numeric:tabular-nums}
.hm-pindah{width:100%;font:inherit;color:inherit;text-align:left;background:none;cursor:pointer}
.hm-pindah:hover,.hm-pilih:hover{background:var(--muted)}
.hm-pindah .lanjut{color:var(--muted-fg);font-size:20px;line-height:1}
.hm-pilih{flex:1;min-width:0;display:flex;align-items:center;gap:8px;padding:6px 8px;margin:-6px 0;border:0;border-radius:var(--r);
  font:inherit;color:inherit;text-align:left;background:none;cursor:pointer}
.ruang{flex:0 0 32px}
.hm-pilih .tanda{flex:0 0 20px;height:20px;color:var(--primary);visibility:hidden}
.hm-pilih[aria-checked=true] .tanda{visibility:visible}
.hm-pilih[aria-checked=true] b{color:var(--primary)}
.isian{flex:1;min-width:0;height:36px;padding:0 10px;font:inherit;font-size:14px;color:inherit;background:var(--bg);
  border:1px solid var(--border);border-radius:var(--r);outline:none}
.isian:focus{border-color:var(--ring);box-shadow:0 0 0 3px color-mix(in srgb,var(--ring) 50%,transparent)}
.hm-field{display:flex;flex-direction:column;gap:6px}
.hm-field label{font-size:13px;font-weight:500}
.hm-pesan{font-size:13px;padding:8px 12px;border-radius:var(--r)}
.hm-pesan:empty{display:none}
.hm-pesan.ok{background:color-mix(in srgb,#16a34a 12%,transparent);color:#15803d}
.hm-pesan.err{background:color-mix(in srgb,var(--destructive) 10%,transparent);color:var(--alert-text-danger,#b91c1c)}
.hm-tengah{display:flex;flex-direction:column;align-items:center;text-align:center;gap:6px;padding:4px 0}
.hm-tengah h3{margin:8px 0 0;font-size:16px;font-weight:600;line-height:1.35}
/* the microphone: its ring follows the level, filled while speech is heard */
.mik{position:relative;width:84px;height:84px;border-radius:50%;display:grid;place-items:center;background:var(--muted);color:var(--fg);--lv:0;
  transition:background-color .2s,color .2s}
.mik::before{content:"";position:absolute;inset:0;border-radius:50%;background:color-mix(in srgb,var(--primary) 20%,transparent);
  transform:scale(calc(1 + var(--lv) * .55));transition:transform .08s linear}
.mik svg{position:relative;width:30px;height:30px}
.mik.dengar{background:var(--primary);color:var(--primary-fg)}
.mik.ok{background:#16a34a;color:#fff}
.mik.err{background:color-mix(in srgb,var(--destructive) 14%,transparent);color:var(--alert-text-danger,#b91c1c)}
.titik{display:flex;gap:8px;justify-content:center}
.titik span{width:28px;height:28px;border-radius:50%;display:grid;place-items:center;font-size:12px;font-weight:600;
  border:1px solid var(--border);color:var(--muted-fg);transition:background-color .2s,box-shadow .2s,color .2s}
.titik .ok{background:var(--primary);border-color:var(--primary);color:var(--primary-fg)}
.titik .kini{border-color:var(--primary);color:var(--fg);box-shadow:0 0 0 3px color-mix(in srgb,var(--primary) 25%,transparent)}
.umpan{min-height:21px;font-size:13px;color:var(--muted-fg)}
.umpan.ok{color:#15803d}
.umpan.err{color:var(--alert-text-danger,#b91c1c)}
.hm-tips{margin:0;padding:10px 12px 10px 30px;border-radius:var(--r);background:var(--muted);color:var(--muted-fg);font-size:13px}
.utama{position:relative;flex:1;min-height:0;display:flex;flex-direction:column;container-type:size}
.log{flex:1;overflow-y:auto;overscroll-behavior:contain;scrollbar-width:thin;padding:16px;display:flex;flex-direction:column;gap:20px;
  -webkit-mask-image:linear-gradient(to bottom,#000 calc(100% - 24px),transparent);mask-image:linear-gradient(to bottom,#000 calc(100% - 24px),transparent);
  transition:opacity .28s ease,transform .45s ${EASE}}
.log::after{content:"";flex:0 0 4px}
.bicara .log{opacity:0;transform:translateY(12px) scale(.985)}
.msg{min-width:0;overflow-wrap:anywhere;font-size:14px;line-height:1.625;animation:naik .32s ${EASE} both}
@keyframes naik{from{opacity:0;transform:translateY(6px)}}
.u{align-self:flex-end;max-width:80%;padding:8px 12px;border-radius:12px;background:var(--primary);color:var(--primary-fg);white-space:pre-wrap}
.b{align-self:stretch;max-width:100%}
.b.lisan{white-space:pre-wrap}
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
.bisa{margin:8px 0 12px;padding-left:20px;font-size:14px;line-height:1.5}
.bisa li{list-style:disc;margin:4px 0}
.chips{display:flex;flex-direction:column;gap:8px;align-items:flex-start;margin-top:12px}
.chips button{border:1px solid var(--border);background:var(--bg);border-radius:var(--r);padding:8px 12px;
  text-align:left;font-size:13px;font-weight:500;line-height:1.4;box-shadow:0 1px 2px 0 rgb(0 0 0/.05);transition:background-color .15s}
.chips button:hover{background:var(--muted)}
/* what the voice model looked at, under the spoken question */
.alat{display:flex;flex-wrap:wrap;gap:6px;margin-top:-12px}
.alat span{font-size:12px;font-weight:500;color:var(--muted-fg);background:var(--muted);border-radius:999px;padding:2px 10px}
.note{align-self:center;text-align:center;color:var(--muted-fg);font-size:12.5px}
.note button{font-weight:600;font-size:12.5px;color:var(--fg);background:none;border:0;padding:2px 6px;text-decoration:underline}
.prog{padding:0 16px 8px;font-size:13px;color:var(--muted-fg)}
.prog:empty{display:none}
.langkah{display:flex;flex-direction:column;gap:4px;padding:0 16px 8px;font-size:13px;color:var(--muted-fg)}
.langkah:empty{display:none}
.langkah .ok::before{content:"✓";display:inline-block;width:16px;color:var(--fg)}
.langkah .kini::before{content:"";display:inline-block;width:8px;height:8px;margin:0 8px 1px 2px;border-radius:50%;
  background:var(--fg);animation:denyut 1.2s ease-in-out infinite}
.langkah .kini .teks{background:linear-gradient(90deg,var(--muted-fg) 35%,var(--fg) 50%,var(--muted-fg) 65%) 0 0/250% 100%;
  -webkit-background-clip:text;background-clip:text;color:transparent;animation:kilau 2s linear infinite}
.langkah .dtk{margin-left:6px;font-variant-numeric:tabular-nums}
@keyframes kilau{from{background-position:100% 0}to{background-position:0 0}}
@keyframes denyut{50%{opacity:.25}}
/* talking: the orb alone in the middle; with the first words it moves up and the captions get the room below */
.suara{position:absolute;inset:0;display:grid;grid-template-rows:1fr 0fr;justify-items:center;padding:0 16px;
  opacity:0;visibility:hidden;transition:opacity .25s ease,visibility 0s .25s,grid-template-rows .6s ${EASE};--k:1}
.bicara .suara{opacity:1;visibility:visible;transition:opacity .35s ease .1s,grid-template-rows .6s ${EASE}}
.suara.cc{grid-template-rows:0fr 1fr;--k:.56}
@container (max-height:520px){.suara{--k:.72}.suara.cc{--k:.42}}
.panggung{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:6px;padding:14px 0 8px}
/* the orb (asisten/orb.js) is drawn at one size (a 340px canvas); --k scales the drawing, so a resize never redraws its canvas */
.orb{position:relative;width:calc(196px*var(--k));height:calc(196px*var(--k));transition:width .6s ${EASE},height .6s ${EASE}}
.orb>div{position:absolute;left:50%;top:50%;width:340px;height:340px;translate:-50% -50%;scale:var(--k);
  transition:scale .6s ${EASE};pointer-events:none}
.keadaan{color:var(--muted-fg);font-size:13px;min-height:20px;text-align:center}
.kata{justify-self:stretch;min-height:0;overflow-y:auto;overscroll-behavior:contain;scrollbar-width:none;padding:14px 2px 0;
  font-size:clamp(16px,4.4cqw,20px);line-height:1.45;letter-spacing:-.01em;overflow-wrap:anywhere;
  -webkit-mask-image:linear-gradient(#0000,#000 22px);mask-image:linear-gradient(#0000,#000 22px)}
.kata::-webkit-scrollbar{display:none}
.kata p{margin:0 0 14px}
.kata .ku{color:var(--muted-fg);font-style:italic;font-size:.82em}
.kata span{animation:pudar .9s ease-out both}  /* the newest words arrive pale */
@keyframes pudar{from{opacity:.3}}
/* the text box with its one round button: wave (talk) while empty, arrow (send) once typed, cross while talking */
form{display:flex;align-items:flex-end;gap:6px;margin:0 12px 12px;padding:6px 6px 6px 12px;
  border:1px solid var(--border);border-radius:22px;background:var(--bg);
  box-shadow:0 1px 2px 0 rgb(0 0 0/.05);transition:border-color .15s,box-shadow .15s}
form:focus-within{border-color:var(--ring);box-shadow:0 0 0 3px color-mix(in srgb,var(--ring) 50%,transparent)}
textarea{flex:1;resize:none;font:inherit;font-size:14px;color:inherit;background:transparent;border:0;padding:7px 0;
  min-height:36px;max-height:140px;outline:none;field-sizing:content}  /* ponytail: grows in Chrome/Edge; Safari/Firefox scroll */
textarea::placeholder{color:var(--muted-fg)}
.go{flex:0 0 36px;width:36px;height:36px;border-radius:50%;border:0;display:grid;place-items:center;padding:0;
  background:var(--primary);color:var(--primary-fg);transition:opacity .15s,transform .15s}
.go:hover{opacity:.9}.go:active{transform:scale(.92)}
.go svg{width:20px;height:20px;fill:none;stroke:currentColor;stroke-width:2.1;stroke-linecap:round;stroke-linejoin:round;
  animation:putar .3s cubic-bezier(.2,1.3,.4,1)}
@keyframes putar{from{opacity:0;transform:scale(.5) rotate(-45deg)}}
@media (pointer:coarse){textarea{font-size:16px}.go{flex-basis:40px;width:40px;height:40px}}
[disabled]{opacity:.5;cursor:default;pointer-events:none}
@media (prefers-reduced-motion:reduce){*{transition-duration:.01s!important;transition-delay:0s!important;animation:none!important}
  .langkah .kini .teks{background:none;color:var(--muted-fg)}}
@media (max-width:480px){.panel{position:fixed;left:12px;right:12px;bottom:108px;width:auto;height:calc(100vh - 134px);height:calc(100dvh - 134px)}.kb{display:none}}
`;

const ICON = {
	x: '<path d="M6 6l12 12M18 6L6 18" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>',
	baru: '<path d="M4 12a8 8 0 1 0 3-6.2M4 4v5h5" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>',
	// Lucide's mic and mic-off
	mic: '<g fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="2" width="6" height="12" rx="3"/><path d="M19 10v1a7 7 0 0 1-14 0v-1M12 18v4"/></g>',
	pensil: '<path d="M12 20h9M16.4 3.6a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4Z" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>',
	sampah: '<path d="M3 6h18M8 6V4h8v2M19 6l-1 14H6L5 6M10 11v6M14 11v6" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>',
	putar: '<path d="M8 5.5v13l10.5-6.5Z" fill="currentColor"/>',
	henti: '<rect x="7" y="7" width="10" height="10" rx="1.5" fill="currentColor"/>',
	tambah: '<path d="M12 5v14M5 12h14" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>',
	cek: '<path d="M5 12.5l4.5 4.5L19 7.5" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/>',
	awas: '<path d="M12 8v5M12 16.5v.5" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"/><circle cx="12" cy="12" r="9.5" fill="none" stroke="currentColor" stroke-width="2"/>',
	micMati: '<g fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M2 2l20 20M18.9 13.9A7 7 0 0 0 19 12v-2M5 10v2a7 7 0 0 0 12 5M15 9.3V5a3 3 0 0 0-5.7-1.3M9 9v3a3 3 0 0 0 5.1 2.1M12 19v3"/></g>',
};
const svg = (name) => `<svg viewBox="0 0 24 24" aria-hidden="true">${ICON[name]}</svg>`;
// the round button's three faces (the cow ERP's): wave = talk, arrow = send, cross = end the voice session
const WAJAH = { wave: "M4 8.2v3.6M8 4.6v10.8M12 6.6v6.8M16 8.6v2.8", arrow: "M10 16V4.5M5 9l5-5 5 5", cross: "M5.5 5.5l9 9M14.5 5.5l-9 9" };
const MARK = '<img src="/assets/bpt/images/perta-pas-mark.svg" alt="" aria-hidden="true">'; // the button's face (bpt/brand.py MARK)

// the empty chat's examples and hint, by the user's topics (peran.boot `bpt_asisten_topik`, bpt.asisten.topik): an
// SPBE-only user never reads about BPTs, a BPT-only user never about SPBEs (Abel 2026-12-09)
const CONTOH = {
	bpt: [
		"Berapa tabung diretest hari ini, dan berapa yang afkir?",
		"Stasiun mana yang sedang tidak jalan?",
		"Bandingkan jumlah afkir per alasan selama seminggu terakhir.",
	],
	spbe: [
		"Berapa truk masuk SPBE hari ini?",
		"Truk mana yang masih di dalam SPBE?",
		"Truk apa saja yang ditahan di gate minggu ini?",
	],
};
const LINGKUP = { bpt: "BPT, produksi dan stok", spbe: "SPBE dan gate-nya" };
// what it can do, in the empty chat (Abel 2026-12-27: users did not know); the first line is per topic, "Peta BPT Live"
// only where the user has it
const BISA = [
	(l) => `Menjawab soal data ${l}, dan membandingkannya`,
	() => "Membuat grafik dan laporan, lalu mengunduhnya sebagai Excel, PDF, atau PowerPoint",
	() => (topikSaya().includes("bpt") ? "Membuka halaman untuk Anda dan menggerakkan tampilan BPT Live" : "Membuka halaman untuk Anda"),
	() => "Menjelaskan cara memakai aplikasi ini",
	() => (frappe.boot.bpt_asisten_suara ? "Ngobrol langsung lewat suara: tekan tombol gelombang" : ""),
];
const BANTU = "Fitur apa saja yang bisa saya pakai?"; // help with the app itself, for everyone
const topikSaya = () => ["bpt", "spbe"].filter((t) => (frappe.boot.bpt_asisten_topik || []).includes(t));
function contoh() {
	const t = topikSaya();
	return [...(t.length > 1 ? [...CONTOH.bpt.slice(0, 2), CONTOH.spbe[0]] : CONTOH[t[0]] || []), BANTU];
}

const FORMAT_UNDUH = [["xlsx", "Excel"], ["pdf", "PDF"], ["pptx", "PowerPoint"]];

// "download excel", "unduh pdf dan ppt", typed (Abel 2026-11-09; spoken, Gemini calls unduh_laporan). Alone it downloads
// the last report in the chat, with no question to the server; inside a question ("buat laporan … terus download excel")
// the files come once that report is made. Returns null, or {format: [...], saja: true when nothing but the command}.
const UNDUH_KATA = /\b(?:down\s?load\w*|donlot\w*|(?:di|meng)?unduh\w*)\b/gi;
const UNDUH_FORMAT = [
	["xlsx", /\b(?:excel|eksel|xlsx?|spreadsheet)(?:nya)?\b/gi],
	["pdf", /\bpdf(?:nya)?\b/gi],
	["pptx", /\b(?:pptx?|power\s?point|powerpoin|slide)(?:nya)?\b/gi],
];
// words that may sit around the command alone; any other word makes it a question for the server
const UNDUH_SISA =
	/\b(?:tolong|coba|dong|ya|yah|aja|saja|deh|sih|bro|bang|kak|pak|bu|mas|mbak|lagi|juga|sekarang|semua\w*|dan|sama|serta|terus|lalu|file\w*|berkas\w*|laporan\w*|report\w*|nya|tadi|itu|ini|yang|terakhir|dalam|dlm|sebagai|format|jadi|ke|versi|bentuk|please)\b/gi;
// a yes to the offer under a typed report ("Mau diunduh sebagai PDF atau Excel?", Abel 2026-12-09)
const UNDUH_IYA = /\b(?:iya|ya|yes|yup|boleh|oke|ok|okay|mau|gas|siap|bisa|silakan|silahkan|dua\w*|kedua\w*)\b/gi;
// `tawar`: the last answer was a report with that offer, so "pdf", "excel aja" or "iya" alone answer it
function mintaUnduh(text, tawar = false) {
	const ada = (re) => text.search(re) >= 0; // search ignores a /g regex's lastIndex
	const kata = ada(UNDUH_KATA);
	if (!kata && !tawar) return null;
	const format = UNDUH_FORMAT.filter(([, re]) => ada(re)).map(([f]) => f);
	let sisa = text.replace(UNDUH_KATA, " ");
	for (const [, re] of UNDUH_FORMAT) sisa = sisa.replace(re, " ");
	const iya = tawar && ada(UNDUH_IYA);
	if (tawar) sisa = sisa.replace(UNDUH_IYA, " ");
	sisa = sisa.replace(UNDUH_SISA, " ").replace(/[\s,.!?&+/-]+/g, "");
	if (!kata) return !sisa && (format.length || iya) ? { format: format.length ? format : ["pdf", "xlsx"], saja: true } : null;
	if (!format.length) return null;
	return { format, saja: !sisa };
}

// "jawab pakai suara", "bacakan": a typed question asking for a spoken answer goes into a voice session (Abel 2026-11-09)
const MINTA_SUARA = /\b(?:pake|pakai|pakek|dengan|lewat|via)\s+suara\b|\bsuarakan\b|\bbacakan\b/i;

// voice: a tap of the right Option key (right Alt elsewhere), labelled with the key's own symbol on a Mac
const KEY = window.frappe?.utils?.is_mac?.() ? "ketuk ⌥ kanan" : "ketuk Alt kanan";

// what each tool is doing, while the voice model waits for it (bpt.asisten._langkah's words)
const LANGKAH = {
	ringkasan_bpt: () => "Membaca ringkasan BPT…",
	ringkasan_spbe: () => "Membaca ringkasan SPBE…",
	struktur_data: (a) => `Memeriksa data ${__(a.doctype || "")}…`,
	cari_data: (a) => `Mencari di ${__(a.doctype || "data")}…`,
	buka_dokumen: (a) => `Membuka ${__(a.doctype || "dokumen")}…`,
	buat_laporan: () => "Menyusun laporan…",
	kendali_twin: () => "Menyiapkan BPT Live…",
	buka_halaman: () => "Menyiapkan halaman…",
	unduh_laporan: () => "Mengunduh laporan…",
};

// ---------- Gemini Live audio: 16-bit little-endian PCM both ways, base64 on the wire (ported from the cow ERP)
const b64 = (pcm) => {
	const u8 = new Uint8Array(pcm.buffer, pcm.byteOffset, pcm.byteLength);
	let s = "";
	for (let i = 0; i < u8.length; i += 0x8000) s += String.fromCharCode(...u8.subarray(i, i + 0x8000));
	return btoa(s);
};
function pcmOf(data) {
	const bytes = Uint8Array.from(atob(data), (ch) => ch.charCodeAt(0));
	return new Int16Array(bytes.buffer, 0, bytes.length >> 1);
}
// The microphone, in the audio thread: whatever rate the device runs at -> 16 kHz mono, 40 ms chunks.
// ponytail: box-filter resampling (each output sample is the mean of the inputs it covers): fine for speech; use a
// proper low-pass if recognition suffers on a noisy mic.
const MIC = `registerProcessor("bpt-mic", class extends AudioWorkletProcessor {
	constructor() { super(); this.out = new Int16Array(640); this.n = this.sum = this.cnt = this.pos = 0; }
	process(inputs) {
		const x = inputs[0][0];
		if (!x) return true;
		for (let i = 0; i < x.length; i++) {
			this.sum += x[i]; this.cnt++; this.pos += 16000;
			if (this.pos < sampleRate) continue;
			this.pos -= sampleRate;
			this.out[this.n++] = Math.max(-1, Math.min(1, this.sum / this.cnt)) * 32767;
			this.sum = this.cnt = 0;
			if (this.n === this.out.length) { this.port.postMessage(this.out.slice()); this.n = 0; }
		}
		return true;
	}
});`;
let micUrl;
const MIC_ERR = {
	NotAllowedError:
		"Izinkan mikrofon di browser untuk bicara. Di Mac, izinkan juga di Pengaturan Sistem → Privasi & Keamanan → Mikrofon.",
	NotFoundError: "Mikrofon tidak ditemukan di perangkat ini.",
	NotReadableError: "Mikrofon sedang dipakai aplikasi lain. Tutup aplikasi itu, lalu coba lagi.",
};
const EARLY = 375; // microphone chunks (40 ms each) kept while the connection is being made: 15 s
const DIAM = 180000; // ms without a word from either side before a voice session ends itself
const INGAT = 12; // turns of the chat a new voice session is told
// the SPBE pages' own SPBE select: what `layarSitus` reads and `pilihSpbe` sets
const PILIH_SPBE = { "data-kendaraan": ".pilih-spbe", "kejadian-gate": ".kj-spbe", "cctv-gate": ".c-spbe", "dokumen-spa-lo": ".f-spbe", "laporan-spbe": ".ls-spbe" };

// The vendored Gemini SDK (bpt/public/vendor, 1.3 MB, from the cow ERP), fetched while the page is idle so a tap does
// not wait for it. Imported by a variable URL, so esbuild leaves it out of this bundle. A failed download is not kept: the next try asks again under a new URL.
// Named .js, not .mjs: the frontend image's nginx serves .mjs as application/octet-stream, which a browser refuses
// as a module (the voice never loaded on the demo or the cloud, 2026-12-09).
const VENDOR = "/assets/bpt/vendor/";
const muat = (url) => import(url);
let sdkP, sdkTry = 0;
const sdk = () =>
	(sdkP ||= muat(`${VENDOR}genai.js${sdkTry ? `?r=${sdkTry}` : ""}`).catch((e) => {
		sdkP = null;
		sdkTry++;
		throw e;
	}));

const HTML = `
<div class="panel" role="dialog" aria-label="Asisten PERTA PAS">
  <header>
    <div class="t">Asisten PERTA PAS<small>hanya membaca data<span class="kb"> · ${KEY} untuk bicara</span></small></div>
    <button class="ib" id="halo" type="button" hidden></button>
    <button class="ib" id="baru" title="Percakapan baru" aria-label="Percakapan baru">${svg("baru")}</button>
    <button class="ib" id="tutup" title="Tutup" aria-label="Tutup">${svg("x")}</button>
  </header>
  <div class="utama" id="utama">
    <div class="log" id="log" role="log" aria-live="polite"></div>
    <div class="suara" id="suara" inert>
      <div class="panggung"><div class="orb" id="orb" aria-hidden="true"><div></div></div>
        <div class="keadaan" id="keadaan" role="status"></div></div>
      <div class="kata" id="kata" role="log" aria-live="polite"></div>
    </div>
  </div>
  <div class="langkah" id="langkah" aria-live="polite"></div>
  <div class="prog" id="prog"></div>
  <form id="form">
    <textarea id="q" rows="1" maxlength="8000" placeholder="Tanya data ${topikSaya().map((t) => t.toUpperCase()).join(" atau ")}…" aria-label="Pertanyaan"></textarea>
    <button class="go" id="go" type="submit"></button>
  </form>
  <div class="hm" id="hm" role="dialog" aria-modal="true" aria-labelledby="hmJudul" hidden>
    <div class="hm-kartu" tabindex="-1">
      <div class="hm-kepala"><div class="hm-judul" id="hmJudul"></div>
        <button class="ib" id="hmTutup" type="button" title="Tutup" aria-label="Tutup">${svg("x")}</button></div>
      <div class="hm-isi" id="hmIsi"></div>
    </div>
  </div>
</div>
<div class="lebar" id="lebar" role="dialog" aria-modal="true" aria-label="Laporan diperbesar" hidden>
  <div class="isi" tabindex="-1"><button class="ib" id="lebarTutup" type="button" title="Tutup" aria-label="Tutup">${svg("x")}</button><div class="b" id="lebarIsi"></div></div>
</div>
<button class="fab" id="fab" title="Asisten PERTA PAS · ${KEY} untuk bicara" aria-label="Asisten PERTA PAS">${MARK}</button>`;

// a POST to bpt, its message or an Error with a text for the user: never Frappe's dialog (no error dialog on a kept
// screen, Jesse 2026-10-21). `keepalive`-free: nothing here outlives the page.
async function panggil(method, args) {
	let res;
	try {
		res = await fetch(`/api/method/${method}`, {
			method: "POST",
			headers: { "X-Frappe-CSRF-Token": frappe.csrf_token, "Content-Type": "application/json", Accept: "application/json" },
			body: JSON.stringify(args),
		});
	} catch (e) {
		throw new Error("Server tidak bisa dihubungi. Periksa sambungan, lalu coba lagi.");
	}
	if (!res.ok) throw new Error(await pesanServer(res));
	return (await res.json()).message;
}

async function pesanServer(res, bawaan = "Asisten sedang bermasalah. Coba lagi sebentar lagi.") {
	try {
		const j = await res.json();
		if (j.session_expired || res.status === 403) return "Sesi berakhir atau akses ditolak; muat ulang halaman.";
		const m = JSON.parse(JSON.parse(j._server_messages)[0]).message;
		// Frappe messages can carry markup; DOMParser builds an inert document, so this only reads the text
		return (m && new DOMParser().parseFromString(m, "text/html").body.textContent.trim()) || bawaan;
	} catch (e) {
		return bawaan;
	}
}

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
	const log = $("log"), prog = $("prog"), q = $("q"), go = $("go"), fab = $("fab");
	const utama = $("utama"), lapisan = $("suara"), kata = $("kata"), keadaan = $("keadaan");

	// terakhir: the last report's buttons; detached once the chat is cleared, so isConnected tells if it is still there
	let history = [], busy = false, reqId = null, terakhir = null, tawar = false;
	let v = null; // the voice session while one runs
	const wave = new Float32Array(256);
	// the orb is there before the first tap (idle: it shows nothing); PERTA PAS blue, no download (asisten/orb.js)
	const orb = mountOrb(root.querySelector(".orb>div"), { size: 340 });
	setTimeout(() => sdk().catch(() => {}), 1500);

	const scroll = () => (log.scrollTop = log.scrollHeight);
	// While a typed answer is on its way (Samuel via Abel 2026-11-09: people didn't know what it was doing): the steps so
	// far, ticked, the current one pulsing with the seconds since the question. The clock runs even when realtime is down.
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
		if (!jalan) jalan = { daftar: [t], mulai: Date.now(), jam: setInterval(gambarLangkah, 1000) };
		else if (jalan.daftar.at(-1) !== t) jalan.daftar.push(t);
		gambarLangkah();
	};
	const langkahSelesai = () => {
		if (jalan) clearInterval(jalan.jam);
		jalan = null;
		gambarLangkah();
	};

	function bubble(cls, text, sebelum) {
		const d = document.createElement("div");
		d.className = `msg ${cls}`;
		d.textContent = text;
		log.insertBefore(d, sebelum?.isConnected ? sebelum : null);
		scroll();
		return d;
	}

	function kosong() {
		log.innerHTML = "";
		const d = bubble("b", "");
		const p = document.createElement("p");
		p.className = "hint";
		p.textContent = "Halo, saya Asisten PERTA PAS. Saya bisa membantu:";
		const bisa = document.createElement("ul");
		bisa.className = "bisa";
		for (const kata of BISA.map((f) => f(topikSaya().map((t) => LINGKUP[t]).join(" serta "))).filter(Boolean)) {
			const li = document.createElement("li");
			li.textContent = kata;
			bisa.appendChild(li);
		}
		const batas = document.createElement("p");
		batas.className = "hint";
		batas.textContent = "Saya hanya membaca data sesuai izin Anda, tidak mengubah apa pun. Coba tanya:";
		const chips = document.createElement("div");
		chips.className = "chips";
		for (const c of contoh()) {
			const b = document.createElement("button");
			b.type = "button";
			b.textContent = c;
			b.onclick = () => kirimTanya(c);
			chips.appendChild(b);
		}
		d.append(p, bisa, batas, chips);
	}

	// An answer: Claude's (r.markdown, r.html sanitized on the server by nh3) or a report the voice model made (r.html is
	// the server-built preview). `r` stays mutable: a spoken report gets its summary when the turn ends (commit).
	function jawaban(r, sebelum) {
		const d = bubble("b", "", sebelum);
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
		salin.onclick = () => frappe.utils.copy_to_clipboard(r.markdown || d.textContent); // also works on a plain-http Desk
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
		// typed only: in a voice session the model asks it aloud (suara.SUARA_TAMBAHAN)
		tawar = !!r.laporan && !v;
		if (tawar) {
			const p = document.createElement("p");
			p.textContent = "Mau laporan ini diunduh sebagai PDF atau Excel?";
			d.appendChild(p);
		}
		scroll();
		// a long answer is read from its question down, not from its end (short ones stay at the bottom)
		const tanya = d.previousElementSibling;
		if (tanya && !v) log.scrollTop += tanya.getBoundingClientRect().top - log.getBoundingClientRect().top - 16;
		return d;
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
			if (!res.ok) throw new Error(await pesanServer(res, "Gagal mengunduh."));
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
	// the site the screen shows, for "BPT ini" (Abel 2026-12-09: on PT Dewata Gas the answer was another BPT's) and
	// "SPBE ini" (2026-12-24): a site's name or a gate code; the server keeps it only when it is one of the asker's
	function layarSitus() {
		const [a, b, c] = frappe.get_route();
		if (PILIH_SPBE[a]) return frappe.pages[a]?.querySelector(PILIH_SPBE[a])?.value || "";
		if (a === "spbe-live") return frappe.pages[a]?.ctl?.layar?.() || "";
		if (a === "Form" && b === "SPBE") return c || "";
		if (a === "bpt-live") return window.bpt?.live?.twin?.layar?.() || "";
		if (a === "Form" && b === "Plant Floor") return c || "";
		if (a === "query-report") return frappe.query_report?.get_filter_value?.("plant_floor") || "";
		if (a === "dasbor-proses") return frappe.pages["dasbor-proses"]?.page?.fields_dict?.plant_floor?.get_value?.() || "";
		return "";
	}

	async function kendaliTwin(gerak) {
		if (frappe.get_route_str() !== "bpt-live") {
			const pf = gerak.find((g) => g.bpt)?.bpt;
			if (pf) frappe.route_options = { plant_floor: pf };
			frappe.set_route("bpt-live");
		}
		let twin = null;
		for (let i = 0; i < 75 && !(twin = window.bpt?.live?.twin); i++) await new Promise((ok) => setTimeout(ok, 200));
		if (!twin) return bubble("b err", "BPT Live belum siap; coba lagi sebentar.");
		if (!twin.perintah) return bubble("b err", "BPT Live perlu dimuat ulang: tekan Cmd+Shift+R, lalu coba lagi.");
		gerak.forEach((g, i) => setTimeout(() => twin.perintah(g), i * 1300));
	}

	// buka_halaman: a list with filters, a query report with filter values or a record's form, all checked on the server
	// as this user (bpt.asisten.buka_halaman). Desk's list and report views read frappe.route_options when they show.
	// set_route also re-shows the screen already open when there are options: it drops the URL query the list or report
	// wrote (which they would read before route_options)
	function bukaHalaman(b) {
		if (Object.keys(b.route_options || {}).length) frappe.route_options = b.route_options;
		frappe.set_route(...b.route);
		if (b.pilih && PILIH_SPBE[b.route[0]]) pilihSpbe(b.route[0], b.pilih);
	}
	// an SPBE page on the SPBE that was asked for: its own select, once the page has loaded its list
	async function pilihSpbe(hal, nilai) {
		for (let i = 0; i < 75; i++) {
			const s = frappe.pages[hal]?.querySelector(PILIH_SPBE[hal]);
			if ([...(s?.options || [])].some((o) => o.value === nilai)) {
				if (s.value === nilai) return;
				s.value = nilai;
				return s.dispatchEvent(new Event("change", { bubbles: true })); // the page's jQuery handler hears it
			}
			await new Promise((ok) => setTimeout(ok, 200));
			if (frappe.get_route()[0] !== hal) return; // left meanwhile
		}
	}

	const klikUnduh = (acts, format) => {
		for (const f of format) acts.querySelector(`[data-format="${f}"]`)?.click();
	};

	// "download excel" alone, typed or by the voice model's unduh_laporan: the last report's own buttons, so the file is
	// the one on screen. Returns whether there was one.
	function unduhTerakhir(format) {
		if (!terakhir?.isConnected) {
			bubble("b", "Belum ada laporan di chat ini. Minta dulu, misalnya: buat laporan retest minggu ini.");
			return false;
		}
		const nama = format.map((f) => FORMAT_UNDUH.find(([k]) => k === f)[1]);
		const daftar = `${nama.length > 1 ? nama.slice(0, -1).join(", ") + " dan " : ""}${nama.at(-1)}`;
		if (!v) bubble("b", `Mengunduh laporan sebagai ${daftar}. Rinciannya ada di layar dan di file ${daftar} yang diunduh.`);
		klikUnduh(terakhir, format);
		return true;
	}

	// the last n turns, starting with a question
	const riwayat = (n) => {
		const h = history.slice(-n);
		return h[0]?.role === "assistant" ? h.slice(1) : h;
	};

	// ----- typed questions: Claude. While a voice session runs, the text goes into it and the answer comes back spoken.
	async function kirimTanya(text) {
		text = (text || "").trim();
		if (!text || busy) return;
		if (v) {
			if (!v.session) return v.antre.push(text); // still connecting: sent as soon as it opens
			commit(v); // what follows is a new turn
			v.live.user = { text, el: bubble("u", text), line: said(v, "user", text) };
			v.session.sendRealtimeInput({ text });
			return;
		}
		if (MINTA_SUARA.test(text)) {
			startVoice([text]);
			return;
		}
		bubble("u", text);
		const minta = mintaUnduh(text, tawar);
		tawar = false;
		if (minta?.saja) return unduhTerakhir(minta.format); // not in history: it is no question for the model
		history.push({ role: "user", content: text });
		const h = riwayat(12);
		busy = true;
		dress();
		reqId = Math.random().toString(36).slice(2);
		prog.textContent = "";
		langkah("Memahami pertanyaan…");
		try {
			// the BPT open in BPT Live: a station move without a BPT runs there, so its names and count come from there
			const terbuka = window.bpt?.live?.twin?.terbuka?.() || "";
			const r = await frappe.xcall("bpt.asisten.tanya", { messages: JSON.stringify(h), request_id: reqId, terbuka, layar: layarSitus() }, "POST");
			if (r.error) throw new Error(r.error);
			history.push({ role: "assistant", content: r.markdown });
			jawaban(r);
			if (minta && r.laporan) klikUnduh(terakhir, minta.format); // "… terus download pdf": once the report is shown
			if (r.twin?.length) kendaliTwin(r.twin);
			if (r.buka?.route) bukaHalaman(r.buka);
		} catch (e) {
			history.pop(); // keep the history valid: it must end with an answered question
			bubble("b err", e instanceof Error ? e.message : "Gagal menghubungi server.");
		} finally {
			langkahSelesai();
			busy = false;
			reqId = null;
			dress();
		}
	}

	// The round button: send what is typed; with nothing typed, start talking or stop talking.
	const dress = () => {
		const [label, wajah] = q.value.trim() ? ["Kirim", "arrow"] : v ? ["Akhiri percakapan suara", "cross"] : [`Bicara (${KEY})`, "wave"];
		go.disabled = busy && !v;
		if (go.title === label) return;
		go.title = label;
		go.setAttribute("aria-label", label);
		go.innerHTML = `<svg viewBox="0 0 20 20" aria-hidden="true"><path d="${WAJAH[wajah]}"/></svg>`;
	};

	// ----- voice: Gemini Live from this browser, ported from the cow ERP's asisten.js (written from Google's Live API
	// docs as read on 2026-12-03, run against a real token that day):
	//   the token is used "as if it were an API key", Live API only, v1beta; the server locked the whole setup into it, so
	//   the model and config passed below change nothing (Google's own sample passes them too);
	//   sendRealtimeInput({audio | text}) with 16 kHz PCM in; serverContent.modelTurn.parts[].inlineData (24 kHz PCM) and
	//   the transcriptions out; every tool is BLOCKING (the model waits for the record, then speaks), answered with
	//   sendToolResponse; serverContent.interrupted drops the queued audio; goAway comes before the ~60-minute limit.
	// A new session knows what was said before, typed or spoken: the last turns go in first as clientContent (Abel
	// 2026-12-24: "Mulai lagi" started from nothing), which starts no answer by itself (turnComplete false).
	async function startVoice(antre = []) {
		if (v || busy) return;
		hmTutup(); // a recording in the voices' modal stops; the conversation needs the panel in view
		haloTutup(); // one microphone at a time: the wake phrase's listener gives way to the conversation
		buka();
		if (!isSecureContext || !navigator.mediaDevices?.getUserMedia || !window.AudioWorkletNode) {
			return bubble("b err", "Mikrofon hanya bisa dipakai lewat HTTPS dengan browser yang mendukungnya (Chrome, Edge, Safari). Pertanyaan tetap bisa diketik.");
		}
		// the audio context is made inside the tap, or the browser starts it suspended
		const me = (v = {
			ctx: new AudioContext(), playing: new Set(), playAt: 0, live: {}, cancelled: new Set(),
			pending: 0, mic: 0, lm: 0, lo: 0, early: [], antre: [...antre], laporan: [], t0: performance.now(), aktif: performance.now(),
		});
		// a timer, not `frame`: a hidden tab draws no frames, and that is where a forgotten session stays
		me.jaga = setInterval(() => v === me && diam(me) && endVoice("Percakapan suara ditutup karena lama tidak ada yang bicara.", true), 5000);
		me.ctx.resume?.().catch(() => {});
		kata.textContent = "";
		lapisan.classList.remove("cc");
		stage(true);
		frame();
		try {
			// Everything at once: the token (the server asks Google for it), the microphone, the SDK and the microphone's
			// worklet. The user is heard from the moment the microphone is on: what is said while the connection is still
			// being made is kept (up to 15 s) and sent first.
			const terbuka = window.bpt?.live?.twin?.terbuka?.() || "";
			const token = panggil("bpt.suara.sesi", { terbuka, layar: layarSitus() }).then((s) => {
				if (s?.error || !s?.token) throw new Error(s?.error || "Asisten suara belum bisa tersambung.");
				return s;
			});
			const mic = navigator.mediaDevices
				.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, channelCount: 1 } })
				.then((stream) => {
					me.stream = stream;
					if (v !== me) release(me); // ended while the browser was still asking
					return stream;
				});
			micUrl ||= URL.createObjectURL(new Blob([MIC], { type: "text/javascript" }));
			const mods = Promise.all([sdk(), me.ctx.audioWorklet.addModule(micUrl)]);
			const ears = Promise.all([mic, mods]).then(([stream]) => {
				if (v !== me) return;
				const ear = new AudioWorkletNode(me.ctx, "bpt-mic", { numberOfOutputs: 0 });
				me.ctx.createMediaStreamSource(stream).connect(ear);
				ear.port.onmessage = ({ data }) => {
					let sum = 0;
					for (const x of data) sum += x * x;
					me.mic = Math.sqrt(sum / data.length) / 32768;
					const audio = { data: b64(data), mimeType: "audio/pcm;rate=16000" };
					if (me.session) me.session.sendRealtimeInput({ audio });
					else if (me.early.length < EARLY) me.early.push(audio);
				};
				me.out = me.ctx.createAnalyser();
				me.out.fftSize = wave.length;
				me.out.connect(me.ctx.destination);
				me.hearing = true;
			});
			const [s, [{ GoogleGenAI }]] = await Promise.all([token, mods, ears]);
			if (v !== me) return;
			const ai = new GoogleGenAI({ apiKey: s.token, httpOptions: { apiVersion: "v1beta" } });
			const session = await ai.live.connect({
				model: s.model,
				config: s.config,
				callbacks: {
					onmessage: (m) => v === me && heard(me, m),
					onerror: () => {}, // a close always follows
					onclose: () => {
						if (v !== me || !me.session) return;
						endVoice(me.leaving ? "Sesi suara sudah mencapai batas waktunya." : "Sambungan suara terputus.", true);
					},
				},
			});
			if (v !== me) return session.close();
			const lalu = s.riwayat ? riwayat(INGAT) : []; // false: the voice may not cover all this chat is about (`suara.sesi`)
			if (lalu.length) {
				const turns = lalu.map((t) => ({ role: t.role === "user" ? "user" : "model", parts: [{ text: t.content.slice(0, 2000) }] }));
				session.sendClientContent({ turns, turnComplete: false });
			}
			for (const audio of me.early) session.sendRealtimeInput({ audio });
			me.early = [];
			me.session = session;
			for (const t of me.antre.splice(0)) kirimTanya(t);
		} catch (e) {
			if (v !== me) return;
			console.warn("asisten: voice", e?.name, e?.message); // the SDK's messages do not carry the token
			endVoice();
			bubble("b err", MIC_ERR[e?.name] || e?.message || "Asisten suara belum bisa tersambung. Coba lagi sebentar lagi.");
		}
	}

	function heard(me, m) {
		// one message from Gemini Live
		const sc = m.serverContent;
		if (m.goAway) me.leaving = true;
		for (const id of m.toolCallCancellation?.ids || []) me.cancelled.add(id);
		for (const fc of m.toolCall?.functionCalls || []) runTool(me, fc);
		if (!sc) return;
		if (sc.interrupted) {
			// the user spoke over the answer: stop it now
			for (const src of me.playing) {
				src.onended = null;
				src.stop();
			}
			me.playing.clear();
			me.playAt = 0;
		}
		for (const p of sc.modelTurn?.parts || []) if (p.inlineData?.data) play(me, p.inlineData);
		if (sc.inputTranscription?.text) caption(me, "user", sc.inputTranscription.text);
		if (sc.outputTranscription?.text) caption(me, "model", sc.outputTranscription.text);
		if (sc.turnComplete || sc.interrupted) commit(me);
	}
	// nobody talks: the microphone doesn't stay open to Google for the whole hour a session may last
	const diam = (me) => performance.now() - me.aktif > DIAM;
	function play(me, { data, mimeType }) {
		// gapless: each chunk starts where the one before ends
		const pcm = pcmOf(data);
		if (!pcm.length) return;
		const buf = me.ctx.createBuffer(1, pcm.length, +/rate=(\d+)/.exec(mimeType || "")?.[1] || 24000);
		const ch = buf.getChannelData(0);
		for (let i = 0; i < pcm.length; i++) ch[i] = pcm[i] / 32768;
		const src = me.ctx.createBufferSource();
		src.buffer = buf;
		src.connect(me.out || me.ctx.destination);
		me.playAt = Math.max(me.playAt, me.ctx.currentTime + 0.04);
		src.start(me.playAt);
		me.playAt += buf.duration;
		me.playing.add(src);
		src.onended = () => me.playing.delete(src);
	}
	// Captions: under the orb everything said in this session is written as it is spoken, the newest words pale; the
	// same words fill the thread underneath, so the conversation is there when the talking stops.
	// ponytail: the transcripts arrive on their own clock, so a question is placed above the answer that is forming;
	// words of a second question that land before the first turn completes join the first.
	function said(me, role, text, line) {
		line ||= kata.insertBefore(Object.assign(document.createElement("p"), { className: role === "user" ? "ku" : "" }),
			(role === "user" && me.live.model?.line) || null);
		line.appendChild(Object.assign(document.createElement("span"), { textContent: text }));
		lapisan.classList.add("cc");
		kata.scrollTop = kata.scrollHeight;
		return line;
	}
	function caption(me, role, text) {
		me.aktif = performance.now();
		// the question above the answer forming and above what the tools showed; the answer at the end
		const above = role === "user" ? me.live.model?.el || me.live.alat : null;
		const b = (me.live[role] ||= { text: "", el: bubble(role === "user" ? "u" : "b lisan", "", above) });
		b.text += text;
		b.el.textContent = b.text.trim();
		b.line = said(me, role, text, b.line);
	}
	function commit(me) {
		const u = me.live.user?.text.trim(), m = me.live.model?.text.trim();
		// a typed follow-up to Claude sees what was said
		if (u && m) history.push({ role: "user", content: u }, { role: "assistant", content: m });
		// a report made in this turn gets the spoken answer as its summary (what tanya's reports get from Claude's text)
		for (const r of me.laporan.splice(0)) {
			try {
				r.laporan = JSON.stringify({ ...JSON.parse(r.laporan), ringkasan: (m || "").slice(0, 6000) });
				r.markdown = m || "";
			} catch (e) {}
		}
		me.live = {};
	}
	// every tool but unduh_laporan runs on the server (read-only there, as this user); a chip shows what it looks at
	async function runTool(me, fc) {
		const args = fc.args || {};
		const teks = (LANGKAH[fc.name] || (() => "Membaca data…"))(args);
		if (!me.live.alat) {
			me.live.alat = log.appendChild(Object.assign(document.createElement("div"), { className: "alat" }));
		}
		me.live.alat.appendChild(Object.assign(document.createElement("span"), { textContent: teks.replace(/…$/, "") }));
		me.tool = teks;
		me.pending++;
		let response;
		try {
			if (fc.name === "unduh_laporan") {
				const format = (Array.isArray(args.format) ? args.format : []).filter((f) => FORMAT_UNDUH.some(([k]) => k === f));
				response = format.length && unduhTerakhir(format)
					? { result: "Unduhan dimulai." }
					: { error: format.length ? "Belum ada laporan di chat ini." : "Format harus xlsx, pdf atau pptx." };
			} else {
				const terbuka = window.bpt?.live?.twin?.terbuka?.() || "";
				const r = await panggil("bpt.suara.alat", { name: fc.name, args, terbuka, layar: layarSitus() });
				response = r.salah ? { error: r.hasil } : { result: r.hasil };
				if (v === me && !me.cancelled.has(fc.id)) {
					if (r.laporan) {
						// a report is for reading: the thread comes back while the conversation goes on
						me.laporan.push(Object.assign(r, { markdown: "" }));
						jawaban(r, me.live.model?.el);
						lihatLog(me);
					}
					if (r.twin?.length) kendaliTwin(r.twin);
					if (r.buka?.route) bukaHalaman(r.buka);
				}
			}
		} catch (e) {
			response = { error: e.message || "Gagal." };
		}
		me.pending--;
		if (v !== me || me.cancelled.has(fc.id) || !me.session) return;
		me.session.sendToolResponse({ functionResponses: [{ id: fc.id, name: fc.name, response }] });
	}
	function release(me) {
		// the microphone, the speaker and the socket; safe to call twice
		clearInterval(me.jaga);
		me.stream?.getTracks().forEach((t) => t.stop());
		if (me.ctx.state !== "closed") me.ctx.close();
		me.session?.close();
	}
	function endVoice(why, again) {
		const me = v;
		if (!me) return;
		v = null;
		cancelAnimationFrame(me.raf);
		commit(me);
		release(me);
		stage(false);
		prog.textContent = "";
		orb?.set({ state: "idle" });
		scroll();
		setTimeout(haloMulai, 800); // listen for "Halo Perta" again once the conversation's microphone is let go
		if (!why) return;
		const n = bubble("note", why);
		if (again) {
			const b = n.appendChild(Object.assign(document.createElement("button"), { type: "button", textContent: "Mulai lagi" }));
			b.onclick = () => (n.remove(), startVoice());
		}
	}

	// a report arrived while talking: the thread instead of the orb, the session's state on the line under it
	function lihatLog(me) {
		me.lihat = true;
		utama.classList.remove("bicara");
		log.inert = false;
		lapisan.inert = true;
		scroll();
	}
	// the voice view: the thread out and the orb in, or back; CSS animates both ways
	function stage(talk) {
		utama.classList.toggle("bicara", talk);
		fab.classList.toggle("on", talk);
		log.inert = talk;
		lapisan.inert = !talk;
		dress();
	}
	// Each frame: the line under the orb, and the orb's signal (it comes up from a dot, draws in while the user speaks
	// and swells with the assistant's voice).
	function frame() {
		const me = v;
		if (!me) return;
		me.raf = requestAnimationFrame(frame);
		const talking = me.playing.size > 0;
		if (talking || me.pending) me.aktif = performance.now();
		// no spinner while Gemini connects: the microphone is already on and what is said is kept
		const [txt, mode] = !me.hearing
			? ["", "listening"]
			: !me.session && me.early.length >= EARLY
				? ["Menyambungkan…", "listening"]
				: me.pending
					? [me.tool, "thinking"]
					: talking
						? ["", "speaking"]
						: ["Mendengarkan…", "listening"];
		if (keadaan.textContent !== txt) keadaan.textContent = txt;
		const baris = me.lihat ? `Sesi suara aktif · ${txt || "Berbicara…"}` : "";
		if (prog.textContent !== baris) prog.textContent = baris;
		let lo = 0;
		if (talking && me.out) {
			me.out.getFloatTimeDomainData(wave);
			for (const x of wave) lo += x * x;
			lo = Math.sqrt(lo / wave.length);
		}
		me.lo += (lo - me.lo) * 0.2;
		me.lm += (me.mic - me.lm) * 0.2;
		const input = Math.min(1, me.lm * 6), output = Math.min(1, me.lo * 5);
		const sig = `${mode} ${input.toFixed(1)} ${output.toFixed(1)}`; // tell the orb only what changed
		if (orb && sig !== me.sig) {
			me.sig = sig;
			orb.set({ state: mode, inputVolume: input, outputVolume: output });
		}
	}

	// ----- "Halo Perta" (Abel 2026-12-09): saying it starts the voice conversation, as a tap of ⌥ does. On by default once
	// the user has registered a voice (5 takes); the header's mic button opens the voices' modal (on/off, list, add, rename).
	// The microphone listens only while nothing else uses it: not while talking, not in a hidden tab, not after leaving.
	// A voice is the phrase's features (never audio), kept on the server per account (bpt.halo: Suara Halo, its own Voice ID),
	// so it follows the account to any browser and wakes only that account's Asisten. Off is this browser's choice.
	const haloBtn = $("halo");
	const akun = frappe.session?.user || "";
	const HALO_MATI = `bpt_halo_mati:${akun}`, TAKE = 5;
	// one way of saying it per take: 5 alike takes from one sitting missed the same voice the next day (Abel 2026-12-15)
	const GAYA = ["dengan suara biasa", "agak pelan", "agak cepat", "agak keras", "agak jauh dari mikrofon"];
	const halo = { suara: [], mati: false, dengar: null, rekam: null };
	try {
		localStorage.removeItem(`bpt_halo:${akun}`); // the browser-only voices of the first version
		halo.mati = localStorage.getItem(HALO_MATI) === "1";
	} catch (e) {}
	// kept only in the shape this version writes: anything else would throw in Pemicu
	const sahT = (T) => Array.isArray(T) && T.length >= 10 && T.every((c) => Array.isArray(c) && c.length === 12 && c.every(Number.isFinite));
	const sahSuara = (x) => x && typeof x.id === "string" && Array.isArray(x.templat) && x.templat.length === TAKE && x.templat.every(sahT) && x.ambang > 0 && x.ambang <= 0.25;
	async function haloMuat() {
		if (!haloBoleh()) return;
		try {
			halo.suara = ((await panggil("bpt.halo.daftar", {})) || []).filter(sahSuara);
		} catch (e) {
			console.warn("asisten: halo daftar", e?.message);
		}
		haloTutup();
		haloMulai();
		haloDress();
	}
	const haloBoleh = () => !!frappe.boot.bpt_asisten_suara && isSecureContext && !!navigator.mediaDevices?.getUserMedia && !!window.AudioWorkletNode;
	function haloDress() {
		const on = !!halo.suara.length && !halo.mati;
		const label = halo.rekam ? "Merekam suara “Halo Perta”" : !halo.suara.length ? "Daftarkan suara untuk memanggil dengan “Halo Perta”"
			: on ? "“Halo Perta” aktif · atur suara" : "“Halo Perta” mati · atur suara";
		haloBtn.setAttribute("aria-haspopup", "dialog");
		haloBtn.hidden = !haloBoleh();
		haloBtn.title = label;
		haloBtn.setAttribute("aria-label", label);
		haloBtn.setAttribute("aria-pressed", String(on));
		haloBtn.classList.toggle("halo-on", on || !!halo.rekam);
		haloBtn.classList.toggle("dengar", !!halo.dengar?.hidup && halo.dengar.ctx.state === "running");
		haloBtn.innerHTML = svg(on || halo.rekam ? "mic" : "micMati");
	}
	// The microphone for the wake phrase or a recording: its own AudioContext and the voice's worklet (16 kHz, 40 ms chunks).
	// A browser starts an AudioContext suspended until the page gets a click or a key: then it resumes by itself.
	async function haloBuka(onChunk) {
		const me = { ctx: new AudioContext(), hidup: false };
		halo.dengar = me;
		const lanjut = () => me.ctx.state === "suspended" && me.ctx.resume().catch(() => {});
		me.lepas = () => ["pointerdown", "keydown"].forEach((t) => removeEventListener(t, lanjut, true));
		["pointerdown", "keydown"].forEach((t) => addEventListener(t, lanjut, true));
		lanjut();
		me.ctx.onstatechange = haloDress;
		micUrl ||= URL.createObjectURL(new Blob([MIC], { type: "text/javascript" }));
		// the stream is kept the moment it is granted, so a failing worklet still lets haloTutup stop it (leak hunt)
		const mic = navigator.mediaDevices
			.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, channelCount: 1 } })
			.then((s) => (me.stream = s));
		const [stream] = await Promise.all([mic, me.ctx.audioWorklet.addModule(micUrl)]).catch((e) => {
			haloTutup(me);
			throw e;
		});
		if (halo.dengar !== me) return haloTutup(me); // stopped while the browser was still asking
		const ear = new AudioWorkletNode(me.ctx, "bpt-mic", { numberOfOutputs: 0 });
		me.ctx.createMediaStreamSource(stream).connect(ear);
		ear.port.onmessage = ({ data }) => halo.dengar === me && onChunk(data);
		me.hidup = true;
		haloDress();
	}
	function haloTutup(me = halo.dengar) {
		if (!me) return;
		if (halo.dengar === me) halo.dengar = null;
		me.lepas?.();
		me.stream?.getTracks().forEach((t) => t.stop());
		if (me.ctx.state !== "closed") me.ctx.close();
		haloDress();
	}
	// listen for the phrase when everything allows it; quietly nothing otherwise (no prompt or message on its own)
	function haloMulai() {
		if (halo.dengar || halo.rekam || !halo.suara.length || halo.mati || v || document.hidden || !haloBoleh()) return;
		// one trigger per registered voice: any of them wakes it
		const fitur = new Fitur(), pemicu = halo.suara.map((x) => new Pemicu(x.templat, x.ambang));
		haloBuka((pcm) => {
			for (const f of fitur.tambah(pcm)) {
				// every trigger sees every frame (no short-circuit), so each keeps its own quiet count
				const kena = pemicu.map((p) => p.tambah(f)).some(Boolean);
				if (!kena || v || busy) continue;
				haloTutup();
				startVoice();
				return;
			}
		}).catch((e) => {
			console.warn("asisten: halo", e?.name);
			haloTutup();
		});
	}
	// ----- the voices' modal (Abel 2026-12-10): the header's mic button opens it over the panel. The list: the on/off
	// switch, each voice (name, Voice ID, Ganti nama, Hapus) and "Daftarkan suara baru"; the recording: 5 takes with a
	// step row, a ring that follows the microphone's level and what went wrong; then an optional name (empty: the server's
	// "Suara N"). A recording lives only while the modal is open: closing it, a hidden tab or a voice session cancels it.
	// ponytail: no focus trap; Tab can leave the modal for the panel behind it. Add one if keyboard users report it.
	const hm = $("hm"), hmIsi = $("hmIsi"), hmJudul = $("hmJudul"), MAKS_SUARA = 5;
	const el = (tag, props = {}, ...anak) => {
		const e = Object.assign(document.createElement(tag), props);
		e.append(...anak.filter((x) => x != null && x !== false));
		return e;
	};
	const tombol = (teks, onclick, kelas = "", ikon = "") =>
		el("button", { type: "button", className: `btn ${kelas}`, innerHTML: ikon && svg(ikon), onclick }, teks);
	const tombolIkon = (ikon, label, onclick, kelas = "") => {
		const b = el("button", { type: "button", className: `ib ${kelas}`, title: label, innerHTML: svg(ikon), onclick });
		b.setAttribute("aria-label", label);
		return b;
	};
	const mik = (kelas = "", ikon = "mic") => el("div", { className: `mik ${kelas}`, innerHTML: svg(ikon) });
	function hmTampil(judul, ...isi) {
		hmJudul.textContent = judul;
		hm.dataset.layar = "";
		hmIsi.replaceChildren(...isi.filter(Boolean));
		// focus stays inside the modal when what held it was replaced, so Esc still closes it
		if (!hm.hidden && !hm.contains(root.activeElement)) hm.querySelector(".hm-kartu").focus();
	}
	function hmPesan(teks, jenis = "err") {
		const p = hmIsi.querySelector(".hm-pesan");
		if (p) (p.textContent = teks), (p.className = `hm-pesan ${jenis}`);
	}
	function hmBuka() {
		hm.hidden = false;
		hmDaftar();
		suaraMuat();
		hm.querySelector(".hm-kartu").focus();
	}
	function hmTutup() {
		if (hm.hidden) return;
		hm.hidden = true;
		putarHenti();
		haloBatal(); // a recording or an unsaved voice goes with the modal
		if (panel.classList.contains("open")) haloBtn.focus();
	}
	$("hmTutup").onclick = hmTutup;
	hm.addEventListener("keydown", (e) => e.key === "Escape" && (e.preventDefault(), hmTutup()));
	hm.addEventListener("click", (e) => e.target === hm && !halo.rekam && hmTutup()); // a stray click never loses 5 takes

	function hmDaftar(pesan = "", jenis = "ok") {
		const n = halo.suara.length;
		const info = el("div", { className: `hm-pesan ${jenis}`, textContent: pesan });
		info.setAttribute("role", "status");
		if (!n) {
			hmTampil("Panggil dengan suara",
				el("div", { className: "hm-tengah" }, mik(),
					el("h3", { textContent: "Cukup ucapkan “Halo Perta”" }),
					el("p", { className: "hm-ket", textContent: "Rekam “Halo Perta” 5 kali dengan suara Anda. Sesudah itu, ucapkan “Halo Perta” selama halaman ini terbuka dan asisten langsung mendengarkan." })),
				info,
				el("p", { className: "hm-ket", textContent: "Yang disimpan hanya ciri suara Anda, bukan rekamannya, dan hanya untuk akun ini." }),
				tombol("Mulai rekam", haloRekam, "p penuh", "mic"),
				suaraBaris());
			hm.dataset.layar = "daftar";
			return;
		}
		const on = !halo.mati;
		const sk = el("button", { type: "button", className: "sk", onclick: () => (haloSaklar(), hmDaftar()) });
		sk.setAttribute("role", "switch");
		sk.setAttribute("aria-checked", String(on));
		sk.setAttribute("aria-label", "Panggil dengan “Halo Perta”");
		const penuh = n >= MAKS_SUARA;
		hmTampil("Suara “Halo Perta”",
			el("div", { className: "hm-saklar" },
				el("div", {}, el("b", { textContent: "Panggil dengan “Halo Perta”" }),
					el("span", { className: "hm-ket", textContent: on ? "Aktif di browser ini" : "Mati di browser ini" })),
				sk),
			info,
			el("p", { className: "hm-sub", textContent: `Suara terdaftar (${n} dari ${MAKS_SUARA})` }),
			el("div", { className: "hm-daftar" }, ...halo.suara.map(hmBaris)),
			tombol("Daftarkan suara baru", haloRekam, "penuh", "tambah"),
			penuh && el("p", { className: "hm-ket", textContent: `Satu akun paling banyak ${MAKS_SUARA} suara. Hapus satu untuk mendaftarkan yang baru.` }),
			suaraBaris());
		hm.dataset.layar = "daftar";
		if (penuh) hmIsi.querySelector(".btn.penuh").disabled = true;
	}
	// one voice: its row, or the row turned into a rename box or a delete question
	function hmBaris(x) {
		const baris = el("div", { className: "hm-baris" });
		const biasa = () =>
			baris.replaceChildren(
				el("span", { className: "inisial", ariaHidden: "true", textContent: (x.nama.trim()[0] || "?").toUpperCase() }),
				el("div", { className: "hm-nama" }, el("b", { textContent: x.nama }), el("small", { textContent: `Voice ID ${x.id}` })),
				tombolIkon("pensil", `Ganti nama ${x.nama}`, ubah),
				tombolIkon("sampah", `Hapus ${x.nama}`, tanya, "d"));
		const ubah = () => {
			const input = el("input", { type: "text", className: "isian", maxLength: 60, value: x.nama });
			input.setAttribute("aria-label", "Nama suara");
			const simpan = tombol("Simpan", null, "p"), batal = tombol("Batal", biasa);
			simpan.onclick = async () => {
				const nama = input.value.trim();
				if (!nama) return input.focus();
				if (nama === x.nama) return biasa();
				simpan.disabled = batal.disabled = true;
				try {
					x.nama = (await panggil("bpt.halo.ganti_nama", { id: x.id, nama })).nama;
					hmDaftar(`Nama diganti menjadi “${x.nama}”.`);
				} catch (e) {
					hmPesan(e.message);
					simpan.disabled = batal.disabled = false;
				}
			};
			input.onkeydown = (e) => {
				if (e.key === "Enter") simpan.click();
				else if (e.key === "Escape") e.stopPropagation(), biasa();
			};
			baris.replaceChildren(input, simpan, batal);
			input.focus();
			input.select();
		};
		const tanya = () => {
			const ya = tombol("Hapus", null, "d"), tidak = tombol("Batal", biasa);
			ya.onclick = async () => {
				ya.disabled = tidak.disabled = true;
				try {
					await panggil("bpt.halo.hapus", { id: x.id });
					halo.suara = halo.suara.filter((y) => y.id !== x.id);
					haloTutup();
					haloMulai();
					haloDress();
					hmDaftar(`Suara “${x.nama}” dihapus.`);
				} catch (e) {
					hmPesan(e.message);
					ya.disabled = tidak.disabled = false;
				}
			};
			baris.replaceChildren(
				el("div", { className: "hm-nama" }, el("b", { textContent: `Hapus “${x.nama}”?` }), el("small", { textContent: "Suara ini tidak bisa memanggil lagi." })),
				ya, tidak);
			tidak.focus();
		};
		biasa();
		return baris;
	}

	// ----- the Asisten's own voice (Abel 2026-12-10): Google's Indonesian voices, one per account (bpt.suara.pilih), used
	// from the next conversation on. Each has a short sample to hear first (/assets/bpt/audio/suara/<id>.mp3).
	const pilihan = { data: null, audio: null, tombol: null };
	async function suaraMuat() {
		if (pilihan.data) return;
		try {
			pilihan.data = await panggil("bpt.suara.pilihan", {});
		} catch (e) {
			return console.warn("asisten: suara pilihan", e?.message);
		}
		if (!hm.hidden && hm.dataset.layar === "daftar") hmDaftar();
	}
	const [suaraNama, suaraKet] = [(x) => x.label.split(" · ")[0], (x) => x.label.split(" · ")[1] || "Suara awal asisten"];
	function suaraBaris() {
		const d = pilihan.data;
		if (!d) return null;
		const kini = d.pilihan.find((x) => x.id === d.dipilih) || d.pilihan[0];
		return el("button", { type: "button", className: "hm-saklar hm-pindah", onclick: hmSuara },
			el("div", {}, el("b", { textContent: "Suara asisten" }), el("span", { className: "hm-ket", textContent: suaraNama(kini) })),
			el("span", { className: "lanjut", ariaHidden: "true", textContent: "›" }));
	}
	function putarHenti() {
		pilihan.audio?.pause();
		if (pilihan.tombol) (pilihan.tombol.innerHTML = svg("putar")), pilihan.tombol.setAttribute("aria-label", pilihan.tombol.dataset.label);
		pilihan.audio = pilihan.tombol = null;
	}
	function hmSuara() {
		const d = pilihan.data;
		const info = el("div", { className: "hm-pesan" });
		info.setAttribute("role", "status");
		const grup = el("div", { className: "hm-daftar" });
		grup.setAttribute("role", "radiogroup");
		grup.setAttribute("aria-label", "Suara asisten");
		for (const x of d.pilihan) {
			const pilih = el("button", { type: "button", className: "hm-pilih" },
				el("div", { className: "hm-nama" }, el("b", { textContent: suaraNama(x) }), el("small", { textContent: suaraKet(x) })),
				el("span", { className: "tanda", innerHTML: svg("cek") }));
			pilih.setAttribute("role", "radio");
			pilih.setAttribute("aria-checked", String(x.id === d.dipilih));
			pilih.onclick = async () => {
				if (x.id === d.dipilih) return;
				grup.querySelectorAll(".hm-pilih").forEach((b) => (b.disabled = true));
				try {
					d.dipilih = (await panggil("bpt.suara.pilih", { suara: x.id })).dipilih;
					grup.querySelectorAll(".hm-pilih").forEach((b) => b.setAttribute("aria-checked", String(b === pilih)));
					hmPesan(`Suara asisten: ${suaraNama(x)}. Berlaku mulai percakapan berikutnya.`, "ok");
				} catch (e) {
					hmPesan(e.message);
				}
				grup.querySelectorAll(".hm-pilih").forEach((b) => (b.disabled = false));
			};
			const label = `Dengar contoh ${suaraNama(x)}`;
			const dengar = x.contoh && tombolIkon("putar", label, () => {
				const sama = pilihan.tombol === dengar;
				putarHenti();
				if (sama) return;
				const a = (pilihan.audio = new Audio(x.contoh));
				pilihan.tombol = dengar;
				dengar.innerHTML = svg("henti");
				dengar.setAttribute("aria-label", `Hentikan contoh ${suaraNama(x)}`);
				a.onended = a.onerror = () => pilihan.audio === a && putarHenti();
				a.play().catch(() => pilihan.audio === a && putarHenti());
			});
			if (dengar) dengar.dataset.label = label;
			grup.append(el("div", { className: "hm-baris" }, dengar || el("span", { className: "ruang", ariaHidden: "true" }), pilih));
		}
		hmTampil("Suara asisten",
			el("p", { className: "hm-ket", textContent: "Pilih suara yang menjawab Anda saat bicara dengan asisten. Tekan ▶ untuk mendengar contohnya." }),
			info, grup,
			el("div", { className: "hm-tombol" }, tombol("Kembali", () => (putarHenti(), hmDaftar()))));
		hm.dataset.layar = "suara";
	}

	// recording the phrase: TAKE takes, each cut to the spoken part, then the threshold from how alike they are
	function haloRekam() {
		haloTutup();
		hm.hidden = false;
		const r = (halo.rekam = { takes: [], fitur: new Fitur(), perekam: new Perekam() });
		r.mik = mik();
		r.judul = el("h3", { textContent: "Menyiapkan mikrofon…" });
		r.umpan = el("div", { className: "umpan", textContent: "Izinkan mikrofon jika browser bertanya." });
		r.umpan.setAttribute("role", "status");
		r.titik = el("div", { className: "titik", ariaHidden: "true" }, ...Array.from({ length: TAKE }, (_, i) => el("span", { textContent: String(i + 1) })));
		hmTampil("Rekam suara baru",
			el("div", { className: "hm-tengah" }, r.mik, r.judul, r.umpan),
			r.titik,
			el("ul", { className: "hm-tips" },
				el("li", { textContent: "Ucapkan “Halo Perta” dengan gaya yang sedikit berbeda tiap kali, ikuti petunjuk di atas. Cukup sedikit beda, jangan berbisik atau berteriak." }),
				el("li", { textContent: "Diam sebentar setelah tiap ucapan, sampai lingkaran berikutnya menyala." }),
				el("li", { textContent: "Lebih baik di ruangan yang cukup tenang." })),
			el("div", { className: "hm-tombol" }, tombol("Batal", () => haloBatal())));
		const langkah = (umpan = "", jenis = "") => {
			const k = r.takes.length;
			[...r.titik.children].forEach((t, i) => {
				t.className = i < k ? "ok" : i === k ? "kini" : "";
				t.textContent = i < k ? "✓" : String(i + 1);
			});
			r.judul.textContent = `Ucapkan “Halo Perta” ${GAYA[Math.min(k, GAYA.length - 1)]}`;
			r.umpan.textContent = umpan || `Rekaman ${k + 1} dari ${TAKE}`;
			r.umpan.className = `umpan ${jenis}`;
		};
		haloBuka((pcm) => {
			let sum = 0;
			for (const x of pcm) sum += x * x;
			r.mik.style.setProperty("--lv", Math.min(1, Math.sqrt(sum / pcm.length) / 3000).toFixed(2));
			const hasil = r.perekam.tambah(r.fitur.tambah(pcm));
			r.mik.classList.toggle("dengar", !hasil && r.perekam.bicara >= 15);
			if (!hasil) return;
			const frames = r.perekam.frames;
			[r.fitur, r.perekam] = [new Fitur(), new Perekam()];
			if (hasil === "sunyi") return langkah("Belum terdengar suara. Coba ucapkan sedikit lebih keras.", "err");
			if (!potong(frames)) return langkah("Kurang jelas. Ucapkan “Halo Perta” saja, lalu diam sebentar.", "err");
			r.takes.push(frames);
			if (r.takes.length < TAKE) return langkah(`Bagus! Sekali lagi (${r.takes.length + 1} dari ${TAKE}).`, "ok");
			const k = kalibrasi(r.takes);
			if (!k) return haloBatal("Kelima rekaman kurang mirip atau kurang jelas. Coba lagi di tempat yang lebih tenang.");
			const angka = (T) => T.map((c) => Array.from(c, (x) => Math.round(x * 1000) / 1000));
			haloNama({ templat: k.templates.map(angka), ambang: k.ambang });
		})
			.then(() => halo.rekam === r && !r.selesai && langkah())
			.catch((e) => haloBatal(MIC_ERR[e?.name] || "Mikrofon belum bisa dipakai untuk merekam."));
		haloDress();
	}
	// stops a recording (or drops an unsaved voice); the modal, if open, shows why or goes back to the list
	function haloBatal(teks) {
		if (!halo.rekam) return;
		halo.rekam = null;
		haloTutup();
		if (!hm.hidden) teks ? hmGagal(teks) : hmDaftar();
		haloMulai();
		haloDress();
	}
	function hmGagal(teks) {
		hmTampil("Rekaman belum berhasil",
			el("div", { className: "hm-tengah" }, mik("err", "awas"), el("p", { textContent: teks })),
			el("div", { className: "hm-tombol" }, tombol("Kembali", () => hmDaftar()), tombol("Coba lagi", haloRekam, "p")));
	}
	// the takes are done: the microphone is let go, then an optional name and the save
	function haloNama(data) {
		const r = halo.rekam;
		r.selesai = true;
		haloTutup();
		const input = el("input", { type: "text", className: "isian", id: "hmNama", maxLength: 60, placeholder: "Contoh: Suara Pak Budi" });
		const pesan = el("div", { className: "hm-pesan err" });
		pesan.setAttribute("role", "alert");
		const buang = tombol("Buang", () => haloBatal()), simpan = tombol("Simpan suara", null, "p");
		hmTampil("Rekaman selesai",
			el("div", { className: "hm-tengah" }, mik("ok", "cek"), el("h3", { textContent: "5 rekaman berhasil" }),
				el("p", { className: "hm-ket", textContent: "Beri nama supaya mudah dikenali di daftar. Boleh dikosongkan." })),
			el("div", { className: "hm-field" }, el("label", { htmlFor: "hmNama", textContent: "Nama suara (opsional)" }), input),
			pesan,
			el("div", { className: "hm-tombol" }, buang, simpan));
		input.onkeydown = (e) => e.key === "Enter" && simpan.click();
		input.focus();
		simpan.onclick = async () => {
			simpan.disabled = buang.disabled = true;
			try {
				const x = await panggil("bpt.halo.simpan", { nama: input.value.trim(), templat: JSON.stringify(data.templat), ambang: data.ambang });
				halo.suara.push({ id: x.id, nama: x.nama, ...data });
				halo.mati = false;
				try {
					localStorage.removeItem(HALO_MATI);
				} catch (e) {}
				if (halo.rekam === r) halo.rekam = null;
				haloMulai();
				haloDress();
				hmDaftar(`Suara “${x.nama}” tersimpan. Ucapkan “Halo Perta” untuk mulai bicara.`);
			} catch (e) {
				pesan.textContent = e.message;
				simpan.disabled = buang.disabled = false;
			}
		};
	}
	function haloSaklar() {
		halo.mati = !halo.mati;
		try {
			halo.mati ? localStorage.setItem(HALO_MATI, "1") : localStorage.removeItem(HALO_MATI);
		} catch (e) {}
		if (halo.mati) haloTutup();
		else haloMulai();
		haloDress();
	}
	haloBtn.onclick = () => (hm.hidden ? hmBuka() : hmTutup());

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
		hmTutup();
		kecilkan();
		panel.classList.remove("open");
		endVoice(); // a live microphone always has its panel in view: closing it ends the conversation
	}

	fab.onclick = () => (panel.classList.contains("open") ? tutup() : buka());
	$("tutup").onclick = tutup;
	$("baru").onclick = () => {
		if (busy) return;
		endVoice();
		history = [];
		tawar = false;
		kosong();
		q.focus();
	};
	q.oninput = dress;
	$("form").onsubmit = (e) => {
		e.preventDefault();
		const t = q.value;
		if (!t.trim()) return v ? endVoice() : startVoice(); // ended by the user: nothing to say
		if (busy && !v) return; // keep the typed follow-up until the answer is in
		q.value = "";
		dress();
		kirimTanya(t);
	};
	q.onkeydown = (e) => {
		if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
			e.preventDefault();
			if (q.value.trim()) $("form").requestSubmit(); // Enter on an empty box does nothing: only the button talks
		}
	};
	frappe.realtime.on("bpt_asisten", (m) => m && m.id === reqId && langkah(m.langkah));
	// leaving the tab ends the conversation: a live microphone in a tab nobody watches
	document.addEventListener("visibilitychange", () => {
		if (!document.hidden) return haloMulai();
		haloBatal("Rekaman dihentikan karena halaman ditinggalkan. Silakan mulai lagi.");
		haloTutup(); // a hidden tab never listens
		endVoice("Sesi suara dihentikan karena halaman ditinggalkan.", true);
	});
	addEventListener("pagehide", () => (haloTutup(), endVoice()));
	// Voice: tap the right Option/Alt key on its own to open the panel talking, tap again to stop (Jesse 2026-12-07).
	// Only a tap counts: another key or a click while it is down (⌥ shortcuts, ⌥+e accents), or holding it longer than a
	// second, doesn't. Capture phase on window, so it sees keys before Frappe's handlers.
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
			if (v) endVoice();
			else if (busy) buka();
			else startVoice();
		},
		true
	);
	dress();
	haloDress();
	haloMuat();
}

$(document).on("app_ready", () => {
	// the same users as bpt.asisten._penanya: the server sends the user's topics (`bpt_asisten_topik`, from its roles,
	// package and Setelan Akses); none, no panel. What each reads is bpt/peran.py's scope.
	// the on-prem copy has no Asisten (bpt.asisten.aktif): its data must not reach Anthropic or Google. Unknown flag = off
	if (!frappe.boot.bpt_asisten || !topikSaya().length) return;
	if (!document.getElementById("bpt-asisten")) mount();
});
