// Card picture: viewer with UI hidden, set camera, screenshot the canvas.
const { chromium } = require('playwright'); const fs = require('fs');
(async () => {
  const [glb, out, cj, w, h] = process.argv.slice(2); const s = JSON.parse(cj);
  const b = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  const p = await b.newPage({ viewport: { width: +w, height: +h }, deviceScaleFactor: 1 });
  await p.route(/\/view\/(\?.*)?$/, async (r) => { const res = await r.fetch(); let t = await res.text();
    t = t.replace('const viewer = new ModelViewer(', 'const viewer = window.__v = new ModelViewer('); r.fulfill({ response: res, body: t }); });
  if (glb !== '-') await p.route(/\/dev\/v\/[^/]+\/Batman\.glb/, (r) => r.fulfill({ status: 200, contentType: 'model/gltf-binary', body: fs.readFileSync(glb) }));
  await p.goto('https://dev.soe-3dwrecks.pages.dev/view/?model=batman');
  await p.waitForFunction(() => window.__v?.belowViewer?.cameraManager?.getControls?.(), null, { timeout: 120000 });
  await p.waitForTimeout(90000);
  await p.evaluate((s) => { const cm = window.__v.belowViewer.cameraManager, c = cm.getCamera(), ctl = cm.getControls();
    c.position.set(...s.c); ctl.target.set(...s.t); ctl.update(); }, s);
  await p.addStyleTag({ content: 'body *:not(canvas){visibility:hidden!important} canvas{visibility:visible!important}' });
  await p.waitForTimeout(4000);
  const canvas = await p.$('canvas'); await canvas.screenshot({ path: out });
  await b.close();
})();
