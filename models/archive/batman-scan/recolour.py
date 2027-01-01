"""Recolour (and optionally resize) a GLB's textures. Usage: recolour.py in.glb out.glb fmt quality size [k=v ...]"""
import sys, json, struct, io, numpy as np
from PIL import Image
from concurrent.futures import ProcessPoolExecutor
import look
src, dst, fmt, q, size = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5])
P = dict(look.DEFAULT); P.update({k: (tuple(map(float, v.split(','))) if ',' in v else float(v)) for k, v in (a.split('=') for a in sys.argv[6:])})
S = np.load('col/samples.npy')
if 'sand_lab' in P or 'pivot_from_rim' in P: P['rim'] = np.load('col/rim.npy')
if P.get('match_euro'): P['ref'] = np.load('euro/euro-samples.npy')
C = look.fit(S, P); P.pop('rim', None); P.pop('ref', None)
b = open(src, 'rb').read(); n = struct.unpack('<I', b[12:16])[0]; J = json.loads(b[20:20+n]); B = b[20+n+8:]
def view(i):
    bv = J['bufferViews'][i]; o = bv.get('byteOffset', 0); return B[o:o+bv['byteLength']]
def enc(job):
    k, data = job
    I = Image.open(io.BytesIO(data)).convert('RGB')
    if size and size != I.size[0]: I = I.resize((size, size), Image.LANCZOS)
    A = np.asarray(I, np.float32) / 255
    out = np.empty_like(A)
    rw = None
    if P.get('rim_mask'):
        m = np.load(f'col/rimmask{k:02d}.npy').astype(np.float32)
        rw = np.asarray(Image.fromarray(m).resize((A.shape[1], A.shape[0]), Image.BILINEAR), np.float32)
    for y in range(0, A.shape[0], 512): out[y:y+512] = look.apply(A[y:y+512], P, C, None if rw is None else rw[y:y+512])
    if P.get('enhance'):
        import detail
        bank = np.load('col/detail_bank.npy')
        Lab = np.concatenate([look.to_lab(out[y:y+512]) for y in range(0, out.shape[0], 512)])
        bscale = out.shape[0] / 3584                     # bank was cut at 3584 px
        if abs(bscale - 1) > 0.05:
            from scipy import ndimage as ndi
            bank = np.stack([ndi.zoom(p.astype(np.float32), bscale, order=1) for p in bank]); bank /= bank.std(axis=(1, 2), keepdims=True)
        bm = np.load('col/detail_bank_mid.npy')
        if abs(bscale - 1) > 0.05:
            bm = np.stack([ndi.zoom(p.astype(np.float32), bscale, order=1) for p in bm]); bm /= bm.std(axis=(1, 2), keepdims=True)
        P['_bank_mid'] = bm
        Lab[..., 0], _ = detail.enhance(Lab[..., 0].astype(np.float32), bank, 1000 + k, P)
        NRM = None
        if P.get('normal_size'):
            NRM = detail.normal_map(Lab[..., 0], int(P['normal_size']), P)
        out = np.concatenate([look.from_lab(Lab[y:y+512]) for y in range(0, out.shape[0], 512)])
        out = np.clip(out, 0, 1)
    I = Image.fromarray((out * 255 + 0.5).astype(np.uint8))
    CB = float(P.get('chroma_blur', 0))
    if CB > 0:   # soften colour speckle from the boosted red channel (lightness detail untouched)
        from PIL import ImageFilter
        y, cb, cr = I.convert('YCbCr').split()
        I = Image.merge('YCbCr', (y, cb.filter(ImageFilter.GaussianBlur(CB)), cr.filter(ImageFilter.GaussianBlur(CB)))).convert('RGB')
    o = io.BytesIO()
    if fmt == 'webp': I.save(o, 'WEBP', quality=q, method=6)
    else: I.save(o, 'JPEG', quality=q, optimize=True)
    nb = None
    if P.get('enhance') and P.get('normal_size'):
        n = io.BytesIO(); Image.fromarray(NRM).save(n, 'WEBP' if fmt == 'webp' else 'JPEG', quality=int(P.get('normal_q', 80)), **({'method': 6} if fmt == 'webp' else {}))
        nb = n.getvalue()
    return o.getvalue(), nb
imgv = {im['bufferView'] for im in J['images']}
if __name__ == '__main__':
    with ProcessPoolExecutor() as ex: imgs = list(ex.map(enc, [(k, view(im['bufferView'])) for k, im in enumerate(J['images'])]))
    blob = bytearray(); nv = []; vm = {}
    for i, bv in enumerate(J['bufferViews']):
        if i in imgv: continue
        while len(blob) % 4: blob.append(0)
        d = dict(bv); d['byteOffset'] = len(blob); blob.extend(view(i)); vm[i] = len(nv); nv.append(d)
    for a in J.get('accessors', []):
        if 'bufferView' in a: a['bufferView'] = vm[a['bufferView']]
    for m in J['meshes']:
        for p in m['primitives']:
            dr = p.get('extensions', {}).get('KHR_draco_mesh_compression')
            if dr: dr['bufferView'] = vm[dr['bufferView']]
    nimgs = [x[1] for x in imgs]; imgs = [x[0] for x in imgs]
    if nimgs[0] is not None:
        nI = len(J['images'])
        for k, m in enumerate(J['materials']):
            src = J['textures'][m['pbrMetallicRoughness']['baseColorTexture']['index']]['source']
            J['textures'].append({'source': nI + src}); m['normalTexture'] = {'index': len(J['textures']) - 1, 'scale': float(P.get('normal_scale', 1.0))}
        J['images'] += [{} for _ in nimgs]; imgs = imgs + nimgs
    for im, data in zip(J['images'], imgs):
        while len(blob) % 4: blob.append(0)
        nv.append({'buffer': 0, 'byteOffset': len(blob), 'byteLength': len(data)}); blob.extend(data)
        im['bufferView'] = len(nv) - 1; im['mimeType'] = 'image/webp' if fmt == 'webp' else 'image/jpeg'
    J['bufferViews'] = nv
    if fmt == 'webp':
        for t in J['textures']:
            if 'source' in t: s = t.pop('source'); t.setdefault('extensions', {})['EXT_texture_webp'] = {'source': s}
        for k in ('extensionsUsed', 'extensionsRequired'): J[k] = sorted(set(J.get(k, [])) | {'EXT_texture_webp'})
    while len(blob) % 4: blob.append(0)
    J['buffers'] = [{'byteLength': len(blob)}]
    js = json.dumps(J, separators=(',', ':')).encode(); js += b' ' * ((4 - len(js) % 4) % 4)
    with open(dst, 'wb') as f:
        f.write(struct.pack('<III', 0x46546C67, 2, 28 + len(js) + len(blob)))
        f.write(struct.pack('<II', len(js), 0x4E4F534A)); f.write(js)
        f.write(struct.pack('<II', len(blob), 0x004E4942)); f.write(blob)
    print(dst, round((28 + len(js) + len(blob)) / 1e6, 2), 'MB', {k: C.get(k) for k in ('map_check', 'gamma', 'shift', 'rim_check', 'pivot', 'fam_mean', 'fam_shift')})
