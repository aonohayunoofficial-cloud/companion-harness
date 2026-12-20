import bpy, sys, os, json, math, traceback
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree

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

def seg_dist(p, a, b):
    ab = b - a
    l2 = ab.length_squared
    if l2 < 1e-12:
        return (p - a).length
    t = max(0.0, min(1.0, (p - a).dot(ab) / l2))
    return (p - (a + ab * t)).length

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
    def H(n):
        return AW @ bones[n].head_local
    def T(n):
        return AW @ bones[n].tail_local
    hips = min([b.name for b in bones if 'hips' in norm(b.name)] or ['?'], key=len)
    if hips not in bones:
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
        hx0 = H(hips).x
        f = lambda n: H(n).x - hx0
        return max(c, key=f) if side == 'L' else min(c, key=f)
    B = {'hips': hips, 'spine': find('spine'), 'neck': find('neck')}
    for k in ('upperarm', 'lowerarm', 'hand', 'upperleg', 'lowerleg'):
        for s in ('L', 'R'):
            B[k + s] = find(k, s)
    fs = -1.0
    UP = (0.0, 0.0, 1.0)
    DOWN = (0.0, 0.0, -1.0)
    FRONT = (0.0, fs, 0.0)
    BACK = (0.0, -fs, 0.0)

    mw = mesh.matrix_world.copy()
    rv = [mw @ v.co for v in mesh.data.vertices]
    nv = len(rv)
    gname = {g.index: g.name for g in mesh.vertex_groups}
    dom = []
    for v in mesh.data.vertices:
        best = '-'
        bw = 0.0
        for ge in v.groups:
            if ge.weight > bw:
                bw = ge.weight
                best = gname.get(ge.group, '-')
        dom.append(best)
    armsegs = [(H(B[k + s]), T(B[k + s])) for k in ('upperarm', 'lowerarm', 'hand') for s in ('L', 'R')]
    allsegs = [(b.name, AW @ b.head_local, AW @ b.tail_local) for b in bones]
    shL = H(B['upperarmL'])
    shR = H(B['upperarmR'])
    dh = H(hips)
    hx = dh.x
    sdL = 1.0 if shL.x > hx else -1.0
    kneez = min(H(B['lowerlegL']).z, H(B['lowerlegR']).z)
    topz = max(shL.z, shR.z) + 0.05
    darm = [min(seg_dist(p, a, b) for a, b in armsegs) for p in rv]
    nearsh = [min((p - shL).length, (p - shR).length) for p in rv]
    nonarm = [darm[i] > 0.08 and nearsh[i] > 0.08 for i in range(nv)]
    body = [i for i in range(nv) if nonarm[i] and kneez <= rv[i].z <= topz]
    probe = [i for i in range(nv) if darm[i] <= 0.08 and nearsh[i] > 0.12]
    polys = [tuple(p.vertices) for p in mesh.data.polygons]
    tpolys = [pv for pv in polys if all(nonarm[i] and (dh.z - 0.05) <= rv[i].z <= topz for i in pv)]
    mesh.data.calc_loop_triangles()
    vol = 0.0
    for tri in mesh.data.loop_triangles:
        a, b, c = (rv[i] for i in tri.vertices)
        vol += a.dot(b.cross(c)) / 6.0
    sgn = 1.0 if vol > 0 else -1.0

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
        for s in (1.0, -1.0):
            Rm = Matrix.Translation(hd) @ Matrix.Rotation(math.radians(deg * s), 4, ax) @ Matrix.Translation(-hd)
            pb.matrix = Rm @ M
            vl.update()
            score = (AW @ pb.tail - tail0).dot(Vector(dir_w))
            if best is None or score > best[0]:
                best = (score, Rm)
        pb.matrix = best[1] @ M
        vl.update()
    def P(key):
        pb = arm.pose.bones[B[key]]
        return (AW @ pb.head, AW @ pb.tail)
    def pose_raise(s):
        reset()
        rot('upperarm' + s, (0, 1, 0), 55, UP)
        rot('lowerarm' + s, (0, 1, 0), 35, UP)
    def pose_down():
        reset()
        rot('upperarmL', (0, 1, 0), 30, DOWN)
        rot('upperarmR', (0, 1, 0), 30, DOWN)
    def pose_bend():
        reset()
        for s in ('L', 'R'):
            rot('lowerarm' + s, (1, 0, 0), 90, FRONT)
            rot('lowerleg' + s, (1, 0, 0), 90, BACK)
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

    reset()
    rest, ed = eval_co()
    L0 = [(rest[a] - rest[b]).length for a, b in ed]
    def stretch(cur):
        n = 0
        m = 0
        for (a, b), l0 in zip(ed, L0):
            if l0 < 1e-6:
                continue
            m += 1
            if (cur[a] - cur[b]).length > 2.0 * l0:
                n += 1
        return round(n / max(m, 1), 5)
    def movers(cur):
        mv = {i: (cur[i] - rest[i]).length for i in body}
        n = max(len(body), 1)
        r20 = sum(1 for d in mv.values() if d > 0.02) / n
        big = [i for i, d in mv.items() if d > 0.05]
        mx = max(mv.values()) if mv else 0.0
        bins = {}
        for i in big:
            x = (rest[i].x - hx) * sdL
            sd = 'L' if x > 0.03 else ('R' if x < -0.03 else 'C')
            band = round(math.floor(rest[i].z / 1.55 * 10) / 10, 1)
            k = (sd, band, dom[i])
            e = bins.setdefault(k, [0, 0.0])
            e[0] += 1
            e[1] = max(e[1], mv[i])
        top = sorted(bins.items(), key=lambda kv: -kv[1][0])[:3]
        res = {'r20': round(r20, 4), 'n50': len(big), 'max_mm': round(mx * 1000, 1),
               'top': [{'side': k[0], 'h': k[1], 'bone': k[2], 'n': v[0], 'max_mm': round(v[1] * 1000, 1)} for k, v in top]}
        return res, set(i for i, d in mv.items() if d > 0.03)
    def pen(cur):
        if not tpolys or not probe:
            return -1.0
        bvh = BVHTree.FromPolygons(cur, tpolys)
        n = 0
        for i in probe:
            loc, nrm, idx, dist = bvh.find_nearest(cur[i], 0.15)
            if loc is None:
                continue
            if (cur[i] - loc).dot(nrm) * sgn < -0.004:
                n += 1
        return round(n / len(probe), 4)
    CS = {}
    for s in ('L', 'R'):
        for kind, a, b, rad, near in (('elbow', 'upperarm' + s, 'lowerarm' + s, 0.07, 0.08), ('knee', 'upperleg' + s, 'lowerleg' + s, 0.09, 0.10)):
            J = H(B[b])
            sg0 = [(H(B[a]), T(B[a])), (H(B[b]), T(B[b]))]
            S = []
            for i, p in enumerate(rest):
                if (p - J).length >= rad:
                    continue
                r0 = min(seg_dist(p, g[0], g[1]) for g in sg0)
                if r0 < 0.005 or r0 > near:
                    continue
                nb = min(allsegs, key=lambda t: seg_dist(p, t[1], t[2]))[0]
                if nb not in (B[a], B[b]):
                    continue
                S.append((i, r0))
            CS[kind + s] = (a, b, S)
    def collapse(cur):
        out = {}
        for k, (a, b, S) in CS.items():
            sg = [P(a), P(b)]
            rs = [min(seg_dist(cur[i], g[0], g[1]) for g in sg) / r0 for i, r0 in S]
            if rs:
                out[k] = {'n': len(rs), 'mean': round(sum(rs) / len(rs), 3), 'f06': round(sum(1 for r in rs if r < 0.6) / len(rs), 4)}
            else:
                out[k] = {'n': 0, 'mean': -1, 'f06': -1}
        return out

    scene.render.engine = 'BLENDER_WORKBENCH'
    scene.render.resolution_x = 384
    scene.render.resolution_y = 384
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.display.shading.light = 'STUDIO'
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
    scene.display.shading.color_type = 'VERTEX' if ca is not None else 'SINGLE'
    cd = bpy.data.cameras.new('T17Cam')
    cd.type = 'ORTHO'
    cam = bpy.data.objects.new('T17Cam', cd)
    scene.collection.objects.link(cam)
    scene.camera = cam
    arm.hide_render = True
    for o in scene.objects:
        if o.type == 'MESH' and o is not mesh:
            o.hide_render = True
    cells = os.path.join(out_dir, 'cells')
    os.makedirs(cells, exist_ok=True)
    def render(name, c, d, scale):
        cd.ortho_scale = scale
        cam.location = c + d
        cam.rotation_euler = (c - cam.location).to_track_quat('-Z', 'Y').to_euler()
        scene.render.filepath = os.path.join(cells, '%s_%s.png' % (tag, name))
        bpy.ops.render.render(write_still=True)
    FD = Vector((0.0, fs * 3.0, 0.0))
    BD = Vector((0.0, -fs * 3.0, 0.0))
    SD = Vector((sdL * 3.0, 0.0, 0.0))
    CB = Vector((hx, dh.y, 0.85))

    pose_raise('L')
    cur, _ = eval_co()
    mL, redL = movers(cur)
    stL = stretch(cur)
    pose_raise('R')
    cur, _ = eval_co()
    mR, redR = movers(cur)
    stR = stretch(cur)
    paint(redL | redR)
    pose_raise('L')
    render('armL', CB, FD, 2.1)
    render('pitL', shL + Vector((0.0, 0.0, -0.12)), BD, 0.6)
    pose_raise('R')
    render('armR', CB, FD, 2.1)
    pose_down()
    cur, _ = eval_co()
    pen_down = pen(cur)
    st_down = stretch(cur)
    render('down', CB, FD, 2.1)
    pose_bend()
    cur, _ = eval_co()
    col = collapse(cur)
    st_bend = stretch(cur)
    render('elbow', P('lowerarmL')[0], SD, 0.6)
    render('knee', P('lowerlegL')[0], SD, 0.7)
    pose_full()
    cur, _ = eval_co()
    full = stretch(cur)
    pen_full = pen(cur)
    render('crotch', Vector((hx, dh.y, dh.z - 0.05)), FD, 0.7)
    pen_rest = pen(rest)
    reset()
    emit('T17STAT', {'tag': tag, 'verts': nv, 'body': len(body), 'probe': len(probe), 'tpolys': len(tpolys),
                     'vol_sign': sgn, 'color': ca is not None,
                     'raiseL': mL, 'raiseR': mR, 'arm_st_L': stL, 'arm_st_R': stR,
                     'down_st': st_down, 'bend_st': st_bend, 'full_st': full,
                     'pen_rest': pen_rest, 'pen_down': pen_down, 'pen_full': pen_full, 'coll': col})

try:
    main()
    print('T17DONE', flush=True)
except Exception:
    print('T17ERR ' + traceback.format_exc().replace('\n', ' | '), flush=True)
    sys.exit(1)