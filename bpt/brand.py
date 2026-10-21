from pathlib import Path

import frappe
from frappe import _

BRAND = "PERTA PAS"
MARK = "/assets/bpt/images/perta-pas-mark.svg"  # the P mark: favicon, splash, sidebar, desktop
LOGO = "/assets/bpt/images/perta-pas-logo.svg"  # mark + PAS, black letters: light surfaces only (login, website, email)


def extend_bootinfo(bootinfo):
	"""Every app's sidebar title and fallback logo become PERTA PAS; no Frappe changelog feed."""
	for app in bootinfo.get("app_data") or []:
		app["app_title"] = BRAND
		app["app_logo_url"] = MARK
	bootinfo.changelog_feed = []
	# /assets is cached for 12 h under a fixed URL, so the tiles carry their newest mtime (brand.bundle.js)
	ikon = Path(__file__).parent / "public/icons/desktop_icons"
	bootinfo.bpt_ikon_versi = int(max((f.stat().st_mtime for f in ikon.rglob("*.svg")), default=0))


def bahasa_tamu():
	"""before_request: guests (/login, 403, 404) get the site's language, Indonesian, not their browser's. Frappe
	picks a guest's language from the cookie or Accept-Language before System Settings; logged-in users already
	get theirs."""
	if frappe.session.user == "Guest":
		frappe.local.lang = frappe.get_system_settings("language") or "id"


def welcome_email():
	return _("Selamat datang di {0}").format(BRAND)
