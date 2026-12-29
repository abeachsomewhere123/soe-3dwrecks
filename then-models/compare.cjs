// Same views, current reconstruction vs the baked GLB, against the scan.
//   node compare.cjs baked.glb views.json outdir
const { chromium } = require(require('child_process').execSync('npm root -g').toString().trim() + '/playwright');
const fs = require('fs');
const [glb, viewsFile, out] = process.argv.slice(2);
const views = JSON.parse(fs.readFileSync(viewsFile));
fs.mkdirSync(out, { recursive: true });
(async () => {
  const b = await chromium.launch({ args: ['--use-gl=swiftshader', '--enable-webgl', '--ignore-gpu-blocklist'] });
  const p = await b.newPage({ viewport: { width: 1280, height: 800 } });
  p.on('pageerror', e => console.log('pageerror', e.message));
  const pk = __dirname + '/npm/package/examples/jsm/';
  await p.route('**/x/loaders/GLTFLoader.js', r => r.fulfill({ path: pk + 'loaders/GLTFLoader.js', contentType: 'text/javascript' }));
  await p.route('**/x/utils/BufferGeometryUtils.js', r => r.fulfill({ path: pk + 'utils/BufferGeometryUtils.js', contentType: 'text/javascript' }));
  await p.route('**/x/baked.glb', r => r.fulfill({ path: glb, contentType: 'model/gltf-binary' }));
  await p.addInitScript(() => { window.__hideUi = true; });
  await p.goto(`http://localhost:8099/then-now/?model=${process.env.KEY || 'batman'}${process.env.BASIC ? '&basic=1' : ''}`);
  await p.waitForFunction(() => window.wreckExtras?.state?.ghost, null, { timeout: 300000 });
  await p.waitForTimeout(3000);
  await p.click('.tn-spin');
  await p.addStyleTag({ content: '.tn-head,.tn-note,.tn-spin,.soe-back,.tn-info,.tn-hint{display:none!important}' });
  const info = await p.evaluate(async () => {
    const { GLTFLoader } = await import('/x/loaders/GLTFLoader.js');
    window.__MeshBasic = (await import('three')).MeshBasicMaterial;
    const w = window.wreckExtras, kids = w.state.ghost.group.children;
    const ship = kids.find((c) => !c.matrixAutoUpdate) || kids[0];
    const gltf = await new GLTFLoader().loadAsync('/x/baked.glb');
    const baked = gltf.scene; baked.visible = false; baked.name = 'baked';
    // Match the scan's material: find a scan mesh outside the ghost.
    let scanMat = null;
    (() => { let r = ship; while (r.parent) r = r.parent; return r; })().traverse((o) => { if (!scanMat && o.isMesh && !w.state.ghost.group.getObjectById(o.id) && o.material?.map) scanMat = o.material; });
    window.__scanLike = true; window.__basic = new URLSearchParams(location.search).get('basic') === '1';
    const aoI = Number(new URLSearchParams(location.hash.slice(1)).get('ao') || 1);
    const ghostEnv = (() => { let e = null; ship.traverse((o) => { if (!e && o.material?.envMap) e = o.material; }); return e; })();
    baked.traverse((o) => { if (o.isMesh) { const m = o.material; m.side = 2; m.aoMapIntensity = aoI;
        // Baked shading darkens all light, not only ambient (three.js default).
        m.onBeforeCompile = (sh) => { sh.fragmentShader = sh.fragmentShader.replace('#include <aomap_fragment>', '#include <aomap_fragment>\n#ifdef USE_AOMAP\nreflectedLight.directDiffuse *= ambientOcclusion;\nreflectedLight.directSpecular *= ambientOcclusion;\n#endif'); };
        m.needsUpdate = true; if (window.__scanLike && m.map && !m.aoMap) { m.envMap = scanMat?.envMap || null; m.envMapIntensity = scanMat?.envMapIntensity ?? 1; m.roughness = scanMat?.roughness ?? 1; } else if (ghostEnv && !m.envMap) { m.envMap = ghostEnv.envMap; m.envMapIntensity = ghostEnv.envMapIntensity; } } });
    const lights = []; (() => { let r = ship; while (r.parent) r = r.parent; return r; })().traverse((o) => { if (o.isLight) lights.push(o.type + ' ' + o.intensity.toFixed(2)); });
    window.__lights = lights;
    if (window.__basic) baked.traverse((o) => { if (o.isMesh && o.material.name.startsWith('baked')) { const B = Object.getPrototypeOf(o.material).constructor; const basic = new (window.__MeshBasic)({ map: o.material.map, side: 2 }); o.material = basic; } });
    ship.add(baked);
    window.__ship = ship; window.__baked = baked;
    return { lights: window.__lights, scan: scanMat ? { env: !!scanMat.envMap, envI: scanMat.envMapIntensity, type: scanMat.type, rough: scanMat.roughness, metal: scanMat.metalness } : null };
  });
  console.log(JSON.stringify(info));
  const setMode = (mode) => p.evaluate((mode) => {
    const ship = window.__ship;
    for (const c of ship.children) if (c !== window.__baked) c.visible = mode === 'current';
    window.__baked.visible = mode === 'baked';
  }, mode);
  for (const v of views) {
    await p.evaluate((v) => {
      const below = window.wreckExtras.viewer.belowViewer, cam = below.cameraManager.camera, c = below.cameraManager.getControls();
      c.autoRotate = false; cam.position.set(...v.pos); c.target.set(...v.target); cam.fov = v.fov || 45; cam.updateProjectionMatrix(); c.update();
    }, v);
    for (const mode of ['current', 'baked']) {
      await setMode(mode);
      for (const split of v.split ? ['then', 'split'] : ['then']) {
        await p.focus('.tn-grip');
        await p.keyboard.press(split === 'then' ? 'End' : 'Home');
        if (split === 'split') for (let i = 0; i < 25; i++) await p.keyboard.press('ArrowRight');
        await p.waitForTimeout(1800);
        await p.screenshot({ path: `${out}/${v.name}-${mode}-${split}.png` });
      }
    }
  }
  await b.close();
})();
