"""The long name banner of Sumedang's twin (tools/bpt_live_14.html, signTexture) for the other twins' port scripts.

spanduk(J, anchor, x, y, w) puts it after the source line `anchor`: a w-metre banner on the inner face of the tall back
wall at plan (x, y), facing the camera, with this BPT's name (PLANT.name, set from the snapshot before the build) and
the Pertamina and PERTA logos. Desk only: it needs ASSET, which the port adds.
"""


def spanduk(J, anchor, x, y, w=17):
	if J.count(anchor) != 1:
		raise SystemExit(f'FAIL [spanduk] ({J.count(anchor)} matches): {anchor!r}')
	kode = (
		"{ // the BPT's name banner on the tall back wall, as on Sumedang's twin: name, then the Pertamina and PERTA logos\n"
		"      const cv = Object.assign(document.createElement('canvas'), {width: 2048, height: 256}), c = cv.getContext('2d');\n"
		"      const t = Object.assign(new THREE.CanvasTexture(cv), {colorSpace: THREE.SRGBColorSpace, anisotropy: 4});\n"
		"      const logos = ['pertamina-logo.png', 'perta-logo.png'].map(f => Object.assign(new Image(), {src: ASSET + f}));\n"
		"      const draw = () => {\n"
		"        c.fillStyle = '#ffffff'; c.fillRect(0, 0, 2048, 256);\n"
		"        const gr = c.createLinearGradient(0, 0, 2048, 0); gr.addColorStop(0, '#e5262b'); gr.addColorStop(1, '#0455b5');\n"
		"        c.fillStyle = gr; c.fillRect(0, 232, 2048, 24);\n"
		"        let x = 1990;                                  // logos right-aligned: [Pertamina] [PERTA]\n"
		"        for (const [im, h] of [[logos[1], 128], [logos[0], 92]]) {\n"
		"          if (!im.complete || !im.naturalWidth) continue;\n"
		"          const w = im.naturalWidth * h / im.naturalHeight; x -= w; c.drawImage(im, x, 116 - h / 2, w, h); x -= 56;\n"
		"        }\n"
		"        const nama = PLANT.name.toUpperCase();\n"
		"        c.fillStyle = '#0455b5'; c.textBaseline = 'middle';\n"
		"        let fs = 120; do c.font = `800 ${fs}px Inter, Arial`; while (c.measureText(nama).width > x - 110 && --fs > 50);\n"
		"        c.fillText(nama, 64, 120); t.needsUpdate = true;\n"
		"      };\n"
		"      logos.forEach(im => im.onload = draw); draw();\n"
		f"      const s = new THREE.Mesh(new THREE.PlaneGeometry({w}, {w / 8}), new THREE.MeshBasicMaterial({{map: t}}));\n"
		f"      s.position.copy(B({x}, {y}, 4.2)); g.add(s);\n"
		"    }"
	)
	return J.replace(anchor, anchor + '\n    ' + kode)
