# Then models

Tools that turn a reconstruction built in the browser (`site/assets/wreck-extras.js`)
into a finished GLB: weathered, with detailed fittings, and with soft sky
and sun light baked into its textures so it sits with the scan. The page
loads it from `ghost.model` in the wreck's data file and falls back to the
built ship if it fails.

Needs Node with Playwright, `pip install bpy` (Blender as a Python module),
and three's `examples/jsm` unpacked at `then-models/npm/package/`
(`npm pack three@0.179.1 && tar xf three-0.179.1.tgz -C npm`).

1. Serve the site: `cd site && python3 -m http.server 8099`
2. Export the built ship in its own frame:
   `KEY=batman node export.cjs batman-ghost.glb`
3. Weather, swap in the detailed gun (`gun.py`) and bake:
   `python3 bake3.py batman-ghost.glb batman-baked.glb 4096 48 3 2048`
   (atlas size, samples, atlases, gun atlas size; about an hour at these
   settings on 4 CPU cores; use `1024 8` for a quick look).
4. Brighten the atlases: `python3 expose.py batman-baked.glb batman-g.glb 2.2`
5. Compress:
   `npx @gltf-transform/cli etc1s batman-g.glb t.glb --quality 230 && npx @gltf-transform/cli meshopt t.glb batman-then.glb`
6. Copy to `site/assets/wrecks/models/` and update the `?v=` in the data file.

`compare.cjs` screenshots the built and baked versions side by side from
views in a JSON file. `python3 gun.py out.png` renders the gun on its own.
