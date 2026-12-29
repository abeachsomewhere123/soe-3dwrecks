# Weather the reconstruction and bake its whole look (paint, plate detail,
# soft sky and sun light, bounce off the sand) into texture atlases, so it
# renders like the photogrammetry scan: one plain material per atlas.
#   python3 bake3.py in.glb out.glb [size] [samples] [groups]
import bpy, bmesh, sys, time, math, mathutils
sys.path.insert(0, __import__('os').path.dirname(__import__('os').path.abspath(__file__))); import packer
src, dst = sys.argv[1], sys.argv[2]
size = int(sys.argv[3]) if len(sys.argv) > 3 else 4096
samples = int(sys.argv[4]) if len(sys.argv) > 4 else 96
ngroups = int(sys.argv[5]) if len(sys.argv) > 5 else 3
gun_size = int(sys.argv[6]) if len(sys.argv) > 6 else 2048
t0 = time.time()
log = lambda *a: print(f'[{time.time()-t0:6.0f}s]', *a, flush=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=src)
sc = bpy.context.scene
meshes = [o for o in sc.objects if o.type == 'MESH']
log('imported', len(meshes))

# Flat surfaces the browser draws from both sides (decks, the hopper floor)
# can face down; a bake sees only the front, so turn those face up.
for o in meshes:
    mw = o.matrix_world.to_3x3(); up = dn = sd = 0
    for p in o.data.polygons:
        nz = (mw @ p.normal).normalized().z
        if nz > 0.7: up += 1
        elif nz < -0.7: dn += 1
        else: sd += 1
    if dn > 20 and up == 0 and sd < 0.1 * dn:
        bm = bmesh.new(); bm.from_mesh(o.data); bmesh.ops.reverse_faces(bm, faces=bm.faces[:]); bm.to_mesh(o.data); bm.free()
        log('turned face up:', o.name, dn, 'faces')

# Swap the simple gun built in the browser for the detailed one (gun.py),
# placed on the old one's ring base and pointing along its barrel.
import gun as gunmod
def pca(ob):
    pts = [ob.matrix_world @ v.co for v in ob.data.vertices]
    c = sum(pts, mathutils.Vector()) / len(pts)
    cov = mathutils.Matrix(((0,) * 3,) * 3)
    for p in pts:
        d = p - c
        for i in range(3):
            for j in range(3): cov[i][j] += d[i] * d[j]
    import numpy as np
    w, v = np.linalg.eigh(np.array(cov))
    return c, [mathutils.Vector(v[:, k]) for k in range(3)]   # axes by rising variance
old_gun = [o for o in meshes if o.name.split('.')[0] in ('gun', 'gun-ring', 'gun-barrel')]
gun_objs = []
if old_gun:
    ring = next(o for o in old_gun if o.name.startswith('gun-ring'))
    barrel = next(o for o in old_gun if o.name.startswith('gun-barrel'))
    c, ax = pca(ring); up = ax[0] if ax[0].z > 0 else -ax[0]
    base = c - up * 0.11
    _, bx = pca(barrel); fwd = bx[2] if bx[2].x > 0 else -bx[2]
    fwd = (fwd - up * fwd.dot(up)).normalized(); side = up.cross(fwd)
    M = mathutils.Matrix((fwd, side, up)).transposed().to_4x4(); M.translation = base
    for o in old_gun: meshes.remove(o); bpy.data.objects.remove(o)
    gun_objs = gunmod.build(matrix=M)
    meshes += gun_objs
    log('gun swapped:', len(old_gun), 'old parts,', len(gun_objs), 'new; base', tuple(round(x, 2) for x in base), 'up', tuple(round(x, 3) for x in up))

def principled(m):
    return next((n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'), None) if m and m.use_nodes else None

def see_through(m):
    p = principled(m)
    return p is not None and (p.inputs['Alpha'].is_linked or p.inputs['Alpha'].default_value < 0.99)

# ---------------------------------------------------------------- weathering
def mix(nt, fac, a, b, blend='MIX'):
    n = nt.nodes.new('ShaderNodeMix'); n.data_type = 'RGBA'; n.blend_type = blend; n.clamp_result = True
    ins = [s for s in n.inputs if s.type == 'RGBA']
    for sock, v in ((n.inputs['Factor'], fac), (ins[0], a), (ins[1], b)):
        if isinstance(v, (int, float)): sock.default_value = v
        elif isinstance(v, tuple): sock.default_value = v
        else: nt.links.new(v, sock)
    return next(s for s in n.outputs if s.type == 'RGBA')

def math_(nt, op, a, b=None, clamp=False):
    n = nt.nodes.new('ShaderNodeMath'); n.operation = op; n.use_clamp = clamp
    for i, v in enumerate((a, b)):
        if v is None: continue
        if isinstance(v, (int, float)): n.inputs[i].default_value = v
        else: nt.links.new(v, n.inputs[i])
    return n.outputs[0]

def ramp(nt, v, lo, hi):
    n = nt.nodes.new('ShaderNodeMapRange'); n.inputs['From Min'].default_value = lo; n.inputs['From Max'].default_value = hi; n.clamp = True
    nt.links.new(v, n.inputs['Value']); return n.outputs['Result']

def weather(m, kind):
    nt = m.node_tree; p = principled(m)
    bc = p.inputs['Base Color']
    col = bc.links[0].from_socket if bc.is_linked else None
    if col is None:
        rgb = nt.nodes.new('ShaderNodeRGB'); rgb.outputs[0].default_value = bc.default_value; col = rgb.outputs[0]
    # Tame the palette: no pure white or black, a little less saturation.
    hs = nt.nodes.new('ShaderNodeHueSaturation'); hs.inputs['Saturation'].default_value = 0.82
    nt.links.new(col, hs.inputs['Color'])
    graded = mix(nt, 1.0, hs.outputs['Color'], (0.86, 0.86, 0.86, 1), 'MULTIPLY')
    graded = mix(nt, 1.0, graded, (0.028, 0.026, 0.024, 1), 'ADD')
    tc = nt.nodes.new('ShaderNodeTexCoord'); geo = nt.nodes.new('ShaderNodeNewGeometry')
    # Large patches of uneven paint.
    big = nt.nodes.new('ShaderNodeTexNoise'); big.inputs['Scale'].default_value = 0.35; big.inputs['Detail'].default_value = 3
    nt.links.new(tc.outputs['Object'], big.inputs['Vector'])
    patch = ramp(nt, big.outputs['Fac'], 0.3, 0.7)
    out = mix(nt, math_(nt, 'MULTIPLY', patch, 0.16), graded, (0.40, 0.36, 0.30, 1), 'MULTIPLY')
    # Grime gathered in corners and under things.
    ao = nt.nodes.new('ShaderNodeAmbientOcclusion'); ao.inputs['Distance'].default_value = 0.7; ao.samples = 8; ao.only_local = True
    cav = math_(nt, 'SUBTRACT', 1.0, ao.outputs['AO'], clamp=True)
    out = mix(nt, math_(nt, 'MULTIPLY', ramp(nt, cav, 0.08, 0.8), 0.55), out, (0.12, 0.10, 0.075, 1))
    # Rust and dirt streaks running down vertical surfaces.
    mp = nt.nodes.new('ShaderNodeMapping'); mp.inputs['Scale'].default_value = (5.0, 5.0, 0.22)
    nt.links.new(tc.outputs['Object'], mp.inputs['Vector'])
    sn = nt.nodes.new('ShaderNodeTexNoise'); sn.inputs['Scale'].default_value = 2.2; sn.inputs['Detail'].default_value = 6; sn.inputs['Roughness'].default_value = 0.6
    nt.links.new(mp.outputs['Vector'], sn.inputs['Vector'])
    sep = nt.nodes.new('ShaderNodeSeparateXYZ'); nt.links.new(geo.outputs['Normal'], sep.inputs['Vector'])
    vertical = math_(nt, 'SUBTRACT', 1.0, math_(nt, 'ABSOLUTE', sep.outputs['Z']), clamp=True)
    streak = math_(nt, 'MULTIPLY', ramp(nt, sn.outputs['Fac'], 0.48, 0.68), vertical)
    tint = (0.42, 0.26, 0.15, 1) if kind != 'timber' else (0.30, 0.26, 0.22, 1)
    out = mix(nt, math_(nt, 'MULTIPLY', streak, 0.6), out, tint, 'MULTIPLY')
    # Worn, lighter edges; and rounded edges for the light to catch.
    bev = nt.nodes.new('ShaderNodeBevel'); bev.inputs['Radius'].default_value = 0.018; bev.samples = 6
    nm = p.inputs['Normal'].links[0].from_socket if p.inputs['Normal'].is_linked else None
    if nm is not None: nt.links.new(nm, bev.inputs['Normal'])
    nt.links.new(bev.outputs['Normal'], p.inputs['Normal'])
    vd = nt.nodes.new('ShaderNodeVectorMath'); vd.operation = 'DOT_PRODUCT'
    nt.links.new(bev.outputs['Normal'], vd.inputs[0]); nt.links.new(geo.outputs['Normal'], vd.inputs[1])
    edge = ramp(nt, math_(nt, 'SUBTRACT', 1.0, vd.outputs['Value']), 0.004, 0.06)
    wear = (0.52, 0.47, 0.40, 1) if kind != 'timber' else (0.55, 0.47, 0.36, 1)
    out = mix(nt, math_(nt, 'MULTIPLY', edge, 0.35), out, wear)
    nt.links.new(out, bc)
    for n in nt.nodes:
        if n.type == 'NORMAL_MAP': n.inputs['Strength'].default_value = 0.45
    # Diffuse bake ignores gloss, but keep metals from baking black.
    p.inputs['Metallic'].default_value = 0.0
    if p.inputs['Metallic'].is_linked: nt.links.remove(p.inputs['Metallic'].links[0])

done = set()
for o in meshes:
    for m in o.data.materials:
        if m and m.name not in done and not see_through(m) and principled(m):
            name = m.name.lower()
            weather(m, 'timber' if 'timber' in name or 'deck' in name else 'paint')
            done.add(m.name)
log('weathered', len(done), 'materials')

# ------------------------------------------------------- split into atlases
keep = [o for o in meshes if any(see_through(m) for m in o.data.materials if m)]
bake_objs = [o for o in meshes if o not in keep]
def area(o):
    o.data.calc_loop_triangles()
    s = sum(t.area for t in o.data.loop_triangles)
    sx, sy, sz = o.matrix_world.to_scale()
    return s * abs(sx * sy * sz) ** (2 / 3)
bake_objs.sort(key=area, reverse=True)
total = sum(area(o) for o in bake_objs)
groups, acc, cur = [], 0.0, []
for o in bake_objs:
    cur.append(o); acc += area(o)
    if acc >= total * (len(groups) + 1) / ngroups and len(groups) < ngroups - 1:
        groups.append(cur); cur = []
groups.append(cur)
# The gun gets an atlas of its own so its detail stays sharp.
gun_set = set(gun_objs)
groups = [[o for o in g if o not in gun_set] for g in groups]
groups = [g for g in groups if g]
sizes = [size] * len(groups)
if gun_objs: groups.append(list(gun_objs)); sizes.append(gun_size)
log('area', round(total), 'm2 in', [len(g) for g in groups], 'objects; kept as is:', len(keep))

def join(objs, name):
    bpy.ops.object.select_all(action='DESELECT')
    for o in objs: o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.make_single_user(object=True, obdata=True, material=False)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    if len(objs) > 1: bpy.ops.object.join()
    ob = bpy.context.view_layer.objects.active; ob.name = name; return ob

joined = [join(g, f'part{i}') for i, g in enumerate(groups)]

# ------------------------------------------------------------- light setup
bpy.ops.mesh.primitive_plane_add(size=400, location=(0, 0, -0.3))
ground = bpy.context.active_object
gm = bpy.data.materials.new('ground'); gm.use_nodes = True
principled(gm).inputs['Base Color'].default_value = (0.45, 0.38, 0.27, 1)
ground.data.materials.append(gm)
world = bpy.data.worlds.new('world'); sc.world = world; world.use_nodes = True
bg = world.node_tree.nodes['Background']; bg.inputs['Color'].default_value = (0.70, 0.78, 0.86, 1); bg.inputs['Strength'].default_value = 0.95
world.light_settings.distance = 0.7
sun = bpy.data.lights.new('sun', 'SUN'); sun.energy = 1.0; sun.angle = math.radians(18); sun.color = (1.0, 0.96, 0.9)
so = bpy.data.objects.new('sun', sun); sc.collection.objects.link(so)
so.rotation_euler = (math.radians(38), math.radians(0), math.radians(125))
sc.render.engine = 'CYCLES'; sc.cycles.device = 'CPU'; sc.cycles.samples = samples
sc.render.bake.use_pass_direct = True; sc.render.bake.use_pass_indirect = True; sc.render.bake.use_pass_color = True
sc.render.bake.margin = 8

out_mats = []
for i, ob in enumerate(joined):
    # Cut long surfaces into 4 m pieces so they pack tightly.
    bm = bmesh.new(); bm.from_mesh(ob.data); cut = []
    for axis in (0, 1, 2):
        vals = [v.co[axis] for v in bm.verts]; k = math.floor(min(vals) / 4.0) + 1
        while k * 4.0 < max(vals):
            no = mathutils.Vector((0, 0, 0)); no[axis] = 1; co = mathutils.Vector((0, 0, 0)); co[axis] = k * 4.0
            r = bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=co, plane_no=no)
            cut += [e for e in r['geom_cut'] if isinstance(e, bmesh.types.BMEdge)]; k += 1
    bmesh.ops.split_edges(bm, edges=[e for e in set(cut) if e.is_valid])
    bm.to_mesh(ob.data); bm.free()
    uv = ob.data.uv_layers.new(name='bake'); ob.data.uv_layers.active = uv
    bpy.ops.object.select_all(action='DESELECT'); ob.select_set(True); bpy.context.view_layer.objects.active = ob
    bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.smart_project(angle_limit=math.radians(60), island_margin=0.0, area_weight=0.0, scale_to_bounds=False)
    ebm = bmesh.from_edit_mesh(ob.data); ebm.faces.index_update(); ebm.verts.index_update()
    log('packed', packer.pack(ebm, 'bake', sizes[i], 4)); bmesh.update_edit_mesh(ob.data)
    bpy.ops.object.mode_set(mode='OBJECT')
    img = bpy.data.images.new(f'atlas{i}', sizes[i], sizes[i], alpha=False, float_buffer=True)
    for m in ob.data.materials:
        nt = m.node_tree
        u = nt.nodes.new('ShaderNodeUVMap'); u.uv_map = 'bake'
        tn = nt.nodes.new('ShaderNodeTexImage'); tn.image = img; tn.name = 'BAKE'
        nt.links.new(u.outputs['UV'], tn.inputs['Vector'])
        for n in nt.nodes: n.select = False
        tn.select = True; nt.nodes.active = tn
    log(f'baking part{i}', len(ob.data.polygons), 'faces')
    bpy.ops.object.bake(type='DIFFUSE')
    path = dst.replace('.glb', f'-atlas{i}.png')
    img.filepath_raw = path; img.file_format = 'PNG'
    img.save_render(path)
    log('baked', path)
    # One plain material, like the scan's.
    bm = bpy.data.materials.new(f'baked{i}'); bm.use_nodes = True
    p = principled(bm)
    im8 = bpy.data.images.load(path); im8.colorspace_settings.name = 'sRGB'
    t = bm.node_tree.nodes.new('ShaderNodeTexImage'); t.image = im8
    u = bm.node_tree.nodes.new('ShaderNodeUVMap'); u.uv_map = 'bake'
    bm.node_tree.links.new(u.outputs['UV'], t.inputs['Vector']); bm.node_tree.links.new(t.outputs['Color'], p.inputs['Base Color'])
    p.inputs['Roughness'].default_value = 1.0; p.inputs['Metallic'].default_value = 0.0
    ob.data.materials.clear(); ob.data.materials.append(bm)
    for l in [l.name for l in ob.data.uv_layers if l.name != 'bake']: ob.data.uv_layers.remove(ob.data.uv_layers[l])

bpy.data.objects.remove(ground); bpy.data.objects.remove(so)
bpy.ops.object.select_all(action='DESELECT')
for ob in joined + keep: ob.select_set(True)
bpy.ops.export_scene.gltf(filepath=dst, use_selection=True, export_format='GLB', export_image_format='JPEG', export_jpeg_quality=90, export_apply=True)
log('exported', dst)
