# Model post-processing

`pipeline/` turns a raw photogrammetry GLB into the site model, its AR copy and a report that says whether the result is formed and coloured correctly. It is what was learnt making the Batman (December 2026), written so it runs on any wreck. `archive/` keeps the one-off scripts it came from.

```sh
python3 models/pipeline/process.py path/to/Raw.glb --wreck batman
```

The outputs go to `models/work/<wreck>/` (not in Git):

| File | What it is |
| --- | --- |
| `<Name>.glb` | The site model: cleaned, coloured, Draco, WebP, at most 50 MB |
| `<Name>-ar.glb` | The AR copy: about 300k triangles, one 4096 px ETC1S atlas, Draco |
| `report/index.html` | Pass, warn or fail for each check, the measurements and renders |
| `report/sheet.jpg` | The renders on one sheet: raw scan, new model from above and four sides, close-up |
| `NN-*.glb`, `state.json`, `log.txt` | Stage outputs and measurements, so a later stage can be rerun alone |

Run part of it with `--from` and `--to` (`inspect`, `clean`, `colour`, `pack`, `ar`, `qa`), skip stages with `--skip ar`, put an earlier model beside the new one in the renders with `--compare Old.glb`, or check a finished file with `--qa-only File.glb`.

Nothing is uploaded. Uploading to the dev bucket, and publishing live, are separate steps that need the owner's go-ahead each time (see `.claude/skills/model-postprocess/SKILL.md`).

## Needs

Python 3 with numpy, scipy, Pillow, trimesh, xatlas and `bpy` (Blender as a module, for the renders); Node 22 with `gltf-transform` on the path; KTX-Software (`toktx`) for ETC1S. The Node helpers in `pipeline/node/` install their own packages on first use.

## Settings per wreck

`wrecks/<wreck>.json`. Only `name` is needed; everything else falls back to the Batman's settings. `wrecks/example.json` lists the common keys.

- `name`: the file name on the site (`Batman` makes `Batman.glb`).
- `length_m`, `depth_m`: checked against the scan's measured length.
- `clean`: see `DEFAULTS` in `pipeline/clean.py`. `level: true` writes the model levelled with the seabed at y = 0; by default it keeps the file's own coordinates, which the wreck extras (markers, reconstructions) depend on.
- `colour`: see `DEFAULTS` in `pipeline/colour.py` and `DEFAULT` in `pipeline/look.py`.
- `extras`: GLBs already in the model's coordinates (divers, markers) merged in before packing. `wrecks/assets/batman-divers.glb` is the Batman's three divers.
- `pack`, `ar`: size limit, quality and triangle targets.

## What each stage does, and why

**inspect**: decodes Draco, Meshopt and KTX2, then measures triangles, pieces, holes, seabed tilt, footprint, length of the raised structure and the colour of the textures. The raw numbers go in the report for comparison.

**clean** (`clean.py`): works in a frame levelled on the seabed.
- Trims the rim where it curls up or stretches into long thin triangles, starting at the outer edge and never more than 4 m in.
- Drops loose pieces under 5,000 faces, ears and pinch points.
- Fills every hole except the outer edge (a fan from the centroid, in the texture chunk that holds most of the hole).
- Eases the last 3 m of the rim onto the local seabed plane and smooths the outline.

**colour** (`colour.py`, `look.py`, `detail.py`): one fit over all textures, so the texture pages match.
- The blue-green cast is measured per lightness level and removed.
- Pixels are grouped into sand, silt and rust, and each group is moved to a daylight target in CIE Lab.
- Faces within 2.5 m of the scan's edge are always coloured as sand, and the sand there sets the reference.
- Then sharpening, and fine detail borrowed from sharp areas for blurred ones.
- The defaults are the Batman's final settings.

**pack** (`pack.py`):
- Draco with one quantisation grid for the whole scene (`--quantization-volume scene --quantize-position 16`). Per-chunk grids moved shared seam vertices 1 to 3 mm apart, which showed as cracks in VR.
- Textures are WebP at the highest quality that keeps the file at most 50 MB.

**ar** (`ar.py`):
- The scan chunks are welded into one mesh before simplifying (separately they crack at the seams or stop simplifying) and simplified to about 300k triangles.
- The mesh is unwrapped with xatlas in 16 equal-area tiles, each packed into its own square of one 4096 px atlas (packing it all at once ran for over 40 minutes), and the full model's colour is baked onto it from 40 million surface samples.
- Extras keep full detail. Then ETC1S (quality 230) and Draco on a 14-bit scene grid.
- The bounding box is checked against the full model.

**qa** (`qa.py`, `render_blender.py`): the checks below, then Cycles renders of the raw scan and the new model in the levelled frame, matte and in neutral light so the colour is judged on the texture alone.

## Checks

| Check | Pass when | Why |
| --- | --- | --- |
| File size | at most 50 MB | the site and headsets |
| VR cracks | packing adds no open edges (at most +0.002) | the Batman's VR cracks |
| Holes | none left after cleaning | see-through patches |
| Separate pieces | one | floating fragments |
| Seabed tilt | under 3 degrees | the viewer's start and surface assume level |
| Length | within 15% of the known length | wrong scale |
| Green or blue cast | under 12% of coloured texels (fail over 25%) | underwater colour left in |
| Sand at the edge | L 48 to 75, a -2 to 9, b 8 to 30 | the sand should read as sand |
| Highlights, shadows | under 0.5% blown, under 2% crushed | over-stretched levels |
| Blurred texture | under 35% of texels | soft, smeared scans |
| AR copy | at most 8 MB, lines up within 10 mm | the AR page places the extras by the file's coordinates |

The thresholds are in `THRESHOLDS` in `pipeline/qa.py`. The numbers are measurements, not taste: always look at `sheet.jpg` too, and compare with an earlier model if there is one.
