// Setelan Akses (page `setelan-akses`, System Manager, modes tunggal/sumber; bpt/akses.py, Abel 2026-11-24): which
// features each role has. The server judges everything (roles, features, the cloud lock); this draws `daftar` as a
// matrix and posts the whole set with `simpan`. Every text goes in through textContent; a refusal is a line on the
// page, never an error dialog (Jesse 2026-10-21).
frappe.provide("bpt.akses");

const AK = "bpt.akses.";
const KUNCI_KET = {
	"System Manager": "Selalu semua",
	"Paket Max": "Syarat fitur Max, di Perusahaan (Paket)",
	"PC BPT": "Tanpa fitur",
	"Gate SPBE": "Tanpa fitur",
};

function galatDari(r, bawaan) {
	try {
		let o = typeof r === "string" ? JSON.parse(r) : r;
		if (o?.responseText && !o._server_messages) o = JSON.parse(o.responseText);
		const m = JSON.parse(o?._server_messages || "[]")[0];
		const t = m && frappe.utils.html2text(JSON.parse(m).message);
		if (t) return t;
	} catch (x) {}
	return bawaan;
}

function panggil(metode, args, tipe) {
	return new Promise((selesai, gagal) =>
		frappe.call({
			method: AK + metode,
			type: tipe,
			args,
			silent: true,
			callback: (r) => selesai(r.message),
			error_handlers: { PermissionError: (r) => gagal(galatDari(r, "Tidak diizinkan.")) },
			error: (r) => gagal(galatDari(r, "Tidak berhasil. Coba lagi.")),
		})
	);
}

function el(tag, kelas, teks) {
	const e = document.createElement(tag);
	if (kelas) e.className = kelas;
	if (teks != null) e.textContent = teks;
	return e;
}

// .tombol's padding-right keeps Simpan clear of the Asisten's floating button in the bottom-right corner (Abel 2026-11-28)
const CSS = `
.bpt-akses{padding:var(--padding-md) 15px 24px}
.bpt-akses .kop{color:var(--text-muted);margin:0 0 var(--margin-md)}
.bpt-akses .pesan{margin:0 0 var(--margin-md);font-size:var(--text-sm)}
.bpt-akses .pesan.gagal{color:var(--red-600)}
.bpt-akses .pesan.kotor{color:var(--orange-600,#ea580c)}
.bpt-akses .gulir{overflow-x:auto;border:1px solid var(--border-color);border-radius:var(--border-radius-md);background:var(--card-bg)}
.bpt-akses table{border-collapse:collapse;width:100%;font-size:var(--text-sm)}
.bpt-akses th,.bpt-akses td{padding:8px 10px;border-bottom:1px solid var(--border-color);text-align:center;vertical-align:middle}
.bpt-akses th{font-weight:600;font-size:var(--text-xs);line-height:1.3;min-width:84px}
.bpt-akses th .sub{display:block;font-weight:400;color:var(--text-muted)}
.bpt-akses th.kunci,.bpt-akses td.kunci{background:var(--subtle-fg,#f8f9fa);color:var(--text-muted)}
.bpt-akses .nama{text-align:left;position:sticky;left:0;background:var(--card-bg);min-width:220px;z-index:1}
.bpt-akses tr.grup td{text-align:left;font-weight:600;background:var(--subtle-accent,#f3f4f6);position:sticky;left:0}
.bpt-akses .chip{display:inline-block;margin-left:6px;padding:0 6px;border-radius:9px;font-size:var(--text-xs);
 background:var(--blue-100,#dbeafe);color:var(--blue-700,#1d4ed8)}
.bpt-akses .catatan{display:block;font-size:var(--text-xs);color:var(--text-muted)}
.bpt-akses input[type=checkbox]{width:16px;height:16px;cursor:pointer}
.bpt-akses input[type=checkbox]:disabled{cursor:not-allowed;opacity:.55}
.bpt-akses .tombol{display:flex;gap:8px;justify-content:flex-end;margin-top:var(--margin-md);padding-right:88px}
.bpt-akses .btn-default{border:1px solid var(--gray-300,#d1d5db);background:var(--card-bg);box-shadow:0 1px 2px rgba(0,0,0,.05);font-weight:500}
.bpt-akses .btn-default:hover{background:var(--gray-100,#f3f4f6);border-color:var(--gray-400,#9ca3af)}`;

bpt.akses.pasang = function (page) {
	let data = null; // daftar()
	let pilih = {}; // role -> Set of features, what the matrix shows now
	let kotor = false;
	let pesan = null;

	const salin = (aktif) => Object.fromEntries(data.atur.map((r) => [r, new Set(aktif[r] || [])]));
	const tandai = (k) => {
		kotor = k;
		if (pesan && !pesan.classList.contains("gagal")) {
			pesan.className = "pesan" + (k ? " kotor" : "");
			pesan.textContent = k ? "Ada perubahan yang belum disimpan." : "";
		}
	};
	const galat = (t) => {
		if (!pesan) return;
		pesan.className = "pesan gagal";
		pesan.textContent = t || "";
	};

	function gambar() {
		const wadah = page.main.get(0);
		wadah.replaceChildren();
		const akar = el("div", "bpt-akses");
		akar.append(el("style", null, CSS));
		akar.append(
			el(
				"p",
				"kop",
				"Fitur yang menyala untuk tiap peran. Batas data (lokasi sendiri, MOR sendiri, perusahaan sendiri), menu Developer dan Administrator tidak ikut diatur di sini. Untuk Pemilik dan Operator, fitur bertanda Max hanya berlaku kalau perusahaannya paket Max. Mematikan “Boleh login BPT Auto” langsung mengeluarkan penggunanya. “Wajib OTP” hanya berlaku di BPT Auto; Administrator dan System Manager selalu wajib OTP. Menyalakannya mengeluarkan pengguna yang masuk tanpa OTP."
			)
		);
		pesan = el("p", "pesan");
		akar.append(pesan);
		wadah.append(akar);
		if (!data) return;

		const perluMax = new Set(data.perlu_max);
		const label = Object.fromEntries(data.fitur);
		const gulir = el("div", "gulir");
		const tabel = el("table");
		const kepala = el("tr");
		kepala.append(el("th", "nama", "Fitur"));
		for (const r of data.atur) kepala.append(el("th", null, r));
		for (const r of data.kunci) {
			const th = el("th", "kunci", r);
			th.append(el("span", "sub", KUNCI_KET[r] || "Terkunci"));
			kepala.append(th);
		}
		const thead = el("thead");
		thead.append(kepala);
		tabel.append(thead);
		const badan = el("tbody");
		const lebar = 1 + data.atur.length + data.kunci.length;
		for (const [grup, kunciFitur] of data.grup) {
			const tr = el("tr", "grup");
			const td = el("td", null, grup);
			td.colSpan = lebar;
			tr.append(td);
			badan.append(tr);
			for (const f of kunciFitur) {
				const baris = el("tr");
				const nama = el("td", "nama", label[f]);
				if (perluMax.has(f)) nama.append(el("span", "chip", "Max"));
				const kunciMode = data.terkunci[f];
				if (kunciMode) nama.append(el("span", "catatan", kunciMode));
				baris.append(nama);
				for (const r of data.atur) {
					const sel = el("td");
					const c = el("input");
					c.type = "checkbox";
					c.checked = pilih[r].has(f);
					// a role whose scope can't narrow this feature (MOR: no company scope for stock and DOs)
					const kunciPeran = (data.terkunci_peran || {})[r]?.[f];
					c.disabled = !!(kunciMode || kunciPeran);
					c.title = kunciPeran ? `${r}: ${label[f]} (${kunciPeran})` : `${r}: ${label[f]}`;
					c.setAttribute("aria-label", c.title);
					c.onchange = () => {
						if (c.checked) pilih[r].add(f);
						else pilih[r].delete(f);
						tandai(true);
						// an account that never enrolled sees the QR only with a fresh temporary password (akun._boleh_daftar)
						if (f === "otp" && c.checked)
							frappe.show_alert(
								{
									message: `${r}: setelah disimpan, akun yang belum punya OTP perlu sandi sementara baru (Reset OTP) supaya bisa memindai QR saat login.`,
									indicator: "orange",
								},
								10
							);
					};
					sel.append(c);
					baris.append(sel);
				}
				for (const r of data.kunci) {
					const sel = el("td", "kunci");
					const c = el("input");
					c.type = "checkbox";
					c.disabled = true;
					// Paket Max alone grants nothing: it only lets an owner's or operator's Max rows count
					c.checked = r === "System Manager";
					c.setAttribute("aria-label", `${r}: ${label[f]} (terkunci)`);
					sel.append(c);
					baris.append(sel);
				}
				badan.append(baris);
			}
		}
		tabel.append(badan);
		gulir.append(tabel);
		akar.append(gulir);

		const tombol = el("div", "tombol");
		const bawaan = el("button", "btn btn-sm btn-default", "Kembalikan bawaan");
		bawaan.onclick = () => {
			const lama = pilih;
			pilih = salin(data.bawaan);
			// a feature locked in this mode keeps what is stored: the server refuses turning it on here
			for (const f of Object.keys(data.terkunci))
				for (const r of data.atur) lama[r].has(f) ? pilih[r].add(f) : pilih[r].delete(f);
			for (const [r, fs] of Object.entries(data.terkunci_peran || {}))
				for (const f of Object.keys(fs)) if (pilih[r]) lama[r].has(f) ? pilih[r].add(f) : pilih[r].delete(f);
			gambar();
			tandai(true);
		};
		const simpan = el("button", "btn btn-sm btn-primary", "Simpan");
		simpan.onclick = () => {
			simpan.disabled = bawaan.disabled = true;
			const aktif = Object.fromEntries(data.atur.map((r) => [r, [...pilih[r]]]));
			panggil("simpan", { aktif: JSON.stringify(aktif) }, "POST")
				.then((d) => {
					data = d;
					pilih = salin(d.aktif);
					kotor = false;
					gambar();
					frappe.show_alert({ message: "Setelan Akses tersimpan.", indicator: "green" }, 5);
				})
				.catch((t) => galat(t))
				.finally(() => (simpan.disabled = bawaan.disabled = false));
		};
		tombol.append(bawaan, simpan);
		akar.append(tombol);
		if (kotor) tandai(true);
	}

	function muat() {
		if (kotor) return; // back on the page with unsaved changes: keep them
		panggil("daftar", {}, "GET")
			.then((d) => {
				data = d;
				pilih = salin(d.aktif);
				gambar();
			})
			.catch((t) => {
				data = null;
				gambar();
				galat(t || "Setelan Akses belum bisa dimuat.");
			});
	}

	// unsaved changes: warn before the tab closes, and offer to go back when Desk routes away
	window.addEventListener("beforeunload", (e) => {
		if (kotor) {
			e.preventDefault();
			e.returnValue = "";
		}
	});
	frappe.router.on("change", () => {
		if (!kotor || frappe.get_route_str() === "setelan-akses") return;
		frappe.confirm(
			"Perubahan Setelan Akses belum disimpan. Kembali ke Setelan Akses?",
			() => frappe.set_route("setelan-akses"),
			() => {
				kotor = false;
			}
		);
	});

	muat();
	return { muat };
};
