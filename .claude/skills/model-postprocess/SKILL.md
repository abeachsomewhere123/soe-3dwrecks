---
name: model-postprocess
description: Clean, colour, pack and check a raw photogrammetry GLB of a wreck for the 3D wrecks site, and make its AR copy, with models/pipeline/process.py. Use when given a new or replacement wreck model (a GLB file or a bucket upload) to prepare, or asked to check whether a model is formed and coloured correctly.
---

# Model post-processing

Read `models/README.md` first. It covers the stages, settings and checks.

Steps:

1. Get the raw GLB. If it is in a bucket (`soeglb-dev/incoming/` for raw uploads), fetch it with a keyless, hash-locked one-off worker as before, and delete the worker after use. Keep the raw file in the scratchpad, not in Git.
2. Make `models/wrecks/<wreck>.json` from `example.json`. Set `name` (the site file name), `length_m` and `depth_m` (check them against the Victorian Heritage Database), and any `extras`. For a wreck already on the site, keep the file's coordinates (`level` false): the markers, reconstructions and camera starts use them.
3. Run `python3 models/pipeline/process.py RAW.glb --wreck <wreck>` in the background (about 30 to 60 minutes with the AR copy). For a replacement, add `--compare` with the current site model.
4. Read `models/work/<wreck>/report/index.html` and look at `report/sheet.jpg` yourself. Check these before trusting the numbers:
   - the sand at the edge reads as sand;
   - no green or blue is left;
   - rust is rust-coloured, not pink;
   - the rim lies down;
   - no holes and no floating pieces;
   - no burnt highlights.
5. Fix any fail or warn by changing the wreck's settings and rerunning from that stage (`--from colour`). If the numbers and the renders disagree, say so and show both. Don't loosen a threshold to get a pass.
6. Send the user the sheet and a short summary: each check with its result, what was changed from the defaults, and file sizes.
7. Upload to the dev bucket only when the user says so: the model at the top level, the AR copy under `ar/`, and a `metadata.json` entry for the name and camera start. Each upload goes through a keyless, hash-locked one-off worker (`models/pipeline/upload/drop-worker.template.js`, with the file's size and SHA-256 filled in), deleted afterwards. It needs the user's approval in the session for each Cloudflare write.
8. Check the model on the dev site (desktop view, VR crack test on the magenta background if a headset is not to hand, AR page). Publish live only when told, by copying into `soeglb` and `soeglb-ar` and merging `dev` into `main`.

Keep the scripts in `models/pipeline/` general. When a new wreck needs a new idea, add it as a setting with the old behaviour as the default, note why in `models/README.md`, and keep any one-off script in `models/archive/<wreck>/`.
