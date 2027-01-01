const { chromium } = require(require('child_process').execSync('npm root -g').toString().trim() + '/playwright');
const fs = require('fs'), path = require('path');
const [job, page] = process.argv.slice(2); const here = '/home/user/soe-3dwrecks/reel', site = path.join(here, '..', 'site', 'assets');
const C = JSON.parse(fs.readFileSync(path.join(job, 'reel.json')));
const files = { '/render.html': [page, 'text/html'], '/reel.json': [path.join(job, 'reel.json'), 'application/json'],
  '/model.glb': [path.join(job, 'model.glb'), 'model/gltf-binary'], '/sand.jpg': [path.join(here, 'assets', 'sand.jpg'), 'image/jpeg'], '/level.js': [path.join(site, 'level.js'), 'text/javascript'] };
(async () => {
  const b = await chromium.launch({ proxy: process.env.HTTPS_PROXY ? { server: process.env.HTTPS_PROXY } : undefined, args: ['--use-gl=swiftshader', '--enable-webgl', '--ignore-gpu-blocklist'] });
  const ctx = await b.newContext({ viewport: { width: C.width, height: C.height } });
  // three.js comes from jsDelivr. Fetch it from Node and add the CORS header, so a proxy
  // that drops the header doesn't stop the page loading.
  await ctx.route('https://cdn.jsdelivr.net/**', async (rt) => { const res = await rt.fetch();
    rt.fulfill({ response: res, headers: { ...res.headers(), 'access-control-allow-origin': '*' } }); });
  await ctx.route('https://reel.test/**', (rt) => { const f = files[new URL(rt.request().url()).pathname]; console.log('serve', new URL(rt.request().url()).pathname);
    if (!f) return rt.fulfill({ status: 404, body: '' }); rt.fulfill({ status: 200, contentType: f[1], body: fs.readFileSync(f[0]) }); });
  const p = await ctx.newPage(); p.on('pageerror', (e) => console.log('page error:', e.message)); p.on('console', (m) => console.log('console:', m.text().slice(0, 200)));
  p.on('requestfailed', (r) => console.log('failed', r.url().slice(0, 100), r.failure()?.errorText)); p.on('requestfinished', (r) => { if (!r.url().includes('reel.test')) console.log('ok', r.url().slice(0, 90)); });
  await p.goto('https://reel.test/render.html');
  for (let i = 0; i < 12; i++) { await p.waitForTimeout(10000); const s = await p.evaluate(() => window.ready); console.log('t', (i + 1) * 10, 'ready', s); if (s) break; }
  await b.close();
})();
