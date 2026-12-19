import bpy, sys, os, json, math, traceback
from mathutils import Vector, Matrix

def emit(kind, obj):
    print(kind + ' ' + json.dumps(obj, ensure_ascii=True), flush=True)

def norm(n):
    return ''.join(ch for ch in n.lower() if ch.isalnum())

def side_of(name):
    n = name.lower()
    if 'left' in n or n.endswith(('.l', '_l', '-l')) or n.startswith(('l_', 'l.')):
        return 'L'
    if 'right' in n or n.endswith(('.r', '_r', '-r')) or n.startswith(('r_', 'r.')):
        return 'R'
    return None

def main():
    argv = sys.argv[sys.argv.index('--') + 1:]
    out_dir, tag = argv[0], argv[1]
    scene = bpy.context.scene
    vl = bpy.context.view_layer
    arms = [o for o in scene.objects if o.type == 'ARMATURE']
    meshes = [o for o in scene.objects if o.type == 'MESH' and len(o.vertex_groups) > 0]
    if len(arms) != 1 or not meshes:
        raise RuntimeError('armature=%d mesh_with_groups=%d' % (len(arms), len(meshes)))
    arm = arms[0]
    mesh = max(meshes, key=lambda o: len(o.data.vertices))
    AW = arm.matrix_world.copy()
    AWi3 = AW.inverted().to_3x3()
    bones = arm.data.bones
    def head(n):
        return AW @ bones[n].head_local
    def tail(n):
        return AW @ bones[n].tail_local
    fs = -1.0
    hips_name = min([b.name for b in bones if 'hips' in norm(b.name)] or ['?'], key=len)
    if hips_name not in bones:
        raise RuntimeError('no bone hips')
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
        hx0 = head(hips_name).x
        f = lambda n: head(n).x - hx0
        return max(c, key=f) if side == 'L' else min(c, key=f)
    B = {'hips': hips_name, 'spine': find('spine'), 'neck': find('neck')}
    for k in ('upperarm', 'lowerarm', 'upperleg', 'lowerleg'):
        for s in ('L', 'R'):
            B[k + s] = find(k, s)
    side_by = 'name' if side_of(B['upperarmL']) == 'L' else 'x'

    mw = mesh.matrix_world.copy()
    rv = [mw @ v.co for v in mesh.data.vertices]
    nv = len(rv)
    minz = min(p.z for p in rv)
    feet = [p for p in rv if p.z < minz + 0.04]
    ank_y = (tail(B['lowerlegL']).y + tail(B['lowerlegR']).y) / 2.0
    toe = 1.0 if (sum(p.y for p in feet) / max(len(feet), 1) - ank_y) > 0 else -1.0
    parent = list(range(nv))
    def fnd(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for e in mesh.data.edges:
        a = fnd(e.vertices[0])
        b = fnd(e.vertices[1])
        if a != b:
            parent[a] = b
    cnt = {}
    for i in range(nv):
        r = fnd(i)
        cnt[r] = cnt.get(r, 0) + 1
    islands = len(cnt)
    outside = 1.0 - max(cnt.values()) / float(nv)
    ys = [p.y for p in rv]
    xs = [p.x for p in rv]

    def reset():
        for pb in arm.pose.bones:
            pb.matrix_basis = Matrix.Identity(4)
        vl.update()
    def rot(key, axis_w, deg, dir_w):
        pb = arm.pose.bones[B[key]]
        vl.update()
        M = pb.matrix.copy()
        hd = M.translation.copy()
        tail0 = AW @ pb.tail
        ax = (AWi3 @ Vector(axis_w)).normalized()
        best = None
        for sgn in (1.0, -1.0):
            Rm = Matrix.Translation(hd) @ Matrix.Rotation(math.radians(deg * sgn), 4, ax) @ Matrix.Translation(-hd)
            pb.matrix = Rm @ M
            vl.update()
            score = (AW @ pb.tail - tail0).dot(Vector(dir_w))
            if best is None or score > best[0]:
                best = (score, Rm)
        pb.matrix = best[1] @ M
        vl.update()
    UP = (0.0, 0.0, 1.0)
    FRONT = (0.0, fs, 0.0)
    BACK = (0.0, -fs, 0.0)
    def pose_arm():
        reset()
        rot('upperarmL', (0, 1, 0), 55, UP)
        rot('lowerarmL', (0, 1, 0), 35, UP)
    def pose_full():
        reset()
        rot('spine', (1, 0, 0), 10, FRONT)
        rot('neck', (0, 0, 1), 30, (1, 0, 0))
        rot('upperarmL', (0, 1, 0), 55, UP)
        rot('lowerarmL', (0, 1, 0), 35, UP)
        rot('upperarmR', (1, 0, 0), 40, FRONT)
        rot('lowerarmR', (1, 0, 0), 60, FRONT)
        rot('upperlegR', (1, 0, 0), 30, FRONT)
        rot('lowerlegR', (1, 0, 0), 50, BACK)
    def eval_co():
        vl.update()
        dg = bpy.context.evaluated_depsgraph_get()
        ev = mesh.evaluated_get(dg)
        me = ev.to_mesh()
        m = ev.matrix_world.copy()
        co = [m @ v.co for v in me.vertices]
        ed = [tuple(e.vertices) for e in me.edges]
        ev.to_mesh_clear()
        return co, ed

    dh = head(B['hips'])
    hx, hz = dh.x, dh.z
    sL = head(B['upperarmL'])
    sR = head(B['upperarmR'])
    top = min(sL.z, sR.z) - 0.03
    half = 0.8 * min(abs(sL.x - hx), abs(sR.x - hx))
    sd = 1.0 if sL.x > hx else -1.0
    inner = 0.5 * abs(sL.x - hx)
    zlo = sL.z - 0.35
    zhi = sL.z + 0.03

    scene.render.engine = 'BLENDER_WORKBENCH'
    scene.render.resolution_x = 384
    scene.render.resolution_y = 384
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.display.shading.light = 'STUDIO'
    scene.display.shading.color_type = 'SINGLE'
    cd = bpy.data.cameras.new('T17Cam')
    cd.type = 'ORTHO'
    cd.ortho_scale = 2.1
    cam = bpy.data.objects.new('T17Cam', cd)
    scene.collection.objects.link(cam)
    scene.camera = cam
    arm.hide_render = True
    for o in scene.objects:
        if o.type == 'MESH' and o is not mesh:
            o.hide_render = True
    cells = os.path.join(out_dir, 'cells')
    os.makedirs(cells, exist_ok=True)
    def render(name, yaw):
        c = Vector((hx, dh.y, 0.85))
        d = Vector((0.0, fs * 6.0, 0.0))
        d.rotate(Matrix.Rotation(math.radians(yaw), 3, 'Z'))
        cam.location = c + d
        cam.rotation_euler = (c - cam.location).to_track_quat('-Z', 'Y').to_euler()
        scene.render.filepath = os.path.join(cells, name + '.png')
        bpy.ops.render.render(write_still=True)

    reset()
    rest, ed = eval_co()
    tor = [i for i, p in enumerate(rest) if hz <= p.z <= top and abs(p.x - hx) <= half]
    band = set(i for i, p in enumerate(rest) if zlo <= p.z <= zhi and (p.x - hx) * sd >= inner)
    L0 = [(rest[a] - rest[b]).length for a, b in ed]
    def stretch(cur, k, only_band):
        n = 0
        m = 0
        for (a, b), l0 in zip(ed, L0):
            if l0 < 1e-6:
                continue
            if only_band and not (a in band and b in band):
                continue
            m += 1
            if (cur[a] - cur[b]).length > k * l0:
                n += 1
        return n / max(m, 1), m
    pose_arm()
    cur, _ = eval_co()
    mv = [(cur[i] - rest[i]).length for i in tor]
    drag = sum(1 for d in mv if d > 0.02) / max(len(tor), 1)
    dmax = max(mv) if mv else 0.0
    arm_st, _ = stretch(cur, 2.0, False)
    web_st, web_n = stretch(cur, 1.5, True)
    render(tag + '_arm', 0)
    pose_full()
    cur2, _ = eval_co()
    full_st, _ = stretch(cur2, 2.0, False)
    render(tag + '_pose', 45)
    reset()
    emit('T17STAT', {
        'tag': tag, 'toe': toe, 'side_by': side_by, 'verts': nv, 'torso': len(tor), 'web_edges': web_n,
        'islands': islands, 'outside': round(outside, 4),
        'width': round(max(xs) - min(xs), 4), 'depth': round(max(ys) - min(ys), 4),
        'drag': round(drag, 4), 'drag_max_mm': round(dmax * 1000, 1),
        'arm_st': round(arm_st, 5), 'web_st': round(web_st, 5), 'full_st': round(full_st, 5)})

try:
    main()
    print('T17DONE', flush=True)
except Exception:
    print('T17ERR ' + traceback.format_exc().replace('\n', ' | '), flush=True)
    sys.exit(1)