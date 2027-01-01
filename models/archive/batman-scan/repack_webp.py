"""Re-encode a GLB's images as WebP (EXT_texture_webp, required). Usage: repack_webp.py in.glb out.glb quality"""
import sys, json, struct, io
from PIL import Image
from concurrent.futures import ProcessPoolExecutor
src, dst, q = sys.argv[1], sys.argv[2], int(sys.argv[3])
b = open(src, 'rb').read(); n = struct.unpack('<I', b[12:16])[0]; J = json.loads(b[20:20+n]); B = b[20+n+8:]
def view(i):
    bv = J['bufferViews'][i]; o = bv.get('byteOffset', 0); return B[o:o+bv['byteLength']]
def enc(data):
    o = io.BytesIO(); Image.open(io.BytesIO(data)).convert('RGB').save(o, 'WEBP', quality=q, method=6); return o.getvalue()
img_views = {im['bufferView'] for im in J['images']}
with ProcessPoolExecutor() as ex:
    webp = list(ex.map(enc, [view(im['bufferView']) for im in J['images']]))
blob = bytearray(); newviews = []; vmap = {}
for i, bv in enumerate(J['bufferViews']):
    if i in img_views: continue
    while len(blob) % 4: blob.append(0)
    nb = dict(bv); nb['byteOffset'] = len(blob); blob.extend(view(i)); vmap[i] = len(newviews); newviews.append(nb)
for a in J.get('accessors', []):
    if 'bufferView' in a: a['bufferView'] = vmap[a['bufferView']]
for m in J.get('meshes', []):
    for p in m['primitives']:
        d = p.get('extensions', {}).get('KHR_draco_mesh_compression')
        if d: d['bufferView'] = vmap[d['bufferView']]
for im, data in zip(J['images'], webp):
    while len(blob) % 4: blob.append(0)
    newviews.append({'buffer': 0, 'byteOffset': len(blob), 'byteLength': len(data)}); blob.extend(data)
    im['bufferView'] = len(newviews) - 1; im['mimeType'] = 'image/webp'
J['bufferViews'] = newviews
for t in J['textures']:
    s = t.pop('source'); t.setdefault('extensions', {})['EXT_texture_webp'] = {'source': s}
for k in ('extensionsUsed', 'extensionsRequired'):
    J[k] = sorted(set(J.get(k, [])) | {'EXT_texture_webp'})
while len(blob) % 4: blob.append(0)
J['buffers'] = [{'byteLength': len(blob)}]
js = json.dumps(J, separators=(',', ':')).encode(); js += b' ' * ((4 - len(js) % 4) % 4)
with open(dst, 'wb') as f:
    f.write(struct.pack('<III', 0x46546C67, 2, 12 + 8 + len(js) + 8 + len(blob)))
    f.write(struct.pack('<II', len(js), 0x4E4F534A)); f.write(js)
    f.write(struct.pack('<II', len(blob), 0x004E4942)); f.write(blob)
print(dst, round((28 + len(js) + len(blob)) / 1e6, 2), 'MB; images', round(sum(map(len, webp)) / 1e6, 2), 'MB')
