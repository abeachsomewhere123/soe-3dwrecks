"""Read and write the GLB files the pipeline works on.

A photogrammetry scan comes as several primitives ("chunks"), one per texture page.
`read_chunks` returns each chunk's arrays plus its texture; `write_chunks` writes them
back with the original materials and (optionally replaced) images. Both expect an
uncompressed file: run `prepare()` first, which decodes Draco, Meshopt and KTX2.
"""
import io, json, os, struct, subprocess
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
NODE = os.path.join(HERE, 'node')
GT = 'gltf-transform'


def parse(path):
    b = open(path, 'rb').read()
    assert b[:4] == b'glTF', f'{path} is not a GLB'
    jl = struct.unpack('<I', b[12:16])[0]
    J = json.loads(b[20:20 + jl])
    BIN = b[20 + jl + 8:] if len(b) > 20 + jl else b''
    return J, BIN


def accessor(J, BIN, i):
    a = J['accessors'][i]; bv = J['bufferViews'][a['bufferView']]
    dt = {5126: np.float32, 5125: np.uint32, 5123: np.uint16, 5121: np.uint8, 5122: np.int16, 5120: np.int8}[a['componentType']]
    n = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4}[a['type']]
    it = np.dtype(dt).itemsize; st = bv.get('byteStride') or n * it
    o = bv.get('byteOffset', 0) + a.get('byteOffset', 0)
    raw = np.frombuffer(BIN, np.uint8, (a['count'] - 1) * st + n * it, o)
    x = np.lib.stride_tricks.as_strided(raw, (a['count'], n * it), (st, 1)).copy().view(dt).reshape(a['count'], n)
    if a.get('normalized'):
        x = x.astype(np.float32) / np.iinfo(dt).max
    return x if n > 1 else x.ravel()


def image_bytes(J, BIN, img_index):
    im = J['images'][img_index]; bv = J['bufferViews'][im['bufferView']]
    o = bv.get('byteOffset', 0)
    return BIN[o:o + bv['byteLength']]


def texture_source(J, tex_index):
    t = J['textures'][tex_index]
    if 'source' in t: return t['source']
    for e in ('EXT_texture_webp', 'KHR_texture_basisu'):
        if e in t.get('extensions', {}): return t['extensions'][e]['source']
    raise KeyError(f'texture {tex_index} has no source')


def node_world_matrices(J):
    """World matrix per node index (column-major 4x4 as numpy)."""
    def local(n):
        if 'matrix' in n: return np.array(n['matrix'], float).reshape(4, 4).T
        T = np.eye(4); T[:3, 3] = n.get('translation', [0, 0, 0])
        x, y, z, w = n.get('rotation', [0, 0, 0, 1])
        R = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                      [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                      [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
        S = np.diag(list(n.get('scale', [1, 1, 1])) + [1])
        M = np.eye(4); M[:3, :3] = R
        return T @ M @ S
    out = {}
    def walk(i, parent):
        M = parent @ local(J['nodes'][i]); out[i] = M
        for c in J['nodes'][i].get('children', []): walk(c, M)
    for s in J.get('scenes', [{'nodes': list(range(len(J['nodes'])))}]):
        for i in s['nodes']: walk(i, np.eye(4))
    return out


def read_chunks(path, min_faces=0, with_names=False):
    """All triangle primitives, positions in world space (node transforms applied).
    Each chunk: P (n,3) float64, N (n,3) or None, T (n,2) or None, I (m,3) int64, mat, img, name."""
    J, BIN = parse(path)
    W = node_world_matrices(J)
    chunks = []
    for ni, node in enumerate(J['nodes']):
        if 'mesh' not in node or ni not in W: continue
        M = W[ni]
        for p in J['meshes'][node['mesh']]['primitives']:
            if p.get('mode', 4) != 4: continue
            at = p['attributes']
            P = accessor(J, BIN, at['POSITION']).astype(np.float64)
            I = accessor(J, BIN, p['indices']).astype(np.int64).reshape(-1, 3) if 'indices' in p else np.arange(len(P)).reshape(-1, 3)
            if len(I) < min_faces: continue
            P = P @ M[:3, :3].T + M[:3, 3]
            N = accessor(J, BIN, at['NORMAL']).astype(np.float32) if 'NORMAL' in at else None
            if N is not None and not np.allclose(M[:3, :3], np.eye(3)):
                N = N @ np.linalg.inv(M[:3, :3]).T; N /= np.linalg.norm(N, axis=1, keepdims=True) + 1e-12
            T = accessor(J, BIN, at['TEXCOORD_0']).astype(np.float32) if 'TEXCOORD_0' in at else None
            mat = p.get('material'); img = None
            if mat is not None:
                bct = J['materials'][mat].get('pbrMetallicRoughness', {}).get('baseColorTexture')
                if bct: img = texture_source(J, bct['index'])
            chunks.append(dict(P=P, N=N, T=T, I=I, mat=mat, img=img,
                               name=node.get('name', '') + '/' + J['meshes'][node['mesh']].get('name', '')))
    return J, BIN, chunks


def write_glb(path, J, blob):
    while len(blob) % 4: blob += b'\0'
    J['buffers'] = [{'byteLength': len(blob)}]
    js = json.dumps(J, separators=(',', ':')).encode(); js += b' ' * ((4 - len(js) % 4) % 4)
    with open(path, 'wb') as f:
        f.write(struct.pack('<III', 0x46546C67, 2, 12 + 8 + len(js) + 8 + len(blob)))
        f.write(struct.pack('<II', len(js), 0x4E4F534A)); f.write(js)
        f.write(struct.pack('<II', len(blob), 0x004E4942)); f.write(blob)


def write_chunks(path, J, BIN, chunks, images=None, mime=None, generator='SOE model pipeline'):
    """Write chunks (each with P, N, T, I, mat) with J's materials/textures.
    images: optional list of replacement image bytes (same order as J['images']); mime: their mime type."""
    out = {'asset': {'version': '2.0', 'generator': generator}, 'scene': 0, 'scenes': [{'nodes': []}],
           'nodes': [], 'meshes': [], 'accessors': [], 'bufferViews': [], 'images': []}
    for k in ('materials', 'textures', 'samplers', 'extensionsUsed', 'extensionsRequired'):
        if J.get(k): out[k] = json.loads(json.dumps(J[k]))
    blob = bytearray()
    def add(data, target=None):
        while len(blob) % 4: blob.append(0)
        o = len(blob); d = data if isinstance(data, (bytes, bytearray)) else np.ascontiguousarray(data).tobytes()
        blob.extend(d); bv = {'buffer': 0, 'byteOffset': o, 'byteLength': len(d)}
        if target: bv['target'] = target
        out['bufferViews'].append(bv); return len(out['bufferViews']) - 1
    for ch in chunks:
        if not len(ch['I']): continue
        used, remap = np.unique(ch['I'], return_inverse=True)
        pos = ch['P'][used].astype(np.float32)
        attrs = {}
        out['accessors'].append({'bufferView': add(pos, 34962), 'componentType': 5126, 'count': len(pos), 'type': 'VEC3',
                                 'min': pos.min(0).tolist(), 'max': pos.max(0).tolist()}); attrs['POSITION'] = len(out['accessors']) - 1
        for key, name, typ in (('N', 'NORMAL', 'VEC3'), ('T', 'TEXCOORD_0', 'VEC2')):
            if ch.get(key) is not None:
                arr = ch[key][used].astype(np.float32)
                out['accessors'].append({'bufferView': add(arr, 34962), 'componentType': 5126, 'count': len(arr), 'type': typ})
                attrs[name] = len(out['accessors']) - 1
        ind = remap.reshape(-1).astype(np.uint32 if len(used) > 65535 else np.uint16)
        out['accessors'].append({'bufferView': add(ind, 34963), 'componentType': 5125 if ind.dtype == np.uint32 else 5123,
                                 'count': len(ind), 'type': 'SCALAR'})
        prim = {'attributes': attrs, 'indices': len(out['accessors']) - 1}
        if ch.get('mat') is not None: prim['material'] = ch['mat']
        out['meshes'].append({'primitives': [prim]})
        out['nodes'].append({'mesh': len(out['meshes']) - 1, **({'name': ch['name']} if ch.get('name') else {})})
        out['scenes'][0]['nodes'].append(len(out['nodes']) - 1)
    for i, im in enumerate(J.get('images', [])):
        data = images[i] if images is not None else image_bytes(J, BIN, i)
        out['images'].append({'bufferView': add(data), 'mimeType': mime or im.get('mimeType', 'image/jpeg')})
    if not out['images']: del out['images']
    write_glb(path, out, blob)


def replace_images(src, dst, images, mime):
    """Copy src to dst with every image replaced (geometry untouched, Draco kept)."""
    J, BIN = parse(src)
    imgv = {im['bufferView'] for im in J['images']}
    blob = bytearray(); nv = []; vm = {}
    for i, bv in enumerate(J['bufferViews']):
        if i in imgv: continue
        while len(blob) % 4: blob.append(0)
        d = dict(bv); d['byteOffset'] = len(blob); o = bv.get('byteOffset', 0)
        blob.extend(BIN[o:o + bv['byteLength']]); vm[i] = len(nv); nv.append(d)
    for a in J.get('accessors', []):
        if 'bufferView' in a: a['bufferView'] = vm[a['bufferView']]
    for m in J['meshes']:
        for p in m['primitives']:
            dr = p.get('extensions', {}).get('KHR_draco_mesh_compression')
            if dr: dr['bufferView'] = vm[dr['bufferView']]
    for im, data in zip(J['images'], images):
        while len(blob) % 4: blob.append(0)
        nv.append({'buffer': 0, 'byteOffset': len(blob), 'byteLength': len(data)}); blob.extend(data)
        im['bufferView'] = len(nv) - 1; im['mimeType'] = mime
    J['bufferViews'] = nv
    webp = mime == 'image/webp'
    for t in J.get('textures', []):
        ext = t.get('extensions', {})
        if webp and 'source' in t:
            ext['EXT_texture_webp'] = {'source': t.pop('source')}; t['extensions'] = ext
        elif not webp and 'EXT_texture_webp' in ext:
            t['source'] = ext.pop('EXT_texture_webp')['source']
            if not ext: t.pop('extensions')
    for k in ('extensionsUsed', 'extensionsRequired'):
        s = set(J.get(k, []))
        s = s | {'EXT_texture_webp'} if webp else s - {'EXT_texture_webp'}
        if s: J[k] = sorted(s)
        else: J.pop(k, None)
    write_glb(dst, J, bytes(blob))


def node_script(name, *args, check=True):
    ensure_node()
    return subprocess.run(['node', os.path.join(NODE, name), *map(str, args)], check=check, capture_output=True, text=True)


def ensure_node():
    if not os.path.isdir(os.path.join(NODE, 'node_modules', '@gltf-transform')):
        subprocess.run(['npm', 'install', '--silent', '--no-audit', '--no-fund'], cwd=NODE, check=True)


def prepare(src, dst):
    """Decode Draco, Meshopt, quantisation and KTX2 so the file can be read with plain numpy and PIL."""
    J, _ = parse(src)
    used = set(J.get('extensionsUsed', []))
    tmp = dst + '.tmp.glb'
    if used & {'KHR_draco_mesh_compression', 'EXT_meshopt_compression', 'KHR_mesh_quantization'}:
        r = node_script('decode.mjs', src, tmp); src = tmp
    if 'KHR_texture_basisu' in used:
        subprocess.run([GT, 'ktxdecompress', src, dst], check=True, capture_output=True)
    else:
        import shutil; shutil.copyfile(src, dst)
    if os.path.exists(tmp): os.remove(tmp)


def decode_image(data, size=None):
    from PIL import Image
    im = Image.open(io.BytesIO(data)).convert('RGB')
    if size and im.size != (size, size): im = im.resize((size, size), Image.LANCZOS)
    return im
