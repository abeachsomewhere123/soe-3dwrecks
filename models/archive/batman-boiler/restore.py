import bpy, bmesh, math, json, sys
from mathutils import Vector, Matrix
mode = sys.argv[1]; samples = int(sys.argv[2]) if len(sys.argv) > 2 else 32
g = json.load(open('/home/user/soe-3dwrecks/site/assets/wrecks/batman.json'))['ghost']
R, TT = 1.84, 4.5
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
C = Matrix(((1, 0, 0, 0), (0, 0, -1, 0), (0, 1, 0, 0), (0, 0, 0, 1)))
bpy.ops.import_scene.gltf(filepath='scan-raw.glb')
K, F, U, S = (Vector(g[k]) for k in ('keel', 'forward', 'up', 'starboard'))
Mg = Matrix(((F.x, F.y, F.z, -F.dot(K)), (U.x, U.y, U.z, -U.dot(K)), (S.x, S.y, S.z, -S.dot(K)), (0, 0, 0, 1)))
T = C @ Mg @ C.inverted()
scan = [o for o in sc.objects if o.type == 'MESH']
for o in [o for o in sc.objects if o.parent is None]: o.matrix_world = T @ o.matrix_world
bpy.context.view_layer.update()
# boiler axis in Blender coordinates (ship frame: x forward, y to port, z up), from the cylinder fit
base = Vector((-13.91, 0.18, 0.29)); top = Vector((-14.08, 1.53, 4.58))
ax = (top - base).normalized(); SEA = 0.29
if mode in ('before', 'removed'):
    aft = Vector((-1, 0, 0)); u2 = (aft - ax * aft.dot(ax)).normalized()
    Mcur = Matrix((ax, u2, ax.cross(u2))).transposed(); Morig = Matrix((Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, -1, 0)))).transposed()
    Rot = (Morig @ Mcur.transposed()).to_4x4()
    centre_now = base + ax * (TT / 2)
    target_centre = Vector((base.x, 0.0, 1.0 + R))   # underside on the floors (about 0.9 m above the keel line fore and aft)
    Place = Matrix.Translation(target_centre) @ Rot @ Matrix.Translation(-centre_now)
    def is_boiler(p):
        t = (p - base).dot(ax); rad = (p - base - ax * t).length
        if rad < R + 0.15 and t > 0.4 and t < TT + 0.4: return True
        return p.z > SEA + 2.9 and t > TT - 1.8 and rad < R + 1.9
    parts = []
    for o in scan:
        mw = o.matrix_world; bm = bmesh.new(); bm.from_mesh(o.data)
        sel = [f for f in bm.faces if is_boiler(mw @ f.calc_center_median())]
        if not sel: bm.free(); continue
        # copy the boiler faces into a new object, then delete them from the wreck
        nb = bmesh.new(); vm = {}
        uv_src = bm.loops.layers.uv.active; uv_dst = nb.loops.layers.uv.new('UVMap') if uv_src else None
        for f in sel:
            vs = []
            for v in f.verts:
                if v not in vm: vm[v] = nb.verts.new(mw @ v.co)
                vs.append(vm[v])
            try:
                nf = nb.faces.new(vs); nf.material_index = f.material_index
                if uv_src:
                    for l_new, l_old in zip(nf.loops, f.loops): l_new[uv_dst].uv = l_old[uv_src].uv
            except ValueError: pass
        me = bpy.data.meshes.new('boiler'); nb.to_mesh(me); nb.free()
        for m in o.data.materials: me.materials.append(m)
        ob = bpy.data.objects.new('boiler', me); sc.collection.objects.link(ob); parts.append(ob)
        bmesh.ops.delete(bm, geom=sel, context='FACES'); bm.to_mesh(o.data); bm.free()
    if mode == 'removed':
        for ob in parts: bpy.data.objects.remove(ob)
        parts = []
    for ob in parts:
        ob.matrix_world = Place
        for p in ob.data.polygons: p.use_smooth = False
    if mode == 'before':
        # where it stands now: a patch of sand over its footprint
        sand = bpy.data.materials.new('sand'); sand.use_nodes = True
        pb = sand.node_tree.nodes['Principled BSDF']; pb.inputs['Base Color'].default_value = (0.13, 0.11, 0.08, 1); pb.inputs['Roughness'].default_value = 1; pb.inputs['Specular IOR Level'].default_value = 0.0
        bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=R + 0.1, depth=0.1, location=(base.x + 0.2, base.y + 0.4, 0.88))
        bpy.context.active_object.data.materials.append(sand)
        # close the boiler's lower (now aft) end, which is in the sand on the wreck
        rust = bpy.data.materials.new('rust'); rust.use_nodes = True
        rust.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = (0.16, 0.15, 0.11, 1); rust.node_tree.nodes['Principled BSDF'].inputs['Roughness'].default_value = 0.9
        xs = [(ob.matrix_world @ v.co).x for ob in parts for v in ob.data.vertices if ((ob.matrix_world @ v.co) - target_centre).length < R + 3.0]
        import statistics
        lo = sorted(xs)[int(len(xs) * 0.01)]
        aft_end = Vector((lo + 0.04, target_centre.y, target_centre.z)); print('aft end x', round(lo, 2), 'centre', target_centre)
        core_len = (target_centre.x + TT / 2 - 0.6) - aft_end.x
        bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=R - 0.12, depth=core_len, location=(aft_end.x + core_len / 2, target_centre.y, target_centre.z), rotation=(0, math.pi / 2, 0))
        bpy.context.active_object.data.materials.append(rust)
        bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=R + 0.02, depth=0.06, location=aft_end, rotation=(0, math.pi / 2, 0))
        bpy.context.active_object.data.materials.append(rust)

    # indicative engine, thrust block and shaft (not scanned: the engine was removed before scuttling)
    gm = bpy.data.materials.new('ghost'); gm.use_nodes = True; gp = gm.node_tree.nodes['Principled BSDF']
    gp.inputs['Base Color'].default_value = (1.0, 0.55, 0.05, 1); gp.inputs['Alpha'].default_value = 0.6; gp.inputs['Roughness'].default_value = 0.5
    gp.inputs['Emission Color'].default_value = (1.0, 0.5, 0.05, 1); gp.inputs['Emission Strength'].default_value = 0.35
    def box(c, d):
        bpy.ops.mesh.primitive_cube_add(size=1, location=c); o = bpy.context.active_object; o.scale = d; o.data.materials.append(gm)
    def cyl(c, r, h, rot=(0, 0, 0), v=40):
        bpy.ops.mesh.primitive_cylinder_add(vertices=v, radius=r, depth=h, location=c, rotation=rot); bpy.context.active_object.data.materials.append(gm)
    SH = 1.4                                     # shaft centre above the keel line
    box((-18.1, 0, 1.1), (3.0, 1.7, 0.4))        # bedplate on the floors
    for xc in (-19.2, -17.0):                    # crank pits / columns under each cylinder
        box((xc, 0, 2.0), (0.9, 1.3, 1.4))
    box((-18.1, 0, 2.75), (3.0, 1.5, 0.12))      # cylinder entablature
    cyl((-17.0, 0, 3.25), 0.38, 1.0)             # high pressure cylinder (forward)
    cyl((-19.2, 0, 3.3), 0.62, 1.1)              # low pressure cylinder (aft)
    box((-20.15, 0, 1.25), (0.8, 0.8, 0.7))      # thrust block
    cyl(((-19.6 - 22.6) / 2, 0, SH), 0.13, 3.0, rot=(0, math.pi / 2, 0))   # shaft to the stern tube
    cyl((-22.75, 0, SH), 0.22, 0.4, rot=(0, math.pi / 2, 0))              # propeller boss
    for k in range(4):                                                     # propeller, 2.4 m across
        a = k * math.pi / 2 + math.pi / 4
        bpy.ops.mesh.primitive_cube_add(size=1, location=(-22.75, 0.65 * math.cos(a), SH + 0.65 * math.sin(a)), rotation=(a, 0.35, 0))
        o = bpy.context.active_object; o.scale = (0.08, 1.0, 0.45); o.data.materials.append(gm)
    print('boiler parts', len(parts), sum(len(o.data.polygons) for o in parts))
w = bpy.data.worlds.new('w'); sc.world = w; w.use_nodes = True
bg = w.node_tree.nodes['Background']; bg.inputs['Color'].default_value = (0.06, 0.16, 0.24, 1); bg.inputs['Strength'].default_value = 1.6
sun = bpy.data.lights.new('s', 'SUN'); sun.energy = 2.6; sun.angle = math.radians(12); sun.color = (1, 0.97, 0.92)
so = bpy.data.objects.new('s', sun); sc.collection.objects.link(so); so.rotation_euler = (math.radians(40), math.radians(-15), math.radians(-25))
sc.render.engine = 'CYCLES'; sc.cycles.device = 'CPU'; sc.cycles.samples = samples; sc.cycles.use_denoising = True
sc.render.resolution_x, sc.render.resolution_y = (1800, 1300) if mode == 'removed' else (1080, 860)
cam = bpy.data.cameras.new('c'); co = bpy.data.objects.new('c', cam); sc.collection.objects.link(co); sc.camera = co
views = {'g1': ((-14.0, 0.0, 40.0), (-14.0, 0.0, 0.0), 'O', 12.0), 'g2': ((-14.0, 0.0, 40.0), (-14.0, 0.0, 0.0), 'O', 12.0),
             'c-aftstbd': ((-21.0, -6.0, 5.0), (-14.0, 0.0, 0.6), 'P', 28), 'c-fwdport': ((-7.0, 6.0, 5.0), (-14.0, 0.0, 0.6), 'P', 28),
             'c-fwdstbd': ((-7.0, -6.5, 5.0), (-14.0, 0.0, 0.6), 'P', 28), 'c-aftport': ((-21.0, 6.5, 5.0), (-14.0, 0.0, 0.6), 'P', 28)} if mode == 'removed' else {'persp': ((-3.5, 15.5, 8.0), (-14.5, 0.0, 2.0), 'P', 30), 'side': ((-14.0, 40.0, 2.4), (-14.0, 0.0, 2.4), 'O', 15.0), 'aft': ((17.0, 0.0, 2.6), (-14.0, 0.0, 2.2), 'O', 13.0), 'pq': ((-27.0, 13.0, 8.0), (-16.5, 0.0, 1.6), 'P', 30)}
for name, (p, t, kind, s) in views.items():
    co.location = p; co.rotation_euler = (0, 0, 0) if name in ('g1', 'g2') else (Vector(t) - Vector(p)).to_track_quat('-Z', 'Y').to_euler()
    cam.type = 'PERSP' if kind == 'P' else 'ORTHO'; cam.lens = s; cam.ortho_scale = s; cam.clip_end = 400
    if name == 'g1': so.rotation_euler = (math.radians(68), 0, math.radians(-120))
    elif name == 'g2': so.rotation_euler = (math.radians(68), 0, math.radians(60))
    else: so.rotation_euler = (math.radians(40), math.radians(-15), math.radians(-25))
    sc.render.filepath = f'rs-{mode}-{name}.png'; bpy.ops.render.render(write_still=True)
print('done', mode)
