"""Blender (bpy) renders for the QA report. Run with python3 (bpy module), not inside Blender.
python3 render_blender.py spec.json
spec: {"glb": path (plain textures, no Draco), "out": prefix, "frame": {"centre", "R", "seabed_y"},
       "views": {name: {"eye": [x,y,z], "target": [x,y,z], "ortho": scale or null, "lens": mm}},
       "size": [w, h], "samples": n}
View coordinates are in the levelled frame (x, y up, z), metres, seabed at y = 0.
"""
import json, math, sys
import bpy
from mathutils import Matrix, Vector

spec = json.load(open(sys.argv[1]))
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
bpy.ops.import_scene.gltf(filepath=spec['glb'])
fr = spec['frame']; R = fr['R']; c = fr['centre']; y0 = fr['seabed_y']
# file (glTF, y up) -> levelled frame (x, y up, z) -> Blender (x, -z, y)
Mr = Matrix(((R[0][0], R[0][1], R[0][2], 0), (R[1][0], R[1][1], R[1][2], 0), (R[2][0], R[2][1], R[2][2], 0), (0, 0, 0, 1)))
T = Matrix.Translation((-c[0], -c[1], -c[2])); Ty = Matrix.Translation((0, -y0, 0))
Cb = Matrix(((1, 0, 0, 0), (0, 0, -1, 0), (0, 1, 0, 0), (0, 0, 0, 1)))       # levelled -> Blender
G2B = Cb @ Ty @ Mr @ T @ Cb.inverted()                                        # importer already did glTF -> Blender
for o in [o for o in sc.objects if o.parent is None]: o.matrix_world = G2B @ o.matrix_world
for m in bpy.data.materials:                        # judge colour on the albedo: matte, no metal
    if m.use_nodes and 'Principled BSDF' in m.node_tree.nodes:
        b = m.node_tree.nodes['Principled BSDF']; b.inputs['Metallic'].default_value = 0; b.inputs['Roughness'].default_value = 0.9
w = bpy.data.worlds.new('w'); sc.world = w; w.use_nodes = True
w.node_tree.nodes['Background'].inputs['Color'].default_value = (0.62, 0.64, 0.66, 1)
w.node_tree.nodes['Background'].inputs['Strength'].default_value = 0.9
sun = bpy.data.lights.new('s', 'SUN'); sun.energy = 2.2; sun.angle = math.radians(20)
so = bpy.data.objects.new('s', sun); sc.collection.objects.link(so); so.rotation_euler = (math.radians(38), 0, math.radians(-35))
sc.render.engine = 'CYCLES'; sc.cycles.device = 'CPU'; sc.cycles.samples = int(spec.get('samples', 16)); sc.cycles.use_denoising = True
sc.view_settings.view_transform = 'Standard'
sc.render.resolution_x, sc.render.resolution_y = spec.get('size', [1280, 800])
cam = bpy.data.cameras.new('c'); co = bpy.data.objects.new('c', cam); sc.collection.objects.link(co); sc.camera = co
cam.clip_end = 2000
L2B = lambda v: Vector((v[0], -v[2], v[1]))
for name, v in spec['views'].items():
    eye, tgt = L2B(v['eye']), L2B(v['target'])
    co.location = eye
    if v.get('top'): co.rotation_euler = (0, 0, math.radians(v.get('spin', 0)))
    else: co.rotation_euler = (tgt - eye).to_track_quat('-Z', 'Y').to_euler()
    if v.get('ortho'): cam.type = 'ORTHO'; cam.ortho_scale = v['ortho']
    else: cam.type = 'PERSP'; cam.lens = v.get('lens', 28)
    sc.render.filepath = f"{spec['out']}{name}.png"
    bpy.ops.render.render(write_still=True)
print('rendered', list(spec['views']))
