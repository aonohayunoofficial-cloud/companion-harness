# TASK-17 髪 H11c（ボブの形）。h9・h10・h11・h11b・h11c の差し替えをまとめた1本。
# 意図: _log にしかなかったコードを、これだけで同じ髪を作れる形で残す。
# 使い方: blender.exe -b --factory-startup --python-exit-code 1 --python task17_hair_h11c.py -- <src.glb> <出力フォルダー> none none <比べる絵のフォルダー> none
# 比べる絵（h11b_head_*.png）がなければ、その段を飛ばして続ける。
import bpy, bmesh, sys, os, json, math, time
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

T0 = time.time()
argv = sys.argv[sys.argv.index('--') + 1:]
SRC, OUT = argv[0], argv[1]
os.makedirs(OUT, exist_ok=True)
MET = {}

def log(*a):
    print('H11C', *a, flush=True)

for o in list(bpy.data.objects):
    bpy.data.objects.remove(o, do_unlink=True)
bpy.ops.import_scene.gltf(filepath=SRC)
sc = bpy.context.scene
arms = [o for o in sc.objects if o.type == 'ARMATURE']
if not arms:
    log('stop: no_armature'); sys.exit(2)
arm = arms[0]

def bpos(n):
    b = arm.data.bones.get(n)
    if b is None:
        log('stop: bone_missing', n); sys.exit(2)
    return arm.matrix_world @ b.head_local

hb = bpos('J_Bip_C_Head'); eL = bpos('J_Adj_L_FaceEye'); eR = bpos('J_Adj_R_FaceEye')
em = (eL + eR) / 2
F = em - hb; F.z = 0; F.normalize()
LF = Vector((0, 0, 1)).cross(F); LF.normalize()
MET['eyeL_on_left'] = round((eL - eR).dot(LF), 4)
if MET['eyeL_on_left'] <= 0:
    log('stop: left_check_failed'); sys.exit(2)

meshes = [o for o in sc.objects if o.type == 'MESH']
ORIG = [o for o in meshes if o.name.lower().startswith('hair')]
ICO = [o for o in meshes if o.name.lower().startswith('icosphere')]
BODY = [o for o in meshes if o not in ORIG and o not in ICO]
for o in ICO:
    o.hide_render = True; o.hide_viewport = True
log('MESHES', json.dumps({'body': [o.name for o in BODY], 'orig_hair': [o.name for o in ORIG]}))

def world_mesh(o):
    dg = bpy.context.evaluated_depsgraph_get()
    oe = o.evaluated_get(dg)
    me = oe.to_mesh()
    n = len(me.vertices)
    co = np.empty(n * 3, np.float32)
    me.vertices.foreach_get('co', co)
    co = co.reshape(-1, 3).astype(np.float64)
    M = np.array(o.matrix_world)
    co = co @ M[:3, :3].T + M[:3, 3]
    po = [tuple(p.vertices) for p in me.polygons]
    oe.to_mesh_clear()
    return co, po

def join(objs):
    cs = []; ps = []; off = 0
    for o in objs:
        c_, p_ = world_mesh(o)
        cs.append(c_); ps += [tuple(i + off for i in p) for p in p_]; off += len(c_)
    return np.concatenate(cs), ps

BCO, BPO = join(BODY)
BVB = BVHTree.FromPolygons([tuple(v) for v in BCO], BPO)

E = np.array(em); Fv = np.array(F); Lv = np.array(LF); Uv = np.array([0.0, 0.0, 1.0])
def to_local(P):
    d = P - E
    return np.stack([d @ Fv, d @ Lv, d @ Uv], 1)
def to_world(q):
    q = np.asarray(q)
    return E + q[..., 0:1] * Fv + q[..., 1:2] * Lv + q[..., 2:3] * Uv

Q = to_local(BCO)
zh = float((np.array(hb) - E) @ Uv)
HQ = Q[Q[:, 2] > zh - 0.04]
top = float(np.percentile(HQ[:, 2], 99.7))
back = float(np.percentile(HQ[:, 0], 0.5))
fore = float(np.percentile(HQ[HQ[:, 2] > 0.02][:, 0], 99))
up2 = HQ[HQ[:, 2] > 0.035]
latL = float(np.percentile(up2[:, 1], 99.5)); latR = float(np.percentile(up2[:, 1], 0.5))
fr = HQ[(np.abs(HQ[:, 1]) < 0.012) & (HQ[:, 0] > -0.03) & (HQ[:, 2] < 0)]
chin = float(np.percentile(fr[:, 2], 1)) if len(fr) > 20 else -0.8 * top
cf = (back + fore) / 2; b = (fore - back) / 2
cl = (latL + latR) / 2; a = (latL - latR) / 2
zc = 0.01; c = top - zc; Hh = top - chin
MET['head'] = {k: round(v, 4) for k, v in dict(top=top, chin=chin, Hh=Hh, a=a, b=b, c=c, cf=cf, cl=cl).items()}
log('HEAD', json.dumps(MET['head']))
if not (0.12 < Hh < 0.5 and 0.04 < a < 0.2 and 0.04 < b < 0.2):
    log('stop: head_fit_out_of_range'); sys.exit(2)

PI = math.pi
def sm(x):
    x = min(max(x, 0.0), 1.0)
    return x * x * (3 - 2 * x)
def rh(th):
    return 1.0 / math.sqrt((math.cos(th) / b) ** 2 + (math.sin(th) / a) ** 2)
def deq(th):
    return Hh * (0.075 + 0.045 * max(0.0, -math.cos(th)))
def dtop():
    return Hh * 0.04
def capd(th, al):
    return dtop() + (deq(th) - dtop()) * max(math.cos(al), 0.0) ** 1.5
def thdeg(th):
    return abs(math.degrees(math.atan2(math.sin(th), math.cos(th))))
def zend(th):
    f = sm((150.0 - thdeg(th)) / 90.0)
    return chin + Hh * (0.04 - 0.10 * f)
def arcpt(th, al, d):
    r = rh(th); ca, sa = math.cos(al), math.sin(al)
    n = np.array([ca * math.cos(th), ca * math.sin(th), sa]); n /= np.linalg.norm(n)
    p = np.array([cf + r * ca * math.cos(th), cl + r * ca * math.sin(th), zc + c * sa])
    return p + d * n, n
def s1_of(th, ls=1.0):
    Req = rh(th) + ls * deq(th)
    L1 = 0.25 * PI * (Req + c + ls * dtop())
    L2 = max(zc - zend(th), 0.01)
    return L1 / (L1 + L2), Req
def surf(th, s, ls=1.0, curl=0.04, zoff=0.0):
    s1, Req = s1_of(th, ls)
    if s <= s1:
        al = 0.5 * PI * (1 - s / s1)
        return arcpt(th, al, ls * capd(th, al))
    u = (s - s1) / (1 - s1)
    ze = zend(th) + zoff
    R = Req + Hh * 0.015 * math.sin(PI * min(u / 0.8, 1.0)) * max(0.0, -math.cos(th)) - Hh * curl * sm((u - 0.65) / 0.35)
    n = np.array([math.cos(th), math.sin(th), 0.0])
    p = np.array([cf + R * math.cos(th), cl + R * math.sin(th), zc + (ze - zc) * u])
    return p, n

def clumps(th0d, th1d, wmin, wmax, seed):
    rng = np.random.default_rng(seed)
    ed = [th0d]
    while ed[-1] < th1d:
        ed.append(ed[-1] + rng.uniform(wmin, wmax))
    ed = np.array(ed)
    ed = th0d + (ed - th0d) * (th1d - th0d) / (ed[-1] - th0d)
    amp = rng.uniform(0.6, 1.0, len(ed) - 1)
    return ed, amp
def clump_at(thd, ed, amp):
    k = int(np.clip(np.searchsorted(ed, thd) - 1, 0, len(amp) - 1))
    u = (thd - ed[k]) / max(ed[k + 1] - ed[k], 1e-6)
    return k, min(max(u, 0.0), 1.0), amp[k]
def tipdrop(u, amp):
    return amp * max(1 - (2 * u - 1) ** 2, 0.0) ** 0.6
def groove(u):
    return math.exp(-(u / 0.13) ** 2) + math.exp(-((1 - u) / 0.13) ** 2)

def grid_faces(nr, nc, base=0, wrap=False):
    out = []
    cc = nc if wrap else nc - 1
    for r in range(nr - 1):
        for j in range(cc):
            j2 = (j + 1) % nc
            out.append((base + r * nc + j, base + (r + 1) * nc + j, base + (r + 1) * nc + j2, base + r * nc + j2))
    return out

def shell():
    NC, NR = 240, 44
    ed, amp = clumps(-180.0, 180.0, 10.0, 16.0, 7)
    V = []
    for r in range(NR):
        t = r / (NR - 1)
        for j in range(NC):
            thd = -180.0 + 360.0 * j / NC; th = math.radians(thd)
            s1f, _ = s1_of(th)
            sf = s1f * (1 - 52.0 / 90.0)
            k = sm((abs(thd) - 48.0) / 14.0)
            send = sf + (1.0 - sf) * k
            s = send * (0.02 + 0.98 * t)
            kk, u, am = clump_at(thd, ed, amp)
            zoff = -Hh * 0.07 * tipdrop(u, am) * k
            p, n = surf(th, s, 1.0, 0.04, zoff)
            g = Hh * (0.013 * groove(u) - 0.004 * (1 - groove(u))) * k * sm((s - 0.45) / 0.25)
            V.append(p - n * g)
    V.append(arcpt(0.0, 0.5 * PI, dtop())[0])
    pole = len(V) - 1
    Fc = grid_faces(NR, NC, 0, True) + [(pole, j, (j + 1) % NC) for j in range(NC)]
    return V, Fc

def inner():
    NC, NR = 150, 26
    ed, amp = clumps(70.0, 290.0, 9.0, 14.0, 11)
    V = []
    for r in range(NR):
        t = r / (NR - 1)
        for j in range(NC):
            thd = 70.0 + 220.0 * j / (NC - 1); th = math.radians(thd)
            s1f, _ = s1_of(th, 0.88); s0 = s1f * 0.7
            s = s0 + (1 - s0) * t
            kk, u, am = clump_at(thd, ed, amp)
            p, n = surf(th, s, 0.88, 0.03, -Hh * 0.02 - Hh * 0.035 * tipdrop(u, am))
            V.append(p)
    return V, grid_faces(NR, NC, 0, False)

def bangs():
    NC, NR = 100, 32
    ed = np.array([-56, -46, -37, -27, -19, -12, -4, 2, 10, 19, 28, 38, 47, 56], float)
    amp = np.array([1.0, 0.8, 0.9, 1.0, 0.7, 1.0, 0.5, 1.1, 0.9, 1.0, 0.8, 0.9, 1.0])
    al_root = math.radians(70)
    V = []
    for r in range(NR):
        t = r / (NR - 1)
        for j in range(NC):
            thd = -56.0 + 112.0 * j / (NC - 1); th = math.radians(thd)
            kk, u, am = clump_at(thd, ed, amp)
            side = sm((abs(thd) - 30.0) / 22.0)
            ztip = Hh * (0.10 - 0.24 * side) - Hh * 0.05 * tipdrop(u, am)
            sa = max(min((ztip - zc) / c, 0.98), -0.9)
            atip = math.asin(sa)
            al = al_root + (atip - al_root) * t
            droot = capd(th, al_root) + 0.004 * Hh
            dtip = Hh * (0.028 + 0.06 * side)
            d = droot + (dtip - droot) * sm(t / 0.6)
            d *= 1 - 0.3 * sm((t - 0.8) / 0.2)
            d -= Hh * (0.006 * groove(u) - 0.003) * sm((t - 0.3) / 0.3)
            V.append(arcpt(th, al, d)[0])
    return V, grid_faces(NR, NC, 0, False)

def ellipsoid(C, ax, rad, nu=10, nv=8):
    V = []
    for i in range(1, nv):
        ph = -PI / 2 + PI * i / nv
        for j in range(nu):
            lam = 2 * PI * j / nu
            q = rad[0] * math.cos(ph) * math.cos(lam) * ax[0] + rad[1] * math.cos(ph) * math.sin(lam) * ax[1] + rad[2] * math.sin(ph) * ax[2]
            V.append(C + q)
    V.append(C - rad[2] * ax[2]); V.append(C + rad[2] * ax[2])
    nr = nv - 1
    Fc = grid_faces(nr, nu, 0, True)
    bot = len(V) - 2; tp = len(V) - 1
    Fc += [(bot, (j + 1) % nu, j) for j in range(nu)]
    Fc += [(tp, (nr - 1) * nu + j, (nr - 1) * nu + (j + 1) % nu) for j in range(nu)]
    return V, Fc

def braid():
    def P(t):
        th = math.radians(-22.0 - 78.0 * t); al = math.radians(64.0 - 50.0 * t)
        return arcpt(th, al, capd(th, al) + 0.006 * Hh)
    ts_ = np.linspace(0, 1, 201)
    pts = np.array([P(t)[0] for t in ts_])
    seg = np.linalg.norm(np.diff(pts, axis=0), axis=1)
    cum = np.concatenate([[0.0], np.cumsum(seg)]); Lt = float(cum[-1])
    N_ = max(int(Lt / (0.055 * Hh)) + 1, 4)
    V = []; Fc = []
    for i in range(N_):
        t = float(np.interp(i * Lt / (N_ - 1), cum, ts_))
        p, n = P(t)
        p2 = P(min(t + 0.01, 1.0))[0]; p1 = P(max(t - 0.01, 0.0))[0]
        tg = p2 - p1; tg = tg / np.linalg.norm(tg)
        nn = n - tg * float(n @ tg); nn = nn / np.linalg.norm(nn)
        bn = np.cross(tg, nn)
        sd = 1.0 if i % 2 == 0 else -1.0
        k_ = 1.0 - 0.3 * (i / (N_ - 1))
        ang = 0.55 * sd
        tg2 = tg * math.cos(ang) + bn * math.sin(ang); bn2 = np.cross(tg2, nn)
        Cc = p + bn * sd * 0.016 * Hh * k_
        lv, lf = ellipsoid(Cc, [bn2, nn, tg2], [0.030 * Hh * k_, 0.016 * Hh * k_, 0.052 * Hh * k_], 12, 8)
        base = len(V); V += lv; Fc += [tuple(x + base for x in f) for f in lf]
    MET['braid_lobes'] = N_
    return V, Fc

def srgb2lin(v):
    return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
HC = tuple(srgb2lin(v) for v in (0.83, 0.81, 0.87))

DOTS = []

def setlight(v):
    """意図: 影を背景光に左右させず、面の向きと光の向きだけで決める。"""
    v = np.asarray(v, float); v = v / np.linalg.norm(v)
    for n in DOTS:
        n.inputs[1].default_value = (float(v[0]), float(v[1]), float(v[2]))

def toon(name, col):
    """意図: 影の形は滑らかな頭の形で決め、境目だけを毛流れに沿って揺らす。"""
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear(); lk = nt.links.new
    def attr(n):
        x = nt.nodes.new('ShaderNodeAttribute'); x.attribute_name = n
        return x
    def vmath(op):
        x = nt.nodes.new('ShaderNodeVectorMath'); x.operation = op
        return x
    def fmath(op):
        x = nt.nodes.new('ShaderNodeMath'); x.operation = op
        return x
    o = nt.nodes.new('ShaderNodeOutputMaterial'); emi = nt.nodes.new('ShaderNodeEmission')
    geo = nt.nodes.new('ShaderNodeNewGeometry'); cr = nt.nodes.new('ShaderNodeValToRGB')
    sc_ = vmath('MULTIPLY'); sc_.inputs[1].default_value = (0.2, 0.2, 0.2)
    lk(geo.outputs['Normal'], sc_.inputs[0])
    mix = vmath('ADD'); lk(sc_.outputs[0], mix.inputs[0]); lk(attr('bn').outputs['Vector'], mix.inputs[1])
    nrm = vmath('NORMALIZE'); lk(mix.outputs[0], nrm.inputs[0])
    dt = vmath('DOT_PRODUCT'); lk(nrm.outputs[0], dt.inputs[0])
    noi = nt.nodes.new('ShaderNodeTexNoise')
    noi.inputs['Scale'].default_value = 1.0; noi.inputs['Detail'].default_value = 1.0
    lk(attr('fl').outputs['Vector'], noi.inputs['Vector'])
    wob = fmath('MULTIPLY_ADD'); wob.inputs[1].default_value = 0.2; wob.inputs[2].default_value = -0.10
    lk(noi.outputs[0], wob.inputs[0])
    a1 = fmath('ADD'); lk(dt.outputs['Value'], a1.inputs[0]); lk(attr('sh').outputs['Fac'], a1.inputs[1])
    a2 = fmath('ADD'); lk(a1.outputs[0], a2.inputs[0]); lk(wob.outputs[0], a2.inputs[1])
    lk(a2.outputs[0], cr.inputs['Fac']); lk(cr.outputs['Color'], emi.inputs['Color'])
    lk(emi.outputs[0], o.inputs['Surface'])
    r = cr.color_ramp; r.interpolation = 'LINEAR'
    r.elements[0].position = 0.16; r.elements[0].color = (col[0] * 0.76, col[1] * 0.73, col[2] * 0.86, 1)
    r.elements[1].position = 0.19; r.elements[1].color = (col[0], col[1], col[2], 1)
    DOTS.append(dt)
    return m

def line_mat(col):
    m = bpy.data.materials.new('h9_line'); m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear()
    o = nt.nodes.new('ShaderNodeOutputMaterial'); e = nt.nodes.new('ShaderNodeEmission')
    e.inputs['Color'].default_value = (col[0], col[1], col[2], 1)
    nt.links.new(e.outputs[0], o.inputs['Surface'])
    m.use_backface_culling = True
    return m

M_OUT = toon('h9_outer', HC)
M_IN = toon('h9_inner', tuple(x * 0.8 for x in HC))
M_BR = toon('h9_braid', tuple(x * 0.93 for x in HC))
M_LINE = line_mat((0.16, 0.14, 0.20))

GAP = 0.004
PUSH = {'n': 0}
MISS = []
P11 = {'side': -0.03, 'back': 0.05, 'wide': 0.0}
TGT = {'side': -0.05, 'back': -0.02}
CC = np.array([cf, cl, zc])

# 意図: 束・裾・内側層を同じ表から作り、毛流れを1つにそろえる。
# 列: 種類, 中心の角度, 幅(度), 毛先の流れ(度), 毛先(Hh), 割れ始め(毛先から Hh), 浮き(Hh), ふくらみ(Hh)
# 毛先は、横と後ろでは基準より短くする量、前髪では目の高さからの位置。
SIDE = [
    ('big', 56.0, 32, -2, 0.000, 0.78, 0.002, 0.007),
    ('big', 84.0, 34, -4, 0.008, 0.36, 0.012, 0.007),
    ('big', 116.0, 44, -5, 0.000, 0.43, 0.002, 0.008),
    ('big', 151.0, 38, -4, 0.012, 0.33, 0.012, 0.007),
    ('big', 182.0, 44, 2, 0.003, 0.41, 0.002, 0.008),
    ('big', 218.0, 42, 4, 0.010, 0.35, 0.012, 0.008),
    ('big', 250.0, 34, 5, 0.000, 0.44, 0.002, 0.007),
    ('big', 277.0, 36, 4, 0.007, 0.37, 0.012, 0.007),
    ('big', 304.0, 32, 2, 0.000, 0.78, 0.002, 0.007),
]
FRONT = [
    ('big', -43.0, 27, -5, -0.110, 0.60, 0.010, 0.008),
    ('big', -25.0, 19, -4, 0.062, 0.50, 0.003, 0.009),
    ('big', -10.0, 16, 3, 0.080, 0.55, 0.009, 0.008),
    ('big', 4.0, 19, -3, 0.066, 0.46, 0.002, 0.009),
    ('big', 21.0, 21, 5, 0.074, 0.53, 0.008, 0.008),
    ('big', 42.0, 28, 5, -0.130, 0.58, 0.010, 0.008),
    ('mid', -33.0, 15, -3, 0.070, 0.40, -0.012, 0.007),
    ('mid', -17.0, 14, 0, 0.105, 0.36, -0.012, 0.007),
    ('mid', -3.0, 13, 0, 0.108, 0.38, -0.012, 0.007),
    ('mid', 12.0, 14, 2, 0.102, 0.36, -0.012, 0.007),
    ('mid', 31.0, 16, 3, 0.065, 0.40, -0.012, 0.007),
]

def de11(th):
    """意図: 前は額に沿わせ、横と後ろはふくらみを持たせる。"""
    fr = 1 - sm((thdeg(th) - 22.0) / 36.0)
    side = deq(th) + P11['wide'] * math.sin(th) ** 2
    return side + (0.038 * Hh - side) * fr

def cd11(th, al):
    """意図: 頭頂から耳の高さまで、厚みを滑らかにつなぐ。"""
    return dtop() + (de11(th) - dtop()) * max(math.cos(al), 0.0) ** 1.5

def len1(th):
    """意図: 頭頂から目の高さまでの長さを、全部の部品で共通にする。"""
    Req = rh(th) + de11(th)
    return 0.25 * PI * (Req + c + dtop()), Req

def base11(th, l, off):
    """意図: 髪の外形をこの1つの式だけで決める。"""
    L1, Req = len1(th)
    if l <= L1:
        al = 0.5 * PI * (1 - max(l, 0.0) / L1)
        return arcpt(th, al, cd11(th, al) + off)[0]
    R = Req + off
    return np.array([cf + R * math.cos(th), cl + R * math.sin(th), zc - (l - L1)])

def l_of_z(th, z):
    """意図: 高さで決めた毛先を、頭頂からの長さに直す。"""
    L1, _ = len1(th)
    if z <= zc:
        return L1 + zc - z
    return L1 * (1 - math.asin(min((z - zc) / (c + dtop()), 0.98)) / (0.5 * PI))

def tipz(thd):
    """意図: 顔の横が一番長く、後ろが短い前下がりにする。"""
    ad = abs((thd + 180.0) % 360.0 - 180.0)
    f = sm((165.0 - ad) / 85.0)
    return chin + Hh * (P11['back'] + (P11['side'] - P11['back']) * f - 0.03 * sm((82.0 - ad) / 24.0))

def curl11(dist):
    """意図: 内巻きを共通にして、束と下地が突き抜けないようにする。"""
    return Hh * 0.065 * sm(1 - dist / (0.30 * Hh))

HR = {}

def headr(d):
    """意図: 頭の外側を滑らかな1つの形にして、全部の層を同じ量だけ押し出す(表面の波打ちの対策)。"""
    if 'g' not in HR:
        g = np.zeros((56, 180)); c0 = Vector(to_world(CC))
        for i in range(56):
            el = math.radians(-20.0 + 2.0 * i)
            for j in range(180):
                az = math.radians(2.0 * j)
                v = np.array([math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el)])
                o0 = Vector(to_world(CC + v * 0.3))
                hit = BVB.ray_cast(o0, (c0 - o0).normalized(), 0.3)
                if hit[0] is not None:
                    g[i, j] = 0.3 - hit[3]
        def win(a, k, f):
            for ax in (0, 1):
                pad = [(k, k), (0, 0)] if ax == 0 else [(0, 0), (k, k)]
                p = np.pad(a, pad, mode='edge' if ax == 0 else 'wrap')
                a = f(np.stack([np.take(p, range(s, s + a.shape[ax]), axis=ax) for s in range(2 * k + 1)]), axis=0)
            return a
        HR['g'] = win(win(win(g, 4, np.max), 2, np.mean), 2, np.mean)
    g = HR['g']
    e = min(max((math.degrees(math.asin(max(-1.0, min(1.0, float(d[2]))))) + 20.0) / 2.0, 0.0), 54.999)
    a = (math.degrees(math.atan2(d[1], d[0])) % 360.0) / 2.0
    i = int(e); j = int(a); fe = e - i; fa = a - j; j0 = j % 180; j1 = (j + 1) % 180
    return float((g[i, j0] * (1 - fa) + g[i, j1] * fa) * (1 - fe) + (g[i + 1, j0] * (1 - fa) + g[i + 1, j1] * fa) * fe)

def gap11(off):
    """意図: 頭から押し出すときも、重なりの順番を保つ。"""
    return GAP + 0.5 * max(off + 0.022 * Hh, 0.0)

def flow11(thd, l):
    """意図: 頭頂の面と束で同じ座標を使い、毛流れをつなげる。後ろの中央に継ぎ目を作らない。"""
    th = math.radians(thd)
    return (14.3 * math.cos(th), 14.3 * math.sin(th), 1.3 * l / Hh)

def cap11():
    """意図: 頭頂は1枚の面にし、下側だけ沈めて束が自然に現れるようにする。"""
    NC, NR = 240, 48
    cols = []
    for j in range(NC):
        thd = -180.0 + 360.0 * j / NC; th = math.radians(thd)
        k = sm((abs(thd) - 44.0) / 10.0)
        lt = l_of_z(th, tipz(thd)); lf = l_of_z(th, 0.25 * Hh)
        le = lf + (lt - 0.012 * Hh - lf) * k
        cols.append((thd, th, k, lt, le, le - (0.15 + 0.22 * k) * Hh))
    V = []; G = []; S = []; W = []; FL = []
    for r in range(NR):
        t = r / (NR - 1)
        for thd, th, k, lt, le, lr in cols:
            l = le * (0.02 + 0.98 * t)
            q = sm((l - lr) / (0.2 * Hh))
            off = -Hh * (0.022 + 0.008 * k) * q
            V.append(base11(th, l, off - k * curl11(lt - l)))
            G.append(gap11(off)); S.append(-0.14 * q)
            W.append(max(1 - sm((l - lr) / (0.1 * Hh)), 0.6 * k * sm((l - le + 0.12 * Hh) / (0.1 * Hh)))); FL.append(flow11(thd, l))
    V.append(arcpt(0.0, 0.5 * PI, dtop())[0]); G.append(gap11(0.0)); S.append(0.0); W.append(1.0)
    FL.append((0.0, 0.0, 0.0))
    pole = len(V) - 1
    Fc = grid_faces(NR, NC, 0, True) + [(pole, j, (j + 1) % NC) for j in range(NC)]
    return V, Fc, G, S, W, FL

def inner11():
    """意図: 横と後ろだけの奥の層。束の隙間から首ではなく髪が見えるようにする。"""
    NC, NR = 170, 26
    ed = [66.0] + sorted(x[1] for x in SIDE if x[0] != 'small' and 70.0 < x[1] < 290.0) + [294.0]
    ed = np.array(ed)
    amp = np.array([0.6 + 0.4 * ((i * 7) % 5) / 4.0 for i in range(len(ed) - 1)])
    V = []; G = []; S = []; W = []; FL = []
    for r in range(NR):
        t = r / (NR - 1)
        for j in range(NC):
            thd = 66.0 + 228.0 * j / (NC - 1); th = math.radians(thd)
            lt = l_of_z(th, tipz(thd)); l0 = len1(th)[0] * 0.75
            _, u, am = clump_at(thd, ed, amp)
            l = l0 + (lt - 0.055 * Hh + 0.025 * Hh * tipdrop(u, am) - l0) * t
            off = -0.055 * Hh
            V.append(base11(th, l, off - curl11(lt - l)))
            G.append(gap11(off)); S.append(-0.60); W.append(0.6 * sm((t - 0.5) / 0.3))
            FL.append(flow11(thd, l))
    return V, grid_faces(NR, NC, 0, False), G, S, W, FL

def clump11(rows, front):
    """意図: 毛先は幅を残し、頂点を片側へ寄せた丸みにして、切りそろえた裾に見せる。"""
    NR, MC = 30, 11
    V = []; Fc = []; G = []; S = []; W = []; FL = []
    for kind, cen, wd, lean, tip, up, lift, bul in rows:
        b0 = len(V)
        zt = tip * Hh if front else tipz(cen + lean) + tip * Hh
        tw = 0.20 if front else 0.80
        rnd = Hh * (0.015 if front else 0.028)
        ax = 0.5 if lean > 0 else (-0.5 if lean < 0 else 0.0)
        for r in range(NR):
            t = r / (NR - 1)
            e = sm(t / 0.45)
            wf = 1 - (1 - tw) * max((t - 0.4) / 0.6, 0.0) ** 2
            mid = cen + lean * t ** 1.6
            for m in range(MC):
                x = -1 + 2 * m / (MC - 1)
                thd = mid + 0.57 * wd * wf * x; th = math.radians(thd)
                arch = 1 - abs(x) ** 2.4
                cut = rnd * (abs(x - ax) / (1 + abs(ax))) ** 2 * sm((t - 0.55) / 0.45)
                l = l_of_z(th, zt) - (1 - t) * up * Hh - cut
                off = Hh * (-0.012 * (1 - e) + e * (lift + bul * arch * (0.4 + 0.6 * wf) - 0.003 * (1 - arch)))
                if front:
                    cu = 0.02 * Hh * sm(1 - (1 - t) * up / 0.15)
                else:
                    cu = curl11(l_of_z(th, tipz(thd)) - l)
                V.append(base11(th, l, off - cu))
                G.append(gap11(off))
                S.append(e * ((-0.25 if kind == 'mid' else 0.0) - 0.05 * (1 - arch) - 0.06 * t * t))
                W.append(sm((t - 0.25) / 0.35) * (0.7 if kind != 'big' else 1.0))
                FL.append(flow11(cen + 0.57 * wd * x, l))
        Fc += grid_faces(NR, MC, b0)
    return V, Fc, G, S, W, FL

def braid11():
    """意図: 粒を並べず、3本の束が交差する本物の三つ編みの軌道で作る。"""
    NT, NA = 170, 10
    def P(t):
        th = math.radians(-22.0 - 78.0 * t); al = math.radians(64.0 - 50.0 * t)
        return arcpt(th, al, cd11(th, al))
    pts = np.array([P(t)[0] for t in np.linspace(0, 1, 201)])
    turns = float(np.linalg.norm(np.diff(pts, axis=0), axis=1).sum()) / (0.20 * Hh)
    V = []; Fc = []; G = []; S = []; W = []
    for j in range(3):
        C = []; NN = []; H = []; K = []
        for i in range(NT):
            t = i / (NT - 1)
            p, n = P(t)
            tg = P(min(t + 0.01, 1.0))[0] - P(max(t - 0.01, 0.0))[0]; tg = tg / np.linalg.norm(tg)
            nn = n - tg * float(n @ tg); nn = nn / np.linalg.norm(nn)
            bn = np.cross(tg, nn)
            ph = 2 * PI * (turns * t + j / 3.0)
            en = sm(t / 0.08) * sm((1 - t) / 0.12); kk = 1 - 0.25 * t
            h = Hh * (0.014 * en - 0.035 * (1 - en) + 0.012 * kk * math.sin(2 * ph))
            C.append(p + bn * 0.030 * Hh * kk * math.sin(ph) + nn * h)
            NN.append(nn); H.append(h); K.append(kk)
        b0 = len(V)
        for i in range(NT):
            tg = C[min(i + 1, NT - 1)] - C[max(i - 1, 0)]; tg = tg / np.linalg.norm(tg)
            b2 = np.cross(tg, NN[i]); b2 = b2 / np.linalg.norm(b2); n2 = np.cross(b2, tg)
            for m in range(NA):
                a_ = 2 * PI * m / NA
                dn = 0.015 * Hh * K[i] * math.sin(a_)
                V.append(C[i] + b2 * 0.022 * Hh * K[i] * math.cos(a_) + n2 * dn)
                G.append(gap11(H[i] + dn)); S.append(-0.05); W.append(0.7)
        Fc += grid_faces(NT, NA, b0, True)
    MET['braid_turns'] = round(turns, 2)
    return V, Fc, G, S, W

def finalize11(name, data, mat, solid=True, recalc=False):
    """意図: 頭の一番外側を外から測り、その上に必ず髪を置く(skin_top の対策)。"""
    V, Fc, G, S, WL = data[:5]
    FL = data[5] if len(data) > 5 else None
    A = np.array(V, float); c0 = Vector(to_world(CC))
    for i in range(len(A)):
        w_ = sm(A[i][2] / 0.04)
        if w_ <= 0:
            continue
        d = A[i] - CC; r = float(np.linalg.norm(d))
        if r < 1e-6:
            continue
        need = headr(d / r) + G[i] - r
        if need > 0:
            A[i] = CC + d / r * (r + need * w_); PUSH['n'] += 1
    W = to_world(A)
    for i in range(len(W)):
        v = Vector(W[i])
        loc, nor, idx, dist = BVB.find_nearest(v, 0.03)
        if loc is None:
            continue
        if dist < GAP or (v - loc).dot(nor) < 0:
            W[i] = np.array(loc + nor * GAP); PUSH['n'] += 1
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(float(x) for x in q) for q in W], [], Fc)
    me.update()
    if recalc:
        bm = bmesh.new(); bm.from_mesh(me)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(me); bm.free()
    for p in me.polygons:
        p.use_smooth = True
    at = me.attributes.new('sh', 'FLOAT', 'POINT')
    at.data.foreach_set('value', np.array(S, np.float32))
    # 意図: 束の凹凸を含まない頭の形の向きを持たせる。編み込みは 0 にして自分の丸みで影を付ける。
    bn = np.zeros((len(A), 3)); fl = np.zeros((len(A), 3))
    if FL is not None:
        d_ = A - CC
        d_[:, 2] = np.maximum(d_[:, 2], 0.0) * 0.7
        d_ /= np.maximum(np.linalg.norm(d_, axis=1, keepdims=True), 1e-9)
        bn = 0.8 * (d_[:, 0:1] * Fv + d_[:, 1:2] * Lv + d_[:, 2:3] * Uv)
        fl = np.array(FL, float)
    for nm_, ar_ in (('bn', bn), ('fl', fl)):
        a_ = me.attributes.new(nm_, 'FLOAT_VECTOR', 'POINT')
        a_.data.foreach_set('vector', np.asarray(ar_, np.float32).ravel())
    o = bpy.data.objects.new(name, me); sc.collection.objects.link(o)
    me.materials.append(mat); me.materials.append(M_LINE)
    vg = o.vertex_groups.new(name='ln')
    for i, x in enumerate(WL):
        vg.add([i], float(x), 'REPLACE')
    m = o.modifiers.new('sub', 'SUBSURF'); m.levels = 1; m.render_levels = 1
    if solid:
        m = o.modifiers.new('solid', 'SOLIDIFY'); m.thickness = 0.0015; m.offset = -1.0
    m = o.modifiers.new('hull', 'SOLIDIFY'); m.thickness = 0.0009; m.offset = 1.0
    m.use_flip_normals = True; m.material_offset = 1; m.use_rim = False
    m.vertex_group = 'ln'; m.thickness_vertex_group = 0.0
    return o

def build():
    """意図: 部品の順番を1か所にまとめ、寸法合わせで何度でも作り直せるようにする。"""
    return [
        finalize11('h11_cap', cap11(), M_OUT),
        finalize11('h11_inner', inner11(), M_IN),
        finalize11('h11_side', clump11(SIDE, False), M_OUT),
        finalize11('h11_bangs', clump11(FRONT, True), M_OUT),
        finalize11('h11_braid', braid11(), M_BR, solid=False, recalc=True),
    ]

def drop(objs):
    """意図: 作り直す前の髪を残さない。"""
    for o in objs:
        me = o.data
        bpy.data.objects.remove(o, do_unlink=True)
        bpy.data.meshes.remove(me)

def calibrate():
    """意図: 目標値は手で当てず、測って作り直して合わせる。"""
    lim = lambda x, k: max(-k, min(k, x))
    objs = []; hist = []
    for it in range(5):
        drop(objs); PUSH['n'] = 0; MISS.clear()
        objs = build()
        m = metrics(objs)
        hist.append({'p': {k: round(v, 4) for k, v in P11.items()}, 'side': m['side_bottom_vs_chin'],
                     'back': m['back_bottom_vs_chin'], 'width': m['width_over_hairH'], 'skin_top': m['skin_top']})
        log('CAL', it, json.dumps(hist[-1]))
        if m['side_bottom_vs_chin'] is None or m['back_bottom_vs_chin'] is None:
            log('stop: tip_region_empty'); sys.exit(2)
        es = TGT['side'] - m['side_bottom_vs_chin']; eb = TGT['back'] - m['back_bottom_vs_chin']
        ew = 0.95 - m['width_over_hairH']
        if max(abs(es), abs(eb), abs(ew)) <= 0.004 or it == 4:
            break
        P11['side'] += lim(es, 0.06); P11['back'] += lim(eb, 0.06)
        P11['wide'] += lim(ew * m['hairH_over_Hh'] * Hh / 2, 0.006)
    MET['cal'] = hist
    MET['miss'] = sorted(MISS)[:60]
    return objs, m

def metrics(objs):
    co, po = join(objs)
    bv = BVHTree.FromPolygons([tuple(v) for v in co], po)
    C = np.array([cf, cl, zc])
    pts = HQ[(HQ[:, 2] > chin + 0.45 * Hh)]
    if len(pts) > 4000:
        pts = pts[np.random.default_rng(0).choice(len(pts), 4000, replace=False)]
    reg = {'top': [0, 0], 'side': [0, 0], 'back': [0, 0]}
    for q in pts:
        d = q - C; d[2] *= 0.5
        if d[0] > 0.3 * b and q[2] < 0.55 * c:
            continue
        n = d / (np.linalg.norm(d) + 1e-9)
        r = 'top' if q[2] > 0.55 * c else ('back' if d[0] < -0.3 * b else 'side')
        p = to_world(q + n * 0.002); nw = to_world(q + n) - to_world(q)
        hit = bv.ray_cast(Vector(p), Vector(nw).normalized(), 0.25)
        reg[r][1] += 1
        if hit[0] is None:
            reg[r][0] += 1
            MISS.append([r, round(math.degrees(math.atan2(q[1] - cl, q[0] - cf))), round(float(q[2]) / Hh, 2)])
    out = {'skin_' + k: (round(v[0] / v[1], 3) if v[1] else None) for k, v in reg.items()}
    L = to_local(co)
    htop = float(np.percentile(L[:, 2], 99.8)); hH = htop - chin
    out['hairH_over_Hh'] = round(hH / Hh, 3)
    out['width_over_hairH'] = round(float(np.percentile(L[:, 1], 99.5) - np.percentile(L[:, 1], 0.5)) / hH, 3)
    out['depth_over_hairH'] = round(float(np.percentile(L[:, 0], 99.5) - np.percentile(L[:, 0], 0.5)) / hH, 3)
    ang = np.degrees(np.arctan2(L[:, 1] - cl, L[:, 0] - cf))
    sd = L[np.abs(np.abs(ang) - 90.0) < 15.0]; bk = L[np.abs(ang) > 165.0]
    out['side_bottom_vs_chin'] = round((float(sd[:, 2].min()) - chin) / Hh, 3) if len(sd) else None
    out['back_bottom_vs_chin'] = round((float(bk[:, 2].min()) - chin) / Hh, 3) if len(bk) else None
    eyes = {}
    for nm, ev in (('L', eL), ('R', eR)):
        q = to_local(np.array([list(ev)]))[0]
        o0 = Vector(to_world(q + np.array([0.25, 0.0, 0.0]))); dv = Vector(-Fv)
        h1 = bv.ray_cast(o0, dv, 0.5); h2 = BVB.ray_cast(o0, dv, 0.5)
        dh = h1[3] if h1[0] is not None else 9.0; db = h2[3] if h2[0] is not None else 9.0
        eyes[nm] = 'covered' if dh < db - 0.001 else 'visible'
    out['eyes'] = eyes
    return out

def setvis(objs, on):
    for o in objs:
        o.hide_render = not on; o.hide_viewport = not on

try:
    sc.render.engine = 'BLENDER_EEVEE_NEXT'
except Exception:
    sc.render.engine = 'BLENDER_EEVEE'
try:
    sc.view_settings.view_transform = 'Standard'
except Exception:
    pass
RES = 960; TS = 480
sc.render.resolution_x = RES; sc.render.resolution_y = RES
sc.render.film_transparent = False
w = sc.world or bpy.data.worlds.new('W'); sc.world = w
try:
    w.use_nodes = True
    w.node_tree.nodes['Background'].inputs[0].default_value = (0.82, 0.82, 0.84, 1)
except Exception:
    pass
for o in list(sc.objects):
    if o.type in ('LIGHT', 'CAMERA'):
        bpy.data.objects.remove(o, do_unlink=True)
ld = bpy.data.lights.new('key', 'SUN'); ld.energy = 3.0
ld.angle = math.radians(2.0)
try:
    ld.use_shadow = True
except Exception:
    pass
lo = bpy.data.objects.new('key', ld); sc.collection.objects.link(lo)
cd = bpy.data.cameras.new('cam'); cd.type = 'ORTHO'
cam = bpy.data.objects.new('cam', cd); sc.collection.objects.link(cam); sc.camera = cam
VIEWS = [0, 45, 90, 180, 270]
CEN_FULL = to_world(np.array([cf, cl, zc - 0.35 * Hh]))
CEN_HEAD = to_world(np.array([cf, cl, zc - 0.15 * Hh]))

def render_row(tag, scale, cen):
    cd.ortho_scale = scale
    files = []
    for yd in VIEWS:
        y = math.radians(yd)
        d = Fv * math.cos(y) + Lv * math.sin(y)
        sdv = Lv * math.cos(y) - Fv * math.sin(y)
        cam.location = Vector(cen + d * 1.5)
        cam.rotation_euler = Vector(-d).to_track_quat('-Z', 'Y').to_euler()
        setlight(d + Uv * 1.0 + sdv * 0.6)
        lo.rotation_euler = Vector(-(d + Uv * 1.0 + sdv * 0.6)).to_track_quat('-Z', 'Y').to_euler()
        f = os.path.join(OUT, f'{tag}_{yd:03d}.png')
        sc.render.filepath = f
        bpy.ops.render.render(write_still=True)
        files.append(f)
    return files

rows = []
setvis(ORIG, True)
rows.append(('orig', render_row('orig', 2.3 * Hh, CEN_FULL)))
setvis(ORIG, False)
# 意図: 素体に残る後ろ髪の材質が、髪の隙間から別の色で見えないようにする。
M_NAPE = line_mat((HC[0] * 0.61, HC[1] * 0.58, HC[2] * 0.69))
MET['nape_polys'] = 0
for o in BODY:
    for i, m_ in enumerate(o.data.materials):
        if m_ and 'HairBack' in m_.name:
            MET['nape_polys'] += sum(1 for p in o.data.polygons if p.material_index == i)
            o.data.materials[i] = M_NAPE
# 意図: 後ろの長さは目測ではなく、素体の生え際が隠れる位置から決める。
NP = []
for o in BODY:
    ids = {i for i, m_ in enumerate(o.data.materials) if m_ == M_NAPE}
    if ids:
        vs = sorted({v for p in o.data.polygons if p.material_index in ids for v in p.vertices})
        if vs:
            NP.append(world_mesh(o)[0][vs])
if NP:
    NP = np.concatenate(NP)
    low = (float(to_local(NP)[:, 2].min()) - chin) / Hh
    MET['nape_low'] = round(low, 3)
    TGT['back'] = max(-0.08, min(-0.02, low - 0.03))
    TGT['side'] = min(-0.05, TGT['back'] - 0.035)
MET['target_h11c'] = {k: round(v, 3) for k, v in TGT.items()}
log('TARGET', json.dumps(MET['target_h11c']), 'nape_low', MET.get('nape_low'))
H9, MET['h11'] = calibrate()

def openrate(P, D):
    """意図: 髪で隠れるはずの点が見えている割合を数える。"""
    if len(P) == 0:
        return None
    co_, po_ = join(H9)
    bv = BVHTree.FromPolygons([tuple(v) for v in co_], po_)
    n = sum(1 for p, d in zip(P, D) if bv.ray_cast(Vector(p + d * 0.001), Vector(d), 0.3)[0] is None)
    return round(n / len(P), 3)

MET['nape_open'] = openrate(NP, [-Fv] * len(NP))
an_ = np.degrees(np.arctan2(Q[:, 1] - cl, Q[:, 0] - cf))
ok_ = (np.abs(an_) > 52) & (np.abs(an_) < 110) & (Q[:, 2] > -0.3 * Hh) & (Q[:, 2] < 0.25 * Hh)
ok_ &= np.hypot(Q[:, 0] - cf, Q[:, 1] - cl) < 0.14
SP = Q[ok_]
if len(SP) > 3000:
    SP = SP[np.random.default_rng(1).choice(len(SP), 3000, replace=False)]
sd_ = []
for q in SP:
    v = np.array([q[0] - cf, q[1] - cl, 0.0]); v = v / max(np.linalg.norm(v), 1e-9)
    sd_.append(v[0] * Fv + v[1] * Lv)
MET['side_open'] = openrate(to_world(SP), sd_)
log('OPEN', 'nape', MET['nape_open'], 'side', MET['side_open'])
setvis(H9, True)
log('METRIC', json.dumps(MET['h11']))
old = [os.path.join(argv[4], f'h11b_head_{y:03d}.png') for y in VIEWS]
if all(os.path.isfile(f) for f in old):
    rows.append(('h11b_prev_head', old))
rows.append(('h11c', render_row('h11c', 2.3 * Hh, CEN_FULL)))
rows.append(('h11c_head', render_row('h11c_head', 1.45 * Hh, CEN_HEAD)))
MET['pushed_verts'] = PUSH['n']
MET['target_noel_eye'] = {'width_over_hairH': 0.95, 'depth_over_hairH': 0.95, 'side_bottom_vs_chin': -0.05, 'back_bottom_vs_chin': 0.03, 'eyes': 'visible'}

sheet = np.ones((TS * len(rows), TS * len(VIEWS), 4), np.float32)
for ri, (tag, files) in enumerate(rows):
    for ci, f in enumerate(files):
        im = bpy.data.images.load(f)
        if im.size[0] != TS * 2 or im.size[1] != TS * 2:
            im.scale(TS * 2, TS * 2)
        px = np.array(im.pixels[:], np.float32).reshape(im.size[1], im.size[0], 4)
        step = max(im.size[0] // TS, 1)
        px = px.reshape(TS, 2, TS, 2, 4).mean(axis=(1, 3))
        y0 = (len(rows) - 1 - ri) * TS
        sheet[y0:y0 + px.shape[0], ci * TS:ci * TS + px.shape[1]] = px
        bpy.data.images.remove(im)
img = bpy.data.images.new('contact', TS * len(VIEWS), TS * len(rows), alpha=True)
img.pixels.foreach_set(sheet.ravel())
img.filepath_raw = os.path.join(OUT, 'contact_h11c.png'); img.file_format = 'PNG'; img.save()
MET['rows'] = [r[0] for r in rows]; MET['cols'] = VIEWS
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, 'h11c.blend'))
MET['sec'] = round(time.time() - T0, 1)
log('RESULT', json.dumps(MET))
