"""Underwater -> in-air colour in CIE Lab (from the Batman, archive/batman-scan/look.py).
The blue-green cast is measured per brightness level over all textures together and
removed there, then a daylight warmth, chroma lift and levels are applied. One global
fit, so the 21 texture tiles stay consistent."""
import numpy as np
M = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]], np.float32)
Mi = np.linalg.inv(M).astype(np.float32); WP = np.array([0.95047, 1.0, 1.08883], np.float32)
def to_lab(A):
    lin = np.where(A <= 0.04045, A / 12.92, ((A + 0.055) / 1.055) ** 2.4)
    X = lin @ M.T / WP
    f = np.where(X > 0.008856, np.cbrt(X), 7.787 * X + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)
def from_lab(L):
    fy = (L[..., 0] + 16) / 116; fx = fy + L[..., 1] / 500; fz = fy - L[..., 2] / 200
    f = np.stack([fx, fy, fz], -1)
    X = np.where(f > 0.2069, f ** 3, (f - 16 / 116) / 7.787) * WP
    lin = (X @ Mi.T).clip(0, 1)
    return np.where(lin <= 0.0031308, lin * 12.92, 1.055 * lin ** (1 / 2.4) - 0.055).clip(0, 1)
BINS = np.linspace(0, 100, 41)
def fit(S, p):
    Lab = to_lab(S.astype(np.float32)); L = Lab[:, 0]
    c = {}
    idx = np.clip(np.digitize(L, BINS) - 1, 0, len(BINS) - 2)
    ctr = (BINS[:-1] + BINS[1:]) / 2; aa = np.full(len(ctr), np.nan); bb = aa.copy()
    for i in range(len(ctr)):
        s = idx == i
        if s.sum() > 200: aa[i] = np.median(Lab[s, 1]); bb[i] = np.median(Lab[s, 2])
    ok = ~np.isnan(aa)
    c['ctr'] = ctr[ok]; c['a'] = aa[ok]; c['b'] = bb[ok]
    c['Llo'] = np.percentile(L, p['black_pct']); c['Lhi'] = np.percentile(L, p['white_pct'])
    # remap the three colour families (after removing the per-lightness cast) to in-air targets:
    # bright cyan (sand/shell) -> pale sand, blue (silt) -> grey-brown, violet (growth/rust) -> rust-brown
    from scipy.cluster.vq import kmeans2
    m = L > 35
    ab = np.stack([Lab[m, 1] - np.interp(L[m], c['ctr'], c['a']), Lab[m, 2] - np.interp(L[m], c['ctr'], c['b'])], -1)
    raw = Lab[m, 1:]
    cent, lab = kmeans2(raw, 3, seed=1, minit='++')
    X = np.array([ab[lab == k].mean(0) for k in range(3)]); w = np.array([(lab == k).mean() for k in range(3)])
    Lk = np.array([L[m][lab == k].mean() for k in range(3)])
    # order: by raw a (most negative a = cyan), then violet = most negative b
    cy = int(np.argmin(cent[:, 0])); vi = int(np.argmin(cent[:, 1])); bl = 3 - cy - vi
    c['raw_cent'] = cent; c['fam_of'] = np.array([0, 0, 0]); c['fam_of'][vi] = 1   # 0 sand family, 1 rust family
    Y = np.zeros((3, 2)); Y[cy] = p['t_sand']; Y[bl] = p['t_silt']; Y[vi] = p['t_rust']
    lam, s0 = p['ridge'], p['chroma']
    # least squares for A (2x2) and t with ridge toward s0*I
    Xh = np.c_[X, np.ones(3)]
    Wm = np.diag(w)
    R = np.diag([lam, lam, 1e-6])
    prior = np.vstack([s0 * np.eye(2), np.zeros((1, 2))])
    sol = np.linalg.solve(Xh.T @ Wm @ Xh + R, Xh.T @ Wm @ Y + R @ prior)
    c['A'] = sol[:2].T; c['t'] = sol[2]
    c['map_check'] = (X @ c['A'].T + c['t']).round(1).tolist()
    c['shift'] = np.zeros(2)
    if p.get('rim') is not None and p.get('pivot_from_rim'):
        Lr = np.median(to_lab(p['rim'].astype(np.float32))[:, 0])
        p['pivot'] = float(np.clip((Lr - c['Llo']) / (c['Lhi'] - c['Llo']), 0.05, 0.95)); c['pivot'] = p['pivot']
    if p.get('rim') is not None and p.get('sand_lab') is not None:
        rim = p['rim'].astype(np.float32)[:, None, :]; tgt = np.array(p['sand_lab'])
        lo, hi = 0.3, 1.5                      # solve the mid-tone lift so rim sand hits the target lightness
        for _ in range(30):
            g = (lo + hi) / 2; p['gamma'] = g
            Lr = np.median(to_lab(apply(rim, p, c)[:, 0])[:, 0])
            if Lr < tgt[0]: hi = g
            else: lo = g
        lab = to_lab(apply(rim, p, c)[:, 0])
        c['shift'] = tgt[1:] - np.median(lab[:, 1:], 0)
        c['gamma'] = p['gamma']
        c['rim_check'] = np.median(to_lab(apply(rim, p, c)[:, 0]), 0).round(1).tolist()
    if p.get('t_fam_sand') is not None:      # move each colour family's average to a reference colour
        Lin = to_lab(S.astype(np.float32)); out = to_lab(apply(S.astype(np.float32)[:, None, :], p, c)[:, 0])
        d2 = ((Lin[:, None, 1:] - c['raw_cent']) ** 2).sum(-1)
        wk = np.exp(-d2 / (2 * p.get('fam_sigma', 7.0) ** 2)); wk /= wk.sum(-1, keepdims=True) + 1e-9
        wr = (wk * (c['fam_of'] == 1)).sum(-1); m_ = out[:, 0] > 30
        fm = np.array([np.average(out[m_], axis=0, weights=(1 - wr)[m_]), np.average(out[m_], axis=0, weights=wr[m_])])
        c['fam_mean'] = fm
        c['fam_shift'] = np.array([p['t_fam_sand'], p['t_fam_rust']]) - fm
    if p.get('ref') is not None:            # match hue/chroma/lightness spread to a reference model
        q = np.linspace(0.5, 99.5, 100)
        Lb = to_lab(apply(S.astype(np.float32)[:, None, :], p, c)[:, 0]); Le = to_lab(p['ref'].astype(np.float32))
        def hc(L_):
            ch = np.hypot(L_[:, 1], L_[:, 2]); m_ = ch > 6
            return np.degrees(np.arctan2(L_[m_, 2], L_[m_, 1])), ch
        hb, cb_ = hc(Lb); he, ce = hc(Le)
        c['xfer'] = dict(h_src=np.percentile(hb, q), h_dst=np.percentile(he, q), c_src=np.percentile(cb_, q), c_dst=np.percentile(ce, q),
                         L_src=np.percentile(Lb[:, 0], q), L_dst=np.percentile(Le[:, 0], q), k_h=p.get('k_h', 1.0), k_c=p.get('k_c', 0.7), k_L=p.get('k_L', 0.5))
    return c
def apply(A, p, c, rim_w=None):
    Lab = to_lab(A.astype(np.float32)); L = Lab[..., 0]
    ca = np.interp(L, c['ctr'], c['a']); cb = np.interp(L, c['ctr'], c['b'])
    a0 = Lab[..., 1] - ca; b0 = Lab[..., 2] - cb
    A_ = c['A']; w0 = np.clip((L - 15) / 30, 0, 1)        # full remap from mid-tones up; shadows keep the plain cast removal
    a = (A_[0, 0] * a0 + A_[0, 1] * b0 + c['t'][0]) * w0 + a0 * p['chroma'] * (1 - w0)
    b = (A_[1, 0] * a0 + A_[1, 1] * b0 + c['t'][1]) * w0 + b0 * p['chroma'] * (1 - w0)
    # levels and a gentle S-curve on lightness
    t = ((L - c['Llo']) / (c['Lhi'] - c['Llo'])).clip(0, 1)
    t = t ** p.get('gamma', 1.0)                               # <1 lifts the mid-tones
    piv = p.get('pivot', 0)
    if piv > 0:                                                # lift only tones darker than the pivot (rim sand)
        g = p.get('shadow_g', 1.0); lo_ = t < piv
        t = np.where(lo_, piv * (np.clip(t, 0, None) / piv) ** g, t)
    t = t + p['contrast'] * t * (1 - t) * (2 * t - 1) * -1      # >0 adds contrast
    Ln = p['L0'] + t * (p['L1'] - p['L0'])
    # daylight warmth, fading out in the shadows
    w = np.clip(Ln / 60, 0, 1)
    a = a + (p['warm_a'] + c['shift'][0]) * w; b = b + (p['warm_b'] + c['shift'][1]) * w
    fs = c.get('fam_shift')
    if fs is not None:
        d2 = ((Lab[..., None, 1:] - c['raw_cent']) ** 2).sum(-1)           # distance to raw clusters
        wk = np.exp(-d2 / (2 * p.get('fam_sigma', 7.0) ** 2)); wk /= wk.sum(-1, keepdims=True) + 1e-9
        wr = (wk * (c['fam_of'] == 1)).sum(-1)
        if rim_w is not None: wr = wr * (1 - rim_w)        # edge of the scan: always sand
        wsand = 1 - wr
        fade = np.clip((Ln - 18) / 22, 0, 1)                                 # leave the deep shadows alone
        Ln = Ln + fade * (wsand * fs[0, 0] + wr * fs[1, 0])
        a = a + fade * (wsand * fs[0, 1] + wr * fs[1, 1])
        b = b + fade * (wsand * fs[0, 2] + wr * fs[1, 2])
        k = p.get('sand_chroma', 1.0); mean_a, mean_b = c['fam_mean'][0, 1] + fs[0, 1], c['fam_mean'][0, 2] + fs[0, 2]
        a = a + fade * wsand * (k - 1) * (a - mean_a); b = b + fade * wsand * (k - 1) * (b - mean_b)
    x = c.get('xfer')
    if x is not None:
        ch = np.hypot(a, b); h = np.degrees(np.arctan2(b, a))
        h2 = np.interp(h, x['h_src'], x['h_dst'])
        ch2 = np.interp(ch, x['c_src'], x['c_dst']); ch = ch + x['k_c'] * (ch2 - ch)
        # fade the hue remap out for near-neutral pixels (their hue is noise)
        wt = np.clip(ch / 6, 0, 1); h = h + x['k_h'] * wt * (h2 - h)
        Ln = Ln + x['k_L'] * (np.interp(Ln, x['L_src'], x['L_dst']) - Ln)
        a = ch * np.cos(np.radians(h)); b = ch * np.sin(np.radians(h))
    return from_lab(np.stack([Ln, a, b], -1))
DEFAULT = dict(black_pct=0.5, white_pct=99.7, L0=4.0, L1=94.0, contrast=0.35, chroma=1.25, warm_a=0.0, warm_b=0.0, ridge=0.15,
               t_sand=(2.0, 10.0), t_silt=(4.0, 14.0), t_rust=(14.0, 17.0))
