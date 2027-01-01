const { chromium } = require(require('child_process').execSync('npm root -g').toString().trim() + '/playwright');
(async () => {
  const b = await chromium.launch({ proxy: process.env.HTTPS_PROXY ? { server: process.env.HTTPS_PROXY, bypass: 'localhost' } : undefined, args: ['--use-gl=swiftshader'] });
  const ctx = await b.newContext({ viewport: { width: 844, height: 390 }, isMobile: true, hasTouch: true });
  const p = await ctx.newPage(); p.on('console', m => console.log('console', m.text()));
  await p.goto('http://localhost:8099/then-now/?model=batman'); await p.waitForTimeout(3000);
  console.log(await p.evaluate(() => ({ coarse: matchMedia('(pointer: coarse)').matches, req: !!document.documentElement.requestFullscreen, dm: matchMedia('(display-mode: fullscreen), (display-mode: standalone)').matches, ua: navigator.userAgent })));
  await p.evaluate(() => { document.addEventListener('pointerup', (e) => console.log('pointerup', e.pointerType, e.target.tagName), true); document.addEventListener('fullscreenerror', () => console.log('fs error')); });
  await p.touchscreen.tap(600, 150); await p.waitForTimeout(800);
  console.log('fs', await p.evaluate(() => !!document.fullscreenElement));
  await p.evaluate(() => document.querySelector('#viewer').click()); await p.waitForTimeout(500);
  console.log('fs2', await p.evaluate(() => !!document.fullscreenElement));
  await b.close();
})();
