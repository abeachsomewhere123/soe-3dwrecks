"""Pack stage: Draco geometry with ONE quantisation grid for the whole scene, then WebP
textures at the best quality that keeps the file under the size limit.

Why one grid: Draco's default sizes the grid per primitive. A scan is split into many
chunks that interleave, so per-chunk rounding moved shared vertices 1 to 3 mm apart and
opened cracks that show in VR (the Batman, December 2026). `--quantization-volume scene`
with 16-bit positions keeps shared corners identical.
"""
import io, os, subprocess
from concurrent.futures import ThreadPoolExecutor
from PIL import Image
import glbio

DEFAULTS = dict(max_mb=50.0, webp_qualities=[78, 75, 72, 68, 65, 62, 58], quantize_position=16)


def draco(src, dst, bits=16):
    subprocess.run([glbio.GT, 'draco', src, dst, '--quantization-volume', 'scene', '--quantize-position', str(bits)],
                   check=True, capture_output=True)


def run(src, dst, cfg=None, log=print):
    p = dict(DEFAULTS); p.update(cfg or {})
    tmp = dst + '.draco.glb'
    draco(src, tmp, p['quantize_position'])
    J, BIN = glbio.parse(src)
    imgs = [glbio.image_bytes(J, BIN, i) for i in range(len(J.get('images', [])))]
    decoded = [Image.open(io.BytesIO(b)).convert('RGB') for b in imgs]
    chosen = None
    for q in p['webp_qualities']:
        def enc(im):
            o = io.BytesIO(); im.save(o, 'WEBP', quality=q, method=6); return o.getvalue()
        with ThreadPoolExecutor(os.cpu_count() or 2) as ex: webp = list(ex.map(enc, decoded))
        glbio.replace_images(tmp, dst, webp, 'image/webp')
        mb = os.path.getsize(dst) / 1e6
        log(f'pack: WebP quality {q}: {mb:.2f} MB')
        if mb <= p['max_mb']: chosen = q; break
    os.remove(tmp)
    stats = dict(webp_quality=chosen, size_mb=round(os.path.getsize(dst) / 1e6, 2), max_mb=p['max_mb'],
                 quantize_position=p['quantize_position'], over_limit=chosen is None)
    if chosen is None: log(f'pack: still over {p["max_mb"]} MB at the lowest quality; lower colour.texture_size')
    return stats
