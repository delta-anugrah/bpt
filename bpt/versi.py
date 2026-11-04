"""The app version people see (Abel 2026-11-04, as in erp-internal): under the login card, and at the foot of Desk's
user menus (the sidebar's, with My Settings and Log out, and the Desktop page's avatar menu), since this Frappe has no
Settings dialog to hold it. Desk reads it from Frappe's own `frappe.boot.versions.bpt` (public/js/brand.bundle.js),
so only the login page needs this module.

`bpt.__version__` is the release number: .github/workflows/image.yml refuses a tag that is not `v` + it, and
deploy/check_image.sh checks the image holds the same. Bump it in the PR a release is tagged from."""

import json
import re

import frappe

import bpt

POLA = re.compile(r"\d+\.\d+\.\d+")


def versi() -> str:
	"""`v0.0.8`, the way a release tag is written; empty when `__version__` is not X.Y.Z, so nothing else ever
	reaches the page."""
	return f"v{bpt.__version__}" if POLA.fullmatch(bpt.__version__) else ""


def di_login(context) -> dict | None:
	"""update_website_context: on /login a small script puts the version under each login card (sign in, forgot
	password, ...; one shows at a time). Frappe's login.html has no block for it."""
	v = versi()
	if context.get("path") != "login" or not v:
		return None
	skrip = (
		"<script>document.querySelectorAll('.login-content').forEach(function (kartu) {"
		"var p = document.createElement('p');"
		"p.className = 'bpt-versi text-center mt-3 mb-0';"
		f"p.textContent = {json.dumps(v)};"
		"kartu.appendChild(p);});</script>"
	)
	return {"body_include": (context.get("body_include") or "") + skrip}


def _check():
	"""Self-check: `bench --site bpt.localhost execute bpt.versi._check`. Writes nothing; the last part renders the
	real /login as Guest through Frappe's WSGI app."""
	import frappe.app
	from werkzeug.test import Client

	assert POLA.fullmatch(bpt.__version__), f"bpt.__version__ {bpt.__version__!r} is not X.Y.Z (bpt/__init__.py)"
	assert versi() == f"v{bpt.__version__}"
	assert "bpt.versi.di_login" in frappe.get_hooks("update_website_context"), (
		"update_website_context lacks bpt.versi.di_login: restart bench start, then bench clear-cache"
	)

	h = di_login(frappe._dict(path="login", body_include="<!-- x -->"))
	assert h and h["body_include"].startswith("<!-- x -->"), "di_login dropped the page's own body_include"
	assert json.dumps(versi()) in h["body_include"] and ".login-content" in h["body_include"]
	for path in ("me", "update-password", "", None):
		assert di_login(frappe._dict(path=path)) is None, f"di_login answered on {path!r}"
	asli = bpt.__version__
	try:  # a version of another shape never reaches the page
		bpt.__version__ = "0.0.8</script><script>alert(1)//"
		assert versi() == "" and di_login(frappe._dict(path="login")) is None, "a malformed version reached /login"
	finally:
		bpt.__version__ = asli

	resp = Client(frappe.app.application).open("/login", environ_overrides={"HTTP_HOST": frappe.local.site})
	html = resp.get_data(as_text=True)
	assert resp.status_code == 200, f"/login answered {resp.status_code}"
	assert f"p.textContent = {json.dumps(versi())}" in html, "/login has no version line: bench clear-cache"
	kartu = html.rfind('class="login-content')
	assert 0 <= kartu < html.find("bpt-versi"), "the version script is not after the login cards"
	# any other page (here the 404 page) gets no script
	resp = Client(frappe.app.application).open("/tidak-ada-halaman-ini", environ_overrides={"HTTP_HOST": frappe.local.site})
	assert resp.status_code == 404 and "bpt-versi" not in resp.get_data(as_text=True), "a non-login page has the version"
	print("versi OK:", versi())
