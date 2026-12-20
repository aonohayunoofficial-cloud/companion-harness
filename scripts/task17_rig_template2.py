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

def grid(paths, ncol, cs, outp):
    gap = 4; nrow = (len(paths) + ncol - 1) // ncol
    G = np.full((nrow * cs + (nrow - 1) * gap, ncol * cs + (ncol - 1) * gap, 4), 0.16, np.float32); G[..., 3] = 1
    for i, q in enumerate(paths):
        r, c = divmod(i, ncol)
        a = load_np(q)
        G[r * (cs + gap):r * (cs + gap) + cs, c * (cs + gap):c * (cs + gap) + cs] = a[:cs, :cs]
    save_np(G, outp)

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

def unit(v):
    v = np.asarray(v, float); n = np.linalg.norm(v)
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

def pick_contain(P2, ref, minpts=8):
    if len(P2) < minpts:
        return None
    Lb, n = comps(P2)
    best = None; bn = -1; near = None; nd = 1e18
    for c in range(n):
        Q = P2[Lb == c]
        if len(Q) < minpts:
            continue
        mn = Q.min(0); mx = Q.max(0); mid = (mn + mx) / 2
        if (ref >= mn - 0.005).all() and (ref <= mx + 0.005).all() and len(Q) > bn:
            bn = len(Q); best = (mid, mn, mx)
        d = float(np.linalg.norm(mid - ref))
        if d < nd:
            nd = d; near = (mid, mn, mx)
    return best if best is not None else near

def pick_largest(P2, minpts=8):
    if len(P2) < minpts:
        return None
    Lb, n = comps(P2); best = None; bn = 0
    for c in range(n):
        Q = P2[Lb == c]
        if len(Q) >= minpts and len(Q) > bn:
            bn = len(Q); best = ((Q.min(0) + Q.max(0)) / 2, Q.min(0), Q.max(0))
    return best

def slab(V, z, ref=None, side=0, cx=0.0):
    m = np.abs(V[:, 2] - z) < 0.012
    if side:
        m &= side * (V[:, 0] - cx) > 0.005
    P2 = V[m][:, :2]
    if ref is None:
        return pick_largest(P2)
    return pick_contain(P2, np.asarray(ref, float))

def width(c, H):
    return float((c[2][0] - c[1][0]) / 2 / H) if c is not None else None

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
    c = pick_contain(np.stack([P @ u, P @ w], 1), np.zeros(2))
    if c is None:
        return J
    return J + u * c[0][0] + w * c[0][1]

def wind(TA, P):
    res = []
    for p in P:
        p = np.asarray(p, float)
        A = TA[:, 0] - p; B = TA[:, 1] - p; C = TA[:, 2] - p
        la = np.sqrt((A * A).sum(1)); lb = np.sqrt((B * B).sum(1)); lc = np.sqrt((C * C).sum(1))
        num = (A * np.cross(B, C)).sum(1)
        den = la * lb * lc + (A * B).sum(1) * lc + (B * C).sum(1) * la + (C * A).sum(1) * lb
        res.append(float(np.arctan2(num, den).sum() / (2 * np.pi)))
    return res

_D = [(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1), (1, 1, 1), (1, 1, -1),
      (1, -1, 1), (1, -1, -1), (-1, 1, 1), (-1, 1, -1), (-1, -1, 1), (-1, -1, -1)]
DIRS = [(Vector(d) + Vector((0.013, 0.021, 0.007))).normalized() for d in _D]

def parity(bvh, p):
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

def central(bvh, p, d):
    d = unit(d)
    c = np.cross(d, [0.0, 0.0, 1.0])
    u = unit(c) if np.linalg.norm(c) > 0.2 else unit(np.cross(d, [1.0, 0.0, 0.0]))
    w = unit(np.cross(d, u)); worst = 0.0
    P = Vector(tuple(float(v) for v in p))
    for ang in (0, 45, 90, 135):
        a = math.radians(ang); e = math.cos(a) * u + math.sin(a) * w
        ds = []
        for s in (1.0, -1.0):
            hit = bvh.ray_cast(P, Vector(tuple(float(v) for v in s * e)), 1.0)
            if hit[0] is None:
                return 1.0
            ds.append(hit[3])
        worst = max(worst, abs(ds[0] - ds[1]) / (ds[0] + ds[1] + 1e-9))
    return worst

def pairs(J):
    P = [('hips', 'spine'), ('spine', 'chest')]
    top = 'upperChest' if 'upperChest' in J else 'chest'
    if top == 'upperChest':
        P.append(('chest', 'upperChest'))
    P += [(top, 'neck'), ('neck', 'head')]
    for s in ('left', 'right'):
        sh = s + 'Shoulder' if (s + 'Shoulder') in J else top
        if sh != top:
            P.append((top, sh))
        P += [(sh, s + 'UpperArm'), (s + 'UpperArm', s + 'LowerArm'), (s + 'LowerArm', s + 'Hand'),
              ('hips', s + 'UpperLeg'), (s + 'UpperLeg', s + 'LowerLeg'), (s + 'LowerLeg', s + 'Foot')]
        if (s + 'Toes') in J:
            P.append((s + 'Foot', s + 'Toes'))
    return [p for p in P if p[0] in J and p[1] in J]

def cen_targets(J):
    T = []
    for sd in ('left', 'right'):
        S, E, Wr = J[sd + 'UpperArm'], J[sd + 'LowerArm'], J[sd + 'Hand']
        U, K, Fo = J[sd + 'UpperLeg'], J[sd + 'LowerLeg'], J[sd + 'Foot']
        T += [(sd + 'LowerArm', E, Wr - S), (sd + 'UpperArm_mid', (S + E) / 2, E - S), (sd + 'LowerArm_mid', (E + Wr) / 2, Wr - E),
              (sd + 'LowerLeg', K, Fo - U), (sd + 'UpperLeg_mid', (U + K) / 2, K - U), (sd + 'LowerLeg_mid', (K + Fo) / 2, Fo - K)]
    return T

def scene_setup(objs, J, H):
    sc = bpy.context.scene
    grey = bpy.data.materials.new('t17grey'); grey.diffuse_color = (0.82, 0.82, 0.82, 1.0)
    red = bpy.data.materials.new('t17red'); red.diffuse_color = (1.0, 0.05, 0.05, 1.0)
    blue = bpy.data.materials.new('t17blue'); blue.diffuse_color = (0.1, 0.35, 1.0, 1.0)
    for o in objs:
        o.data.materials.clear(); o.data.materials.append(grey)
        o.hide_render = False
    f = H / 1.55
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=12, v_segments=8, radius=0.011 * f)
    sm = bpy.data.meshes.new('t17ball'); bm.to_mesh(sm); bm.free()
    sm.materials.append(red)
    for n, p in J.items():
        b = bpy.data.objects.new('j_' + n, sm)
        b.location = tuple(float(v) for v in p)
        sc.collection.objects.link(b)
    for a, b in pairs(J):
        cu = bpy.data.curves.new('t17b', 'CURVE'); cu.dimensions = '3D'; cu.bevel_depth = 0.0035 * f
        sp = cu.splines.new('POLY'); sp.points.add(1)
        sp.points[0].co = (float(J[a][0]), float(J[a][1]), float(J[a][2]), 1.0)
        sp.points[1].co = (float(J[b][0]), float(J[b][1]), float(J[b][2]), 1.0)
        cu.materials.append(blue)
        o = bpy.data.objects.new('t17b', cu); sc.collection.objects.link(o)
    sc.render.engine = 'BLENDER_WORKBENCH'
    sh = sc.display.shading; sh.light = 'STUDIO'; sh.color_type = 'MATERIAL'
    sh.show_xray = True; sh.xray_alpha = 0.35
    sc.render.resolution_percentage = 100
    sc.render.film_transparent = False
    sc.render.image_settings.file_format = 'PNG'
    try:
        sc.view_settings.view_transform = 'Standard'
    except Exception:
        pass
    camd = bpy.data.cameras.new('t17cam'); camd.type = 'ORTHO'
    cam = bpy.data.objects.new('t17cam', camd); sc.collection.objects.link(cam); sc.camera = cam
    def shoot(path, res, yaw, c, scale, clip=0.0):
        sc.render.resolution_x = res; sc.render.resolution_y = res
        a = math.radians(yaw); d = 4.0
        cam.location = (float(c[0]) + d * math.sin(a), float(c[1]) - d * math.cos(a), float(c[2]))
        cam.rotation_euler = (math.radians(90), 0.0, a)
        camd.ortho_scale = float(scale)
        if clip > 0:
            camd.clip_start = d - clip; camd.clip_end = d + clip
        else:
            camd.clip_start = 0.01; camd.clip_end = 20.0
        sc.render.filepath = path
        bpy.ops.render.render(write_still=True)
        return path
    return shoot

def render_row(shoot, J, outd, z0, H, cx, cy):
    cells = os.path.join(outd, 'cells'); os.makedirs(cells, exist_ok=True)
    f = H / 1.55
    S = J['leftUpperArm']; E = J['leftLowerArm']; Wr = J['leftHand']; K = J['leftLowerLeg']
    hc = (J['hips'] + J['leftUpperLeg'] + J['rightUpperLeg']) / 3.0
    mid = np.array([cx, cy, z0 + H / 2])
    shots = [('full_front', 0, mid, H * 1.1), ('full_side', 90, mid, H * 1.1),
             ('arm_front', 0, (S + Wr) / 2, max(0.3 * f, 1.5 * float(np.linalg.norm(Wr - S)))),
             ('elbow_side', 90, E, 0.3 * f), ('knee_side', 90, K, 0.35 * f), ('hips_front', 0, hc, 0.4 * f)]
    paths = [shoot(os.path.join(cells, n + '.png'), 256, y, c, s) for n, y, c, s in shots]
    grid(paths, 6, 256, os.path.join(outd, 'row.png'))

def render_check(shoot, J, outd, H):
    cells = os.path.join(outd, 'cells'); os.makedirs(cells, exist_ok=True)
    f = H / 1.55
    ch = (J['leftUpperArm'] + J['rightUpperArm'] + J['chest']) / 3.0
    hc = (J['hips'] + J['leftUpperLeg'] + J['rightUpperLeg']) / 3.0
    shots = [('c_lelbow_front', 0, J['leftLowerArm'], 0.22 * f, 0.15 * f),
             ('c_relbow_front', 0, J['rightLowerArm'], 0.22 * f, 0.15 * f),
             ('c_lelbow_side', 90, J['leftLowerArm'], 0.22 * f, 0.15 * f),
             ('c_shoulders', 0, ch, 0.5 * f, 0.3 * f),
             ('c_lknee_front', 0, J['leftLowerLeg'], 0.25 * f, 0.15 * f),
             ('c_rknee_front', 0, J['rightLowerLeg'], 0.25 * f, 0.15 * f),
             ('c_lknee_side', 90, J['leftLowerLeg'], 0.25 * f, 0.15 * f),
             ('c_hips', 0, hc, 0.4 * f, 0.3 * f)]
    paths = [shoot(os.path.join(cells, n + '.png'), 384, y, c, s, cl) for n, y, c, s, cl in shots]
    grid(paths, 4, 384, os.path.join(outd, 'check_raw.png'))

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
    objs = []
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
        if Vs:
            objs.append((name, np.concatenate(Vs), np.concatenate(Fs)))
    allV = np.concatenate([o[1] for o in objs])
    zmin = float(allV[:, 2].min()); HT = float(allV[:, 2].max() - zmin)
    sh = np.array([0.0, 0.0, zmin])
    for b in J:
        J[b] = J[b] - sh
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    obs = []; Vb = []; Fb = []; nb = 0
    for name, V, F in objs:
        V = V - sh
        me = bpy.data.meshes.new('ref_' + name); me.from_pydata(V.tolist(), [], F.tolist()); me.update()
        ob = bpy.data.objects.new('ref_' + name, me); bpy.context.scene.collection.objects.link(ob); obs.append(ob)
        if 'hair' not in name.lower():
            Vb.append(V); Fb.append(F + nb); nb += len(V)
    Vb = np.concatenate(Vb); Fb = np.concatenate(Fb)
    if float(J['leftUpperArm'][0] - J['hips'][0]) <= 0:
        raise Stop('left/right looks reversed')
    hx, hy = float(J['hips'][0]), float(J['hips'][1])
    crT = crotch(Vb, hx, hy, 0.0, HT)
    ws = [width(slab(Vb, J[b][2], (hx, hy)), HT) for b in ('spine', 'hips')]
    ws = [w for w in ws if w]
    if not ws:
        raise Stop('template torso width not found')
    halfT = min(ws)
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
    out('info template: vrm %s / height %.3f m / crotch %s / torso half width %.3f (spine %s, hips %s) / elbow %.3f wrist %.3f of arm'
        % (ver, HT, '%.3f' % crT if crT is not None else 'none', halfT, '%.3f' % ws[0], '%.3f' % ws[-1], fe, fw))
    TA = Vb[Fb]
    bvh = BVHTree.FromPolygons([tuple(v) for v in Vb.tolist()], [tuple(f) for f in Fb.tolist()])
    allj = [b for b in BONES if b in J]
    WJ = wind(TA, [J[b] for b in allj])
    nin = 0
    for b, w in zip(allj, WJ):
        odd, enc, mm = parity(bvh, J[b])
        out('rj %s %.2f %d %.0f' % (b, w, odd, mm))
        nin += 1 if abs(w) >= 0.5 else 0
    out('rlabel %d %d' % (nin, len(allj)))
    for n, p, d in cen_targets(J):
        out('rc %s %.2f' % (n, central(bvh, p, d)))
    JT = {b: [float((J[b][0] - hx) / HT), float((J[b][1] - hy) / HT), float(J[b][2] / HT)] for b in J}
    with open(os.path.join(outd, 'ref.json'), 'w', encoding='utf-8') as fp:
        json.dump({'J': JT, 'crT': crT, 'halfT': halfT, 'fe': fe, 'fw': fw, 'LT': LT, 'HT': HT}, fp)
    shoot = scene_setup(obs, J, HT)
    render_row(shoot, J, outd, 0.0, HT, hx, hy)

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
    bm = bmesh.new(); bm.from_mesh(ob.data); bm.transform(mw)
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    bm.normal_update(); bm.verts.ensure_lookup_table()
    V = np.array([v.co[:] for v in bm.verts], float)
    VN = np.array([v.normal[:] for v in bm.verts], float)
    F = np.array([[v.index for v in f.verts] for f in bm.faces], np.int64)
    bm.free()
    TA = V[F]
    bvh = BVHTree.FromPolygons([tuple(v) for v in V.tolist()], [tuple(f) for f in F.tolist()])
    z0 = float(V[:, 2].min()); H = float(V[:, 2].max() - z0); f = H / 1.55
    band = (V[:, 2] > z0 + 0.3 * H) & (V[:, 2] < z0 + 0.8 * H)
    cx = float(np.median(V[band, 0])); cy = float(np.median(V[band, 1]))
    crT = R['crT']
    state = {'crG': crotch(V, cx, cy, z0, H)}
    def zr(r):
        crG = state['crG']
        if crT is None or crG is None:
            return z0 + r * H
        if r <= crT:
            return z0 + r * crG / crT * H
        return z0 + (crG + (r - crT) * (1 - crG) / (1 - crT)) * H
    c = slab(V, zr(JT['spine'][2]), (cx, cy))
    if c is None:
        raise Stop('torso slab empty')
    cx, cy = float(c[0][0]), float(c[0][1])
    state['crG'] = crotch(V, cx, cy, z0, H)
    crG = state['crG']
    ws = [width(slab(V, zr(JT[b][2]), (cx, cy)), H) for b in ('spine', 'hips')]
    ws = [w for w in ws if w]
    halfG = min(ws) if ws else R['halfT']
    k0 = halfG / R['halfT']; k = min(max(k0, 0.7), 1.5)
    out('info center x %.3f y %.3f / crotch %s (template %s) / torso half width %.3f / k %.2f%s'
        % (cx, cy, '%.3f' % crG if crG is not None else 'none', '%.3f' % crT if crT is not None else 'none',
           halfG, k, '' if abs(k - k0) < 1e-6 else ' (clamped from %.2f)' % k0))
    def init(b):
        x, y, r = JT[b]
        return np.array([cx + k * x * H, cy + y * H, zr(r)])
    J = {}
    for b in ['hips', 'spine', 'chest', 'upperChest', 'neck', 'head']:
        if b not in JT:
            continue
        p = init(b); c = slab(V, p[2], (cx, cy))
        if c is not None:
            p[0], p[1] = c[0]
        J[b] = p
    for b in ['leftShoulder', 'rightShoulder', 'leftUpperArm', 'rightUpperArm']:
        if b not in JT:
            continue
        p = init(b); y = ymid(V, p[0], p[2])
        if y is not None:
            p[1] = y
        J[b] = p
    zc = (z0 + crG * H) if crG is not None else zr(crT if crT is not None else 0.47)
    for sd, sg in (('left', 1), ('right', -1)):
        p = init(sd + 'UpperLeg')
        c = slab(V, zc - 0.05 * H, None, side=sg, cx=cx)
        if c is not None:
            p[0] = c[0][0]
        y = ymid(V, p[0], p[2])
        if y is not None:
            p[1] = y
        J[sd + 'UpperLeg'] = p
    fe, fw = R['fe'], R['fw']
    for sd, sg in (('left', 1), ('right', -1)):
        S = J[sd + 'UpperArm']
        m = (sg * (V[:, 0] - cx) > 0) & (V[:, 2] > z0 + 0.3 * H)
        Vi = V[m]
        T = Vi[int(np.argmax(sg * (Vi[:, 0] - cx)))]
        E = S + fe * (T - S); Wr = S + fw * (T - S); E0 = E.copy(); W0 = Wr.copy()
        for it in range(3):
            E = refine_plane(V, E, unit(Wr - S), sg, cx)
            Wr = refine_plane(V, Wr, unit(T - E), sg, cx)
        cap = []
        if np.linalg.norm(E - E0) > 0.06:
            E = E0; cap.append('elbow')
        if np.linalg.norm(Wr - W0) > 0.06:
            Wr = W0; cap.append('wrist')
        J[sd + 'LowerArm'] = E; J[sd + 'Hand'] = Wr
        out('info arm %s: shoulder-to-tip %.3f m (template ratio %.2f) / elbow moved %.0f mm / wrist moved %.0f mm%s'
            % (sd, float(np.linalg.norm(T - S)), float(np.linalg.norm(T - S)) / H / R['LT'],
               float(np.linalg.norm(E - E0)) * 1000, float(np.linalg.norm(Wr - W0)) * 1000,
               (' / kept on line: ' + ','.join(cap)) if cap else ''))
    for sd, sg in (('left', 1), ('right', -1)):
        for b in (sd + 'LowerLeg', sd + 'Foot'):
            p = init(b); c = slab(V, p[2], None, side=sg, cx=cx)
            if c is not None:
                p[0], p[1] = c[0]
            J[b] = p
        tb = sd + 'Toes'
        if tb in JT:
            J[tb] = J[sd + 'Foot'] + (JT[tb] - JT[sd + 'Foot']) * np.array([k * H, H, H])
    # check 0
    ins = [np.array([cx, cy, zr(JT['spine'][2])])]
    for sg in (1, -1):
        c = slab(V, zc - 0.08 * H, None, side=sg, cx=cx)
        if c is not None:
            ins.append(np.array([c[0][0], c[0][1], zc - 0.08 * H]))
    c = slab(V, z0 + 0.93 * H, (cx, cy))
    if c is not None:
        ins.append(np.array([c[0][0], c[0][1], z0 + 0.93 * H]))
    if wind(TA, [ins[0]])[0] < 0:
        VN = -VN
        out('info face orientation is inverted (winding -1); offsets use flipped normals')
    outs = []
    for i in np.linspace(0, len(V) - 1, 160).astype(int):
        q = V[i] + VN[i] * 0.03
        nr = bvh.find_nearest(Vector(tuple(float(v) for v in q)))
        if nr[0] is not None and nr[3] >= 0.02:
            outs.append(q)
        if len(outs) >= 24:
            break
    wi = wind(TA, ins); wo = wind(TA, outs)
    oki = sum(1 for p, w in zip(ins, wi) if abs(w) >= 0.5 and parity(bvh, p)[0] >= 10)
    oko = sum(1 for p, w in zip(outs, wo) if abs(w) < 0.5 and parity(bvh, p)[0] <= 4)
    sc0 = len(ins) >= 3 and len(outs) >= 10 and oki == len(ins) and oko == len(outs)
    out('sc0 %s in %d/%d out %d/%d' % ('OK' if sc0 else 'NG', oki, len(ins), oko, len(outs)))
    # first check
    allj = [b for b in BONES if b in J]
    gate = [b for b in allj if not b.endswith('Toes')]
    WJ = wind(TA, [J[b] for b in allj]); wm = dict(zip(allj, WJ)); PJ = {}
    for b in allj:
        odd, enc, mm = parity(bvh, J[b]); PJ[b] = odd
        out('jt %s %.2f %d %.0f' % (b, wm[b], odd, mm))
    p1 = [b for b in gate if abs(wm[b]) < 0.5]
    out('p1 %s %s' % ('OK' if not p1 else 'NG', ','.join(p1) if p1 else '-'))
    # second check
    rs = []
    pd = [b for b in gate if abs(wm[b]) >= 0.5 and PJ[b] < 10]
    if pd:
        rs.append('parity=' + ','.join(pd))
    def L3(a, b, c):
        return float(np.linalg.norm(J[a] - J[b]) + np.linalg.norm(J[b] - J[c]))
    ra = L3('leftUpperArm', 'leftLowerArm', 'leftHand') / L3('rightUpperArm', 'rightLowerArm', 'rightHand')
    rl = L3('leftUpperLeg', 'leftLowerLeg', 'leftFoot') / L3('rightUpperLeg', 'rightLowerLeg', 'rightFoot')
    rsh = abs(J['leftUpperArm'][0] - cx) / max(abs(J['rightUpperArm'][0] - cx), 1e-6)
    hxo = abs(J['head'][0] - cx)
    out('info symmetry: arm L/R %.2f / leg L/R %.2f / shoulder L/R %.2f / head off center %.0f mm' % (ra, rl, rsh, hxo * 1000))
    if not 0.9 <= ra <= 1.1:
        rs.append('arm_LR=%.2f' % ra)
    if not 0.9 <= rl <= 1.1:
        rs.append('leg_LR=%.2f' % rl)
    if not 0.85 <= rsh <= 1.15:
        rs.append('shoulder_LR=%.2f' % rsh)
    if hxo > 0.03 * f:
        rs.append('head_off=%.0fmm' % (hxo * 1000))
    bad = []
    for a, b in pairs(J):
        if b.endswith('Toes'):
            continue
        ws2 = wind(TA, [J[a] + (J[b] - J[a]) * t for t in (0.25, 0.5, 0.75)])
        if min(abs(w) for w in ws2) < 0.5:
            bad.append(a + '-' + b)
    if bad:
        rs.append('bone_out=' + ','.join(bad))
    cen = []
    for n, p, d in cen_targets(J):
        a = central(bvh, p, d)
        out('cen %s %.2f' % (n, a))
        if a > 0.6:
            cen.append('%s:%.2f' % (n, a))
    if cen:
        rs.append('off_center=' + ','.join(cen))
    out('p2 %s %s' % ('OK' if not rs else 'NG', ';'.join(rs) if rs else '-'))
    st = 'UNSURE' if not sc0 else ('NG1' if p1 else ('NG2' if rs else 'PASS2'))
    out('status ' + st)
    with open(os.path.join(outd, tag + '_joints.json'), 'w', encoding='utf-8') as fp:
        json.dump({b: [float(x) for x in J[b]] for b in J}, fp)
    shoot = scene_setup([ob], J, H)
    render_row(shoot, J, outd, z0, H, cx, cy)
    if st == 'PASS2':
        render_check(shoot, J, outd, H)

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