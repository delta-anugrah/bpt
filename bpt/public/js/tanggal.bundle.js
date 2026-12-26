// One date picker for every screen (Abel 2026-12-27). Frappe's Date, Datetime, Time and DateRange fields, list and report
// filters and our own pages all open the same air-datepicker, so it is set up here once: Indonesian months and days, a
// week that starts on Monday, keys. Its look is tanggal.bundle.css. A page of our own calls bpt.tanggal(), never
// <input type="date">: the browser's calendar cannot be styled.
frappe.provide("bpt");

$.fn.datepicker.language.id = {
	days: ["Minggu", "Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu"],
	daysShort: ["Min", "Sen", "Sel", "Rab", "Kam", "Jum", "Sab"],
	daysMin: ["Min", "Sen", "Sel", "Rab", "Kam", "Jum", "Sab"],
	months: ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September", "Oktober", "November", "Desember"],
	monthsShort: ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"],
	today: "Hari ini",
	clear: "Hapus",
	dateFormat: "dd-mm-yyyy",
	timeFormat: "hh:ii",
	firstDay: 1,
};

const PANAH = { ArrowLeft: 37, ArrowUp: 38, ArrowRight: 39, ArrowDown: 40 };

/** Up and Down walk the calendar; Left and Right join in once a day is lit, before that they move the text cursor. */
function tombol(e) {
	const d = $(this).data("datepicker");
	if (!d || d.opts.onlyTimepicker) return;
	if (e.key === "Escape" && d.visible) {
		e.preventDefault();
		e.stopImmediatePropagation(); // closes the calendar, not the dialog around it
		d.hide();
	} else if (e.key === "Enter" && d.visible && d.focused && d.bptPanah) {
		e.preventDefault();
		e.stopImmediatePropagation();
		if (d.view !== d.opts.minView) return d.down();
		if (d._getCell(d.focused, d.cellType).hasClass("-disabled-")) return;
		const jam = d.selectedDates[0];
		if (d.timepicker && jam) d.focused.setHours(jam.getHours(), jam.getMinutes(), jam.getSeconds());
		d.selectDate(d.focused);
	} else if (PANAH[e.key] && !e.ctrlKey && !e.metaKey && !e.altKey && !e.shiftKey) {
		const naik = e.key === "ArrowUp" || e.key === "ArrowDown";
		if (!naik && !(d.visible && d.bptPanah)) return;
		e.preventDefault();
		if (!d.visible) d.show();
		d._focusNextCell(PANAH[e.key]);
		d.bptPanah = true;
	}
}

const asli = $.fn.datepicker;
$.fn.datepicker = function (opsi, ...sisa) {
	if (typeof opsi === "string") return asli.call(this, opsi, ...sisa);
	const hasil = asli.call(this, { toggleSelected: false, ...opsi, language: "id", firstDay: 1, navTitles: { days: "MM <i>yyyy</i>", months: "yyyy", years: "yyyy1 - yyyy2" } });
	this.each((_, el) => {
		el.removeEventListener("keydown", tombol, true);
		el.addEventListener("keydown", tombol, true);
		// Enter picks only a day the arrows lit: a typed date, or the mouse resting on a cell, must not lose to it
		const lepas = () => ($(el).data("datepicker").bptPanah = false);
		el.addEventListener("input", lepas);
		el.addEventListener("focus", lepas);
	});
	return hasil;
};
Object.assign($.fn.datepicker, asli);

// Frappe never tells a Datetime's calendar the field's first value, so opening it wrote "nothing selected" into the field:
// the value was gone without a warning (Frappe's Date does tell it). Hand it over, silently, each time it opens.
const DatetimeControl = frappe.ui.form.ControlDatetime.prototype;
const posisi = DatetimeControl.update_datepicker_position;
DatetimeControl.update_datepicker_position = function () {
	const isi = this.$input.val();
	const waktu = isi && frappe.datetime.user_to_obj(isi);
	if (waktu && !isNaN(waktu) && +waktu !== +this.datepicker.selectedDates[0]) {
		this.datepicker.selectedDates = [waktu];
		this.datepicker.lastSelectedDate = waktu;
		this.datepicker.date = waktu;
		this.datepicker.timepicker._setTime(waktu); // or the clock's present time replaces the field's
	}
	return posisi.call(this);
};

/** A date field for a page of our own, inside `parent`: a Frappe Date control (get_value, set_value). */
bpt.tanggal = (parent, { nama, label, ubah }) =>
	frappe.ui.form.make_control({
		parent: $(parent),
		df: { fieldtype: "Date", fieldname: nama, label, placeholder: "Pilih tanggal", input_class: "input-sm", change: ubah },
		only_input: true,
		render_input: true,
	});
