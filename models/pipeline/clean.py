"""Clean a photogrammetry scan: level frame, trim the curled and stretched rim, drop loose
fragments, remove ears and pinch points, fill holes, ease the upturned rim onto the seabed
and smooth the outline. Ported from the Batman clean-up (archive/batman-scan/clean_b.py).

All the geometry work is done in a levelled frame (seabed plane horizontal, y up). The
result is written back in the file's own coordinates unless cfg['level'] is true.
"""
import re
from collections import defaultdict
import numpy as np, scipy.sparse as sp
from scipy.sparse.csgraph import connected_components, dijkstra
from scipy.spatial import cKDTree
from scipy import ndimage
import glbio

DEFAULTS = dict(
    level=False,          # write the levelled frame (seabed at y = 0) instead of the file's own coordinates
    steep_ny=0.25,        # rim faces steeper than this (normal y) and stretched are trimmed
    stretch=0.15,         # metres: longest edge of a stretched rim triangle
    rim_zone=4.0,         # never trim further than this from the original edge
    min_piece=5000,       # faces: smaller loose pieces are dropped
    flat_d=3.0,           # metres from the edge over which the rim is eased onto the seabed
    smooth_it=15,         # outline smoothing passes
    open_r=0.0,           # metres: shave outline fringes narrower than about twice this (0 = off)
    weld_decimals=4,      # weld vertices equal to 0.1 mm
    keep=r'(?i)diver|prop|marker',   # chunks whose name matches pass through untouched
)


def seabed_frame(P, F):
    """Centre c, rotation R (rows: x, up, z of the levelled frame) and plane fit stats."""
    c = P.mean(0); X = P - c
    w, vec = np.linalg.eigh(np.cov(X[::max(1, len(X) // 400000)].T))
    up = vec[:, 0]
    tri = P[F]; fn = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    if (fn @ up).sum() < 0: up = -up
    # refine with the lowest point in each 4 m cell (seabed), robust plane
    long_ = vec[:, 2] - up * (vec[:, 2] @ up); long_ /= np.linalg.norm(long_); mid = np.cross(up, long_)
    Q = np.c_[X @ long_, X @ mid, X @ up]
    key = np.floor((Q[:, 0] - Q[:, 0].min()) / 4).astype(np.int64) * 100000 + np.floor((Q[:, 1] - Q[:, 1].min()) / 4).astype(np.int64)
    order = np.lexsort((Q[:, 2], key)); k = key[order]
    low = order[np.r_[0, np.nonzero(np.diff(k))[0] + 1]]; q = Q[low]
    A = np.c_[q[:, 0], q[:, 1], np.ones(len(q))]
    for _ in range(4):
        co = np.linalg.lstsq(A, q[:, 2], rcond=None)[0]; r = q[:, 2] - A @ co
        ok = np.abs(r) < 2.5 * np.median(np.abs(r)) + 1e-9; A, q = A[ok], q[ok]
    co = np.linalg.lstsq(A, q[:, 2], rcond=None)[0]
    n = np.array([-co[0], -co[1], 1.0]); n /= np.linalg.norm(n)
    up2 = n[0] * long_ + n[1] * mid + n[2] * up
    # keep the heading: the levelled x axis stays as close to the file's x as possible
    fx = np.array([1.0, 0, 0]); x = fx - up2 * (fx @ up2)
    if np.linalg.norm(x) < 1e-3: x = long_ - up2 * (long_ @ up2)
    x /= np.linalg.norm(x); z = np.cross(x, up2)
    R = np.vstack([x, up2, z])
    # seabed height (median of the lowest point per 4 m cell), so the levelled frame has the seabed at y = 0
    Y = X @ up2; Hx, Hz = X @ x, X @ z
    key = np.floor((Hx - Hx.min()) / 4).astype(np.int64) * 100000 + np.floor((Hz - Hz.min()) / 4).astype(np.int64)
    order = np.lexsort((Y, key)); k = key[order]
    y0 = float(np.median(Y[order[np.r_[0, np.nonzero(np.diff(k))[0] + 1]]]))
    tilt = float(np.degrees(np.arccos(np.clip(abs(up2[1]), 0, 1))))
    return dict(c=c, R=R, y0=y0, tilt_deg=tilt, up=up2.tolist())


def run(src, dst, cfg=None, log=print):
    p = dict(DEFAULTS); p.update(cfg or {})
    J, BIN, allch = glbio.read_chunks(src)
    keep_re = re.compile(p['keep']) if p['keep'] else None
    passthru = [c for c in allch if c['T'] is None or (keep_re and keep_re.search(c['name'] or ''))]
    chunks = [c for c in allch if c not in passthru]
    for c in chunks:
        if c['N'] is None: c['N'] = np.zeros_like(c['P'], dtype=np.float32) + [0, 1, 0]
    nf0 = sum(len(c['I']) for c in chunks)
    log(f'clean: {len(chunks)} scan chunks, {nf0} faces; {len(passthru)} passed through')

    V0 = np.vstack([c['P'] for c in chunks]); off = np.cumsum([0] + [len(c['P']) for c in chunks])
    F = np.vstack([c['I'] + off[k] for k, c in enumerate(chunks)])
    fr = seabed_frame(V0, F); R, c0 = fr['R'], fr['c']
    V = (V0 - c0) @ R.T; V[:, 1] -= fr['y0']            # levelled working frame
    NV = np.vstack([c['N'] for c in chunks]) @ R.T.astype(np.float32)
    TV = np.vstack([c['T'] for c in chunks])
    vchunk = np.concatenate([np.full(len(c['P']), k) for k, c in enumerate(chunks)])
    fchunk = np.concatenate([np.full(len(c['I']), k) for k, c in enumerate(chunks)])
    _, W = np.unique(np.round(V, p['weld_decimals']), axis=0, return_inverse=True); W = W.ravel()
    Wv = np.zeros((W.max() + 1, 3)); Wv[W] = V
    keep = np.ones(len(F), bool)
    stats = dict(faces_in=int(nf0), tilt_deg=round(fr['tilt_deg'], 2), up=[round(x, 4) for x in fr['up']])

    def topo(mask):
        WF = W[F[mask]]
        e = np.sort(np.vstack([WF[:, [0, 1]], WF[:, [1, 2]], WF[:, [2, 0]]]), axis=1)
        u, inv, cnt = np.unique(e, axis=0, return_inverse=True, return_counts=True)
        return WF, u, inv.ravel(), cnt

    def face_graph(mask):
        WF, u, inv, cnt = topo(mask)
        nf = len(WF); fid = np.tile(np.arange(nf), 3)
        order = np.argsort(inv, kind='stable'); s_inv = inv[order]; s_f = fid[order]
        same = s_inv[1:] == s_inv[:-1]; a, b = s_f[:-1][same], s_f[1:][same]
        G = sp.coo_matrix((np.ones(len(a)), (a, b)), shape=(nf, nf)).tocsr()
        return G.maximum(G.T), WF, u, inv, cnt

    def outer_loop(u, cnt):
        bl = u[cnt == 1]; bv = np.unique(bl)
        nl, lb = connected_components(sp.coo_matrix((np.ones(len(bl)), (bl[:, 0], bl[:, 1])), shape=(len(Wv),) * 2), directed=False)
        return bl, bv[lb[bv] == np.bincount(lb[bv]).argmax()]

    P = Wv[W[F]]
    fn = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]); fn /= np.linalg.norm(fn, axis=1, keepdims=True) + 1e-12
    el = np.linalg.norm(P - np.roll(P, 1, axis=1), axis=2).max(1)
    cent = P.mean(1)

    # distance from the original outer edge (limits the trim to the rim zone)
    WF0, u0, inv0, cnt0 = topo(keep)
    _, outer0 = outer_loop(u0, cnt0)
    E = np.vstack([WF0[:, [0, 1]], WF0[:, [1, 2]], WF0[:, [2, 0]]]); w = np.linalg.norm(Wv[E[:, 0]] - Wv[E[:, 1]], axis=1)
    Gv = sp.coo_matrix((w, (E[:, 0], E[:, 1])), shape=(len(Wv),) * 2).tocsr(); Gv = Gv.maximum(Gv.T)
    d0 = dijkstra(Gv, indices=outer0, min_only=True, limit=p['rim_zone'] + 1)[W[F]].min(1)

    # trim the rim, iterating as the edge moves in
    trimmed = 0
    for it in range(12):
        G, WF, u, inv, cnt = face_graph(keep)
        idx = np.where(keep)[0]
        _, outer = outer_loop(u, cnt)
        bad = (((fn[idx, 1] < p['steep_ny']) & (el[idx] > p['stretch'])) | (fn[idx, 1] < 0.0)) & (d0[idx] < p['rim_zone'])
        on_edge = np.isin(WF, outer).any(1) & bad
        if not on_edge.any(): break
        bi = np.where(bad)[0]; seeds = np.where(on_edge[bi])[0]
        nc, cl = connected_components(G[bad][:, bad], directed=False)
        remove = idx[bi[np.isin(cl, np.unique(cl[seeds]))]]
        keep[remove] = False; trimmed += len(remove)
        if len(remove) < 50: break
    stats['rim_trimmed'] = int(trimmed)

    if p['open_r'] > 0:
        GRID = 0.05; kc = cent[keep][:, [0, 2]]
        lo = kc.min(0) - 2; ij = np.floor((kc - lo) / GRID).astype(int)
        mask = np.zeros(ij.max(0) + int(4 / GRID), bool)
        Pk = Wv[W[F[keep]]][:, :, [0, 2]]
        for pts in (Pk[:, 0], Pk[:, 1], Pk[:, 2], Pk.mean(1)):
            q = np.floor((pts - lo) / GRID).astype(int); mask[q[:, 0], q[:, 1]] = True
        mask = ndimage.binary_fill_holes(ndimage.binary_closing(mask, iterations=2))
        r = int(round(p['open_r'] / GRID)); yy, xx = np.mgrid[-r:r + 1, -r:r + 1]
        inside = ndimage.binary_opening(mask, structure=xx ** 2 + yy ** 2 <= r * r)[ij[:, 0], ij[:, 1]]
        shave = np.where(keep)[0][(~inside) & (d0[keep] < p['rim_zone'])]; keep[shave] = False
        stats['outline_shaved'] = int(len(shave))

    # loose pieces
    G, WF, u, inv, cnt = face_graph(keep)
    nc, cl = connected_components(G, directed=False)
    sizes = np.bincount(cl); idx = np.where(keep)[0]
    drop = idx[sizes[cl] < p['min_piece']]; keep[drop] = False
    stats['pieces_in'] = int(nc); stats['fragment_faces_dropped'] = int(len(drop))

    # ears and pinch points
    for _ in range(4):
        WF, u, inv, cnt = topo(keep); be = (cnt[inv] == 1).reshape(3, -1).sum(0)
        ears = np.where(keep)[0][be >= 2]
        if not len(ears): break
        keep[ears] = False
    for _ in range(20):
        WF, u, inv, cnt = topo(keep); bl = u[cnt == 1]
        pinch = np.where(np.bincount(bl.ravel(), minlength=len(Wv)) > 2)[0]
        if not len(pinch): break
        keep[np.where(keep)[0][np.isin(WF, pinch).any(1)]] = False
        WF, u, inv, cnt = topo(keep); be = (cnt[inv] == 1).reshape(3, -1).sum(0)
        keep[np.where(keep)[0][be >= 2]] = False

    # holes: every boundary loop except the outer edge
    WF, u, inv, cnt = topo(keep)
    fe = np.stack([WF[:, [0, 1]], WF[:, [1, 2]], WF[:, [2, 0]]], 0).reshape(-1, 2)
    isb = cnt[inv] == 1; de = fe[isb]; fidx = np.tile(np.where(keep)[0], 3)[isb]
    nxt = {int(a): (int(b), int(f)) for (a, b), f in zip(de, fidx)}
    seen = set(); loops = []
    for a0 in list(nxt):
        if a0 in seen: continue
        loop = []; a = a0
        while a not in seen and a in nxt:
            seen.add(a); b, f = nxt[a]; loop.append((a, f)); a = b
        if len(loop) >= 3: loops.append(loop)
    spans = [np.ptp(Wv[[a for a, _ in L]][:, [0, 2]], axis=0).max() for L in loops]
    outer_i = int(np.argmax(spans)) if spans else -1
    holes = [s for i, s in enumerate(spans) if i != outer_i]
    stats['holes_filled'] = len(holes); stats['largest_hole_m'] = round(float(max(holes or [0])), 2)
    wv_chunk = defaultdict(dict)
    for o, wi, k in zip(range(len(V)), W, vchunk): wv_chunk[int(wi)].setdefault(int(k), o)
    newF, newV, newN, newT, newC = [], [], [], [], []; nextv = len(V)
    def getv(o): return V[o] if o < len(V) else newV[o - len(V)]
    for i, L in enumerate(loops):
        if i == outer_i: continue
        ws = [a for a, _ in L]; fs = [f for _, f in L]
        k = int(np.bincount(fchunk[fs]).argmax()); have = [wv_chunk[a].get(k) for a in ws]; ids = []
        for a, o in zip(ws, have):
            if o is None:
                cand = [h for h in have if h is not None]
                near = min(cand, key=lambda h: np.linalg.norm(V[h] - Wv[a])) if cand else wv_chunk[a][next(iter(wv_chunk[a]))]
                o = nextv; nextv += 1; newV.append(Wv[a]); newN.append(NV[near]); newT.append(TV[near]); newC.append(k)
            ids.append(o)
        pts = np.array([getv(o) for o in ids])
        uvs = np.array([TV[o] if o < len(V) else newT[o - len(V)] for o in ids])
        nrm = np.array([NV[o] if o < len(V) else newN[o - len(V)] for o in ids]).mean(0)
        cidx = nextv; nextv += 1
        newV.append(pts.mean(0)); newN.append(nrm / (np.linalg.norm(nrm) + 1e-9)); newT.append(uvs.mean(0)); newC.append(k)
        for j in range(len(ids)): newF.append((ids[(j + 1) % len(ids)], ids[j], cidx))
    newF = np.array(newF, np.int64).reshape(-1, 3)

    # ease the upturned rim onto the local seabed
    WF, u, inv, cnt = topo(keep); used = np.unique(WF)
    WE = np.vstack([WF[:, [0, 1]], WF[:, [1, 2]], WF[:, [2, 0]]]); ww = np.linalg.norm(Wv[WE[:, 0]] - Wv[WE[:, 1]], axis=1)
    Gk = sp.coo_matrix((ww, (WE[:, 0], WE[:, 1])), shape=(len(Wv),) * 2).tocsr(); Gk = Gk.maximum(Gk.T)
    bl, outer = outer_loop(u, cnt)
    dv = dijkstra(Gk, indices=outer, min_only=True, limit=p['flat_d'] + 5)
    FD = p['flat_d']
    rim = used[dv[used] < FD]; inner = used[(dv[used] >= FD) & (dv[used] < FD + 3.0)]
    if len(rim) and len(inner) > 30:
        tin = cKDTree(Wv[inner][:, [0, 2]])
        cells = np.unique(np.floor(Wv[rim][:, [0, 2]] / 0.5).astype(int), axis=0); cc = (cells + 0.5) * 0.5
        target = np.full(len(cells), np.nan)
        for i, c in enumerate(cc):
            nb = tin.query_ball_point(c, 5.0)
            if len(nb) < 30: continue
            q = Wv[inner[nb]]; A = np.c_[q[:, 0] - c[0], q[:, 2] - c[1], np.ones(len(q))]
            co = np.linalg.lstsq(A, q[:, 1], rcond=None)[0]
            for _ in range(3):
                ok = (q[:, 1] - A @ co) < 0.25
                if ok.sum() < 20: break
                co = np.linalg.lstsq(A[ok], q[ok, 1], rcond=None)[0]
            target[i] = co[2]
        okc = ~np.isnan(target)
        if okc.sum() >= 4:
            dd, jj = cKDTree(cc[okc]).query(Wv[rim][:, [0, 2]], k=4)
            wgt = 1 / (dd + 0.05); ty = (target[okc][jj] * wgt).sum(1) / wgt.sum(1)
            t = np.clip(1 - dv[rim] / FD, 0, 1); t = t * t * (3 - 2 * t)
            before = Wv[rim, 1].copy(); Wv[rim, 1] = before + t * (ty - before)
            stats['rim_eased_mean_m'] = round(float(np.abs(Wv[rim, 1] - before).mean()), 3)

    # smooth the outline in plan (edge vertices only)
    nbr = {}
    for a, b in bl: nbr.setdefault(int(a), []).append(int(b)); nbr.setdefault(int(b), []).append(int(a))
    ring = np.array([a for a in outer if len(nbr.get(int(a), [])) == 2], dtype=np.int64)
    if len(ring):
        na = np.array([nbr[int(a)][0] for a in ring]); nb_ = np.array([nbr[int(a)][1] for a in ring])
        for _ in range(int(p['smooth_it'])):
            mid = (Wv[na] + Wv[nb_]) / 2
            Wv[ring, 0] += 0.5 * (mid[:, 0] - Wv[ring, 0]); Wv[ring, 2] += 0.5 * (mid[:, 2] - Wv[ring, 2])
    V = Wv[W].copy()
    P2 = Wv[W[F]]; n2 = np.cross(P2[:, 1] - P2[:, 0], P2[:, 2] - P2[:, 0])
    flip = keep & (n2[:, 1] < 0) & (fn[:, 1] > 0.2); keep[flip] = False

    # back to file coordinates (or keep levelled)
    allV = np.vstack([V] + ([np.array(newV)] if len(newV) else []))
    allN = np.vstack([NV] + ([np.array(newN, np.float32)] if len(newN) else []))
    allT = np.vstack([TV] + ([np.array(newT, np.float32)] if len(newT) else []))
    allC = np.concatenate([vchunk, np.array(newC, int)])
    if not p['level']:
        allV = allV.copy(); allV[:, 1] += fr['y0']; allV = allV @ R + c0; allN = allN @ R.astype(np.float32)
    Fk = np.vstack([F[keep], newF]); Ck = np.concatenate([fchunk[keep], allC[newF[:, 2]] if len(newF) else np.zeros(0, int)]).astype(int)
    out = []
    for k, ch in enumerate(chunks):
        out.append(dict(P=allV, N=allN, T=allT, I=Fk[Ck == k], mat=ch['mat'], name=ch['name']))
    for ch in passthru:
        q = dict(ch)
        if p['level']:
            q['P'] = (ch['P'] - c0) @ R.T; q['P'][:, 1] -= fr['y0']
            if ch['N'] is not None: q['N'] = ch['N'] @ R.T.astype(np.float32)
        out.append(q)
    glbio.write_chunks(dst, J, BIN, out)
    stats['faces_out'] = int(len(Fk)); stats['levelled_output'] = bool(p['level'])
    stats['frame'] = dict(centre=c0.round(4).tolist(), R=R.round(6).tolist(), seabed_y=round(float(fr['y0']), 4))
    log('clean: ' + ', '.join(f'{k} {v}' for k, v in stats.items() if k != 'frame'))
    return stats
