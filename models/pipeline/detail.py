"""Sharpen texture lightness and fill smooth (blurred) areas with real scan detail borrowed from detailed areas."""
import numpy as np
from scipy import ndimage
PATCH = 96
def hp_and_std(L, sig=4.0, win=10.0):
    hp = L - ndimage.gaussian_filter(L, sig)
    s = np.sqrt(np.maximum(ndimage.gaussian_filter(hp * hp, win), 0))
    return hp, s
def build_bank_mid(Ls, n_per=12, seed=2, P2=192):
    """Medium-scale band (about 1 to 5 cm) patches from well-textured areas."""
    rng = np.random.default_rng(seed); bank = []
    for L in Ls:
        m = ndimage.gaussian_filter(L, 3) - ndimage.gaussian_filter(L, 14)
        s = np.sqrt(ndimage.gaussian_filter(m * m, 24))
        lo, hi = np.percentile(s, [45, 92]); ok = (s > lo) & (s < hi)
        frac = ndimage.uniform_filter(ok.astype(np.float32), P2)
        for need in (0.85, 0.7, 0.55):
            ys, xs = np.nonzero(frac[P2//2:-P2//2, P2//2:-P2//2] > need)
            if len(ys) >= n_per: break
        if len(ys) == 0: continue
        for i in rng.choice(len(ys), min(n_per, len(ys)), replace=False):
            p = m[ys[i]:ys[i]+P2, xs[i]:xs[i]+P2]; sd = p.std()
            if sd > 1e-3 and np.abs(p).max() < 5 * sd: bank.append((p / sd).astype(np.float16))
    return np.stack(bank)
def rescale(bank, f):
    """Patches cut at one texture size, used at another (f = new size / bank size)."""
    if abs(f - 1) <= 0.05: return bank
    b = np.stack([ndimage.zoom(p.astype(np.float32), f, order=1) for p in bank])
    return (b / b.std(axis=(1, 2), keepdims=True)).astype(np.float16)
def build_bank(Ls, n_per=40, seed=1):
    """Ls: list of lightness images. Returns unit-std high-pass patches from well-textured areas."""
    rng = np.random.default_rng(seed); bank = []
    for L in Ls:
        hp, s = hp_and_std(L)
        lo, hi = np.percentile(s, [55, 85]); ok = (s > lo) & (s < hi)
        # require the whole patch to be in that band (keeps chart seams and blurred fills out)
        # most of the patch in that band (keeps chart seams and blurred fills out); relax until some qualify
        frac = ndimage.uniform_filter(ok.astype(np.float32), PATCH)
        for need in (0.99, 0.85, 0.7, 0.55):
            ys, xs = np.nonzero(frac[PATCH//2:-PATCH//2, PATCH//2:-PATCH//2] > need)
            if len(ys) >= n_per * 4: break
        if len(ys) == 0: continue
        for i in rng.choice(len(ys), min(n_per * 4, len(ys)), replace=False):
            y, x = ys[i], xs[i]
            p = hp[y:y+PATCH, x:x+PATCH]; sd = p.std()
            if sd < 1e-3 or np.abs(p).max() > 5 * sd: continue
            bank.append((p / sd).astype(np.float16))
    return np.stack(bank)
def synth(shape, bank, seed):
    """Unit-std detail field quilted from random, randomly turned bank patches with cosine feathering."""
    H, W = shape; P = bank.shape[1]; step = P // 2
    rng = np.random.default_rng(seed)
    w1 = np.sin(np.linspace(0, np.pi, P)) ** 2; w = np.outer(w1, w1).astype(np.float32)
    D = np.zeros((H + 2 * P, W + 2 * P), np.float32); WS = np.zeros_like(D)
    for y in range(-step, H, step):
        for x in range(-step, W, step):
            p = bank[rng.integers(len(bank))].astype(np.float32)
            p = np.rot90(p, rng.integers(4));
            if rng.random() < 0.5: p = p[:, ::-1]
            yy, xx = y + step, x + step
            D[yy:yy+P, xx:xx+P] += w * p; WS[yy:yy+P, xx:xx+P] += w * w
    D = D[step:step+H, step:step+W] / np.sqrt(np.maximum(WS[step:step+H, step:step+W], 1e-6))
    return D
def enhance(L, bank, seed, p):
    """L: lightness (0..100). Returns enhanced L."""
    # 1. sharpen: fine and medium unsharp masks, delta limited to stop halos
    d = p.get('sharp1', 0.7) * (L - ndimage.gaussian_filter(L, 1.0)) + p.get('sharp2', 0.35) * (L - ndimage.gaussian_filter(L, 3.5))
    lim = p.get('sharp_lim', 10.0); L = L + lim * np.tanh(d / lim)
    # 2. detail where the texture is smooth: top up local texture to the target strength
    hp, s = hp_and_std(L)
    tgt = p.get('detail_s', 5.0) * np.clip(L / 45, 0.35, 1.0)          # less grain in deep shadow
    amp = np.sqrt(np.maximum(tgt ** 2 - s ** 2, 0))
    amp = ndimage.gaussian_filter(amp, 6)
    D = synth(L.shape, bank, seed)
    L = L + p.get('detail_k', 1.0) * amp * D
    bm = p.get('_bank_mid')
    if bm is not None and p.get('detail_m', 0) > 0:          # 3. medium-scale variation for broad smooth faces
        m = ndimage.gaussian_filter(L, 3) - ndimage.gaussian_filter(L, 14)
        sm = np.sqrt(ndimage.gaussian_filter(m * m, 24))
        tgt = p['detail_m'] * np.clip(L / 45, 0.35, 1.0)
        am = ndimage.gaussian_filter(np.sqrt(np.maximum(tgt ** 2 - sm ** 2, 0)), 12)
        L = L + am * synth(L.shape, bm, seed + 7)
    return np.clip(L, 0, 100), amp

def normal_map(L, size, p):
    """Tangent-space normal map (glTF convention) from texture lightness: brighter reads as higher."""
    from PIL import Image
    Ls = np.asarray(Image.fromarray(L.astype(np.float32)).resize((size, size), Image.BILINEAR), np.float32)
    sc = size / 1024
    h = Ls - ndimage.gaussian_filter(Ls, p.get('normal_sig', 16) * sc)
    h = ndimage.gaussian_filter(h, 0.7 * sc)
    k = p.get('normal_k', 0.04)
    gx = ndimage.sobel(h, 1) / 8; gy = ndimage.sobel(h, 0) / 8      # per texel, gy along rows (down)
    n = np.stack([-k * gx, k * gy, np.ones_like(h)], -1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    return ((n * 0.5 + 0.5) * 255 + 0.5).astype(np.uint8)
