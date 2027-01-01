# Archive: one-off model scripts

These are the scripts written by hand while processing the Batman scan and analysing its boiler, kept as they were run. They are the source for `models/pipeline/`, which does the same work for any model. Use the pipeline for new models. Come here to see exactly how the Batman was done.

Paths inside the scripts point at the scratch folders they ran in, so most will not run from here without editing.

## batman-scan

The new Batman scan, from the raw GLB to the published model.

| Script | What it did |
| --- | --- |
| `clean.py`, `clean_b.py` | Trimmed the curled, stretched rim of the scan, dropped loose fragments, filled holes. `clean_b.py` is the version used. |
| `common.py` | Welding and boundary-edge helpers. |
| `level.py` | Fitted the seabed plane and made the top view. |
| `look.py` | Underwater to in-air colour in CIE Lab, with separate targets for sand, silt and rust. `col/final-args.txt` holds the settings used. |
| `make_rimmask.py` | Masks of faces near the scan's edge, so the sand there is coloured as sand. |
| `recolour.py` | Applies `look.py` to every texture, optionally resizing and re-encoding. |
| `detail.py` | Sharpened texture lightness and filled blurred areas with detail borrowed from sharp ones. |
| `repack_webp.py` | Re-encoded textures as WebP (EXT_texture_webp). |
| `divers/` | Cut the divers out of the old model and placed them in the new one. |
| `vrfix/` | Found and fixed the cracks seen in VR: Draco quantisation split seams. `repair.py` is the fix. |
| `ar/` | The AR copy: simplify, unwrap, bake the textures onto the low mesh, assemble. |
| `start/` | Solved the camera start position (`metadata.json` entry in `work/`). |
| `thennow/` | Camera views and screenshots for the then/now page and reel. |
| `look/`, `shot.cjs`, `home.cjs` | Viewer screenshots used to judge the colour. |
| `reel/` | Helpers for the photos-to-model reel. |

## batman-boiler

Measuring the boiler and making the before and now pictures.

| Script | What it did |
| --- | --- |
| `frame.py`, `level.py` | Seabed plane and the levelled frame. |
| `fit.py`, `fit2.py`, `fit3.py` | Cylinder fit to the boiler shell (`fit3.py` is the good one). |
| `seat.py`, `seat2.py`, `prof.py`, `aft.py` | Height maps and sections of the hull with the boiler removed. |
| `restore.py` | Blender render: boiler removed, or laid back on its seat, with the indicative engine and shaft. |
| `render.py`, `annotate.py`, `beforeafter.py` | Grey renders, the annotated analysis image, the first before/after. |

## gltf-tools

Small glTF Transform scripts: decode Draco (`undraco.mjs`), dump positions (`dump.mjs`), and put back the nameplate PNG that ETC1S spoils (`fixplate*.mjs`).
