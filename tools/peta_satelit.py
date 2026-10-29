"""BPT Live map ground: Indonesia as a dark satellite photo (Jesse 2026-10-22, after his Cannes reference).

Colour from NASA Blue Marble Next Generation (topo.bathy, August 2004), relief and sea depth from NOAA ETOPO1; both public
domain. Land: the photo, muted toward olive, with ETOPO hillshade. Sea: repainted from depth (teal to near-black), turquoise
shallows within ~25 km of a coast and a pale surf line. The edges fade to the deep-sea colour peta.js uses beyond them.

Writes bpt/public/images/peta_satelit_{barat,timur}.jpg: lon 90-118 and 118-148, lat 16 to -21, 110 px per degree,
3080 and 3300 x 4070 (under 4096, the smallest common WebGL texture limit), and the relief peta.js raises the land by,
peta_tinggi_{barat,timur}.png: land height at 60 px per degree (ETOPO1's own), 0 = sea level, 255 = TINGGI_MAX metres. The frame reaches past Indonesia's so its
edges, faded into the deep sea, stay out of the map's views; land beyond Indonesia (Asia, Australia) is dimmed. The downloads (~125 MB) are cached in tools/out/peta_data.
Run from the repo: python3 tools/peta_satelit.py   (numpy, scipy, Pillow)
"""
import os
import sys
import time
import urllib.error
import urllib.request

import numpy as np
from PIL import Image
from scipy import ndimage
from scipy.io import netcdf_file

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'tools', 'out', 'peta_data')
OUT = os.path.join(ROOT, 'bpt', 'public', 'images')
BM = 'https://eoimages.gsfc.nasa.gov/images/imagerecords/73000/73776/world.topo.bathy.200408.3x21600x21600.{}.jpg'
ETOPO = ('https://coastwatch.pfeg.noaa.gov/erddap/griddap/etopo180.nc'
	'?altitude%5B(-21.5):1:(16.5)%5D%5B(89.5):1:(148.5)%5D')
LON0, LON1, LAT0, LAT1, PPD = 90.0, 148.0, 16.0, -21.0, 110   # west, east, north, south; px per degree
SPLIT = 118.0                                                  # the two textures meet here (peta.js LON0)
DEEP = '#04181d'                                               # beyond the edges; peta.js uses the same
TINGGI_MAX = 5000.0                                            # metres at 255 in the height maps (peta.js TINGGI_MAX)
Image.MAX_IMAGE_PIXELS = None


def unduh():
	os.makedirs(DATA, exist_ok=True)
	for name, url in [('D1.jpg', BM.format('D1')), ('D2.jpg', BM.format('D2')), ('etopo_v2.nc', ETOPO)]:
		path = os.path.join(DATA, name)
		if os.path.exists(path) and os.path.getsize(path) > 1e6:
			continue
		for coba in range(5):                                   # NOAA's ERDDAP answers 503 now and then
			try:
				print('unduh', url)
				urllib.request.urlretrieve(url, path + '.part')
				break
			except urllib.error.HTTPError as e:
				if coba == 4 or e.code < 500:
					raise
				time.sleep(10)
		os.replace(path + '.part', path)


def rgb(h):
	return np.array([int(h[i:i + 2], 16) for i in (1, 3, 5)], np.float32) / 255


def smoothstep(a, b, x):
	t = np.clip((x - a) / (b - a), 0, 1)
	return t * t * (3 - 2 * t)


def foto(h, w):
	"""Blue Marble at the full 240 px per degree, cropped, then resized to PPD (tiles D1: 0-90N, D2: 0-90S, 90-180E)"""
	parts = []
	for tile, top, bot in (('D1', 0.0, LAT0), ('D2', LAT1, 0.0)):
		rows = ((90 - bot) * 240, (90 - top) * 240) if tile == 'D1' else (-bot * 240, -top * 240)
		im = Image.open(os.path.join(DATA, tile + '.jpg'))
		parts.append(im.crop((int((LON0 - 90) * 240), int(rows[0]), int((LON1 - 90) * 240), int(rows[1]))))
		im.close()
	full = Image.new('RGB', (parts[0].width, sum(p.height for p in parts)))
	full.paste(parts[0], (0, 0)); full.paste(parts[1], (0, parts[0].height))
	return np.asarray(full.resize((w, h), Image.LANCZOS), np.float32) / 255


def etopo():
	nc = netcdf_file(os.path.join(DATA, 'etopo_v2.nc'), 'r', mmap=False)
	lat, lon = nc.variables['latitude'][:].copy(), nc.variables['longitude'][:].copy()
	z = nc.variables['altitude'][:].astype(np.float32)
	nc.close()
	if lat[0] > lat[-1]:
		lat, z = lat[::-1], z[::-1]
	return lat, lon, z


def resample(field, lat, lon, h, w):
	la = LAT0 - (np.arange(h) + .5) / PPD
	lo = LON0 + (np.arange(w) + .5) / PPD
	R, C = np.meshgrid((la - lat[0]) / (lat[1] - lat[0]), (lo - lon[0]) / (lon[1] - lon[0]), indexing='ij')
	return ndimage.map_coordinates(field, [R, C], order=1, mode='nearest').astype(np.float32)


def hillshade(z, lat, exag=9.0, az=315, alt=38):
	dy = 1852.0                                        # 1 arc-minute of latitude, metres
	dx = 1852.0 * np.cos(np.radians(lat))[:, None]
	gy, gx = np.gradient(np.maximum(z, 0) * exag)
	gx, gy = gx / dx, gy / dy
	slope, aspect = np.arctan(np.hypot(gx, gy)), np.arctan2(-gx, gy)
	a, b = np.radians(az), np.radians(alt)
	return np.clip(np.sin(b) * np.cos(slope) + np.cos(b) * np.sin(slope) * np.cos(a - aspect), 0, 1)


def noise(h, w, scale, seed):
	r = np.random.default_rng(seed).standard_normal((h // scale + 2, w // scale + 2)).astype(np.float32)
	r = ndimage.gaussian_filter(r, 1.2)
	return ndimage.zoom(r, (h / r.shape[0], w / r.shape[1]), order=3)[:h, :w]


def darat(c, hs, elev):
	lum = c @ np.array([.299, .587, .114], np.float32)
	c = lum[..., None] + (c - lum[..., None]) * .70             # muted
	c = c * np.array([1.0, .95, .74], np.float32)               # greens toward olive
	c = np.clip((c - .02) * 1.5, 0, 1) ** 1.14                  # readable, darker mids
	hi = smoothstep(800, 2600, elev)[..., None]
	return np.clip(c * (.42 + .95 * hs)[..., None] * (1 - .15 * hi) + hi * .04, 0, 1)


LAUT = [(0, '#24727a'), (30, '#1c646d'), (90, '#17565f'), (300, '#11454e'), (1500, '#0b3540'), (4000, '#072530'),
	(8000, DEEP)]


def laut(dep, h, w):
	t = np.log1p(np.maximum(dep, 0))
	xs = np.array([np.log1p(d) for d, _ in LAUT])
	cs = np.stack([rgb(c) for _, c in LAUT])
	out = np.stack([np.interp(t, xs, cs[:, k]) for k in range(3)], -1).astype(np.float32)
	n = noise(h, w, 84, 1) * .5 + noise(h, w, 20, 2) * .35      # haze and turbidity
	shallow = 1 - smoothstep(20, 400, dep)
	return out * (1 + n[..., None] * (.06 + .10 * shallow[..., None]))


def buat():
	h, w = int(round((LAT0 - LAT1) * PPD)), int(round((LON1 - LON0) * PPD))
	bm = foto(h, w)
	lat, lon, z = etopo()
	elev = resample(np.maximum(z, 0), lat, lon, h, w)
	dep = -resample(ndimage.gaussian_filter(np.minimum(z, 0), 1.5), lat, lon, h, w)
	zraw = resample(z, lat, lon, h, w)
	hs = resample(hillshade(z, lat), lat, lon, h, w)
	# land from the photo itself (its sea is blue); ETOPO's 1.8 km coast leaves swamps and estuaries grey
	water = (bm[..., 2] > bm[..., 0] + .04) & (bm[..., 2] >= bm[..., 1] - .01)
	water = ndimage.binary_opening(water, iterations=1) | (zraw < -30)
	land = ndimage.gaussian_filter((~water).astype(np.float32), .8)
	S = laut(dep, h, w)
	k = PPD / 120                                                 # the tuning was done at 120 px per degree
	jarak = ndimage.distance_transform_edt(land < .5) / k        # px (at 120) from the coast, sea side
	tq = np.exp(-jarak / 9.0) * (1 - smoothstep(60, 900, dep)) * .85
	S = S + (rgb('#3fa9ad') - S) * tq[..., None]
	buih = np.exp(-jarak / 1.3) * .55 + np.exp(-jarak / 3.5) * .15
	S = S + (np.array([.72, .90, .88], np.float32) - S) * buih[..., None]
	img = S * (1 - land[..., None]) + darat(bm, hs, elev) * land[..., None]
	yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
	lo, la = LON0 + xx / PPD, LAT0 - yy / PPD
	# outside Indonesia (an ellipse around it) the photo dims, so Asia and Australia sit back like the reference's edges
	luar = smoothstep(.95, 1.3, np.hypot((lo - 118) / 31, (la + 2.5) / 16.5))[..., None]
	img = img * (1 - .55 * luar) + rgb(DEEP) * .55 * luar
	# the edges fade to the deep sea, so the plane beyond the texture continues it
	tepi = np.minimum(np.minimum(xx, w - 1 - xx), np.minimum(yy, h - 1 - yy)) / (.06 * min(h, w))
	f = smoothstep(0, 1, tepi)[..., None]
	img = img * f + rgb(DEEP) * (1 - f)
	img = (np.clip(img, 0, 1) * 255).astype(np.uint8)
	# relief: land only (the photo's coast), softened so the 8-bit steps don't show
	tinggi = ndimage.gaussian_filter(elev * np.clip(land * 1.4 - .2, 0, 1), 1.2)
	tinggi = (np.clip(tinggi / TINGGI_MAX, 0, 1) * 255 + .5).astype(np.uint8)
	th, tw = int(round((LAT0 - LAT1) * 60)), int(round((LON1 - LON0) * 60))
	tinggi = np.asarray(Image.fromarray(tinggi).resize((tw, th), Image.LANCZOS))
	tx = int(round((SPLIT - LON0) * 60))
	for name, part in (('barat', tinggi[:, :tx]), ('timur', tinggi[:, tx:])):
		path = os.path.join(OUT, f'peta_tinggi_{name}.png')
		Image.fromarray(part, 'L').save(path, optimize=True)
		print(path, part.shape[1], 'x', part.shape[0], os.path.getsize(path) // 1024, 'KB')
	x = int(round((SPLIT - LON0) * PPD))
	for name, part in (('barat', img[:, :x]), ('timur', img[:, x:])):
		path = os.path.join(OUT, f'peta_satelit_{name}.jpg')
		Image.fromarray(part).save(path, quality=84, optimize=True, progressive=True)
		print(path, part.shape[1], 'x', part.shape[0], os.path.getsize(path) // 1024, 'KB')


if __name__ == '__main__':
	unduh()
	buat()
	sys.exit(0)
