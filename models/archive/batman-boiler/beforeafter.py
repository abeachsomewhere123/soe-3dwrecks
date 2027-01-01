import bpy, bmesh, math, json, sys
from mathutils import Vector, Matrix
mode = sys.argv[1]            # before | after
samples = int(sys.argv[2]) if len(sys.argv) > 2 else 32
g = json.load(open('/home/user/soe-3dwrecks/site/assets/wrecks/batman.json'))['ghost']
b = json.load(open('boiler.json'))
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
C = Matrix(((1, 0, 0, 0), (0, 0, -1, 0), (0, 1, 0, 0), (0, 0, 0, 1)))       # glTF (x, y, z) -> Blender (x, -z, y)
def mat(name, rgb, rough=0.6, metal=0.0):
    m = bpy.data.materials.new(name); m.use_nodes = True; p = m.node_tree.nodes['Principled BSDF']
    p.inputs['Base Color'].default_value = (*rgb, 1); p.inputs['Roughness'].default_value = rough; p.inputs['Metallic'].default_value = metal; return m
X0, R, LEN = -14.0, b['r'], 4.5          # boiler station, radius and the length seen on the wreck
if mode == 'before':
    bpy.ops.import_scene.gltf(filepath='/tmp/claude-0/s/738007495248/scratchpad/upl/photoreal.glb')
    # Cut the reconstruction open along the centreline over the engine room (port half removed).
    for o in [o for o in sc.objects if o.type == 'MESH']:
        mw = o.matrix_world; bm = bmesh.new(); bm.from_mesh(o.data)
        kill = [f for f in bm.faces if (lambda c: c.y > 0.05 and -21.0 < c.x < -7.0 and c.z > -1.0)(mw @ f.calc_center_median())]
        bmesh.ops.delete(bm, geom=kill, context='FACES'); bm.to_mesh(o.data); bm.free()
    # The boiler as built: lying on its side, fore and aft, on saddles low in the hull, with the pipe on top near its forward end.
    steel = mat('boiler', (0.42, 0.36, 0.30), 0.5, 0.0)
    cy = 0.55 + R
    bpy.ops.mesh.primitive_cylinder_add(vertices=64, radius=R, depth=LEN, location=(X0, 0, cy), rotation=(0, math.pi / 2, 0))
    bo = bpy.context.active_object; bo.data.materials.append(steel); bpy.ops.object.shade_smooth()
    for k in (-1, 1):
        bpy.ops.mesh.primitive_torus_add(major_radius=R, minor_radius=0.05, location=(X0 + k * (LEN / 2 - 0.05), 0, cy), rotation=(0, math.pi / 2, 0)); bpy.context.active_object.data.materials.append(steel)
    bpy.ops.mesh.primitive_cylinder_add(vertices=32, radius=0.45, depth=1.3, location=(X0 + LEN / 2 - 0.9, 0, cy + R + 0.3)); bpy.context.active_object.data.materials.append(steel)
    for k in (-1, 1):   # saddles
        bpy.ops.mesh.primitive_cube_add(location=(X0 + k * 1.3, 0, 0.45), scale=(0.15, R * 0.8, 0.45)); bpy.context.active_object.data.materials.append(steel)
else:
    bpy.ops.import_scene.gltf(filepath='scan-raw.glb')
    K, F, U, S = (Vector(g[k]) for k in ('keel', 'forward', 'up', 'starboard'))
    Mg = Matrix(((F.x, F.y, F.z, -F.dot(K)), (U.x, U.y, U.z, -U.dot(K)), (S.x, S.y, S.z, -S.dot(K)), (0, 0, 0, 1)))
    T = C @ Mg @ C.inverted()
    for o in [o for o in sc.objects if o.parent is None]: o.matrix_world = T @ o.matrix_world
# light and background
w = bpy.data.worlds.new('w'); sc.world = w; w.use_nodes = True
bg = w.node_tree.nodes['Background']; bg.inputs['Color'].default_value = (0.06, 0.16, 0.24, 1); bg.inputs['Strength'].default_value = 1.6
sun = bpy.data.lights.new('s', 'SUN'); sun.energy = 2.6; sun.angle = math.radians(12); sun.color = (1, 0.97, 0.92)
so = bpy.data.objects.new('s', sun); sc.collection.objects.link(so); so.rotation_euler = (math.radians(40), math.radians(-15), math.radians(-25))
sc.render.engine = 'CYCLES'; sc.cycles.device = 'CPU'; sc.cycles.samples = samples; sc.cycles.use_denoising = True
sc.render.resolution_x, sc.render.resolution_y = 1080, 860
if mode == 'before': sc.view_settings.exposure = 0.8
sc.view_settings.view_transform = 'AgX' if 'AgX' in [i.identifier for i in sc.view_settings.bl_rna.properties['view_transform'].enum_items] else 'Filmic'
cam = bpy.data.cameras.new('c'); co = bpy.data.objects.new('c', cam); sc.collection.objects.link(co); sc.camera = co
views = {'persp': ((-3.5, 15.5, 8.0), (-14.5, 0.0, 2.0), 'P', 30), 'side': ((-14.0, 40.0, 2.4), (-14.0, 0.0, 2.4), 'O', 15.0)}
for name, (p, t, kind, s) in views.items():
    co.location = p; co.rotation_euler = (Vector(t) - Vector(p)).to_track_quat('-Z', 'Y').to_euler()
    cam.type = 'PERSP' if kind == 'P' else 'ORTHO'; cam.lens = s; cam.ortho_scale = s; cam.clip_end = 400
    sc.render.filepath = f'ba-{mode}-{name}.png'; bpy.ops.render.render(write_still=True)
print('done', mode)
