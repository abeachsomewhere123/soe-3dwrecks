const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch();
  const p = await b.newPage({ viewport: { width: 1280, height: 900 } });
  const errs = []; p.on('pageerror', e => errs.push(e.message));
  for (let i = 0; i < 12; i++) {
    await p.goto('https://dev.soe-3dwrecks.pages.dev/?n=' + Date.now(), { waitUntil: 'networkidle' });
    const ok = await p.evaluate(() => [...document.querySelectorAll('img')].some(im => im.src.includes('/thumbnails/Batman.jpg') && im.naturalWidth > 0));
    if (ok) break; await p.waitForTimeout(10000);
  }
  const cards = await p.evaluate(() => [...document.querySelectorAll('a')].filter(a => a.href.includes('model=')).map(a => a.textContent.trim().slice(0, 40) + ' -> ' + a.getAttribute('href')).slice(0, 12));
  await p.screenshot({ path: process.argv[2], fullPage: false });
  console.log(JSON.stringify(cards, null, 1), errs);
  await b.close();
})();
