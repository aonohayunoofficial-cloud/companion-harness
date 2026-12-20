import bpy, bmesh, sys, os, json, math, traceback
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
    out_dir, tag, save_path = argv[0], argv[1], argv[2]
    scene = bpy.context.scene
    vl = bpy.context.view_layer
    arms = [o for o in scene.objects if o.type == 'ARMATURE']
    meshes = [o for o in scene.objects if o.type == 'MESH' and len(o.vertex_groups) > 0]
    if len(arms) != 1 or not meshes:
        raise RuntimeError('armature=%d mesh_with_groups=%d' % (len(arms), len(meshes)))
    arm = arms[0]
    mesh = max(meshes, key=lambda o: len(o.data.vertices))
    def reset():
        for pb in arm.pose.bones:
            pb.matrix_basis = Matrix.Identity(4)
        vl.update()
    reset()
    AW = arm.matrix_world.copy()
    AWi = AW.inverted()
    AWi3 = AWi.to_3x3()
    bones = arm.data.bones
    def H(n):
        return AW @ arm.data.bones[n].head_local
    def T(n):
        return AW @ arm.data.bones[n].tail_local
    hc = [b.name for b in bones if 'hips' in norm(b.name)]
    if not hc:
        raise RuntimeError('no bone hips')
    hips = min(hc, key=len)
    def find(key, side=None):
        c = [b.name for b in bones if key in norm(b.name)]
        if not c:
            raise RuntimeError('no bone ' + key)
        if side is None:
            return min(c, key=len)
        s = [n for n in c if side_of(n) == side]
        if s:
            return min(s, key=len)
        if len(c) < 2:
            raise RuntimeError('no bone %s %s' % (key, side))
        hx0 = H(hips).x
        fx = lambda n: H(n).x - hx0
        return max(c, key=fx) if side == 'L' else min(c, key=fx)
    B = {'hips': hips}
    for k in ('upperarm', 'lowerarm', 'hand'):
        for s in 'LR':
            B[k + s] = find(k, s)
    FRONT = Vector((0.0, -1.0, 0.0))
    UP = (0.0, 0.0, 1.0)

    def eval_co():
        vl.update()
        dg = bpy.context.evaluated_depsgraph_get()
        ev = mesh.evaluated_get(dg)
        me = ev.to_mesh()
        m = ev.matrix_world.copy()
        co = [m @ v.co for v in me.vertices]
        ev.to_mesh_clear()
        return co
    co = eval_co()
    nv = len(co)
    dh = H(hips)
    hx = dh.x
    shp = {s: H(B['upperarm' + s]) for s in 'LR'}
    plane = 0.8 * min(abs(shp[s].x - hx) for s in 'LR')
    shz = min(shp[s].z for s in 'LR')
    torso = [i for i, p in enumerate(co) if abs(p.x - hx) <= plane and dh.z - 0.05 <= p.z <= shz + 0.02]

    def section(J, d, rad):
        u = d.normalized()
        pts = []
        for slab in (0.008, 0.014, 0.022):
            pts = []
            for p in co:
                q = p - J
                a = q.dot(u)
                if abs(a) > slab:
                    continue
                if (q - u * a).length > rad:
                    continue
                pts.append(p)
            if len(pts) >= 12:
                break
        if len(pts) < 12:
            return None
        c = Vector((0.0, 0.0, 0.0))
        for p in pts:
            c += p
        c /= len(pts)
        c = c - u * (c - J).dot(u)
        r = sum(((p - c) - u * (p - c).dot(u)).length for p in pts) / len(pts)
        return c, (J - c).length, r, len(pts)
    def joints():
        return {s: (H(B['upperarm' + s]), H(B['lowerarm' + s]), H(B['hand' + s]), T(B['hand' + s])) for s in 'LR'}
    def ratios(J):
        out = {}
        for s in 'LR':
            S, E, W, Tp = J[s]
            a = section((S + E) / 2.0, E - S, 0.055)
            b = section(E, W - S, 0.055)
            out[s] = {'upper': round(a[1] / max(a[2], 1e-4), 2) if a else -1,
                      'elbow': round(b[1] / max(b[2], 1e-4), 2) if b else -1}
        return out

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
    def pose_raise(s):
        reset()
        rot('upperarm' + s, (0, 1, 0), 55, UP)
        rot('lowerarm' + s, (0, 1, 0), 35, UP)
    def torso_move():
        res = {}
        red = set()
        for s in 'LR':
            pose_raise(s)
            cur = eval_co()
            mv = [(i, (cur[i] - co[i]).length) for i in torso]
            res[s] = {'max_mm': round(max(d for _, d in mv) * 1000, 1) if mv else 0.0,
                      'r20': round(sum(1 for _, d in mv if d > 0.02) / max(len(mv), 1), 4)}
            red |= set(i for i, d in mv if d > 0.03)
        reset()
        return res, red

    scene.render.engine = 'BLENDER_WORKBENCH'
    scene.render.resolution_x = 384
    scene.render.resolution_y = 384
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    shd = scene.display.shading
    shd.light = 'STUDIO'
    me = mesh.data
    ca = None
    try:
        ca = me.color_attributes.new('T17C', 'FLOAT_COLOR', 'POINT')
    except Exception:
        ca = None
    def paint(red):
        if ca is None:
            return
        flat = []
        for i in range(nv):
            flat.extend((0.85, 0.1, 0.1, 1.0) if i in red else (0.75, 0.75, 0.75, 1.0))
        ca.data.foreach_set('color', flat)
        for fn in (lambda: setattr(me.color_attributes, 'active_color', ca),
                   lambda: setattr(me.attributes, 'default_color_name', 'T17C'),
                   lambda: setattr(me.color_attributes, 'render_color_index', [x.name for x in me.color_attributes].index('T17C'))):
            try:
                fn()
            except Exception:
                pass
    for o in scene.objects:
        if o.type == 'MESH' and o is not mesh:
            o.hide_render = True
    arm.hide_render = True
    mesh.color = (0.8, 0.8, 0.8, 1.0)
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=16, v_segments=10, radius=0.012)
    sm = bpy.data.meshes.new('T17J')
    bm.to_mesh(sm)
    bm.free()
    balls = []
    def clear_balls():
        for o in balls:
            bpy.data.objects.remove(o, do_unlink=True)
        balls.clear()
    def set_balls(J):
        clear_balls()
        for s in 'LR':
            for p in J[s][:3]:
                o = bpy.data.objects.new('T17J', sm)
                o.location = p
                o.color = (1.0, 0.0, 0.0, 1.0)
                scene.collection.objects.link(o)
                balls.append(o)
    cd = bpy.data.cameras.new('T17Cam')
    cd.type = 'ORTHO'
    cam = bpy.data.objects.new('T17Cam', cd)
    scene.collection.objects.link(cam)
    scene.camera = cam
    cells = os.path.join(out_dir, 'cells')
    os.makedirs(cells, exist_ok=True)
    def render(name, c, d, scale):
        cd.ortho_scale = scale
        cam.location = c + d
        cam.rotation_euler = (c - cam.location).to_track_quat('-Z', 'Y').to_euler()
        scene.render.filepath = os.path.join(cells, '%s_%s.png' % (tag, name))
        bpy.ops.render.render(write_still=True)
    def view_bones(name, J):
        set_balls(J)
        shd.color_type = 'OBJECT'
        shd.show_xray = True
        shd.xray_alpha = 0.4
        render(name, J['L'][1], FRONT * 3.0, 0.6)
        clear_balls()
    def view_raise(prefix, red):
        paint(red)
        shd.color_type = 'VERTEX' if ca is not None else 'SINGLE'
        shd.show_xray = False
        pose_raise('L')
        render(prefix + '_arm', Vector((hx, dh.y, 0.85)), FRONT * 3.0, 2.1)
        render(prefix + '_pit', shp['L'] + Vector((0.0, 0.0, -0.12)), FRONT * -3.0, 0.6)
        reset()

    J0 = joints()
    r0 = ratios(J0)
    t0, red0 = torso_move()
    view_bones('bones0', J0)
    view_raise('raise0', red0)

    newJ = {}
    moves = {}
    for s in 'LR':
        S, E, W, Tp = J0[s]
        E1, W1 = E.copy(), W.copy()
        capped = []
        for it in range(3):
            a = section(E1, W1 - S, 0.055)
            if a:
                if (a[0] - E).length <= 0.05:
                    E1 = a[0]
                else:
                    capped.append('elbow')
            b = section(W1, Tp - E1, 0.05)
            if b:
                if (b[0] - W).length <= 0.05:
                    W1 = b[0]
                else:
                    capped.append('wrist')
        newJ[s] = (E1, W1)
        moves[s] = {'elbow_mm': round((E1 - E).length * 1000, 1), 'wrist_mm': round((W1 - W).length * 1000, 1),
                    'capped': sorted(set(capped))}

    for o in scene.objects:
        o.select_set(False)
    vl.objects.active = arm
    arm.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    eb = arm.data.edit_bones
    for s in 'LR':
        e1 = AWi @ newJ[s][0]
        w1 = AWi @ newJ[s][1]
        eb[B['upperarm' + s]].tail = e1
        eb[B['lowerarm' + s]].head = e1
        eb[B['lowerarm' + s]].tail = w1
        eb[B['hand' + s]].head = w1
    bpy.ops.object.mode_set(mode='OBJECT')
    vl.update()

    mesh.vertex_groups.clear()
    for m in [m for m in mesh.modifiers if m.type == 'ARMATURE']:
        mesh.modifiers.remove(m)
    mwm = mesh.matrix_world.copy()
    mesh.parent = None
    mesh.matrix_world = mwm
    for o in scene.objects:
        o.select_set(False)
    mesh.select_set(True)
    arm.select_set(True)
    vl.objects.active = arm
    bpy.ops.object.parent_set(type='ARMATURE_AUTO')
    vl.update()
    reset()
    co2 = eval_co()
    drift = max((a - b).length for a, b in zip(co, co2)) if len(co2) == nv else -1.0
    zero = sum(1 for v in mesh.data.vertices if not any(g.weight > 0.0 for g in v.groups))
    used = set()
    gname = {g.index: g.name for g in mesh.vertex_groups}
    for v in mesh.data.vertices:
        for g in v.groups:
            if g.weight > 0.0:
                used.add(gname.get(g.group))
    deform = [b.name for b in arm.data.bones if b.use_deform]
    empty = [n for n in deform if n not in used]

    J1 = joints()
    r1 = ratios(J1)
    t1, red1 = torso_move()
    view_bones('bones1', J1)
    view_raise('raise1', red1)
    clear_balls()
    bpy.ops.wm.save_as_mainfile(filepath=save_path, copy=True, check_existing=False)
    emit('T17STAT', {'tag': tag, 'verts': nv, 'torso': len(torso), 'moves': moves,
                     'ratio0': r0, 'ratio1': r1, 'torso0': t0, 'torso1': t1,
                     'zero': zero, 'empty_bones': empty, 'drift_mm': round(drift * 1000, 2)})

try:
    main()
    print('T17DONE', flush=True)
except Exception:
    print('T17ERR ' + traceback.format_exc().replace('\n', ' | '), flush=True)
    sys.exit(1)