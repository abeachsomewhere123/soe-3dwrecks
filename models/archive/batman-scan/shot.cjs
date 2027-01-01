const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch({ args: ['--use-gl=swiftshader', '--enable-webgl', '--ignore-gpu-blocklist'] });
  const p = await b.newPage({ viewport: { width: 1280, height: 800 } });
  const errs = [];
  p.on('pageerror', e => errs.push('PAGEERROR ' + e.message));
  p.on('console', m => { if (m.type() === 'error') errs.push(m.text().slice(0, 200)); });
  await p.goto('https://dev.soe-3dwrecks.pages.dev/view/?model=batman&n=' + Date.now());
  await p.waitForTimeout(60000);
  const out = process.argv[2];
  await p.screenshot({ path: out + '/view-1.png' });
  // a lower view from the side and one from above
  const set = async (cam, tgt, name) => {
    await p.evaluate(([c, t]) => { const bv = window.wreckExtras?.viewer?.belowViewer || window.viewer?.belowViewer; const cm = bv.cameraManager; cm.getControls().target.set(...t); cm.camera.position.set(...c); cm.getControls().update(); }, [cam, tgt]);
    await p.waitForTimeout(3000); await p.screenshot({ path: out + '/' + name + '.png' });
  };
  try {
    await set([0, 60, 0.01], [0, 0, 0], 'view-top');
    await set([30, 6, -14], [6, 1, 0], 'view-bow');
    await set([-30, 6, 14], [-12, 1, 0], 'view-stern');
  } catch (e) { errs.push('camera ' + e.message); }
  console.log(JSON.stringify(errs.slice(0, 8)));
  await b.close();
})();
