import bpy, sys, os, json, math, shutil, traceback
from mathutils import Vector, Matrix

def emit(kind, obj):
    print(kind + ' ' + json.dumps(obj, ensure_ascii=True), flush=True)

def norm(n):
    return ''.join(ch for ch in n.lower() if ch.isalnum())

def side_of(name):
    n = name.lower()
    if 'left' in n or '_l_' in n or n.endswith(('.l', '_l', '-l')) or n.startswith(('l_', 'l.')):
        return 'L'
    if 'right' in n or '_r_' in n or n.endswith(('.r', '_r', '-r')) or n.startswith(('r_', 'r.')):
        return 'R'
    return None

def main():
    argv = sys.argv[sys.argv.index('--') + 1:]
    vrm, out_blend, target = argv[0], argv[1], float(argv[2])
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    tmp = os.path.splitext(out_blend)[0] + '_import.glb'
    shutil.copyfile(vrm, tmp)
    try:
        bpy.ops.import_scene.gltf(filepath=tmp, bone_heuristic='BLENDER')
    except TypeError:
        bpy.ops.import_scene.gltf(filepath=tmp)
    scene = bpy.context.scene
    vl = bpy.context.view_layer
    arms = [o for o in scene.objects if o.type == 'ARMATURE']
    if len(arms) != 1:
        raise RuntimeError('armature=%d' % len(arms))
    arm = arms[0]
    skinned = [o for o in scene.objects if o.type == 'MESH' and any(m.type == 'ARMATURE' for m in o.modifiers)]
    if not skinned:
        raise RuntimeError('no skinned mesh')
    nshape = sum(len(o.data.shape_keys.key_blocks) if o.data.shape_keys else 0 for o in skinned)
    def zrange():
        vl.update()
        dg = bpy.context.evaluated_depsgraph_get()
        lo, hi = 1e9, -1e9
        for o in skinned:
            ev = o.evaluated_get(dg)
            me = ev.to_mesh()
            m = ev.matrix_world.copy()
            for v in me.vertices:
                z = (m @ v.co).z
                lo = min(lo, z)
                hi = max(hi, z)
            ev.to_mesh_clear()
        return lo, hi
    lo, hi = zrange()
    h0 = hi - lo
    f = 1.55 / h0
    tops = [o for o in scene.objects if o.parent is None]
    for o in tops:
        o.location = o.location * f
        o.scale = o.scale * f
    lo2, hi2 = zrange()
    for o in tops:
        o.location.z -= lo2
    vl.update()

    AW = arm.matrix_world.copy()
    AWi3 = AW.inverted().to_3x3()
    bones = arm.data.bones
    def H(n):
        return AW @ bones[n].head_local
    def cands(key):
        return [b.name for b in bones if key in norm(b.name)]
    hips = min(cands('hips'), key=len)
    def find(key, side):
        c = cands(key)
        s = [n for n in c if side_of(n) == side]
        if s:
            return min(s, key=len)
        if len(c) < 2:
            raise RuntimeError('no bone %s %s' % (key, side))
        hx0 = H(hips).x
        fx = lambda n: H(n).x - hx0
        return max(c, key=fx) if side == 'L' else min(c, key=fx)
    B = {}
    for k in ('upperarm', 'lowerarm'):
        for s in ('L', 'R'):
            B[k + s] = find(k, s)
    def PH(n):
        return AW @ arm.pose.bones[n].head
    def ang(s):
        v = PH(B['lowerarm' + s]) - PH(B['upperarm' + s])
        return math.degrees(math.acos(max(-1.0, min(1.0, -v.z / max(v.length, 1e-9)))))
    def rot(key, axis_w, deg, dir_w):
        pb = arm.pose.bones[B[key]]
        vl.update()
        M = pb.matrix.copy()
        hd = M.translation.copy()
        tail0 = AW @ pb.tail
        ax = (AWi3 @ Vector(axis_w)).normalized()
        best = None
        for sg in (1.0, -1.0):
            Rm = Matrix.Translation(hd) @ Matrix.Rotation(math.radians(deg * sg), 4, ax) @ Matrix.Translation(-hd)
            pb.matrix = Rm @ M
            vl.update()
            score = (AW @ pb.tail - tail0).dot(Vector(dir_w))
            if best is None or score > best[0]:
                best = (score, Rm)
        pb.matrix = best[1] @ M
        vl.update()
    a_before = (ang('L') + ang('R')) / 2.0
    for s in ('L', 'R'):
        d = ang(s) - target
        if abs(d) > 0.5:
            rot('upperarm' + s, (0, 1, 0), d, (0.0, 0.0, -1.0) if d > 0 else (0.0, 0.0, 1.0))
    a_posed = (ang('L') + ang('R')) / 2.0

    for o in skinned:
        if o.data.shape_keys:
            o.shape_key_clear()
        for m in [m for m in o.modifiers if m.type == 'ARMATURE']:
            for x in scene.objects:
                x.select_set(False)
            vl.objects.active = o
            o.select_set(True)
            bpy.ops.object.modifier_apply(modifier=m.name)
    for x in scene.objects:
        x.select_set(False)
    vl.objects.active = arm
    arm.select_set(True)
    bpy.ops.object.mode_set(mode='POSE')
    bpy.ops.pose.armature_apply(selected=False)
    bpy.ops.object.mode_set(mode='OBJECT')
    for x in scene.objects:
        x.select_set(False)
    body = max(skinned, key=lambda o: len(o.data.vertices))
    for o in skinned:
        o.select_set(True)
    vl.objects.active = body
    if len(skinned) > 1:
        bpy.ops.object.join()
    m = body.modifiers.new('Armature', 'ARMATURE')
    m.object = arm
    for o in list(scene.objects):
        if o is not arm and o is not body:
            bpy.data.objects.remove(o, do_unlink=True)
    vl.update()
    a_after = (ang('L') + ang('R')) / 2.0
    bpy.ops.wm.save_as_mainfile(filepath=out_blend, check_existing=False)
    try:
        os.remove(tmp)
    except Exception:
        pass
    emit('T17PREP', {'meshes': len(skinned), 'verts': len(body.data.vertices), 'bones': len(bones),
                     'shape_keys': nshape, 'height0': round(h0, 4), 'scale': round(f, 4),
                     'angle_before': round(a_before, 1), 'angle_posed': round(a_posed, 1), 'angle_after': round(a_after, 1)})

try:
    main()
    print('T17DONE', flush=True)
except Exception:
    print('T17ERR ' + traceback.format_exc().replace('\n', ' | '), flush=True)
    sys.exit(1)