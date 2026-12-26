// Surat Perintah Kerja (bpt/spk.py): the uploader takes PDFs only, at most 10 MB, always private; the server
// refuses anything else (a public file, another user's file, a non-PDF), so the form stops it first. The BPT and the
// PDF are fixed after the first save (read_only_depends_on). The Attach field saves the form right after an upload:
// fill the other fields first.
const BERKAS_MAKS = 10 * 1024 * 1024;

frappe.ui.form.on("Surat Perintah Kerja", {
	refresh(frm) {
		// the Attach control merges df.options into the uploader's options (attach.js set_upload_options): PDF only,
		// private, and no "Set all public" toggle (file_uploader.bundle.js allow_toggle_private)
		frm.set_df_property("berkas", "options", {
			restrictions: { allowed_file_types: [".pdf"], max_file_size: BERKAS_MAKS },
			make_attachments_public: 0,
			allow_toggle_private: false,
		});
		// read only on the cloud for who bpt.spk.cek_tulis refuses there: no `spk_ubah`, or a copy connected (it owns SPKs)
		if (frappe.boot.bpt_mode === "sumber" && !frappe.boot.bpt_fitur?.includes("spk_ubah")) frm.disable_form();
	},
	berlaku_sampai(frm) {
		const { berlaku_dari: dari, berlaku_sampai: sampai } = frm.doc;
		if (dari && sampai && sampai < dari) {
			frappe.show_alert({ message: "Berlaku sampai tidak boleh sebelum Berlaku dari.", indicator: "orange" });
			frm.set_value("berlaku_sampai", dari);
		}
	},
});
