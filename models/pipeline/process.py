#!/usr/bin/env python3
"""Post-process a raw photogrammetry GLB into the site model, the AR copy and a report.

  python3 models/pipeline/process.py RAW.glb --wreck batman
  python3 models/pipeline/process.py RAW.glb --wreck batman --from colour --to pack
  python3 models/pipeline/process.py --wreck batman --qa-only models/work/batman/Batman.glb

Stages (each writes models/work/<wreck>/NN-stage.glb and keeps going from the last):
  inspect  shape and colour measurements of the raw file
  clean    rim trim, fragments, holes, rim eased onto the seabed (clean.py)
  colour   underwater cast removed, sand reference, sharpening, borrowed detail (colour.py)
  pack     Draco on one scene grid + WebP under the size limit (pack.py)  -> <Name>.glb
  ar       merged, simplified, baked, ETC1S + Draco (ar.py)              -> <Name>-ar.glb
  qa       checks and renders -> report/index.html, report/sheet.jpg

Settings: models/wrecks/<wreck>.json (see batman.json). Nothing is uploaded: that step
needs the owner's approval each time (see the model-postprocess skill).
"""
import argparse, json, os, shutil, sys, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import glbio, clean, colour, pack, ar, qa

ROOT = os.path.dirname(HERE)
STAGES = ['inspect', 'clean', 'colour', 'pack', 'ar', 'qa']


def load_cfg(wreck):
    path = os.path.join(ROOT, 'wrecks', f'{wreck}.json')
    if os.path.exists(path): return json.load(open(path))
    print(f'no {path}: using defaults (copy wrecks/example.json to set the name, length and colour)')
    return {'name': wreck.capitalize()}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('raw', nargs='?'); ap.add_argument('--wreck', required=True)
    ap.add_argument('--from', dest='start', default='inspect', choices=STAGES); ap.add_argument('--to', default='qa', choices=STAGES)
    ap.add_argument('--skip', default='', help='comma list of stages to skip, e.g. ar')
    ap.add_argument('--qa-only', help='just check and render this finished GLB')
    ap.add_argument('--compare', help='an earlier model to put beside the new one in the report renders')
    ap.add_argument('--samples', type=int, default=16, help='Cycles samples per render')
    a = ap.parse_args()
    cfg = load_cfg(a.wreck); name = cfg.get('name', a.wreck.capitalize())
    work = os.path.join(ROOT, 'work', a.wreck); os.makedirs(work, exist_ok=True)
    rdir = os.path.join(work, 'report'); os.makedirs(rdir, exist_ok=True)
    logf = open(os.path.join(work, 'log.txt'), 'a')
    def log(msg):
        line = f'{time.strftime("%H:%M:%S")} {msg}'; print(line, flush=True); logf.write(line + '\n'); logf.flush()
    statef = os.path.join(work, 'state.json')
    state = json.load(open(statef)) if os.path.exists(statef) else {}
    def save(): json.dump(state, open(statef, 'w'), indent=1)
    f = lambda n: os.path.join(work, n)
    final, arfile = f(f'{name}.glb'), f(f'{name}-ar.glb')

    if a.qa_only:
        return report(a.qa_only, None, cfg, name, work, rdir, state, log, a, before_open=None)

    skip = set(filter(None, a.skip.split(','))) | set(cfg.get('skip', []))
    run = STAGES[STAGES.index(a.start):STAGES.index(a.to) + 1]
    t0 = time.time()
    if 'inspect' in run:
        assert a.raw, 'give the raw GLB'
        log(f'inspect: {a.raw} ({os.path.getsize(a.raw) / 1e6:.1f} MB)')
        glbio.prepare(a.raw, f('00-raw.glb'))
        shp, frame, _ = qa.shape(f('00-raw.glb'), cfg.get('length_m'))
        state['raw'] = dict(path=os.path.abspath(a.raw), shape=shp, colour=qa.colour(f('00-raw.glb')))
        log('inspect: ' + json.dumps(state['raw']['shape'])); log('inspect: ' + json.dumps(state['raw']['colour'])); save()
    if 'clean' in run and 'clean' not in skip:
        state['clean'] = clean.run(f('00-raw.glb'), f('01-clean.glb'), cfg.get('clean'), log); save()
    elif 'clean' in run: shutil.copyfile(f('00-raw.glb'), f('01-clean.glb'))
    if 'colour' in run and 'colour' not in skip:
        state['colour'] = colour.run(f('01-clean.glb'), f('02-colour.glb'), cfg.get('colour'), log); save()
    elif 'colour' in run: shutil.copyfile(f('01-clean.glb'), f('02-colour.glb'))
    if 'pack' in run and 'pack' not in skip:
        src = f('02-colour.glb')
        if cfg.get('extras'):                  # divers etc. merged in before packing
            src = f('02b-extras.glb'); glbio.node_script('merge_extras.mjs', f('02-colour.glb'), src, *[os.path.join(ROOT, 'wrecks', e) for e in cfg['extras']])
        state['pack'] = pack.run(src, final, cfg.get('pack'), log); save()
    if 'ar' in run and 'ar' not in skip:
        src = f('02b-extras.glb') if cfg.get('extras') else f('02-colour.glb')
        state['ar'] = ar.run(src, arfile, cfg.get('ar'), log, work=work)
        state['ar']['bbox_mm'] = bbox_diff(final, arfile); save()
    if 'qa' in run:
        report(final, arfile if os.path.exists(arfile) else None, cfg, name, work, rdir, state, log, a,
               before_open=state.get('clean_open_edges'))
    log(f'done in {(time.time() - t0) / 60:.1f} min')


def bbox_diff(a, b):
    import numpy as np
    def bb(p):
        tmp = p + '.plain.glb'; glbio.prepare(p, tmp); J, BIN, ch = glbio.read_chunks(tmp); os.remove(tmp)
        P = np.vstack([c['P'] for c in ch]); return np.r_[P.min(0), P.max(0)]
    return round(float(np.abs(bb(a) - bb(b)).max() * 1000), 1)


def report(final, arfile, cfg, name, work, rdir, state, log, a, before_open=None):
    plain = os.path.join(work, 'qa-plain.glb'); qa.plain_copy(final, plain)
    shp, frame, _ = qa.shape(plain, cfg.get('length_m')); col = qa.colour(plain)
    # crack test: compare open edges of the packed model with the unpacked coloured one
    ref = os.path.join(work, '02-colour.glb')
    if os.path.exists(ref) and 'colour_open_edges' not in state:
        _, _, ch = glbio.read_chunks(ref); state['colour_open_edges'] = qa.open_fraction([c for c in ch if len(c['I']) >= 20000])[0]
    before = state.get('colour_open_edges')
    state['qa'] = dict(shape=shp, colour=col)
    results = qa.checks(shp, col, state.get('pack'), state.get('ar'), cfg, before)
    log('qa: ' + ', '.join(f"{r['check']} {r['status']}" for r in results))
    vws = qa.views(shp, frame)
    pre = os.path.join(rdir, 'new-'); qa.render(plain, frame, vws, pre, samples=a.samples)
    imgs = [(pre + v + '.png', f'{name}: {v}') for v in vws]
    shots = [p for p, _ in imgs]; labels = [l for _, l in imgs]
    if a.compare:
        cp = os.path.join(work, 'qa-compare.glb'); qa.plain_copy(a.compare, cp)
        pre2 = os.path.join(rdir, 'old-'); qa.render(cp, frame, {k: vws[k] for k in ('top', 'nw', 'close')}, pre2, samples=a.samples)
        for k in ('top', 'nw', 'close'):
            imgs.append((pre2 + k + '.png', f'earlier model: {k}')); shots.append(pre2 + k + '.png'); labels.append(f'earlier: {k}')
    if arfile:
        ap = os.path.join(work, 'qa-ar.glb'); qa.plain_copy(arfile, ap); pre4 = os.path.join(rdir, 'ar-')
        qa.render(ap, frame, {k: vws[k] for k in ('nw', 'close')}, pre4, samples=a.samples); os.remove(ap)
        for k in ('nw', 'close'):
            imgs.append((pre4 + k + '.png', f'AR copy: {k}')); shots.append(pre4 + k + '.png'); labels.append(f'AR copy: {k}')
    raw = state.get('raw', {}).get('path')
    if raw and os.path.exists(os.path.join(work, '00-raw.glb')):
        pre3 = os.path.join(rdir, 'raw-'); rp = os.path.join(work, 'qa-raw.glb'); qa.plain_copy(os.path.join(work, '00-raw.glb'), rp)
        qa.render(rp, frame, {'nw': vws['nw']}, pre3, samples=a.samples)
        imgs.insert(0, (pre3 + 'nw.png', 'raw scan: nw')); shots.insert(0, pre3 + 'nw.png'); labels.insert(0, 'raw scan: nw')
    qa.sheet(shots, os.path.join(rdir, 'sheet.jpg'), labels)
    stages = {k: state[k] for k in ('raw', 'clean', 'colour', 'pack', 'ar', 'qa') if k in state}
    worst = qa.write_report(rdir, name, results, stages, imgs)
    json.dump(dict(results=results, **stages), open(os.path.join(rdir, 'report.json'), 'w'), indent=1)
    json.dump(state, open(os.path.join(work, 'state.json'), 'w'), indent=1)
    for n in ('qa-plain.glb', 'qa-compare.glb', 'qa-raw.glb', 'ar-wreck.glb'):      # render and build copies
        q = os.path.join(work, n); os.path.exists(q) and os.remove(q)
    log(f'qa: overall {worst.upper()}; report {os.path.join(rdir, "index.html")}')
    return worst


if __name__ == '__main__':
    main()
