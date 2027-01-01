const { chromium } = require('playwright');
(async () => {
  const [port, ...jobs] = process.argv.slice(2);
  const b = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  const p = await b.newPage({ viewport: { width: 1600, height: 1000 } });
  p.on('pageerror', (e) => console.log('ERR', e.message));
  for (const j of jobs) { const [qs, out] = j.split('>');
    await p.goto(`http://localhost:${port}/look.html?${qs}`); await p.waitForFunction(() => window.ready, null, { timeout: 600000 });
    await p.screenshot({ path: out }); console.log('saved', out); }
  await b.close();
})();
