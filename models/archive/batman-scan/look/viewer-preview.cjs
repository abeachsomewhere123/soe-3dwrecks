// Open the real dev viewer, but serve a local GLB in place of the Batman model.
const { chromium } = require('playwright');
const fs = require('fs');
(async () => {
  const [glb, out, cam] = process.argv.slice(2);
  const b = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  const p = await b.newPage({ viewport: { width: 1440, height: 900 } });
  if (glb !== '-') await p.route(/\/dev\/v\/[^/]+\/Batman\.glb/, (r) => r.fulfill({ status: 200, contentType: 'model/gltf-binary', body: fs.readFileSync(glb) }));
  const errs = []; p.on('pageerror', (e) => errs.push(e.message));
  await p.goto('https://dev.soe-3dwrecks.pages.dev/view/?model=batman');
  await p.waitForTimeout(110000);
  await p.screenshot({ path: out }); console.log(out, 'errors', errs.length);
  await b.close();
})();
