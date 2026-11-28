// Load test of bpt's main screens on the LOCAL Docker stack (make up, http://bpt-docker.localhost:8090). Never the demo
// droplet: it shares its server with sawit production.
//
//   BPT_LT_SANDI=<password> node tools/uji_beban.mjs [users=10] [seconds=60]
//
// Each virtual user signs in once (its own session) as one of the load-test accounts (BPT_LT_AKUN, comma-separated;
// default lt-pertamina/lt-mor3/lt-pemilik/lt-operator@loadtest.invalid, made on the local site by hand), then loops:
// pick a screen, make the calls that screen makes, think 1-3 s. Prints per call: count, errors, p50/p95/max ms.
// Screens: BPT Live (api.peta, then twin_snapshot of one visible BPT), Dasbor Proses (dasbor.data), Rekap Harian
// (query_report.run), Retest Tabung list (reportview.get + get_count), Data Kendaraan (spbe.data, Pertamina roles only).

const URL = process.env.BPT_URL || "http://bpt-docker.localhost:8090";
if (!/^http:\/\/[a-z0-9.-]+\.localhost(:\d+)?$/.test(URL)) throw new Error("only a *.localhost URL: never a shared server");
const SANDI = process.env.BPT_LT_SANDI;
if (!SANDI) throw new Error("BPT_LT_SANDI is not set");
const AKUN = (process.env.BPT_LT_AKUN || "lt-pertamina,lt-mor3,lt-pemilik,lt-operator").split(",").map((a) => (a.includes("@") ? a : `${a}@loadtest.invalid`));
const N = +(process.argv[2] || 10), DETIK = +(process.argv[3] || 60);

const waktu = {}; // call → [ms]
const galat = {}; // call → count
const catat = (k, ms, ok) => ((waktu[k] ||= []).push(ms), ok || (galat[k] = (galat[k] || 0) + 1));

async function panggil(sid, label, method, args = {}, post = false) {
	const t = performance.now();
	let ok = false, data = null;
	try {
		const q = new URLSearchParams(Object.fromEntries(Object.entries(args).map(([k, v]) => [k, typeof v === "string" ? v : JSON.stringify(v)])));
		const r = await fetch(`${URL}/api/method/${method}${post ? "" : `?${q}`}`, {
			method: post ? "POST" : "GET",
			headers: { cookie: `sid=${sid}`, accept: "application/json", ...(post ? { "content-type": "application/x-www-form-urlencoded", "x-frappe-csrf-token": "" } : {}) },
			body: post ? q : undefined,
		});
		ok = r.ok;
		data = ok ? (await r.json()).message : await r.text();
	} catch (e) {
		data = String(e);
	}
	catat(label, performance.now() - t, ok);
	if (!ok && !galat[`!${label}`]) (galat[`!${label}`] = 1), console.error(label, String(data).slice(0, 200));
	return ok ? data : null;
}

async function masuk(usr) {
	const r = await fetch(`${URL}/api/method/login`, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ usr, pwd: SANDI }) });
	const sid = (r.headers.getSetCookie() || []).map((c) => c.match(/^sid=([^;]+)/)?.[1]).find((s) => s && s !== "Guest");
	if (!r.ok || !sid) throw new Error(`login ${usr}: ${r.status}`);
	return sid;
}

const tidur = (ms) => new Promise((r) => setTimeout(r, ms));
const acak = (a) => a[Math.floor(Math.random() * a.length)];

const LAYAR = {
	async bptLive(u) {
		const p = await panggil(u.sid, "api.peta", "bpt.api.peta");
		const pfs = (p?.sites || []).map((s) => s.name);
		if (pfs.length) await panggil(u.sid, "api.twin_snapshot", "bpt.api.twin_snapshot", { plant_floor: acak(pfs) });
	},
	dasbor: (u) => panggil(u.sid, "dasbor.data", "bpt.dasbor.data"),
	rekap: (u) => panggil(u.sid, "rekap_harian", "frappe.desk.query_report.run", { report_name: "Rekap Harian", filters: {}, ignore_prepared_report: 1 }),
	async retest(u) {
		const a = { doctype: "Retest Tabung", fields: ["`tabRetest Tabung`.`name`", "`tabRetest Tabung`.`status`", "`tabRetest Tabung`.`tanggal`", "`tabRetest Tabung`.`plant_floor`"], filters: [], order_by: "`tabRetest Tabung`.`waktu_baca` desc", start: 0, page_length: 20, with_comment_count: 1 };
		await Promise.all([
			panggil(u.sid, "reportview.get", "frappe.desk.reportview.get", a, true),
			panggil(u.sid, "reportview.get_count", "frappe.desk.reportview.get_count", { doctype: "Retest Tabung", filters: [], distinct: false }, true),
		]);
	},
	kendaraan: (u) => panggil(u.sid, "spbe.data", "bpt.spbe.data"),
};

async function pengguna(i, akhir) {
	const usr = AKUN[i % AKUN.length];
	const u = { usr, sid: await masuk(usr) };
	const pilih = process.env.BPT_LT_LAYAR?.split(","); // e.g. bptLive,retest: only those screens
	const layar = Object.keys(LAYAR).filter((k) => (k !== "kendaraan" || /pertamina|mor/.test(usr)) && (!pilih || pilih.includes(k)));
	while (Date.now() < akhir) {
		await LAYAR[acak(layar)](u);
		await tidur(1000 + Math.random() * 2000);
	}
}

const persen = (a, p) => a[Math.min(a.length - 1, Math.floor((p / 100) * a.length))];
const mulai = Date.now();
const akhir = mulai + DETIK * 1000;
console.log(`${N} users, ${DETIK} s, ${URL}`);
await Promise.all(Array.from({ length: N }, (_, i) => tidur(i * 50).then(() => pengguna(i, akhir))));
const total = Object.values(waktu).reduce((s, a) => s + a.length, 0);
console.log(`\n${total} calls in ${((Date.now() - mulai) / 1000).toFixed(0)} s = ${(total / ((Date.now() - mulai) / 1000)).toFixed(1)} req/s`);
console.log("call".padEnd(24), "n".padStart(6), "err".padStart(5), "p50".padStart(7), "p95".padStart(7), "max".padStart(7));
for (const [k, a] of Object.entries(waktu).sort()) {
	a.sort((x, y) => x - y);
	console.log(k.padEnd(24), String(a.length).padStart(6), String(galat[k] || 0).padStart(5), ...[50, 95].map((p) => persen(a, p).toFixed(0).padStart(7)), a.at(-1).toFixed(0).padStart(7));
}
