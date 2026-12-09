"""The trucks' side board in Desk (the PSO PNG, Gambar 4.3 p.30, with this BPT's name, NIR and city), shared by the CMG and
UJB port scripts so every truck board stays the same: papanTruk() as JS source, inserted by the port. Needs ASSET and PLANT."""

PAPAN_TRUK = """function papanTruk() {                               // the truck board's lower three lines (name, NIR, address) for this BPT
  const cv = Object.assign(document.createElement('canvas'), {width: 2800, height: 700}), g = cv.getContext('2d');   // 10 px/cm
  const t = Object.assign(new THREE.CanvasTexture(cv), {colorSpace: THREE.SRGBColorSpace, anisotropy: 4});
  const img = new Image();
  img.onload = () => {
    // make_sign.py: green panel x 60-220 cm, these lines Arial Narrow at x 66 cm, cap 5 cm (70 px), cap tops 36/46.5/57 cm
    g.drawImage(img, 0, 0, 2800, 700); g.fillStyle = '#c1d137'; g.fillRect(605, 335, 1590, 360);
    g.fillStyle = '#000';
    const line = (txt, y) => { let f = 70; do g.font = `400 ${f--}px "Arial Narrow", Arial, sans-serif`; while (g.measureText(txt).width > 1480 && f > 20); g.fillText(txt, 660, y); };
    line(PLANT.name.toUpperCase().replace(/^PT /, 'PT. '), 410);
    line('NIR : X.X.XXXXXX', 515);
    line(`Jl. ........................................  ${PLANT.area.split(',')[0]}`, 620);
    t.needsUpdate = true;
  };
  img.src = ASSET + 'truck_board_pso.png';
  return t;
}
"""
