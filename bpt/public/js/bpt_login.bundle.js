// /login (web_include_js): the OTP step in Indonesian, and on the cloud and the copy a first sign-in's QR
// for the OTP app (akun._qr_login sends it instead of Frappe's QR e-mail). Frappe's login.js calls the
// global continue_otp_app.
frappe.ready(() => {
	// Forgot-password on the cloud and the copy: akun.lupa_sandi answers Frappe's own "not allowed" (login.js
	// writes it into the button) plus bpt_reset_ditolak, the Indonesian text (akun.RESET_DITOLAK), the same for
	// every address; show that text instead.
	const penangan = window.login && window.login.login_handlers;
	if (penangan && typeof penangan[200] === "function") {
		const asli200 = penangan[200];
		penangan[200] = (data) => {
			const teks = data && data.bpt_reset_ditolak;
			if (typeof teks === "string" && teks && window.location.hash === "#forgot") {
				$("section:visible .btn-primary").css("white-space", "normal");
				window.login.set_status(teks, "red");
				return;
			}
			return asli200(data);
		};
	}
	const asli = window.continue_otp_app;
	if (typeof asli !== "function") return;
	window.continue_otp_app = (setup, qr) => {
		asli(setup, qr);
		const info = $("#qr_info");
		if (setup) {
			info.text("Masukkan kode 6 angka dari aplikasi OTP.");
			return;
		}
		const svg = qr && typeof qr.svg === "string" && /^[A-Za-z0-9+/=]+$/.test(qr.svg) ? qr.svg : "";
		if (!svg) {
			info.text("Pendaftaran OTP belum selesai. Hubungi admin akun Anda.");
			return;
		}
		info.empty().append(
			$("<div>").text(
				"Pertama kali masuk: scan kode QR ini dengan aplikasi OTP (Google Authenticator atau sejenisnya), lalu masukkan kode 6 angkanya.",
			),
			$("<img>")
				.attr({ src: "data:image/svg+xml;base64," + svg, alt: "Kode QR OTP" })
				.css({ display: "block", margin: "12px auto", width: "200px", height: "200px" }),
			$("<div>").text("Tidak bisa scan? Ketik kunci ini di aplikasi (berbasis waktu):"),
			$("<code>")
				.text(String(qr.kunci || ""))
				.css({ "user-select": "all", "word-break": "break-all" }),
		);
	};
});
