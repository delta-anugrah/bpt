// Deleting picked rows (bpt/hapus.py, Abel 2026-12-24) on Data Kendaraan, Master SPBE and Dokumen SPA/LO: a checkbox
// per row and "Hapus (n)" beside the table's title, only when the server answers `bisa_hapus` (System Manager; the
// method checks it again). A live redraw keeps what is ticked; another list (`jenis`) starts empty.
export function alatHapus({ judul, pesan, sesudah }) {
	let nyala = false;
	let jenis = "";
	let lama = new Set();
	let kotak = [];
	let semua = null;
	const terpilih = () => kotak.filter((k) => k.checked).map((k) => k.value);
	const tombol = $('<button type="button" class="fio-tombol bahaya hapus-terpilih"></button>')
		.css({ marginRight: "auto" }).hide().insertAfter(judul).on("click", tanya);
	function segar() {
		const n = terpilih().length;
		tombol.text(`Hapus (${n})`).toggle(nyala && n > 0);
		if (semua) semua.checked = n > 0 && n === kotak.length;
	}
	function centang(label) {
		const c = document.createElement("input");
		c.type = "checkbox";
		c.setAttribute("aria-label", label);
		return c;
	}
	function tanya() {
		const nama = terpilih();
		const [kind, teks] = [jenis, pesan(jenis, nama)];
		const d = new frappe.ui.Dialog({
			title: "Hapus data",
			fields: [{ fieldname: "isi", fieldtype: "HTML" }, { fieldname: "galat", fieldtype: "HTML" }],
			primary_action_label: "Hapus",
			primary_action: () => {
				d.disable_primary_action();
				frappe.call({
					method: "bpt.hapus.hapus", type: "POST", args: { jenis: kind, nama: JSON.stringify(nama) }, silent: true,
					callback: () => {
						for (const k of kotak) k.checked = false;
						d.hide();
						sesudah();
					},
					error: () => {
						d.enable_primary_action();
						d.get_field("galat").$wrapper.empty().append($('<div class="galat fio-galat"></div>').text("Data belum bisa dihapus. Coba lagi."));
					},
				});
			},
		});
		d.get_primary_btn().removeClass("btn-primary").addClass("btn-danger");
		d.get_field("isi").$wrapper.empty().append($("<p></p>").text(teks));
		d.show();
	}
	return {
		// before a list is drawn again
		mulai(boleh, kind) {
			lama = new Set(kind === jenis ? terpilih() : []);
			[nyala, jenis, kotak, semua] = [!!boleh, kind, [], null];
			segar();
		},
		kepala(tr) {
			if (!nyala) return;
			semua = centang("Pilih semua");
			semua.onchange = () => {
				for (const k of kotak) k.checked = semua.checked;
				segar();
			};
			const th = document.createElement("th");
			th.appendChild(semua);
			tr.appendChild(th);
		},
		sel(tr, nama) {
			if (!nyala) return;
			const c = centang("Pilih baris");
			c.value = nama;
			c.checked = lama.has(nama);
			c.onchange = segar;
			kotak.push(c);
			tr.insertCell().appendChild(c);
		},
		segar,
	};
}
