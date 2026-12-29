# Re-expose baked atlases: linear gain with a soft shoulder, back to sRGB,
# and repack the GLB with the new images.  python3 expose.py in.glb out.glb gain
import sys, json, struct, io, numpy as np
from PIL import Image
src, dst, gain = sys.argv[1], sys.argv[2], float(sys.argv[3])
d = open(src, 'rb').read()
jl = struct.unpack('<I', d[12:16])[0]; j = json.loads(d[20:20 + jl])
bl = struct.unpack('<I', d[20 + jl:24 + jl])[0]; binc = bytearray(d[28 + jl:28 + jl + bl])
def to_lin(c): c = c / 255; return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
def to_srgb(c): return np.where(c <= 0.0031308, c * 12.92, 1.055 * np.power(c, 1 / 2.4) - 0.055)
baked = {m['pbrMetallicRoughness']['baseColorTexture']['index'] for m in j['materials'] if m.get('name', '').startswith('baked') and 'baseColorTexture' in m.get('pbrMetallicRoughness', {})}
imgs = {j['textures'][t]['source'] for t in baked}
new_bin = bytearray(); views = []
for i, bv in enumerate(j['bufferViews']):
    chunk = bytes(binc[bv.get('byteOffset', 0):bv.get('byteOffset', 0) + bv['byteLength']])
    img_i = next((k for k, im in enumerate(j['images']) if im.get('bufferView') == i), None)
    if img_i in imgs:
        a = to_lin(np.asarray(Image.open(io.BytesIO(chunk)).convert('RGB')).astype(np.float32)) * gain
        a = a / (1 + np.maximum(a - 0.6, 0) * 0.9)          # soft shoulder above 0.6
        out = io.BytesIO(); Image.fromarray((np.clip(to_srgb(np.clip(a, 0, 1)), 0, 1) * 255 + 0.5).astype(np.uint8)).save(out, 'JPEG', quality=90)
        chunk = out.getvalue()
    while len(new_bin) % 4: new_bin.append(0)
    bv = dict(bv); bv['byteOffset'] = len(new_bin); bv['byteLength'] = len(chunk); new_bin += chunk; views.append(bv)
while len(new_bin) % 4: new_bin.append(0)
j['bufferViews'] = views; j['buffers'][0]['byteLength'] = len(new_bin)
js = json.dumps(j, separators=(',', ':')).encode()
while len(js) % 4: js += b' '
out = struct.pack('<III', 0x46546C67, 2, 12 + 8 + len(js) + 8 + len(new_bin)) + struct.pack('<II', len(js), 0x4E4F534A) + js + struct.pack('<II', len(new_bin), 0x004E4942) + new_bin
open(dst, 'wb').write(out); print('images re-exposed:', len(imgs), len(out))
