// Dev viewer with a local Batman GLB: wide shot, then a zoomed close-up.
const { chromium } = require('playwright'); const fs = require('fs');
(async () => {
  const [glb, tag] = process.argv.slice(2);
  const b = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  const p = await b.newPage({ viewport: { width: 1440, height: 900 } });
  if (glb !== '-') await p.route(/\/dev\/v\/[^/]+\/Batman\.glb/, (r) => r.fulfill({ status: 200, contentType: 'model/gltf-binary', body: fs.readFileSync(glb) }));
  await p.goto('https://dev.soe-3dwrecks.pages.dev/view/?model=batman'); await p.waitForTimeout(100000);
  await p.mouse.move(560, 600);
  for (let i = 0; i < 14; i++) { await p.mouse.wheel(0, -300); await p.waitForTimeout(250); }
  await p.waitForTimeout(8000); await p.screenshot({ path: `close-${tag}.png` });
  await b.close();
})();
