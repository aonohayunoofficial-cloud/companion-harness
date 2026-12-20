import bpy, sys, os, json, math, traceback
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree

SKIP = ('hair', 'head', 'sec', 'face', 'eye')
NEXT = {'upperarm': 'lowerarm', 'lowerarm': 'hand', 'upperleg': 'lowerleg', 'lowerleg': 'foot'}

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

def seg_dist(p, a, b):
    ab = b - a
    l2 = ab.length_squared
    if l2 < 1e-12:
        return (p - a).length
    t = max(0.0, min(1.0, (p - a).dot(ab) / l2))
    return (p - (a + ab * t)).length

def d2(p, a, b):
    dx, dz = b.x - a.x, b.z - a.z
    l2 = dx * dx + dz * dz
    t = 0.0 if l2 < 1e-12 else max(0.0, min(1.0, ((p.x - a.x) * dx + (p.z - a.z) * dz) / l2))
    qx, qz = a.x + dx * t - p.x, a.z + dz * t - p.z
    return math.sqrt(qx * qx + qz * qz)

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
    for pb in arm.pose.bones:
        pb.matrix_basis = Matrix.Identity(4)
    vl.update()
    AW = arm.matrix_world.copy()
    AWi3 = AW.inverted().to_3x3()
    bones = arm.data.bones
    def H(n):
        return AW @ bones[n].head_local
    def T(n):
        return AW @ bones[n].tail_local
    def cands(key):
        return [b.name for b in bones if key in norm(b.name)]
    hc = cands('hips')
    if not hc:
        raise RuntimeError('no bone hips')
    hips = min(hc, key=len)
    def find(key, side=None, need=True):
        c = cands(key)
        if not c:
            if need:
                raise RuntimeError('no bone ' + key)
            return None
        if side is None:
            return min(c, key=len)
        s = [n for n in c if side_of(n) == side]
        if s:
            return min(s, key=len)
        if len(c) < 2:
            if need:
                raise RuntimeError('no bone %s %s' % (key, side))
            return None
        hx0 = H(hips).x
        fx = lambda n: H(n).x - hx0
        return max(c, key=fx) if side == 'L' else min(c, key=fx)
    B = {'hips': hips, 'spine': find('spine'), 'neck': find('neck')}
    for k in ('upperarm', 'lowerarm', 'hand', 'upperleg', 'lowerleg', 'foot'):
        for s in ('L', 'R'):
            B[k + s] = find(k, s)
    toeL = find('toe', 'L', need=False)
    if toeL:
        fs = 1.0 if (H(toeL) - H(B['footL'])).y > 0 else -1.0
        fby = 'toe'
    else:
        fs = -1.0
        fby = 'fixed'
    UP = (0.0, 0.0, 1.0)
    DOWN = (0.0, 0.0, -1.0)
    FRONT = (0.0, fs, 0.0)
    BACK = (0.0, -fs, 0.0)
    def desc(n):
        return set([n] + [c.name for c in bones[n].children_recursive])
    armset = {s: desc(B['upperarm' + s]) for s in 'LR'}
    legset = {s: desc(B['upperleg' + s]) for s in 'LR'}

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
        for sg in (1.0, -1.0):
            Rm = Matrix.Translation(hd) @ Matrix.Rotation(math.radians(deg * sg), 4, ax) @ Matrix.Translation(-hd)
            pb.matrix = Rm @ M
            vl.update()
            score = (AW @ pb.tail - tail0).dot(Vector(dir_w))
            if best is None or score > best[0]:
                best = (score, Rm)
        pb.matrix = best[1] @ M
        vl.update()
    def PH(n):
        return AW @ arm.pose.bones[n].head
    def seg_rest(k):
        s, base = k[-1], k[:-1]
        if base in NEXT:
            return H(B[k]), H(B[NEXT[base] + s])
        return H(B[k]), T(B[k])
    def seg_pose(k):
        s, base = k[-1], k[:-1]
        if base in NEXT:
            return PH(B[k]), PH(B[NEXT[base] + s])
        return PH(B[k]), AW @ arm.pose.bones[B[k]].tail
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
    nv = len(mesh.data.vertices)
    if len(rest) != nv:
        raise RuntimeError('evaluated verts %d != %d' % (len(rest), nv))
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
    skip = [any(k in dom[i].lower() for k in SKIP) for i in range(nv)]

    def ang(s):
        v = H(B['lowerarm' + s]) - H(B['upperarm' + s])
        return math.degrees(math.acos(max(-1.0, min(1.0, -v.z / max(v.length, 1e-9)))))
    ua = (ang('L') + ang('R')) / 2.0
    dh = H(hips)
    hx = dh.x
    sh = {s: H(B['upperarm' + s]) for s in 'LR'}
    sgnx = {s: (1.0 if sh[s].x > hx else -1.0) for s in 'LR'}
    plane = 0.8 * min(abs(sh[s].x - hx) for s in 'LR')
    shz = min(sh[s].z for s in 'LR')
    z0 = dh.z - 0.05
    torso = [i for i in range(nv) if not skip[i] and abs(rest[i].x - hx) <= plane and z0 <= rest[i].z <= shz + 0.02]
    chain = {}
    for s in 'LR':
        a0 = H(B['upperarm' + s])
        a1 = H(B['lowerarm' + s])
        a2 = H(B['hand' + s])
        dd = (a2 - a1).normalized()
        hl = max((T(B['hand' + s]) - a2).length, 0.09)
        chain[s] = [a0, a1, a2, a2 + dd * hl]
    def line_z(s, lat):
        pts = [((p.x - hx) * sgnx[s], p.z) for p in chain[s]]
        for (x1, z1), (x2, z2) in zip(pts, pts[1:]):
            if min(x1, x2) <= lat <= max(x1, x2) and abs(x2 - x1) > 1e-6:
                return z1 + (z2 - z1) * (lat - x1) / (x2 - x1)
        return None
    web = {}
    for s in 'LR':
        a0, a1, a2, a3 = chain[s]
        lat0 = (a0.x - hx) * sgnx[s]
        W = []
        for i in range(nv):
            if skip[i]:
                continue
            p = rest[i]
            lat = (p.x - hx) * sgnx[s]
            if lat <= plane or p.z < z0 or p.z > a0.z:
                continue
            if seg_dist(p, a2, a3) <= 0.08:
                continue
            if lat < lat0:
                below = p.z < a0.z
            else:
                zl = line_z(s, lat)
                below = zl is not None and p.z < zl
            if not below:
                continue
            if min(d2(p, a0, a1), d2(p, a1, a2), d2(p, a2, a3)) > 0.07:
                W.append(i)
        web[s] = W

    def moved(cur, idx):
        if not idx:
            return {'n': 0, 'r20': -1, 'n50': 0, 'max_mm': 0.0}, set()
        mv = [(i, (cur[i] - rest[i]).length) for i in idx]
        r20 = sum(1 for _, d in mv if d > 0.02) / len(mv)
        n50 = sum(1 for _, d in mv if d > 0.05)
        mx = max(d for _, d in mv)
        return {'n': len(idx), 'r20': round(r20, 4), 'n50': n50, 'max_mm': round(mx * 1000, 1)}, set(i for i, d in mv if d > 0.03)
    def topbins(cur, idx):
        bins = {}
        for i in idx:
            d = (cur[i] - rest[i]).length
            if d <= 0.05:
                continue
            x = rest[i].x - hx
            sd = 'C' if abs(x) < 0.03 else ('L' if x * sgnx['L'] > 0 else 'R')
            band = round(math.floor(rest[i].z / 1.55 * 10) / 10, 1)
            e = bins.setdefault((sd, band, dom[i]), [0, 0.0])
            e[0] += 1
            e[1] = max(e[1], d)
        top = sorted(bins.items(), key=lambda kv: -kv[1][0])[:3]
        return [{'side': k[0], 'h': k[1], 'bone': k[2], 'n': v[0], 'max_mm': round(v[1] * 1000, 1)} for k, v in top]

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

    tset = set(torso)
    tpolys = [tuple(p.vertices) for p in mesh.data.polygons if all(i in tset for i in p.vertices)]
    allarm = armset['L'] | armset['R']
    probe = [i for i in range(nv) if dom[i] in allarm and z0 <= rest[i].z <= shz - 0.05]
    def signed(cur, pts):
        bvh = BVHTree.FromPolygons(cur, tpolys)
        out = {}
        for i in pts:
            loc, nrm, idx, dist = bvh.find_nearest(cur[i], 0.15)
            out[i] = None if loc is None else (cur[i] - loc).dot(nrm)
        return out
    outside = []
    if tpolys and probe:
        s0 = signed(rest, probe)
        outside = [i for i in probe if s0[i] is None or s0[i] > 0.004]
    def pen(cur):
        if not tpolys or not outside:
            return -1.0
        s1 = signed(cur, outside)
        n = sum(1 for i in outside if s1[i] is not None and s1[i] < -0.004)
        return round(n / len(outside), 4)

    CS = {}
    for s in 'LR':
        for kind, a, b, rad, near in (('elbow', 'upperarm' + s, 'lowerarm' + s, 0.07, 0.08), ('knee', 'upperleg' + s, 'lowerleg' + s, 0.09, 0.10)):
            J = H(B[b])
            sg0 = [seg_rest(a), seg_rest(b)]
            okb = (B[a], B[b])
            S = []
            for i in range(nv):
                p = rest[i]
                if dom[i] not in okb or (p - J).length >= rad:
                    continue
                r0 = min(seg_dist(p, g[0], g[1]) for g in sg0)
                if 0.005 <= r0 <= near:
                    S.append((i, r0))
            CS[kind + s] = (a, b, S)
    def collapse(cur):
        out = {}
        for k, (a, b, S) in CS.items():
            sg = [seg_pose(a), seg_pose(b)]
            rs = [min(seg_dist(cur[i], g[0], g[1]) for g in sg) / r0 for i, r0 in S]
            if rs:
                out[k] = {'n': len(rs), 'mean': round(sum(rs) / len(rs), 3), 'f06': round(sum(1 for r in rs if r < 0.6) / len(rs), 4)}
            else:
                out[k] = {'n': 0, 'mean': -1, 'f06': -1}
        return out

    armidx = {s: [i for i in range(nv) if dom[i] in armset[s]] for s in 'LR'}
    legidx = {s: [i for i in range(nv) if dom[i] in legset[s]] for s in 'LR'}
    def offset(k, idx):
        A, Bp = seg_rest(k)
        u = Bp - A
        Ln = u.length
        best = (0.0, 0.0)
        if Ln < 1e-4:
            return best
        u = u / Ln
        for t in (0.25, 0.5, 0.75):
            C = A + u * (Ln * t)
            acc = Vector((0.0, 0.0, 0.0))
            n = 0
            rad = 0.0
            for i in idx:
                q = rest[i] - C
                al = q.dot(u)
                if abs(al) > 0.012:
                    continue
                w = q - u * al
                wl = w.length
                if wl > 0.12:
                    continue
                acc += w
                n += 1
                rad += wl
            if n >= 20:
                off = (acc / n).length
                if off > best[0]:
                    best = (off, off / max(rad / n, 1e-6))
        return best
    oa = max([offset(k + s, armidx[s]) for s in 'LR' for k in ('upperarm', 'lowerarm')], key=lambda x: x[0])
    ol = max([offset(k + s, legidx[s]) for s in 'LR' for k in ('upperleg', 'lowerleg')], key=lambda x: x[0])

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
    SD = Vector((sgnx['L'] * 3.0, 0.0, 0.0))
    CB = Vector((hx, dh.y, 0.85))

    res = {}
    st = {}
    red = set()
    for s in 'LR':
        pose_raise(s)
        cur, _ = eval_co()
        mt, rt = moved(cur, torso)
        mw_, rw = moved(cur, web[s])
        res[s] = {'torso': mt, 'web': mw_, 'top': topbins(cur, torso + web[s])}
        st['arm' + s] = stretch(cur)
        red |= rt | rw
    paint(red)
    pose_raise('L')
    render('armL', CB, FD, 2.1)
    render('pitL', sh['L'] + Vector((0.0, 0.0, -0.12)), BD, 0.6)
    pose_raise('R')
    render('armR', CB, FD, 2.1)
    pose_down()
    cur, _ = eval_co()
    pen_down = pen(cur)
    st['down'] = stretch(cur)
    render('down', CB, FD, 2.1)
    pose_bend()
    cur, _ = eval_co()
    col = collapse(cur)
    st['bend'] = stretch(cur)
    render('elbow', seg_pose('lowerarmL')[0], SD, 0.6)
    render('knee', seg_pose('lowerlegL')[0], SD, 0.7)
    pose_full()
    cur, _ = eval_co()
    st['full'] = stretch(cur)
    pen_full = pen(cur)
    render('crotch', Vector((hx, dh.y, dh.z - 0.05)), FD, 0.7)
    reset()
    emit('T17STAT', {'tag': tag, 'verts': nv, 'front': fs, 'front_by': fby, 'ua_angle': round(ua, 1),
                     'n_torso': len(torso), 'n_webL': len(web['L']), 'n_webR': len(web['R']),
                     'n_probe': len(probe), 'n_out': len(outside), 'tpolys': len(tpolys), 'color': ca is not None,
                     'raiseL': res['L'], 'raiseR': res['R'], 'st': st,
                     'pen': {'down': pen_down, 'full': pen_full}, 'coll': col,
                     'off': {'arm_mm': round(oa[0] * 1000, 1), 'arm_ratio': round(oa[1], 3),
                             'leg_mm': round(ol[0] * 1000, 1), 'leg_ratio': round(ol[1], 3)}})

try:
    main()
    print('T17DONE', flush=True)
except Exception:
    print('T17ERR ' + traceback.format_exc().replace('\n', ' | '), flush=True)
    sys.exit(1)