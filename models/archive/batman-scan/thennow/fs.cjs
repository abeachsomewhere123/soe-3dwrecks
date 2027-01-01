const { chromium } = require(require('child_process').execSync('npm root -g').toString().trim() + '/playwright');
const BASE = 'http://localhost:8099';
(async () => {
  const b = await chromium.launch({ proxy: process.env.HTTPS_PROXY ? { server: process.env.HTTPS_PROXY, bypass: 'localhost' } : undefined, args: ['--use-gl=swiftshader', '--enable-webgl', '--ignore-gpu-blocklist'] });
  const out = {}; const errs = [];
  const fs = (p) => p.evaluate(() => !!document.fullscreenElement);
  // Phone: then-now
  let ctx = await b.newContext({ viewport: { width: 844, height: 390 }, isMobile: true, hasTouch: true });
  let p = await ctx.newPage(); p.on('pageerror', e => errs.push(e.message));
  await p.goto(`${BASE}/then-now/?model=batman`); await p.waitForTimeout(4000);
  await p.tap('.tn-spin'); await p.waitForTimeout(1800); out.phoneButtonTap = await fs(p);
  await p.touchscreen.tap(600, 150); await p.waitForTimeout(1800); out.phoneCanvasTap = await fs(p);
  await p.evaluate(() => document.fullscreenElement && document.exitFullscreen()); await p.waitForTimeout(1800); out.exited = !(await fs(p));
  await p.touchscreen.tap(600, 150); await p.waitForTimeout(1800); out.afterExitTap = await fs(p);
  await ctx.close();
  // Phone: viewer and homepage
  ctx = await b.newContext({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
  p = await ctx.newPage(); p.on('pageerror', e => errs.push(e.message));
  await p.goto(`${BASE}/view/?model=batman`); await p.waitForTimeout(4000);
  await p.touchscreen.tap(195, 420); await p.waitForTimeout(1800); out.viewerTap = await fs(p);
  await p.goto(`${BASE}/`); await p.waitForTimeout(3000);
  await p.touchscreen.tap(195, 120); await p.waitForTimeout(1800); out.homeTap = await fs(p);
  await ctx.close();
  // Desktop: no full screen
  ctx = await b.newContext({ viewport: { width: 1280, height: 800 } });
  p = await ctx.newPage(); p.on('pageerror', e => errs.push(e.message));
  await p.goto(`${BASE}/then-now/?model=batman`); await p.waitForTimeout(4000);
  await p.mouse.click(600, 150); await p.waitForTimeout(1800); out.desktopClick = await fs(p);
  // Quest user agent: no full screen
  await ctx.close();
  ctx = await b.newContext({ viewport: { width: 1280, height: 800 }, isMobile: true, hasTouch: true, userAgent: 'Mozilla/5.0 (X11; Linux x86_64; Quest 3) AppleWebKit/537.36 (KHTML, like Gecko) OculusBrowser/35.0 Chrome/126 Safari/537.36' });
  p = await ctx.newPage(); await p.goto(`${BASE}/then-now/?model=batman`); await p.waitForTimeout(4000);
  await p.touchscreen.tap(600, 150); await p.waitForTimeout(1800); out.questTap = await fs(p);
  const manifest = await (await p.request.get(`${BASE}/site.webmanifest`)).json(); out.manifest = manifest.display;
  console.log(JSON.stringify({ out, errs: errs.slice(0, 5) }));
  await b.close();
})();
