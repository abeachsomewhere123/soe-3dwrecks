const { chromium } = require(require('child_process').execSync('npm root -g').toString().trim() + '/playwright');
(async () => {
  const b = await chromium.launch({ proxy: process.env.HTTPS_PROXY ? { server: process.env.HTTPS_PROXY } : undefined, args: ['--use-gl=swiftshader', '--enable-webgl', '--ignore-gpu-blocklist'] });
  const p = await b.newPage(); const errs = []; const glbs = [];
  p.on('pageerror', e => errs.push(e.message)); p.on('request', r => { if (r.url().includes('.glb')) glbs.push(r.url()); });
  await p.goto('https://3dwrecks.southernoceanexploration.com/view/?model=batman', { timeout: 120000 });
  await p.waitForTimeout(40000);
  console.log(JSON.stringify({ glbs, errs: errs.slice(0, 3) }));
  await b.close();
})();
