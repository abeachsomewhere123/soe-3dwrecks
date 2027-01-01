const { chromium } = require(require('child_process').execSync('npm root -g').toString().trim() + '/playwright');
const fs = require('fs');
(async () => {
  const b = await chromium.launch({ args: ['--use-gl=swiftshader', '--enable-webgl', '--ignore-gpu-blocklist'] });
  for (const [name, file] of [['before', '../Batman-divers.glb'], ['after', 'Batman-fixed.glb']]) {
    const ctx = await b.newContext({ viewport: { width: 900, height: 900 } });
    await ctx.route('https://cdn.jsdelivr.net/**', async (rt) => { const res = await rt.fetch(); rt.fulfill({ response: res, headers: { ...res.headers(), 'access-control-allow-origin': '*' } }); });
    await ctx.route('https://t.test/**', (rt) => { const u = new URL(rt.request().url()).pathname;
      rt.fulfill(u === '/model.glb' ? { status: 200, contentType: 'model/gltf-binary', body: fs.readFileSync(file) } : { status: 200, contentType: 'text/html', body: fs.readFileSync('crack.html') }); });
    const p = await ctx.newPage(); await p.goto('https://t.test/'); await p.waitForFunction('window.ready===true', null, { timeout: 600000 });
    let tot = 0;
    for (const [k, v] of [[[2, 3, 12], [2, -1, 10]], [[0, 2.5, 25], [1, -1, 22]], [[1, 3, 38], [1, -1, 33]]].entries()) {
      const s = await p.evaluate(([a, c]) => window.shot(a, c), v); tot += s.magenta;
      fs.writeFileSync(`${name}${k}.png`, Buffer.from(s.img.split(',')[1], 'base64'));
    }
    console.log(name, 'magenta crack pixels over 3 close-ups:', tot); await ctx.close();
  }
  await b.close();
})();
