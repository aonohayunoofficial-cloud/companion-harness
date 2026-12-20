import bpy, bmesh, sys, os, json, math, struct, traceback
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

def out(s):
    print('T17OUT ' + s.encode('ascii', 'backslashreplace').decode('ascii'), flush=True)

class Stop(Exception):
    pass

BONES = ['hips', 'spine', 'chest', 'upperChest', 'neck', 'head',
         'leftShoulder', 'leftUpperArm', 'leftLowerArm', 'leftHand',
         'rightShoulder', 'rightUpperArm', 'rightLowerArm', 'rightHand',
         'leftUpperLeg', 'leftLowerLeg', 'leftFoot', 'leftToes',
         'rightUpperLeg', 'rightLowerLeg', 'rightFoot', 'rightToes']
REQ = ['hips', 'spine', 'chest', 'neck', 'head', 'leftUpperArm', 'leftLowerArm', 'leftHand',
       'rightUpperArm', 'rightLowerArm', 'rightHand', 'leftUpperLeg', 'leftLowerLeg', 'leftFoot',
       'rightUpperLeg', 'rightLowerLeg', 'rightFoot']

def load_np(path):
    img = bpy.data.images.load(path, check_existing=False)
    w, h = img.size
    a = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(a)
    a = a.reshape(h, w, 4)[::-1].copy()
    bpy.data.images.remove(img)
    return a

def save_np(a, path):
    h, w = a.shape[:2]
    img = bpy.data.images.new('t17tmp', w, h, alpha=True)
    img.pixels.foreach_set(np.ascontiguousarray(a[::-1]).astype(np.float32).ravel())
    img.filepath_raw = path
    img.file_format = 'PNG'
    img.save()
    bpy.data.images.remove(img)

def read_glb(path):
    b = open(path, 'rb').read()
    magic, ver, length = struct.unpack_from('<III', b, 0)
    if magic != 0x46546C67:
        raise Stop('not a glb/vrm file')
    off = 12; js = None; binc = None
    while off + 8 <= len(b):
        cl, ct = struct.unpack_from('<II', b, off); off += 8
        chunk = b[off:off + cl]; off += cl
        if ct == 0x4E4F534A:
            js = json.loads(chunk.decode('utf-8'))
        elif ct == 0x004E4942:
            binc = chunk
    if js is None or binc is None:
        raise Stop('glb chunks missing')
    return js, binc

CT = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
NC = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4, 'MAT4': 16}

def accessor(g, binc, i):
    a = g['accessors'][i]
    if 'bufferView' not in a:
        raise Stop('accessor without bufferView')
    bv = g['bufferViews'][a['bufferView']]
    dt = np.dtype(CT[a['componentType']]); n = NC[a['type']]; cnt = a['count']
    off = bv.get('byteOffset', 0) + a.get('byteOffset', 0)
    st = bv.get('byteStride', dt.itemsize * n)
    arr = np.ndarray(shape=(cnt, n), dtype=dt, buffer=binc, offset=off, strides=(st, dt.itemsize))
    return np.array(arr)

def qmat(q):
    x, y, z, w = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])

def local(nd):
    if 'matrix' in nd:
        return np.array(nd['matrix'], float).reshape(4, 4).T
    M = np.eye(4)
    M[:3, :3] = qmat(nd.get('rotation', [0, 0, 0, 1])) @ np.diag(nd.get('scale', [1, 1, 1]))
    M[:3, 3] = nd.get('translation', [0, 0, 0])
    return M

def worlds(g):
    nodes = g['nodes']; Wm = [None] * len(nodes); par = {}
    for i, nd in enumerate(nodes):
        for c in nd.get('children', []):
            par[c] = i
    def get(i):
        if Wm[i] is None:
            Lm = local(nodes[i])
            Wm[i] = (get(par[i]) @ Lm) if i in par else Lm
        return Wm[i]
    for i in range(len(nodes)):
        get(i)
    return Wm

def clear_scene():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)

def make_obj(name, V, F):
    me = bpy.data.meshes.new(name)
    me.from_pydata(V.tolist(), [], F.tolist())
    me.update()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob

def unit(v):
    n = np.linalg.norm(v)
    return v / n if n > 1e-9 else v

def comps(P2, cell=0.01):
    ij = np.floor(P2 / cell).astype(np.int64)
    cells = {}
    for n, k in enumerate(zip(ij[:, 0].tolist(), ij[:, 1].tolist())):
        cells.setdefault(k, []).append(n)
    lab = {}; cur = 0
    for k in cells:
        if k in lab:
            continue
        lab[k] = cur; st = [k]
        while st:
            a, b = st.pop()
            for da in (-1, 0, 1):
                for db in (-1, 0, 1):
                    nk = (a + da, b + db)
                    if nk in cells and nk not in lab:
                        lab[nk] = cur; st.append(nk)
        cur += 1
    Lb = np.empty(len(P2), np.int64)
    for k, idx in cells.items():
        Lb[idx] = lab[k]
    return Lb, cur

def pick(P2, ref, minpts=8, largest=False):
    if len(P2) < minpts:
        return None
    Lb, n = comps(P2)
    best = None; bd = 1e18
    for c in range(n):
        Q = P2[Lb == c]
        if len(Q) < minpts:
            continue
        mid = (Q.min(0) + Q.max(0)) / 2
        d = -len(Q) if largest else float(np.linalg.norm(mid - ref))
        if d < bd:
            bd = d; best = (mid, Q.min(0), Q.max(0))
    return best

def hslab(V, z, x0, y0, side=0, cx=0.0, largest=False):
    m = np.abs(V[:, 2] - z) < 0.012
    if side:
        m &= side * (V[:, 0] - cx) > 0.005
    return pick(V[m][:, :2], np.array([x0, y0]), largest=largest)

def ymid(V, x0, z, wx=0.03):
    m = (np.abs(V[:, 2] - z) < 0.012) & (np.abs(V[:, 0] - x0) < wx)
    if m.sum() < 4:
        return None
    return float((V[m, 1].min() + V[m, 1].max()) / 2)

def crotch(V, cx, cy, z0, H):
    m = (np.abs(V[:, 0] - cx) < 0.01) & (np.abs(V[:, 1] - cy) < 0.12) & (V[:, 2] > z0 + 0.15 * H) & (V[:, 2] < z0 + 0.75 * H)
    if m.sum() == 0:
        return None
    r = float((V[m, 2].min() - z0) / H)
    return r if 0.35 <= r <= 0.6 else None

def refine_plane(V, J, d, sg, cx):
    rel = V - J
    t = rel @ d
    m = (np.abs(t) < 0.012) & (np.linalg.norm(rel, axis=1) < 0.22) & (sg * (V[:, 0] - cx) > 0.02)
    P = rel[m]
    if len(P) < 8:
        return J
    u = unit(np.cross(d, np.array([0.0, 1.0, 0.0]))); w = unit(np.cross(u, d))
    c = pick(np.stack([P @ u, P @ w], 1), np.zeros(2))
    if c is None:
        return J
    return J + u * c[0][0] + w * c[0][1]

_D = [(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1), (1, 1, 1), (1, 1, -1),
      (1, -1, 1), (1, -1, -1), (-1, 1, 1), (-1, 1, -1), (-1, -1, 1), (-1, -1, -1)]
DIRS = [(Vector(d) + Vector((0.013, 0.021, 0.007))).normalized() for d in _D]

def inside(bvh, p):
    p = Vector(tuple(float(v) for v in p)); odd = 0; enc = 0
    for d in DIRS:
        o = p.copy(); n = 0
        for _ in range(64):
            hit = bvh.ray_cast(o, d, 10.0)
            if hit[0] is None:
                break
            n += 1; o = hit[0] + d * 1e-4
        odd += n % 2; enc += 1 if n > 0 else 0
    nr = bvh.find_nearest(p)
    return odd, enc, (nr[3] * 1000.0 if nr[0] is not None else -1.0)

def report(bvh, J):
    nin = 0; outs = []; tot = 0
    for b in BONES:
        if b not in J:
            continue
        tot += 1
        odd, enc, mm = inside(bvh, J[b])
        out('joint %s %d %d %.0f' % (b, odd, enc, mm))
        if odd >= 10:
            nin += 1
        else:
            outs.append(b)
    out('label %d %d %s' % (nin, tot, ','.join(outs) if outs else '-'))

def render_row(objs, J, outd, z0, H, cx, cy):
    sc = bpy.context.scene
    grey = bpy.data.materials.new('t17grey'); grey.diffuse_color = (0.82, 0.82, 0.82, 1.0)
    red = bpy.data.materials.new('t17red'); red.diffuse_color = (1.0, 0.05, 0.05, 1.0)
    for o in objs:
        o.data.materials.clear(); o.data.materials.append(grey)
        o.hide_render = False
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=12, v_segments=8, radius=0.014 * H / 1.55)
    sm = bpy.data.meshes.new('t17ball'); bm.to_mesh(sm); bm.free()
    sm.materials.append(red)
    for n, p in J.items():
        b = bpy.data.objects.new('j_' + n, sm)
        b.location = tuple(float(v) for v in p)
        sc.collection.objects.link(b)
    sc.render.engine = 'BLENDER_WORKBENCH'
    sh = sc.display.shading; sh.light = 'STUDIO'; sh.color_type = 'MATERIAL'
    sh.show_xray = True; sh.xray_alpha = 0.35
    sc.render.resolution_x = 256; sc.render.resolution_y = 256; sc.render.resolution_percentage = 100
    sc.render.film_transparent = False
    sc.render.image_settings.file_format = 'PNG'
    try:
        sc.view_settings.view_transform = 'Standard'
    except Exception:
        pass
    cells = os.path.join(outd, 'cells'); os.makedirs(cells, exist_ok=True)
    camd = bpy.data.cameras.new('t17cam'); camd.type = 'ORTHO'; camd.clip_start = 0.01; camd.clip_end = 20
    cam = bpy.data.objects.new('t17cam', camd); sc.collection.objects.link(cam); sc.camera = cam
    def shoot(name, yaw, c, scale):
        a = math.radians(yaw); d = 4.0
        cam.location = (float(c[0]) + d * math.sin(a), float(c[1]) - d * math.cos(a), float(c[2]))
        cam.rotation_euler = (math.radians(90), 0.0, a)
        camd.ortho_scale = float(scale)
        q = os.path.join(cells, name + '.png'); sc.render.filepath = q
        bpy.ops.render.render(write_still=True)
        return q
    S = J['leftUpperArm']; E = J['leftLowerArm']; Wr = J['leftHand']; K = J['leftLowerLeg']
    hc = (J['hips'] + J['leftUpperLeg'] + J['rightUpperLeg']) / 3.0
    f = H / 1.55
    mid = np.array([cx, cy, z0 + H / 2])
    shots = [('full_front', 0, mid, H * 1.1), ('full_side', 90, mid, H * 1.1),
             ('arm_front', 0, (S + Wr) / 2, max(0.3 * f, 1.5 * float(np.linalg.norm(Wr - S)))),
             ('elbow_side', 90, E, 0.3 * f), ('knee_side', 90, K, 0.35 * f), ('hips_front', 0, hc, 0.4 * f)]
    paths = [shoot(*s) for s in shots]
    gap = 4; cs = 256
    G = np.full((cs, 6 * cs + 5 * gap, 4), 0.16, np.float32); G[..., 3] = 1
    for i, q in enumerate(paths):
        a = load_np(q)
        G[:, i * (cs + gap):i * (cs + gap) + cs] = a[:cs, :cs]
    save_np(G, os.path.join(outd, 'row.png'))

def ref(vrm, outd):
    os.makedirs(outd, exist_ok=True)
    g, binc = read_glb(vrm)
    ext = g.get('extensions', {})
    if 'VRMC_vrm' in ext:
        vx = ext['VRMC_vrm']; ver = '1.0'
        hb = {k: v['node'] for k, v in vx['humanoid']['humanBones'].items() if 'node' in v}
    elif 'VRM' in ext:
        vx = ext['VRM']; ver = '0.x'
        hb = {e['bone']: e['node'] for e in vx['humanoid']['humanBones'] if 'node' in e}
    else:
        raise Stop('VRM extension not found')
    meta = {}
    for k, v in vx.get('meta', {}).items():
        if k in ('thumbnailImage', 'texture'):
            continue
        if isinstance(v, list):
            v = ', '.join(str(x) for x in v)
        if isinstance(v, (str, bool, int, float)):
            meta[k] = v
    with open(os.path.join(outd, 'meta.json'), 'w', encoding='utf-8') as fp:
        json.dump(meta, fp, ensure_ascii=False)
    out('vrm version %s / humanoid bones %d' % (ver, len(hb)))
    miss = [b for b in REQ if b not in hb]
    if miss:
        raise Stop('required bones missing: ' + ','.join(miss))
    Wm = worlds(g)
    vrm0 = ver == '0.x'
    def conv(P):
        P = np.asarray(P, float).reshape(-1, 3)
        Q = np.stack([P[:, 0], -P[:, 2], P[:, 1]], 1)
        if vrm0:
            Q[:, 0] *= -1; Q[:, 1] *= -1
        return Q
    J = {b: conv(Wm[hb[b]][:3, 3])[0] for b in BONES if b in hb}
    objs = []; names = []
    for i, nd in enumerate(g['nodes']):
        if 'mesh' not in nd:
            continue
        mdef = g['meshes'][nd['mesh']]
        name = mdef.get('name') or nd.get('name') or ('mesh%d' % i)
        M = np.eye(4) if 'skin' in nd else Wm[i]
        Vs = []; Fs = []; off = 0
        for pr in mdef['primitives']:
            if pr.get('mode', 4) != 4:
                continue
            P = accessor(g, binc, pr['attributes']['POSITION']).astype(float)
            idx = accessor(g, binc, pr['indices']).ravel().astype(np.int64) if 'indices' in pr else np.arange(len(P))
            P = P @ M[:3, :3].T + M[:3, 3]
            Vs.append(conv(P)); Fs.append(idx.reshape(-1, 3) + off); off += len(P)
        if not Vs:
            continue
        V = np.concatenate(Vs); F = np.concatenate(Fs)
        names.append('%s(%d)' % (name, len(V)))
        objs.append((name, V, F))
    if not objs:
        raise Stop('no mesh in vrm')
    allV = np.concatenate([o[1] for o in objs])
    zmin = float(allV[:, 2].min()); HT = float(allV[:, 2].max() - zmin)
    sh = np.array([0.0, 0.0, zmin])
    for b in J:
        J[b] = J[b] - sh
    clear_scene()
    obs = []; Vb = []; Fb = []; nb = 0
    for name, V, F in objs:
        V = V - sh
        obs.append(make_obj('ref_' + name, V, F))
        if 'hair' not in name.lower():
            Vb.append(V); Fb.append(F + nb); nb += len(V)
    if not Vb:
        raise Stop('no non-hair mesh')
    Vb = np.concatenate(Vb); Fb = np.concatenate(Fb)
    out('meshes ' + ' '.join(names) + ' / height %.3f m' % HT)
    lr = float(J['leftUpperArm'][0] - J['hips'][0])
    out('check leftUpperArm.x - hips.x = %.3f (must be > 0)' % lr)
    if lr <= 0:
        raise Stop('left/right looks reversed')
    if 'leftToes' in J:
        fy = float(J['leftToes'][1] - J['leftFoot'][1])
        out('check leftToes.y - leftFoot.y = %.3f (must be < 0, front is -Y)' % fy)
        if fy >= 0:
            raise Stop('front/back looks reversed')
    hx, hy = float(J['hips'][0]), float(J['hips'][1])
    crT = crotch(Vb, hx, hy, 0.0, HT)
    c = hslab(Vb, J['chest'][2], hx, hy)
    if c is None:
        raise Stop('chest slab empty on template')
    halfT = float((c[2][0] - c[1][0]) / 2 / HT)
    fr = []
    for sd in ('left', 'right'):
        UA = J[sd + 'UpperArm']; LA = J[sd + 'LowerArm']; HD = J[sd + 'Hand']
        d = HD - UA; lh = float(np.linalg.norm(d)); d = d / lh
        rel = Vb - UA; t = rel @ d
        perp = np.linalg.norm(rel - np.outer(t, d), axis=1)
        m = (t > lh) & (perp < 0.06)
        if m.sum() == 0:
            raise Stop('template hand tip not found')
        Lt = float(t[m].max())
        fr.append((float((LA - UA) @ d) / Lt, lh / Lt, Lt / HT))
    fe, fw, LT = [float(v) for v in np.mean(fr, 0)]
    out('ref crotch %s / chest half width %.3f / elbow at %.3f wrist at %.3f of arm / arm length %.3f (ratios of height)'
        % ('%.3f' % crT if crT is not None else 'none', halfT, fe, fw, LT))
    bvh = BVHTree.FromPolygons([tuple(v) for v in Vb.tolist()], [tuple(f) for f in Fb.tolist()])
    report(bvh, J)
    JT = {b: [float((J[b][0] - hx) / HT), float((J[b][1] - hy) / HT), float(J[b][2] / HT)] for b in J}
    with open(os.path.join(outd, 'ref.json'), 'w', encoding='utf-8') as fp:
        json.dump({'J': JT, 'crT': crT, 'halfT': halfT, 'fe': fe, 'fw': fw, 'LT': LT, 'HT': HT, 'version': ver}, fp)
    render_row(obs, J, outd, 0.0, HT, hx, hy)
    out('row saved')

def fit(blend, outd, refp, tag):
    os.makedirs(outd, exist_ok=True)
    R = json.load(open(refp, encoding='utf-8'))
    JT = {k: np.array(v, float) for k, v in R['J'].items()}
    bpy.ops.wm.open_mainfile(filepath=blend)
    meshes = [o for o in bpy.data.objects if o.type == 'MESH']
    if len(meshes) != 1:
        raise Stop('mesh count %d' % len(meshes))
    ob = meshes[0]; mw = ob.matrix_world.copy()
    for md in list(ob.modifiers):
        ob.modifiers.remove(md)
    ob.parent = None; ob.matrix_world = mw
    for o in list(bpy.data.objects):
        if o != ob:
            bpy.data.objects.remove(o, do_unlink=True)
    me = ob.data
    nv = len(me.vertices)
    co = np.empty(nv * 3, np.float32); me.vertices.foreach_get('co', co); co = co.reshape(-1, 3).astype(float)
    M = np.array(mw, dtype=float)
    V = co @ M[:3, :3].T + M[:3, 3]
    z0 = float(V[:, 2].min()); H = float(V[:, 2].max() - z0)
    c = hslab(V, z0 + JT['hips'][2] * H, 0.0, 0.0, largest=True)
    if c is None:
        raise Stop('hips slab empty')
    cx, cy = float(c[0][0]), float(c[0][1])
    crT = R['crT']; crG = crotch(V, cx, cy, z0, H)
    use = crT is not None and crG is not None
    def zr(r):
        if not use:
            return z0 + r * H
        if r <= crT:
            return z0 + r * crG / crT * H
        return z0 + (crG + (r - crT) * (1 - crG) / (1 - crT)) * H
    c = hslab(V, zr(JT['hips'][2]), cx, cy)
    if c is not None:
        cx, cy = float(c[0][0]), float(c[0][1])
    ch = hslab(V, zr(JT['chest'][2]), cx, cy)
    halfG = float((ch[2][0] - ch[1][0]) / 2 / H) if ch is not None else R['halfT']
    k = halfG / R['halfT']
    out('fit H=%.3f cx=%.3f cy=%.3f crotch=%s crotch_ref=%s chest_half=%.3f k=%.2f'
        % (H, cx, cy, '%.3f' % crG if crG is not None else 'none', '%.3f' % crT if crT is not None else 'none', halfG, k))
    def init(b):
        x, y, r = JT[b]
        return np.array([cx + k * x * H, cy + y * H, zr(r)])
    J = {}
    for b in ['hips', 'spine', 'chest', 'upperChest', 'neck', 'head']:
        if b not in JT:
            continue
        p = init(b); c = hslab(V, p[2], p[0], p[1])
        if c is not None:
            p[0], p[1] = c[0]
        J[b] = p
    for b in ['leftShoulder', 'rightShoulder', 'leftUpperArm', 'rightUpperArm', 'leftUpperLeg', 'rightUpperLeg']:
        if b not in JT:
            continue
        p = init(b); y = ymid(V, p[0], p[2])
        if y is not None:
            p[1] = y
        J[b] = p
    fe, fw = R['fe'], R['fw']
    for sd, sg in (('left', 1), ('right', -1)):
        S = J[sd + 'UpperArm']
        m = (sg * (V[:, 0] - cx) > 0) & (V[:, 2] > z0 + 0.3 * H)
        Vi = V[m]
        T = Vi[int(np.argmax(sg * (Vi[:, 0] - cx)))]
        E = S + fe * (T - S); Wr = S + fw * (T - S); E_line = E.copy()
        for it in range(2):
            E = refine_plane(V, E, unit(Wr - S), sg, cx)
            Wr = refine_plane(V, Wr, unit(T - E), sg, cx)
        J[sd + 'LowerArm'] = E; J[sd + 'Hand'] = Wr
        dST = unit(T - S); v = E - S
        bend = float(np.linalg.norm(v - (v @ dST) * dST)) * 1000
        out('arm %s length_ratio=%.2f elbow_off_line=%.0fmm elbow_moved=%.0fmm'
            % (sd, float(np.linalg.norm(T - S)) / H / R['LT'], bend, float(np.linalg.norm(E - E_line)) * 1000))
    for sd, sg in (('left', 1), ('right', -1)):
        for b in (sd + 'LowerLeg', sd + 'Foot'):
            p = init(b); c = hslab(V, p[2], p[0], p[1], side=sg, cx=cx)
            if c is not None:
                p[0], p[1] = c[0]
            J[b] = p
        tb = sd + 'Toes'
        if tb in JT:
            J[tb] = J[sd + 'Foot'] + (JT[tb] - JT[sd + 'Foot']) * np.array([k * H, H, H])
    bvh = BVHTree.FromPolygons([tuple(v) for v in V.tolist()], [tuple(p.vertices) for p in me.polygons], all_triangles=False)
    report(bvh, J)
    with open(os.path.join(outd, tag + '_joints.json'), 'w', encoding='utf-8') as fp:
        json.dump({b: [float(x) for x in J[b]] for b in J}, fp)
    render_row([ob], J, outd, z0, H, cx, cy)
    out('row saved')

try:
    argv = sys.argv[sys.argv.index('--') + 1:]
    if argv[0] == 'ref':
        ref(argv[1], argv[2])
    elif argv[0] == 'fit':
        fit(argv[1], argv[2], argv[3], argv[4])
    else:
        raise Stop('unknown mode')
    print('T17DONE', flush=True)
except Stop as e:
    print('T17ERR ' + str(e), flush=True)
except Exception:
    print('T17ERR ' + traceback.format_exc().replace('\n', ' | ').encode('ascii', 'backslashreplace').decode('ascii'), flush=True)