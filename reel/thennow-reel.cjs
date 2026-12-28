// Then and now reel: drives the /then-now/ page frame by frame in headless
// Chromium (portrait 1080 x 1920 at DSF=2; 810 x 1440 at the default 1.5,
// scaled up when encoding) and saves PNG frames.
//
//   WRECK=euro|wareatea S=<dir holding extras/raw/<File>.glb> BASE=http://localhost:8765 \
//     node reel/thennow-reel.cjs stills OUTDIR 25 0.5 4 10 19   # check stills
//   START=0 END=250 ... node reel/thennow-reel.cjs frames OUTDIR 25   # two at once
//   ffmpeg -framerate 25 -i OUTDIR/f%04d.png -f lavfi -i anullsrc=channel_layout=stereo:sample_rate=48000 \
//     -vf "scale=1080:1920:flags=lanczos,format=yuv420p" -c:v libx264 -preset slow -crf 17 \
//     -c:a aac -b:a 128k -shortest -movflags +faststart reel.mp4
//   COVER=1 COVER_SPLIT=0.58 DSF=2 ... stills OUTDIR 25 4.6        # cover image
//
// Serve site/ locally (python3 -m http.server 8765 in site/). The page's
// animation clock is taken over once the model is in, so each frame is drawn
// exactly once with time advancing 1/FPS: fast and steady. Edit plan() for
// the divider and camera moves, and the overlay HTML for the titles.
const { chromium } = require('playwright');
const fs = require('fs');
const S = process.env.S, BASE = process.env.BASE || 'http://localhost:8765';
const [mode, out, fpsArg, ...timesArg] = process.argv.slice(2);
const ease = (t) => t * t * (3 - 2 * t);
const seg = (t, a, b) => Math.min(1, Math.max(0, (t - a) / (b - a)));
const fade = (t, a, b, f = 0.6) => (t < a || t > b ? 0 : Math.min(1, (t - a) / f, (b - t) / f));
// Each reel: the model, its timing, the title and end card, captions in
// between, and the plan. The plan gives, as functions of time (s), the
// divider position (fraction showing THEN), camera azimuth (deg from the
// starboard beam, + towards the bow), elevation (deg), distance (m) and the
// point looked at, in the reconstruction's ship frame (x forward, y up).
const REELS = {
  euro: {
    key: 'euro', file: 'Euro.glb', duration: 20,
    title: '<div class="reel-kicker">THEN &amp; NOW</div><div class="reel-name">EURO</div><div class="reel-sub">Steam tug · built 1897 · scuttled 1948</div>',
    titleOpacity: (t) => (t < 0.4 ? t / 0.4 : t < 5.5 ? 1 : t < 6.3 ? 1 - (t - 5.5) / 0.8 : 0),
    endOpacity: (t) => (t < 16.8 ? 0 : t < 17.6 ? (t - 16.8) / 0.8 : 1),
    captions: [],
    plan: planEuro,
  },
  wareatea: {
    key: 'wareatea', file: 'Wareatea.glb', duration: 45,
    title: '<div class="reel-kicker">THEN &amp; NOW</div><div class="reel-name">WAREATEA</div><div class="reel-sub">Coastal steamer · built 1883 · scuttled 1945</div><div class="reel-sub2">Believed to be the Wareatea · Ships\' Graveyard, Bass Strait</div>',
    titleOpacity: (t) => (t < 0.5 ? t / 0.5 : t < 6.2 ? 1 : t < 7.0 ? 1 - (t - 6.2) / 0.8 : 0),
    endOpacity: (t) => (t < 40.2 ? 0 : t < 41.0 ? (t - 40.2) / 0.8 : 1),
    captions: [
      { a: 9.6, b: 16.6, html: '<b>THEN</b>In Holyman service on Bass Strait:<br>Melbourne to Burnie, Launceston<br>and Ulverstone' },
      { a: 17.6, b: 23.4, html: '<b>NOW</b>47 m down in the Ships\' Graveyard,<br>mapped in 3D by our divers' },
      { a: 24.4, b: 31.6, html: '<b>REBUILT FROM HER PLANS</b>Hull and machinery from her 1882 builder\'s plans,<br>upperworks from photographs of her' },
      { a: 32.4, b: 39.2, html: '<b>MAPPED AGAINST THE SCAN</b>Her boiler lies within 0.6 m of where the plans put it' },
    ],
    plan: (t) => {
      let split;
      if (t < 6.5) split = 0;
      else if (t < 9.5) split = ease(seg(t, 6.5, 9.5));
      else if (t < 16.6) split = 1;
      else if (t < 18.4) split = 1 - ease(seg(t, 16.6, 18.4));
      else if (t < 23.6) split = 0;
      else if (t < 25.4) split = 0.5 * ease(seg(t, 23.6, 25.4));
      else if (t < 36.0) split = 0.5 + 0.2 * Math.sin((t - 25.4) / 10.6 * Math.PI * 2);
      else if (t < 37.6) split = 0.5 + 0.5 * ease(seg(t, 36.0, 37.6));
      else if (t < 39.4) split = 1 - ease(seg(t, 37.6, 39.4));
      else split = 0.5 * ease(seg(t, 39.4, 40.8));
      // From the starboard bow, past the beam to the starboard quarter, then
      // in on the boiler (under the funnel, x 1.7) for the plans beat.
      const u = seg(t, 0, 45);
      const az = 55 - 105 * ease(u);
      const near = ease(seg(t, 31, 34)) * (1 - ease(seg(t, 38, 41)));
      const el = 42 - 12 * Math.sin(u * Math.PI) - 4 * near;
      const dist = 62 - 16 * Math.sin(u * Math.PI) - 12 * near;
      const look = [3 - 1.3 * near, 3 - 0.5 * near, 0];
      if (process.env.COVER_SPLIT) split = Number(process.env.COVER_SPLIT);
      return { split, az, el, dist, look };
    },
  },
  batman: {
    key: 'batman', file: 'Batman.glb', duration: 60,
    title: '<div class="reel-kicker">THEN &amp; NOW</div><div class="reel-name">BATMAN</div><div class="reel-sub">Armed hopper barge · built 1883 · scuttled 1935</div><div class="reel-sub2">Victorian colonial navy · Ships\' Graveyard, Bass Strait</div>',
    titleOpacity: (t) => (t < 0.5 ? t / 0.5 : t < 6.2 ? 1 : t < 7.0 ? 1 - (t - 6.2) / 0.8 : 0),
    endOpacity: (t) => (t < 55.4 ? 0 : t < 56.2 ? (t - 55.4) / 0.8 : 1),
    captions: [
      { a: 9.8, b: 16.6, html: '<b>THEN</b>A hopper barge from Renfrew, Scotland, 1883,<br>armed with a heavy gun on her bow<br>to defend Port Phillip' },
      { a: 19.2, b: 25.8, html: '<b>NOW</b>45 m down in the Ships\' Graveyard,<br>mapped in 3D by our divers' },
      { a: 28.2, b: 35.6, html: '<b>REBUILT FROM PHOTOGRAPHS</b>No plans of her are known. Sized from her register,<br>shaped from photographs of her<br>and her identical sister, Fawkner' },
      { a: 37.2, b: 45.2, html: '<b>THE GUN</b>From 1886 a 6-inch breech-loader<br>on a Vavasseur mounting.<br>The ring that carried it is still there' },
      { a: 46.8, b: 53.0, html: '<b>SCUTTLED, MAY 1935</b>The day after her sister Fawkner,<br>&ldquo;almost on top of her sister&rdquo;<br>(The Argus)' },
    ],
    plan: (t) => {
      let split;
      if (t < 6.5) split = 0;
      else if (t < 9.5) split = ease(seg(t, 6.5, 9.5));
      else if (t < 16.8) split = 1;
      else if (t < 18.6) split = 1 - ease(seg(t, 16.8, 18.6));
      else if (t < 26.0) split = 0;
      else if (t < 27.8) split = 0.5 * ease(seg(t, 26.0, 27.8));
      else if (t < 36.4) split = 0.5 + 0.2 * Math.sin((t - 27.8) / 8.6 * Math.PI * 2);
      // Across the gun: all THEN, then wipe slowly to show the ring today.
      else if (t < 38.4) split = 0.5 + 0.35 * ease(seg(t, 36.4, 38.4));
      else if (t < 44.6) split = 0.85 - 0.65 * ease(seg(t, 39.6, 44.6));
      else if (t < 46.4) split = 0.2 + 0.3 * ease(seg(t, 44.6, 46.4));
      else if (t < 51.6) split = 0.5;
      else if (t < 53.0) split = 0.5 + 0.5 * ease(seg(t, 51.6, 53.0));
      else if (t < 54.6) split = 1 - ease(seg(t, 53.0, 54.6));
      else split = 0.5 * ease(seg(t, 54.6, 56.0));
      // From high off the quarter, past the machinery aft, along the side
      // and in on the gun on the forecastle (x 21.8), then out over the bow.
      const k = cam(t, [
        [0, -62, 40, 66, 1, 2, 0],
        [9, -50, 33, 60, 1, 2, 0],
        [18, -36, 29, 56, 1, 2, 0],
        [26, -48, 27, 50, -3, 2.5, 0],
        [34, -8, 24, 44, 4, 3, 0],
        [40, 40, 34, 21, 20.5, 4.5, 0],
        [45.5, 60, 36, 22, 20.5, 4.5, 0],
        [51, 46, 32, 48, 6, 2.5, 0],
        [60, 30, 38, 62, 3, 2, 0],
      ]);
      if (process.env.COVER_SPLIT) split = Number(process.env.COVER_SPLIT);
      return { split, az: k[0], el: k[1], dist: k[2], look: [k[3], k[4], k[5]] };
    },
  },
};
// Camera keys [t, az, el, dist, lookX, lookY, lookZ], joined by a
// Catmull-Rom spline so the camera never stops dead between keys.
function cam(t, keys) {
  let i = 0;
  while (i < keys.length - 2 && t > keys[i + 1][0]) i++;
  const p0 = keys[Math.max(0, i - 1)], p1 = keys[i], p2 = keys[i + 1], p3 = keys[Math.min(keys.length - 1, i + 2)];
  const u = Math.min(1, Math.max(0, (t - p1[0]) / (p2[0] - p1[0])));
  const out = [];
  for (let j = 1; j < p1.length; j++) {
    const a = p0[j], b = p1[j], c = p2[j], d = p3[j];
    out.push(0.5 * (2 * b + (-a + c) * u + (2 * a - 5 * b + 4 * c - d) * u * u + (-a + 3 * b - 3 * c + d) * u * u * u));
  }
  return out;
}
const R = REELS[process.env.WRECK || 'euro'];
const FPS = Number(fpsArg || 25), DURATION = R.duration;
fs.mkdirSync(out, { recursive: true });
function planEuro(t) {
    let split;
    if (t < 2.5) split = 0;
    else if (t < 5.2) split = ease(seg(t, 2.5, 5.2));
    else if (t < 7.0) split = 1 - 0.5 * ease(seg(t, 5.2, 7.0));
    else if (t < 15) split = 0.5 + 0.17 * Math.sin((t - 7) / 8 * Math.PI * 2);
    else if (t < 16.6) split = 0.5 + 0.5 * ease(seg(t, 15, 16.6));
    else if (t < 18.2) split = 1 - ease(seg(t, 16.6, 18.2));
    else split = 0.5 * ease(seg(t, 18.2, 19.3));
    const az = 52 - 100 * ease(seg(t, 0, 20));         // from the starboard bow round to the starboard quarter
    const el = 40 - 4 * Math.sin(seg(t, 0, 20) * Math.PI);
    const dist = 34 - 6 * Math.sin(seg(t, 0, 20) * Math.PI);
    if (process.env.COVER_SPLIT) split = Number(process.env.COVER_SPLIT);
    return { split, az, el, dist, look: [3, 2.5, 0] };
}
const titleOpacity = (t) => (process.env.COVER ? 1 : R.titleOpacity(t));
const endOpacity = (t) => (process.env.COVER ? 0 : R.endOpacity(t));
const caption = (t) => { if (process.env.COVER) return [0, '']; for (const c of R.captions) { const o = fade(t, c.a, c.b); if (o > 0) return [o, c.html]; } return [0, '']; };

(async () => {
  const browser = await chromium.launch({ proxy: process.env.HTTPS_PROXY ? { server: process.env.HTTPS_PROXY, bypass: 'localhost' } : undefined, args: ['--use-gl=swiftshader', '--enable-webgl', '--ignore-gpu-blocklist'] });
  const page = await browser.newPage({ viewport: { width: 540, height: 960 }, deviceScaleFactor: Number(process.env.DSF || 1.5) });
  page.setDefaultTimeout(900000);
  // Manual clock: once the model is in, the page only draws when the reel
  // asks for a frame, and time advances exactly one frame each time.
  await page.addInitScript(() => {
    const native = window.requestAnimationFrame.bind(window);
    window.__manual = false; window.__queue = []; window.__now = 0;
    window.requestAnimationFrame = (cb) => {
      if (!window.__manual) return native((t) => { window.__now = t; cb(t); });
      window.__queue.push(cb); return window.__queue.length;
    };
    window.__tick = (ms) => { window.__now += ms; const q = window.__queue; window.__queue = []; for (const cb of q) cb(window.__now); };
  });
  page.on('pageerror', e => console.log('pageerror', e.message));
  await page.route(`**/f/v/**/${R.file}`, r => r.fulfill({ path: `${S}/extras/raw/${R.file}`, contentType: 'model/gltf-binary' }));
  await page.goto(`${BASE}/then-now/?model=${R.key}`);
  await page.waitForFunction(() => window.wreckExtras?.state?.ghost, null, { timeout: 300000 });
  await page.waitForTimeout(4000);
  // Reel overlay: hide the page's chrome, keep the THEN / NOW tags and the
  // slider; add a title and an end card.
  await page.addStyleTag({ content: `
    .tn-head, .tn-spin, .tn-note, .tn-hint, .tn-info, .tn-about, .soe-back, .loading-indicator { display: none !important; }
    .tn-label { bottom: 300px !important; font-size: 0.95rem !important; }
    .tn-label small { font-size: 0.72rem !important; }
    .reel-title, .reel-end { position: fixed; left: 0; right: 0; z-index: 20; text-align: center; color: #fff; pointer-events: none;
      font-family: -apple-system, 'Segoe UI', Roboto, sans-serif; text-shadow: 0 2px 10px rgba(0,0,0,0.65); }
    .reel-title { top: 150px; }
    .reel-title img, .reel-end img { width: 64px; filter: invert(1); opacity: 0.95; }
    .reel-kicker { margin-top: 10px; font-size: 0.85rem; font-weight: 700; letter-spacing: 0.32em; color: #ffd36b; }
    .reel-name { margin: 2px 0 0; font-size: 3.1rem; font-weight: 800; letter-spacing: 0.06em; line-height: 1.05; }
    .reel-sub { margin-top: 8px; font-size: 1rem; font-weight: 500; color: #e3eef4; }
    .reel-end { top: 150px; }
    .reel-end .reel-name { font-size: 1.7rem; letter-spacing: 0.02em; }
    .reel-sub2 { margin-top: 6px; font-size: 0.8rem; font-weight: 500; color: #b9d3e0; }
    .reel-cap { position: fixed; left: 28px; right: 28px; top: 150px; z-index: 20; text-align: center; color: #e3eef4; pointer-events: none;
      font-family: -apple-system, 'Segoe UI', Roboto, sans-serif; font-size: 1.02rem; font-weight: 500; line-height: 1.35; text-shadow: 0 2px 10px rgba(0,0,0,0.7); }
    .reel-cap b { display: block; margin-bottom: 6px; font-size: 0.85rem; font-weight: 700; letter-spacing: 0.28em; color: #ffd36b; }
    .reel-url { display: inline-block; margin-top: 12px; padding: 7px 14px; border-radius: 999px; background: rgba(2,22,36,0.7);
      font-size: 0.82rem; font-weight: 600; letter-spacing: 0.02em; }
  ` });
  await page.evaluate((titleHtml) => {
    const title = document.createElement('div');
    title.className = 'reel-title';
    title.innerHTML = '<img src="/assets/soe-logo.webp" alt="">' + titleHtml;
    const cap = document.createElement('div');
    cap.className = 'reel-cap';
    cap.style.opacity = 0;
    const end = document.createElement('div');
    end.className = 'reel-end';
    end.style.opacity = 0;
    end.innerHTML = '<img src="/assets/soe-logo.webp" alt=""><div class="reel-name">Slide between then and now</div><div class="reel-url">3dwrecks.southernoceanexploration.com</div>';
    document.body.append(title, end, cap);
    const ctl = window.wreckExtras.viewer.belowViewer.cameraManager.getControls();
    ctl.autoRotate = false;
    window.__manual = true;
  }, R.title);
  await page.waitForTimeout(3000);   // let the last native frame hand over to the manual clock

  const setFrame = async (t) => {
    const p = R.plan(t);
    // Move the divider by dragging its grip, as a visitor would.
    const [gx, gy] = await page.evaluate(() => { const r = document.querySelector('.tn-grip').getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; });
    // At either edge the grip is half off screen: take hold of its visible half.
    await page.mouse.move(Math.min(536, Math.max(4, gx)), gy); await page.mouse.down();
    await page.mouse.move(Math.max(0.5, Math.min(539.5, p.split * 540)), gy); await page.mouse.up();
    await page.evaluate(([p, to, eo, [co, ch]]) => {
      document.querySelector('.reel-title').style.opacity = to;
      document.querySelector('.reel-end').style.opacity = eo;
      const cap = document.querySelector('.reel-cap');
      cap.style.opacity = co;
      if (cap.dataset.html !== ch) { cap.innerHTML = ch; cap.dataset.html = ch; }
      // The ship is the child placed by its own matrix (the others, if any, follow the scan).
      const w = window.wreckExtras, kids = w.state.ghost.group.children, ship = kids.find((c) => !c.matrixAutoUpdate) || kids[0];
      ship.updateWorldMatrix(true, false);
      const m = ship.matrixWorld, V = ship.position.constructor;
      const f = new V().setFromMatrixColumn(m, 0); f.y = 0; f.normalize();
      const up = new V(0, 1, 0), s = new V().crossVectors(f, up).normalize();
      const T = new V(...p.look).applyMatrix4(m);
      const az = p.az * Math.PI / 180, el = p.el * Math.PI / 180;
      const dir = s.clone().multiplyScalar(Math.cos(az)).addScaledVector(f, Math.sin(az));
      const cam = w.viewer.belowViewer.cameraManager.camera, ctl = w.viewer.belowViewer.cameraManager.getControls();
      ctl.target.copy(T);
      cam.position.copy(T).addScaledVector(dir, Math.cos(el) * p.dist).addScaledVector(up, Math.sin(el) * p.dist);
      ctl.update();
    }, [p, titleOpacity(t), endOpacity(t), caption(t)]);
    // Let the viewer draw two frames with the new state.
    await page.evaluate((ms) => window.__tick(ms), 1000 / FPS);
  };

  if (mode === 'stills') {
    for (const t of timesArg.map(Number)) {
      await setFrame(t);
      await page.screenshot({ path: `${out}/still-${t.toFixed(1).padStart(5, '0')}.png`, timeout: 240000 });
      console.log('still', t);
    }
  } else {
    const total = Math.round(DURATION * FPS);
    const start = Number(process.env.START || 0), end = Math.min(total, Number(process.env.END || total));
    for (let i = start; i < end; i++) {
      const file = `${out}/f${String(i).padStart(4, '0')}.png`;
      if (fs.existsSync(file)) continue;
      await setFrame(i / FPS);
      await page.screenshot({ path: file, timeout: 240000 });
      if (i % 25 === 0) console.log('frame', i, 'of', total, new Date().toISOString());
    }
  }
  await browser.close();
})();
