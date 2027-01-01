// One load of the phone viewer, then a screenshot per camera in cams.json [{name,c:[x,y,z],t:[x,y,z]}].
const { chromium } = require('playwright'); const fs = require('fs');
(async () => {
  const [camsFile, w, h, glb] = process.argv.slice(2);
  const cams = JSON.parse(fs.readFileSync(camsFile));
  const b = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  const p = await b.newPage({ viewport: { width: +(w || 412), height: +(h || 706) }, deviceScaleFactor: 1 });
  await p.route(/\/view\/(\?.*)?$/, async (r) => { const res = await r.fetch(); let t = await res.text();
    t = t.replace('const viewer = new ModelViewer(', 'const viewer = window.__v = new ModelViewer('); r.fulfill({ response: res, body: t }); });
  if (glb) await p.route(/\/dev\/v\/[^/]+\/Batman\.glb/, (r) => r.fulfill({ status: 200, contentType: 'model/gltf-binary', body: fs.readFileSync(glb) }));
  await p.goto('https://dev.soe-3dwrecks.pages.dev/view/?model=batman');
  await p.waitForFunction(() => window.__v?.belowViewer?.cameraManager?.getControls?.(), null, { timeout: 120000 });
  await p.waitForTimeout(90000);
  for (const s of cams) {
    await p.evaluate((s) => { const cm = window.__v.belowViewer.cameraManager, c = cm.getCamera(), ctl = cm.getControls();
      c.position.set(...s.c); ctl.target.set(...s.t); ctl.update(); }, s);
    await p.waitForTimeout(3000); await p.screenshot({ path: `${s.name}.png` });
  }
  await b.close();
})();
