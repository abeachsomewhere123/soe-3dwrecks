import bpy, bmesh
from mathutils import Vector
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath='upl/photoreal.glb')
for o in sorted([o for o in bpy.context.scene.objects if o.type == 'MESH'], key=lambda o: o.name):
    bb = [o.matrix_world @ Vector(c) for c in o.bound_box]
    xs = [v.x for v in bb]; ys = [v.y for v in bb]; zs = [v.z for v in bb]
    if min(xs) < -8: print(f'{o.name:28s} x {min(xs):6.2f}..{max(xs):6.2f}  port/stbd {min(ys):5.2f}..{max(ys):5.2f}  h {min(zs):5.2f}..{max(zs):5.2f}')
# hull half-breadth at stations and heights, from all hull-ish meshes
pts = []
for o in bpy.context.scene.objects:
    if o.type == 'MESH' and any(k in o.name.lower() for k in ('hull', 'boot', 'below')):
        mw = o.matrix_world; pts += [mw @ v.co for v in o.data.vertices]
print('hull pts', len(pts))
for x0 in (-22.5, -22, -21, -20, -19, -18, -17, -16, -14, -12):
    row = []
    for h in (0.3, 0.8, 1.5, 2.5, 4.0):
        sel = [abs(p.y) for p in pts if abs(p.x - x0) < 0.15 and abs(p.z - h) < 0.15]
        row.append(f'h{h}:{max(sel):.2f}' if sel else f'h{h}: -')
    print('x', x0, '  half-breadth', '  '.join(row))
