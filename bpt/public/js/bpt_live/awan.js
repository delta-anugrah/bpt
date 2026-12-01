// The PERTA PAS mark that covers BPT Live and SPBE Live while a view loads (Jesse 2026-10-20): the view zooms and blurs
// into white while the mark settles in the middle; it breathes while the next view loads; then the mark and the white fade
// out together as the next view sharpens. The classes keep their names for the tests: .awan.tutup = covered,
// .awan.lewat = opening. Markup: AWAN_HTML inside a shadow root that holds AWAN_CSS.
const MARK = "/assets/bpt/images/perta-pas-mark.svg";
export const AWAN_HTML = '<div class="awan"><div class="layar"></div><div class="logo"></div><div class="muat"></div><div class="msg"></div></div>';
export const AWAN_CSS = `:host{position:absolute;inset:0;pointer-events:none;overflow:hidden;font:13px/1.4 var(--font-stack, Inter, system-ui, sans-serif)}
.awan{position:absolute;inset:0}
.awan.tutup{pointer-events:auto}
.layar{position:absolute;inset:0;background:radial-gradient(ellipse at 50% 45%,#fff 45%,#f2f6fb);opacity:0;transition:opacity .45s cubic-bezier(.4,0,.2,1)}
.awan.tutup .layar{opacity:1}
.awan.lewat .layar{transition:opacity .65s cubic-bezier(.4,0,.2,1)}
.logo{position:absolute;left:50%;top:50%;width:132px;height:132px;margin:-66px 0 0 -66px;background:url(${MARK}) center/contain no-repeat;
  opacity:0;transform:scale(.86);transition:opacity .35s ease .15s,transform .6s cubic-bezier(.2,.8,.2,1) .15s}
.awan.tutup .logo{opacity:1;transform:scale(1);animation:napas 1.8s ease-in-out .9s infinite alternate}
.awan.lewat .logo{opacity:0;transform:scale(1);transition:opacity .65s cubic-bezier(.4,0,.2,1)}
@keyframes napas{to{transform:scale(1.04)}}
.muat{position:absolute;left:50%;top:calc(50% + 92px);width:120px;height:2px;margin-left:-60px;border-radius:2px;overflow:hidden;
  background:#e3eaf3;opacity:0;transition:opacity .3s}
.muat::after{content:"";position:absolute;inset:0;width:40%;border-radius:2px;background:#0455b5;animation:jalan 1.1s ease-in-out infinite}
.awan.tutup .muat{opacity:1;transition-delay:1.4s}
@keyframes jalan{from{transform:translateX(-100%)}to{transform:translateX(250%)}}
.msg{position:absolute;left:0;right:0;top:calc(50% + 108px);text-align:center;font-weight:500;font-size:13px;color:#5d6b85;opacity:0;transition:opacity .2s}
.msg.on{opacity:1}
@media (prefers-reduced-motion:reduce){.logo,.awan.tutup .logo{transform:none;animation:none}}
`;
