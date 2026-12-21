from bpt import cctv


def execute():
	"""The live view's signing key in site config (bpt/cctv.py); `ensure_setup` keeps making it when missing."""
	cctv.pastikan()
