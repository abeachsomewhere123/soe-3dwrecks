import numpy as np
from PIL import Image, ImageDraw
L = np.load('L.npy')
def view(a, b, c, rng_a, rng_b, res, name, cmax, grid=1.0, mask=None, labels=('', '')):
    sel = (a > rng_a[0]) & (a < rng_a[1]) & (b > rng_b[0]) & (b < rng_b[1])
    if mask is not None: sel &= mask
    W, H = int((rng_a[1] - rng_a[0]) / res), int((rng_b[1] - rng_b[0]) / res)
    img = np.full((H, W), -9.0)
    ia = ((a[sel] - rng_a[0]) / res).astype(int); ib = (H - 1 - (b[sel] - rng_b[0]) / res).astype(int)
    np.maximum.at(img, (ib, ia), c[sel])
    t = np.clip(img / cmax, 0, 1); g = np.zeros((H, W, 3), np.uint8)
    g[..., 0] = t * 255; g[..., 1] = np.sqrt(t) * 210; g[..., 2] = (1 - t) * 170; g[img < -8] = 255
    im = Image.fromarray(g).resize((W * 2, H * 2), Image.NEAREST); d = ImageDraw.Draw(im)
    for m in np.arange(np.ceil(rng_a[0]), rng_a[1], grid):
        x = (m - rng_a[0]) / res * 2; d.line([(x, 0), (x, H * 2)], fill=(150, 150, 150)); d.text((x + 2, 2), f'{m:g}', fill=(0, 0, 0))
    for m in np.arange(np.ceil(rng_b[0]), rng_b[1], grid):
        y = (H - (m - rng_b[0]) / res) * 2; d.line([(0, y), (W * 2, y)], fill=(150, 150, 150)); d.text((2, y + 2), f'{m:g}', fill=(0, 0, 0))
    d.text((W, H * 2 - 14), labels[0], fill=(0, 0, 0)); d.text((4, H), labels[1], fill=(0, 0, 0))
    im.save(name)
# top: x = across, y = along (stern at the bottom like the overview: flip so along increases downward)
view(L[:, 1], -L[:, 0], L[:, 2], (-7, 5), (-40, -25), 0.03, 'b-top.png', 4.0, labels=('across', '-along'))
# side elevation: along vs height, only points across -5..1
view(L[:, 0], L[:, 2], -L[:, 1], (24, 40), (-0.5, 4.5), 0.03, 'b-side.png', 6.0, mask=(L[:, 1] > -6) & (L[:, 1] < 1), labels=('along', 'h'))
# end elevation: across vs height, only points along 27..37
view(L[:, 1], L[:, 2], L[:, 0], (-8, 6), (-0.5, 4.5), 0.03, 'b-end.png', 40.0, mask=(L[:, 0] > 27) & (L[:, 0] < 37), labels=('across', 'h'))
