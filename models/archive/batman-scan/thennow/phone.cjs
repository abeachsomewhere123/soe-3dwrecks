const { chromium } = require(require('child_process').execSync('npm root -g').toString().trim() + '/playwright');
const BASE = process.env.BASE || 'http://localhost:8099', KEY = process.env.KEY || 'batman', OUT = process.argv[2] || 'phone', TAP = process.env.TAP;
(async () => {
  const b = await chromium.launch({ proxy: process.env.HTTPS_PROXY ? { server: process.env.HTTPS_PROXY, bypass: 'localhost' } : undefined, args: ['--use-gl=swiftshader', '--enable-webgl', '--ignore-gpu-blocklist'] });
  const errs = [];
  for (const [name, w, h] of [['land', 844, 390], ['port', 390, 844], ['smallland', 667, 375]]) {
    const ctx = await b.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: 2, isMobile: true, hasTouch: true });
    const p = await ctx.newPage();
    p.on('pageerror', e => errs.push(e.message));
    await p.route('**/then-now/**', async (rt) => { const res = await rt.fetch(); let body = await res.text(); body = body.replace('setUpComparison(viewer, extras);', 'setUpComparison(viewer, extras); window.__x = extras;'); rt.fulfill({ response: res, body }); });
    await p.goto(`${BASE}/then-now/?model=${KEY}`, { timeout: 120000 });
    await p.waitForFunction(() => window.__x?.state?.ghost, null, { timeout: 600000 });
    await p.waitForTimeout(600);
    await p.click('.tn-spin');
    await p.waitForTimeout(1500);
    await p.screenshot({ path: `${OUT}-${name}.png` });
    if (TAP && await p.isVisible('.tn-info')) { await p.tap('.tn-info'); await p.waitForTimeout(800); await p.screenshot({ path: `${OUT}-${name}-about.png` }); }
    await ctx.close();
  }
  console.log(JSON.stringify({ errs: errs.slice(0, 5) }));
  await b.close();
})();
