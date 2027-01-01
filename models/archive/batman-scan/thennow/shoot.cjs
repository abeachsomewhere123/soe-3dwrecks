const { chromium } = require(require('child_process').execSync('npm root -g').toString().trim() + '/playwright');
const fs = require('fs');
const BASE = process.env.BASE || 'http://localhost:8099';
const KEY = process.env.KEY || 'batman';
const VIEWS = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const OUT = process.argv[3] || 'shots';
(async () => {
  const b = await chromium.launch({ proxy: process.env.HTTPS_PROXY ? { server: process.env.HTTPS_PROXY, bypass: 'localhost' } : undefined, args: ['--use-gl=swiftshader', '--enable-webgl', '--ignore-gpu-blocklist'] });
  const p = await b.newPage({ viewport: { width: 1280, height: 800 } });
  const errs = [];
  p.on('pageerror', e => errs.push(e.message)); p.on('console', m => { if (m.type() === 'error') errs.push(m.text()); });
  await p.route('**/then-now/**', async (rt) => {
    const res = await rt.fetch(); let body = await res.text();
    if (body.includes('setUpComparison(viewer, extras);')) body = body.replace('setUpComparison(viewer, extras);', 'setUpComparison(viewer, extras); window.__v = viewer; window.__x = extras;');
    rt.fulfill({ response: res, body });
  });
  await p.goto(`${BASE}/then-now/?model=${KEY}`, { timeout: 120000 });
  await p.waitForFunction(() => window.__x?.state?.ghost, null, { timeout: 600000 });
  await p.waitForTimeout(+(process.env.WAIT || 3000));
  await p.click('.tn-spin');
  await p.evaluate(() => { document.querySelector('.tn-hint').style.display = 'none'; });
  for (const v of VIEWS) {
    await p.evaluate((v) => {
      const below = window.__v.belowViewer, cam = below.cameraManager.camera, c = below.cameraManager.getControls();
      c.autoRotate = false; cam.position.set(...v.pos); c.target.set(...v.target); cam.fov = v.fov || 50; cam.updateProjectionMatrix(); c.update();
    }, v);
    for (const [k, name] of [['End', 'then'], ['Home', 'now'], ['Home', 'split']]) {
      await p.focus('.tn-grip');
      if (name === 'split') { for (let i = 0; i < 25; i++) await p.keyboard.press('ArrowRight'); }
      else await p.keyboard.press(k);
      await p.waitForTimeout(2500);
      await p.screenshot({ path: `${OUT}/${v.name}-${name}.png` });
    }
  }
  console.log(JSON.stringify({ errs: errs.slice(0, 5) }));
  await b.close();
})();
