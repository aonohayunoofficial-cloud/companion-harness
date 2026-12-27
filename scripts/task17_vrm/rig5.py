import bpy, sys, os, json, math, traceback
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

OUT, RES = sys.argv[sys.argv.index('--') + 1:][:2]
LOG = []

def log(k, v):
    s = k + ' ' + (v if isinstance(v, str) else json.dumps(v, ensure_ascii=False))
    LOG.append(s)
    print(s, flush=True)
    with open(RES, 'w', encoding='utf-8') as f:
        f.write('\n'.join(LOG) + '\n')

def ev(o):
    dg = bpy.context.evaluated_depsgraph_get()
    oe = o.evaluated_get(dg)
    me = oe.to_mesh()
    V = np.empty(len(me.vertices) * 3, np.float32)
    me.vertices.foreach_get('co', V)
    me.calc_loop_triangles()
    T = np.empty(len(me.loop_triangles) * 3, np.int32)
    me.loop_triangles.foreach_get('vertices', T)
    W = np.array(oe.matrix_world, dtype=float)
    V = V.reshape(-1, 3).astype(float) @ W[:3, :3].T + W[:3, 3]
    oe.to_mesh_clear()
    return V, T.reshape(-1, 3)

def tree(parts):
    VV, TT, k = [], [], 0
    for V, T in parts:
        VV.append(V)
        TT.append(T + k)
        k += len(V)
    return BVHTree.FromPolygons(np.vstack(VV).tolist(), np.vstack(TT).tolist(), all_triangles=True)

def smooth(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)

def wrap(a):
    return (a + 180.0) % 360.0 - 180.0

SOFT = ['h15_bangs', 'h15_side', 'h15_under', 'h15_sweep', 'h15_cap']
RIGID = ['h15_braid', 'h15_clip', 'h15_skinpatch']
CX, CY = 0.0, -0.028
ZT = [-180, -110, -80, -50, -25, 25, 50, 80, 110, 180]
ZV = [1.450, 1.450, 1.465, 1.500, 1.510, 1.505, 1.475, 1.450, 1.450, 1.450]
CENTERS = [-145, -110, -80, -50, -25, 0, 25, 50, 80, 110, 145, 180]

def main():
    sc = bpy.context.scene
    ob = bpy.data.objects
    arm = ob['Armature']
    hair = [ob[n] for n in SOFT + RIGID]
    skin = [ob['Body'], ob['Face']]
    aw = arm.matrix_world.copy()
    A3 = aw.to_3x3().normalized()
    bones = arm.data.bones

    def hp(n):
        return aw @ bones[n].head_local

    groups = {}
    for b in bones:
        if b.name.startswith('NoelHair_'):
            groups.setdefault(b.name.rsplit('_', 1)[0], []).append(b.name)
    chains = []
    for g in sorted(groups):
        mv = sorted(n for n in groups[g] if not n.endswith('_end'))
        seq = mv + [g + '_end']
        front = g.startswith('NoelHair_F') and g != 'NoelHair_F310'
        js = []
        for a, b in zip(seq[:-1], seq[1:]):
            h, t = hp(a), hp(b)
            js.append({'n': a, 'h': h, 't': t, 'a': (t - h).normalized(), 'len': (t - h).length})
        chains.append({'name': g, 'js': js, 'k': 1.0 if front else 0.6, 'drag': 0.5 if front else 0.4, 'front': front})
    log('CHAINS', {'n': len(chains), 'joints': sum(len(c['js']) for c in chains)})
    if len(chains) != 12:
        raise RuntimeError('chain count %d' % len(chains))

    HIT = 0.012
    DOWN = Vector((0, 0, -1))
    LEVELS = {'mid': (1.0, 0.5)}
    RHO = {'NoelHair_F310': 0.7}
    XS = {}

    def setlevel(lev):
        for c in chains:
            rho = LEVELS[lev][1 if c['front'] else 0]
            rho = RHO.get(c['name'], rho)
            c['g'] = rho * c['k']
            for j in c['js']:
                co = j['a'].dot(DOWN)
                q = 1 - rho * rho * (1 - co * co)
                if q <= 0:
                    raise RuntimeError('gravity too strong for %s' % j['n'])
                j['a2'] = (j['a'] * (rho * co + math.sqrt(q)) - DOWN * rho).normalized()
    tails = [j['t'] for c in chains for j in c['js']]
    rest_skin = {o.name: ev(o) for o in skin}
    tb = tree([rest_skin['Body']])
    body = ob['Body']
    bm_ = body.data
    mn_ = [m.name if m else '-' for m in bm_.materials]
    ni = mn_.index('h9_line.002')
    si = mn_.index('N00_000_00_Body_00_SKIN')
    WV = [body.matrix_world @ v.co for v in bm_.vertices]
    uvd = bm_.uv_layers['UVMap'].data
    suv = {}
    for p in bm_.polygons:
        if p.material_index == si:
            for li, vi in zip(p.loop_indices, p.vertices):
                suv.setdefault(vi, tuple(uvd[li].uv))
    sk = list(suv)
    SP = np.array([WV[i] for i in sk], dtype=float)
    htree = tree([ev(o) for o in hair])
    nape = [p for p in bm_.polygons if p.material_index == ni]
    done, far, seen = 0, 0.0, 0
    for p in nape:
        vs = [WV[i] for i in p.vertices]
        c = sum(vs, Vector()) / len(vs)
        if c.z >= 1.385:
            continue
        dist = np.linalg.norm(SP - np.array(c), axis=1)
        k = int(dist.argmin())
        far = max(far, float(dist[k]))
        nrm = (body.matrix_world.to_3x3() @ p.normal).normalized()
        vis = False
        for yv in range(120, 241, 15):
            for el in (0, 10, 20):
                a, e = math.radians(yv), math.radians(el)
                d = Vector((-math.sin(a) * math.cos(e), math.cos(a) * math.cos(e), math.sin(e)))
                if nrm.dot(d) <= 0:
                    continue
                for q in [c] + [c.lerp(v, 0.8) for v in vs]:
                    if htree.ray_cast(q + d * 0.002, d, 0.3)[0] is None:
                        vis = True
        seen += int(vis)
        p.material_index = si
        for li in p.loop_indices:
            uvd[li].uv = suv[sk[k]]
        done += 1
    bm_.update()
    log('NAPE_FIX', {'nape_polys': len(nape), 'to_skin': done, 'max_uv_source_mm': round(far * 1000, 1), 'visible_at_rest': seen})
    if done == 0:
        raise RuntimeError('no nape polygons changed')
    bpy.context.view_layer.update()
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, 'rig5.blend'), copy=True)
    log('SAVED', os.path.join(OUT, 'rig5.blend'))
    for m in []:
        nd = []
        for n in (m.node_tree.nodes if m.node_tree else []):
            q = {'type': n.bl_idname}
            if getattr(n, 'image', None):
                q['image'] = [n.image.name, list(n.image.size), bool(n.image.packed_file), n.image.filepath]
            for s in n.inputs:
                if not s.is_linked and s.type in ('RGBA', 'VALUE') and hasattr(s, 'default_value'):
                    v = s.default_value
                    q[s.name] = round(v, 4) if s.type == 'VALUE' else [round(x, 4) for x in v]
            nd.append(q)
        log('MATERIAL', {'name': m.name, 'cull': m.use_backface_culling, 'nodes': nd})
    raw = [('head', 'J_Bip_C_Head', Vector((0, -0.020, 1.490)), 0.095),
           ('jaw', 'J_Bip_C_Head', Vector((0, 0.015, 1.425)), 0.065),
           ('neck', 'J_Bip_C_Neck', Vector((0, -0.034, 1.350)), 0.050)]
    for x in (-0.060, 0.060):
        for y in (-0.030,):
            loc = tb.ray_cast(Vector((x, y, 1.36)), Vector((0, 0, -1)), 0.3)[0]
            if loc is not None:
                raw.append(('sho_%d_%d' % (round(x * 1000), round(y * 1000)), 'J_Bip_C_UpperChest',
                            Vector((x * 0.75, y, loc.z - 0.0866)), 0.080))
    cols = []
    for nm, bn, c, r0 in raw:
        r = min(r0, min((t - c).length for t in tails) - HIT - 0.001)
        log('COLLIDER', {'name': nm, 'bone': bn, 'pos_mm': [round(v * 1000, 1) for v in c],
                         'r_mm': round(r * 1000, 1), 'want_mm': round(r0 * 1000, 1), 'used': r >= 0.010})
        if r >= 0.010:
            cols.append((nm, bn, c, r))
    setlevel('mid')
    log('PRECURL_deg', {j['n']: round(math.degrees(j['a'].angle(j['a2'])), 1) for c in chains for j in c['js']})
    with open(os.path.join(OUT, 'spring.json'), 'w', encoding='utf-8') as f:
        json.dump({'hit': HIT, 'gravity_over_stiffness_side_front': LEVELS, 'space': 'blender world rest, metres',
                   'chains': [{'root': c['js'][0]['n'], 'stiffness': c['k'], 'drag': c['drag'], 'gravity': c['g'], 'target_dirs': {j['n']: list(j['a2']) for j in c['js']}} for c in chains],
                   'colliders': [{'name': n, 'bone': b, 'pos': list(c), 'r': r} for n, b, c, r in cols]}, f, indent=1)

    pn, ph = hp('J_Bip_C_Neck'), hp('J_Bip_C_Head')

    def about(p, R):
        return Matrix.Translation(p) @ R.to_4x4() @ Matrix.Translation(-p)

    def drive(axis, deg, ry):
        Rr = Matrix.Rotation(math.radians(ry), 3, 'Z')
        Rn = Matrix.Rotation(math.radians(deg * 0.4), 3, axis)
        Rh = Matrix.Rotation(math.radians(deg * 0.6), 3, axis)
        D = {'J_Bip_C_UpperChest': Rr.to_4x4()}
        D['J_Bip_C_Neck'] = D['J_Bip_C_UpperChest'] @ about(pn, Rn)
        D['J_Bip_C_Head'] = D['J_Bip_C_Neck'] @ about(ph, Rh)
        return D, {'Root': Rr, 'J_Bip_C_Neck': Rn, 'J_Bip_C_Head': Rh}

    def ss(x):
        x = min(1.0, max(0.0, x))
        return x * x * (3 - 2 * x)

    MOT = [
        ('rest', 'Y', lambda t: 0.0, lambda t: 0.0, 2.0, 'last', 'mid'),
        ('tilt', 'Y', lambda t: 18 * ss(t / 0.4), lambda t: 0.0, 2.5, 'last', 'mid'),
        ('nod', 'X', lambda t: -18 * ss(t / 0.4), lambda t: 0.0, 2.5, 'last', 'mid'),
        ('turn', 'Z', lambda t: 0.0, lambda t: 70 * ss(t / 0.4), 2.0, 'peak', 'mid'),
        ('tilt_other', 'Y', lambda t: -18 * ss(t / 0.4), lambda t: 0.0, 2.5, 'last', 'mid'),
        ('deep', 'X', lambda t: -28 * ss(t / 0.5), lambda t: 0.0, 2.5, 'last', 'mid'),
    ]
    DT = 1 / 60

    def simulate(m):
        nm, ax, fh, fr, dur, pick, lev = m
        setlevel(lev)
        D, _ = drive(ax, fh(0), fr(0))
        st = {}
        for c in chains:
            for j in c['js']:
                p = D['J_Bip_C_Head'] @ j['t']
                st[j['n']] = [p.copy(), p.copy()]
        hist = []
        touched = {}
        for s in range(int(dur / DT) + 1):
            t = s * DT
            D, R = drive(ax, fh(t), fr(t))
            cc = [(n, D[b] @ c, r) for n, b, c, r in cols]
            Q, T, ang = {}, {}, []
            for c in chains:
                Dp = D['J_Bip_C_Head']
                for j in c['js']:
                    Rp = Dp.to_3x3()
                    h = Dp @ j['h']
                    cur, prev = st[j['n']]
                    nx = cur + (cur - prev) * (1 - c['drag']) + (Rp @ j['a2']) * (c['k'] * DT) + DOWN * (c['g'] * DT)
                    nx = h + (nx - h).normalized() * j['len']
                    for n, pc, r in cc:
                        v = nx - pc
                        if v.length <= r + HIT:
                            nx = pc + v.normalized() * (r + HIT)
                            nx = h + (nx - h).normalized() * j['len']
                            touched[n] = touched.get(n, 0) + 1
                    st[j['n']] = [nx, cur]
                    q = j['a'].rotation_difference(Rp.transposed() @ (nx - h).normalized())
                    Q[j['n']] = q
                    T[j['n']] = nx.copy()
                    ang.append(math.degrees(q.angle))
                    Dp = Dp @ about(j['h'], q.to_matrix())
            hist.append((float(np.mean(ang)), float(max(ang)), R, Q, T, t))
        k = len(hist) - 1 if pick == 'last' else max(range(6, len(hist)), key=lambda i: hist[i][0])
        x = hist[k]
        log('SIM', {'pose': nm, 't': round(x[5], 3), 'mean_deg': round(x[0], 3), 'max_deg': round(x[1], 3),
                    'max_deg_all': round(max(q[1] for q in hist), 2), 'touched': touched})
        yaw = fr(x[5]) + (fh(x[5]) if ax == 'Z' else 0)
        Dh = drive(ax, fh(x[5]), fr(x[5]))[0]['J_Bip_C_Head']
        log('TIP_SHIFT_mm', {'pose': nm, 'xyz': {c['name']: [round(v * 1000, 1) for v in (x[4][c['js'][-1]['n']] - Dh @ c['js'][-1]['t'])] for c in chains}})
        return x, yaw

    def setrot(bn, R):
        pb = arm.pose.bones[bn]
        M = pb.bone.matrix_local.to_3x3()
        pb.matrix_basis = (M.inverted() @ (A3.inverted() @ R @ A3) @ M).to_4x4()

    def apply(x):
        for pb in arm.pose.bones:
            pb.matrix_basis = Matrix.Identity(4)
        for bn, R in x[2].items():
            setrot(bn, R)
        for bn, q in x[3].items():
            setrot(bn, q.to_matrix())
        bpy.context.view_layer.update()
        err = 0.0
        for c in chains:
            seq = [j['n'] for j in c['js']] + [c['name'] + '_end']
            for a, b in zip(seq[:-1], seq[1:]):
                err = max(err, ((aw @ arm.pose.bones[b].head) - x[4][a]).length)
        log('APPLY_ERR_mm', round(err * 1000, 4))
        if err > 0.0005:
            raise RuntimeError('pose mismatch %.3f mm' % (err * 1000))

    def pierce():
        r = {}
        ts = {o.name: tree([ev(o)]) for o in skin}
        for o in hair:
            if o.name in ('h15_skinpatch', 'h15_clip'):
                continue
            V = ev(o)[0][::5]
            for sn, tr in ts.items():
                s = np.full(len(V), 0.03)
                for i, p in enumerate(V):
                    q = Vector(p)
                    loc, nor, _i, _d = tr.find_nearest(q, 0.03)
                    if loc is not None:
                        s[i] = (q - loc).dot(nor)
                r[o.name + '/' + sn] = s
        return r

    cd = bpy.data.cameras.new('rigcam')
    cam = ob.new('rigcam', cd)
    sc.collection.objects.link(cam)
    cd.type = 'ORTHO'
    cd.ortho_scale = 0.42
    cd.clip_start = 0.01
    cd.clip_end = 10
    sc.camera = cam
    S = 600
    r = sc.render
    r.resolution_x = S
    r.resolution_y = S
    r.resolution_percentage = 100
    r.use_border = False
    try:
        r.image_settings.media_type = 'IMAGE'
    except Exception:
        pass
    r.image_settings.file_format = 'PNG'
    VIEWS = [0, 315, 225]
    ctr = Vector((0, -0.025, 1.47))
    cells = {y: [] for y in VIEWS}
    base_cols = [q for q in cols if not q[0].startswith('sho_')]

    def shoulder(drop, spots):
        got = []
        for x, y in spots:
            for sg in (-1, 1):
                loc = tb.ray_cast(Vector((sg * x, y, 1.36)), Vector((0, 0, -1)), 0.3)[0]
                if loc is None:
                    continue
                c = Vector((sg * x * 0.75, y, loc.z - drop))
                rr = min(0.080, min((t - c).length for t in tails) - HIT - 0.001)
                if rr >= 0.010:
                    got.append(('sho_%d_%d' % (round(sg * x * 1000), round(y * 1000)), 'J_Bip_C_UpperChest', c, rr))
        return got

    def sample():
        ts = {o.name: tree([ev(o)]) for o in skin}
        got = {}
        for o in hair:
            if o.name in ('h15_skinpatch', 'h15_clip'):
                continue
            V = ev(o)[0][::20]
            for sn, tr in ts.items():
                s = np.full(len(V), 0.03)
                for i, p in enumerate(V):
                    q = Vector(p)
                    loc, nor, _i, _d = tr.find_nearest(q, 0.03)
                    if loc is not None:
                        s[i] = (q - loc).dot(nor)
                got[(o.name, sn)] = (V, s)
        return got

    for pb in arm.pose.bones:
        pb.matrix_basis = Matrix.Identity(4)
    bpy.context.view_layer.update()
    R0 = sample()
    side = [c['name'] for c in chains if not c['front'] and c['name'] != 'NoelHair_F310']
    SPOTS = {'base': [(0.060, -0.030)],
             'front': [(0.060, -0.030), (0.060, 0.015)],
             'front_outer': [(0.060, -0.030), (0.060, 0.015), (0.105, -0.030)]}
    soft = {n: 0.8 for n in side}
    soft['NoelHair_F310'] = 0.6
    RHOS = {'strong': {'NoelHair_F310': 0.7},
            'ear_weak': {'NoelHair_F310': 0.7, 'NoelHair_S080': 0.5},
            'soft': soft}
    EXTRA = {'strong': 0.0, 'ear_weak': 5.0, 'soft': 40.0}
    test = [m for m in MOT if m[0] in ('tilt', 'tilt_other', 'nod', 'deep')]
    results = []
    G_ = globals()
    keep = G_['log']
    G_['log'] = lambda *a: None
    try:
        for sp in SPOTS:
            for drop in (0.0786, 0.0826, 0.0866):
                for rn in RHOS:
                    cc_ = base_cols + shoulder(drop, SPOTS[sp])
                    cols[:] = cc_
                    RHO.clear()
                    RHO.update(RHOS[rn])
                    score, per, where = EXTRA[rn], {}, {}
                    for m in test:
                        x, _y = simulate(m)
                        apply(x)
                        n_, mx, tot = 0, 0.0, 0.0
                        for key, (V, s) in sample().items():
                            bad = (s < -0.0005) & (R0[key][1] > 0.0002)
                            if not bad.any():
                                continue
                            dep = -s[bad] * 1000
                            n_ += int(bad.sum())
                            mx = max(mx, float(dep.max()))
                            tot += float(dep.sum())
                            P0 = R0[key][0][bad]
                            an = np.degrees(np.arctan2(P0[:, 0], P0[:, 1] + 0.028)) % 360
                            for b in np.unique((an // 30).astype(int)):
                                k = (an // 30).astype(int) == b
                                where['%s %s/%s %d-%ddeg' % (m[0], key[0], key[1], b * 30, b * 30 + 30)] = [
                                    int(k.sum()), round(float(dep[k].max()), 1), round(float(P0[k][:, 2].mean()) * 1000)]
                        score += tot + 10 * max(0.0, x[1] - 18)
                        per[m[0]] = [n_, round(mx, 1), round(x[1], 1)]
                    results.append((score, sp, drop, rn, per, where, list(cc_)))
                    keep('TRY', {'spots': sp, 'drop_mm': round(drop * 1000, 1), 'gravity': rn, 'score': round(score, 1), 'n_max_deg': per})
    finally:
        G_['log'] = keep
    for r_ in results:
        if r_[1] == 'base' and r_[2] == 0.0866 and r_[3] == 'strong':
            log('WHERE_BEFORE', r_[5])
    best = min(results, key=lambda q: q[0])
    log('BEST', {'spots': best[1], 'drop_mm': round(best[2] * 1000, 1), 'gravity': best[3], 'score': round(best[0], 1), 'n_max_deg': best[4]})
    log('WHERE_BEST', best[5])
    cols[:] = best[6]
    RHO.clear()
    RHO.update(RHOS[best[3]])
    setlevel('mid')
    for n, b, c, rr in cols:
        log('COLLIDER_BEST', {'name': n, 'bone': b, 'pos_mm': [round(v * 1000, 1) for v in c], 'r_mm': round(rr * 1000, 1)})
    log('PRECURL_BEST_deg', {j['n']: round(math.degrees(j['a'].angle(j['a2'])), 1) for c in chains for j in c['js']})
    with open(os.path.join(OUT, 'spring.json'), 'w', encoding='utf-8') as f:
        json.dump({'hit': HIT, 'space': 'blender world rest, metres',
                   'chains': [{'root': c['js'][0]['n'], 'stiffness': c['k'], 'drag': c['drag'], 'gravity': c['g'],
                               'target_dirs': {j['n']: list(j['a2']) for j in c['js']}} for c in chains],
                   'colliders': [{'name': n, 'bone': b, 'pos': list(c), 'r': rr} for n, b, c, rr in cols]}, f, indent=1)
    ref = None
    for m in MOT:
        x, yaw = simulate(m)
        if m[0] == 'rest' and x[1] > 0.2:
            raise RuntimeError('rest pose moved %.3f deg' % x[1])
        apply(x)
        XS[m[0]] = x
        pc = pierce()
        if ref is None:
            ref = pc
        else:
            o_ = {}
            for k, s in pc.items():
                bad = (s < -0.0005) & (ref[k] > 0.0002)
                if bad.any():
                    o_[k] = {'n': int(bad.sum()), 'max_mm': round(float(-s[bad].min()) * 1000, 1)}
            log('NEW_PIERCE', {'pose': m[0], 'obj': o_})
        for y in VIEWS:
            a = math.radians(y + yaw)
            d = Vector((-math.sin(a), math.cos(a), 0))
            cam.location = Matrix.Rotation(math.radians(yaw), 3, 'Z') @ ctr + d * 2.0
            cam.rotation_mode = 'QUATERNION'
            cam.rotation_quaternion = (-d).to_track_quat('-Z', 'Y')
            fp = os.path.join(OUT, '%s_%03d.png' % (m[0], y))
            r.filepath = fp
            bpy.ops.render.render(write_still=True)
            im = bpy.data.images.load(fp)
            px = np.empty(S * S * 4, np.float32)
            im.pixels.foreach_get(px)
            bpy.data.images.remove(im)
            px = px.reshape(S, S, 4)
            al = px[..., 3:4].copy()
            px[..., :3] = px[..., :3] * al + 0.8 * (1 - al)
            px[..., 3] = 1
            cells[y].append(px)
        log('RENDERED', m[0])
    for y in VIEWS:
        big = np.ones((S * 2, S * 3, 4), np.float32)
        for k, px in enumerate(cells[y]):
            row, col = divmod(k, 3)
            y0 = (1 - row) * S
            big[y0:y0 + S, col * S:(col + 1) * S] = px
        im = bpy.data.images.new('sheet%03d' % y, S * 3, S * 2, alpha=True)
        im.pixels.foreach_set(big.ravel())
        im.filepath_raw = os.path.join(OUT, 'sheet_%03d.png' % y)
        im.file_format = 'PNG'
        im.save()
        log('SHEET', im.filepath_raw)
    log('ORDER', 'top: rest, tilt, nod / bottom: turn, tilt_other, deep')
    log('DONE', 'ok')
    return
    import colorsys
    names = []

    def labtree():
        VV, TT, LL, k = [], [], [], 0
        for o in hair + skin:
            V, T = ev(o)
            oe = o.evaluated_get(bpy.context.evaluated_depsgraph_get())
            me = oe.to_mesh()
            me.calc_loop_triangles()
            mi = np.empty(len(me.loop_triangles), np.int32)
            me.loop_triangles.foreach_get('material_index', mi)
            oe.to_mesh_clear()
            mats = [s.material.name if s.material else '-' for s in o.material_slots] or ['-']
            lut = []
            for mn in mats:
                key = o.name + ':' + mn
                if key not in names:
                    names.append(key)
                lut.append(names.index(key))
            LL.append(np.array(lut)[np.clip(mi, 0, len(lut) - 1)])
            VV.append(V)
            TT.append(T + k)
            k += len(V)
        t = BVHTree.FromPolygons(np.vstack(VV).tolist(), np.vstack(TT).tolist(), all_triangles=True)
        return t, np.concatenate(LL)

    def colour(i):
        return colorsys.hsv_to_rgb((i * 0.618034) % 1.0, 0.75, 0.55 + 0.4 * ((i % 3) / 2))

    G, WID = 200, 0.14
    UP = Vector((0, 0, 1))
    big = np.ones((S * 2, S * 3, 4), np.float32)
    hd = drive('X', -18, 0)
    Hi = hd[0]['J_Bip_C_Head'].inverted()
    for row, st_ in enumerate(('nod', 'deep')):
        Hi = drive('X', -18 if row == 0 else -28, 0)[0]['J_Bip_C_Head'].inverted()
        if True:
            apply(XS[st_])
        else:
            for pb in arm.pose.bones:
                pb.matrix_basis = Matrix.Identity(4)
            for bn, R in hd[1].items():
                setrot(bn, R)
            bpy.context.view_layer.update()
        tr, lab = labtree()
        for y, rx in ((225, -0.021), (180, 0.0)):
            a = math.radians(y)
            d = Vector((-math.sin(a), math.cos(a), 0))
            right = (-d).cross(UP)
            C = ctr + right * rx - UP * 0.109
            if y == 225:
                cd.ortho_scale = WID
                cam.location = C + d * 2.0
                cam.rotation_quaternion = (-d).to_track_quat('-Z', 'Y')
                fp = os.path.join(OUT, 'nape_%s.png' % st_)
                r.filepath = fp
                bpy.ops.render.render(write_still=True)
                im = bpy.data.images.load(fp)
                px = np.empty(S * S * 4, np.float32)
                im.pixels.foreach_get(px)
                bpy.data.images.remove(im)
                px = px.reshape(S, S, 4)
                al = px[..., 3:4].copy()
                px[..., :3] = px[..., :3] * al + 0.8 * (1 - al)
                px[..., 3] = 1
                y0 = (1 - row) * S
                big[y0:y0 + S, 0:S] = px
            g = np.ones((G, G, 4), np.float32)
            g[..., :3] = 0.9
            hits = {}
            for i in range(G):
                for jx in range(G):
                    p = C + right * (((jx + 0.5) / G - 0.5) * WID) + UP * (((i + 0.5) / G - 0.5) * WID) + d * 0.5
                    for _k in range(40):
                        loc, nor, ti, _d = tr.ray_cast(p, -d, 1.0)
                        if loc is None:
                            break
                        li = int(lab[ti])
                        if names[li].endswith(':h9_line') and nor.dot(-d) > 0:
                            p = loc - d * 0.00002
                            continue
                        g[i, jx, :3] = colour(li)
                        hits.setdefault(li, []).append((jx, G - 1 - i, *(Hi @ loc)))
                        break
            for li, v in sorted(hits.items(), key=lambda q: -len(q[1])):
                q = np.array(v)
                log('NAPE', {'state': st_, 'view': y, 'part': names[li], 'n': len(v),
                             'rgb': [int(c * 255) for c in colour(li)],
                             'px_box': [int(q[:, 0].min()), int(q[:, 1].min()), int(q[:, 0].max()), int(q[:, 1].max())],
                             'rest_min_mm': [round(float(c) * 1000, 1) for c in q[:, 2:].min(axis=0)],
                             'rest_max_mm': [round(float(c) * 1000, 1) for c in q[:, 2:].max(axis=0)]})
            col = 1 if y == 225 else 2
            y0 = (1 - row) * S
            big[y0:y0 + S, col * S:(col + 1) * S] = np.repeat(np.repeat(g, S // G, 0), S // G, 1)
    im = bpy.data.images.new('nape', S * 3, S * 2, alpha=True)
    im.pixels.foreach_set(big.ravel())
    im.filepath_raw = os.path.join(OUT, 'nape.png')
    im.file_format = 'PNG'
    im.save()
    log('SHEET', im.filepath_raw)
    log('DONE', 'ok')

try:
    main()
except Exception:
    log('ERROR', traceback.format_exc())
    raise