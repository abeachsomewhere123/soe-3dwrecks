"""Checks and the report. Measures a model's shape and colour, marks each check pass,
warn or fail, renders standard views in Blender and writes report/index.html plus a
contact sheet (sheet.jpg) to look at.

Thresholds come from the published models (see THRESHOLDS). Change them there when a
new wreck shows they are wrong, and say why in the commit.
"""
import html, io, json, os, subprocess, sys
import numpy as np, scipy.sparse as sp
from scipy.sparse.csgraph import connected_components
from PIL import Image, ImageDraw, ImageFont
import glbio, look, clean

HERE = os.path.dirname(os.path.abspath(__file__))
THRESHOLDS = dict(
    crack_increase=0.002,      # open-edge fraction may rise by at most this after packing (else: VR cracks)
    holes_warn=0,              # inner boundary loops left after cleaning
    pieces_warn=1,             # separate pieces in the scan (after dropping extras)
    tilt_warn_deg=3.0,         # seabed tilt in the file's own frame
    length_tol=0.15,           # structure length vs the known length
    green_warn=0.12, green_fail=0.25,    # share of coloured texels with a green-cyan-blue hue
    sand_L=(48, 75), sand_a=(-2, 9), sand_b=(8, 30),
    clip_hi=0.005, clip_lo=0.02,         # share of texels at L > 98 / L < 2
    blur_warn=0.35,            # share of texels with almost no fine detail
    ar_bbox_mm=10.0,
)


def _fmt(v):
    return f'{v:.3g}' if isinstance(v, float) else str(v)


def open_fraction(chunks, tol=0.0):
    P = np.vstack([c['P'] for c in chunks]); off = np.cumsum([0] + [len(c['P']) for c in chunks])
    I = np.vstack([c['I'] + off[k] for k, c in enumerate(chunks)])
    q = P if tol == 0 else np.round(P / tol)
    _, inv = np.unique(q, axis=0, return_inverse=True); Iw = inv.ravel()[I]
    E = np.sort(np.concatenate([Iw[:, [0, 1]], Iw[:, [1, 2]], Iw[:, [2, 0]]]), axis=1); E = E[E[:, 0] != E[:, 1]]
    u, c = np.unique(E, axis=0, return_counts=True)
    bl = u[c == 1]; loops = 0; pieces = 0
    if len(bl):
        nl, lb = connected_components(sp.coo_matrix((np.ones(len(bl)), (bl[:, 0], bl[:, 1])), shape=(inv.max() + 1,) * 2), directed=False)
        sizes = np.bincount(lb[np.unique(bl)])
        loops = int((sizes >= 4).sum())          # 2-3 vertex 'loops' are slivers at non-manifold edges, not holes
    ee = np.concatenate([Iw[:, [0, 1]], Iw[:, [1, 2]]])
    npc, lab = connected_components(sp.coo_matrix((np.ones(len(ee)), (ee[:, 0], ee[:, 1])), shape=(inv.max() + 1,) * 2), directed=False)
    used = np.unique(Iw); pieces = len(np.unique(lab[used]))
    return float(np.mean(c == 1)), int(max(loops - 1, 0)), int(pieces)


def shape(path, length_m=None, min_faces=20000):
    J, BIN, ch = glbio.read_chunks(path)
    scan = [c for c in ch if len(c['I']) >= min_faces]
    tris = int(sum(len(c['I']) for c in ch))
    P = np.vstack([c['P'] for c in scan]); off = np.cumsum([0] + [len(c['P']) for c in scan])
    F = np.vstack([c['I'] + off[k] for k, c in enumerate(scan)])
    fr = clean.seabed_frame(P, F)
    L = (P - fr['c']) @ fr['R'].T; L[:, 1] -= fr['y0']
    of = open_fraction(scan)[0]                              # exact: packing must not add any
    _, holes, pieces = open_fraction(scan, tol=1e-4)         # welded at 0.1 mm, as the clean stage sees it
    hi = L[L[:, 1] > 0.5]
    out = dict(triangles=tris, scan_chunks=len(scan), extras=len(ch) - len(scan), open_edges=round(of, 4),
               holes=holes, pieces=pieces, tilt_deg=round(fr['tilt_deg'], 2),
               footprint_m=[round(float(np.ptp(L[:, 0])), 1), round(float(np.ptp(L[:, 2])), 1)],
               highest_m=round(float(np.percentile(L[:, 1], 99.95)), 2))
    if len(hi) > 100:
        xz = hi[:, [0, 2]] - hi[:, [0, 2]].mean(0); w, v = np.linalg.eigh(np.cov(xz.T)); ax = v[:, 1]
        t = xz @ ax; out['structure_length_m'] = round(float(np.percentile(t, 99.5) - np.percentile(t, 0.5)), 1)
        out['structure_axis'] = ax.round(3).tolist()
    bb = np.vstack([c['P'] for c in ch]); out['bbox'] = [bb.min(0).round(4).tolist(), bb.max(0).round(4).tolist()]
    frame = dict(centre=fr['c'].tolist(), R=fr['R'].tolist(), seabed_y=fr['y0'])
    return out, frame, L


def colour(path, rim_band_m=2.5):
    J, BIN = glbio.parse(path)
    S = []; blur = []; n = len(J.get('images', []))
    for i in range(n):
        im = glbio.decode_image(glbio.image_bytes(J, BIN, i))
        a = np.asarray(im.resize((512, 512)), np.float32) / 255; S.append(a[a.max(2) > 0.03])
        b = np.asarray(im.resize((1024, 1024)), np.float32) / 255
        Lb = look.to_lab(b)[..., 0]; used = b.max(2) > 0.03
        from scipy import ndimage
        hp = Lb - ndimage.gaussian_filter(Lb, 1.2); s = np.sqrt(ndimage.gaussian_filter(hp * hp, 4))
        blur.append((s[used] < 0.8).mean() if used.any() else 0)
    Lab = look.to_lab(np.vstack(S)); ch = np.hypot(Lab[:, 1], Lab[:, 2]); h = np.degrees(np.arctan2(Lab[:, 2], Lab[:, 1])) % 360
    coloured = ch > 6
    green = float(np.mean((h[coloured] > 100) & (h[coloured] < 250))) if coloured.any() else 0.0
    out = dict(textures=n, L_median=round(float(np.median(Lab[:, 0])), 1), L_p1=round(float(np.percentile(Lab[:, 0], 1)), 1),
               L_p99=round(float(np.percentile(Lab[:, 0], 99)), 1), chroma_median=round(float(np.median(ch)), 1),
               hue_median_deg=round(float(np.median(h[coloured])), 0) if coloured.any() else None,
               green_share=round(green, 3), clip_hi=round(float(np.mean(Lab[:, 0] > 98)), 4), clip_lo=round(float(np.mean(Lab[:, 0] < 2)), 4),
               blur_share=round(float(np.mean(blur)), 3))
    try:
        import colour as col
        p = dict(col.DEFAULTS); p['rim_band_m'] = rim_band_m; p['texture_size'] = 512
        # rim texels only (cheap path through measure: skip banks by sampling directly)
        _, _, chunks = glbio.read_chunks(path)
        rim = _rim_texels(J, BIN, chunks, rim_band_m)
        if rim is not None:
            Lr = np.median(look.to_lab(rim), 0); out['sand_Lab'] = [round(float(x), 1) for x in Lr]
    except Exception as e:                                           # sand check is best effort
        out['sand_error'] = str(e)[:200]
    return out


def _rim_texels(J, BIN, chunks, band, weld=2):   # 1 cm weld: older files with Draco cracks still find their edge
    from scipy.sparse.csgraph import dijkstra
    chunks = [c for c in chunks if c['T'] is not None and c['img'] is not None and len(c['I']) >= 20000]
    if not chunks: return None
    V = np.vstack([c['P'] for c in chunks]); T = np.vstack([c['T'] for c in chunks]); off = np.cumsum([0] + [len(c['P']) for c in chunks])
    F = np.vstack([c['I'] + off[k] for k, c in enumerate(chunks)]); Fimg = np.concatenate([np.full(len(c['I']), c['img']) for c in chunks])
    _, W = np.unique(np.round(V, weld), axis=0, return_inverse=True); W = W.ravel(); Wv = np.zeros((W.max() + 1, 3)); Wv[W] = V
    WF = W[F]; e = np.sort(np.vstack([WF[:, [0, 1]], WF[:, [1, 2]], WF[:, [2, 0]]]), 1); u, cnt = np.unique(e, axis=0, return_counts=True)
    bl = u[cnt == 1]; bv = np.unique(bl)
    nl, lb = connected_components(sp.coo_matrix((np.ones(len(bl)), (bl[:, 0], bl[:, 1])), shape=(len(Wv),) * 2), directed=False)
    outer = bv[lb[bv] == np.bincount(lb[bv]).argmax()]
    E = np.vstack([WF[:, [0, 1]], WF[:, [1, 2]], WF[:, [2, 0]]]); w = np.linalg.norm(Wv[E[:, 0]] - Wv[E[:, 1]], axis=1)
    G = sp.coo_matrix((w, (E[:, 0], E[:, 1])), shape=(len(Wv),) * 2).tocsr(); G = G.maximum(G.T)
    d = dijkstra(G, indices=outer, min_only=True, limit=band + 1)[WF].mean(1)
    sel = np.where(d < band)[0]
    if len(sel) > 100000: sel = np.random.default_rng(0).choice(sel, 100000, replace=False)
    out = []
    for i in np.unique(Fimg[sel]):
        s = sel[Fimg[sel] == i]; a = np.asarray(glbio.decode_image(glbio.image_bytes(J, BIN, int(i))).resize((1024, 1024)), np.float32) / 255
        uv = T[F[s]].mean(1); x = np.clip((np.mod(uv[:, 0], 1) * 1024).astype(int), 0, 1023); y = np.clip((np.mod(uv[:, 1], 1) * 1024).astype(int), 0, 1023)
        out.append(a[y, x])
    return np.vstack(out) if out else None


def checks(shp, col, pack=None, ar=None, cfg=None, before=None):
    T = THRESHOLDS; c = []
    def add(name, status, value, rule): c.append(dict(check=name, status=status, value=value, rule=rule))
    if pack:
        add('File size', 'fail' if pack['size_mb'] > pack['max_mb'] else 'pass', f"{pack['size_mb']} MB", f"at most {pack['max_mb']} MB")
    if before is not None:
        inc = shp['open_edges'] - before
        add('VR cracks (open edges added by packing)', 'fail' if inc > T['crack_increase'] else 'pass', f'{inc:+.4f}', f"at most +{T['crack_increase']}")
    add('Holes left in the scan', 'warn' if shp['holes'] > T['holes_warn'] else 'pass', shp['holes'], 'none')
    add('Separate pieces', 'warn' if shp['pieces'] > T['pieces_warn'] else 'pass', shp['pieces'], 'one piece (extras such as divers are counted apart)')
    add('Seabed tilt in the file', 'warn' if shp['tilt_deg'] > T['tilt_warn_deg'] else 'pass', f"{shp['tilt_deg']} deg", f"under {T['tilt_warn_deg']} deg")
    L = (cfg or {}).get('length_m')
    if L and shp.get('structure_length_m'):
        r = shp['structure_length_m'] / L
        add('Length of structure vs known length', 'warn' if abs(r - 1) > T['length_tol'] else 'pass',
            f"{shp['structure_length_m']} m vs {L} m", f"within {int(T['length_tol'] * 100)}% (a collapsed wreck can spread longer)")
    g = col['green_share']
    add('Green or blue cast', 'fail' if g > T['green_fail'] else 'warn' if g > T['green_warn'] else 'pass', f'{g:.1%}', f"under {T['green_warn']:.0%} of coloured texels")
    if 'sand_Lab' in col:
        Ls, a, b = col['sand_Lab']
        ok = T['sand_L'][0] <= Ls <= T['sand_L'][1] and T['sand_a'][0] <= a <= T['sand_a'][1] and T['sand_b'][0] <= b <= T['sand_b'][1]
        add('Sand at the scan edge (Lab)', 'pass' if ok else 'warn', f'L {Ls:.0f}, a {a:.1f}, b {b:.1f}',
            f"L {T['sand_L'][0]} to {T['sand_L'][1]}, a {T['sand_a'][0]} to {T['sand_a'][1]}, b {T['sand_b'][0]} to {T['sand_b'][1]}")
    add('Blown highlights', 'warn' if col['clip_hi'] > T['clip_hi'] else 'pass', f"{col['clip_hi']:.2%}", f"under {T['clip_hi']:.1%}")
    add('Crushed shadows', 'warn' if col['clip_lo'] > T['clip_lo'] else 'pass', f"{col['clip_lo']:.2%}", f"under {T['clip_lo']:.0%}")
    add('Blurred texture', 'warn' if col['blur_share'] > T['blur_warn'] else 'pass', f"{col['blur_share']:.0%}", f"under {T['blur_warn']:.0%} of texels")
    if ar:
        add('AR copy size', 'warn' if ar['size_mb'] > ar.get('max_mb', 8) else 'pass', f"{ar['size_mb']} MB", f"at most {ar.get('max_mb', 8)} MB")
        if 'bbox_mm' in ar:
            add('AR copy lines up with the full model', 'warn' if ar['bbox_mm'] > T['ar_bbox_mm'] else 'pass', f"{ar['bbox_mm']:.1f} mm", f"within {T['ar_bbox_mm']} mm")
    return c


def views(shp, frame):
    fx, fz = shp['footprint_m']; D = max(fx, fz); h = shp['highest_m']
    d = 0.62 * D
    v = {'top': dict(eye=[0, 200, 0], target=[0, 0, 0], ortho=D * 1.04, top=True, spin=90 if fz > fx else 0)}
    for name, (sx, sz) in dict(nw=(-1, -1), ne=(1, -1), se=(1, 1), sw=(-1, 1)).items():
        v[name] = dict(eye=[sx * d * 0.7, d * 0.55, sz * d * 0.7], target=[0, h * 0.25, 0], lens=30)
    v['close'] = dict(eye=[-D * 0.18, h + D * 0.12, -D * 0.2], target=[0, h * 0.4, 0], lens=28)
    return v


def render(glb, frame, vws, prefix, size=(1280, 800), samples=16):
    spec = dict(glb=glb, out=prefix, frame=frame, views=vws, size=list(size), samples=samples)
    sp_ = prefix + 'spec.json'; json.dump(spec, open(sp_, 'w'))
    r = subprocess.run([sys.executable, os.path.join(HERE, 'render_blender.py'), sp_], capture_output=True, text=True)
    if r.returncode: raise RuntimeError(r.stderr[-2000:])


def plain_copy(src, dst):
    """Copy with Draco/KTX decoded and WebP turned into JPEG, for Blender."""
    glbio.prepare(src, dst)
    J, BIN = glbio.parse(dst)
    if any(im.get('mimeType') == 'image/webp' for im in J.get('images', [])) or 'EXT_texture_webp' in J.get('extensionsUsed', []):
        imgs = []
        for i in range(len(J['images'])):
            o = io.BytesIO(); glbio.decode_image(glbio.image_bytes(J, BIN, i)).save(o, 'JPEG', quality=92); imgs.append(o.getvalue())
        glbio.replace_images(dst, dst, imgs, 'image/jpeg')


def sheet(paths, out, labels, cols=3, w=640):
    ims = [Image.open(p).convert('RGB') for p in paths]
    h = int(w * ims[0].height / ims[0].width); rows = (len(ims) + cols - 1) // cols
    S = Image.new('RGB', (cols * w, rows * (h + 30)), 'white'); d = ImageDraw.Draw(S)
    try: font = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf', 18)
    except Exception: font = None
    for i, (im, lab) in enumerate(zip(ims, labels)):
        x, y = (i % cols) * w, (i // cols) * (h + 30)
        S.paste(im.resize((w, h)), (x, y + 30)); d.text((x + 8, y + 6), lab, fill='black', font=font)
    S.save(out, quality=88)


def write_report(rdir, name, results, stages, images):
    badge = dict(pass_='#1a7f37', warn='#b26a00', fail='#c62828')
    rows = ''.join(f"<tr><td>{html.escape(r['check'])}</td><td style='color:{badge[r['status'] + ('_' if r['status'] == 'pass' else '')]};font-weight:700'>"
                   f"{r['status'].upper()}</td><td>{html.escape(_fmt(r['value']))}</td><td>{html.escape(r['rule'])}</td></tr>" for r in results)
    st = ''.join(f"<h3>{html.escape(k)}</h3><pre>{html.escape(json.dumps(v, indent=1))}</pre>" for k, v in stages.items())
    im = ''.join(f"<figure><img src='{html.escape(os.path.basename(p))}' style='max-width:100%'><figcaption>{html.escape(l)}</figcaption></figure>" for p, l in images)
    worst = 'fail' if any(r['status'] == 'fail' for r in results) else 'warn' if any(r['status'] == 'warn' for r in results) else 'pass'
    doc = f"""<!doctype html><meta charset=utf-8><title>{html.escape(name)} model report</title>
<style>body{{font:15px system-ui;max-width:1100px;margin:24px auto;padding:0 16px}}td,th{{border-bottom:1px solid #ddd;padding:6px 10px;text-align:left}}
table{{border-collapse:collapse;width:100%}}pre{{background:#f5f5f5;padding:8px;overflow:auto;font-size:12px}}figure{{margin:16px 0}}</style>
<h1>{html.escape(name)}: model report</h1><p>Overall: <b>{worst.upper()}</b></p>
<table><tr><th>Check</th><th>Result</th><th>Value</th><th>Rule</th></tr>{rows}</table>
<h2>Renders</h2>{im}<h2>Stage details</h2>{st}"""
    open(os.path.join(rdir, 'index.html'), 'w').write(doc)
    return worst
