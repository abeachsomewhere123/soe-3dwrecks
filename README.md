# soe-3dwrecks

3D shipwreck viewer for https://3dwrecks.southernoceanexploration.com, built on [BelowJS](https://github.com/abeachsomewhere123/belowjs).

| Page | What it is |
| --- | --- |
| [`/`](https://3dwrecks.southernoceanexploration.com/) | Front page: a card per wreck with View in browser, VR headset and AR buttons |
| [`/view/`](https://3dwrecks.southernoceanexploration.com/view/) | The browser/VR viewer. `?model=euro` picks a wreck, `&mode=vr` shows the Enter VR prompt. Old `/?model=` links redirect here |
| [`/ar/`](https://3dwrecks.southernoceanexploration.com/ar/) | AR viewer for the same bucket models. Starts in front of you at 5%; point a controller at a table and pull the trigger to put the wreck on it, sized to fit, then use the thumbstick to turn (left/right) and resize (up/down). Tables come from the headset's room setup (Space Setup on a Quest); without it, the trigger uses any flat surface. `&mode=ar` shows the Start AR prompt. Needs a WebXR AR device (Quest 3, Android Chrome) |

| Folder | What it is | Deploys to |
| --- | --- | --- |
| `site/` | The front page, viewers and tools | Cloudflare Pages project `soe-3dwrecks`, automatically on every push to `main`. (It used to build only when `site/` changed, but Cloudflare left those builds stuck at "queued", so the filter is off.) Pushes to `dev` go to https://dev.soe-3dwrecks.pages.dev, which https://test.southernoceanexploration.com/3d-wrecks shows |
| `worker/` | `shipwreck-models` Cloudflare Worker: lists and serves the `.glb` files in the `soeglb` R2 bucket | Cloudflare, with `npx wrangler deploy` from `worker/` |

## Underwater look

`site/assets/underwater.js` adds blue water that fades with distance, a sandy seabed out to the horizon to the browser/VR viewer, plus drifting marine snow in VR. It finds the seabed height from the edge of each scan, so new models need no settings. Colours, haze and snow are constants at the top of the file. Where the edge of a scan is all sand but the sand inside dips lower (scour round the wreck, as on the Wareatea), the seabed is cut to the scan's outline and a second, lower seabed fills the cut just under the scanned sand, so the scan's own sand isn't buried. Where the wreck runs to the edge of the scan (the Euro), there is one seabed at the edge's height. Add `&water=off` to a `/view/` link to see the bare scan.

## Seabed passthrough (off)

The BelowJS build in `site/vendor/belowjs/` can show the real room when you stand on the sand in VR on a passthrough headset (`vr: { passthroughOnSeabed: true, passthroughEyeHeight: 3 }` in the viewer config). It is switched off on `/view/` and `/then-now/`: VR stays underwater throughout. Add that line back to `viewerConfig` to turn it on again.

## Easter egg: the surface (VR)

In VR on `/view/` and `/then-now/`, swim all the way up and you break the surface: open water, sky and a dive boat on its shot line above the wreck. It comes from BelowJS's `vr.surfaceDepth` (in the build in `site/vendor/belowjs/`); `wreck-extras.js` passes each wreck's `seabedDepth` from its data file with `setSurfaceDepth()`, so wrecks without a data file have no surface. From below, the surface shows as a bright ceiling with Snell's window once you're within the visibility. Not in AR.

## Caching of site scripts

Cloudflare tells browsers to keep files under `/assets/` for 4 hours. Pages load `wreck-extras.js` (and `wreck-extras.css`) with `?v=` and the first 8 characters of the file's SHA-256, so a changed file is fetched at once. After editing either file, update the `?v=` in `then-now/`, `view/` and `ar/`: `sha256sum site/assets/wreck-extras.js | cut -c1-8`. The wreck data files (`assets/wrecks/*.json`) are fetched with `cache: 'no-cache'`, so they always revalidate.

## Then and now page (test site)

`/then-now/?model=euro` is a cut-down, browser-only page: the wreck fills the screen with a slider down it, the reconstruction to the left and the scan to the right, rendered from one camera so the halves line up. Drag the handle (or use the arrow keys on it) to compare; drag anywhere else to spin the wreck, which turns slowly on its own until touched. It only offers wrecks with a reconstruction in `site/assets/wrecks/`, and uses `addWreckExtras(viewer, { ui: false, dimWreck: false, inside: false })`. The scanned sand shows on both sides.

On a VR headset the page shows an Enter VR button (top right). A split can't work in stereo, so in VR it behaves like the main viewer: you start beside the wreck as it is now, a hint says to click a thumbstick, and each click fades the reconstruction in (dimming the scan) or back out. The depth gauge and the wrist Exit VR button work as on `/view/`, and standing on the sand shows the room on passthrough headsets. Leaving VR puts the slider view back as it was.

## Self-hosted libraries (test site)

On `dev` nothing loads from a CDN: three.js, BelowJS, the KTX2 transcoder and Draco decoder, the Quest controller models and the animate tool's MP4 writer are all served from `site/vendor/`, with versioned folders cached for a year. Every page passes `assetBasePath: '/vendor/below-assets/'` to BelowJS. `site/vendor/README.md` lists versions, sources and licences, and how to update them.

## Pinch lab (dev site only)

`/lab/pinch/` is for trying look-and-pinch controls on Apple Vision Pro, which has no controllers. Pinch and hold, then move that hand, to swim; pinch with both hands and turn them to turn; pinch twice quickly to fade between then and now. A board in VR lists each thing to try and ticks it off. The page has sliders for top speed, reach and turning, and after a session it writes a report (frame rate, inputs the headset sent, what worked) to copy. Nothing is sent anywhere.

On a Quest without controllers it tests bare-hand movement instead: pinch, and you swim the way that hand points. The Measuring switch (off by default) adds measuring to that: a quick pinch places a point, a held one swims, and holding on a point deletes it. It needs a wreck that can be measured, so not the Euro.

It uses its own BelowJS test build (`vr.pinchMovement`, from the `feature/vision-pro-experimental` branch of SOE-Belowjs); `/view/` and `/then-now/` stay on the release build, so pinches do nothing there yet. The front page links to it everywhere but the live site, where the page sends visitors to the front page. There is no AR on Vision Pro: Safari there doesn't offer WebXR AR.

## Wreck extras (test site only)

`site/assets/wreck-extras.js` adds three things to `/view/` for any model with a data file at `site/assets/wrecks/<model key>.json` (the key is the one in `?model=`):

- **Points of interest** (off for the Euro). The code still supports numbered markers with cards (a `pois` list in the data file), but `euro.json` has none.
- **Depth gauge.** In VR, a watch face on the left controller shows depth, maximum depth, dive time and ascent rate (red above 9 m/min). Depth is `seabedDepth` from the data file less your height above the sand. The browser shows depth only. It is not a dive computer and shows no decompression information.
- **Then and now.** A painted, textured model of the ship as built, drawn from the registered dimensions and placed on the scan. The browser has a slider; in VR, click either thumbstick to fade between the wreck and the model. Textures are drawn in the browser (plating, planking, timber, paint), so there are no image files. The colour scheme follows the photographs' tones where they show them (black hull with a white line, light funnel with a black top, dark deckhouses) and tugs of the period elsewhere; the Euro's actual colours are not in our sources. It is labelled indicative.

- **The wheelhouse.** The reconstruction's wheelhouse has an interior: a spoked wheel on its steering column, a binnacle with the compass, correcting spheres and Flinders bar, an engine room telegraph, a voice pipe to the engine room, a chart table, clock, barometer, oil lamp and a bell outside, with the master at the wheel. "Step into the wheelhouse" (in the panel) brings the reconstruction fully in and puts you on the bridge through the doorway. While you are inside, the scanned wreck is hidden; zoom or fly out (or use "Step back out") to leave. All of it is indicative, after tugs of the period.

The towing gear follows British-built steam tugs of the period: the towing hook (spring buffered, slip type) on a beam at the after end of the deckhouse, amidships just abaft the funnel, so the tug pivots about her middle under tow and resists being girded; a clear after deck with only the low engine room casing and skylight, under four towing bows that carry the rope clear; quarter bitts for mooring; and the steering quadrant on deck at the stern (where dive reports place it), worked by rods and chains from the wheelhouse. The boat and mainmast sit forward of the hook, out of the tow's sweep. Glass is see-through, so you can look into the wheelhouse and out of it.

**Exit VR / Exit AR** (`site/assets/vr-exit.js`, all models, on `/view/` and `/ar/`): a button on the back of the right wrist. Look at it for about two seconds and the session ends. The headset's own menu button still works too. (It used to end on a touch from the left controller as well; that went because people passing the headset around hold both controllers together.)

**Passing the headset around** (`site/assets/xr-handover.js`, `/view/`, `/ar/` and `/then-now/`): taking a Quest off pauses VR or AR and putting it back on carries on. The AR page sets BelowJS `hiddenSessionTimeoutMs` to 5 minutes and `endFailedResume: false` (BelowJS 1.9.1-soe.2), so AR is no longer ended 12 seconds after the headset comes off. If the headset ends the session anyway (it went to sleep, or someone quit from the Meta menu), the browser view shows a big **Back into VR** (or AR) button; in VR it puts you back where you were on the same wreck, for up to 15 minutes. Leaving with the wrist button starts the next dive at the wreck's start position. In AR the wreck is pinned to a WebXR anchor where it was put down (`site/assets/ar-table.js`), so it stays on the table when the headset is taken off and put back on, even if the headset moves its idea of where AR started. On the headset, a longer Settings, System, Power, Display off timeout keeps it from sleeping between people.

**On the AR page** (`/ar/`), the same file adds the reconstruction to the tabletop wreck: click a thumbstick to fade between the wreck and the reconstruction. The depth gauge and stepping inside are left out at that scale.

The Euro's layout follows three photographs confirmed as her on Clydeships (the Caledonian Maritime Research Trust's register): two by Allan C. Green in the State Library of Victoria and one from the Tug Talk forum. Measured along the hull (130 ft between the stern and the stem), they show an engine casing from about a third of the way along to just forward of midships, with a boat in chocks under two pairs of davits aft of the funnel; the funnel just abaft midships, over the boiler in the scan; a bridge house on the casing forward of it with lifebuoys and ladders down to the deck, and on it a small wheelhouse under a flat awning; a single mast through a small forward house, with cowl vents and a windlass on the foredeck and a wire from the masthead to the funnel; three towing bows over the after deck; a large rope pudding over the stem and along both bows; rope fenders on lanyards along the sides; and a white line along the hull at deck level. They can't give colours: the funnel shows light with a black top, the hull black. The earlier reconstruction used a State Library of Western Australia photograph we thought might show her; its layout (two masts, the wheelhouse well forward) doesn't match these, so it is not used. Paint colours are set in `ghost.colours`.

The data file holds the seabed depth, any marker positions (in the `.glb` file's own coordinates) with card text and sources, and the ghost: its keel point and forward, up and starboard directions (which carry the wreck's list; the Euro lies about 36 degrees to port), an optional `twist` that bends the ghost to follow changes in list and position along the hull (the Euro eases to about 30 degrees at the bow), the bow's length and fullness, the hull dimensions, and the indicative layout of the casing, wheelhouse, funnel, masts, boat and towing gear. Optional parts: `bridgeHouse` (a second tier on the casing, with `ladders`), `wheelhouse.awning`, `deckhouses` (with `portholes`), `windlass`, `name` (position of her name on the bows), vents `on` the `deck` or a `house` with a `size`, `boat.davits: "both"` and `boat.cover`, a sized bow pudding (`fenders.bow` with `radius`, `length`, `drop`, `stem`), and `colours.rubbing` / `colours.canvas`. `euro.json` is the worked example. For a cargo steamer (`wareatea.json`): `hull.raised` (raised decks such as a raised quarterdeck or forecastle: `from`, `to`, `height` above the main deck; they get a bulkhead and ladder at each break and pipe rails), `hatches` (`from`, `to`, `width`, `height`), `openBridge` (a platform across the ship on cross-braced trestles, with wheel and binnacle, standing on a deckhouse where one is under it), `hull.propRadius`, `name.text` for the name on the bows, `hull.portholes` (runs of ports in the shell plating), `anchors` (stowed in hawse pipes), `casing.boats` and deckhouse `boats` (any number, in davits), deckhouse `roofRail` and `lifebuoys`, mast `derricks` (cargo booms with topping lifts and blocks) and `crosstrees: false` for a pole mast, and `colours.weathering` (0 to 1, how worn the paint is; 1 by default). The Wareatea is shown as she was in Holyman service, from photographs, with her hull and machinery from the 1882 plans. Wrecks without a file show none of this.

## Tools

| Page | What it does |
| --- | --- |
| [`/tools/position/`](https://3dwrecks.southernoceanexploration.com/tools/position/) | Drag & drop a `.glb`, frame it, and copy the `initialPositions` camera snippet for `metadata.json` |
| [`/tools/animate/`](https://3dwrecks.southernoceanexploration.com/tools/animate/) | Keyframe camera animations and export video |

`reel/` (not deployed) makes Instagram dive reels and covers from a model. See [`reel/README.md`](reel/README.md).

The tools are copies of the BelowJS examples, pinned to the same BelowJS version as the viewer so captured positions match. Not indexed by search engines.

## Adding a model

Upload a `.glb` to the `soeglb` bucket. It appears on the site within a minute, named after the file (`Euro.glb` shows as "Euro"). Credits, camera start positions and ordering go in an optional `metadata.json` in the same bucket.

For a card picture, add `site/thumbnails/<file>.jpg` (e.g. `Euro.jpg`, 800×500). Without one, the card shows the wreck's name on a dark gradient.

Replacing a file under the same name reaches returning visitors within a day.

**Dev-only models** go in the `soeglb-dev` bucket instead: only the dev Worker reads it, so they show on the dev site and never on the live one. Put the model at the bucket's top level (`Name.glb`), its AR copy under `ar/` (`ar/Name.glb`), and its name, credit and camera start in that bucket's own `metadata.json`. To publish one, copy the files into `soeglb` and `soeglb-ar` and its `metadata.json` entry into the live one. Raw uploads are kept under `incoming/`, which isn't listed.

## AR copies of the models

The AR page loads a lighter copy of each model when one exists, because the full models are too heavy for tabletop AR on a headset or phone. A wreck at table size shows no visible difference.

- **Where:** the `soeglb-ar` bucket, under the same file name as the model (`Euro.glb`, `Wareatea.glb`). A model without a copy loads its full file.
- **How they're served:** the Worker's `AR_MODELS` binding adds `arUrl` and `arSizeMb` to each model that has a copy, and `/ar/` loads that file. The live site reads the live Worker; every other host (the dev site, local testing) reads the dev Worker, `shipwreck-models-dev`, which has the same bindings.
- **Current copies:**

| Model | Full | AR copy |
| --- | --- | --- |
| Euro | 34 MB, 829k triangles, 4096 px textures | 6.5 MB, 249k triangles, 2048 px textures |
| Wareatea (170 ft) | 41 MB, 1.07M triangles, 8192 px texture | 4.9 MB, 334k triangles, 4096 px texture |

- **Making one** (glTF Transform 4.5 and KTX-Software 4.4 on the path):

```sh
gltf-transform ktxdecompress Model.glb a.glb
gltf-transform resize a.glb b.glb --width 2048 --height 2048   # 4096 for a single-atlas model
gltf-transform weld b.glb c.glb
gltf-transform simplify c.glb d.glb --ratio 0.3 --error 0.0005
gltf-transform etc1s d.glb e.glb --quality 230
gltf-transform draco e.glb Model-AR.glb
```

Check that the copy's bounding box matches the full model's to within a few millimetres: the viewer centres the model on it, and the wreck extras (markers, reconstruction) are placed in the file's own coordinates. Use Draco rather than Meshopt, which quantises positions behind a node transform.

## Deploying the Worker

```sh
cd worker
npx wrangler deploy            # live: shipwreck-models
npx wrangler deploy --env dev  # dev: shipwreck-models-dev, with the AR bucket
```

`wrangler.toml` owns the Worker's bindings and domains. Change them there, not in the dashboard, or the next deploy will undo the dashboard change.
