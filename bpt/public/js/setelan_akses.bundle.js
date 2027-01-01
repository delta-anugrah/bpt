// Setelan Akses (page `setelan-akses`, System Manager, modes tunggal/sumber; bpt/akses.py, Abel 2026-11-24): which
// features each role has. The server judges everything (roles, features, the cloud lock); this draws `daftar` and posts
// the whole set with `simpan`. Every text goes in through textContent; a refusal is a line on the page, never an error
// dialog (Jesse 2026-10-21). Two views of the same switches since 2026-12-26 (Abel: simpler): "Per peran", one role's
// features as switches with "12 dari 20" beside each role, and "Semua peran", the matrix to compare roles.
frappe.provide("bpt.akses");

const AK = "bpt.akses.";
const KUNCI_KET = {
	"System Manager": "Selalu semua",
	"Paket Max": "Syarat fitur Max, di Perusahaan (Paket)",
	"PC BPT": "Tanpa fitur",
	"Gate SPBE": "Tanpa fitur",
};

// what a switch does beyond showing a screen; the rest of the names say it
const CATATAN = {
	login: "Dimatikan: penggunanya langsung keluar.",
	asisten: "Untuk SPBE, Kunjungan Truk harus menyala juga.",
	otp: "Dinyalakan: pengguna yang masuk tanpa OTP langsung keluar.",
	cctv: "Termasuk foto gate yang tersimpan; wajah AMT terlihat.",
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

bpt.akses.pasang = function (page) {
	let data = null; // daftar()
	let pilih = {}; // role -> Set of features, what the matrix shows now
	let kotor = false;
	let pesan = null; // the line on top: a refusal
	let hitung = null; // the save bar's line: how much is unsaved
	let tab = "peran"; // "peran" or "semua"
	let peran = null; // the role open in "Per peran"

	const salin = (aktif) => Object.fromEntries(data.atur.map((r) => [r, new Set(aktif[r] || [])]));
	// a role's features that can be on at all (a MOR has no company scope for stock and DOs, `terkunci_peran`)
	const mungkin = (r) => data.fitur.map(([f]) => f).filter((f) => !data.terkunci_peran?.[r]?.[f]);
	const nyala = (r) => mungkin(r).filter((f) => pilih[r].has(f)).length;
	const beda = () =>
		data.atur.reduce((n, r) => {
			const lama = new Set(data.aktif[r] || []);
			return n + data.fitur.filter(([f]) => lama.has(f) !== pilih[r].has(f)).length;
		}, 0);
	const tandai = () => {
		const n = beda();
		kotor = n > 0;
		if (hitung) hitung.textContent = kotor ? `${n} perubahan belum disimpan` : "Semua perubahan tersimpan";
		hitung?.parentElement.classList.toggle("kotor", kotor);
	};
	const galat = (t) => {
		if (!pesan) return;
		pesan.textContent = t || "";
		pesan.hidden = !t;
		if (t) pesan.scrollIntoView({ block: "center" }); // Simpan sits at the foot, the refusal at the top
	};

	// one switch of role `r` for feature `f`, the same in both views
	function saklar(r, f, label) {
		const c = el("input");
		c.type = "checkbox";
		const kunciPeran = data.terkunci_peran?.[r]?.[f];
		c.checked = pilih[r].has(f) && !kunciPeran; // a stored row the server refuses anyway is no tick
		c.disabled = !!(data.terkunci[f] || kunciPeran);
		c.title = kunciPeran ? `${__(r)}: ${label} (${kunciPeran})` : `${__(r)}: ${label}`;
		c.setAttribute("aria-label", c.title);
		c.onchange = () => {
			if (c.checked) pilih[r].add(f);
			else pilih[r].delete(f);
			tandai();
			const jumlah = page.main.find(`.peran[data-peran="${CSS.escape(r)}"] small`);
			jumlah.text(`${nyala(r)} dari ${mungkin(r).length} fitur`);
			// an account that never enrolled sees the QR only with a fresh temporary password (akun._boleh_daftar)
			if (f === "otp" && c.checked)
				frappe.show_alert(
					{
						message: `${__(r)}: setelah disimpan, akun yang belum punya OTP perlu sandi sementara baru (Reset OTP) supaya bisa memindai QR saat login.`,
						indicator: "orange",
					},
					10
				);
		};
		return c;
	}

	// "Per peran": the roles on the left, the open one's features by group on the right
	function perPeran(label, perluMax) {
		const wadah = el("div", "dua");
		const daftar = el("div", "daftar-peran");
		for (const r of data.atur) {
			const b = el("button", "peran" + (r === peran ? " aktif" : ""));
			b.type = "button";
			b.dataset.peran = r;
			b.setAttribute("aria-pressed", r === peran);
			b.append(el("span", null, __(r)), el("small", null, `${nyala(r)} dari ${mungkin(r).length} fitur`));
			b.onclick = () => {
				peran = r;
				gambar();
				page.main.find(".peran.aktif").trigger("focus");
			};
			daftar.append(b);
		}
		const isi = el("div", "isi-peran");
		for (const [grup, fitur] of data.grup) {
			const ada = fitur.filter((f) => !data.terkunci_peran?.[peran]?.[f]);
			if (!ada.length) continue; // nothing of this group can ever be on for this role
			isi.append(el("h4", null, grup));
			for (const f of ada) {
				const baris = el("label", "fitur");
				const teks = el("span", "teks", label[f]);
				if (perluMax.has(f) && !peran.includes("Pertamina")) {
					const chip = el("span", "chip", "Max");
					chip.title = "Hanya berlaku kalau perusahaannya paket Max";
					teks.append(chip);
				}
				const ket = data.terkunci[f] || CATATAN[f];
				if (ket) teks.append(el("small", null, ket));
				const c = saklar(peran, f, label[f]);
				c.setAttribute("role", "switch");
				c.className = "saklar-akses";
				baris.append(teks, c);
				isi.append(baris);
			}
		}
		// what this role can never have, with why: a switch missing without a word looks like a bug
		const tidak = Object.entries(data.terkunci_peran?.[peran] || {}).map(([f, kenapa]) => `${label[f]} (${kenapa})`);
		if (tidak.length) isi.append(el("p", "tidak", `Tidak tersedia untuk peran ini: ${tidak.join("; ")}.`));
		wadah.append(daftar, isi);
		return wadah;
	}

	function gambar() {
		const wadah = page.main.get(0);
		wadah.replaceChildren();
		const akar = el("div", "bpt-akses");
		akar.append(bpt.fiori.kepala("Setelan Akses", "Pilih peran, lalu nyalakan fitur yang boleh dibuka. Peran tetap hanya melihat data lokasinya sendiri."));
		pesan = el("p", "pesan gagal fio-galat");
		pesan.hidden = true;
		akar.append(pesan);
		wadah.append(akar);
		hitung = null;
		if (!data) return;
		if (!data.atur.includes(peran)) peran = data.atur[0];

		const perluMax = new Set(data.perlu_max);
		const label = Object.fromEntries(data.fitur);
		const kartu = el("div", "fio-kartu");
		const tabEl = el("div", "fio-tab");
		tabEl.setAttribute("role", "tablist");
		for (const [t, judul] of [["peran", "Per peran"], ["semua", "Semua peran"]]) {
			const b = el("button", t === tab ? "aktif" : null, judul);
			b.type = "button";
			b.setAttribute("role", "tab");
			b.setAttribute("aria-selected", t === tab);
			b.onclick = () => {
				tab = t;
				gambar();
				page.main.find(".fio-tab .aktif").trigger("focus");
			};
			tabEl.append(b);
		}
		kartu.append(tabEl, tab === "peran" ? perPeran(label, perluMax) : matriks(label, perluMax));
		akar.append(kartu, kaki());
		tandai();
	}

	// a locked box of the matrix says why when clicked (Abel 2026-12-31); the click lands on the cell, never on the box
	const terkunci = (sel, kenapa) => {
		sel.classList.add("terkunci");
		sel.title = kenapa;
		sel.onclick = () => frappe.show_alert({ message: frappe.utils.escape_html(kenapa), indicator: "orange" }, 6);
	};

	// "Semua peran": features down, roles across; the last columns are the roles nobody switches
	function matriks(label, perluMax) {
		const gulir = el("div", "gulir");
		const tabel = el("table");
		const kepala = el("tr");
		kepala.append(el("th", "nama", "Fitur"));
		for (const r of data.atur) kepala.append(el("th", null, __(r)));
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
					const c = saklar(r, f, label[f]);
					sel.append(c);
					if (c.disabled) terkunci(sel, `${__(r)}, ${label[f]}: ${data.terkunci_peran?.[r]?.[f] || kunciMode}.`);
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
					terkunci(sel, `${r} tidak diatur di sini. ${KUNCI_KET[r] || "Terkunci"}.`);
					baris.append(sel);
				}
				badan.append(baris);
			}
		}
		tabel.append(badan);
		gulir.append(tabel);
		return gulir;
	}

	// the save bar, stuck to the window's bottom so Simpan is always in reach
	function kaki() {
		const tombol = el("div", "tombol");
		hitung = el("span", "hitung");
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
		tombol.append(hitung, bawaan, simpan);
		return tombol;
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
