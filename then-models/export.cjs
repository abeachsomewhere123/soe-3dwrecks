// Export the Batman reconstruction (ship frame, x forward, y up) as GLB.
const { chromium } = require(require('child_process').execSync('npm root -g').toString().trim() + '/playwright');
const fs = require('fs');
(async () => {
  const b = await chromium.launch({ args: ['--use-gl=swiftshader', '--enable-webgl', '--ignore-gpu-blocklist'] });
  const p = await b.newPage({ viewport: { width: 1000, height: 700 } });
  p.on('pageerror', e => console.log('pageerror', e.message));
  await p.route('**/x/GLTFExporter.js', r => r.fulfill({ path: __dirname + '/npm/package/examples/jsm/exporters/GLTFExporter.js', contentType: 'text/javascript' }));
  await p.goto(`http://localhost:8099/then-now/?model=${process.env.KEY || 'batman'}`);
  await p.waitForFunction(() => window.wreckExtras?.state?.ghost, null, { timeout: 300000 });
  await p.waitForTimeout(3000);
  const res = await p.evaluate(async () => {
    const { GLTFExporter } = await import('/x/GLTFExporter.js');
    const kids = window.wreckExtras.state.ghost.group.children;
    const ship = kids.find((c) => !c.matrixAutoUpdate) || kids[0];
    const root = ship.parent.constructor ? new (ship.constructor)() : null;
    const stats = { meshes: 0, tris: 0, skipped: {} };
    const cache = new Map();
    const T = ship.position.constructor; const THREEx = { CanvasTexture: window.wreckExtras.state.ghost.group.children.length && null };
    const anyTex = (() => { let t = null; ship.traverse((o) => { if (!t && o.material?.map) t = o.material.map; }); return t; })();
    const toNormal = (src, strength) => {
      const w = src.width, h = src.height, sc = src.getContext('2d').getImageData(0, 0, w, h).data;
      const cv = document.createElement('canvas'); cv.width = w; cv.height = h;
      const ctx = cv.getContext('2d'), out = ctx.createImageData(w, h);
      const H = (x, y) => sc[(((y + h) % h) * w + ((x + w) % w)) * 4] / 255;
      for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
        const dx = (H(x + 1, y) - H(x - 1, y)) * strength, dy = (H(x, y + 1) - H(x, y - 1)) * strength;
        const l = Math.hypot(dx, dy, 1), i = (y * w + x) * 4;
        out.data[i] = (-dx / l * 0.5 + 0.5) * 255; out.data[i + 1] = (dy / l * 0.5 + 0.5) * 255; out.data[i + 2] = (1 / l * 0.5 + 0.5) * 255; out.data[i + 3] = 255;
      }
      ctx.putImageData(out, 0, 0);
      const t = anyTex.clone(); t.image = cv; t.colorSpace = ''; t.needsUpdate = true; return t;
    };
    ship.updateMatrixWorld(true);
    const inv = ship.matrixWorld.clone().invert();
    ship.traverse((o) => {
      if (o === ship) return;
      if (!o.isMesh || o.isSprite || !o.visible) { if (o.type !== 'Group' && o.type !== 'Object3D') stats.skipped[o.type] = (stats.skipped[o.type] || 0) + 1; return; }
      let vis = true; o.traverseAncestors((a) => { if (a !== ship.parent && !a.visible && a !== ship) vis = false; });
      if (!vis) return;
      const mats = (Array.isArray(o.material) ? o.material : [o.material]).map((m) => {
        if (cache.has(m)) return cache.get(m);
        const c = m.clone();
        if (m.depthWrite === false) { c.transparent = true; c.opacity = 0.4; }      // glass
        else { c.opacity = 1; c.transparent = false; c.depthWrite = true; }          // name decals keep alphaTest
        // glTF has no bump maps: turn the bump into a normal map.
        if (m.bumpMap && !m.normalMap && m.bumpMap.image?.getContext) {
          const n = toNormal(m.bumpMap.image, Math.min(4, m.bumpScale || 1));
          n.wrapS = m.bumpMap.wrapS; n.wrapT = m.bumpMap.wrapT; n.repeat.copy(m.bumpMap.repeat); n.offset.copy(m.bumpMap.offset);
          c.normalMap = n; c.bumpMap = null;
        }
        cache.set(m, c); return c;
      });
      // Build each texture's repeat and offset into the UVs (and leave the
      // exported textures untransformed), so no exporter or importer can
      // flip or shift them: the hull's waterline band sits at a fixed height.
      const m0 = Array.isArray(o.material) ? o.material[0] : o.material;
      let geom = o.geometry;
      const tx = m0.map || m0.bumpMap || m0.roughnessMap || m0.normalMap;
      if (tx && geom.attributes.uv && (tx.repeat.x !== 1 || tx.repeat.y !== 1 || tx.offset.x || tx.offset.y || tx.rotation)) {
        tx.updateMatrix();
        const e = tx.matrix.elements;
        geom = geom.clone();
        const uv = geom.attributes.uv;
        for (let i = 0; i < uv.count; i++) {
          const u = uv.getX(i), v = uv.getY(i);
          uv.setXY(i, e[0] * u + e[3] * v + e[6], e[1] * u + e[4] * v + e[7]);
        }
        uv.needsUpdate = true;
        for (const m of mats) for (const k of ['map', 'bumpMap', 'roughnessMap', 'normalMap', 'metalnessMap']) {
          if (!m[k]) continue;
          if (!m[k].__flat) { const t = m[k].clone(); t.repeat.set(1, 1); t.offset.set(0, 0); t.rotation = 0; t.__flat = true; t.needsUpdate = true; m[k] = t; }
        }
      }
      const c = new o.constructor(geom, Array.isArray(o.material) ? mats : mats[0]);
      c.name = o.name || o.material?.name || 'part';
      c.matrixAutoUpdate = false; c.matrix.multiplyMatrices(inv, o.matrixWorld);
      root.add(c); stats.meshes++;
      const g = o.geometry; stats.tris += (g.index ? g.index.count : g.attributes.position.count) / 3;
    });
    const buf = await new GLTFExporter().parseAsync(root, { binary: true, maxTextureSize: 2048 });
    let s = ''; const u = new Uint8Array(buf); for (let i = 0; i < u.length; i += 0x8000) s += String.fromCharCode.apply(null, u.subarray(i, i + 0x8000));
    return { b64: btoa(s), stats };
  });
  fs.writeFileSync(process.argv[2], Buffer.from(res.b64, 'base64'));
  console.log(JSON.stringify(res.stats), fs.statSync(process.argv[2]).size);
  await b.close();
})();
