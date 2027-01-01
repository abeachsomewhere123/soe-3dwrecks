import bpy, math, sys
from mathutils import Vector
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.wm.ply_import(filepath='crop.ply')
ob = bpy.context.selected_objects[0]
# PLY axes: x = along (towards the stern), y = across, z = height. Blender is right-handed with these as given.
sc = bpy.context.scene
sc.render.engine = 'CYCLES'; sc.cycles.device = 'CPU'; sc.cycles.samples = 12; sc.cycles.use_denoising = True
m = bpy.data.materials.new('g'); m.use_nodes = True; m.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = (0.6, 0.57, 0.5, 1)
ob.data.materials.append(m)
w = bpy.data.worlds.new('w'); sc.world = w; w.use_nodes = True; w.node_tree.nodes['Background'].inputs['Strength'].default_value = 0.6
sun = bpy.data.lights.new('s', 'SUN'); sun.energy = 3; sun.angle = math.radians(8)
so = bpy.data.objects.new('s', sun); sc.collection.objects.link(so); so.rotation_euler = (math.radians(35), math.radians(10), math.radians(60))
sc.render.resolution_x, sc.render.resolution_y = 1200, 860
cam = bpy.data.cameras.new('c'); co = bpy.data.objects.new('c', cam); sc.collection.objects.link(co); sc.camera = co
T = Vector((31.9, -1.9, 1.5))
views = {'top': ((31.9, -1.9, 30), 'O', 15), 'port': ((31.9, -30, 1.8), 'O', 16), 'stbd': ((31.9, 26, 1.8), 'O', 16),
         'aft': ((60, -1.9, 1.8), 'O', 14), 'fwd': ((4, -1.9, 1.8), 'O', 14), 'persp': ((40, -12, 8), 'P', 35)}
for name, (p, kind, s) in views.items():
    co.location = p; d = T - Vector(p) if kind == 'P' else Vector((31.9, -1.9, 1.8)) - Vector(p)
    if name == 'top': d = Vector((0, 0, -1))
    co.rotation_euler = d.to_track_quat('-Z', 'Y' if name != 'top' else 'Y').to_euler()
    if name == 'top': co.rotation_euler = (0, 0, math.pi / 2)
    cam.type = 'ORTHO' if kind == 'O' else 'PERSP'; cam.ortho_scale = s; cam.lens = s; cam.clip_end = 500
    sc.render.filepath = f'r-{name}.png'; bpy.ops.render.render(write_still=True)
print('done')
