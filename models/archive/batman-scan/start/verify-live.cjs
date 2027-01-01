const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  const run = async (opts, url, out, wait) => { const p = await b.newPage(opts); const errs = []; p.on('pageerror', (e) => errs.push(e.message));
    await p.goto(url); await p.waitForTimeout(wait); await p.screenshot({ path: out }); console.log(out, 'errors', errs.length, errs.slice(0, 2)); await p.close(); };
  await Promise.all([
    run({ viewport: { width: 412, height: 706 }, isMobile: true, hasTouch: true, deviceScaleFactor: 1 }, 'https://3dwrecks.southernoceanexploration.com/view/?model=batman', 'live-phone.png', 110000),
    run({ viewport: { width: 1440, height: 810 } }, 'https://3dwrecks.southernoceanexploration.com/view/?model=batman', 'live-desk.png', 110000),
    run({ viewport: { width: 1280, height: 900 } }, 'https://3dwrecks.southernoceanexploration.com/', 'live-home.png', 15000),
  ]);
  await b.close();
})();
