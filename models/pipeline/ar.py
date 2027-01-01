"""AR copy: the scan chunks merged into one welded piece, simplified, unwrapped into one
atlas, the full model's colour baked onto it, then ETC1S and Draco (scene grid).

Merging first matters: simplifying the chunks separately opens cracks where they meet
or stalls (the Batman stopped near 700,000 triangles). Small extras (divers) are kept
at full detail.
"""
import io, json, os, struct, subprocess, time
import numpy as np
from PIL import Image
from scipy.spatial import cKDTree
from scipy import ndimage
import glbio

DEFAULTS = dict(target_tris=300000, atlas=4096, tiles_along=8, tiles_across=2, min_faces=20000, samples=40e6, etc1s_quality=230, quantize_position=14, max_mb=8.0)


def _positions_glb(path, P, F):
    pos = P.astype(np.float32); F = F.astype(np.uint32); blob = pos.tobytes() + F.tobytes()
    J = {'asset': {'version': '2.0'}, 'scenes': [{'nodes': [0]}], 'scene': 0, 'nodes': [{'mesh': 0}],
         'meshes': [{'primitives': [{'attributes': {'POSITION': 0}, 'indices': 1}]}],
         'bufferViews': [{'buffer': 0, 'byteOffset': 0, 'byteLength': pos.nbytes, 'target': 34962},
                         {'buffer': 0, 'byteOffset': pos.nbytes, 'byteLength': F.nbytes, 'target': 34963}],
         'accessors': [{'bufferView': 0, 'componentType': 5126, 'count': len(pos), 'type': 'VEC3', 'min': pos.min(0).tolist(), 'max': pos.max(0).tolist()},
                       {'bufferView': 1, 'componentType': 5125, 'count': F.size, 'type': 'SCALAR'}]}
    glbio.write_glb(path, J, blob)


def _unwrap_tile(args):
    import xatlas
    sp, si, res = args
    a = xatlas.Atlas(); a.add_mesh(sp.astype(np.float32), si.astype(np.uint32))
    po = xatlas.PackOptions(); po.resolution = res; po.padding = 4; po.bilinear = True
    a.generate(pack_options=po); vm, ix, uv = a[0]
    return vm, ix.astype(np.int64), uv


def _tiled_unwrap(P, I, atlas, along, across):
    tri = P[I]; c = tri.mean(1); area = 0.5 * np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1)
    ext = np.ptp(P, axis=0); ax_long = int(np.argmax(ext)); ax_cross = int(np.argsort(ext)[1])
    def split(idx, axis, k):
        o = idx[np.argsort(c[idx, axis])]; ca = np.cumsum(area[o]); ca /= ca[-1]
        return [o[(ca > i / k) & (ca <= (i + 1) / k)] for i in range(k)]
    tiles = [t for s in split(np.arange(len(I)), ax_long, along) for t in split(s, ax_cross, across)]
    grid = int(np.ceil(np.sqrt(len(tiles)))); res = atlas // grid
    jobs = []
    for ti in tiles:
        u, inv = np.unique(I[ti].ravel(), return_inverse=True); jobs.append((P[u], inv.reshape(-1, 3), res))
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(min(os.cpu_count() or 2, 4)) as ex: out = list(ex.map(_unwrap_tile, jobs))
    oP, oI, oUV, base = [], [], [], 0
    for k, ((sp, _, _), (vm, ix, uv)) in enumerate(zip(jobs, out)):
        oP.append(sp[vm]); oI.append(ix + base); oUV.append(uv / grid + [(k % grid) / grid, (k // grid) / grid]); base += len(vm)
    return np.vstack(oP), np.vstack(oI), np.vstack(oUV).astype(np.float64)


def _bake(hi, LP, LI, LUV, W, H, ns, log):
    rng = np.random.default_rng(0)
    def bary(n):
        r1 = np.sqrt(rng.random(n)); r2 = rng.random(n); return np.stack([1 - r1, r1 * (1 - r2), r1 * r2], 1)
    P, UV, Fc, fch, texs = hi['P'], hi['UV'], hi['Fc'], hi['fch'], hi['tex']
    tri = P[Fc]; area = 0.5 * np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1)
    n = np.maximum(1, np.round(area / area.sum() * ns)).astype(np.int64)
    fi = np.repeat(np.arange(len(Fc)), n); bc = bary(len(fi)).astype(np.float32)
    pts = np.einsum('ij,ijk->ik', bc, tri[fi].astype(np.float32)); col = np.zeros((len(fi), 3), np.uint8)
    for k, im in enumerate(texs):
        m = fch[fi] == k
        if not m.any(): continue
        uv = np.einsum('ij,ijk->ik', bc[m], UV[Fc[fi[m]]]); h, w = im.shape[:2]
        x = np.mod(uv[:, 0], 1) * w - 0.5; y = np.mod(uv[:, 1], 1) * h - 0.5
        x0 = np.floor(x).astype(int); y0 = np.floor(y).astype(int); fx = (x - x0)[:, None]; fy = (y - y0)[:, None]
        g = lambda yy, xx: im[np.clip(yy, 0, h - 1), np.clip(xx, 0, w - 1)].astype(np.float32)
        col[m] = np.clip(g(y0, x0) * (1 - fx) * (1 - fy) + g(y0, x0 + 1) * fx * (1 - fy) + g(y0 + 1, x0) * (1 - fx) * fy + g(y0 + 1, x0 + 1) * fx * fy, 0, 255).astype(np.uint8)
    tree = cKDTree(pts); del pts
    lt = LUV[LI] * [W, H]
    apx = 0.5 * np.abs((lt[:, 1, 0] - lt[:, 0, 0]) * (lt[:, 2, 1] - lt[:, 0, 1]) - (lt[:, 2, 0] - lt[:, 0, 0]) * (lt[:, 1, 1] - lt[:, 0, 1]))
    lfi = np.repeat(np.arange(len(LI)), (np.ceil(apx * 6) + 3).astype(np.int64))
    acc = np.zeros((H * W, 3)); cnt = np.zeros(H * W)
    for s in range(0, len(lfi), 4_000_000):
        f = lfi[s:s + 4_000_000]; b = bary(len(f))
        p3 = np.einsum('ij,ijk->ik', b, LP[LI[f]]); p2 = np.einsum('ij,ijk->ik', b, lt[f])
        d, ix = tree.query(p3, k=4, workers=-1); w_ = 1 / np.maximum(d, 1e-4)
        c = (col[ix] * w_[..., None]).sum(1) / w_.sum(1)[:, None]
        pix = np.clip(p2[:, 1].astype(np.int64), 0, H - 1) * W + np.clip(p2[:, 0].astype(np.int64), 0, W - 1)
        np.add.at(cnt, pix, 1)
        for j in range(3): np.add.at(acc[:, j], pix, c[:, j])
    img = np.zeros((H * W, 3), np.float32); m = cnt > 0; img[m] = acc[m] / cnt[m, None]
    img = img.reshape(H, W, 3); m = m.reshape(H, W)
    _, (iy, ix) = ndimage.distance_transform_edt(~m, return_indices=True)    # fill gutters so mips don't bleed
    return np.clip(img[iy, ix], 0, 255).astype(np.uint8), float(m.mean())


def run(src, dst, cfg=None, log=print, work=None):
    """src: the coloured full model before packing (plain textures, no Draco)."""
    p = dict(DEFAULTS); p.update(cfg or {})
    work = work or os.path.dirname(dst); os.makedirs(work, exist_ok=True); t0 = time.time()
    J, BIN, chunks = glbio.read_chunks(src)
    big = [c for c in chunks if len(c['I']) >= p['min_faces'] and c['T'] is not None]
    P = np.vstack([c['P'] for c in big]); off = np.cumsum([0] + [len(c['P']) for c in big])
    Fc = np.vstack([c['I'] + off[k] for k, c in enumerate(big)])
    fch = np.concatenate([np.full(len(c['I']), k) for k, c in enumerate(big)])
    UV = np.vstack([c['T'] for c in big])
    texs = [np.asarray(glbio.decode_image(glbio.image_bytes(J, BIN, c['img']))) for c in big]
    _, Wi = np.unique(np.round(P, 5), axis=0, return_inverse=True); Wi = Wi.ravel()
    U = np.zeros((Wi.max() + 1, 3)); U[Wi] = P
    nin = len(Fc); log(f'ar: {len(big)} scan chunks merged, {nin} triangles')
    merged = os.path.join(work, 'ar-merged.glb'); low = os.path.join(work, 'ar-low.glb')
    _positions_glb(merged, U, Wi[Fc])
    ratio, err = p['target_tris'] / nin, 0.0005
    for _ in range(6):
        r = glbio.node_script('simplify.mjs', merged, low, min(ratio, 1.0), err)
        got = json.loads(r.stdout.strip().splitlines()[-1])['triangles']
        if got <= p['target_tris'] * 1.15: break
        err *= 2
    log(f'ar: simplified to {got} triangles (error {err})')
    Jl, Bl = glbio.parse(low)
    prim = Jl['meshes'][0]['primitives'][0]
    LPos = glbio.accessor(Jl, Bl, prim['attributes']['POSITION']).astype(np.float64)
    LIdx = glbio.accessor(Jl, Bl, prim['indices']).astype(np.int64).reshape(-1, 3)
    # Tiled unwrap: xatlas packing 300k triangles at once ran for over 40 minutes on the Batman.
    # 16 equal-area tiles (8 along the long axis, 2 across), each packed into its own square of the atlas.
    LP, LI, LUV = _tiled_unwrap(LPos, LIdx, int(p['atlas']), int(p['tiles_along']), int(p['tiles_across']))
    W = H = int(p['atlas'])
    log(f'ar: unwrapped in {p["tiles_along"] * p["tiles_across"]} tiles, {W}x{H}, {time.time() - t0:.0f} s')
    img, cover = _bake(dict(P=P, UV=UV, Fc=Fc, fch=fch, tex=texs), LP, LI, LUV, W, H, int(p['samples']), log)
    log(f'ar: baked, coverage {cover:.2f}, {time.time() - t0:.0f} s')
    # assemble the wreck mesh with smooth normals shared across UV seams
    Pf = LP.astype(np.float32); I = LI.astype(np.uint32)
    _, w = np.unique(Pf, axis=0, return_inverse=True); w = w.ravel(); t = Pf[LI].astype(np.float64)
    fn = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]); accn = np.zeros((w.max() + 1, 3))
    for j in range(3): np.add.at(accn, w[LI[:, j]], fn)
    N = accn[w]; N = (N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12)).astype(np.float32)
    png = io.BytesIO(); Image.fromarray(img).save(png, 'PNG')
    wreck = dict(P=Pf.astype(np.float64), N=N, T=LUV.astype(np.float32), I=LI, mat=0, name='wreck')
    Jw = {'materials': [{'name': 'wreck', 'pbrMetallicRoughness': {'metallicFactor': 0, 'baseColorTexture': {'index': 0}}}],
          'textures': [{'source': 0, 'sampler': 0}], 'samplers': [{'magFilter': 9729, 'minFilter': 9987, 'wrapS': 33071, 'wrapT': 33071}],
          'images': [{'mimeType': 'image/png'}]}
    wreck_glb = os.path.join(work, 'ar-wreck.glb')
    glbio.write_chunks(wreck_glb, Jw, b'', [wreck], images=[png.getvalue()], mime='image/png')
    combined = os.path.join(work, 'ar-combined.glb'); e = os.path.join(work, 'ar-etc1s.glb')
    glbio.node_script('combine.mjs', src, wreck_glb, combined, p['min_faces'])
    subprocess.run([glbio.GT, 'etc1s', combined, e, '--quality', str(p['etc1s_quality'])], check=True, capture_output=True)
    subprocess.run([glbio.GT, 'draco', e, dst, '--quantization-volume', 'scene', '--quantize-position', str(p['quantize_position'])],
                   check=True, capture_output=True)
    # the extras keep their WebP/JPEG? ETC1S converted them all; make sure no stale WebP requirement is left
    Jd, Bd = glbio.parse(dst)
    if 'EXT_texture_webp' in json.dumps(Jd.get('extensionsUsed', [])) and 'EXT_texture_webp' not in json.dumps(Jd.get('textures', [])):
        for k in ('extensionsUsed', 'extensionsRequired'):
            if k in Jd: Jd[k] = [x for x in Jd[k] if x != 'EXT_texture_webp']
        glbio.write_glb(dst, Jd, Bd)
    for f in (merged, low, combined, e): os.path.exists(f) and os.remove(f)
    stats = dict(triangles_in=int(nin), triangles_wreck=int(len(LI)), atlas=[int(W), int(H)], coverage=round(cover, 3),
                 size_mb=round(os.path.getsize(dst) / 1e6, 2), seconds=round(time.time() - t0))
    log('ar: ' + ', '.join(f'{k} {v}' for k, v in stats.items()))
    return stats
