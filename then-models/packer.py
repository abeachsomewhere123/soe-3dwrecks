# Shelf-pack the UV islands of `layer` on an edit-mode bmesh to fill 0..1.
import bmesh, math
def pack(bm, layer, px=4096, pad_px=3):
    l = bm.loops.layers.uv[layer]
    parent = {}
    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]; a = parent[a]
        return a
    faces = list(bm.faces)
    for f in faces: parent[f.index] = f.index
    key = lambda lp: (lp.vert.index, round(lp[l].uv.x, 6), round(lp[l].uv.y, 6))
    seen = {}
    for f in faces:
        for lp in f.loops:
            k = key(lp)
            if k in seen:
                a, b = find(f.index), find(seen[k])
                if a != b: parent[a] = b
            else: seen[k] = f.index
    islands = {}
    for f in faces: islands.setdefault(find(f.index), []).append(f)
    boxes = []
    for fs in islands.values():
        us = [lp[l].uv.x for f in fs for lp in f.loops]; vs = [lp[l].uv.y for f in fs for lp in f.loops]
        x0, x1, y0, y1 = min(us), max(us), min(vs), max(vs)
        boxes.append([fs, x0, y0, max(x1 - x0, 1e-6), max(y1 - y0, 1e-6)])
    total = sum(b[3] * b[4] for b in boxes)
    side_est = math.sqrt(total) * 1.12
    pad = pad_px / px * side_est
    for b in boxes:
        b.append(b[4] > b[3])       # rotate tall islands to lie flat
    dims = lambda b: ((b[4], b[3]) if b[5] else (b[3], b[4]))
    boxes.sort(key=lambda b: dims(b)[1], reverse=True)
    width = side_est
    x = y = shelf = 0.0; place = []
    for b in boxes:
        w, h = dims(b); w += pad * 2; h += pad * 2
        if x + w > width and x > 0: x = 0; y += shelf; shelf = 0
        place.append((b, x + pad, y + pad)); x += w; shelf = max(shelf, h)
    side = max(width, y + shelf)
    for b, px0, py0 in place:
        fs, x0, y0, w, h, rot = b
        for f in fs:
            for lp in f.loops:
                u, v = lp[l].uv.x - x0, lp[l].uv.y - y0
                if rot: u, v = v, w - u
                lp[l].uv.x = (px0 + u) / side; lp[l].uv.y = (py0 + v) / side
    return len(boxes), total / (side * side)
