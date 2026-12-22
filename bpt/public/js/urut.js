// The lists' sort order (Abel 2026-12-22): newest first by default, then oldest, A - Z and Z - A. Shared by the
// cloud SPBE pages; Dokumen SPA/LO sends the value to its server (paged), the others sort the rows they hold.
export const URUT = [["baru", "Terbaru"], ["lama", "Terlama"], ["az", "A - Z"], ["za", "Z - A"]];

// the filter bar's "Urutkan" select; its value is one of URUT's keys
export const pilihUrut = (kelas = "f-urut") =>
	`<label>Urutkan:<select class="form-control input-sm ${kelas}">${URUT.map(([v, t]) => `<option value="${v}">${t}</option>`).join("")}</select></label>`;

const huruf = new Intl.Collator("id", { numeric: true, sensitivity: "base" });

// a copy of `baris` in `urut` order: `waktu(b)` a stored datetime text ("2026-12-22 10:00:00", compares as text),
// `nama(b)` the text A - Z goes by; a row without a time or a name goes last either way
export function urutkan(baris, urut, waktu, nama) {
	const arah = urut === "lama" || urut === "az" ? 1 : -1;
	const kunci = urut === "az" || urut === "za" ? (b) => String(nama(b) ?? "").trim() : (b) => String(waktu(b) ?? "");
	return [...baris].sort((a, b) => {
		const x = kunci(a);
		const y = kunci(b);
		if (!x || !y) return (x ? 0 : 1) - (y ? 0 : 1);
		return arah * (urut === "az" || urut === "za" ? huruf.compare(x, y) : x < y ? -1 : x > y ? 1 : 0);
	});
}
