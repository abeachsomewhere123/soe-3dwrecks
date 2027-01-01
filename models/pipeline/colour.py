"""Colour stage: underwater to in-air colour, then sharpening and borrowed detail for
blurred areas. One global fit over every texture, so the texture pages match.

Inputs it measures from the cleaned model:
  samples  pixels from every texture (the colour fit)
  rim      texels on faces near the scan's outer edge (the sand reference)
  rim mask per texture, faces near the edge, which are always coloured as sand
"""
import io, os
from concurrent.futures import ProcessPoolExecutor
import numpy as np, scipy.sparse as sp
from scipy.sparse.csgraph import dijkstra, connected_components
from scipy import ndimage
from PIL import Image, ImageDraw, ImageFilter
import glbio, look, detail

# The Batman's final settings (archive/batman-scan/col/args-J.txt).
DEFAULTS = dict(
    texture_size=3072, bank_size=3584, bank_n=30,   # detail patches are cut at bank_size, then scaled
    t_sand=(-1.3, 23), t_silt=(1, 21), t_rust=(8, 24), ridge=0.4, L0=4, L1=88, chroma=1.65, contrast=0.4,
    pivot_from_rim=1, shadow_g=0.5, warm_a=-2.5, warm_b=7, gamma=0.85, chroma_blur=1.2,
    t_fam_sand=(62, 2.5, 18), t_fam_rust=(52, 18, 29), sand_chroma=0.6, rim_mask=1,
    enhance=1, sharp1=0.7, sharp2=0.35, sharp_lim=10, detail_k=1, detail_s=4.5, detail_m=5.5,
    rim_band_m=2.5, mask_full_m=2.5, mask_zero_m=4.0,
)
_G = {}


def measure(src, p):
    """Samples, rim texels, rim masks and detail banks from the cleaned model."""
    J, BIN, chunks = glbio.read_chunks(src)
    chunks = [c for c in chunks if c['T'] is not None and c['img'] is not None]
    nimg = len(J['images'])
    samples, Ls = [], []
    bsz = int(p['bank_size'])
    for i in range(nimg):
        im = glbio.decode_image(glbio.image_bytes(J, BIN, i))
        a = np.asarray(im.resize((512, 512)), np.float32) / 255
        samples.append(a[a.max(2) > 0.03])
        A = np.asarray(im.resize((bsz, bsz), Image.LANCZOS), np.float32) / 255
        Ls.append(np.concatenate([look.to_lab(A[y:y + 512])[..., 0] for y in range(0, bsz, 512)]).astype(np.float32))
    S = np.vstack(samples)
    # distance of every face from the outer edge, over the welded mesh
    V = np.vstack([c['P'] for c in chunks]); T = np.vstack([c['T'] for c in chunks])
    off = np.cumsum([0] + [len(c['P']) for c in chunks])
    F = np.vstack([c['I'] + off[k] for k, c in enumerate(chunks)])
    Fimg = np.concatenate([np.full(len(c['I']), c['img']) for c in chunks])
    _, W = np.unique(np.round(V, 4), axis=0, return_inverse=True); W = W.ravel()
    Wv = np.zeros((W.max() + 1, 3)); Wv[W] = V
    WF = W[F]; e = np.sort(np.vstack([WF[:, [0, 1]], WF[:, [1, 2]], WF[:, [2, 0]]]), 1)
    u, cnt = np.unique(e, axis=0, return_counts=True); bl = u[cnt == 1]; bv = np.unique(bl)
    nl, lb = connected_components(sp.coo_matrix((np.ones(len(bl)), (bl[:, 0], bl[:, 1])), shape=(len(Wv),) * 2), directed=False)
    outer = bv[lb[bv] == np.bincount(lb[bv]).argmax()]
    E = np.vstack([WF[:, [0, 1]], WF[:, [1, 2]], WF[:, [2, 0]]]); w = np.linalg.norm(Wv[E[:, 0]] - Wv[E[:, 1]], axis=1)
    G = sp.coo_matrix((w, (E[:, 0], E[:, 1])), shape=(len(Wv),) * 2).tocsr(); G = G.maximum(G.T)
    d = dijkstra(G, indices=outer, min_only=True, limit=p['mask_zero_m'] + 2)[WF].mean(1)
    # rim texels: texture colour at the centre of faces in the rim band
    rng = np.random.default_rng(0)
    sel = np.where(d < p['rim_band_m'])[0]
    if len(sel) > 200000: sel = rng.choice(sel, 200000, replace=False)
    rim = []
    thumbs = {}
    for i in range(nimg):
        s = sel[Fimg[sel] == i]
        if not len(s): continue
        if i not in thumbs: thumbs[i] = np.asarray(glbio.decode_image(glbio.image_bytes(J, BIN, i)).resize((1024, 1024)), np.float32) / 255
        uv = T[F[s]].mean(1)
        x = np.clip((np.mod(uv[:, 0], 1) * 1024).astype(int), 0, 1023); y = np.clip((np.mod(uv[:, 1], 1) * 1024).astype(int), 0, 1023)
        rim.append(thumbs[i][y, x])
    rim = np.vstack(rim) if rim else None
    # per-texture masks of faces near the edge (1 within mask_full_m, 0 beyond mask_zero_m)
    t = np.clip((d - p['mask_full_m']) / (p['mask_zero_m'] - p['mask_full_m']), 0, 1); wface = 1 - t * t * (3 - 2 * t)
    masks = []
    for i in range(nimg):
        s = np.where((Fimg == i) & (wface > 0.02))[0]
        im = Image.new('L', (1024, 1024), 0); dr = ImageDraw.Draw(im)
        for f, tri in zip(s, T[F[s]] * 1024): dr.polygon([tuple(x) for x in tri], fill=int(wface[f] * 255))
        a = np.asarray(im, np.float32) / 255
        masks.append(ndimage.gaussian_filter(ndimage.grey_dilation(a, size=5), 1.5).astype(np.float16))
    f = int(p['texture_size']) / bsz
    bank = detail.rescale(detail.build_bank(Ls, n_per=int(p['bank_n'])), f); bank_mid = detail.rescale(detail.build_bank_mid(Ls), f)
    del Ls
    return dict(S=S, rim=rim, masks=masks, bank=bank, bank_mid=bank_mid, J=J, BIN=BIN,
                rim_fraction=float((d < p['rim_band_m']).mean()))


def _init(P, C, bank, bank_mid, masks, J, BIN):
    _G.update(P=P, C=C, bank=bank, bank_mid=bank_mid, masks=masks, J=J, BIN=BIN)


def _one(k):
    P, C = _G['P'], _G['C']; size = int(P['texture_size'])
    im = glbio.decode_image(glbio.image_bytes(_G['J'], _G['BIN'], k), size)
    A = np.asarray(im, np.float32) / 255
    rw = None
    if P.get('rim_mask'):
        rw = np.asarray(Image.fromarray(_G['masks'][k].astype(np.float32)).resize((size, size), Image.BILINEAR), np.float32)
    out = np.empty_like(A)
    for y in range(0, size, 512): out[y:y + 512] = look.apply(A[y:y + 512], P, C, None if rw is None else rw[y:y + 512])
    if P.get('enhance'):
        Lab = np.concatenate([look.to_lab(out[y:y + 512]) for y in range(0, size, 512)])
        P2 = dict(P); P2['_bank_mid'] = _G['bank_mid']
        Lab[..., 0], _ = detail.enhance(Lab[..., 0].astype(np.float32), _G['bank'], 1000 + k, P2)
        out = np.clip(np.concatenate([look.from_lab(Lab[y:y + 512]) for y in range(0, size, 512)]), 0, 1)
    I = Image.fromarray((out * 255 + 0.5).astype(np.uint8))
    cb = float(P.get('chroma_blur', 0))
    if cb > 0:
        y_, u_, v_ = I.convert('YCbCr').split()
        I = Image.merge('YCbCr', (y_, u_.filter(ImageFilter.GaussianBlur(cb)), v_.filter(ImageFilter.GaussianBlur(cb)))).convert('RGB')
    o = io.BytesIO(); I.save(o, 'JPEG', quality=95, subsampling=0); return o.getvalue()


def run(src, dst, cfg=None, log=print):
    p = dict(look.DEFAULT); p.update(DEFAULTS); p.update(cfg or {})
    for k, v in list(p.items()):
        if isinstance(v, list): p[k] = tuple(v)
    m = measure(src, p)
    log(f"colour: {len(m['S'])} samples, {0 if m['rim'] is None else len(m['rim'])} rim texels, "
        f"{len(m['bank'])}+{len(m['bank_mid'])} detail patches")
    P = dict(p); P['rim'] = m['rim']
    if m['rim'] is None: P.pop('pivot_from_rim', None)
    C = look.fit(m['S'], P); P.pop('rim', None)
    nimg = len(m['J']['images'])
    _init(P, C, m['bank'], m['bank_mid'], m['masks'], m['J'], m['BIN'])     # inherited by the forked workers
    import multiprocessing as mp
    with ProcessPoolExecutor(max(1, min(os.cpu_count() or 2, 6)), mp_context=mp.get_context('fork')) as ex:
        imgs = list(ex.map(_one, range(nimg)))
    glbio.replace_images(src, dst, imgs, 'image/jpeg')
    stats = dict(textures=nimg, size=int(p['texture_size']), rim_fraction=round(m['rim_fraction'], 3),
                 fit={k: (np.asarray(C[k]).round(2).tolist() if k in C else None) for k in ('map_check', 'pivot', 'fam_mean', 'fam_shift')})
    log(f'colour: wrote {nimg} textures at {p["texture_size"]} px')
    return stats
