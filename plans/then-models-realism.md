# Then models: plan for realism

Status: research and plan only. Nothing here is built yet.

![The Batman reconstruction today: deckhouse and funnel, forecastle and gun, hopper well and gantry](img/then-models-today.jpg)

## Why they look like mock-ups

The reconstructions are built in the browser, in code, from each wreck's JSON (`site/assets/wreck-extras.js`, `makeGhost`). That keeps them light and lets one file describe a ship, but it shows:

1. **No contact shading.** Nothing darkens where parts meet (deckhouse to deck, funnel to casing, bitts to deck), so every part looks placed on top rather than built in. This is the single biggest tell.
2. **Perfect edges.** Boxes and cylinders have razor corners with no bevel, so they never catch a highlight. Real plate and timber edges are rounded and pick up light.
3. **Primitive shapes.** The gun is a black box with a tube, the vents are bent pipes, the boat is a smooth shell, the gantry is clean bars. Real fittings have flanges, bolts, castings and handles.
4. **Even, clean surfaces.** Paint is one colour from top to bottom. Real ships are grubby: soot round the funnel, rust runs below scuppers and portholes, worn deck paths, darker bilge water at the boot top, faded paint up high.
5. **Too little clutter.** No rope coils, fenders, tarpaulins, buckets, coal, hatch wedges or crew. Scale and life come from this detail.
6. **Materials all alike.** Similar roughness everywhere; the gun reads as flat black instead of oiled iron.
7. **Lit as if in air, sitting on the seabed.** The ship is lit evenly in the underwater scene. That is right for comparing it with the scan, but there is no sky, sun or shadow to make it feel real.

## What the research found

Full notes with sources were gathered on 29 Dec 2026. In short:

- **AI image-to-3D (TRELLIS.2, Hunyuan3D 2.1, Tripo, Meshy, Rodin).** Good for single fittings (a winch, a lifeboat, a bollard), not for a whole ship. From one or two old photos they produce a ship-shaped guess with wrong proportions, merged rigging and invented detail. TRELLIS.2 is MIT licensed (one bundled part may carry Meta's licence, unconfirmed) and needs an NVIDIA GPU with 24 GB to run locally; this container has no GPU. Meshy and Tripo cost about US$20 a month with commercial rights. Anything AI-made needs cleaning up and should be labelled illustrative.
- **Blender, headless.** Blender 5.3 installs as a Python module (`pip install bpy`) in this container and runs without a display. Cycles bakes on CPU (4 cores, 15 GB here): expect minutes to tens of minutes per baked map. Blender exports glTF; `gltf-transform` then converts textures to KTX2, compresses geometry (meshopt) and makes lower-detail versions.
- **Quest 3 and phones.** Meta's WebXR advice: KTX2 textures, one real-time light, baked lighting for static models, few transparent layers. A common budget is 100 to 150 draw calls and 200,000 to 300,000 triangles on screen, shared with the scan. Screen-space effects (SSAO and other post-processing) break in WebXR on Quest, so shading must be baked into the model, not added live.
- **Free assets.** CC0 texture libraries (ambientCG, Poly Haven) cover painted steel, rusty plate, teak, canvas and rope and can be used on a public site. Ready-made period fittings are scarce: Smithsonian CC0 and the Scottish Maritime Museum on Sketchfab have little that fits. No scanned models of 1880s tugs, coasters or hopper barges turned up.
- **Commissioning.** A researched, game-ready 47 to 52 m steamer is roughly 80 to 250 hours of a 3D artist's time, about A$6,000 to A$25,000 and 4 to 10 weeks per ship (an estimate, not quoted). Artists are found on ArtStation, Polycount and among Sketchfab maritime creators.
- **Precedent.** The big projects (Thistlegorm, Mary Rose, Curtin HIVE's work with the WA Museum) use scans or offline renders. We found no public real-time then-and-now slider in VR like ours.

## Recommended approach

Keep the JSON as the research record (dimensions, positions, sources) and the alignment to the scan (`keel`, `forward`, `up`, `starboard`). Change where the model is made: build each ship **offline in Blender** into a finished GLB with baked shading and real textures, and have the page load that GLB instead of building geometry in the browser. The browser build stays as the fallback for wrecks without a finished model.

Why offline: baked shading (contact darkening, soot, grime) is the biggest gain and can't run live in VR; detailed fittings are far easier to model in Blender than in code; and the file can be checked and compressed for Quest before it goes up.

### Stage 1: quick wins in the current viewer (about a week)

Worth doing first, because they lift all three ships now and none is wasted later.

- Bevelled edges on boxes and cylinders (rounded corners that catch the light).
- Per-vertex contact shading computed once when the model is built (darker where parts meet), so no live effect is needed in VR.
- CC0 texture sets with normal maps for steel plate, painted plate, teak deck, canvas and rope, replacing the hand-drawn canvases.
- Grime layers: soot gradient on the funnel and casing top, rust runs under scuppers and portholes, worn walkways, darker boot top.
- A properly modelled gun and mounting for the Batman (from the 2012 reference pictures), and better vents, boat and gantry.
- Crew figures for scale, as the scan has divers.

### Stage 2: Blender pipeline (about two weeks)

- A Python script that reads a wreck's JSON and builds the ship in Blender: hull lofted from stations (from plans where we have them), deck, structures, fittings placed from the JSON.
- Bevel and weighted-normal modifiers, UV unwrapping, then Cycles bakes of ambient occlusion, curvature and dirt into texture maps.
- Weathering driven by the bakes (grime in corners, wear on edges, streaks down vertical plate).
- Export glTF, then `gltf-transform` to KTX2 textures, meshopt compression and two levels of detail (Quest/desktop, phone/AR).
- Page change: if `ghost.model` names a GLB, load it in the ship frame; otherwise build as now. The alignment, slider, fade and VR handling stay the same.
- Runs here in the container, headless; no GPU needed.

### Stage 3: shared fittings library (ongoing)

Model once, reuse on every ship: ventilator cowls, bollards and bitts, fairleads, steam windlass and winch, davits and lifeboat, skylights, binnacle and wheel, navigation lights, ladders, rails and stanchions, funnel with whistle and guys, anchors, hatch covers and tarpaulins, rope coils, fenders. Sources in order of preference: modelled from period drawings; CC0 or CC-BY museum assets; AI-generated then cleaned up and labelled illustrative.

### Stage 4: one flagship ship, then the others

- **Wareatea first.** Her 1882 builder's plans give a true hull, deck layout and machinery, so the most realism is also the most honest. She sets the look for the others.
- **Batman next.** Register dimensions, the two photographs and the Fawkner photo, the 1885 engraving and the 2012 gun-mount pictures. The Royal Museums Greenwich drawing of a Simons hopper barge (NPC9024) would be a strong analogue for her hull and arrangement if we order a copy.
- **Euro last.** No plans found; built from photographs and tug practice of the 1890s.

Optional: commission an artist for one ship if our own look stalls (see costs above). Our JSON, photos and notes would be their brief.

### Stage 5: honesty and presentation

More realism reads as more certainty, so the evidence needs to stay visible:

- An "evidence" view that tints each part by source: from plans, from photographs, inferred.
- The About panel lists sources per ship (already in place) and says which parts are illustrative.
- Possible extra: the ship afloat, under sky and sun, as a separate view from the seabed overlay. This is where realism shows best (shadows, sea, light). The seabed overlay stays for comparing with the wreck.

## Performance budget (to hold every model to)

| | Quest 3 VR, desktop | Phone, AR |
| --- | --- | --- |
| Triangles (ship) | up to 150,000 | up to 60,000 |
| Materials | 4 to 6, with texture atlases | 3 to 4 |
| Textures | 2K KTX2 sets | 1K KTX2 sets |
| File size | about 15 MB | about 6 MB |
| Live lights | one, plus environment | one, plus environment |

Each model is checked on a Quest 3 at a steady frame rate alongside its scan before it goes live.

## Decisions needed

1. **How far to go beyond the evidence.** Plausible period detail (rope coils, buckets, crew) makes it real but is invented. Our suggestion: allow it, labelled in the evidence view.
2. **Which ship first.** Our suggestion: Stage 1 on all three, then Wareatea as the flagship.
3. **A ship afloat view** in addition to the seabed overlay: yes or no.
4. **Spending.** A copy of the RMG hopper barge drawing; an AI tool subscription (about US$20 a month) for fittings; or commissioning an artist for one ship.
5. **A GPU.** If the PC used for the wreck models has an NVIDIA card with 24 GB, TRELLIS.2 could run there for free; otherwise a paid service.
