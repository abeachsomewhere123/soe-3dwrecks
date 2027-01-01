// Phone-size dev viewer with the viewer object exposed; optionally set camera/target, then screenshot.
const { chromium } = require('playwright');
(async () => {
  const [out, camJson, w, h] = process.argv.slice(2);
  const b = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  const p = await b.newPage({ viewport: { width: +(w || 412), height: +(h || 706) }, deviceScaleFactor: 1, isMobile: true, hasTouch: true });
  await p.route(/\/view\/(\?.*)?$/, async (r) => {
    const res = await r.fetch(); let t = await res.text();
    t = t.replace('const viewer = new ModelViewer(', 'const viewer = window.__v = new ModelViewer(');
    r.fulfill({ response: res, body: t });
  });
  await p.goto('https://dev.soe-3dwrecks.pages.dev/view/?model=batman');
  await p.waitForFunction(() => window.__v?.belowViewer?.cameraManager?.getControls?.() && window.__v.belowViewer.sceneManager, null, { timeout: 120000 });
  await p.waitForTimeout(90000);
  const info = await p.evaluate((camJson) => {
    const cm = window.__v.belowViewer.cameraManager, c = cm.getCamera(), ctl = cm.getControls();
    if (camJson) { const s = JSON.parse(camJson); c.position.set(s.c[0], s.c[1], s.c[2]); ctl.target.set(s.t[0], s.t[1], s.t[2]); ctl.update(); }
    const sc = window.__v.belowViewer.sceneManager.scene || window.__v.belowViewer.sceneManager.getScene(); let box = null;
    sc.traverse((o) => { if (o.isMesh && o.geometry?.attributes?.position?.count > 5000) { o.geometry.computeBoundingBox(); const bb = o.geometry.boundingBox.clone().applyMatrix4(o.matrixWorld); box = box ? box.union(bb) : bb; } });
    const r = (v) => [v.x, v.y, v.z].map((n) => +n.toFixed(2));
    return { cam: r(c.position), target: r(ctl.target), fov: c.fov, aspect: +c.aspect.toFixed(3), box: box && [r(box.min), r(box.max)] };
  }, camJson || '');
  await p.waitForTimeout(4000);
  await p.screenshot({ path: out });
  console.log(JSON.stringify(info));
  await b.close();
})();
