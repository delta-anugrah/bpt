"""Frappe's `redis_cache` race, patched from bpt (Frappe itself is never edited here).

`frappe.utils.caching.redis_cache` reads a key, and on a miss asks Redis whether the key exists, to tell a cached
None from a miss. When another request stores the key between those two calls, `exists` is true and the wrapper
answers None, so a function that never returns None does once. Two requests right after the 1-hour TTL ran out were
enough: `get_modules_from_app` (the User form, "Pengaturan Saya") and `get_dynamic_web_pages` (a PDF download) both
failed with "'NoneType' object is not iterable", a 500 and an Error Log (desk_crawl on bpt.localhost, Abel
2026-11-04). A dialog on a kept screen is never allowed (Jesse 2026-10-21).

`pasang` (before_request, before_job; once per process) gives every wrapper the same body with one change: when the
key exists after a miss, it reads Redis again past the request-local cache, and when that is still None (a cached
None, or the key expired in between) it computes instead of answering None. The wrapper objects stay the same (only `__code__` changes), so `@frappe.whitelist`'s
registry, `from x import f` copies and `clear_cache` keep working. Later decorations get the fixed body through the
patched decorator. If Frappe's wrapper ever changes shape (other closure names), nothing is patched and `_check`
fails, so the next Frappe update is noticed. If the import fails or a module can't be patched, the patch turns itself
off or skips that module and writes one line to the `bpt.tembolok` logger (the bench's logs); `_check` fails.
To retire it once Frappe fixes the race: remove both hook entries, restart `bench start`, then delete this module.
"""

import sys

import frappe

# The first before_request hook: if importing this module failed, every request (/login too) would answer 500. So a
# Frappe that moved or renamed caching only turns the patch off (pasang does nothing, _check fails).
try:
	from frappe.utils import caching

	_ASLI = getattr(caching.redis_cache, "_bpt_asli", caching.redis_cache)
except Exception:
	caching = _ASLI = None

_terpasang = False


def _pabrik(func, func_key, user, shared):
	# Compiled here but run with caching.py's globals once it becomes a wrapper's __code__: it may only use names
	# defined there (frappe, __generate_request_cache_key) and builtins.
	def redis_cache_wrapper(*args, **kwargs):
		func_call_key = f"{func_key}::{hash(__generate_request_cache_key(args, kwargs))}"  # noqa: F821
		cached_val = frappe.cache.get_value(func_call_key, user=user, shared=shared)
		if cached_val is not None:
			return cached_val

		if frappe.cache.exists(func_call_key, user=user, shared=shared):
			# another request may have stored it after our miss (the miss also left None in the local cache); still
			# None: a cached None, or the key just expired, so compute (a cached None costs a call, never a 500)
			cached_val = frappe.cache.get_value(
				func_call_key, user=user, shared=shared, use_local_cache=False
			)
			if cached_val is not None:
				return cached_val

		val = func(*args, **kwargs)
		ttl = getattr(func, "ttl", 3600)
		frappe.cache.set_value(func_call_key, val, expires_in_sec=ttl, user=user, shared=shared)
		return val

	return redis_cache_wrapper


KODE_BARU = _pabrik(None, None, None, None).__code__


def _kode_asli():
	"""The code object of Frappe's own wrapper, taken from a throwaway decoration."""
	return _ASLI(lambda: None).__code__


def _cocok(kode) -> bool:
	return kode.co_name == "redis_cache_wrapper" and kode.co_freevars == KODE_BARU.co_freevars


def _betulkan(fungsi):
	# follow functools.wraps: @frappe.whitelist() puts its own type-checking wrapper around ours
	lapis = fungsi
	for _ in range(5):
		kode = getattr(lapis, "__code__", None)
		if kode is not None and kode is not KODE_BARU and _cocok(kode):
			lapis.__code__ = KODE_BARU
		lapis = getattr(lapis, "__wrapped__", None)
		if lapis is None:
			break
	return fungsi


def redis_cache(ttl=3600, user=None, shared=False):
	if callable(ttl):
		return _betulkan(_ASLI(ttl))
	dekorator = _ASLI(ttl=ttl, user=user, shared=shared)
	return lambda func: _betulkan(dekorator(func))


redis_cache._bpt_asli = _ASLI


def pasang(*args, **kwargs):
	"""before_request/before_job: patch once per process. Never raises: a failure here must not take a request down."""
	global _terpasang
	if _terpasang:
		return
	_terpasang = True
	gagal = []
	try:  # Frappe's other patch: a select alias must not reach a hidden column
		from bpt import kueri

		kueri.pasang()
	except Exception as e:
		gagal.append(f"kueri: {e!r}")
	try:
		if _ASLI is None or not _cocok(_kode_asli()):
			gagal.append("Frappe's redis_cache changed shape: not patched")
			return
		caching.redis_cache = redis_cache
		for nama, modul in list(sys.modules.items()):
			if modul is None or not nama.startswith(("frappe", "erpnext", "bpt")):
				continue
			try:  # one odd module must not leave the rest unpatched
				for nilai in list(getattr(modul, "__dict__", {}).values()):
					if callable(nilai):
						_betulkan(nilai)
				# a module that imported the decorator before us and decorates later gets the fixed one too
				if getattr(modul, "redis_cache", None) is _ASLI:
					modul.redis_cache = redis_cache
			except Exception:
				gagal.append(nama)
	except Exception as e:
		gagal.append(repr(e))
	finally:
		if gagal:
			try:  # a log file line, no DB write in before_request
				frappe.logger("bpt.tembolok").warning("patch incomplete: %s", gagal[:10])
			except Exception:
				pass


def _check():
	"""bench --site bpt.localhost execute bpt.tembolok._check"""
	for hook in ("before_request", "before_job"):
		assert "bpt.tembolok.pasang" in frappe.get_hooks(hook), (
			f"tembolok.pasang is not in the cached {hook} hooks: restart bench start, then bench clear-cache"
		)
	pasang()  # bench execute fires no request hooks, so the check patches its own process
	asli = _kode_asli()
	assert _cocok(asli), (
		"Frappe's redis_cache wrapper changed shape (closure names or name); re-check bpt/tembolok.py against "
		"apps/frappe/frappe/utils/caching.py"
	)
	assert caching.redis_cache is redis_cache, (
		"pasang did not patch the decorator: see the bpt.tembolok log for what failed"
	)

	from frappe.utils import modules, pdf
	from frappe.website.doctype.web_page import web_page

	for fungsi in (modules.get_modules_from_app, web_page.get_dynamic_web_pages, pdf.is_wkhtmltopdf_valid):
		lapis = fungsi
		while lapis.__code__.co_name != "redis_cache_wrapper" and getattr(lapis, "__wrapped__", None):
			lapis = lapis.__wrapped__
		assert lapis.__code__ is KODE_BARU, (
			f"{fungsi.__module__}.{fungsi.__name__} still has Frappe's racy body"
		)
	assert pdf.is_wkhtmltopdf_valid in frappe.whitelisted, "is_wkhtmltopdf_valid lost its whitelist entry"

	# The race, replayed: the miss leaves None in the request-local cache, then another request stores the key.
	def _balapan(fungsi, kunci):
		import pickle

		frappe.cache.delete_value(kunci)
		assert frappe.cache.get_value(kunci) is None  # our miss: None now sits in the local cache
		frappe.cache.set(
			frappe.cache.make_key(kunci), pickle.dumps(["isi"]), ex=60
		)  # the other request's store
		frappe.local.cache[frappe.cache.make_key(kunci)] = None
		try:
			return fungsi()
		finally:
			frappe.cache.delete_value(kunci)

	def contoh():
		return ["dihitung"]

	kunci_dasar = f"{contoh.__module__}.{contoh.__qualname__}::{hash(())}"
	rusak = _ASLI(ttl=60)(contoh)
	assert _balapan(rusak, kunci_dasar) is None, "Frappe's own wrapper no longer races: drop bpt/tembolok.py"
	benar = redis_cache(ttl=60)(contoh)
	assert benar.__code__ is KODE_BARU
	assert _balapan(benar, kunci_dasar) == ["isi"], "the fixed wrapper still answers None in the race"

	# a None result (cached, or a key that expired between exists and the second read) is computed again, never
	# a stale None; a plain miss computes and stores
	panggil = []

	def kosong():
		panggil.append(1)

	k = f"{kosong.__module__}.{kosong.__qualname__}::{hash(())}"
	frappe.cache.delete_value(k)
	tanpa = redis_cache(ttl=60)(kosong)
	assert tanpa() is None and frappe.cache.exists(k), "a None result was not stored"
	frappe.local.cache.pop(frappe.cache.make_key(k), None)
	assert tanpa() is None and len(panggil) == 2, (
		f"a cached None was not computed again: {len(panggil)} calls"
	)
	frappe.cache.delete_value(k)
	frappe.cache.delete_value(kunci_dasar)
	assert benar() == ["dihitung"]
	frappe.cache.delete_value(kunci_dasar)

	# user=True: the second read uses the caller's own key, so another user's stored value never comes back
	def siapa():
		return [frappe.session.user]

	per_user = redis_cache(ttl=60, user=True)(siapa)
	ku = f"{siapa.__module__}.{siapa.__qualname__}::{hash(())}"
	asal = frappe.session.user
	try:
		frappe.set_user("Administrator")
		frappe.cache.delete_value(ku, user=True)
		assert per_user() == ["Administrator"]
		frappe.set_user("Guest")
		frappe.cache.delete_value(ku, user=True)
		frappe.local.cache[frappe.cache.make_key(ku, user=True)] = (
			None  # Guest's miss, Administrator's key is set
		)
		assert per_user() == ["Guest"], "user=True wrapper answered another user's cached value"
	finally:
		frappe.cache.delete_value(ku, user=True)
		frappe.set_user("Administrator")
		frappe.cache.delete_value(ku, user=True)
		frappe.set_user(asal)
	print("tembolok._check: OK")
