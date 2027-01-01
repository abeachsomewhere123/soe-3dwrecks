const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  const p = await b.newPage({ viewport: { width: 412, height: 706 } });
  await p.route(/\/view\/(\?.*)?$/, async (r) => { const res = await r.fetch(); let t = await res.text();
    t = t.replace('const viewer = new ModelViewer(', 'const viewer = window.__v = new ModelViewer('); r.fulfill({ response: res, body: t }); });
  await p.goto('https://dev.soe-3dwrecks.pages.dev/view/?model=batman');
  await p.waitForFunction(() => window.__v?.belowViewer?.cameraManager?.getControls?.(), null, { timeout: 120000 });
  await p.waitForTimeout(90000);
  console.log(JSON.stringify(await p.evaluate(() => {
    const sm = window.__v.belowViewer.sceneManager; const sc = sm.scene || sm.getScene(); const mats = new Set(); let n = 0;
    sc.traverse((o) => { if (o.isMesh && o.geometry?.attributes?.position?.count > 5000) { n++; mats.add(o.matrixWorld.elements.map((v) => +v.toFixed(5)).join(',')); } });
    const c = window.__v.belowViewer.cameraManager.getCamera();
    return { n, mats: [...mats], near: c.near, far: c.far, fov: c.fov };
  })));
  await b.close();
})();
