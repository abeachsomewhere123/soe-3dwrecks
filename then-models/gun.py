# A 6-inch breech-loading gun of the 1880s on a Vavasseur central-pivot
# mounting, with a shield, modelled in Blender. Local frame: origin on the
# deck at the pivot, +X towards the muzzle, Z up, Y to port (Blender's frame
# for a glTF ship with +X forward). Sizes in metres, after a 6-inch BL gun
# (about 4.4 m overall, axis about 1.4 m above the deck) and the preserved
# mounting photographed in Victoria.
#
#   build(location=(x, y, z), heading=0) -> list of mesh objects
#   python3 gun.py preview.png   renders the gun on its own
import bpy, bmesh, math, sys
from mathutils import Vector, Matrix

AXIS = 1.40          # gun axis above the deck
TRUN_X = 0.0         # trunnions over the pivot

def mat(name, rgb, rough=0.55, metal=0.0):
    m = bpy.data.materials.get(name)
    if m: return m
    m = bpy.data.materials.new(name); m.use_nodes = True
    p = m.node_tree.nodes['Principled BSDF']
    p.inputs['Base Color'].default_value = (*rgb, 1); p.inputs['Roughness'].default_value = rough; p.inputs['Metallic'].default_value = metal
    return m

def materials():
    return {
        'gun': mat('gunBlack', (0.035, 0.036, 0.038), 0.45, 0.3),
        'mount': mat('gunMount', (0.05, 0.052, 0.055), 0.6, 0.2),
        'shield': mat('gunShield', (0.06, 0.062, 0.066), 0.65, 0.2),
        'bright': mat('gunBright', (0.42, 0.42, 0.40), 0.3, 0.9),
        'brass': mat('gunBrass', (0.55, 0.40, 0.17), 0.35, 0.9),
        'bore': mat('gunBore', (0.01, 0.01, 0.01), 0.8, 0.0),
        'timber': mat('gunTimber', (0.32, 0.22, 0.13), 0.8, 0.0),
    }

OBJS = []
def obj_from_bm(bm, name, material, bevel=0.0, smooth=30):
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(ob)
    me.materials.append(material)
    if bevel:
        md = ob.modifiers.new('bevel', 'BEVEL'); md.width = bevel; md.segments = 2; md.limit_method = 'ANGLE'; md.angle_limit = math.radians(40)
        md.harden_normals = False
    bpy.context.view_layer.objects.active = ob; ob.select_set(True)
    for md in list(ob.modifiers): bpy.ops.object.modifier_apply(modifier=md.name)
    ob.select_set(False)
    if smooth:
        for poly in ob.data.polygons: poly.use_smooth = True
        try:
            bpy.context.view_layer.objects.active = ob; ob.select_set(True)
            bpy.ops.object.shade_smooth_by_angle(angle=math.radians(smooth)); ob.select_set(False)
        except Exception:
            pass
    OBJS.append(ob)
    return ob

def box(name, material, size, loc, rot=(0, 0, 0), bevel=0.01):
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=Vector(size), verts=bm.verts)
    bmesh.ops.rotate(bm, verts=bm.verts, cent=(0, 0, 0), matrix=Matrix.Rotation(rot[0], 3, 'X') @ Matrix.Rotation(rot[1], 3, 'Y') @ Matrix.Rotation(rot[2], 3, 'Z'))
    bmesh.ops.translate(bm, vec=Vector(loc), verts=bm.verts)
    return obj_from_bm(bm, name, material, bevel)

def cyl(name, material, r, depth, loc, axis='Z', seg=24, bevel=0.006, r2=None):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r, radius2=r if r2 is None else r2, depth=depth)
    if axis == 'X': bmesh.ops.rotate(bm, verts=bm.verts, cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi / 2, 3, 'Y'))
    if axis == 'Y': bmesh.ops.rotate(bm, verts=bm.verts, cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi / 2, 3, 'X'))
    bmesh.ops.translate(bm, vec=Vector(loc), verts=bm.verts)
    return obj_from_bm(bm, name, material, bevel)

def lathe(name, material, profile, seg=48, axis_loc=(0, 0, 0)):
    """profile: [(x, r), ...] along +X; spun about the X axis."""
    bm = bmesh.new()
    verts = [bm.verts.new((x, 0, r)) for x, r in profile]
    edges = [bm.edges.new((verts[i], verts[i + 1])) for i in range(len(verts) - 1)]
    bmesh.ops.spin(bm, geom=verts + edges, cent=(0, 0, 0), axis=(1, 0, 0), angle=math.radians(360), steps=seg, use_merge=True)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bmesh.ops.translate(bm, vec=Vector(axis_loc), verts=bm.verts)
    return obj_from_bm(bm, name, material, 0.0, smooth=50)

def plate(name, material, outline, thickness, plane='XZ', offset=0.0, bevel=0.008, holes=()):
    """A flat plate from a 2D outline, extruded `thickness` along the third axis."""
    bm = bmesh.new()
    vs = [bm.verts.new((a, 0, b) if plane == 'XZ' else (0, a, b) if plane == 'YZ' else (a, b, 0)) for a, b in outline]
    f = bm.faces.new(vs)
    n = {'XZ': Vector((0, 1, 0)), 'YZ': Vector((1, 0, 0)), 'XY': Vector((0, 0, 1))}[plane]
    r = bmesh.ops.extrude_face_region(bm, geom=[f])
    bmesh.ops.translate(bm, vec=n * thickness, verts=[v for v in r['geom'] if isinstance(v, bmesh.types.BMVert)])
    bmesh.ops.translate(bm, vec=n * (offset - thickness / 2), verts=bm.verts)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return obj_from_bm(bm, name, material, bevel, smooth=0)

def bolts(name, material, points, r=0.018, h=0.016, normal='Y'):
    """Round-headed bolts (low cones) at points, facing along +/-normal."""
    bm = bmesh.new()
    for (p, sign) in points:
        g = bmesh.ops.create_cone(bm, cap_ends=True, segments=8, radius1=r, radius2=r * 0.55, depth=h)
        vs = g['verts']
        rot = {'Y': Matrix.Rotation(-sign * math.pi / 2, 3, 'X'), 'X': Matrix.Rotation(sign * math.pi / 2, 3, 'Y'), 'Z': Matrix.Rotation(0 if sign > 0 else math.pi, 3, 'X')}[normal]
        bmesh.ops.rotate(bm, verts=vs, cent=(0, 0, 0), matrix=rot)
        off = {'Y': Vector((0, sign * h / 2, 0)), 'X': Vector((sign * h / 2, 0, 0)), 'Z': Vector((0, 0, sign * h / 2))}[normal]
        bmesh.ops.translate(bm, vec=Vector(p) + off, verts=vs)
    return obj_from_bm(bm, name, material, 0.0, smooth=0)

def handwheel(name, material, r, loc, axis='Y', spokes=5):
    bm = bmesh.new()
    rim = bmesh.ops.create_circle(bm, cap_ends=False, segments=32, radius=r)
    # Tube the rim: a torus from a small circle swept round.
    bm.free(); bm = bmesh.new()
    seg, tseg, tr = 32, 8, 0.016
    rings = []
    for i in range(seg):
        a = 2 * math.pi * i / seg; ring = []
        for j in range(tseg):
            b = 2 * math.pi * j / tseg
            rr = r + tr * math.cos(b)
            ring.append(bm.verts.new((rr * math.cos(a), rr * math.sin(a), tr * math.sin(b))))
        rings.append(ring)
    for i in range(seg):
        for j in range(tseg):
            a, b = rings[i], rings[(i + 1) % seg]
            bm.faces.new((a[j], b[j], b[(j + 1) % tseg], a[(j + 1) % tseg]))
    for k in range(spokes):
        a = 2 * math.pi * k / spokes
        g = bmesh.ops.create_cone(bm, cap_ends=True, segments=6, radius1=0.011, radius2=0.011, depth=r)
        bmesh.ops.rotate(bm, verts=g['verts'], cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi / 2, 3, 'Y'))
        bmesh.ops.translate(bm, vec=(r / 2, 0, 0), verts=g['verts'])
        bmesh.ops.rotate(bm, verts=g['verts'], cent=(0, 0, 0), matrix=Matrix.Rotation(a, 3, 'Z'))
    g = bmesh.ops.create_cone(bm, cap_ends=True, segments=12, radius1=0.035, radius2=0.035, depth=0.06)
    # handle knob on the rim
    k = bmesh.ops.create_cone(bm, cap_ends=True, segments=8, radius1=0.014, radius2=0.012, depth=0.1)
    bmesh.ops.translate(bm, vec=(r, 0, 0.05), verts=k['verts'])
    rot = {'Y': Matrix.Rotation(math.pi / 2, 3, 'X'), 'X': Matrix.Rotation(math.pi / 2, 3, 'Y'), 'Z': Matrix.Identity(3)}[axis]
    bmesh.ops.rotate(bm, verts=bm.verts, cent=(0, 0, 0), matrix=rot)
    bmesh.ops.translate(bm, vec=Vector(loc), verts=bm.verts)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return obj_from_bm(bm, name, material, 0.0, smooth=60)

def build(location=(0, 0, 0), heading=0.0, matrix=None):
    OBJS.clear()
    M = materials()
    # ── Base: the ring the mounting turns on, bolted down, and the turntable.
    lathe('gunRing', M['mount'], [(0, 0.0), (0, 1.32), (0.07, 1.32), (0.08, 1.24), (0.20, 1.22), (0.21, 1.10), (0.21, 0.0)][::1], seg=64)
    for o in OBJS[-1:]:
        o.rotation_euler = (0, -math.pi / 2, 0); bpy.context.view_layer.objects.active = o; o.select_set(True)
        bpy.ops.object.transform_apply(rotation=True); o.select_set(False)
    ring_bolts = [((1.28 * math.cos(2 * math.pi * k / 32), 1.28 * math.sin(2 * math.pi * k / 32), 0.07), 1) for k in range(32)]
    bolts('gunRingBolts', M['mount'], ring_bolts, r=0.024, h=0.03, normal='Z')
    cyl('gunTurntable', M['mount'], 1.08, 0.08, (0, 0, 0.25), seg=64, bevel=0.01)
    # ── Carriage: two bracket plates with angle-iron edges and rivets.
    gap = 0.50                                   # half the distance between the brackets
    prof = [(-1.05, 0.29), (1.00, 0.29), (0.98, 0.70), (0.55, AXIS - 0.12), (0.25, AXIS + 0.02), (-0.35, AXIS + 0.10), (-1.0, AXIS - 0.30), (-1.05, 0.60)]
    for side, sgn in (('P', 1), ('S', -1)):
        plate(f'gunBracket{side}', M['mount'], prof, 0.045, 'XZ', offset=sgn * gap)
        # angle iron flanges round the top and front edges, turned outwards
        edge = prof[1:7]
        for i in range(len(edge) - 1):
            (x0, z0), (x1, z1) = edge[i], edge[i + 1]
            L = math.hypot(x1 - x0, z1 - z0); ang = math.atan2(z1 - z0, x1 - x0)
            box(f'gunFlange{side}{i}', M['mount'], (L + 0.02, 0.09, 0.02), ((x0 + x1) / 2, sgn * (gap + 0.045), (z0 + z1) / 2), rot=(0, -ang, 0), bevel=0.004)
        pts = []
        for i in range(len(edge) - 1):
            (x0, z0), (x1, z1) = edge[i], edge[i + 1]
            n = max(2, int(math.hypot(x1 - x0, z1 - z0) / 0.12))
            for k in range(n):
                t = (k + 0.5) / n; pts.append(((x0 + (x1 - x0) * t, sgn * (gap + 0.025), z0 + (z1 - z0) * t - 0.07), sgn))
        for k in range(14):                       # foot rivets
            pts.append(((-1.0 + k * 0.15, sgn * (gap + 0.025), 0.36), sgn))
        bolts(f'gunRivets{side}', M['mount'], pts, r=0.012, h=0.01, normal='Y')
        box(f'gunFoot{side}', M['mount'], (2.1, 0.12, 0.04), (-0.02, sgn * (gap + 0.04), 0.31), bevel=0.005)
        # trunnion cap block
        box(f'gunCap{side}', M['mount'], (0.34, 0.12, 0.16), (TRUN_X, sgn * (gap + 0.02), AXIS - 0.02), bevel=0.012)
        bolts(f'gunCapBolts{side}', M['mount'], [((TRUN_X - 0.12, sgn * (gap + 0.08), AXIS + 0.04), sgn), ((TRUN_X + 0.12, sgn * (gap + 0.08), AXIS + 0.04), sgn)], r=0.02, h=0.02)
    # transoms between the brackets
    for x, z, h in ((-0.9, 0.55, 0.45), (0.85, 0.55, 0.45), (0.1, 0.40, 0.18)):
        box('gunTransom', M['mount'], (0.10, 2 * gap, h), (x, 0, z), bevel=0.008)
    # recoil cylinders under the slide, rising to the rear
    for y in (-0.22, 0.22):
        c = cyl('gunRecoil', M['mount'], 0.085, 1.5, (0, 0, 0), axis='X', seg=20)
        c.rotation_euler = (0, math.radians(8), 0); c.location = (-0.1, y, 0.86)
        bpy.context.view_layer.objects.active = c; c.select_set(True); bpy.ops.object.transform_apply(location=True, rotation=True); c.select_set(False)
    # ── Elevating gear on the port bracket: toothed arc, gearbox, handwheel.
    arc = []
    for k in range(13):
        a = math.radians(-70 + k * 11.7)
        arc.append((TRUN_X - 0.55 * math.sin(a) - 0.2, AXIS - 0.55 * math.cos(a)))
    arc_in = [(x + (TRUN_X - 0.2 - x) * 0.25, z + (AXIS - z) * 0.25) for x, z in arc]
    plate('gunElevArc', M['mount'], arc + arc_in[::-1], 0.03, 'XZ', offset=gap + 0.11, bevel=0.004)
    cyl('gunGearbox', M['mount'], 0.15, 0.16, (-0.62, gap + 0.16, 0.92), axis='Y', seg=24, bevel=0.01)
    cyl('gunGearShaft', M['bright'], 0.022, 0.28, (-0.62, gap + 0.34, 0.92), axis='Y', seg=10)
    handwheel('gunElevWheel', M['mount'], 0.24, (-0.62, gap + 0.47, 0.92), axis='Y')
    # training gear: housing at the front and a handwheel on the starboard side
    cyl('gunTrainDrum', M['mount'], 0.30, 0.14, (0.78, gap + 0.16, 0.62), axis='Y', seg=32, bevel=0.012)
    bolts('gunTrainBolts', M['mount'], [((0.78 + 0.24 * math.cos(2 * math.pi * k / 10), gap + 0.23, 0.62 + 0.24 * math.sin(2 * math.pi * k / 10)), 1) for k in range(10)], r=0.016, h=0.014)
    cyl('gunTrainShaft', M['bright'], 0.022, 0.45, (-0.75, -(gap + 0.2), 0.72), axis='Y', seg=10)
    handwheel('gunTrainWheel', M['mount'], 0.22, (-0.75, -(gap + 0.43), 0.72), axis='Y')
    box('gunTrainBox', M['mount'], (0.24, 0.16, 0.30), (-0.75, -(gap + 0.08), 0.55), bevel=0.01)
    # ── The gun: breech ring, hoops, trunnion band, chase, muzzle swell, bore.
    prof = [(-1.62, 0.0), (-1.62, 0.17), (-1.60, 0.20), (-1.56, 0.235), (-1.30, 0.24), (-1.29, 0.228), (-1.02, 0.228),
            (-1.01, 0.236), (-0.70, 0.236), (-0.69, 0.226), (-0.40, 0.226), (-0.39, 0.25), (0.40, 0.25), (0.42, 0.205),
            (1.20, 0.18), (2.10, 0.150), (2.52, 0.136), (2.62, 0.150), (2.74, 0.158), (2.80, 0.152), (2.82, 0.140),
            (2.82, 0.076), (2.40, 0.076)]
    gun = lathe('gunBarrel', M['gun'], prof, seg=48)
    bore = lathe('gunBoreDark', M['bore'], [(2.815, 0.0755), (2.0, 0.0755), (2.0, 0.0)], seg=24)
    cyl('gunTrunnions', M['gun'], 0.10, 2 * gap + 0.05, (TRUN_X, 0, 0), axis='Y', seg=24)
    # breech: screw block face, carrier on the starboard side, lever
    cyl('gunBreechBlock', M['bright'], 0.165, 0.05, (-1.64, 0, 0), axis='X', seg=32)
    for k in range(6):
        a = 2 * math.pi * k / 6
        box('gunBreechThread', M['bright'], (0.03, 0.02, 0.09), (-1.665, 0.11 * math.sin(a), 0.11 * math.cos(a)), rot=(a, 0, 0), bevel=0.003)
    box('gunCarrier', M['mount'], (0.08, 0.12, 0.40), (-1.70, -0.16, 0), bevel=0.01)
    cyl('gunHinge', M['bright'], 0.03, 0.46, (-1.66, -0.22, 0), axis='Z', seg=12)
    lv = cyl('gunLever', M['bright'], 0.016, 0.55, (0, 0, 0), axis='X', seg=8)
    lv.rotation_euler = (0, 0, math.radians(35)); lv.location = (-1.9, -0.05, 0.08)
    cyl('gunLeverKnob', M['bright'], 0.03, 0.06, (-1.9 - 0.27 * math.cos(math.radians(35)), -0.05 - 0.27 * math.sin(math.radians(35)), 0.08), axis='Z', seg=12)
    # sight on the port side
    box('gunSightBar', M['brass'], (0.5, 0.03, 0.03), (-0.9, 0.29, 0.20), bevel=0.003)
    box('gunSightPost', M['brass'], (0.03, 0.03, 0.12), (-1.12, 0.29, 0.27), bevel=0.003)
    for ob in OBJS:
        if ob.name.startswith(('gunBarrel', 'gunBoreDark', 'gunTrunnions', 'gunBreech', 'gunCarrier', 'gunHinge', 'gunLever', 'gunSight')):
            ob.location.z += AXIS
            ob.rotation_euler.y -= math.radians(2)            # slight elevation
    # ── Shield: front plate with the gun port, hood curving forward, side wings.
    fx = 0.95                                    # front plate position
    W, top, base = 1.2, 2.35, 0.48
    port_w, port_lo, port_hi = 0.30, AXIS - 0.36, AXIS + 0.34
    # front plate in the YZ plane, in pieces round the gun port
    for a0, a1, z0, z1 in ((-W, -port_w, base, top), (port_w, W, base, top), (-port_w, port_w, port_hi, top), (-port_w, port_w, base, port_lo)):
        plate('gunShieldFront', M['shield'], [(a0, z0), (a1, z0), (a1, z1), (a0, z1)], 0.035, 'YZ', offset=fx)
    # a doubling plate round the port
    for a0, a1, z0, z1 in ((-port_w - 0.12, -port_w, port_lo - 0.12, port_hi + 0.12), (port_w, port_w + 0.12, port_lo - 0.12, port_hi + 0.12),
                           (-port_w, port_w, port_hi, port_hi + 0.12), (-port_w, port_w, port_lo - 0.12, port_lo)):
        plate('gunShieldDoubler', M['shield'], [(a0, z0), (a1, z0), (a1, z1), (a0, z1)], 0.02, 'YZ', offset=fx + 0.027)
    # hood: a plate bent over the top, curling down at the front and running aft
    bm = bmesh.new()
    prof_h = [(fx - 1.25, top + 0.04), (fx - 0.6, top + 0.02), (fx, top)]
    for k in range(1, 7):
        a = math.radians(40 * k / 6)
        prof_h.append((fx + 0.55 * math.sin(a), top + 0.55 * (1 - math.cos(a))))
    rows = []
    for y in (-W - 0.05, W + 0.05):
        rows.append([bm.verts.new((x, y, z)) for x, z in prof_h])
    for i in range(len(prof_h) - 1):
        bm.faces.new((rows[0][i], rows[0][i + 1], rows[1][i + 1], rows[1][i]))
    me_h = obj_from_bm(bm, 'gunShieldHood', M['shield'], 0.0, smooth=40)
    sol = me_h.modifiers.new('t', 'SOLIDIFY'); sol.thickness = 0.03
    bpy.context.view_layer.objects.active = me_h; me_h.select_set(True); bpy.ops.object.modifier_apply(modifier='t'); me_h.select_set(False)
    for sgn in (1, -1):
        wing = [(fx, base), (fx, top), (fx - 1.1, top + 0.08), (fx - 1.1, AXIS + 0.1), (fx - 0.55, base)]
        plate('gunShieldWing', M['shield'], wing, 0.03, 'XZ', offset=sgn * W)
        # edge bolts on the wing
        pts = [((fx - 0.04, sgn * (W + 0.016), base + k * (top - base) / 12), sgn) for k in range(13)]
        pts += [((fx - 0.08 - k * 0.09, sgn * (W + 0.016), top - 0.04), sgn) for k in range(11)]
        bolts('gunShieldBolts', M['shield'], pts, r=0.014, h=0.012)
    # bolts along the front plate edges and round the port
    pts = [((fx + 0.018, -W + 0.06 + k * (2 * W - 0.12) / 24, top - 0.06), 1) for k in range(25)]
    pts += [((fx + 0.018, s * (W - 0.06), base + 0.06 + k * (top - base - 0.12) / 14), 1) for s in (1, -1) for k in range(15)]
    pts += [((fx + 0.018, s * (port_w + 0.06), port_lo + k * (top - port_lo - 0.6) / 6), 1) for s in (1, -1) for k in range(6)]
    bolts('gunShieldFrontBolts', M['shield'], pts, r=0.015, h=0.012, normal='X')
    # struts from the brackets up to the shield
    for sgn in (1, -1):
        s = cyl('gunShieldStrut', M['mount'], 0.035, 1.0, (0, 0, 0), axis='X', seg=10)
        s.rotation_euler = (0, math.radians(-30), 0); s.location = (0.55, sgn * (gap + 0.25), 1.55)
        bpy.context.view_layer.objects.active = s; s.select_set(True); bpy.ops.object.transform_apply(location=True, rotation=True); s.select_set(False)
    # ── Place the whole mounting.
    T = matrix if matrix is not None else Matrix.Translation(Vector(location)) @ Matrix.Rotation(heading, 4, 'Z')
    for ob in OBJS:
        ob.matrix_world = T @ ob.matrix_world
        bpy.context.view_layer.objects.active = ob; ob.select_set(True)
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True); ob.select_set(False)
    return list(OBJS)

if __name__ == '__main__':
    out = sys.argv[1] if len(sys.argv) > 1 else 'gun.png'
    bpy.ops.wm.read_factory_settings(use_empty=True)
    obs = build()
    print('objects', len(obs), 'triangles', sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in obs))
    sc = bpy.context.scene
    bpy.ops.mesh.primitive_plane_add(size=20)
    g = bpy.data.materials.new('deck'); g.use_nodes = True; g.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = (0.25, 0.2, 0.15, 1)
    bpy.context.active_object.data.materials.append(g)
    w = bpy.data.worlds.new('w'); sc.world = w; w.use_nodes = True; w.node_tree.nodes['Background'].inputs['Strength'].default_value = 0.8
    w.node_tree.nodes['Background'].inputs['Color'].default_value = (0.75, 0.82, 0.9, 1)
    sun = bpy.data.lights.new('s', 'SUN'); sun.energy = 2.5; sun.angle = math.radians(10)
    so = bpy.data.objects.new('s', sun); sc.collection.objects.link(so); so.rotation_euler = (math.radians(40), 0, math.radians(150))
    cam = bpy.data.cameras.new('c'); cam.lens = 40
    co = bpy.data.objects.new('c', cam); sc.collection.objects.link(co); sc.camera = co
    sc.render.engine = 'CYCLES'; sc.cycles.device = 'CPU'; sc.cycles.samples = int(sys.argv[2]) if len(sys.argv) > 2 else 24
    sc.render.resolution_x, sc.render.resolution_y = 960, 640
    try: sc.cycles.use_denoising = True
    except Exception: pass
    views = [((5.6, 4.0, 2.6), (0.4, 0, 1.0)), ((-5.0, -3.6, 2.8), (-0.4, 0, 1.0)), ((0.8, 5.2, 1.6), (0, 0, 1.1))]
    for i, (p, t) in enumerate(views):
        co.location = p
        d = Vector(t) - Vector(p); co.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
        sc.render.filepath = out.replace('.png', f'-{i}.png'); bpy.ops.render.render(write_still=True)
    print('rendered')
