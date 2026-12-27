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
    print('H15', *a, flush=True)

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
HC = tuple(srgb2lin(v) for v in (0.82, 0.80, 0.825))

DOTS = []
TEXN = {'lit': [], 'shade': []}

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
    ins_ = vmath('DOT_PRODUCT'); lk(geo.outputs['Normal'], ins_.inputs[0]); lk(attr('bn').outputs['Vector'], ins_.inputs[1])
    isn_ = fmath('LESS_THAN'); isn_.inputs[1].default_value = -0.1; lk(ins_.outputs['Value'], isn_.inputs[0])
    a3_ = fmath('MULTIPLY_ADD'); a3_.inputs[1].default_value = -2.0
    lk(isn_.outputs[0], a3_.inputs[0]); lk(a2.outputs[0], a3_.inputs[2])
    lk(a3_.outputs[0], cr.inputs['Fac']); 
    uvn = nt.nodes.new('ShaderNodeUVMap'); uvn.uv_map = 'UVMap'
    im_ = {}
    for key in ('lit', 'shade'):
        im_[key] = nt.nodes.new('ShaderNodeTexImage'); lk(uvn.outputs[0], im_[key].inputs['Vector'])
        TEXN[key].append(im_[key])
    dif_ = vmath('SUBTRACT'); lk(im_['lit'].outputs['Color'], dif_.inputs[0]); lk(im_['shade'].outputs['Color'], dif_.inputs[1])
    mx_ = vmath('MULTIPLY_ADD'); lk(dif_.outputs[0], mx_.inputs[0]); lk(cr.outputs['Color'], mx_.inputs[1])
    lk(im_['shade'].outputs['Color'], mx_.inputs[2]); lk(mx_.outputs[0], emi.inputs['Color'])
    lk(emi.outputs[0], o.inputs['Surface'])
    r = cr.color_ramp; r.interpolation = 'LINEAR'
    r.elements[0].position = 0.16; r.elements[0].color = (0, 0, 0, 1)
    r.elements[1].position = 0.19; r.elements[1].color = (1, 1, 1, 1)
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
M_LINE = line_mat((0.24, 0.21, 0.27))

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
    ('big', 56.0, 32, -8, 0.000, 0.78, 0.003, 0.009),
    ('big', 84.0, 34, -9, 0.020, 0.36, 0.012, 0.009),
    ('big', 116.0, 44, -5, 0.002, 0.45, 0.002, 0.010),
    ('big', 151.0, 38, -4, 0.024, 0.31, 0.012, 0.009),
    ('big', 182.0, 44, 2, 0.000, 0.42, 0.002, 0.010),
    ('big', 218.0, 42, 4, 0.016, 0.34, 0.012, 0.010),
    ('big', 250.0, 34, 5, 0.004, 0.46, 0.002, 0.009),
    ('big', 277.0, 36, 9, 0.022, 0.37, 0.012, 0.009),
    ('big', 304.0, 32, 8, 0.000, 0.78, 0.003, 0.009),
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
    side = deq(th) + P11['wide'] * math.sin(th) ** 2 - 0.019 * Hh * max(0.0, -math.cos(th))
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
    return chin + Hh * (P11['back'] + (P11['side'] - P11['back']) * f - 0.012 * sm((82.0 - ad) / 24.0))

def curl11(dist):
    """意図: 内巻きを共通にして、束と下地が突き抜けないようにする。"""
    return Hh * 0.085 * sm(1 - dist / (0.38 * Hh))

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
        # 意図: 編み込み側の耳の出っ張りで、上の髪が外へ押されないようにする。
        for i in range(18):
            g[i, 124:139] = np.linspace(g[i, 123], g[i, 139], 15)
            g[i, 41:56] = np.linspace(g[i, 40], g[i, 56], 15)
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

FLOW = []

def flow11(thd, l):
    """意図: 頭頂の面と束で同じ座標を使い、毛流れをつなげる。後ろの中央に継ぎ目を作らない。"""
    th = math.radians(thd); FLOW.append((thd, l))
    return (14.3 * math.cos(th), 14.3 * math.sin(th), 1.3 * l / Hh)

def cap11():
    """意図: 頭頂は1枚の面にし、下側だけ沈めて束が自然に現れるようにする。"""
    NC, NR = 240, 48
    cols = []
    for j in range(NC):
        thd = -180.0 + 360.0 * j / NC; th = math.radians(thd)
        k = sm((abs(thd) - 44.0) / 10.0)
        lt = l_of_z(th, tipz(thd)); lf = l_of_z(th, 0.25 * Hh)
        le = lf + (lt - (0.022 + 0.10 * (1 - sm((abs(thd) - 50.0) / 26.0))) * Hh - lf) * k
        cols.append((thd, th, k, lt, le, le - (0.15 + 0.22 * k) * Hh))
    V = []; G = []; S = []; W = []; FL = []
    for r in range(NR):
        t = r / (NR - 1)
        for thd, th, k, lt, le, lr in cols:
            l = le * (0.02 + 0.98 * t)
            q = sm((l - lr) / (0.2 * Hh))
            off = -Hh * (0.022 + 0.008 * k) * q
            V.append(base11(th, l, off - k * curl11(lt - l)))
            G.append(gap11(off)); S.append(-0.14 * q - 0.5 * k * sm((l - le + 0.10 * Hh) / (0.07 * Hh)))
            W.append(max(1 - sm((l - lr) / (0.1 * Hh)), 0.0)); FL.append(flow11(thd, l))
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
            G.append(gap11(off)); S.append(-0.60); W.append(0.25 * sm((t - 0.5) / 0.3))
            FL.append(flow11(thd, l))
    return V, grid_faces(NR, NC, 0, False), G, S, W, FL

def clump11(rows, front):
    """意図: 毛先は幅を残し、頂点を片側へ寄せた丸みにして、切りそろえた裾に見せる。"""
    NR, MC = 30, 11
    V = []; Fc = []; G = []; S = []; W = []; FL = []
    for kind, cen, wd, lean, tip, up, lift, bul in rows:
        b0 = len(V)
        zt = tip * Hh if front else tipz(cen + lean) + tip * Hh
        tw = 0.20 if front else (0.45 if up > 0.6 else 0.72)
        rnd = Hh * (0.015 if front else 0.040)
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
        return braidpt14(t)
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
        w_ = sm(A[i][2] / 0.04) * (1 - HOLD18.get((name, i), 0.0))
        if w_ <= 0:
            continue
        d = A[i] - CC; r = float(np.linalg.norm(d))
        if r < 1e-6:
            continue
        need = headr(d / r) + G[i] - r
        if need > 0:
            A[i] = CC + d / r * (r + need * w_); PUSH['n'] += 1
    if name == 'h15_sweep':
        A = calm18(A)
    W = to_world(A)
    for i in range(len(W)):
        if HOLD18.get((name, i), 0.0) > 0.5:
            continue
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
    m = o.modifiers.new('hull', 'SOLIDIFY'); m.thickness = 0.0007; m.offset = 1.0
    m.use_flip_normals = True; m.material_offset = 1; m.use_rim = False
    m.vertex_group = 'ln'; m.thickness_vertex_group = 0.0
    return o

AT12 = 4096
PAD12 = 8
PARTS12 = []

def build():
    """意図: 形は H11c のまま作り、頂点の角度と長さを短冊ごとに覚えて、あとで絵を描けるようにする。"""
    PARTS12.clear(); FLOW.clear(); objs = []
    def part(name, data, mat, strips, wrap=False, **kw):
        o = finalize11(name, data, mat, **kw)
        fl_ = np.array(FLOW, float); FLOW.clear(); k = 0
        for s in strips:
            nr, nc = s['n']; s['base'] = k
            if len(fl_):
                g = fl_[k:k + nr * nc].reshape(nr, nc, 2)
                s['th'] = g[0, :, 0].copy(); s['L'] = g[:, :, 1].copy()
            k += nr * nc
        PARTS12.append((o, strips, wrap)); objs.append(o)
    part('h11_cap', cap11(), M_OUT, [{'kind': 'cap', 'n': (48, 240), 'rect': (0, 2560, 4096, 1536)}], wrap=True)
    part('h11_inner', inner11(), M_IN, [{'kind': 'inner', 'n': (26, 170), 'rect': (0, 0, 2048, 512)}])
    part('h11_side', clump11(SIDE, False), M_OUT,
         [{'kind': 'side', 'n': (30, 11), 'row': x, 'id': i, 'rect': (i * 448, 1536, 448, 1024)} for i, x in enumerate(SIDE)])
    part('h11_bangs', clump11(FRONT, True), M_OUT,
         [{'kind': 'front', 'n': (30, 11), 'row': x, 'id': 50 + i, 'rect': (i * 368, 512, 368, 1024)} for i, x in enumerate(FRONT)])
    part('h11_braid', braid11(), M_BR,
         [{'kind': 'braid', 'n': (170, 10), 'id': i, 'rect': (2048 + i * 128, 0, 128, 512)} for i in range(3)],
         wrap=True, solid=False, recalc=True)
    return objs

# ---- H15: 形の作り直し ----
# 意図: 頭頂から口の高さまでを1つの卵形にし、箱に見える縦の壁をなくす。
ZW14 = chin + 0.23 * Hh
CW14 = top + dtop() - ZW14
P11.update({'side': -0.06, 'back': -0.05, 'wide': 0.005, 'deep': 0.0})

# 意図: 編み込み側の耳の位置を素体から測り、髪をその後ろへ逃がす。
az14 = np.degrees(np.arctan2(Q[:, 1] - cl, Q[:, 0] - cf))
k14 = (az14 < -60) & (az14 > -130) & (Q[:, 2] > -0.22 * Hh) & (Q[:, 2] < 0.16 * Hh)
k14 &= np.hypot(Q[:, 0] - cf, Q[:, 1] - cl) < 0.14
EAR14 = Q[k14]
TF14, TB14, ZE14 = -82.0, -106.0, 0.025
if len(EAR14) > 30:
    y14 = -(EAR14[:, 1] - cl)
    EAR14 = EAR14[y14 > np.percentile(y14, 99.5) - 0.012]
    e14 = np.degrees(np.arctan2(EAR14[:, 1] - cl, EAR14[:, 0] - cf))
    MET['ear_raw'] = [round(float(np.percentile(e14, 3)), 1), round(float(np.percentile(e14, 97)), 1),
                      round(float(np.percentile(EAR14[:, 2], 3)), 4), round(float(np.percentile(EAR14[:, 2], 97)), 4)]
    TF14 = float(np.clip(MET['ear_raw'][1], -92.0, -72.0))
    TB14 = float(np.clip(MET['ear_raw'][0] - 3.0, -118.0, -98.0))
    ZE14 = float(np.clip(MET['ear_raw'][3], 0.0, 0.045)) + 0.005
MET['ear_used'] = [round(TF14, 1), round(TB14, 1), round(ZE14, 4)]
log('EAR', len(EAR14), json.dumps({'raw': MET.get('ear_raw'), 'used': MET['ear_used']}))

def rad14(th):
    """意図: 口の高さでの髪の半径。前は額に沿わせ、横と後ろに厚みを持たせる。"""
    fr = 1 - sm((thdeg(th) - 25.0) / 45.0)
    d = 0.075 * Hh + P11['wide'] * math.sin(th) ** 2 + (0.002 * Hh + P11['deep']) * max(0.0, -math.cos(th))
    # 意図: 編み込み側だけ、こめかみから耳の上まで髪を肌へ寄せる。
    d = d + (0.055 * Hh - d) * fr
    t_ = math.degrees(math.atan2(math.sin(th), math.cos(th)))
    h_ = sm((-t_ - 30.0) / 20.0) * sm((t_ + 112.0) / 28.0)
    return rh(th) + d + (0.050 * Hh - d) * h_

def len1(th):
    """意図: 頭頂から一番広い高さまでの長さを、全部の部品で共通にする。"""
    R = rad14(th)
    return 0.25 * PI * (R + CW14), R

def nor14(th, al, R):
    """意図: 卵形の外向き。"""
    n = np.array([math.cos(al) * math.cos(th) / R, math.cos(al) * math.sin(th) / R, math.sin(al) / CW14])
    return n / np.linalg.norm(n)

def base11(th, l, off):
    """意図: 髪の外形をこの1つの式だけで決める。"""
    L1, R = len1(th)
    if l <= L1:
        al = 0.5 * PI * (1 - max(l, 0.0) / L1)
        ca, sa = math.cos(al), math.sin(al)
        rr = R * ca + 0.012 * max(0.0, -math.cos(th)) * math.sin(2 * al) ** 2
        p = np.array([cf + rr * math.cos(th), cl + rr * math.sin(th), ZW14 + CW14 * sa])
        return p + off * nor14(th, al, R)
    return np.array([cf + (R + off) * math.cos(th), cl + (R + off) * math.sin(th), ZW14 - (l - L1)])

def l_of_z(th, z):
    """意図: 高さで決めた毛先を、頭頂からの長さに直す。"""
    L1, _ = len1(th)
    if z <= ZW14:
        return L1 + ZW14 - z
    return L1 * (1 - math.asin(min((z - ZW14) / CW14, 0.99)) / (0.5 * PI))

def tipz(thd):
    """意図: 裾をほぼ水平にし、横だけわずかに長くする。"""
    ad = abs((thd + 180.0) % 360.0 - 180.0)
    f = sm((165.0 - ad) / 85.0)
    return chin + Hh * (P11['back'] + (P11['side'] - P11['back']) * f)

def curl11(dist):
    """意図: 一番広い高さから毛先へ向かって、だんだん強く内へ巻く。"""
    return Hh * 0.13 * max(1 - dist / (0.34 * Hh), 0.0) ** 1.7

def ztf14(thd):
    """意図: 前髪は目の上でそろえ、両端だけ横の髪へ下げる。"""
    if thd < 0:
        return Hh * (0.048 - 0.08 * sm((-thd - 34.0) / 26.0))
    return Hh * (0.048 - 0.13 * sm((thd - 30.0) / 22.0))

def cap14():
    """意図: 頭頂の1枚の面。編み込み側は耳の上で終わらせ、耳の後ろだけ裾まで下ろす。"""
    NC, NR = 240, 48
    cols = []
    for j in range(NC):
        thd = -180.0 + 360.0 * j / NC; th = math.radians(thd)
        zf = 0.25 * Hh
        if thd >= 0:
            k = sm((thd - 42.0) / 8.0)
        else:
            k = sm((TB14 + 8.0 - thd) / 12.0)
            zf += (ZE14 - zf) * sm((-thd - 44.0) / (-TF14 - 44.0))
        near = 1 - sm((abs(thd) - 50.0) / 26.0)
        lt = l_of_z(th, tipz(thd)); lf = l_of_z(th, zf)
        le = lf + (lt - (0.06 + 0.06 * near) * Hh - lf) * k
        edge = 0.8 * (1 - k) if thd < -58.0 else 0.0
        cols.append((thd, th, k, lt, le, le - (0.15 + 0.07 * k) * Hh, edge))
    V = []; G = []; S = []; W = []; FL = []
    for r in range(NR):
        t = r / (NR - 1)
        for thd, th, k, lt, le, lr, edge in cols:
            l = le * (0.02 + 0.98 * t)
            q = sm((l - lr) / (0.2 * Hh))
            off = -Hh * (0.022 + 0.008 * k) * q
            V.append(base11(th, l, off - k * curl11(lt - l)))
            G.append(gap11(off))
            S.append(-0.14 * q - 0.5 * k * sm((l - le + 0.10 * Hh) / (0.07 * Hh)))
            W.append(edge * sm((l - le + 0.10 * Hh) / (0.05 * Hh))); FL.append(flow11(thd, l))
    V.append(arcpt(0.0, 0.5 * PI, dtop())[0]); G.append(gap11(0.0)); S.append(0.0); W.append(0.0)
    FL.append((0.0, 0.0, 0.0))
    pole = len(V) - 1
    Fc = grid_faces(NR, NC, 0, True) + [(pole, j, (j + 1) % NC) for j in range(NC)]
    return V, Fc, G, S, W, FL

def inner14():
    """意図: 奥の影の層。毛先の隙間から首ではなく髪が見えるようにする。"""
    NC, NR = 170, 26
    t0, t1 = 56.0, 360.0 + TB14
    V = []; G = []; S = []; W = []; FL = []
    for r in range(NR):
        t = r / (NR - 1)
        for j in range(NC):
            thd = t0 + (t1 - t0) * j / (NC - 1); th = math.radians(thd)
            lt = l_of_z(th, tipz(thd)); l0 = len1(th)[0] * 0.75
            l = l0 + (lt - 0.045 * Hh - l0) * t
            off = -0.050 * Hh
            V.append(base11(th, l, off - curl11(lt - l)))
            G.append(gap11(off)); S.append(-0.60); W.append(0.0); FL.append(flow11(thd, l))
    return V, grid_faces(NR, NC, 0, False), G, S, W, FL

def edges14(t0, t1, n, seed):
    """意図: 束の幅に大小をつけ、同じ幅の繰り返しを避ける。"""
    w_ = np.random.default_rng(seed).uniform(0.6, 1.4, n)
    return t0 + (t1 - t0) * np.concatenate([[0.0], np.cumsum(w_)]) / w_.sum()

def under14(ed):
    """意図: 下の層は半分ずらし、上の層の切れ目を必ず埋める。"""
    mids = (ed[:-1] + ed[1:]) / 2
    return np.concatenate([[ed[0] + 1.5], mids[1:-1], [ed[-1] - 1.5]])

NR14, MC14 = 30, 7

def tips14(ed, seed, front, under):
    """意図: 上は隣どうしの境目を重ねて1枚に見せ、毛先の近くだけ細く分ける。"""
    rng = np.random.default_rng(seed); n = len(ed) - 1
    V = []; Fc = []; G = []; S = []; W = []; FL = []
    for i in range(n):
        b0 = len(V)
        mid = (ed[i] + ed[i + 1]) / 2; hw = 0.53 * (ed[i + 1] - ed[i])
        sp = rng.uniform(0.08, 0.13) if front else rng.uniform(0.09, 0.16)
        jit = rng.uniform(0.0, 0.018) + (0.014 if under else 0.0)
        lean = rng.uniform(-1.2, 1.2)
        lift = 0.003 if i % 2 else 0.007
        first = (not front) and i == 0; last = (not front) and i == n - 1
        up = 0.55 if front else (0.75 if first else (0.62 if last else 0.42))
        for r in range(NR14):
            t = r / (NR14 - 1); td = up * (1 - t) ** 1.4; g_ = 1 - td / up
            q = max(1 - td / sp, 0.0); e = sm(g_ / 0.45)
            wf = 1 - 0.84 * q ** 1.6
            sw = 0.8 + 0.2 * sm(g_) if front else 1.0
            for m in range(MC14):
                x = -1 + 2 * m / (MC14 - 1)
                thd = mid + lean * q ** 1.5 + hw * wf * x
                zt = ztf14(thd) if front else tipz(thd)
                if first:
                    thd -= 4.0 * (1 - x) / 2 * sm(1 - td / 0.5)
                if last:
                    thd += 8.0 * (1 + x) / 2 * sm(1 - td / 0.45)
                if front:
                    thd = -12.0 + (thd + 12.0) * sw
                th = math.radians(thd)
                lt = l_of_z(th, zt)
                l = lt - (td + jit + 0.018 * x * x * q) * Hh
                off = -0.012 * (1 - e) + e * (0.002 + (lift + 0.007 * (1 - x * x)) * q)
                if under:
                    off -= 0.014 * e
                if front:
                    off += 0.006 * e; cu = 0.018 * Hh * q
                else:
                    cu = curl11(lt - l)
                off *= Hh
                V.append(base11(th, l, off - cu)); G.append(gap11(off))
                S.append(e * (-0.22 if under else 0.0) - 0.10 * q * x * x)
                ww = sm(q / 0.5) * (0.6 if under else 1.0)
                if (first or last) and not under:
                    ww = max(ww, 0.8 * sm((g_ - 0.2) / 0.3))
                W.append(ww)
                FL.append(flow11(mid + hw * x, l))
        Fc += grid_faces(NR14, MC14, b0)
    return V, Fc, G, S, W, FL

# ---- H15c: 毛先ともみあげ ----
def edges14(t0, t1, n, seed):
    """意図: 太い束と細い束を混ぜ、同じ幅の歯が並ばないようにする。"""
    pat = (1.5, 0.7, 1.15, 0.55, 1.3)
    w_ = np.array([pat[i % 5] for i in range(n)]) * np.random.default_rng(seed).uniform(0.85, 1.15, n)
    return t0 + (t1 - t0) * np.concatenate([[0.0], np.cumsum(w_)]) / w_.sum()

MC14 = 9

def tips14(ed, seed, front, under):
    """意図: 上の層は毛先を片側へ流して丸め、下の層は割らずに切れ目の奥を埋める。"""
    rng = np.random.default_rng(seed); n = len(ed) - 1
    V = []; Fc = []; G = []; S = []; W = []; FL = []
    for i in range(n):
        b0 = len(V)
        mid = (ed[i] + ed[i + 1]) / 2; hw = 0.56 * (ed[i + 1] - ed[i])
        # 意図: 前髪は分け目から外へ、横と後ろは顔の側へ流す。中央では流れを弱めて割れを防ぐ。
        if front:
            sg = max(-1.0, min(1.0, (mid + 12.0) / 25.0)); lean = sg * rng.uniform(1.2, 2.6)
            sp = rng.uniform(0.07, 0.14)
        else:
            sg = max(-1.0, min(1.0, (mid - 180.0) / 40.0)); lean = sg * rng.uniform(1.8, 3.8)
            sp = rng.uniform(0.10, 0.24)
        ax = 0.55 * sg
        jit = (0.012 if front else 0.028) if under else rng.uniform(0.0, 0.022)
        lift = 0.003 if i % 2 else 0.007
        first = (not front) and i == 0; last = (not front) and i == n - 1
        up = 0.55 if front else (0.75 if first else (0.62 if last else 0.42))
        for r in range(NR14):
            t = r / (NR14 - 1); td = up * (1 - t) ** 1.4; g_ = 1 - td / up
            q = max(1 - td / sp, 0.0); e = sm(g_ / 0.45)
            wf = 1.0 if under else 1 - (0.40 if front else 0.55) * q ** 2
            sw = 0.8 + 0.2 * sm(g_) if front else 1.0
            for m in range(MC14):
                x = -1 + 2 * m / (MC14 - 1)
                thd = mid + (0.0 if under else lean * q ** 1.5) + hw * wf * x
                zt = ztf14(thd) if front else tipz(thd)
                if first:
                    thd -= 4.0 * (1 - x) / 2 * sm(1 - td / 0.5)
                if last:
                    thd += 15.0 * (1 + x) / 2 * sm(1 - td / 0.45)
                if front:
                    thd = -12.0 + (thd + 12.0) * sw
                th = math.radians(thd)
                lt = l_of_z(th, zt)
                cut = ((0.030 if front else 0.022) if under else (0.035 if front else 0.050)) * q ** 2 * ((x - ax) / (1 + abs(ax))) ** 2
                l = lt - (td + jit + cut) * Hh
                off = -0.012 * (1 - e) + e * (0.002 + (lift + 0.007 * (1 - x * x)) * q)
                if under:
                    off = -0.012 * (1 - e) - 0.010 * e
                if front:
                    off += 0.006 * e; cu = 0.030 * Hh * q
                else:
                    cu = curl11(lt - l)
                off *= Hh
                V.append(base11(th, l, off - cu)); G.append(gap11(off))
                S.append(e * (-0.12 if under else 0.0) - 0.05 * q * x * x)
                ww = 0.25 * sm((q - 0.5) / 0.4) if under else 0.8 * sm((q - 0.1) / 0.6)
                if (first or last) and not under:
                    ww = max(ww, 0.8 * sm((g_ - 0.2) / 0.3))
                W.append(ww)
                FL.append(flow11(mid + hw * x, l))
        Fc += grid_faces(NR14, MC14, b0)
    return V, Fc, G, S, W, FL

TP14 = {}

def tem14(thd):
    """意図: もみあげを作る範囲を、前髪の端から耳の前までに限る。"""
    return sm((-thd - 46.0) / 10.0) * sm((thd + 90.0) / 6.0)

def temple14(thd, zf):
    """意図: 素体の生え際の低さを測り、そこが隠れるまで髪を下げる。"""
    w_ = tem14(thd)
    if w_ <= 0 or len(NP) == 0:
        return zf
    if 'z' not in TP14:
        P = to_local(NP); az = np.degrees(np.arctan2(P[:, 1] - cl, P[:, 0] - cf))
        g = np.arange(-96.0, -39.0, 1.0); z = np.full(len(g), 0.25 * Hh)
        for i, a_ in enumerate(g):
            near = P[np.abs(az - a_) < 4.0]
            if len(near):
                z[i] = max(float(near[:, 2].min()), -0.025)
        z = np.convolve(np.pad(z, 3, mode='edge'), np.ones(7) / 7.0, mode='valid')
        TP14['g'] = g; TP14['z'] = z
        MET['temple_low'] = round(float(z[(g > -88) & (g < -50)].min()), 4)
    low = float(np.interp(thd, TP14['g'], TP14['z'])) - 0.007
    return zf + (min(zf, low) - zf) * w_

BE14 = min(TF14 + 4.0, -70.0)

def braidpt14(t):
    """意図: 編み込みを分け目から前髪の際に沿わせ、耳の上で終える。"""
    a0 = math.asin(min((0.136 / 0.145 * top - ZW14) / CW14, 0.98))
    a1 = math.asin(min((ZE14 + 0.012 - ZW14) / CW14, 0.98))
    th = math.radians(-22.0 + (BE14 + 22.0) * t); al = a0 + (a1 - a0) * t
    L1, R = len1(th)
    return base11(th, L1 * (1 - al / (0.5 * PI)), 0.012 * Hh), nor14(th, al, R)

M_CLIP = line_mat(tuple(srgb2lin(v) for v in (0.27, 0.43, 0.74)))
M_CLIP.use_backface_culling = False

def clip14():
    """意図: 編み込みの端を青い髪留めで隠す。"""
    p, n = braidpt14(0.97)
    tg = braidpt14(1.0)[0] - braidpt14(0.94)[0]; tg = tg - n * float(tg @ n); tg = tg / np.linalg.norm(tg)
    bn = np.cross(n, tg); V = []; Fc = []
    for sgn in (1.0, -1.0):
        ang = math.radians(90.0 + 28.0 * sgn)
        ax = tg * math.cos(ang) + bn * math.sin(ang); ay = np.cross(n, ax)
        lv, lf = ellipsoid(p + n * 0.030 * Hh, [ay, n, ax], [0.010 * Hh, 0.008 * Hh, 0.050 * Hh], 12, 10)
        b0 = len(V); V += lv; Fc += [tuple(i + b0 for i in f) for f in lf]
    me = bpy.data.meshes.new('h15_clip')
    me.from_pydata([tuple(float(c_) for c_ in v) for v in to_world(np.array(V))], [], Fc); me.update()
    for f in me.polygons:
        f.use_smooth = True
    me.materials.append(M_CLIP)
    o = bpy.data.objects.new('h15_clip', me); sc.collection.objects.link(o)
    return o

def build():
    """意図: 上の層と下の層を別の短冊に開き、絵の作り方は H13 と共通にする。"""
    PARTS12.clear(); FLOW.clear(); objs = []
    def part(name, data, mat, strips, wrap=False, **kw):
        o = finalize11(name, data, mat, **kw)
        fl_ = np.array(FLOW, float); FLOW.clear(); k = 0
        for s in strips:
            nr, nc = s['n']; s['base'] = k
            if len(fl_):
                g = fl_[k:k + nr * nc].reshape(nr, nc, 2)
                s['th'] = g[0, :, 0].copy(); s['L'] = g[:, :, 1].copy()
            k += nr * nc
        PARTS12.append((o, strips, wrap)); objs.append(o)
    def rows_(kind, ed, y0, id0):
        n = len(ed) - 1; w_ = AT12 // n
        return [{'kind': kind, 'n': (NR14, MC14), 'row': (0, 0, 0, 0, 0, 0, 1.0), 'id': id0 + i,
                 'rect': (i * w_, y0, w_, 512)} for i in range(n)]
    es = edges14(46.0, 360.0 + TB14, 17, 61); eu = under14(es)
    fs = edges14(-64.0, 52.0, 10, 67); fu = under14(fs)
    part('h15_cap', cap14(), M_OUT, [{'kind': 'cap', 'n': (48, 240), 'rect': (0, 2560, 4096, 1536)}], wrap=True)
    part('h15_inner', inner14(), M_IN, [{'kind': 'inner', 'n': (26, 170), 'rect': (0, 0, 2048, 512)}])
    part('h15_under', tips14(eu, 72, False, True), M_OUT, rows_('side', eu, 1536, 200))
    part('h15_side', tips14(es, 71, False, False), M_OUT, rows_('side', es, 2048, 0))
    part('h15_bangs_under', tips14(fu, 74, True, True), M_OUT, rows_('front', fu, 512, 300))
    part('h15_bangs', tips14(fs, 73, True, False), M_OUT, rows_('front', fs, 1024, 100))
    part('h15_braid', braid11(), M_BR,
         [{'kind': 'braid', 'n': (170, 10), 'id': i, 'rect': (2048 + i * 128, 0, 128, 512)} for i in range(3)],
         wrap=True, solid=False, recalc=True)
    objs.append(clip14())
    return objs

# ---- H15: 頭頂から毛先まで1本ずつの束 ----
ZB15 = ZE14 + 0.012
A0_15 = math.asin(min((0.136 / 0.145 * top - ZW14) / CW14, 0.98))
A1_15 = math.asin(min((ZB15 - ZW14) / CW14, 0.98))
PE15 = 360.0 + TB14 - 2.0

def cl15(x, lo, hi):
    return max(lo, min(hi, x))

def brd15(al, z):
    """意図: 前髪と後ろ髪の境目を編み込みの線に合わせ、その先は耳の後ろへ落とす。"""
    t = (A0_15 - al) / (A0_15 - A1_15)
    if t <= 0:
        return -22.0
    if t <= 1:
        return -22.0 + (BE14 + 22.0) * t
    return ear16(z)

def wav15(phi, al, z):
    """意図: 中ほどから毛先へゆるいS字を入れる。場所ごとに波をずらし、顔と耳の際では弱める。"""
    s = cl15((top - z) / (top - chin + 0.06 * Hh), 0.0, 1.0)
    a_ = 4.0 * sm((s - 0.3) / 0.35) * sm((phi - 46.0) / 25.0) * sm((185.0 - phi) / 50.0)
    return a_ * math.sin(2 * PI * (0.85 * s + 0.12 * math.sin(math.radians(3.0 * phi))))

def azb15(phi, al, z):
    """意図: 耳にかける側ほど、前から斜め後ろへ流す。隣の束と同じ式なので隙間ができない。"""
    g = max(al, 0.0) / (0.5 * PI)
    w = cl15((phi - 120.0) / (PE15 - 120.0), 0.0, 1.1) ** 1.5
    wl = cl15(1 - (phi - 46.0) / 80.0, 0.0, 1.1)
    return phi + w * (brd15(al, z) + 360.0 - PE15 + 4.0 * min(1.0, 4 * g)) - 34.0 * g ** 1.3 * wl + wav15(phi, al, z)

def azf15(phi, al, z):
    """意図: 前髪を分け目から左右へ広げる。"""
    g = max(al, 0.0) / (0.5 * PI)
    w = cl15((52.0 - phi) / 128.0, 0.0, 1.05) ** 1.3
    wr = cl15((phi + 76.0) / 128.0, 0.0, 1.05)
    return phi + w * (max(brd15(al, z), -76.0) + 76.0 - 3.0) - 34.0 * g ** 1.3 * wr

def ztf15(thd):
    """意図: 目の上から頬へ下げ、編み込み側は耳の手前で上げて肌を見せる。"""
    if thd < 0:
        return Hh * (0.060 - 0.13 * sm((-thd - 30.0) / 20.0) + 0.16 * sm((-thd - 52.0) / 22.0))
    return Hh * (0.060 - 0.014 * sm((thd + 12.0) / 36.0) * sm(thd / 10.0) - 0.34 * sm((thd - 30.0) / 22.0))

def cap15():
    """意図: 地肌を隠すだけの下地。外からも内側からも縁が見えない位置で終わらせる。"""
    NC, NR = 240, 48
    cols = []
    for j in range(NC):
        thd = -180.0 + 360.0 * j / NC; th = math.radians(thd)
        k = sm((thd - 50.0) / 10.0) if thd >= 0 else sm((TB14 - 2.0 - thd) / 10.0)
        lt = l_of_z(th, tipz(thd)); lf = l_of_z(th, 0.25 * Hh)
        if -50.0 < thd < -14.0:
            lf = l_of_z(th, capz16(thd))
        cols.append((thd, th, lf + (lt - 0.36 * Hh - lf) * k))
    V = []; G = []; S = []; W = []; FL = []
    off = -0.026 * Hh
    for r in range(NR):
        t = r / (NR - 1)
        for thd, th, le in cols:
            l = le * (0.02 + 0.98 * t)
            V.append(base11(th, l, off)); G.append(gap11(off)); S.append(0.0); W.append(0.0)
            FL.append(flow11(thd, l))
    V.append(base11(0.0, 0.0, off)); G.append(gap11(off)); S.append(0.0); W.append(0.0)
    FL.append((0.0, 0.0, 0.0))
    pole = len(V) - 1
    Fc = grid_faces(NR, NC, 0, True) + [(pole, j, (j + 1) % NC) for j in range(NC)]
    return V, Fc, G, S, W, FL

# ---- H15c: 分け目から生える前髪 ----
# 意図: 幅も長さもそろえない。目の上は短く、眉間と頬は長くする。
FE16 = np.array([-76, -60, -44, -32, -17, -9, 6, 12, 27, 33, 44, 52], float)
# 列: 長くする量(Hh), 割れる長さ(Hh), 毛先の丸み(Hh), 細くする割合, 毛先の流れ(度)
FR16 = [
    (0.000, 0.12, 0.030, 0.55, -2.0),
    (0.020, 0.16, 0.045, 0.70, -3.0),
    (-0.008, 0.10, 0.030, 0.60, -2.0),
    (0.004, 0.13, 0.040, 0.65, -1.5),
    (-0.015, 0.09, 0.025, 0.60, 1.5),
    (0.050, 0.18, 0.055, 0.78, 3.5),
    (-0.010, 0.09, 0.025, 0.60, 2.0),
    (0.002, 0.14, 0.045, 0.68, 4.0),
    (0.028, 0.14, 0.035, 0.70, 3.0),
    (0.015, 0.16, 0.045, 0.65, 3.5),
    (0.000, 0.16, 0.040, 0.55, 2.0),
]

def root16(phi):
    """意図: 前髪の根元を、編み込みの始点からてっぺんまでの分け目に並べる。"""
    u = cl15((phi + 22.0) / 74.0, 0.0, 1.0)
    return A0_15 + (0.5 * PI - A0_15) * u ** 0.8

def azl16(phi, al):
    """意図: 分け目から反対側の頬へ、弧を描いて流す。"""
    u = cl15((phi + 22.0) / 74.0, 0.0, 1.05)
    x = cl15((al - 0.28) / (root16(phi) - 0.28), 0.0, 1.0)
    return -22.0 + (phi + 22.0) * (1 - x ** (1.3 + 0.9 * u))

def azf15(phi, al, z):
    """意図: 分け目を境に、片側は編み込みに沿わせ、反対側は大きく流す。"""
    if phi >= -22.0:
        return azl16(phi, al)
    v = cl15((-22.0 - phi) / 54.0, 0.0, 1.05)
    return -22.0 + v * (max(brd15(al, z), -76.0) - 3.0 + 22.0)

def azb15(phi, al, z):
    """意図: 横髪の前の端を前髪の端に重ね、同じ分け目から流れているように見せる。"""
    g = max(al, 0.0) / (0.5 * PI)
    w = cl15((phi - 120.0) / (PE15 - 120.0), 0.0, 1.1) ** 1.5
    wl = cl15(1 - (phi - 46.0) / 80.0, 0.0, 1.1)
    back_ = w * (brd15(al, z) + 360.0 - PE15 + 4.0 * min(1.0, 4 * g))
    return phi + back_ - wl * max(0.0, 54.0 - azl16(52.0, al)) + wav15(phi, al, z)

def ztf15(thd):
    """意図: 前髪の基準の高さ。束ごとの長短は FR16 で足す。"""
    mid_ = 0.015 * (1 - sm(abs(thd) / 14.0))
    if thd < 0:
        return Hh * (0.056 - mid_ - 0.13 * sm((-thd - 32.0) / 20.0) + 0.16 * sm((-thd - 52.0) / 22.0))
    return Hh * (0.056 - mid_ - 0.35 * sm((thd - 30.0) / 22.0))

# ---- H15d: 耳にかける側を赤線の形にする ----
# 意図: 前髪の端は目尻の横の1束で終わらせ、耳までの垂れた束をなくす。
FE16 = np.concatenate([[-76.0, -50.0, -30.0], FE16[4:]])
FR16 = [
    (0.000, 0.16, 0.045, 0.50, -1.0),
    (-0.008, 0.11, 0.030, 0.55, -1.5),
    (0.004, 0.13, 0.040, 0.65, -1.5),
] + FR16[4:]

# 意図: 赤線を読んだ画素の位置(960x960、編み込み側の頭の絵)。
RED_SWEEP = [(700, 85), (716, 150), (715, 200), (690, 285), (610, 350), (540, 376), (498, 390)]
RED_BANG = [(700, 85), (716, 150), (728, 250), (716, 340), (693, 415)]
SW16 = {}

def act16(az, zm, off):
    """意図: 頭から押し出された後の、実際の位置を求める。"""
    th = math.radians(az); p = base11(th, l_of_z(th, zm), off)
    w_ = sm(p[2] / 0.04); d = p - CC; r = float(np.linalg.norm(d))
    need = headr(d / r) + gap11(off) - r
    return p + d / r * need * w_ if w_ > 0 and need > 0 else p

def inv16(px, py):
    """意図: 絵の上の1点を、髪を作る式の角度と高さに戻す。"""
    k = 1.45 * Hh / 960.0
    xt = (px - 480) * k; zt = zc - 0.15 * Hh - (py - 480) * k
    az, zm = -60.0, zt
    for _ in range(40):
        p = act16(az, zm, 0.0); rho = max(math.hypot(p[0] - cf, p[1] - cl), 1e-6)
        az += 0.6 * (-math.degrees(math.acos(cl15(xt / rho, -1.0, 1.0))) - az)
        zm = cl15(zm + 0.6 * (zt - p[2]), chin, top - 0.004)
    return az, zm

def rs16(P, n):
    """意図: 折れ線を同じ間隔に取り直し、角を丸める。"""
    P = np.array(P, float)
    seg = np.hypot(np.diff(P[:, 0]) * 0.0019, np.diff(P[:, 1]))
    cu = np.concatenate([[0.0], np.cumsum(seg)]); s = np.linspace(0, cu[-1], 161)
    out = []
    for c_ in (0, 1):
        a_ = np.interp(s, cu, P[:, c_])
        a_ = np.convolve(np.pad(a_, 8, mode='edge'), np.ones(17) / 17.0, mode='valid')
        out.append(np.interp(np.linspace(0, 160, n), np.arange(161), a_))
    return np.stack(out, 1)

def fit16():
    """意図: 髪の厚みが変わるたびに、赤線の位置を計算し直す。"""
    z0 = 0.136 / 0.145 * top
    C = [inv16(*p) for p in RED_SWEEP]; T = [inv16(*p) for p in RED_BANG]
    SW16['raw'] = C
    lap = [3.0, 3.0, 2.0, 0.0, 0.0, 0.0, 0.0]
    C2 = [(-20.0, z0 - 0.002), (-23.0, 0.108), (-29.0, 0.082), (-34.0, 0.060), (-38.5, 0.049),
          (-44.0, 0.0405), (-52.0, 0.032), (-64.0, 0.0207), (-76.0, 0.0178), (-86.0, 0.0170), (-94.0, 0.0150), (-101.0, 0.0108), (-108.0, 0.0070), (-115.0, 0.0010), (-122.0, -0.0060)]
    B = []
    for t in np.linspace(0, 1, 12):
        B.append((-22.0 + (BE14 + 22.0) * t, ZW14 + CW14 * math.sin(A0_15 + (A1_15 - A0_15) * t)))
    B += [(-93.0, 0.0315), (-99.0, 0.026), (-106.0, 0.022), (-114.0, 0.017), (-121.0, 0.012)]
    SW16['B'] = rs16(B, NR18); SW16['C'] = rs16(C2, NR18)
    T = sorted([(z_, a_) for a_, z_ in T] + [(z0, -23.0)])
    SW16['tz'] = np.array([x[0] for x in T]); SW16['ta'] = np.array([x[1] for x in T])
    MET['red_sweep'] = [[round(a_, 1), round(z_, 4)] for a_, z_ in C]
    MET['red_bang'] = [[round(x[1], 1), round(x[0], 4)] for x in T]

def capz16(thd):
    """意図: こめかみの隙間から、下地の縁が見えないようにする。"""
    P = sorted(SW16['raw'])
    z = float(np.interp(thd, [p[0] for p in P] + [-14.0], [p[1] for p in P] + [0.25 * Hh]))
    return cl15(z + 0.004, 0.25 * Hh, 0.075)

EZ16 = np.array([-0.16, -0.105, -0.0845, -0.0488, -0.0335, -0.0116, 0.0084, 0.0212, ZB15, ZB15 + 0.008])
EA16 = np.array([-85.0, -85.0, -88.0, -90.0, -100.5, -106.0, -107.0, -99.0, BE14, BE14 + 4.0])
def ear16(z):
    """意図: 後ろ髪の縁を耳の輪郭に沿わせ、耳たぶの下で前へ戻す。"""
    return float(np.mean([np.interp(z + d_, EZ16, EA16) for d_ in (-0.004, -0.002, 0.0, 0.002, 0.004)]))

def azf15(phi, al, z):
    """意図: 分け目から反対側は前回のまま。編み込み側だけ赤線の端で止める。"""
    if phi >= -22.0:
        return azl16(phi, al)
    v = cl15((-22.0 - phi) / 54.0, 0.0, 1.05)
    return -22.0 + v * (float(np.interp(z, SW16['tz'], SW16['ta'])) + 22.0)

def ztf15(thd):
    """意図: 編み込み側の端の束だけ、目の横まで下ろす。"""
    mid_ = 0.015 * (1 - sm(abs(thd) / 14.0))
    if thd < 0:
        return Hh * (0.056 - mid_ - 0.07 * sm((-thd - 34.0) / 10.0))
    return Hh * (0.056 - mid_ - 0.35 * sm((thd - 30.0) / 22.0))

SE16 = [-0.04, 0.28, 0.50, 0.77, 1.0]

def sweep16():
    """意図: 前髪の付け根から耳の上へ、こめかみに沿って後ろへ流す。"""
    B, C = SW16['B'], SW16['C']; nr, nc = 40, 9
    V = []; Fc = []; G = []; S = []; W = []; FL = []
    for i in range(len(SE16) - 1):
        b0 = len(V); last = i == len(SE16) - 2
        mid = (SE16[i] + SE16[i + 1]) / 2; hw = (0.50 if last else 0.56) * (SE16[i + 1] - SE16[i])
        for r in range(nr):
            s = r / (nr - 1)
            for m in range(nc):
                x = -1 + 2 * m / (nc - 1); v = mid + hw * x
                az, z = B[r] + (C[r] - B[r]) * v
                th = math.radians(float(az)); l = l_of_z(th, float(z))
                off = 0.005 + 0.004 * (1 - x * x) + (0.003 if i % 2 else 0.0) - 0.040 * max(v, 0.0) ** 3
                off -= 0.012 * sm((s - 0.88) / 0.12) + 0.010 * (1 - sm(s / 0.10))
                off *= Hh
                V.append(base11(th, l, off)); G.append(gap11(off)); S.append(-0.03 * x * x)
                ww = 0.40 * sm((s - 0.8) / 0.2)
                if last:
                    ww = max(ww, 0.50 * sm(x + 0.1) * sm((s - 0.25) / 0.2))
                W.append(ww); FL.append(flow11(-30.0 - 40.0 * v, (0.20 + 0.75 * s) * Hh))
        Fc += grid_faces(nr, nc, b0)
    return V, Fc, G, S, W, FL

# ---- H15e: 耳側から後ろの流れを赤線に合わせる ----
# 意図: 赤線を読んだ画素の位置(960x960、編み込み側の頭の絵)。後ろから耳の順。
RED17 = [
    [(363, 97), (330, 165), (285, 250), (250, 330), (236, 400), (234, 480), (245, 540), (270, 605), (302, 670)],
    [(387, 181), (370, 250), (340, 325), (322, 400), (318, 485), (335, 555), (365, 620), (407, 667)],
    [(545, 99), (490, 180), (440, 260), (408, 330), (397, 400), (397, 470), (415, 545), (445, 615), (472, 682)],
]
PH17 = (198.0, 216.0, 232.0)
FL17 = {}

def act17(az, z):
    """意図: 内巻きと頭からの押し出しを含めた、実際の位置を求める。"""
    th = math.radians(az); off = 0.004 * Hh
    td = max((z - tipz(az)) / Hh, 0.0)
    cu = 0.17 * Hh * max(1 - td / 0.32, 0.0) ** 2
    p = base11(th, l_of_z(th, z), off - cu)
    w_ = sm(p[2] / 0.04); d = p - CC; r = float(np.linalg.norm(d))
    need = headr(d / r) + gap11(off) - r
    return p + d / r * need * w_ if w_ > 0 and need > 0 else p

def inv17(px, py):
    """意図: 赤線の1点を、髪を作る式の角度と高さに戻す。"""
    k = 1.45 * Hh / 960.0
    xt = (px - 480) * k; zt = zc - 0.15 * Hh - (py - 480) * k
    az, zm = -110.0, zt
    for _ in range(50):
        p = act17(az, zm); rho = max(math.hypot(p[0] - cf, p[1] - cl), 1e-6)
        az += 0.5 * (-math.degrees(math.acos(cl15(xt / rho, -1.0, 1.0))) - az)
        zm = cl15(zm + 0.5 * (zt - p[2]), chin - 0.05 * Hh, top - 0.004)
    return az + 360.0, zm

def edge17(z):
    """意図: 耳側の縁の角度を、高さだけから求める。"""
    return brd15(math.asin(cl15((z - ZW14) / CW14, 0.0, 1.0)), z) + 360.0

def fit17():
    """意図: 赤線をゆるい1つのカーブにならし、線どうしが交差しない間隔を保つ。"""
    zs = np.linspace(chin - 0.08 * Hh, top + dtop(), 161)
    P = [np.array([inv17(*p) for p in line]) for line in RED17]
    A = []
    for q in P:
        lo, hi = float(q[:, 1].min()), float(q[:, 1].max())
        s = lambda z: 2 * (np.clip(z, lo, hi) - lo) / (hi - lo) - 1
        A.append(np.polyval(np.polyfit(s(q[:, 1]), q[:, 0], 3), s(zs)))
    ed = np.array([edge17(float(z)) for z in zs])
    A[2] = np.minimum(A[2], ed - 5.0)
    A[1] = np.minimum(A[1], A[2] - 9.0)
    A[0] = np.minimum(A[0], A[1] - 12.0)
    A = [np.convolve(np.pad(a_, 7, mode='edge'), np.ones(15) / 15.0, mode='valid') for a_ in A]
    A[2] = np.minimum(A[2], ed - 2.0)
    FL17['z'] = zs; FL17['A'] = A
    MET['flow_err'] = [round(float(np.abs(np.interp(q[:, 1], zs, a_) - q[:, 0]).max()), 1) for q, a_ in zip(P, A)]
    MET['flow_az'] = [[round(float(x), 1) for x in q[:, 0]] for q in P]

def azb15(phi, al, z):
    """意図: 耳側から後ろは赤線の間をつなぎ、反対側の横は前回の流れを保つ。"""
    g = max(al, 0.0) / (0.5 * PI)
    wl = cl15(1 - (phi - 46.0) / 80.0, 0.0, 1.1)
    base_ = phi - wl * max(0.0, 54.0 - azl16(52.0, al)) + wav15(phi, al, z)
    if phi <= 120.0:
        return base_
    a_ = [float(np.interp(z, FL17['z'], q)) for q in FL17['A']]
    if phi <= PH17[0]:
        return base_ + (a_[0] - PH17[0]) * ((phi - 120.0) / (PH17[0] - 120.0)) ** 1.5
    e_ = brd15(al, z) + 360.0 + 4.0 * min(1.0, 4 * g)
    if phi > PE15:
        return e_ + (phi - PE15)
    return float(np.interp(phi, list(PH17) + [PE15], a_ + [e_]))

# ---- H15f: 耳のすぐ後ろの折れをなくす ----
# 意図: 後ろの2本は前回のまま。耳の後ろの縦線と、耳の際の線を足して4本にする。
RED17 = RED17[:2] + [
    [(460, 142), (428, 215), (398, 303), (387, 380), (385, 440), (385, 480), (393, 535), (416, 595), (446, 675)],
    [(545, 99), (490, 180), (455, 238), (432, 290), (420, 345), (405, 380), (403, 412), (408, 467), (422, 525), (450, 615), (475, 682)],
]
PH17 = (198.0, 214.0, 227.0, 238.0)

# 意図: 耳の上の縁を、赤線の丸みに合わせて立てる。
EZ16 = np.array([-0.16, -0.105, -0.0845, -0.0488, -0.0335, -0.0116, 0.0103, 0.0185, 0.0225, 0.0255, ZB15, ZB15 + 0.008])
EA16 = np.array([-85.0, -85.0, -88.0, -90.0, -100.5, -106.0, -105.5, -103.0, -100.0, -95.0, BE14, BE14 + 4.0])

def fit17():
    """意図: 赤線4本をなめらかにし、耳の際へ集まっても順番が入れ替わらないようにする。"""
    zs = np.linspace(chin - 0.08 * Hh, top + dtop(), 161)
    P = [np.array([inv17(*p) for p in line]) for line in RED17]
    A = []
    for q in P:
        lo, hi = float(q[:, 1].min()), float(q[:, 1].max())
        s = lambda z: 2 * (np.clip(z, lo, hi) - lo) / (hi - lo) - 1
        A.append(np.polyval(np.polyfit(s(q[:, 1]), q[:, 0], 3), s(zs)))
    ed = np.array([edge17(float(z)) for z in zs])
    gaps = (12.0, 6.0, 2.5)
    def order(k):
        A[3] = np.minimum(A[3], ed - 1.5 * k)
        for i in (2, 1, 0):
            A[i] = np.minimum(A[i], A[i + 1] - gaps[i] * k)
    order(1.0)
    for i in range(4):
        A[i] = np.convolve(np.pad(A[i], 7, mode='edge'), np.ones(15) / 15.0, mode='valid')
    order(0.6)
    FL17['z'] = zs; FL17['A'] = A
    MET['flow_err'] = [round(float(np.abs(np.interp(q[:, 1], zs, a_) - q[:, 0]).max()), 1) for q, a_ in zip(P, A)]
    MET['flow_az'] = [[round(float(x), 1) for x in q[:, 0]] for q in P]

# ---- H15h: こめかみの束を耳の後ろまで通す ----
NR18 = 52
DR18 = {}

def skin18(az, z):
    """意図: 耳を含む肌の外側の半径を測り、髪が浮かず、めり込まない位置を決める。"""
    if 'g' not in DR18:
        AZ = np.arange(-128.0, -57.9, 1.0); ZS = np.arange(-0.02, 0.0601, 0.0015)
        g = np.zeros((len(ZS), len(AZ)))
        for i, z_ in enumerate(ZS):
            q = np.array([cf, cl, z_]); c0 = Vector(to_world(q))
            for j, a_ in enumerate(AZ):
                th = math.radians(float(a_))
                o0 = Vector(to_world(q + 0.16 * np.array([math.cos(th), math.sin(th), 0.0])))
                hit = BVB.ray_cast(o0, (c0 - o0).normalized(), 0.16)
                if hit[0] is not None:
                    g[i, j] = 0.16 - hit[3]
        for f in (np.max, np.mean):
            for ax in (0, 1):
                n = g.shape[ax]
                p = np.pad(g, [(2, 2), (0, 0)] if ax == 0 else [(0, 0), (2, 2)], mode='edge')
                g = f(np.stack([np.take(p, range(s, s + n), axis=ax) for s in range(5)]), axis=0)
        DR18['g'] = g
    g = DR18['g']
    x = cl15(az + 128.0, 0.0, g.shape[1] - 1.001); y = cl15((z + 0.02) / 0.0015, 0.0, g.shape[0] - 1.001)
    j = int(x); i = int(y); fx = x - j; fy = y - i
    return float((g[i, j] * (1 - fx) + g[i, j + 1] * fx) * (1 - fy) + (g[i + 1, j] * (1 - fx) + g[i + 1, j + 1] * fx) * fy)

def sweep16():
    """意図: こめかみの髪を耳の上に沿わせ、毛先を後ろ髪の下へ隠す。"""
    B, C = SW16['B'], SW16['C']; nr, nc = NR18, 9
    V = []; Fc = []; G = []; S = []; W = []; FL = []
    for i in range(len(SE16) - 1):
        b0 = len(V); last = i == len(SE16) - 2
        mid = (SE16[i] + SE16[i + 1]) / 2; hw = (0.50 if last else 0.56) * (SE16[i + 1] - SE16[i])
        for r in range(nr):
            s = r / (nr - 1)
            for m in range(nc):
                x = -1 + 2 * m / (nc - 1); v = mid + hw * x
                az, z = B[r] + (C[r] - B[r]) * v
                az = float(az); z = float(z)
                th = math.radians(az); l = l_of_z(th, z)
                off = 0.005 + 0.002 * (1 - x * x) + (0.002 if i % 2 else 0.0) - 0.040 * max(v, 0.0) ** 3
                off -= 0.010 * (1 - sm(s / 0.10))
                off *= Hh
                p = base11(th, l, off)
                if az < -60.0:
                    rho = math.hypot(p[0] - cf, p[1] - cl)
                    near = skin18(az, float(p[2])) + 0.0048 + 0.0025 * cl15(1 - v, 0.0, 1.0)
                    rho += (near - rho) * sm((-az - 64.0) / 14.0) * sm(v / 0.7)
                    # 意図: 後ろ髪の縁より奥では、必ず後ろ髪の内側に入れる。
                    tl = sm((edge17(z) - 360.0 + 3.0 - az) / 5.0) * sm((-az - 84.0) / 8.0)
                    pt = base11(th, l, -0.016 * Hh); rt = math.hypot(pt[0] - cf, pt[1] - cl)
                    if rt > rho:
                        rt = rho + (rt - rho) * (1 - sm(v / 0.8))
                    rho += (rt - rho) * tl
                    p = np.array([cf + rho * math.cos(th), cl + rho * math.sin(th), p[2]])
                V.append(p); G.append(gap11(off)); S.append(-0.01 * x * x)
                ww = 0.0
                if last:
                    ww = 0.50 * sm(x + 0.1) * sm((s - 0.25) / 0.2) * (1 - sm((s - 0.85) / 0.1))
                W.append(ww)
                f_ = flow11(-30.0 - 40.0 * v, (0.20 + 0.75 * s) * Hh)
                FL.append(tuple(0.2 * k_ for k_ in f_))
        Fc += grid_faces(nr, nc, b0)
    return V, Fc, G, S, W, FL

def check18(objs):
    """意図: 毛先が見えていないか、下の縁が肌から浮いていないかを数で確かめる。"""
    o = [x for x in objs if x.name.startswith('h15_sweep')][0]
    P = np.array([list(v.co) for v in o.data.vertices]); n = NR18 * 9
    co_, po_ = join(objs)
    bv = BVHTree.FromPolygons([tuple(v) for v in co_], po_)
    tips = [P[i * n + (NR18 - 1) * 9 + m] for i in range(len(SE16) - 1) for m in range(9)]
    out = {}
    for yd in (0, 315, 270):
        y = math.radians(yd); d = Fv * math.cos(y) + Lv * math.sin(y); k = 0
        for p in tips:
            o0 = Vector(p + d * 0.5); hid = False
            for t_ in (bv, BVB):
                h_ = t_.ray_cast(o0, Vector(-d), 0.5)
                if h_[0] is not None and h_[3] < 0.4985:
                    hid = True
            k += 0 if hid else 1
        out['tip_open_%03d' % yd] = round(k / len(tips), 3)
    i0 = (len(SE16) - 2) * n
    ed = np.array([P[i0 + r * 9 + 8] for r in range(NR18)]); q = to_local(ed)
    az = np.degrees(np.arctan2(q[:, 1] - cl, q[:, 0] - cf)); D = []
    for p, a_ in zip(ed, az):
        if -88.0 < a_ < -55.0:
            h_ = seen18().find_nearest(Vector(p), 0.05)
            if h_[0] is not None:
                D.append(h_[3] * 1000)
    if D:
        out['edge_gap_mm'] = [round(float(np.median(D)), 1), round(float(max(D)), 1)]
    return out

# ---- H15i: 耳を手前に出し、髪を耳の裏へ通す ----
HOLD18 = {}
EM18 = {}

def maps18():
    """意図: 耳を含む外側と、耳を除いた頭の外側を別々に測り、髪をその間に通す。"""
    if 'raw' in EM18:
        return EM18
    bvv_ = seen18()
    AZ = np.arange(-128.0, -33.9, 1.0); ZS = np.arange(-0.02, 0.0901, 0.0015)
    old_ = np.zeros((len(ZS), len(AZ)))
    raw = np.zeros((len(ZS), len(AZ)))
    for i, z_ in enumerate(ZS):
        q = np.array([cf, cl, z_]); c0 = Vector(to_world(q))
        for j, a_ in enumerate(AZ):
            th = math.radians(float(a_))
            o0 = Vector(to_world(q + 0.16 * np.array([math.cos(th), math.sin(th), 0.0])))
            hit = bvv_.ray_cast(o0, (c0 - o0).normalized(), 0.16)
            if hit[0] is not None:
                raw[i, j] = 0.16 - hit[3]
            h2_ = BVB.ray_cast(o0, (c0 - o0).normalized(), 0.16)
            if h2_[0] is not None:
                old_[i, j] = 0.16 - h2_[3]
    # 意図: 耳の後ろと前の肌を結び、耳がない時の頭の形を作る。
    rear = raw[:, 10:15].mean(axis=1); frnt = raw[:, 49:54].mean(axis=1)
    skl = raw.copy(); ear = np.zeros(raw.shape, bool)
    for j in range(15, 49):
        t = (j - 12) / 39.0; it_ = rear * (1 - t) + frnt * t
        ear[:, j] = (raw[:, j] - it_ > 0.003) & (ZS < 0.028)
        skl[:, j] = np.where(ear[:, j], it_, raw[:, j])
    g = skl.copy()
    for f in (np.max, np.mean):
        for ax in (0, 1):
            n = g.shape[ax]
            p = np.pad(g, [(2, 2), (0, 0)] if ax == 0 else [(0, 0), (2, 2)], mode='edge')
            g = f(np.stack([np.take(p, range(s, s + n), axis=ax) for s in range(5)]), axis=0)
    fit_ = skl.copy()
    for ax in (0, 1):
        n = fit_.shape[ax]
        p = np.pad(fit_, [(1, 1), (0, 0)] if ax == 0 else [(0, 0), (1, 1)], mode='edge')
        fit_ = np.mean(np.stack([np.take(p, range(s, s + n), axis=ax) for s in range(3)]), axis=0)
    ks_ = (ZS > 0.015) & (ZS < 0.035); sh_ = (old_ - raw)[ks_][:, 38:79] * 1000
    MET['hidden_shell_mm'] = [round(float(np.median(sh_)), 1), round(float(sh_.max()), 1)]
    EM18.update({'fit': fit_, 'raw': raw, 'skl': g, 'sharp': skl, 'ear': ear, 'AZ': AZ, 'ZS': ZS})
    return EM18

def at18(key, az, z):
    """意図: 測った表から、角度と高さの間の値をなめらかに取り出す。"""
    g = maps18()[key]
    x = cl15(az + 128.0, 0.0, g.shape[1] - 1.001); y = cl15((z + 0.02) / 0.0015, 0.0, g.shape[0] - 1.001)
    j = int(x); i = int(y); fx = x - j; fy = y - i
    return float((g[i, j] * (1 - fx) + g[i, j + 1] * fx) * (1 - fy) + (g[i + 1, j] * (1 - fx) + g[i + 1, j + 1] * fx) * fy)

def sweep16():
    """意図: こめかみの髪を耳の付け根で頭に寄せ、耳の裏から後ろ髪の下へ入れる。"""
    HOLD18.clear()
    B, C = SW16['B'], SW16['C']; nr, nc = NR18, 9
    V = []; Fc = []; G = []; S = []; W = []; FL = []
    for i in range(len(SE16) - 1):
        b0 = len(V); last = i == len(SE16) - 2
        mid = (SE16[i] + SE16[i + 1]) / 2; hw = (0.50 if last else 0.56) * (SE16[i + 1] - SE16[i])
        for r in range(nr):
            s = r / (nr - 1)
            for m in range(nc):
                x = -1 + 2 * m / (nc - 1); v = mid + hw * x
                az, z = B[r] + (C[r] - B[r]) * v
                az = float(az); z = float(z)
                th = math.radians(az); l = l_of_z(th, z)
                off = 0.005 + 0.002 * (1 - x * x) + (0.002 if i % 2 else 0.0) - 0.040 * max(v, 0.0) ** 3
                off -= 0.010 * (1 - sm(s / 0.10))
                off *= Hh
                p = base11(th, l, off)
                if az < -38.0:
                    rho = math.hypot(p[0] - cf, p[1] - cl); pz = float(p[2])
                    # 意図: 下の縁ほど肌に付け、上へ丸くふくらませて編み込みにつなぐ。
                    kf = sm((v - 0.5) / 0.4); sk = at18('skl', az, pz) * (1 - kf) + at18('fit', az, pz) * kf
                    near = sk + 0.0015 + 0.0060 * cl15(1 - v, 0.0, 1.0) ** 0.6
                    vw = 0.70 - 0.30 * sm((-az - 70.0) / 14.0)
                    hz = 1 - sm((pz - 0.040) / 0.018)
                    rho += (near - rho) * sm((-az - 38.0) / 14.0) * sm(v / vw) * hz
                    tl = sm((edge17(z) - 360.0 + 3.0 - az) / 5.0) * sm((-az - 84.0) / 8.0)
                    pt = base11(th, l, -0.016 * Hh); rt = math.hypot(pt[0] - cf, pt[1] - cl)
                    if rt > rho:
                        rt = rho + (rt - rho) * (1 - sm(v / 0.8))
                    rho += (rt - rho) * tl
                    rho = max(rho, sk + 0.0012) if pz < 0.08 else rho
                    # 意図: 耳がある所では、必ず耳の外側の面より奥に置く。
                    oe = at18('raw', az, pz); ex = oe - at18('sharp', az, pz)
                    rho -= sm((ex - 0.003) / 0.003) * max(0.0, rho - (oe - 0.003))
                    p = np.array([cf + rho * math.cos(th), cl + rho * math.sin(th), pz])
                    HOLD18[('h15_sweep', len(V))] = sm((-az - 38.0) / 10.0) * sm((v + 0.02) / 0.35) * hz
                V.append(p); G.append(gap11(off)); S.append(-0.01 * x * x)
                ww = 0.0
                if last:
                    ww = 0.50 * sm(x + 0.1) * sm((s - 0.25) / 0.2) * (1 - sm((s - 0.85) / 0.1))
                W.append(ww)
                f_ = flow11(-30.0 - 40.0 * v, (0.20 + 0.75 * s) * Hh)
                FL.append(tuple(0.2 * k_ for k_ in f_))
        Fc += grid_faces(nr, nc, b0)
    return V, Fc, G, S, W, FL

def earline18():
    """意図: 耳の上半分が、真横から髪に隠れず見えているかを数で確かめる。"""
    M = maps18(); P = []
    for i, z_ in enumerate(M['ZS']):
        for j, a_ in enumerate(M['AZ']):
            if z_ > 0.0 and M['ear'][i, j] and M['raw'][i, j] - M['sharp'][i, j] > 0.005:
                th = math.radians(float(a_)); r_ = M['raw'][i, j]
                P.append([cf + r_ * math.cos(th), cl + r_ * math.sin(th), float(z_)])
    if not P:
        return {'n': 0}
    P = np.array(P)
    return {'n': len(P), 'ear_top_z': round(float(P[:, 2].max()), 4), 'red_top_z': 0.0219,
            'upper_open': openrate(to_world(P), [-Lv] * len(P))}

# ---- H15j: 見えている肌だけを測り、こめかみの縁を肌に付ける ----
def seen18():
    """意図: 透明にした生え際の面を除き、髪が見えない面の上に浮かないようにする。"""
    if 'bv' not in EM18:
        cs = []; ps = []; k = 0
        for o in BODY:
            hid = {i for i, m_ in enumerate(o.data.materials) if m_ == M_HIDE}
            c_, p_ = world_mesh(o)
            ps += [tuple(i + k for i in vs) for vs, p in zip(p_, o.data.polygons) if p.material_index not in hid]
            cs.append(c_); k += len(c_)
        EM18['bv'] = BVHTree.FromPolygons([tuple(v) for v in np.concatenate(cs)], ps)
    return EM18['bv']

# ---- H15k: こめかみの束を1枚のなめらかな面にならす ----
def calm18(A):
    """意図: 上の縁と下の縁の間をなめらかにつなぎ、肌へ寄せた時のへこみとふくらみをなくす。"""
    B, C = SW16['B'], SW16['C']; nr, nc = NR18, 9; ns = len(SE16) - 1
    vg = np.linspace(-0.07, 1.0, 37); nv = len(vg)
    def ref(r, v):
        az, z = B[r] + (C[r] - B[r]) * v
        az = float(az); z = float(z); th = math.radians(az)
        p = base11(th, l_of_z(th, z), 0.0)
        return az, z, th, math.hypot(p[0] - cf, p[1] - cl), float(p[2])
    vs = []
    for i in range(ns):
        mid = (SE16[i] + SE16[i + 1]) / 2; hw = (0.50 if i == ns - 1 else 0.56) * (SE16[i + 1] - SE16[i])
        vs.append([mid + hw * (-1 + 2 * m / (nc - 1)) for m in range(nc)])
    # 意図: 髪の基準の形からのずれだけをならし、頭の丸みは残す。
    D = np.zeros((nr, nv)); Z = np.zeros((nr, nv)); RF = {}
    for r in range(nr):
        rec = []
        for i in range(ns):
            for m in range(nc):
                k = (i * nr + r) * nc + m; f = ref(r, vs[i][m]); RF[k] = f
                rec.append((vs[i][m], math.hypot(A[k][0] - cf, A[k][1] - cl) - f[3], A[k][2] - f[4]))
        rec = np.array(sorted(rec))
        D[r] = np.interp(vg, rec[:, 0], rec[:, 1]); Z[r] = np.interp(vg, rec[:, 0], rec[:, 2])
    grid = [[ref(r, float(v)) for v in vg] for r in range(nr)]
    TL = np.array([[sm((edge17(g[1]) - 360.0 + 3.0 - g[0]) / 5.0) * sm((-g[0] - 84.0) / 8.0) for g in row] for row in grid])
    pin = np.zeros((nr, nv), bool); pin[:6] = True; pin[-1] = True; pin |= TL > 0.5
    big = 1.0
    def relax(X, lo, hi):
        X = X.copy()
        for c_ in (0, nv - 1):
            for _ in range(40):
                q = X[:, c_].copy(); q[1:-1] = 0.25 * X[:-2, c_] + 0.5 * X[1:-1, c_] + 0.25 * X[2:, c_]
                X[:, c_] = np.where(pin[:, c_], X[:, c_], np.minimum(np.maximum(q, lo[:, c_]), hi[:, c_]))
        fr_ = ~pin[1:-1, 1:-1]
        for _ in range(1500):
            q = 0.25 * (X[:-2, 1:-1] + X[2:, 1:-1] + X[1:-1, :-2] + X[1:-1, 2:])
            q = np.minimum(np.maximum(q, lo[1:-1, 1:-1]), hi[1:-1, 1:-1])
            X[1:-1, 1:-1] = np.where(fr_, q, X[1:-1, 1:-1])
        for _ in range(2):
            p = np.pad(X, 1, mode='edge')
            q = 0.5 * p[1:-1, 1:-1] + 0.125 * (p[:-2, 1:-1] + p[2:, 1:-1] + p[1:-1, :-2] + p[1:-1, 2:])
            X = np.minimum(np.maximum(q, lo), hi)
        return X
    Z2 = relax(Z, np.full(Z.shape, -big), np.full(Z.shape, big))
    LO = np.zeros(D.shape); HI = np.zeros(D.shape)
    for r in range(nr):
        for j in range(nv):
            az, z, th, rb, pz = grid[r][j]; v = float(vg[j]); now = float(D[r, j]); zz = pz + float(Z2[r, j])
            sk = at18('skl', az, zz) + 0.0012 - rb
            far = max(sm((az + 44.0) / 6.0), sm((zz - 0.075) / 0.012))
            lo_ = sk + (now - sk) * far
            hi_ = now + 0.0002 + 0.03 * (1 - sm((v - 0.72) / 0.20))
            hi_ = min(hi_, now + 0.03 * (1 - sm(TL[r, j] / 0.5)))
            oe = at18('raw', az, zz)
            if zz < 0.03 and az < -60.0 and oe - at18('sharp', az, zz) > 0.0045:
                hi_ = min(hi_, oe - 0.003 - rb)
            LO[r, j] = min(lo_, hi_); HI[r, j] = hi_
    D2 = relax(D, LO, HI)
    def rip(X):
        a_ = np.abs(X[4:] - 2 * X[2:-2] + X[:-4])[6:38]; b_ = np.abs(X[:, 8:] - 2 * X[:, 4:-4] + X[:, :-8])[8:44]
        return [round(float(np.percentile(q, 95)) * 1000, 2) for q in (a_, b_)]
    MET['calm_mm'] = {'before': rip(D), 'after': rip(D2)}
    out = A.copy()
    for i in range(ns):
        for r in range(nr):
            for m in range(nc):
                k = (i * nr + r) * nc + m; v = vs[i][m]; x = -1 + 2 * m / (nc - 1); f = RF[k]
                det = (0.0006 * (1 - x * x) + 0.0004 * (i % 2)) * (1 - sm((v - 0.8) / 0.2))
                rho = f[3] + float(np.interp(v, vg, D2[r])) + det
                out[k] = [cf + rho * math.cos(f[2]), cl + rho * math.sin(f[2]), f[4] + float(np.interp(v, vg, Z2[r]))]
                HOLD18[('h15_sweep', k)] = 1.0
    return out

# ---- H15l: 下地の突き抜けと、耳の前の継ぎ目を隠す ----
def tuck18(objs):
    """意図: こめかみの髪の真下にある下地を奥へ沈め、下地の縁が表へ出ないようにする。"""
    cap = [o for o in objs if o.name.startswith('h15_cap')][0]
    swp = [o for o in objs if o.name.startswith('h15_sweep')][0]
    bv = BVHTree.FromPolygons([tuple(v.co) for v in swp.data.vertices], [tuple(p.vertices) for p in swp.data.polygons])
    P = to_local(np.array([list(v.co) for v in cap.data.vertices])); c0 = Vector(to_world(CC)); mv = []
    for i, q in enumerate(P):
        d = q - CC; r = float(np.linalg.norm(d))
        if r < 1e-6 or q[1] > cl:
            continue
        d = d / r; o0 = Vector(to_world(CC + d * 0.3))
        hit = bv.ray_cast(o0, (c0 - o0).normalized(), 0.3)
        if hit[0] is None:
            continue
        lim_ = 0.3 - hit[3] - 0.003
        if r > lim_:
            cap.data.vertices[i].co = Vector(to_world(CC + d * lim_)); mv.append((r - lim_) * 1000)
    cap.data.update()
    MET['cap_tuck'] = {'moved': len(mv), 'max_mm': round(max(mv), 1) if mv else 0.0,
                       'was_outside': sum(1 for x in mv if x > 3.0)}

def patch18():
    """意図: 素体の継ぎ目の奥に肌色の面を置き、細い線が見えないようにする。"""
    M = maps18(); R = np.minimum(M['raw'], M['sharp']); p = np.pad(R, 1, mode='edge'); n0, n1 = R.shape
    R = np.median(np.stack([p[a_:a_ + n0, b_:b_ + n1] for a_ in range(3) for b_ in range(3)]), axis=0) - 0.001
    zi = [i for i, z_ in enumerate(M['ZS']) if -0.010 <= z_ <= 0.028]
    ai = [j for j, a_ in enumerate(M['AZ']) if -91.0 <= a_ <= -62.0]
    V = []
    for i in zi:
        for j in ai:
            th = math.radians(float(M['AZ'][j])); r_ = float(R[i, j])
            V.append([cf + r_ * math.cos(th), cl + r_ * math.sin(th), float(M['ZS'][i])])
    me = bpy.data.meshes.new('h15_skinpatch')
    me.from_pydata([tuple(float(c_) for c_ in v) for v in to_world(np.array(V))], [], grid_faces(len(zi), len(ai), 0))
    me.update()
    m = line_mat(tuple(srgb2lin(v) for v in (0.99, 0.91, 0.86))); m.use_backface_culling = False
    me.materials.append(m)
    sc.collection.objects.link(bpy.data.objects.new('h15_skinpatch', me))

def show18(objs):
    """意図: こめかみの髪の手前に、どの部品が出ているかを向きごとに数える。"""
    swp = [o for o in objs if o.name.startswith('h15_sweep')][0]
    T = []
    for o in objs:
        c_, p_ = world_mesh(o)
        T.append((o.name, BVHTree.FromPolygons([tuple(v) for v in c_], p_)))
    P = [np.array(list(swp.data.vertices[(i * NR18 + r) * 9 + m].co))
         for i in range(len(SE16) - 1) for r in range(6, 40) for m in range(1, 8)]
    out = {}
    for yd in (0, 315, 270):
        y = math.radians(yd); d = Fv * math.cos(y) + Lv * math.sin(y); cnt = {}
        for p in P:
            o0 = Vector(p + d * 0.5); best = (9.0, 'none')
            for nm, t_ in T:
                h_ = t_.ray_cast(o0, Vector(-d), 0.6)
                if h_[0] is not None and h_[3] < best[0]:
                    best = (h_[3], nm)
            cnt[best[1]] = cnt.get(best[1], 0) + 1
        out[str(yd)] = cnt
    return out

# ---- H17: H15l を土台に、前髪・波・裾だけを変える ----
ON17 = {'on': False}

wav_old17 = wav15
def wav15(phi, al, z):
    """意図: 横と後ろの波だけを弱め、流れの向きは変えない。"""
    return (0.25 if ON17['on'] else 1.0) * wav_old17(phi, al, z)

ztf_old17 = ztf15
def ztf15(thd):
    """意図: 前髪の中央は目の上に置き、両端へ向かって少しずつ長くする。"""
    if not ON17['on']:
        return ztf_old17(thd)
    d_ = 0.018 * sm((abs(thd) - 6.0) / 28.0)
    if thd < 0:
        e_ = sm((-thd - 34.0) / 10.0)
        return Hh * (0.056 - d_ * (1 - e_) - 0.07 * e_)
    return Hh * (0.056 - d_ - 0.35 * sm((thd - 30.0) / 22.0))

if len(FR16) != 10:
    raise RuntimeError('H17 stop: bang_rows %d' % len(FR16))
# 意図: 両端の束は H15l のまま残し、間の切れ込みだけを浅くする。
FR17 = [
    FR16[0],
    (-0.004, 0.10, 0.024, 0.42, -1.2),
    (0.004, 0.11, 0.028, 0.46, -1.2),
    (-0.002, 0.09, 0.022, 0.42, -0.8),
    (0.012, 0.12, 0.030, 0.50, 1.2),
    (0.000, 0.08, 0.020, 0.40, 0.8),
    (0.010, 0.12, 0.030, 0.48, 1.5),
    (0.002, 0.10, 0.024, 0.42, 1.2),
    tuple((a_ + b_) / 2 for a_, b_ in zip(FR16[8], (0.003, 0.08, 0.014, 0.22, 0.8))),
    FR16[9],
]

# ---- H18: 編み込みを髪の表面に乗せる ----
ON18 = {'on': False, 'lift': None}
TS18 = np.linspace(0, 1, 81)

def tree18(o):
    return BVHTree.FromPolygons([tuple(v.co) for v in o.data.vertices], [tuple(p.vertices) for p in o.data.polygons])

braidpt_old18 = braidpt14
def braidpt14(t):
    """意図: 元の線は変えず、髪に埋もれる分だけ外へ持ち上げる。"""
    p, n = braidpt_old18(t)
    if ON18['lift'] is None:
        return p, n
    d = p - CC; d = d / np.linalg.norm(d)
    return p + d * float(np.interp(t, TS18, ON18['lift'])), n

tuck_old18 = tuck18
def tuck18(objs):
    """意図: 編み込みを作る直前に、その下の髪の高さを外から測る。"""
    tuck_old18(objs)
    ON18['lift'] = None
    if not ON18['on']:
        return
    T = [tree18(o) for o in objs]; c0 = Vector(to_world(CC)); need = []
    for t in TS18:
        p, n = braidpt_old18(float(t))
        tg = braidpt_old18(min(float(t) + 0.01, 1.0))[0] - braidpt_old18(max(float(t) - 0.01, 0.0))[0]
        b = np.cross(n, tg); b = b / np.linalg.norm(b)
        r = float(np.linalg.norm(p - CC)); hs = []
        for k in (-0.004, 0.0, 0.004):
            d = p + b * k - CC; d = d / np.linalg.norm(d)
            o0 = Vector(to_world(CC + d * 0.3)); v_ = (c0 - o0).normalized()
            q_ = [t_.ray_cast(o0, v_, 0.3) for t_ in T]
            q_ = [0.3 - h_[3] for h_ in q_ if h_[0] is not None]
            if q_:
                hs.append(max(q_))
        rest = 0.0008
        need.append(max(0.0, sum(hs) / len(hs) + rest - r) if hs else 0.0)
    a_ = np.pad(np.array(need), 3, mode='edge')
    a_ = np.array([a_[i:i + 7].mean() for i in range(len(TS18))])
    k_ = np.exp(-0.5 * (np.arange(-6, 7) / 2.5) ** 2); k_ = k_ / k_.sum()
    a_ = np.convolve(np.pad(a_, 6, mode='edge'), k_, mode='valid')
    a_ = a_ * np.array([sm(float(t) / 0.08) for t in TS18])
    ON18['lift'] = a_
    MET['h18_lift_mm'] = [round(float(x) * 1000, 1) for x in a_[::10]]

# ---- H19: こめかみの髪を1枚のゆるい曲面にする ----
ON19 = {'on': False}
calm_old19 = calm18

def ss19(x):
    x = np.clip(x, 0.0, 1.0)
    return x * x * (3 - 2 * x)

def calm18(A):
    """意図: 頭の形の凹凸ごとならし、下の縁と耳の裏だけは前の位置を守る。"""
    out = calm_old19(A)
    if not ON19['on']:
        return out
    nr, nc = NR18, 9; ns = len(SE16) - 1
    vg = np.linspace(-0.07, 1.0, 37); nv = len(vg)
    vs = []
    for i in range(ns):
        mid = (SE16[i] + SE16[i + 1]) / 2; hw = (0.50 if i == ns - 1 else 0.56) * (SE16[i + 1] - SE16[i])
        vs.append([mid + hw * (-1 + 2 * m / (nc - 1)) for m in range(nc)])
    P = np.zeros((nr, nv, 3))
    for r in range(nr):
        rec = np.array(sorted([vs[i][m]] + [float(c_) for c_ in out[(i * nr + r) * nc + m]] for i in range(ns) for m in range(nc)))
        for c_ in range(3):
            P[r, :, c_] = np.interp(vg, rec[:, 0], rec[:, 1 + c_])
    Q = P - CC; R0 = np.linalg.norm(Q, axis=2)
    a_ = (np.degrees(np.arctan2(Q[..., 1], Q[..., 0])) + 60.0) / 40.0
    e_ = (np.degrees(np.arcsin(np.clip(Q[..., 2] / R0, -1, 1))) - 25.0) / 40.0
    X = np.stack([a_ ** i * e_ ** j for i in range(4) for j in range(4 - i)], axis=2).reshape(nr * nv, -1)
    LO = np.zeros((nr, nv)); HI = R0 + 0.006; TL = np.zeros((nr, nv))
    for r in range(nr):
        for j in range(nv):
            p = P[r, j]; z = float(p[2]); rho = max(math.hypot(p[0] - cf, p[1] - cl), 1e-6)
            az = math.degrees(math.atan2(p[1] - cl, p[0] - cf))
            TL[r, j] = sm((edge17(z) - 360.0 + 3.0 - az) / 5.0) * sm((-az - 84.0) / 8.0)
            if z < 0.085 and az < -34.0:
                LO[r, j] = min(R0[r, j], R0[r, j] * (at18('skl', az, z) + 0.0014) / rho)
            oe = at18('raw', az, z)
            if z < 0.03 and az < -60.0 and oe - at18('sharp', az, z) > 0.0045:
                HI[r, j] = max(R0[r, j], min(HI[r, j], R0[r, j] * (oe - 0.003) / rho))
    V_ = np.repeat(vg[None, :], nr, axis=0); S_ = np.repeat(np.linspace(0, 1, nr)[:, None], nv, axis=1)
    wt = (0.02 + (1 - TL)) * (1 + 3 * (V_ > 0.9) + 1.0 * (V_ < 0.1))
    act = np.zeros((nr, nv), bool)
    for _ in range(15):
        w = np.where(act, 6.0, wt).ravel(); y = np.where(act, LO + 0.0003, R0).ravel()
        co = np.linalg.lstsq(X * w[:, None], y * w, rcond=None)[0]
        F0 = (X @ co).reshape(nr, nv); bad = (F0 < LO) & (TL < 0.5) & ~act
        if not bad.any():
            break
        act |= bad
    # 意図: 両端のずれは広い幅で吸収し、途中に折れを作らない。
    E = R0 - F0
    F = F0 + E[:, :1] * (1 - ss19((V_ + 0.07) / 0.45)) + E[:, -1:] * ss19((V_ - 0.45) / 0.55)
    keep = ss19((S_ - 0.04) / 0.20) * (1 - ss19(TL / 0.5))
    F = R0 + (F - R0) * keep
    F = np.minimum(np.maximum(F, LO), HI)
    for _ in range(12):
        q = F.copy()
        q[1:-1, 1:-1] = 0.5 * F[1:-1, 1:-1] + 0.125 * (F[:-2, 1:-1] + F[2:, 1:-1] + F[1:-1, :-2] + F[1:-1, 2:])
        F = np.minimum(np.maximum(F + (q - F) * keep, LO), HI)
    see = (keep > 0.8) & (V_ > 0.15) & (V_ < 0.85)
    p95 = lambda x: round(float(np.percentile(np.abs(x[see]), 95)) * 1000, 2) if see.any() else None
    MET['h19_smooth_mm'] = {'before': p95(R0 - F0), 'after': p95(F - F0), 'max_move': round(float(np.abs(F - R0).max()) * 1000, 2), 'on_skin': int((act & see).sum())}
    new = out.copy()
    for i in range(ns):
        for r in range(nr):
            for m in range(nc):
                k = (i * nr + r) * nc + m; v = vs[i][m]; x = -1 + 2 * m / (nc - 1)
                d = out[k] - CC; r0 = float(np.linalg.norm(d))
                det = (0.0005 * (1 - x * x) + 0.0004 * (i % 2)) * (1 - sm((v - 0.8) / 0.2))
                goal = float(np.interp(v, vg, F[r])) + det
                kk = float(np.interp(v, vg, keep[r]))
                new[k] = CC + d / r0 * (r0 + (goal - r0) * kk)
    return new

NR15, MC15 = 40, 9

def locks15(ed, seed, front, under):
    """意図: 束を頭頂から毛先まで1本で作り、途中の段差をなくす。毛先だけを分けて内へ巻く。"""
    rng = np.random.default_rng(seed); n = len(ed) - 1
    warp = azf15 if front else azb15
    V = []; Fc = []; G = []; S = []; W = []; FL = []
    for i in range(n):
        b0 = len(V)
        mid = (ed[i] + ed[i + 1]) / 2; hw = 0.56 * (ed[i + 1] - ed[i])
        if front:
            sg = cl15((mid + 12.0) / 25.0, -1.0, 1.0); lean = sg * rng.uniform(1.5, 3.2)
            sp = rng.uniform(0.08, 0.17); jit = rng.uniform(0.0, 0.022); cutk = 0.025; tap = 0.58
        else:
            sg = cl15((mid - 180.0) / 40.0, -1.0, 1.0); lean = sg * rng.uniform(1.5, 3.5)
            k17 = ON17["on"]; sp = rng.uniform(0.06, 0.12) if k17 else rng.uniform(0.10, 0.22); jit = rng.uniform(0.0, 0.008 if k17 else 0.020); cutk = 0.014 if k17 else 0.040; tap = 0.22 if k17 else 0.50
        if under:
            lean = 0.0; jit = 0.012; cutk = 0.025; tap = 0.30
        dz = 0.0
        if front:
            dz, sp, cutk, tap, lean = FR16[i]; jit = 0.0
        ck = 1.0 if under else rng.uniform(0.95, 1.05)
        ax = 0.5 * sg
        lift = (0.002 if i % 2 else 0.006) + (0.008 if front else 0.0)
        first = (not front) and (not under) and i == 0
        last = (not front) and (not under) and i == n - 1
        col = []
        for m in range(MC15):
            x = -1 + 2 * m / (MC15 - 1); phi0 = mid + hw * x
            zg = 0.06 * Hh if front else chin
            alg = math.asin(cl15((zg - ZW14) / CW14, 0.0, 0.98))
            at = warp(phi0, alg, zg); tht = math.radians(at)
            lt = l_of_z(tht, ztf15(at) - dz * Hh if front else tipz(at))
            cut = cutk * ((x - ax) / (1 + abs(ax))) ** 2
            l0 = lt - 0.50 * Hh if under else 0.0015
            if front:
                l0 = len1(tht)[0] * (1 - root16(phi0) / (0.5 * PI)) + 0.0015
            col.append((x, phi0, lt, len1(tht)[0], l0, lt - (jit + cut) * Hh))
        for r in range(NR15):
            t = r / (NR15 - 1); p_ = 1 - (1 - t) ** 1.5
            for x, phi0, lt, L1t, l0, l1 in col:
                l = l0 + (l1 - l0) * p_
                td = max((lt - l) / Hh, 0.0); q = max(1 - td / sp, 0.0)
                phi = mid + lean * q ** 1.5 + hw * (1 - tap * q ** 1.8) * x
                if l <= L1t:
                    al = 0.5 * PI * (1 - l / L1t); z = ZW14 + CW14 * math.sin(al)
                else:
                    al = 0.0; z = ZW14 - (l - L1t)
                az = warp(phi, al, z)
                if first:
                    az -= 4.0 * (1 - x) / 2 * sm(1 - td / 0.5)
                th = math.radians(az); L1 = len1(th)[0]
                lp = L1 * (1 - al / (0.5 * PI)) if al > 0 else L1 + ZW14 - z
                if under:
                    off = -0.014 * Hh
                else:
                    qb = sm(1 - td / 0.5)
                    off = Hh * (lift + qb * (0.010 * (1 - x * x) - 0.004 * x ** 4))
                    if front:
                        off -= 0.012 * Hh * (1 - sm(p_ / 0.12))
                if front:
                    cu = 0.035 * Hh * q ** 2 + 0.17 * Hh * max(1 - ((z - chin) / Hh + 0.06) / 0.32, 0.0) ** 2
                else:
                    cu = 0.17 * Hh * ck * max(1 - td / 0.32, 0.0) ** 2
                V.append(base11(th, lp, off - cu)); G.append(gap11(off))
                S.append(-0.08 if under else -0.04 * q * x * x)
                ww = 0.0 if under else (0.45 if front else 0.55) * sm((q - 0.2) / 0.6)
                if first or last:
                    ww = max(ww, 0.55 * sm((0.35 - al) / 0.3))
                W.append(ww); FL.append(flow11(phi0, l))
        Fc += grid_faces(NR15, MC15, b0)
    return V, Fc, G, S, W, FL

def build():
    """意図: 前髪は1層だけ。奥の短い層は作らず、内側が四角く見えないようにする。"""
    PARTS12.clear(); FLOW.clear(); objs = []
    def part(name, data, mat, strips, wrap=False, **kw):
        o = finalize11(name, data, mat, **kw)
        fl_ = np.array(FLOW, float); FLOW.clear(); k = 0
        for s in strips:
            nr, nc = s['n']; s['base'] = k
            if len(fl_):
                g = fl_[k:k + nr * nc].reshape(nr, nc, 2)
                s['th'] = g[0, :, 0].copy(); s['L'] = g[:, :, 1].copy()
            k += nr * nc
        PARTS12.append((o, strips, wrap)); objs.append(o)
    def rows_(kind, ed, y0, h, id0):
        n = len(ed) - 1; w_ = AT12 // n
        return [{'kind': kind, 'n': (NR15, MC15), 'row': (0, 0, 0, 0, 0, 0, 1.0), 'id': id0 + i,
                 'rect': (i * w_, y0, w_, h)} for i in range(n)]
    es = edges14(46.0, PE15, 21, 61); eu = under14(es); fs = FE16; fit16(); fit17()
    part('h15_cap', cap15(), M_OUT, [{'kind': 'cap', 'n': (48, 240), 'rect': (2560, 0, 1536, 512)}], wrap=True)
    part('h15_under', locks15(eu, 72, False, True), M_OUT, rows_('side', eu, 1536, 1024, 200))
    part('h15_side', locks15(es, 71, False, False), M_OUT, rows_('side', es, 2560, 1536, 0))
    part('h15_bangs', locks15(fs, 73, True, False), M_OUT, rows_('front', fs, 512, 1024, 100))
    part('h15_sweep', sweep16(), M_OUT,
         [{'kind': 'front', 'n': (NR18, 9), 'row': (0, 0, 0, 0, 0, 0, 1.0), 'id': 400 + i,
           'rect': (i * 500, 0, 500, 512)} for i in range(len(SE16) - 1)])
    tuck18(objs)
    part('h15_braid', braid11(), M_BR,
         [{'kind': 'braid', 'n': (170, 10), 'id': i, 'rect': (2048 + i * 128, 0, 128, 512)} for i in range(3)],
         wrap=True, solid=False, recalc=True)
    objs.append(clip14())
    return objs

def wave15(objs):
    """意図: 横と後ろの輪郭のへこみを mm で測り、波打ちを目だけで判断しない。"""
    L = to_local(join(objs)[0]); out = {}
    zs = np.arange(chin + 0.05 * Hh, top - 0.01, 0.005)
    for nm, v in (('left', L[:, 1] - cl), ('back', cf - L[:, 0])):
        R = []
        for z in zs:
            k = np.abs(L[:, 2] - z) < 0.004
            R.append(float(v[k].max()) if k.any() else 0.0)
        worst = 0.0
        for i in range(1, len(zs) - 1):
            for a_ in range(i):
                for b_ in range(i + 1, len(zs)):
                    worst = max(worst, R[a_] + (R[b_] - R[a_]) * (i - a_) / (b_ - a_) - R[i])
        out[nm] = round(worst * 1000, 2)
    return out

def sv(x):
    """意図: 配列用のなめらかな段差。"""
    x = np.clip(x, 0.0, 1.0)
    return x * x * (3 - 2 * x)

def setuv12(o, strips, wrap):
    """意図: 束ごとに UV の短冊へ開く。1周する部品は、継ぎ目で UV が逆走しないようにする。"""
    me = o.data
    uv = me.uv_layers.new(name='UVMap')
    buf = np.zeros((len(me.loops), 2), np.float32)
    starts = np.array([s['base'] for s in strips])
    for p in me.polygons:
        li = list(p.loop_indices); vs = [me.loops[i].vertex_index for i in li]
        s = strips[int(np.searchsorted(starts, min(vs), side='right')) - 1]
        nr, nc = s['n']; cc = nc if wrap else nc - 1
        ks = [v - s['base'] for v in vs]
        js = [k % nc for k in ks if k < nr * nc]
        turn = wrap and max(js) - min(js) > nc / 2
        fix = lambda j: j + nc if turn and j < nc / 2 else j
        mean = sum(fix(j) for j in js) / len(js)
        x0, y0, w, h = s['rect']
        for i, k in zip(li, ks):
            if k < nr * nc:
                j = fix(k % nc); t = (k // nc) / (nr - 1)
            else:
                j = mean; t = 0.0
            buf[i, 0] = (x0 + PAD12 + j / cc * (w - 2 * PAD12)) / AT12
            buf[i, 1] = (y0 + PAD12 + (1 - t) * (h - 2 * PAD12)) / AT12
    uv.data.foreach_set('uv', buf.ravel())

def vn12(an, v, nu, seed):
    """意図: 頭を1周してもつながる濃淡の揺らぎ。毛の流れの向きには長く、横には細かくする。"""
    T_ = np.random.default_rng(seed).random((32, nu))
    p = (an / 360.0 % 1.0) * nu; i = np.floor(p).astype(int); f = p - i; f = f * f * (3 - 2 * f)
    j = np.floor(v).astype(int); g = v - j; g = g * g * (3 - 2 * g)
    i0 = i % nu; i1 = (i + 1) % nu; j0 = j % 32; j1 = (j + 1) % 32
    return (T_[j0, i0] * (1 - f) + T_[j0, i1] * f) * (1 - g) + (T_[j1, i0] * (1 - f) + T_[j1, i1] * f) * g

def ring12():
    """意図: 輪は横長の片をゆるい波の上に並べ、輪として読めるようにする。後ろに小さなツヤは足さない。
    列: 中心の角度, 半分の幅(度), 頭頂からの長さ(Hh), 半分の厚み(Hh), 濃さ"""
    rng = np.random.default_rng(41); out = []; a_ = -180.0
    while a_ < 179.0:
        w = min(rng.uniform(9, 24), 180.0 - a_); c_ = a_ + w / 2
        if rng.random() > 0.10:
            wave = 0.020 * math.sin(math.radians(3 * c_ + 40.0))
            out.append((c_, w * 0.48, 0.50 + wave + rng.uniform(-0.010, 0.010), rng.uniform(0.024, 0.048), 1.0))
        a_ += w
    for _ in range(7):
        out.append((rng.uniform(-60, 60), rng.uniform(1.5, 3.0), 0.50 + rng.uniform(0.09, 0.14), rng.uniform(0.012, 0.025), 0.5))
    return out

def strokes12():
    """意図: 頭頂から裾まで通る線は作らず、先が細い短い線を2〜4本ずつ寄せる(スイカ縞の対策)。
    列: 角度, 流れ(度), 始まり(Hh), 長さ(Hh), 半分の幅(度), 濃さ"""
    rng = np.random.default_rng(43); out = []
    for _ in range(60):
        c0 = rng.uniform(-180, 180); dr = rng.uniform(-2.0, 2.0)
        if rng.random() < 0.4:
            st, ln = rng.uniform(0.20, 0.42), rng.uniform(0.18, 0.40)
        else:
            st, ln = rng.uniform(0.55, 1.00), rng.uniform(0.18, 0.42)
        for _ in range(int(rng.integers(2, 5))):
            of = rng.uniform(-2.6, 2.6)
            out.append((c0 + of, dr - 0.6 * of, st + rng.uniform(-0.05, 0.05), ln * rng.uniform(0.6, 1.1),
                        rng.uniform(0.16, 0.34), rng.uniform(0.25, 0.60)))
    return out

def maps12(s, u, t, wrap, RG, SK):
    """意図: 全部の短冊を同じ座標(角度と長さ)で描き、頭頂の面と束の境目で絵をつなげる。"""
    th, L = s['th'], s['L'] / Hh
    if wrap:
        th = np.append(th, th[0] + 360.0); L = np.hstack([L, L[:, :1]])
    nr, nc = L.shape
    p = u * (nc - 1); j = np.minimum(p.astype(int), nc - 2); fc = p - j
    q = t * (nr - 1); i = np.minimum(q.astype(int), nr - 2); fr = (q - i)[:, None]
    LC = L[:, j] * (1 - fc) + L[:, j + 1] * fc
    la = LC[i] * (1 - fr) + LC[i + 1] * fr
    an = th[j] * (1 - fc) + th[j + 1] * fc
    td = LC[-1][None, :] - la
    fade = sv((la - 0.12) / 0.20)
    tone = 0.09 * (vn12(an, la * 1.2, 28, 51) - 0.5) + 0.07 * fade * (vn12(an, la * 2.0, 110, 52) - 0.5)
    eg = (0.0 if s['kind'] == 'cap' else 0.20) * sv(1 - td / 0.24)
    gl = np.zeros_like(la); ln = np.zeros_like(la)
    zero = np.zeros((1, 1))
    j1 = 0.60 + 0.40 * vn12(an, zero, 300, 53)[0]; j2 = 0.45 + 0.55 * vn12(an, zero, 260, 54)[0]
    for c0, hw, lc, hl, al in RG:
        d = ((an - c0 + 180.0) % 360.0 - 180.0) / hw
        k = np.nonzero(np.abs(d) < 1)[0]
        if len(k) == 0:
            continue
        e = 1 - d[k] ** 2; m = lc + 0.010 * e; e = e ** 0.7
        x = la[:, k]
        g = np.clip(np.minimum(x - (m - hl * e * j1[k]), (m + 1.10 * hl * e * j2[k]) - x) / 0.008, 0, 1) * al
        gl[:, k] = np.maximum(gl[:, k], g)
    for a0, dr, st, le, w, al in SK:
        d0 = (an - a0 + 180.0) % 360.0 - 180.0
        k = np.nonzero(np.abs(d0) < abs(dr) + 1.6)[0]
        if len(k) == 0:
            continue
        x = la[:, k]; f = np.clip((x - st) / le, 0, 1)
        pr = (4 * f * (1 - f)) ** 0.7
        rf = np.maximum(np.sin(0.5 * PI * np.clip(x / 0.88, 0, 1)), 0.3)
        g = np.clip((w * pr - np.abs(d0[k] - dr * f) * rf) / 0.14 + 0.5, 0, 1) * np.minimum(pr * 2, 1) * al
        ln[:, k] = np.maximum(ln[:, k], g)
    if s['kind'] in ('side', 'front'):
        rng = np.random.default_rng(100 + s['id'])
        lo, hi = float(an.min()), float(an.max()); mid = (lo + hi) / 2
        for _ in range(int(rng.integers(2, 5))):
            mg = min(1.0, 0.25 * (hi - lo)); a0 = rng.uniform(lo + mg, hi - mg); le = rng.uniform(0.07, 0.26); w = rng.uniform(0.18, 0.38)
            dr = 0.10 * (mid - a0) + rng.uniform(-0.8, 0.8); al = rng.uniform(0.30, 0.60)
            f = np.clip(1 - td / le, 0, 1)
            g = np.clip((w * f ** 0.8 - np.abs(an[None, :] - a0 - dr * f)) / 0.14 + 0.5, 0, 1) * np.minimum(f * 3, 1) * al
            ln = np.maximum(ln, g)
        ax = np.abs(2 * u - 1)[None, :]; fd = sv((t - 0.3) / 0.3)[:, None]
        if s['row'][6] < 0.005:
            eg = np.maximum(eg, 0.60 * np.exp(-((1 - ax) / 0.12) ** 2) * fd)
        else:
            br = sv((vn12(an, la * 5.0, 60, 55) - 0.45) / 0.2)
            gl = np.maximum(gl, 0.12 * np.exp(-((ax - 0.88) / 0.05) ** 2) * fd * br)
    if True:
        gl = gl * 0.0
    return tone, eg, gl, ln * fade

def braidmap12(s, u, t):
    """意図: 三つ編みは、束が上に出る所だけにツヤを置いて、編み目を読みやすくする。"""
    ph = 2 * PI * (MET['braid_turns'] * t + s['id'] / 3.0)
    up = np.sin(2 * PI * u)[None, :]; hi = np.sin(2 * ph)[:, None]
    gl = np.clip((up - 0.60) / 0.15, 0, 1) * np.clip((hi - 0.45) / 0.25, 0, 1) * 0.8
    v = np.repeat((t * 7.0)[:, None], len(u), axis=1)
    ln = 0.45 * sv((vn12(u * 360.0, v, 16, 60 + s['id']) - 0.68) / 0.12)
    eg = 0.45 * np.clip(-hi, 0, 1) * np.ones((1, len(u)))
    return np.zeros_like(v), eg, gl, ln

def savepng12(arr, path):
    """意図: 絵は必ずファイルに残し、MToon の書き出しでも同じものを使う。"""
    im = bpy.data.images.new('tmp12', arr.shape[1], arr.shape[0], alpha=True)
    im.pixels.foreach_set(np.ascontiguousarray(arr, np.float32).ravel())
    im.filepath_raw = path; im.file_format = 'PNG'; im.save()
    bpy.data.images.remove(im)

def paint12():
    """意図: 明るい所の絵と影の絵を同じ模様から描き、影の中でも毛流れが途切れないようにする。"""
    l2s = lambda v: np.where(v <= 0.0031308, v * 12.92, 1.055 * np.maximum(v, 1e-9) ** (1 / 2.4) - 0.055)
    hc = np.array(HC); sh_ = np.array([0.70, 0.67, 0.74]); tw_ = np.array([1.0, 1.0, 0.8])
    white = np.array([0.985, 0.975, 0.985])
    LIT = np.ones((AT12, AT12, 4), np.float32); SHD = LIT.copy()
    LIT[..., :3] = l2s(hc); SHD[..., :3] = l2s(hc * sh_)
    RG, SK = ring12(), strokes12()
    for o, strips, wrap in PARTS12:
        setuv12(o, strips, wrap)
        for s in strips:
            x0, y0, w, h = s['rect']
            u = np.clip((np.arange(w) + 0.5 - PAD12) / (w - 2 * PAD12), 0, 1)
            t = 1 - np.clip((np.arange(h) + 0.5 - PAD12) / (h - 2 * PAD12), 0, 1)
            kc = {'inner': 0.80, 'braid': 0.93}.get(s['kind'], 1.0)
            bl = l2s(hc * kc); bs = l2s(hc * kc * sh_)
            CUR46['dark'] = 0.05 if s['kind'] == 'braid' else 0.0; tone, eg, gl, ln = braidmap12(s, u, t) if s['kind'] == 'braid' else maps12(s, u, t, wrap, RG, SK)
            tone, eg, gl, ln = (x[..., None] for x in (tone, eg, gl, ln))
            A = bl + tone * tw_ - CUR46['dark']
            A = A + (bs - A) * eg; A = A + (white - A) * gl * 0.78; A = A + (bl * 0.79 - A) * ln
            B = bs + 0.7 * tone * tw_ - 0.7 * CUR46['dark']
            B = B + (bs * 0.90 - B) * eg; B = B + (bl - B) * gl * 0.60; B = B + (bs * 0.80 - B) * ln
            LIT[y0:y0 + h, x0:x0 + w, :3] = np.clip(A, 0, 1)
            SHD[y0:y0 + h, x0:x0 + w, :3] = np.clip(B, 0, 1)
            if s['kind'] == 'cap':
                MET['gloss_cover_cap'] = round(float((gl > 0.5).mean()), 3)
    main_ = [r for r in RG if r[4] == 1.0]
    MET['ring_pieces'] = len(main_)
    MET['ring_len_minmax'] = [round(min(r[2] for r in main_), 3), round(max(r[2] for r in main_), 3)]
    MET['strokes'] = len(SK)
    for key, arr in (('lit', LIT), ('shade', SHD)):
        path = os.path.join(OUT, f'hair_{key}.png')
        savepng12(arr, path)
        im = bpy.data.images.load(path)
        for n in TEXN[key]:
            n.image = im
    log('PAINT', json.dumps({k: MET[k] for k in ('gloss_cover_cap', 'ring_pieces', 'ring_len_minmax', 'strokes')}))

def close12(files):
    """意図: ツヤと線は一覧では小さすぎるので、正面・斜め・後ろを縮小せずに並べる。"""
    ps = []
    for i in (0, 3, 4):
        im = bpy.data.images.load(files[i])
        px = np.empty(im.size[0] * im.size[1] * 4, np.float32); im.pixels.foreach_get(px)
        ps.append(px.reshape(im.size[1], im.size[0], 4)); bpy.data.images.remove(im)
    savepng12(np.concatenate(ps, axis=1), os.path.join(OUT, 'contact_h22_close.png'))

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
        ew = 0.95 - m['width_over_hairH']; ed = 0.92 - m['depth_over_hairH']
        if max(abs(es), abs(eb), abs(ew), abs(ed) / 2) <= 0.004 or it == 4:
            break
        P11['side'] += lim(es, 0.06); P11['back'] += lim(eb, 0.06)
        P11['wide'] += lim(ew * m['hairH_over_Hh'] * Hh / 2, 0.006)
        P11['deep'] += lim(ed * m['hairH_over_Hh'] * Hh, 0.006)
    MET['cal'] = hist
    MET['miss'] = sorted(MISS)[:60]
    return objs, m

cal_old17 = calibrate

def verts17(o):
    return np.array([list(v.co) for v in o.data.vertices], float)

def fixed17(objs):
    """意図: 触らないと決めた部品(こめかみ・編み込み・髪留め)の形を控える。"""
    sw = [o for o in objs if o.name.startswith('h15_sweep')]
    if len(sw) != 1 or not objs[-2].name.startswith('h15_braid'):
        raise RuntimeError('H17 stop: part_order')
    return {'sweep': verts17(sw[0]), 'braid': verts17(objs[-2]), 'clip': verts17(objs[-1])}

def side17(objs):
    return [o for o in objs if o.name.startswith('h15_side')][0]

def calibrate():
    """意図: 先に H15l を同じ条件で作り、触らない部品が動いていないかを比べる。"""
    g = globals(); keep = {}; build0 = g['build']; metrics0 = g['metrics']
    def build_(*a):
        keep['objs'] = build0(*a)
        return keep['objs']
    def metrics_(*a):
        keep['m'] = metrics0(*a)
        return keep['m']
    ON17['on'] = False
    g['build'] = build_; g['metrics'] = metrics_
    try:
        ret = cal_old17()
    finally:
        g['build'] = build0; g['metrics'] = metrics0
    objs = keep['objs']
    if not (ret is objs or (isinstance(ret, (tuple, list)) and any(x is objs for x in ret))):
        raise RuntimeError('H17 stop: calibrate_return')
    base = fixed17(objs); wave0 = wave15(objs); s0 = side17(objs)
    bv0 = BVHTree.FromPolygons([tuple(v.co) for v in s0.data.vertices], [tuple(p.vertices) for p in s0.data.polygons])
    ON17['on'] = True; g['FR16'] = FR17
    for it in range(4):
        drop(list(objs)); PUSH['n'] = 0; MISS.clear()
        objs[:] = build0()
        m = metrics0(objs)
        log('H17CAL', it, json.dumps({k: m[k] for k in ('side_bottom_vs_chin', 'back_bottom_vs_chin', 'width_over_hairH', 'depth_over_hairH', 'skin_top')}))
        if m['side_bottom_vs_chin'] is None or m['back_bottom_vs_chin'] is None:
            raise RuntimeError('H17 stop: tip_region_empty')
        es = TGT['side'] - m['side_bottom_vs_chin']; eb = TGT['back'] - m['back_bottom_vs_chin']
        if max(abs(es), abs(eb)) <= 0.004 or it == 3:
            break
        P11['side'] += es; P11['back'] += eb
    keep['m'].clear(); keep['m'].update(m); MET['h11'] = keep['m']
    now = fixed17(objs); mv = {}
    for k in base:
        if base[k].shape != now[k].shape:
            raise RuntimeError('H17 stop: fixed_shape %s' % k)
        mv[k] = round(float(np.linalg.norm(base[k] - now[k], axis=1).max()) * 1000, 3)
    W = verts17(side17(objs)); D = []
    for p, q in zip(W, to_local(W)):
        az = math.degrees(math.atan2(q[1] - cl, q[0] - cf))
        if q[1] < cl and -115.0 < az < -80.0 and -0.03 < q[2] < 0.05:
            h_ = bv0.find_nearest(Vector(p), 0.05)
            if h_[0] is not None:
                D.append(h_[3] * 1000)
    MET['h17_fixed_mm'] = mv
    MET['h17_ear_edge_mm'] = {'n': len(D), 'median': round(float(np.median(D)), 2), 'max': round(float(max(D)), 2)} if D else None
    MET['h17_wave_before'] = wave0
    log('FIXED', json.dumps(mv))
    log('EAREDGE', json.dumps(MET['h17_ear_edge_mm']))
    log('WAVE_H15L', json.dumps(wave0))
    if max(mv.values()) > 0.2:
        raise RuntimeError('H17 stop: fixed_parts_moved ' + json.dumps(mv))
    return ret

cal_old18 = calibrate

def shown18(objs):
    """意図: 編み込みの点のうち、上に髪がかぶっていない割合を測る。"""
    T = [tree18(o) for o in objs[:-2]]; n = 0; W = verts17(objs[-2]); c0 = to_world(CC)
    for p in W:
        d = p - c0; d = d / np.linalg.norm(d); o0 = Vector(p + d * 0.0002)
        n += all(t_.ray_cast(o0, Vector(d), 0.2)[0] is None for t_ in T)
    return round(n / len(W), 3)

def seat18(objs):
    """意図: 髪留めが編み込みから浮いたときだけ、すき間を詰める。"""
    T = [tree18(o) for o in objs[:-1]]; clip = objs[-1]; D = []
    for v in clip.data.vertices:
        for t_ in T:
            h_ = t_.find_nearest(v.co, 0.05)
            if h_[0] is not None:
                D.append(h_[3])
    gap = min(D) if D else 0.0
    if gap > 0.0005:
        n = braidpt14(0.97)[1]; w = to_world(CC + n) - to_world(CC); w = w / np.linalg.norm(w)
        for v in clip.data.vertices:
            v.co = v.co - Vector(w * (gap - 0.0003))
        clip.data.update()
    return round(gap * 1000, 2)

def calibrate():
    """意図: H17 を作ったあと、編み込みと髪留めだけを変え、ほかが動いていないかを比べる。"""
    ret = cal_old18()
    is_objs = lambda x: isinstance(x, list) and len(x) > 2 and hasattr(x[0], 'data')
    objs = ret if is_objs(ret) else next((x for x in ret if is_objs(x)), None)
    if objs is None:
        raise RuntimeError('H18 stop: calibrate_return')
    before = [(o.name.split('.')[0], verts17(o)) for o in objs[:-2]]; s0 = shown18(objs)
    ON18['on'] = True
    drop(list(objs)); PUSH['n'] = 0; MISS.clear()
    objs[:] = build()
    mv = {}
    for (nm, a_), o in zip(before, objs[:-2]):
        b_ = verts17(o)
        if o.name.split('.')[0] != nm or a_.shape != b_.shape:
            raise RuntimeError('H18 stop: part_shape %s' % nm)
        mv[nm] = round(float(np.linalg.norm(a_ - b_, axis=1).max()) * 1000, 3)
    MET['h18_fixed_mm'] = mv
    MET['h18_clip_gap_mm'] = seat18(objs)
    MET['h18_braid_shown'] = [s0, shown18(objs)]
    m = dict(metrics(objs)); MET['h11'].clear(); MET['h11'].update(m)
    log('H18', json.dumps({k: MET[k] for k in ('h18_fixed_mm', 'h18_lift_mm', 'h18_clip_gap_mm', 'h18_braid_shown')}))
    if max(mv.values()) > 0.2:
        raise RuntimeError('H18 stop: fixed_parts_moved ' + json.dumps(mv))
    return ret

def flat18(col):
    m = bpy.data.materials.new('h18_part'); m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear()
    e_ = nt.nodes.new('ShaderNodeEmission'); o_ = nt.nodes.new('ShaderNodeOutputMaterial')
    e_.inputs['Color'].default_value = (col[0], col[1], col[2], 1.0)
    nt.links.new(e_.outputs[0], o_.inputs['Surface'])
    return m

def parts18(objs):
    """意図: うねりがどの髪かを決めるため、部品ごとに色を変えた絵を出す。"""
    C = {'h15_cap': (0.25, 0.25, 0.25), 'h15_under': (0.45, 0.10, 0.60), 'h15_side': (0.10, 0.30, 0.85),
         'h15_bangs': (0.10, 0.55, 0.20), 'h15_sweep': (0.85, 0.12, 0.08), 'h15_braid': (0.95, 0.75, 0.10)}
    keep = []
    for o in objs:
        nm = o.name.split('.')[0]
        if nm in C and len(o.data.materials):
            keep.append((o, o.data.materials[0])); o.data.materials[0] = flat18(C[nm])
    render_row('h15_parts', 0.62 * Hh, to_world(np.array([cf, cl - 0.075, 0.030])))
    for o, m in keep:
        o.data.materials[0] = m

def seat18(objs):
    """意図: 髪留めの中心を、真下にある編み込みの表面へ付ける。"""
    clip = objs[-1]; C = verts17(clip).mean(axis=0)
    n = braidpt14(0.97)[1]; w = to_world(CC + n) - to_world(CC); w = w / np.linalg.norm(w)
    o0 = Vector(C + w * 0.05); hs = []
    for o in objs[:-1]:
        h_ = tree18(o).ray_cast(o0, Vector(-w), 0.12)
        if h_[0] is not None:
            hs.append(h_[3])
    if not hs:
        raise RuntimeError('H19 stop: clip_no_surface')
    mv = 0.05 - min(hs) + 0.0016
    for v in clip.data.vertices:
        v.co = v.co + Vector(w * mv)
    clip.data.update()
    return round(mv * 1000, 2)

cal_old19 = calibrate

def calibrate():
    """意図: H18 のあと、こめかみだけをならし、後ろ髪と前髪が動いていないかを比べる。"""
    ret = cal_old19()
    is_objs = lambda x: isinstance(x, list) and len(x) > 2 and hasattr(x[0], 'data')
    objs = ret if is_objs(ret) else next((x for x in ret if is_objs(x)), None)
    if objs is None:
        raise RuntimeError('H19 stop: calibrate_return')
    fixed = ('h15_side', 'h15_under', 'h15_bangs')
    pick = lambda: {o.name.split('.')[0]: verts17(o) for o in objs if o.name.split('.')[0] in fixed}
    before = pick()
    if len(before) != 3:
        raise RuntimeError('H19 stop: part_names')
    ON19['on'] = True
    drop(list(objs)); PUSH['n'] = 0; MISS.clear()
    objs[:] = build()
    now = pick(); mv = {}
    for nm in fixed:
        if before[nm].shape != now[nm].shape:
            raise RuntimeError('H19 stop: part_shape %s' % nm)
        mv[nm] = round(float(np.linalg.norm(before[nm] - now[nm], axis=1).max()) * 1000, 3)
    MET['h19_fixed_mm'] = mv
    MET['h19_clip_move_mm'] = seat18(objs)
    MET['h19_braid_shown'] = shown18(objs)
    m = dict(metrics(objs)); MET['h11'].clear(); MET['h11'].update(m)
    log('H19', json.dumps({k: MET[k] for k in ('h19_fixed_mm', 'h19_smooth_mm', 'h18_lift_mm', 'h19_clip_move_mm', 'h19_braid_shown')}))
    if max(mv.values()) > 0.2:
        raise RuntimeError('H19 stop: fixed_parts_moved ' + json.dumps(mv))
    return ret

# ---- H20: 編み込みを耳の裏まで通し、端を後ろ髪の下へ隠す ----
ON20 = {'on': False, 'path': None, 'side': None}
braid_old20 = braid11
tuck_old20 = tuck18
cal_old20 = calibrate

def hit20(tr, az, z):
    """意図: 頭の軸から見た髪の外側の半径を、同じ高さで測る。"""
    th = math.radians(az); q = np.array([cf, cl, z])
    c0 = Vector(to_world(q)); o0 = Vector(to_world(q + 0.2 * np.array([math.cos(th), math.sin(th), 0.0])))
    h_ = tr.ray_cast(o0, (c0 - o0).normalized(), 0.2)
    return None if h_[0] is None else 0.2 - h_[3]

def ear20(az, z):
    return at18('raw', az, z) - at18('sharp', az, z)

def cov20(az, z):
    """意図: 後ろ髪か耳の陰に入る場所かを調べる。"""
    return hit20(ON20['side'], az, z) is not None or ear20(az, z) > 0.003

def lim20(az, z):
    """意図: 後ろ髪の縁の手前からゆるく下げ、縁の下へもぐらせる。"""
    out = 1.0
    for k in range(6):
        r_ = hit20(ON20['side'], az - k, z)
        if r_ is not None:
            out = min(out, r_ - 0.0030 + 0.0012 * k)
    return out

def tuck18(objs):
    """意図: 今の編み込みの終わりから、耳の裏までの続きの道を作る。"""
    tuck_old20(objs)
    ON20['path'] = None
    if not ON20['on']:
        return
    pick = {o.name.split('.')[0]: o for o in objs}
    if 'h15_side' not in pick or 'h15_sweep' not in pick:
        raise RuntimeError('H20 stop: part_names')
    ON20['side'] = tree18(pick['h15_side']); swt = tree18(pick['h15_sweep'])
    pol = lambda p: (math.degrees(math.atan2(p[1] - cl, p[0] - cf)), float(p[2]), math.hypot(p[0] - cf, p[1] - cl))
    a0, z0, r0 = pol(braidpt14(1.0)[0]); a1, z1, _ = pol(braidpt14(0.96)[0])
    sl = max(min((z0 - z1) / (a0 - a1), 0.0022), 0.0008)
    SS = np.linspace(0, 1, 81); found = False
    for span in (26.0, 32.0, 38.0):
        m0 = -sl * span; dz = min(-0.022, 0.6 * m0)
        az = a0 - span * SS; zz = z0 + m0 * SS + (dz - m0) * SS ** 2
        ok = [cov20(a_, z_) and cov20(a_ - 3.2, z_ + 0.0055) and cov20(a_ + 3.2, z_ - 0.0055) for a_, z_ in zip(az, zz)]
        i_h = next((i for i in range(len(SS)) if all(ok[i:i + 6])), None)
        if i_h is not None and SS[i_h] <= 0.7:
            found = True
            break
    sh = max(float(SS[i_h]), 0.20) if found else 0.7
    rs = [hit20(ON20['side'], a_, z_) for a_, z_ in zip(az, zz)]
    kn = [i for i, r_ in enumerate(rs) if r_ is not None]
    if not kn:
        raise RuntimeError('H20 stop: no_back_hair_on_path')
    goal = np.interp(np.arange(len(SS)), kn, [rs[i] for i in kn]) - 0.0030 - 0.0185 * Hh
    ext = []; exn = []
    for i, s in enumerate(SS):
        r_ = r0 + (goal[i] - r0) * sm(s / sh)
        if 0 < s < 0.8 * sh:
            h_ = hit20(swt, az[i], zz[i])
            if h_ is not None:
                r_ = max(r_, min(h_ - 0.003, r0))
        th = math.radians(float(az[i]))
        al = math.asin(min(max((zz[i] - ZW14) / CW14, 0.0), 0.98))
        ext.append([cf + r_ * math.cos(th), cl + r_ * math.sin(th), zz[i]])
        exn.append(nor14(th, al, len1(th)[1]))
    TT = np.linspace(0, 1, 161); old_ = [braidpt14(float(t)) for t in TT]
    P_ = np.concatenate([np.array([x[0] for x in old_]), np.array(ext)[1:]])
    N_ = np.concatenate([np.array([x[1] for x in old_]), np.array(exn)[1:]])
    U_ = np.concatenate([TT, 1.0 + SS[1:]])
    def even(P, N, U):
        cum = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))])
        q = np.linspace(0, cum[-1], 401)
        f = lambda X: np.stack([np.interp(q, cum, X[:, c_]) for c_ in range(3)], axis=1)
        return f(P), f(N), np.interp(q, cum, U), float(cum[-1])
    P_, N_, U_, _ = even(P_, N_, U_)
    k_ = np.exp(-0.5 * (np.arange(-15, 16) / 5.0) ** 2); k_ = k_ / k_.sum()
    soft = lambda x: np.convolve(np.pad(x, 15, mode='reflect', reflect_type='odd'), k_, mode='valid')
    P_ = np.stack([soft(P_[:, c_]) for c_ in range(3)], axis=1)
    N_ = np.stack([soft(N_[:, c_]) for c_ in range(3)], axis=1)
    P_, N_, U_, len_ = even(P_, N_, U_)
    N_ = N_ / np.linalg.norm(N_, axis=1, keepdims=True)
    ON20['path'] = {'t': np.linspace(0, 1, 401), 'P': P_, 'N': N_, 'u': U_, 'sh': sh, 'len': len_}
    MET['h20_path'] = {'from': [round(a0, 1), round(z0, 4)], 'to': [round(float(az[-1]), 1), round(float(zz[-1]), 4)],
                       'hide_at': [round(float(np.interp(sh, SS, az)), 1), round(float(np.interp(sh, SS, zz)), 4)],
                       'cover_found': found, 'len_mm': round(len_ * 1000, 1)}

def at20(t):
    D = ON20['path']; f = lambda X: np.array([np.interp(t, D['t'], X[:, c_]) for c_ in range(3)])
    n = f(D['N'])
    return f(D['P']), n / np.linalg.norm(n), float(np.interp(t, D['t'], D['u']))

def braid11():
    """意図: 見えている間は太さを保ち、隠れてから細くして端を終わらせる。"""
    if ON20['path'] is None:
        return braid_old20()
    NT, NA = 170, 10; D = ON20['path']; sh = D['sh']
    turns = D['len'] / (0.20 * Hh)
    V = []; Fc = []; G = []; S = []; W = []
    for j in range(3):
        C = []; NN = []; H = []; K = []; FT = []; US = []
        for i in range(NT):
            t = i / (NT - 1); p, n, u = at20(t)
            tg = at20(min(t + 0.01, 1.0))[0] - at20(max(t - 0.01, 0.0))[0]; tg = tg / np.linalg.norm(tg)
            nn = n - tg * float(n @ tg); nn = nn / np.linalg.norm(nn)
            bn = np.cross(tg, nn); told = min(u, 1.0); s = max(u - 1.0, 0.0)
            ph = 2 * PI * (turns * t + j / 3.0)
            en = sm(told / 0.08) * sm((1 - t) / 0.06)
            kk = (1 - 0.25 * told) * (1 - 0.55 * sm((s - sh) / max(1 - sh, 0.1)))
            ft = 1 - 0.4 * sm(s / sh)
            h = Hh * (0.014 * en * ft - 0.035 * (1 - en) + 0.012 * kk * ft * math.sin(2 * ph))
            C.append(p + bn * 0.030 * Hh * kk * math.sin(ph) + nn * h)
            NN.append(nn); H.append(h); K.append(kk); FT.append(ft); US.append(u)
        b0 = len(V)
        for i in range(NT):
            tg = C[min(i + 1, NT - 1)] - C[max(i - 1, 0)]; tg = tg / np.linalg.norm(tg)
            b2 = np.cross(tg, NN[i]); b2 = b2 / np.linalg.norm(b2); n2 = np.cross(b2, tg)
            s = max(US[i] - 1.0, 0.0)
            for m in range(NA):
                a_ = 2 * PI * m / NA; dn = 0.015 * Hh * K[i] * FT[i] * math.sin(a_)
                p = C[i] + b2 * 0.022 * Hh * K[i] * math.cos(a_) + n2 * dn
                hold = sm(s / 0.15)
                if US[i] > 0.85:
                    az = math.degrees(math.atan2(p[1] - cl, p[0] - cf)); z = float(p[2])
                    rho = math.hypot(p[0] - cf, p[1] - cl); lim = 1.0
                    if s > 0:
                        lim = lim20(az, z) + 0.02 * (1 - sm(s / 0.25))
                    ex = ear20(az, z)
                    if ex > 0.003:
                        lim = min(lim, at18('raw', az, z) - 0.003 + 0.004 * (1 - sm((ex - 0.003) / 0.003)))
                    # 意図: 束の重なる順番を残したまま、縁と耳の下へ押し込む。
                    over = rho - (lim - 0.0015)
                    if over > 0:
                        r2 = lim - 0.0015 + 0.0015 * (1 - math.exp(-over / 0.0015))
                        p = np.array([cf + (p[0] - cf) * r2 / rho, cl + (p[1] - cl) * r2 / rho, z]); hold = 1.0
                if hold > 0:
                    HOLD18[('h15_braid', len(V))] = hold
                V.append(p); G.append(gap11(H[i] + dn)); S.append(-0.05); W.append(0.7)
        Fc += grid_faces(NT, NA, b0, True)
    MET['braid_turns'] = round(turns, 2)
    return V, Fc, G, S, W

def end20(objs):
    """意図: 編み込みの端が、どの向きからも見えないことを数で確かめる。"""
    P = verts17(objs[-2]); T = [tree18(o) for o in objs[:-2]] + [seen18()]; out = {}
    for yd in (0, 315, 270, 225):
        y = math.radians(yd); d = Fv * math.cos(y) + Lv * math.sin(y); n = 0; k = 0; far = 0
        for i, p in enumerate(P):
            row = (i // 10) % 170
            if row < 85:
                continue
            o0 = Vector(p + d * 0.5)
            see = all(t_.ray_cast(o0, Vector(-d), 0.4985)[0] is None for t_ in T)
            if see:
                far = max(far, row)
            if row >= 150:
                n += 1; k += int(see)
        q = at20(far / 169.0)[0]
        out['%03d' % yd] = {'end_open': round(k / n, 3), 'last_seen': round(far / 169.0, 3),
                            'at': [round(math.degrees(math.atan2(q[1] - cl, q[0] - cf)), 1), round(float(q[2]), 4)]}
    return out

def calibrate():
    """意図: H19 を作ったあと、編み込みと髪留めだけを変え、ほかの髪が動いていないかを比べる。"""
    ret = cal_old20()
    is_objs = lambda x: isinstance(x, list) and len(x) > 2 and hasattr(x[0], 'data')
    objs = ret if is_objs(ret) else next((x for x in ret if is_objs(x)), None)
    if objs is None:
        raise RuntimeError('H20 stop: calibrate_return')
    before = [(o.name.split('.')[0], verts17(o)) for o in objs[:-2]]; clip0 = verts17(objs[-1]).mean(axis=0)
    ON20['on'] = True
    drop(list(objs)); PUSH['n'] = 0; MISS.clear()
    objs[:] = build()
    mv = {}
    for (nm, a_), o in zip(before, objs[:-2]):
        b_ = verts17(o)
        if o.name.split('.')[0] != nm or a_.shape != b_.shape:
            raise RuntimeError('H20 stop: part_shape %s' % nm)
        mv[nm] = round(float(np.linalg.norm(a_ - b_, axis=1).max()) * 1000, 3)
    MET['h20_fixed_mm'] = mv
    seat18(objs)
    MET['h20_clip_shift_mm'] = round(float(np.linalg.norm(verts17(objs[-1]).mean(axis=0) - clip0)) * 1000, 2)
    MET['h20_end'] = end20(objs)
    m = dict(metrics(objs)); MET['h11'].clear(); MET['h11'].update(m)
    log('H20', json.dumps({k: MET[k] for k in ('h20_fixed_mm', 'h20_path', 'h20_clip_shift_mm', 'h20_end', 'braid_turns')}))
    if max(mv.values()) > 0.2:
        raise RuntimeError('H20 stop: fixed_parts_moved ' + json.dumps(mv))
    return ret

# ---- H21: 編み込みをつぶさず、束ごと細くして耳の上の付け根から裏へ入れる ----
def shape21(u):
    """意図: 耳に近づくほど、太さと厚みを束ごとゆるく減らす。"""
    told = min(u, 1.0); s = max(u - 1.0, 0.0)
    kk = (1 - 0.25 * told) * (1 - 0.42 * sm(s / 0.55))
    return kk, 1 - 0.30 * sm(s / 0.55)

def tuck18(objs):
    """意図: 今の終わりから耳の上の付け根へ下ろし、耳の裏で髪の下へ沈める道を作る。"""
    tuck_old20(objs)
    ON20['path'] = None
    if not ON20['on']:
        return
    pick = {o.name.split('.')[0]: o for o in objs}
    if 'h15_sweep' not in pick:
        raise RuntimeError('H21 stop: part_names')
    swt = tree18(pick['h15_sweep'])
    p0 = braidpt14(1.0)[0]
    a0 = math.degrees(math.atan2(p0[1] - cl, p0[0] - cf)); z0 = float(p0[2]); r0 = math.hypot(p0[0] - cf, p0[1] - cl)
    SS = np.linspace(0, 1, 81)
    bz = lambda q: (1 - SS) ** 3 * q[0] + 3 * (1 - SS) ** 2 * SS * q[1] + 3 * (1 - SS) * SS ** 2 * q[2] + SS ** 3 * q[3]
    az = bz((a0, -90.0, -91.5, -98.0)); zz = bz((z0, 0.027, 0.014, -0.002))
    rs = [hit20(swt, float(a_), float(z_)) for a_, z_ in zip(az, zz)]
    kn = [i for i, r_ in enumerate(rs) if r_ is not None]
    if not kn:
        raise RuntimeError('H21 stop: no_hair_on_path')
    surf = np.interp(np.arange(len(SS)), kn, [rs[i] for i in kn])
    d0 = r0 - float(surf[0])
    R = np.array([surf[i] + d0 * (1 - sm(s / 0.5)) - 0.011 * sm((0.0215 - zz[i]) / 0.0125) for i, s in enumerate(SS)])
    # 意図: 耳より外へ出る分は、点ごとではなく道ごと奥へずらす。
    need = np.zeros(len(SS))
    for i, s in enumerate(SS):
        kk, ft = shape21(1.0 + s)
        out_ = Hh * ft * (0.014 + 0.027 * kk); wd = math.degrees(0.045 * Hh * kk / 0.095)
        for k in (-1.0, -0.5, 0.0, 0.5, 1.0):
            a_ = float(az[i]) + wd * k; z_ = float(zz[i])
            if ear20(a_, z_) > 0.003:
                need[i] = max(need[i], R[i] + out_ - (at18('raw', a_, z_) - 0.0025))
    need = np.minimum(need, 0.012)
    pd = np.pad(need, 4, mode='edge')
    need = np.array([pd[i:i + 9].max() for i in range(len(SS))])
    g_ = np.exp(-0.5 * (np.arange(-12, 13) / 4.0) ** 2); g_ = g_ / g_.sum()
    need = np.convolve(np.pad(need, 12, mode='edge'), g_, mode='valid')
    need = need * np.array([sm(s / 0.15) for s in SS])
    R = R - need
    ext = []; exn = []
    for i in range(len(SS)):
        th = math.radians(float(az[i]))
        al = math.asin(min(max((zz[i] - ZW14) / CW14, 0.0), 0.98))
        ext.append([cf + R[i] * math.cos(th), cl + R[i] * math.sin(th), zz[i]])
        exn.append(nor14(th, al, len1(th)[1]))
    TT = np.linspace(0, 1, 161); old_ = [braidpt14(float(t)) for t in TT]
    P_ = np.concatenate([np.array([x[0] for x in old_]), np.array(ext)[1:]])
    N_ = np.concatenate([np.array([x[1] for x in old_]), np.array(exn)[1:]])
    U_ = np.concatenate([TT, 1.0 + SS[1:]])
    def even(P, N, U):
        cum = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))])
        q = np.linspace(0, cum[-1], 401)
        f = lambda X: np.stack([np.interp(q, cum, X[:, c_]) for c_ in range(3)], axis=1)
        return f(P), f(N), np.interp(q, cum, U), float(cum[-1])
    P_, N_, U_, _ = even(P_, N_, U_)
    k_ = np.exp(-0.5 * (np.arange(-15, 16) / 5.0) ** 2); k_ = k_ / k_.sum()
    soft = lambda x: np.convolve(np.pad(x, 15, mode='reflect', reflect_type='odd'), k_, mode='valid')
    P_ = np.stack([soft(P_[:, c_]) for c_ in range(3)], axis=1)
    N_ = np.stack([soft(N_[:, c_]) for c_ in range(3)], axis=1)
    P_, N_, U_, len_ = even(P_, N_, U_)
    N_ = N_ / np.linalg.norm(N_, axis=1, keepdims=True)
    ON20['path'] = {'t': np.linspace(0, 1, 401), 'P': P_, 'N': N_, 'u': U_, 'len': len_}
    MET['h20_path'] = {'from': [round(a0, 1), round(z0, 4)], 'to': [round(float(az[-1]), 1), round(float(zz[-1]), 4)],
                       'start_over_hair_mm': round(d0 * 1000, 1), 'ear_shift_mm': [round(float(x) * 1000, 1) for x in need[::10]],
                       'hair_found': len(kn), 'len_mm': round(len_ * 1000, 1)}

def braid11():
    """意図: 三つ編みの丸みを保ったまま、道に沿って耳の裏へ入れる。"""
    if ON20['path'] is None:
        return braid_old20()
    NT, NA = 170, 10; D = ON20['path']
    turns = D['len'] / (0.20 * Hh)
    V = []; Fc = []; G = []; S = []; W = []
    for j in range(3):
        C = []; NN = []; H = []; K = []; FT = []; US = []
        for i in range(NT):
            t = i / (NT - 1); p, n, u = at20(t)
            tg = at20(min(t + 0.01, 1.0))[0] - at20(max(t - 0.01, 0.0))[0]; tg = tg / np.linalg.norm(tg)
            nn = n - tg * float(n @ tg); nn = nn / np.linalg.norm(nn)
            bn = np.cross(tg, nn)
            ph = 2 * PI * (turns * t + j / 3.0)
            en = sm(min(u, 1.0) / 0.08) * sm((1 - t) / 0.03)
            kk, ft = shape21(u)
            h = Hh * (0.014 * en * ft - 0.035 * (1 - en) + 0.012 * kk * ft * math.sin(2 * ph))
            C.append(p + bn * 0.030 * Hh * kk * math.sin(ph) + nn * h)
            NN.append(nn); H.append(h); K.append(kk); FT.append(ft); US.append(u)
        b0 = len(V)
        for i in range(NT):
            tg = C[min(i + 1, NT - 1)] - C[max(i - 1, 0)]; tg = tg / np.linalg.norm(tg)
            b2 = np.cross(tg, NN[i]); b2 = b2 / np.linalg.norm(b2); n2 = np.cross(b2, tg)
            hold = sm((US[i] - 1.0) / 0.15)
            for m in range(NA):
                a_ = 2 * PI * m / NA; dn = 0.015 * Hh * K[i] * FT[i] * math.sin(a_)
                if hold > 0:
                    HOLD18[('h15_braid', len(V))] = hold
                V.append(C[i] + b2 * 0.022 * Hh * K[i] * math.cos(a_) + n2 * dn)
                G.append(gap11(H[i] + dn)); S.append(-0.05); W.append(0.7)
        Fc += grid_faces(NT, NA, b0, True)
    MET['braid_turns'] = round(turns, 2)
    return V, Fc, G, S, W

def end20(objs):
    """意図: 耳の上端より下に入った部分が、どの向きからも見えないことを数で確かめる。"""
    P = verts17(objs[-2]); Z = to_local(P)[:, 2]; T = [tree18(o) for o in objs[:-2]] + [seen18()]; out = {}
    UR = [at20(r_ / 169.0)[2] for r_ in range(170)]
    ix = [i for i in range(len(P)) if UR[(i // 10) % 170] > 1.0]
    for yd in (0, 315, 270, 225):
        y = math.radians(yd); d = Fv * math.cos(y) + Lv * math.sin(y); n = 0; k = 0; low = None
        for i in ix:
            see = all(t_.ray_cast(Vector(P[i] + d * 0.5), Vector(-d), 0.4985)[0] is None for t_ in T)
            if see:
                low = float(Z[i]) if low is None else min(low, float(Z[i]))
            if Z[i] < 0.012:
                n += 1; k += int(see)
        out['%03d' % yd] = {'behind_open': round(k / n, 3) if n else None, 'lowest_seen_z': None if low is None else round(low, 4)}
    return out

# ---- H22: 編み込みを斜めの流れのまま、頭に沿わせて耳の裏へ通す ----
braidmap_old22 = braidmap12

def shape22(u):
    """意図: 髪留めの手前から少しずつ細くし、つぶさずに耳の裏へ入る厚みにする。"""
    q = 1 - 0.48 * sm((u - 0.72) / 0.75)
    return q, (1 - 0.25 * min(u, 1.0)) * q, 1 - 0.30 * sm((u - 0.85) / 0.60)

def outer22(u):
    """意図: 道の中心から、編み込みの一番外側までの厚み。"""
    q, kk, ft = shape22(u)
    return Hh * ft * (0.014 * q + 0.027 * kk)

def tuck18(objs):
    """意図: 折れずに耳の後ろ上へ延ばし、頭からの高さを長い距離でゆるく下げる。"""
    tuck_old20(objs)
    ON20['path'] = None
    if not ON20['on']:
        return
    pick = {o.name.split('.')[0]: o for o in objs}
    if 'h15_side' not in pick or 'h15_sweep' not in pick:
        raise RuntimeError('H22 stop: part_names')
    ON20['side'] = tree18(pick['h15_side']); swt = tree18(pick['h15_sweep'])
    pol = lambda p: (math.degrees(math.atan2(p[1] - cl, p[0] - cf)), float(p[2]), math.hypot(p[0] - cf, p[1] - cl))
    TT = np.linspace(0, 1, 161); old_ = [braidpt14(float(t)) for t in TT]
    a0, z0, r0 = pol(old_[-1][0]); a1, z1, _ = pol(old_[-7][0])
    sl = max(min((z0 - z1) / (a0 - a1), 0.0026), 0.0015)
    SS = np.linspace(0, 1, 81); nS = len(SS)
    bz = lambda q: (1 - SS) ** 3 * q[0] + 3 * (1 - SS) ** 2 * SS * q[1] + 3 * (1 - SS) * SS ** 2 * q[2] + SS ** 3 * q[3]
    az = bz((a0, a0 - 4.5, -100.0, -106.0)); zz = bz((z0, z0 - 4.5 * sl, 0.0125, -0.0040))
    # 意図: 耳か後ろ髪の陰に入り、そのまま隠れ続ける最初の場所を探す。
    cv = [cov20(float(a_), float(z_)) for a_, z_ in zip(az, zz)]
    ih = next((i for i in range(nS) if all(cv[i:i + 8])), None)
    found = ih is not None and 0.25 <= SS[ih] <= 0.80
    if not found:
        ih = int(round(0.60 * (nS - 1)))
    sh = float(SS[ih])
    skull = np.array([at18('skl', float(a_), float(z_)) for a_, z_ in zip(az, zz)])
    da = np.gradient(np.radians(az)) * 0.095; dz = np.gradient(zz); dl = np.hypot(da, dz)
    pa = dz / dl; pz = -da / dl
    lim = np.full(nS, 9.0); elim = np.full(nS, 9.0)
    for i, s in enumerate(SS):
        u = 1.0 + float(s); hw = 0.052 * Hh * shape22(u)[1]; out_ = outer22(u)
        for k in (-1.0, -0.5, 0.0, 0.5, 1.0):
            a_ = float(az[i] + math.degrees(hw * k * pa[i] / 0.095)); z_ = float(zz[i] + hw * k * pz[i])
            r_ = hit20(ON20['side'], a_, z_)
            if r_ is not None:
                lim[i] = min(lim[i], r_ - 0.0026 - out_)
            if ear20(a_, z_) > 0.003:
                elim[i] = min(elim[i], at18('raw', a_, z_) - 0.0025 - out_)
    lim = np.minimum(lim, elim)
    gs = np.arange(-12, 13); g_ = np.exp(-0.5 * (gs / 4.0) ** 2); g_ = g_ / g_.sum()
    blur = lambda x: np.convolve(np.pad(x, 12, mode='edge'), g_, mode='valid')
    kn = [i for i in range(ih, nS) if lim[i] < 1.0]
    if not kn:
        raise RuntimeError('H22 stop: no_cover_on_path')
    goal = np.interp(np.arange(nS), kn, [lim[i] - skull[i] for i in kn])
    pd = np.pad(goal, 3, mode='edge')
    goal = blur(np.array([pd[i:i + 7].min() for i in range(nS)]))
    # 意図: 半径そのものではなく、頭からの高さを下げて、頭の丸みに沿わせる。
    U0 = 0.82; ramp = lambda u: sm((u - U0) / (1.0 + sh - U0))
    c1 = r0 - skull[0]
    R = np.array([skull[i] + c1 + (goal[i] - c1) * ramp(1.0 + float(s)) for i, s in enumerate(SS)])
    need = np.minimum(np.maximum(R - elim, 0.0), 0.010)
    pd = np.pad(need, 3, mode='edge')
    need = blur(np.array([pd[i:i + 7].max() for i in range(nS)])) * np.array([sm(s / 0.20) for s in SS])
    R = R - need
    rs = [hit20(swt, float(a_), float(z_)) for a_, z_ in zip(az, zz)]
    ks = [i for i, r_ in enumerate(rs) if r_ is not None]
    if not ks:
        raise RuntimeError('H22 stop: no_hair_on_path')
    surf = np.interp(np.arange(nS), ks, [rs[i] for i in ks])
    # 意図: 見えている間は、下の髪に埋もれないようにする。
    outs = np.array([outer22(1.0 + float(s)) for s in SS])
    lift = np.array([max(0.0, surf[i] + 0.0025 - outs[i] - R[i]) * (1 - sm((s - sh + 0.12) / 0.12)) for i, s in enumerate(SS)])
    lift = blur(lift) * np.array([sm(s / 0.20) for s in SS])
    R = R + lift
    P0 = []
    for t, (p, n) in zip(TT, old_):
        k = ramp(float(t))
        if k > 0:
            a_, z_, r_ = pol(p)
            r2 = r_ + (goal[0] - c1) * k
            p = np.array([cf + (p[0] - cf) * r2 / r_, cl + (p[1] - cl) * r2 / r_, z_])
        P0.append(p)
    ext = []; exn = []
    for i in range(nS):
        th = math.radians(float(az[i]))
        al = math.asin(min(max((zz[i] - ZW14) / CW14, 0.0), 0.98))
        ext.append([cf + R[i] * math.cos(th), cl + R[i] * math.sin(th), zz[i]])
        exn.append(nor14(th, al, len1(th)[1]))
    P_ = np.concatenate([np.array(P0), np.array(ext)[1:]])
    N_ = np.concatenate([np.array([x[1] for x in old_]), np.array(exn)[1:]])
    U_ = np.concatenate([TT, 1.0 + SS[1:]])
    def even(P, N, U):
        cum = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))])
        q = np.linspace(0, cum[-1], 401)
        f = lambda X: np.stack([np.interp(q, cum, X[:, c_]) for c_ in range(3)], axis=1)
        return f(P), f(N), np.interp(q, cum, U), float(cum[-1])
    P_, N_, U_, _ = even(P_, N_, U_)
    k_ = np.exp(-0.5 * (np.arange(-18, 19) / 6.0) ** 2); k_ = k_ / k_.sum()
    soft = lambda x: np.convolve(np.pad(x, 18, mode='reflect', reflect_type='odd'), k_, mode='valid')
    P_ = np.stack([soft(P_[:, c_]) for c_ in range(3)], axis=1)
    N_ = np.stack([soft(N_[:, c_]) for c_ in range(3)], axis=1)
    P_, N_, U_, len_ = even(P_, N_, U_)
    N_ = N_ / np.linalg.norm(N_, axis=1, keepdims=True)
    # 意図: 細くなるほど編み目の間隔も詰め、間のびして見えないようにする。
    rate = np.array([len_ / (0.20 * Hh) / shape22(float(u))[0] ** 0.7 for u in U_])
    ph_ = np.concatenate([[0.0], np.cumsum(0.5 * (rate[1:] + rate[:-1]) / 400.0)])
    ON20['path'] = {'t': np.linspace(0, 1, 401), 'P': P_, 'N': N_, 'u': U_, 'len': len_, 'ph': ph_}
    T_ = np.gradient(P_, axis=0); T_ = T_ / np.linalg.norm(T_, axis=1, keepdims=True)
    dive = np.degrees(np.arcsin(np.clip(-(T_ * N_).sum(axis=1), -1, 1)))
    vis = (U_ > 0.80) & (U_ < 1.0 + sh)
    MET['h20_path'] = {'from': [round(a0, 1), round(z0, 4)], 'to': [round(float(az[-1]), 1), round(float(zz[-1]), 4)],
                       'hide_at': [round(float(az[ih]), 1), round(float(zz[ih]), 4)], 'cover_found': bool(found),
                       'slope_mm_per_deg': round(sl * 1000, 2), 'height_mm': [round(c1 * 1000, 1), round(float(goal[ih]) * 1000, 1)],
                       'over_hair_mm': [round(float(x) * 1000, 1) for x in (R + outs - surf)[::10]],
                       'ear_shift_mm': round(float(need.max()) * 1000, 1), 'lift_mm': round(float(lift.max()) * 1000, 1),
                       'dive_deg_max': round(float(dive[vis].max()), 1), 'len_mm': round(len_ * 1000, 1)}

def braid11():
    """意図: 三つ編みの丸みを保ったまま、道に沿って細くしていく。"""
    if ON20['path'] is None:
        return braid_old20()
    NT, NA = 170, 10; D = ON20['path']
    V = []; Fc = []; G = []; S = []; W = []
    for j in range(3):
        C = []; NN = []; H = []; K = []; FT = []; US = []
        for i in range(NT):
            t = i / (NT - 1); p, n, u = at20(t)
            tg = at20(min(t + 0.01, 1.0))[0] - at20(max(t - 0.01, 0.0))[0]; tg = tg / np.linalg.norm(tg)
            nn = n - tg * float(n @ tg); nn = nn / np.linalg.norm(nn)
            bn = np.cross(tg, nn)
            ph = 2 * PI * (float(np.interp(t, D['t'], D['ph'])) + j / 3.0)
            en = sm(min(u, 1.0) / 0.08) * sm((1 - t) / 0.03)
            q, kk, ft = shape22(u)
            h = Hh * (0.014 * en * q * ft - 0.035 * (1 - en) + 0.012 * kk * ft * math.sin(2 * ph))
            C.append(p + bn * 0.030 * Hh * kk * math.sin(ph) + nn * h)
            NN.append(nn); H.append(h); K.append(kk); FT.append(ft); US.append(u)
        b0 = len(V)
        for i in range(NT):
            tg = C[min(i + 1, NT - 1)] - C[max(i - 1, 0)]; tg = tg / np.linalg.norm(tg)
            b2 = np.cross(tg, NN[i]); b2 = b2 / np.linalg.norm(b2); n2 = np.cross(b2, tg)
            hold = sm((US[i] - 0.80) / 0.15)
            for m in range(NA):
                a_ = 2 * PI * m / NA; dn = 0.015 * Hh * K[i] * FT[i] * math.sin(a_)
                if hold > 0:
                    HOLD18[('h15_braid', len(V))] = hold
                V.append(C[i] + b2 * 0.022 * Hh * K[i] * math.cos(a_) + n2 * dn)
                G.append(gap11(H[i] + dn)); S.append(-0.05); W.append(0.7)
        Fc += grid_faces(NT, NA, b0, True)
    MET['braid_turns'] = round(float(D['ph'][-1]), 2)
    return V, Fc, G, S, W

def braidmap12(s, u, t):
    """意図: 詰めた編み目に、ツヤと影の位置を合わせる。"""
    D = ON20['path']
    if D is None:
        return braidmap_old22(s, u, t)
    return braidmap_old22(s, u, np.interp(t, D['t'], D['ph']) / float(D['ph'][-1]))

# ===== H23 =====
VW23 = (0, 315, 270, 225, 337, 292, 247)


def lock23(x):
    """意図: 髪留めから先の毛束の半分の幅と厚み。幅はなるべく保ち、厚みを薄くする。"""
    hw = 0.0045 - 0.0010 * sm((x - 0.018) / 0.015)
    th = 0.0024 - 0.0010 * sm((x - 0.008) / 0.016)
    return hw, th


def mix23(x):
    """意図: 髪留めの下で、三つ編みから平たい毛束へ切り替える割合。"""
    return sm((x - 0.020) / 0.008)


def even23(P, N, U):
    """意図: 道の点を同じ間隔に並べ直す。"""
    cum = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))])
    q = np.linspace(0, cum[-1], 401)
    f = lambda A: np.stack([np.interp(q, cum, A[:, c_]) for c_ in range(3)], axis=1)
    return f(P), f(N), np.interp(q, cum, U), float(cum[-1])


def path23(old_, TT, swt, a2, a3, dp):
    """意図: 下の髪の表面に沿わせ、耳の所だけ耳の内側へ通す道を作る。"""
    pol = lambda p: (math.degrees(math.atan2(p[1] - cl, p[0] - cf)), float(p[2]), math.hypot(p[0] - cf, p[1] - cl))
    a0, z0, r0 = pol(old_[-1][0]); a1, z1, _ = pol(old_[-7][0])
    sl = max(min((z0 - z1) / (a0 - a1), 0.0026), 0.0015)
    SS = np.linspace(0, 1, 81); nS = len(SS)
    bz = lambda q: (1 - SS) ** 3 * q[0] + 3 * (1 - SS) ** 2 * SS * q[1] + 3 * (1 - SS) * SS ** 2 * q[2] + SS ** 3 * q[3]
    az = bz((a0, a0 - 3.5, a2, a3)); zz = bz((z0, z0 - 3.5 * sl, 0.0150, -0.0010))
    da = np.gradient(np.radians(az)) * 0.095; dz = np.gradient(zz); dl = np.hypot(da, dz)
    pa = dz / dl; pz = -da / dl
    xs = 0.0056 + np.concatenate([[0.0], np.cumsum(0.5 * (dl[1:] + dl[:-1]))])
    skull = np.array([at18('skl', float(a_), float(z_)) for a_, z_ in zip(az, zz)])
    rs = [hit20(swt, float(a_), float(z_)) for a_, z_ in zip(az, zz)]
    kn = [i for i, r_ in enumerate(rs) if r_ is not None]
    if not kn:
        raise RuntimeError('H23 stop: no_hair_on_path')
    surf = top26(swt, az, zz, pa, pz, xs, skull + np.interp(np.arange(nS), kn, [rs[i] - skull[i] for i in kn]))
    th = np.array([lock23(float(x))[1] for x in xs])
    elim = np.full(nS, 9.0)
    for i in range(nS):
        hw = lock23(float(xs[i]))[0]
        for k in (-1.0, -0.5, 0.0, 0.5, 1.0):
            a_ = float(az[i] + math.degrees(hw * k * pa[i] / 0.095)); z_ = float(zz[i] + hw * k * pz[i])
            if ear20(a_, z_) > 0.003:
                elim[i] = min(elim[i], at18('raw', a_, z_) - 0.0022 - th[i])
    g_ = np.exp(-0.5 * (np.arange(-12, 13) / 3.5) ** 2); g_ = g_ / g_.sum()
    blur = lambda v: np.convolve(np.pad(v, 12, mode='edge'), g_, mode='valid')
    tgt = surf + 0.9 * th
    tgt = tgt + (r0 - tgt[0]) * np.array([1 - sm(float(s) / 0.35) for s in SS])
    # 意図: 点ごとに押し込まず、道の高さをまとめてなめらかに下げる。
    cut = np.maximum(tgt - elim, 0.0)
    pd = np.pad(cut, 6, mode='edge')
    cut = blur(np.array([pd[i:i + 13].max() for i in range(nS)]))
    R = tgt - cut * np.array([sm(float(s) / 0.15) for s in SS])
    low = np.minimum(surf + 0.0012 - th, elim)
    up = blur(np.maximum(low - R, 0.0)) * np.array([sm(float(s) / 0.15) for s in SS])
    R = R + up - dp * np.array([sm((0.0185 - float(z_)) / 0.006) for z_ in zz])
    ext = []; exn = []
    for i in range(nS):
        q = math.radians(float(az[i]))
        al = math.asin(min(max((zz[i] - ZW14) / CW14, 0.0), 0.98))
        ext.append([cf + R[i] * math.cos(q), cl + R[i] * math.sin(q), zz[i]])
        exn.append(nor14(q, al, len1(q)[1]))
    P = np.concatenate([np.array([v[0] for v in old_]), np.array(ext)[1:]])
    N = np.concatenate([np.array([v[1] for v in old_]), np.array(exn)[1:]])
    U = np.concatenate([TT, 1.0 + SS[1:]])
    P, N, U, _ = even23(P, N, U)
    k_ = np.exp(-0.5 * (np.arange(-12, 13) / 4.0) ** 2); k_ = k_ / k_.sum()
    soft = lambda v: np.convolve(np.pad(v, 12, mode='reflect', reflect_type='odd'), k_, mode='valid')
    P = np.stack([soft(P[:, c_]) for c_ in range(3)], axis=1)
    N = np.stack([soft(N[:, c_]) for c_ in range(3)], axis=1)
    P, N, U, len_ = even23(P, N, U)
    N = N / np.linalg.norm(N, axis=1, keepdims=True)
    q = np.linspace(0, len_, 401)
    return {'P': P, 'N': N, 'u': U, 'x': q - float(np.interp(0.97, U, q))}


def hide23(c, T):
    """意図: 毛束の全幅が4方向とも見えなくなる場所を、光線で探す。"""
    P, N, X = c['P'], c['N'], c['x']; G_ = np.gradient(P, axis=0)
    V = np.zeros((401, len(VW23), 5), dtype=bool)
    dirs = [Fv * math.cos(math.radians(y)) + Lv * math.sin(math.radians(y)) for y in VW23]
    for i in range(401):
        if X[i] < 0.006:
            continue
        tg = G_[i] / np.linalg.norm(G_[i]); nn = N[i] - tg * float(N[i] @ tg); nn = nn / np.linalg.norm(nn)
        bn = np.cross(tg, nn); hw, th = lock23(float(X[i]))
        for m, k in enumerate((-1.0, -0.5, 0.0, 0.5, 1.0)):
            p = to_world(P[i] + bn * k * (hw + 0.0004) + nn * (th * math.sqrt(1 - 0.8 * k * k) + 0.0003))
            for w, d in enumerate(dirs):
                V[i, w, m] = all(t_.ray_cast(Vector(p + d * 0.5), Vector(-d), 0.4985)[0] is None for t_ in T)
    ih = None
    for i in range(391):
        if X[i] > 0.006 and P[i, 2] <= 0.0205 and not V[i:i + 11, :4].any():
            ih = i
            break
    behind = (X > 0.006) & (P[:, 2] < 0.012)
    seen = [int(V[behind, w].any(axis=1).sum()) for w in range(4)]
    if ih is None:
        return None, seen
    rows = (X > 0.010) & (X < X[ih])
    share = float(V[rows][:, 1:3, 2].mean()) if rows.any() else 0.0
    side = float(V[ih:ih + 11, 4:].mean())
    bury, gap = bury26(c, ih); return {'ih': ih, 'share': share, 'side': side, 'bury': bury, 'gap': gap, 'score': share - side - 2.0 * bury}, seen


def tuck18(objs):
    """意図: 端が隠れる道を何通りか試し、髪留めから耳までが一番よく見えるものを選ぶ。"""
    tuck_old20(objs)
    ON20['path'] = None
    if not ON20['on']:
        return
    pick = {o.name.split('.')[0]: o for o in objs}
    if 'h15_side' not in pick or 'h15_sweep' not in pick:
        raise RuntimeError('H23 stop: part_names')
    swt = tree18(pick['h15_sweep']); ON20['sweep'] = swt; ON20['side'] = tree18(pick['h15_side']); T = [tree18(o) for o in objs] + [seen18()]
    TT = np.linspace(0, 1, 161); old_ = [braidpt14(float(t)) for t in TT]
    best = None; tried = []
    for a2, a3 in ((-94.5, -97.5), (-95.5, -98.5), (-96.5, -99.5), (-97.5, -100.5), (-98.5, -102.0)):
        for dp in (0.0, 0.0015, 0.0030, 0.0045, 0.0060):
            c = path23(old_, TT, swt, a2, a3, dp); r, seen = hide23(c, T)
            tried.append([a3, dp, None if r is None else round(r['score'], 3), seen])
            if r is not None and (best is None or r['score'] > best[0]):
                best = (r['score'], c, r, a3, dp)
    log('H23TRY', json.dumps(tried))
    if best is None:
        raise RuntimeError('H23 stop: no_hidden_end')
    _, c, r, a3, dp = best; ih = r['ih']; e = ih + 10
    xh = float(c['x'][ih]); hz = float(c['P'][ih, 2]); x0 = float(c['x'][0]); xe = float(c['x'][e])
    P, N, U, len_ = even23(c['P'][:e + 1], c['N'][:e + 1], c['u'][:e + 1])
    N = N / np.linalg.norm(N, axis=1, keepdims=True)
    X = np.linspace(x0, xe, 401)
    # 意図: 編み目を髪留めの下で止め、3本が左・中・右に並んだ所で毛束へつなぐ。
    rate = np.array([(1 - sm((float(x) - 0.018) / 0.005)) / (0.20 * Hh) for x in X])
    ph = np.concatenate([[0.0], np.cumsum(0.5 * (rate[1:] + rate[:-1]) * np.diff(X))])
    ph = ph * (max(round(6 * float(ph[-1])), 1) / 6.0 / float(ph[-1]))
    lane = [int(round(math.sin(2 * PI * (float(ph[-1]) + j / 3.0)) / 0.866)) for j in range(3)]
    if sorted(lane) != [-1, 0, 1]:
        raise RuntimeError('H23 stop: lanes')
    ON20['path'] = {'t': np.linspace(0, 1, 401), 'P': P, 'N': N, 'u': U, 'x': X, 'ph': ph,
                    'lane': lane, 'xh': xh, 'xe': xe, 'len': len_}
    MET['h20_path'] = {'end_az': a3, 'sink_mm': round(dp * 1000, 1), 'hide_mm_from_clip': round(xh * 1000, 1),
                       'hide_z': round(hz, 4), 'end_mm_from_clip': round(xe * 1000, 1),
                       'lock_shown': round(r['share'], 3), 'open_between_views': round(r['side'], 3),
                       'bury': round(r['bury'], 3), 'gap_x_blue_red_mm': r['gap'], 'width_at_hide_mm': round(2000 * lock23(xh)[0], 1), 'len_mm': round(len_ * 1000, 1)}


def braid11():
    """意図: 頂点の並びは変えず、髪留めまでは三つ編み、その先は平たい毛束にする。"""
    if ON20['path'] is None:
        return braid_old20()
    NT, NA = 170, 10; D = ON20['path']
    V = []; Fc = []; G = []; S = []; W = []
    for j in range(3):
        C = []; NN = []; H = []; A = []; B = []; US = []; ln_ = D['lane'][j]
        for i in range(NT):
            t = i / (NT - 1); p, n, u = at20(t); x = float(np.interp(t, D['t'], D['x']))
            tg = at20(min(t + 0.01, 1.0))[0] - at20(max(t - 0.01, 0.0))[0]; tg = tg / np.linalg.norm(tg)
            nn = n - tg * float(n @ tg); nn = nn / np.linalg.norm(nn); bn = np.cross(tg, nn)
            f = 2 * PI * (float(np.interp(t, D['t'], D['ph'])) + j / 3.0)
            en = sm(min(u, 1.0) / 0.08); kk = (1 - 0.25 * min(u, 1.0)) * (1 - 0.18 * sm((x - 0.004) / 0.018)); w = mix23(x)
            hw, th = lock23(x); tp = 1 - 0.6 * sm((x - D['xe'] + 0.005) / 0.005); hw = hw * tp; th = th * tp
            h = (1 - w) * Hh * (0.014 * en - 0.035 * (1 - en) + 0.012 * kk * math.sin(2 * f)) + w * (0.12 * th if ln_ == 0 else 0.0)
            sd = (1 - w) * 0.030 * Hh * kk * math.sin(f) + w * 0.48 * hw * ln_
            C.append(p + bn * sd + nn * h); NN.append(nn); H.append(h); US.append(u)
            A.append((1 - w) * 0.022 * Hh * kk + w * 0.52 * hw)
            B.append((1 - w) * 0.015 * Hh * kk + w * 0.88 * th)
        b0 = len(V)
        for i in range(NT):
            tg = C[min(i + 1, NT - 1)] - C[max(i - 1, 0)]; tg = tg / np.linalg.norm(tg)
            b2 = np.cross(tg, NN[i]); b2 = b2 / np.linalg.norm(b2); n2 = np.cross(b2, tg)
            hold = sm((US[i] - 0.80) / 0.15)
            for m in range(NA):
                a_ = 2 * PI * m / NA; dn = B[i] * math.sin(a_)
                if hold > 0:
                    HOLD18[('h15_braid', len(V))] = hold
                V.append(C[i] + b2 * A[i] * math.cos(a_) + n2 * dn)
                G.append(gap11(H[i] + dn)); S.append(-0.05); W.append(0.7)
        Fc += grid_faces(NT, NA, b0, True)
    MET['braid_turns'] = round(float(D['ph'][-1]), 4)
    return V, Fc, G, S, W


def braidmap12(s, u, t):
    """意図: 編み目のツヤと影を、平たい毛束の所では消す。"""
    D = ON20['path']
    if D is None:
        return braidmap_old22(s, u, t)
    z_, eg, gl, ln = braidmap_old22(s, u, np.interp(t, D['t'], D['ph']) / float(D['ph'][-1]))
    k = np.array([1 - mix23(float(x)) for x in np.interp(t, D['t'], D['x'])])[:, None]
    return z_, eg * k, gl * k, ln


def end20(objs):
    """意図: できあがった形で、隠したはずの端が見えていないかを数え直す。"""
    P = verts17(objs[-2]); Z = to_local(P)[:, 2]; T = [tree18(o) for o in objs[:-2]] + [seen18()]
    D = ON20['path']; out = {}
    XR = [float(np.interp(r_ / 169.0, D['t'], D['x'])) for r_ in range(170)]
    ix = [i for i in range(len(P)) if XR[(i // 10) % 170] >= D['xh'] + 0.0005]
    for yd in VW23:
        y = math.radians(yd); d = Fv * math.cos(y) + Lv * math.sin(y)
        sn = [i for i in ix if all(t_.ray_cast(Vector(P[i] + d * 0.5), Vector(-d), 0.4985)[0] is None for t_ in T)]
        out['%03d' % yd] = {'end_open': round(len(sn) / max(len(ix), 1), 3),
                            'lowest_seen_z': round(float(min(Z[i] for i in sn)), 4) if sn else None}
    return out

# ===== H24 =====
seat_old24 = seat18
CLIPX24 = 0.021


def frame24(p_a, p_b, n):
    """意図: 道の向きと頭の外向きから、髪留めを置く向きを作る。"""
    tg = p_b - p_a; tg = tg / np.linalg.norm(tg)
    nn = n - tg * float(n @ tg); nn = nn / np.linalg.norm(nn)
    return np.stack([tg, np.cross(tg, nn), nn], axis=1)


def seat18(objs):
    """意図: 髪留めを三つ編みの新しい終わりへ移し、毛束とのつなぎ目を隠す。"""
    D = ON20['path']
    if D is None:
        return seat_old24(objs)
    clip = objs[-1]; Q = to_local(verts17(clip)); c0 = Q.mean(axis=0)
    M0 = frame24(braidpt14(0.94)[0], braidpt14(1.0)[0], braidpt14(0.97)[1])
    t = float(np.interp(CLIPX24, D['x'], D['t'])); p, n, _ = at20(t)
    M1 = frame24(at20(t - 0.012)[0], at20(t + 0.012)[0], n)
    Q = p + (Q - c0) @ M0 @ M1.T
    w = to_world(p + M1[:, 2]) - to_world(p); w = w / np.linalg.norm(w)
    T = [tree18(o) for o in objs[:-1]]; hs = []
    for a, b in ((0, 0), (0.003, 0), (-0.003, 0), (0, 0.003), (0, -0.003)):
        o0 = Vector(to_world(p + M1[:, 0] * a + M1[:, 1] * b) + w * 0.05)
        for t_ in T:
            h_ = t_.ray_cast(o0, Vector(-w), 0.12)
            if h_[0] is not None:
                hs.append(h_[3])
    if not hs:
        raise RuntimeError('H24 stop: clip_no_surface')
    mv = 0.05 - min(hs) + 0.0016
    for v, q in zip(clip.data.vertices, Q):
        v.co = Vector(to_world(q) + w * mv)
    clip.data.update()
    log('H24CLIP', json.dumps({'surface_mm': round(mv * 1000, 2), 'z': round(float(p[2]), 4),
                               'clip_to_hide_mm': round((D['xh'] - CLIPX24) * 1000, 1)}))
    return round(mv * 1000, 2)

# ===== H25 =====
def frame25(tg, n):
    """意図: 頭の外向きを優先し、道が沈んでも髪留めが傾かない向きを作る。"""
    nn = n / np.linalg.norm(n)
    tt = tg - nn * float(tg @ nn); tt = tt / np.linalg.norm(tt)
    return np.stack([tt, np.cross(tt, nn), nn], axis=1)


def seat18(objs):
    """意図: 編み込みだけを測って髪留めを付け、髪に埋もれにくい場所を選ぶ。"""
    D = ON20['path']
    if D is None:
        return seat_old24(objs)
    clip = objs[-1]; Q0 = to_local(verts17(clip)); c0 = Q0.mean(axis=0)
    M0 = frame25(braidpt14(1.0)[0] - braidpt14(0.94)[0], braidpt14(0.97)[1])
    bt = tree18(objs[-2]); T = [tree18(o) for o in objs[:-1]] + [seen18()]
    dirs = [Fv * math.cos(math.radians(y)) + Lv * math.sin(math.radians(y)) for y in (315, 270)]
    best = None; tried = []
    for x in (0.012, 0.014, 0.016, 0.018):
        t = float(np.interp(x, D['x'], D['t'])); p, n, _ = at20(t)
        M1 = frame25(at20(t + 0.012)[0] - at20(t - 0.012)[0], n)
        w = to_world(p + M1[:, 2]) - to_world(p); w = w / np.linalg.norm(w)
        h_ = bt.ray_cast(Vector(to_world(p) + w * 0.05), Vector(-w), 0.08)
        if h_[0] is None:
            continue
        top_ = 0.05 - h_[3]
        base = to_world(p + (Q0 - c0) @ M0 @ M1.T)
        for ex in (0.0, 0.001, 0.002, 0.003, 0.004):
            W_ = base + w * (top_ + 0.0016 + ex)
            sh = [float(np.mean([all(t_.ray_cast(Vector(q + d * 0.5), Vector(-d), 0.4985)[0] is None for t_ in T) for q in W_]))
                  for d in dirs]
            score = min(sh) - 40.0 * ex - 10.0 * abs(x - 0.015)
            tried.append([x, ex, [round(v, 2) for v in sh]])
            if best is None or score > best[0]:
                best = (score, W_, x, ex, top_, sh, float(p[2]))
    if best is None:
        raise RuntimeError('H25 stop: clip_no_braid')
    _, W_, x, ex, top_, sh, z = best
    for v, q in zip(clip.data.vertices, W_):
        v.co = Vector(q)
    clip.data.update()
    log('H25TRY', json.dumps(tried))
    log('H25CLIP', json.dumps({'x_mm': round(x * 1000, 1), 'braid_top_mm': round(top_ * 1000, 2), 'extra_mm': round(ex * 1000, 1),
                               'shown_315_270': [round(v, 3) for v in sh], 'z': round(z, 4)}))
    return round((top_ + 0.0016 + ex) * 1000, 2)

# ===== H26 =====
def half26(x):
    """意図: 髪に触れる幅の半分。三つ編みの所は広く、毛束の所は狭く見る。"""
    w = mix23(x)
    return (1 - w) * 0.0070 + w * lock23(x)[0]


def top26(swt, az, zz, pa, pz, xs, base):
    """意図: 赤だけでなく青も測り、幅の中で一番高い髪の表面を返す。"""
    n = len(az); top = np.array(base, dtype=float)
    for i in range(n):
        hw = half26(float(xs[i]))
        for k in (-0.9, -0.45, 0.0, 0.45, 0.9):
            a_ = float(az[i] + math.degrees(hw * k * pa[i] / 0.095)); z_ = float(zz[i] + hw * k * pz[i])
            for tr in (swt, ON20['side']):
                r_ = hit20(tr, a_, z_)
                if r_ is not None:
                    top[i] = max(top[i], r_)
    pd = np.pad(top, 2, mode='edge')
    top = np.array([pd[i:i + 5].max() for i in range(n)])
    g_ = np.exp(-0.5 * (np.arange(-9, 10) / 3.0) ** 2); g_ = g_ / g_.sum()
    return np.convolve(np.pad(top, 9, mode='edge'), g_, mode='valid')


def bury26(c, ih):
    """意図: 耳に隠れる前の道が、青と赤の髪に潜っていないかを測る。"""
    P, N, X = c['P'], c['N'], c['x']; G_ = np.gradient(P, axis=0); bad = 0; n = 0; rows = []
    for i in range(0, ih + 1, 4):
        x = float(X[i])
        if x < 0.006 or P[i, 2] < 0.017:
            continue
        tg = G_[i] / np.linalg.norm(G_[i]); nn = N[i] - tg * float(N[i] @ tg); nn = nn / np.linalg.norm(nn)
        bn = np.cross(tg, nn); hw = half26(x); low = [None, None]
        for k in (-0.9, 0.0, 0.9):
            p = P[i] + bn * k * hw + nn * (1 - mix23(x)) * 0.014 * Hh
            a_ = math.degrees(math.atan2(p[1] - cl, p[0] - cf)); r_ = math.hypot(p[0] - cf, p[1] - cl); g = []
            for m, tr in enumerate((ON20['side'], ON20['sweep'])):
                h_ = hit20(tr, a_, float(p[2]))
                if h_ is not None:
                    v = r_ - h_; g.append(v); low[m] = v if low[m] is None else min(low[m], v)
            n += 1; bad += int(bool(g) and min(g) < -0.0002)
        rows.append([round(x * 1000, 1)] + [None if v is None else round(v * 1000, 1) for v in low])
    return bad / max(n, 1), rows

# ===== H27 =====
def mix23(x):
    """意図: 平たい毛束を作らず、最後まで三つ編みのままにする。"""
    return 0.0


def onhair27(c, swt, xe):
    """意図: 編み終わりの下に、肌や耳ではなく髪があるかを確かめる。"""
    P, N, X = c['P'], c['N'], c['x']
    at = lambda A, x: np.array([np.interp(x, X, A[:, k]) for k in range(3)])
    for x, hw in ((xe + 0.001, 0.0), (xe - 0.003, 0.004), (xe - 0.003, -0.004)):
        p = at(P, x); n = at(N, x); tg = at(P, x + 0.001) - at(P, x - 0.001)
        bn = np.cross(tg, n); bn = bn / np.linalg.norm(bn); p = p + bn * hw
        az = math.degrees(math.atan2(p[1] - cl, p[0] - cf)); z = float(p[2])
        hs = [h for h in (hit20(swt, az, z), hit20(ON20['side'], az, z)) if h is not None]
        if not hs or max(hs) < at18('raw', az, z) - 0.0005:
            return False
    return True


def tuck18(objs):
    """意図: 髪留めの下で編み込みを終わらせる。道の前半は H26 と同じ作り方にする。"""
    tuck_old20(objs)
    ON20['path'] = None
    if not ON20['on']:
        return
    pick = {o.name.split('.')[0]: o for o in objs}
    if 'h15_side' not in pick or 'h15_sweep' not in pick:
        raise RuntimeError('H27 stop: part_names')
    swt = tree18(pick['h15_sweep']); ON20['sweep'] = swt; ON20['side'] = tree18(pick['h15_side'])
    TT = np.linspace(0, 1, 161); old_ = [braidpt14(float(t)) for t in TT]
    c = path23(old_, TT, swt, -94.5, -97.5, 0.0); cx = c['x']; x0 = float(cx[0])
    xe = None
    for x in np.arange(0.0245, 0.0194, -0.0005):
        if onhair27(c, swt, float(x)):
            xe = float(x)
            break
    ok = xe is not None
    if not ok:
        xe = 0.0195
    dome = 0.0065; xs = xe - dome
    # 意図: 丸い端がかくつかないよう、最後の部分だけ点を細かく並べる。
    t = np.linspace(0, 1, 401); t1 = 140 / 169.0; t2 = 154 / 169.0
    v = np.clip((t - t2) / (1 - t2), 0.0, 1.0)
    X = np.where(t <= t2, np.interp(t, [0.0, t1, t2], [x0, 0.012, xs]), xs + dome * np.sin(0.5 * PI * v))
    cap = np.maximum(np.cos(0.5 * PI * v), 0.05)
    f = lambda A: np.stack([np.interp(X, cx, A[:, k]) for k in range(3)], axis=1)
    P = f(c['P']); N = f(c['N']); N = N / np.linalg.norm(N, axis=1, keepdims=True)
    U = np.interp(X, cx, c['u'])
    gx = np.linspace(x0, 0.030, 801)
    rate = np.array([(1 - sm((float(x) - 0.018) / 0.005)) / (0.20 * Hh) for x in gx])
    gp = np.concatenate([[0.0], np.cumsum(0.5 * (rate[1:] + rate[:-1]) * np.diff(gx))])
    gp = gp * (max(round(6 * float(gp[-1])), 1) / 6.0 / float(gp[-1]))
    lane = [int(round(math.sin(2 * PI * (float(gp[-1]) + j / 3.0)) / 0.866)) for j in range(3)]
    if sorted(lane) != [-1, 0, 1]:
        raise RuntimeError('H27 stop: lanes')
    ON20['path'] = {'t': t, 'P': P, 'N': N, 'u': U, 'x': X, 'ph': np.interp(X, gx, gp), 'cap': cap,
                    'lane': lane, 'xh': xe, 'xe': xe, 'len': xe - x0}
    MET['h20_path'] = {'end_mm_from_clip_base': round(xe * 1000, 1), 'end_on_hair': bool(ok),
                       'end_z': round(float(P[-1, 2]), 4), 'len_mm': round((xe - x0) * 1000, 1)}
    log('H27PATH', json.dumps(MET['h20_path']))


def braid11():
    """意図: 三つ編みの断面をそのまま丸く小さくして、端を閉じる。"""
    if ON20['path'] is None:
        return braid_old20()
    NT, NA = 170, 10; D = ON20['path']
    V = []; Fc = []; G = []; S = []; W = []
    for j in range(3):
        C = []; NN = []; H = []; A = []; B = []; US = []; TG = []; CP = []
        for i in range(NT):
            t = i / (NT - 1); p, n, u = at20(t)
            x = float(np.interp(t, D['t'], D['x'])); cp = float(np.interp(t, D['t'], D['cap']))
            tg = at20(min(t + 0.01, 1.0))[0] - at20(max(t - 0.01, 0.0))[0]; tg = tg / np.linalg.norm(tg)
            nn = n - tg * float(n @ tg); nn = nn / np.linalg.norm(nn); bn = np.cross(tg, nn)
            f = 2 * PI * (float(np.interp(t, D['t'], D['ph'])) + j / 3.0)
            en = sm(min(u, 1.0) / 0.08)
            kk = (1 - 0.25 * min(u, 1.0)) * (1 - 0.18 * sm((x - 0.004) / 0.018))
            h = Hh * (0.014 * en * (0.1 + 0.9 * cp) - 0.035 * (1 - en) + 0.012 * kk * cp * math.sin(2 * f))
            C.append(p + bn * 0.030 * Hh * kk * cp * math.sin(f) + nn * h)
            NN.append(nn); H.append(h); US.append(u); TG.append(tg); CP.append(cp)
            A.append(0.022 * Hh * kk * cp); B.append(0.015 * Hh * kk * cp)
        b0 = len(V)
        for i in range(NT):
            tg = C[min(i + 1, NT - 1)] - C[max(i - 1, 0)]; tg = tg / np.linalg.norm(tg)
            w = min(1.0, 2.0 * (1.0 - CP[i])); tg = tg * (1 - w) + TG[i] * w; tg = tg / np.linalg.norm(tg)
            b2 = np.cross(tg, NN[i]); b2 = b2 / np.linalg.norm(b2); n2 = np.cross(b2, tg)
            hold = sm((US[i] - 0.80) / 0.15)
            for m in range(NA):
                a_ = 2 * PI * m / NA; dn = B[i] * math.sin(a_)
                if hold > 0:
                    HOLD18[('h15_braid', len(V))] = hold
                V.append(C[i] + b2 * A[i] * math.cos(a_) + n2 * dn)
                G.append(gap11(H[i] + dn)); S.append(-0.05); W.append(0.7)
        Fc += grid_faces(NT, NA, b0, True)
    MET['braid_turns'] = round(float(D['ph'][-1]), 4)
    return V, Fc, G, S, W


def end20(objs):
    """意図: 丸い端が見えている割合と、下の髪に潜った割合を数える。"""
    Q = verts17(objs[-2]); L = to_local(Q); T = [tree18(o) for o in objs[:-2]] + [seen18()]; out = {}
    ix = [i for i in range(len(Q)) if (i // 10) % 170 >= 154]
    for yd in (0, 315, 270, 225):
        y = math.radians(yd); d = Fv * math.cos(y) + Lv * math.sin(y)
        k = sum(1 for i in ix if all(t_.ray_cast(Vector(Q[i] + d * 0.5), Vector(-d), 0.4985)[0] is None for t_ in T))
        out['%03d' % yd] = {'dome_shown': round(k / len(ix), 3)}
    bad = 0
    for i in ix:
        q = L[i]; az = math.degrees(math.atan2(q[1] - cl, q[0] - cf)); r = math.hypot(q[0] - cf, q[1] - cl)
        hs = [h for h in (hit20(ON20['sweep'], az, float(q[2])), hit20(ON20['side'], az, float(q[2]))) if h is not None]
        bad += int(bool(hs) and r < max(hs) - 0.0002)
    out['dome_bury'] = round(bad / len(ix), 3)
    return out

# ===== H28 =====
EM28 = {}
XC28 = -0.0323 * Hh
ZC28 = 0.030 - 0.155 * Hh
braid_old28 = braid11


def dep28(tr, x, z):
    """意図: 真横から見た時の、面の張り出し量を測る。"""
    o0 = Vector(to_world(np.array([cf + x, cl - 0.2, z])))
    h = tr.ray_cast(o0, Vector(Lv), 0.19)
    return None if h[0] is None else 0.2 - h[3]


def hair28(x, z):
    v = [dep28(t_, x, z) for t_ in EM28['T']]
    v = [q for q in v if q is not None]
    return max(v) if v else None


def contour28():
    """意図: 真横から見える耳の輪郭を、髪と肌の前後関係から求める。"""
    A = np.arange(56.0, 246.1, 2.0); R = np.full(len(A), np.nan); rr = np.arange(0.008, 0.0451, 0.0005)
    for i, a_ in enumerate(A):
        ca, sa = math.cos(math.radians(a_)), math.sin(math.radians(a_)); run = 0
        for r in rr:
            x = XC28 + r * ca; z = ZC28 + r * sa
            h = hair28(x, z); q = dep28(seen18(), x, z)
            run = run + 1 if h is not None and (q is None or h > q) else 0
            if run == 3:
                R[i] = r - 0.001
                break
    ok = ~np.isnan(R)
    if ok.mean() < 0.7:
        raise RuntimeError('H28 stop: ear_contour %.2f' % float(ok.mean()))
    R = np.interp(A, A[ok], R[ok])
    p = np.pad(R, 2, mode='edge'); R = np.median(np.stack([p[k:k + len(R)] for k in range(5)]), axis=0)
    g = np.exp(-0.5 * (np.arange(-4, 5) / 1.8) ** 2); g = g / g.sum()
    EM28['a'] = A; EM28['r'] = np.convolve(np.pad(R, 4, mode='edge'), g, mode='valid')
    log('H28EAR', json.dumps({'found': round(float(ok.mean()), 2),
                              'r_mm': [round(float(np.interp(q, A, EM28['r'])) * 1000, 1) for q in (70, 90, 110, 135, 160, 180, 200, 225, 240)]}))


def delta28(x, z):
    """意図: 耳の輪郭からの距離。外側が正、耳の内側が負。"""
    dx = x - XC28; dz = z - ZC28; a_ = math.degrees(math.atan2(dz, dx)) % 360.0
    if not 56.0 <= a_ <= 246.0:
        return 0.02
    return math.hypot(dx, dz) - float(np.interp(a_, EM28['a'], EM28['r']))


def ground28():
    """意図: 編み込みの下にある髪の面を、なめらかな地図にする。"""
    xs = np.arange(-0.028, 0.0141, 0.001); zs = np.arange(0.002, 0.0421, 0.001)
    g = np.full((len(zs), len(xs)), np.nan)
    for i, z in enumerate(zs):
        for j, x in enumerate(xs):
            h = hair28(float(x), float(z))
            if delta28(float(x), float(z)) < -0.001 or h is None:
                q = dep28(seen18(), float(x), float(z))
                if q is not None:
                    h = q - 0.003 if h is None else min(h, q - 0.0025)
            if h is not None:
                g[i, j] = h
    g = np.where(np.isnan(g), np.nanmedian(g), g)
    for f in (np.max, np.mean, np.mean):
        p = np.pad(g, 1, mode='edge'); n0, n1 = g.shape
        g = f(np.stack([p[a_:a_ + n0, b_:b_ + n1] for a_ in range(3) for b_ in range(3)]), axis=0)
    EM28['g'] = g


def gd28(x, z):
    g = EM28['g']
    u = cl15((x + 0.028) / 0.001, 0.0, g.shape[1] - 1.001); v = cl15((z - 0.002) / 0.001, 0.0, g.shape[0] - 1.001)
    j = int(u); i = int(v); fx = u - j; fy = v - i
    return float((g[i, j] * (1 - fx) + g[i, j + 1] * fx) * (1 - fy) + (g[i + 1, j] * (1 - fx) + g[i + 1, j + 1] * fx) * fy)


def tuck18(objs):
    """意図: 髪留めまでは H27 と同じ道にし、その先を耳の上の縁の裏へ延ばす。"""
    tuck_old20(objs)
    ON20['path'] = None
    if not ON20['on']:
        return
    pick = {o.name.split('.')[0]: o for o in objs}
    if 'h15_side' not in pick or 'h15_sweep' not in pick:
        raise RuntimeError('H28 stop: part_names')
    swt = tree18(pick['h15_sweep']); ON20['sweep'] = swt; ON20['side'] = tree18(pick['h15_side'])
    EM28['T'] = [tree18(o) for o in objs]
    contour28(); ground28()
    TT = np.linspace(0, 1, 161); old_ = [braidpt14(float(t)) for t in TT]
    c = path23(old_, TT, swt, -94.5, -97.5, 0.0); cx = c['x']; x0 = float(cx[0]); xj = 0.018
    at = lambda A, x: np.array([np.interp(x, cx, A[:, k]) for k in range(3)])
    p0 = at(c['P'], xj); tg = p0 - at(c['P'], xj - 0.003); n0 = at(c['N'], xj)
    a0 = np.array([p0[0] - cf, p0[2]]); t2d = np.array([tg[0], tg[2]]); t2d = t2d / np.linalg.norm(t2d)
    an = math.radians(92.0); rt = float(np.interp(92.0, EM28['a'], EM28['r'])) - 0.005
    a2 = np.array([XC28 + rt * math.cos(an), ZC28 + rt * math.sin(an)]); ln = float(np.linalg.norm(a2 - a0))
    if not 0.007 < ln < 0.032 or a2[1] > a0[1] - 0.004:
        raise RuntimeError('H28 stop: ear_target %.1f mm' % (ln * 1000))
    a1 = a0 + t2d * 0.40 * ln
    s = np.linspace(0, 1, 81)[:, None]; xz = (1 - s) ** 2 * a0 + 2 * (1 - s) * s * a1 + s ** 2 * a2
    d0 = (cl - p0[1]) - gd28(float(a0[0]), float(a0[1]))
    dd = np.array([gd28(float(q[0]), float(q[1])) + d0 * (1 - sm(float(k) / 0.6)) for q, k in zip(xz, s[:, 0])])
    ext = np.stack([cf + xz[:, 0], cl - dd, xz[:, 1]], axis=1)
    cum = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(ext, axis=0), axis=1))])
    k0 = cx < xj - 0.0001
    nx = np.concatenate([cx[k0], xj + cum]); nP = np.concatenate([c['P'][k0], ext])
    nN = np.concatenate([c['N'][k0], np.repeat(n0[None, :], len(ext), axis=0)])
    xe = float(nx[-1]); gx = np.arange(x0, xe, 0.00025); gx = np.append(gx, xe)
    P1 = np.stack([np.interp(gx, nx, nP[:, k]) for k in range(3)], axis=1)
    g_ = np.exp(-0.5 * (np.arange(-15, 16) / 5.0) ** 2); g_ = g_ / g_.sum()
    P2 = np.stack([np.convolve(np.pad(P1[:, k], 15, mode='reflect', reflect_type='odd'), g_, mode='valid') for k in range(3)], axis=1)
    w = np.array([sm((float(x) - 0.0145) / 0.0025) for x in gx])[:, None]; P1 = P1 * (1 - w) + P2 * w
    dome = 0.0065; xs = xe - dome
    t = np.linspace(0, 1, 401); t1 = 140 / 169.0; t2 = 154 / 169.0
    v = np.clip((t - t2) / (1 - t2), 0.0, 1.0)
    X = np.where(t <= t2, np.interp(t, [0.0, t1, t2], [x0, 0.012, xs]), xs + dome * np.sin(0.5 * PI * v))
    cap = np.maximum(np.cos(0.5 * PI * v), 0.05)
    P = np.stack([np.interp(X, gx, P1[:, k]) for k in range(3)], axis=1)
    N = np.stack([np.interp(X, nx, nN[:, k]) for k in range(3)], axis=1); N = N / np.linalg.norm(N, axis=1, keepdims=True)
    U = np.interp(X, cx, c['u'])
    hx = np.linspace(x0, 0.030, 801)
    rate = np.array([(1 - sm((float(x) - 0.018) / 0.005)) / (0.20 * Hh) for x in hx])
    gp = np.concatenate([[0.0], np.cumsum(0.5 * (rate[1:] + rate[:-1]) * np.diff(hx))])
    gp = gp * (max(round(6 * float(gp[-1])), 1) / 6.0 / float(gp[-1]))
    lane = [int(round(math.sin(2 * PI * (float(gp[-1]) + j / 3.0)) / 0.866)) for j in range(3)]
    if sorted(lane) != [-1, 0, 1]:
        raise RuntimeError('H28 stop: lanes')
    ON20['path'] = {'t': t, 'P': P, 'N': N, 'u': U, 'x': X, 'ph': np.interp(X, hx, gp), 'cap': cap,
                    'lane': lane, 'xh': xe, 'xe': xe, 'len': xe - x0}
    MET['h20_path'] = {'end_mm_from_clip_base': round(xe * 1000, 1), 'ext_mm': round(float(cum[-1]) * 1000, 1),
                       'end_z': round(float(P[-1, 2]), 4), 'len_mm': round((xe - x0) * 1000, 1)}
    log('H28PATH', json.dumps(MET['h20_path']))


def braid11():
    """意図: 幅は保ち、耳の近くだけ厚みを薄くして、耳の縁の裏へ収める。"""
    V, Fc, G, S, W = braid_old28()
    if ON20['path'] is None:
        return V, Fc, G, S, W
    kc = 0.0020 / 0.0066
    for i in range(len(V)):
        if (i // 10) % 170 < 130:
            continue
        x = float(V[i][0] - cf); d = float(cl - V[i][1]); z = float(V[i][2]); dl = delta28(x, z)
        if dl > 0.005:
            continue
        g = gd28(x, z); k = kc + (1 - kc) * sm(dl / 0.005)
        if d > g:
            d = g + (d - g) * k
        if dl < -0.001:
            q = dep28(seen18(), x, z)
            if q is not None:
                d = min(d, q - 0.0008)
        V[i] = np.array([V[i][0], cl - d, V[i][2]])
    return V, Fc, G, S, W


def lock28(objs):
    """意図: 耳の後ろのすき間を、後ろ髪から続く小さな毛束でふさぐ。"""
    name = 'h15_side.ear'; NR, NC = 36, 11
    A = np.linspace(92.0, 236.0, NR); L = np.zeros((NR, NC)); C = np.zeros((NR, NC)); XZ = np.zeros((NR, NC, 2)); ed = []
    for i, a_ in enumerate(A):
        a_ = float(a_); r0 = float(np.interp(a_, EM28['a'], EM28['r'])); e = sm((a_ - 94.0) / 12.0) * (1 - sm((a_ - 220.0) / 15.0)); ed.append(e)
        wi = 0.0004 + 0.0026 * sm((a_ - 110.0) / 50.0) * (1 - sm((a_ - 195.0) / 33.0)); wo = 0.0085
        for j in range(NC):
            v = j / (NC - 1); r = r0 + wo - (wo + wi) * v
            x = XC28 + r * math.cos(math.radians(a_)); z = ZC28 + r * math.sin(math.radians(a_)); XZ[i, j] = (x, z)
            q = [h for h in (hair28(x, z), dep28(seen18(), x, z)) if h is not None]
            L[i, j] = max(q) if q else np.nan
            top_ = -0.0010 + 0.0023 * sm(v / 0.35) - 0.0004 * sm((v - 0.7) / 0.3)
            C[i, j] = -0.0012 + (top_ + 0.0012) * e
    if np.isnan(L).mean() > 0.3:
        raise RuntimeError('H28 stop: lock_no_surface')
    L = np.where(np.isnan(L), np.nanmin(L), L)
    p = np.pad(L, ((1, 1), (0, 0)), mode='edge'); L = np.max(np.stack([p[:-2], p[1:-1], p[2:]]), axis=0)
    for _ in range(2):
        p = np.pad(L, ((1, 1), (0, 0)), mode='edge'); L = 0.25 * p[:-2] + 0.5 * p[1:-1] + 0.25 * p[2:]
    lo = L + C; D = lo.copy()
    for _ in range(400):
        q = 0.25 * (D[:-2, 1:-1] + D[2:, 1:-1] + D[1:-1, :-2] + D[1:-1, 2:])
        D[1:-1, 1:-1] = np.maximum(q, lo[1:-1, 1:-1])
    FLOW.clear(); V = []; G = []; S = []; W = []; FL = []
    for i in range(NR):
        for j in range(NC):
            x, z = float(XZ[i, j, 0]), float(XZ[i, j, 1]); v = j / (NC - 1)
            HOLD18[(name, len(V))] = 1.0
            V.append(np.array([cf + x, cl - D[i, j], z])); G.append(0.0); S.append(0.0)
            W.append(0.55 * ed[i] * sm((v - 0.8) / 0.2))
            FL.append(flow11(PE15 - 10.0 * (1 - v), l_of_z(math.atan2(-D[i, j], x), z)))
    o = finalize11(name, (V, grid_faces(NR, NC, 0), G, S, W, FL), M_OUT)
    fl_ = np.array(FLOW, float); FLOW.clear()
    s = {'kind': 'cap', 'n': (NR, NC), 'row': (0, 0, 0, 0, 0, 0, 1.0), 'id': 500, 'rect': (2432, 0, 128, 512), 'base': 0}
    g = fl_[:NR * NC].reshape(NR, NC, 2); s['th'] = g[0, :, 0].copy(); s['L'] = g[:, :, 1].copy()
    PARTS12.append((o, [s], False)); objs.insert(len(objs) - 2, o)
    T = [tree18(q) for q in objs[:-2]] + [seen18()]; B = verts17(objs[-2]); K = to_local(B)
    ix = [i for i in range(len(B)) if (i // 10) % 170 >= 130 and delta28(float(K[i, 0] - cf), float(K[i, 2])) < -0.002]
    Z = verts17(o); T2 = [tree18(q) for q in objs[:-3]] + [seen18()]; out = {'behind_n': len(ix)}
    iv = [i * NC + j for i in range(NR) if ed[i] > 0.9 for j in range(4, NC)]
    for yd in (0, 315, 270, 225):
        y = math.radians(yd); d = Fv * math.cos(y) + Lv * math.sin(y)
        see = lambda p, tt: all(t_.ray_cast(Vector(p + d * 0.5), Vector(-d), 0.4985)[0] is None for t_ in tt)
        out['%03d' % yd] = {'braid_behind_seen': sum(see(B[i], T) for i in ix), 'lock_shown': round(sum(see(Z[i], T2) for i in iv) / max(len(iv), 1), 3)}
    out['lift_mm'] = [round(float((D - L)[i, 3:].max()) * 1000, 1) for i in range(0, NR, 5)]
    log('H28LOCK', json.dumps(out))

# ===== H29 =====
def tuck18(objs):
    """意図: 編み込みを内側へ潜らせず、耳の上の縁まで太いまま延ばす。"""
    tuck_old20(objs)
    ON20['path'] = None
    if not ON20['on']:
        return
    pick = {o.name.split('.')[0]: o for o in objs}
    if 'h15_side' not in pick or 'h15_sweep' not in pick:
        raise RuntimeError('H29 stop: part_names')
    swt = tree18(pick['h15_sweep']); ON20['sweep'] = swt; ON20['side'] = tree18(pick['h15_side'])
    EM28['T'] = [tree18(o) for o in objs]
    contour28()
    TT = np.linspace(0, 1, 161); old_ = [braidpt14(float(t)) for t in TT]
    c = path23(old_, TT, swt, -94.5, -97.5, 0.0); cx = c['x']; x0 = float(cx[0]); xj = 0.018
    at = lambda A, x: np.array([np.interp(x, cx, A[:, k]) for k in range(3)])
    p0 = at(c['P'], xj); tg = p0 - at(c['P'], xj - 0.003); n0 = at(c['N'], xj)
    a0 = np.array([p0[0] - cf, p0[2]]); t2d = np.array([tg[0], tg[2]]); t2d = t2d / np.linalg.norm(t2d)
    an = math.radians(102.0); rt = float(np.interp(102.0, EM28['a'], EM28['r'])) + 0.0015
    a2 = np.array([XC28 + rt * math.cos(an), ZC28 + rt * math.sin(an)]); ln = float(np.linalg.norm(a2 - a0))
    if not 0.004 < ln < 0.032 or a2[1] > a0[1] - 0.003:
        raise RuntimeError('H29 stop: ear_target %.1f mm' % (ln * 1000))
    a1 = a0 + t2d * 0.40 * ln
    s = np.linspace(0, 1, 81)[:, None]; xz = (1 - s) ** 2 * a0 + 2 * (1 - s) * s * a1 + s ** 2 * a2
    dd = (cl - p0[1]) - 0.002 * s[:, 0] ** 2
    ext = np.stack([cf + xz[:, 0], cl - dd, xz[:, 1]], axis=1)
    # 意図: 幅の中の場所ごとに、耳の縁までの残りの長さを測る。
    T2 = (a2 - a1) / np.linalg.norm(a2 - a1); B2 = np.array([-T2[1], T2[0]])
    bs = np.arange(-0.012, 0.01201, 0.0005); es = []
    for b_ in bs:
        hit = 0.003
        for t_ in np.arange(-0.006, 0.00301, 0.0002):
            q = a2 + B2 * float(b_) + T2 * float(t_)
            if delta28(float(q[0]), float(q[1])) <= -0.0003:
                hit = float(t_)
                break
        es.append(max(hit, -0.004))
    es = np.convolve(np.pad(np.array(es), 2, mode='edge'), np.ones(5) / 5.0, mode='valid')
    cum = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(ext, axis=0), axis=1))])
    k0 = cx < xj - 0.0001
    nx = np.concatenate([cx[k0], xj + cum]); nP = np.concatenate([c['P'][k0], ext])
    nN = np.concatenate([c['N'][k0], np.repeat(n0[None, :], len(ext), axis=0)])
    xe = float(nx[-1]); gx = np.arange(x0, xe, 0.00025); gx = np.append(gx, xe)
    P1 = np.stack([np.interp(gx, nx, nP[:, k]) for k in range(3)], axis=1)
    g_ = np.exp(-0.5 * (np.arange(-15, 16) / 5.0) ** 2); g_ = g_ / g_.sum()
    P2 = np.stack([np.convolve(np.pad(P1[:, k], 15, mode='reflect', reflect_type='odd'), g_, mode='valid') for k in range(3)], axis=1)
    w = np.array([sm((float(x) - 0.0145) / 0.0025) for x in gx])[:, None]; P1 = P1 * (1 - w) + P2 * w
    dome = 0.0060; xs = xe - dome
    t = np.linspace(0, 1, 401); t1 = 140 / 169.0; t2 = 154 / 169.0
    v = np.clip((t - t2) / (1 - t2), 0.0, 1.0)
    X = np.where(t <= t2, np.interp(t, [0.0, t1, t2], [x0, 0.012, xs]), xs + dome * np.sin(0.5 * PI * v))
    cap = np.maximum(np.cos(0.5 * PI * v), 0.05)
    P = np.stack([np.interp(X, gx, P1[:, k]) for k in range(3)], axis=1)
    N = np.stack([np.interp(X, nx, nN[:, k]) for k in range(3)], axis=1); N = N / np.linalg.norm(N, axis=1, keepdims=True)
    U = np.interp(X, cx, c['u'])
    hx = np.linspace(x0, xe, 801)
    rate = np.array([(1 - sm((float(x) - (xe - 0.005)) / 0.005)) / (0.20 * Hh) for x in hx])
    gp = np.concatenate([[0.0], np.cumsum(0.5 * (rate[1:] + rate[:-1]) * np.diff(hx))])
    gp = gp * (max(round(6 * float(gp[-1])), 1) / 6.0 / float(gp[-1]))
    lane = [int(round(math.sin(2 * PI * (float(gp[-1]) + j / 3.0)) / 0.866)) for j in range(3)]
    if sorted(lane) != [-1, 0, 1]:
        raise RuntimeError('H29 stop: lanes')
    ON20['path'] = {'t': t, 'P': P, 'N': N, 'u': U, 'x': X, 'ph': np.interp(X, hx, gp), 'cap': cap,
                    'lane': lane, 'xh': xe, 'xe': xe, 'xs': xs, 'len': xe - x0, 'bs': bs, 'es': es}
    MET['h20_path'] = {'end_mm_from_clip_base': round(xe * 1000, 1), 'ext_mm': round(float(cum[-1]) * 1000, 1),
                       'end_z': round(float(P[-1, 2]), 4), 'len_mm': round((xe - x0) * 1000, 1)}
    log('H29PATH', json.dumps(dict(MET['h20_path'], end_shape_mm=[round(float(np.interp(q, bs, es)) * 1000, 2) for q in (-0.008, -0.004, 0.0, 0.004, 0.008)])))


def braid11():
    """意図: 太さは変えず、端の線だけを耳の丸みに合わせる。"""
    V, Fc, G, S, W = braid_old28()
    D = ON20['path']
    if D is None:
        return V, Fc, G, S, W
    xw = 0.019; end = []
    for i in range(len(V)):
        row = (i // 10) % 170; t = row / 169.0; x = float(np.interp(t, D['t'], D['x']))
        if x <= xw:
            continue
        p = at20(t)[0]; g = at20(min(t + 0.01, 1.0))[0] - at20(t - 0.01)[0]
        tt = np.array([g[0], g[2]]); tt = tt / np.linalg.norm(tt); bb = np.array([-tt[1], tt[0]])
        q = np.array([V[i][0] - p[0], V[i][2] - p[2]])
        k = float(np.interp(float(q @ bb), D['bs'], D['es'])) * sm((x - xw) / (D['xs'] - xw))
        V[i] = np.array([V[i][0] + tt[0] * k, V[i][1], V[i][2] + tt[1] * k])
        if row == 154:
            end.append(delta28(float(V[i][0] - cf), float(V[i][2])) * 1000)
    log('H29END', json.dumps({'to_ear_mm': [round(min(end), 2), round(float(np.median(end)), 2), round(max(end), 2)]}))
    return V, Fc, G, S, W


def lock28(objs):
    """意図: すき間の奥だけを影色の毛束でふさぎ、後ろ髪の上には出さない。"""
    name = 'h15_side.ear'; NR, NC = 40, 11
    A = np.linspace(108.0, 240.0, NR); L = np.zeros((NR, NC)); XZ = np.zeros((NR, NC, 2)); C = np.zeros((NR, NC))
    for i, a_ in enumerate(A):
        a_ = float(a_); r0 = float(np.interp(a_, EM28['a'], EM28['r']))
        e = sm((a_ - 108.0) / 14.0) * (1 - sm((a_ - 224.0) / 16.0))
        for j in range(NC):
            r = r0 + 0.0070 - 0.0072 * j / (NC - 1)
            x = XC28 + r * math.cos(math.radians(a_)); z = ZC28 + r * math.sin(math.radians(a_)); XZ[i, j] = (x, z)
            q = [h for h in (hair28(x, z), dep28(seen18(), x, z)) if h is not None]
            L[i, j] = max(q) if q else np.nan
            C[i, j] = -0.0012 - 0.0020 * (1 - e)
    if np.isnan(L).mean() > 0.3:
        raise RuntimeError('H29 stop: lock_no_surface')
    L = np.where(np.isnan(L), np.nanmin(L), L); lo = L + C; D = lo.copy(); cov = np.zeros((NR, NC), bool)
    for i in range(NR):
        k = L[i] > L[i].max() - 0.006; k[-1] = True; cov[i] = k
        D[i] = np.interp(np.arange(NC), np.nonzero(k)[0], lo[i][k])
    for _ in range(3):
        p = np.pad(D, ((1, 1), (0, 0)), mode='edge'); D = 0.25 * p[:-2] + 0.5 * p[1:-1] + 0.25 * p[2:]
        D = np.where(cov, np.minimum(D, lo), D)
    FLOW.clear(); V = []; G = []; S = []; W = []; FL = []
    for i in range(NR):
        for j in range(NC):
            x, z = float(XZ[i, j, 0]), float(XZ[i, j, 1]); v = j / (NC - 1)
            HOLD18[(name, len(V))] = 1.0
            V.append(np.array([cf + x, cl - D[i, j], z])); G.append(0.0); S.append(-0.60); W.append(0.0)
            FL.append(flow11(PE15 - 10.0 * (1 - v), l_of_z(math.atan2(-D[i, j], x), z)))
    o = finalize11(name, (V, grid_faces(NR, NC, 0), G, S, W, FL), M_OUT)
    h_ = o.modifiers.get('hull')
    if h_ is not None:
        o.modifiers.remove(h_)
    fl_ = np.array(FLOW, float); FLOW.clear()
    s = {'kind': 'cap', 'n': (NR, NC), 'row': (0, 0, 0, 0, 0, 0, 1.0), 'id': 500, 'rect': (2432, 0, 128, 512), 'base': 0}
    g = fl_[:NR * NC].reshape(NR, NC, 2); s['th'] = g[0, :, 0].copy(); s['L'] = g[:, :, 1].copy()
    PARTS12.append((o, [s], False)); objs.insert(len(objs) - 2, o)
    T = [tree18(q) for q in objs[:-3]] + [seen18()]; Z = verts17(o); out = {}
    for yd in (0, 315, 270, 225):
        y = math.radians(yd); d = Fv * math.cos(y) + Lv * math.sin(y)
        out['%03d' % yd] = round(float(np.mean([all(t_.ray_cast(Vector(p + d * 0.5), Vector(-d), 0.4985)[0] is None for t_ in T) for p in Z])), 3)
    log('H29LOCK', json.dumps({'shown': out, 'wall_mm': [round(float(D[i].max() - D[i, -1]) * 1000, 1) for i in range(0, NR, 5)]}))

# ===== H30 =====
# 意図: 黒い線を読んだ画素の位置(960x960、正面の耳の絵)。
LINE30 = [(350, 0), (310, 50), (272, 112), (250, 165), (242, 215), (242, 320), (245, 350),
          (255, 405), (264, 440), (280, 490), (300, 530), (325, 562)]


def braid11():
    """意図: 端を耳の縁で切らず、丸く閉じたまま耳の裏へ入れる。"""
    return braid_old28()


def samp30(g, X, Z, x0, z0, st):
    """意図: 地図の値を、点の間もなめらかに読む。"""
    u = np.clip((X - x0) / st, 0.0, g.shape[1] - 1.001); v = np.clip((Z - z0) / st, 0.0, g.shape[0] - 1.001)
    j = u.astype(int); i = v.astype(int); fx = u - j; fy = v - i
    return (g[i, j] * (1 - fx) + g[i, j + 1] * fx) * (1 - fy) + (g[i + 1, j] * (1 - fx) + g[i + 1, j + 1] * fx) * fy


def press30(objs):
    """意図: 編み込みを黒い線の内側へ寄せ、下の髪も重なりの順番を保って押し込む。"""
    k = 0.62 * Hh / 960.0
    lz = np.array([0.030 - (p[1] - 480) * k for p in LINE30])[::-1]
    ld = np.array([0.075 - (p[0] - 480) * k for p in LINE30])[::-1] - 0.0008
    zE = float(lz[0]); zT = float(lz[-1])
    # 意図: 真横から見た場所ごとに、髪の表面と頭の肌の位置を測る。
    st = 0.0015; gx = np.arange(-0.085, 0.1051, st); gz = np.arange(-0.045, 0.1351, st)
    H = np.full((len(gz), len(gx)), np.nan); K = H.copy(); ear = np.zeros(H.shape, bool)
    for i, z in enumerate(gz):
        for j, x in enumerate(gx):
            x_, z_ = float(x), float(z)
            h = hair28(x_, z_); q = dep28(seen18(), x_, z_)
            if h is not None:
                H[i, j] = h
            if q is not None:
                K[i, j] = q
            dx = x_ - XC28; dz = z_ - ZC28; a_ = math.degrees(math.atan2(dz, dx)) % 360.0
            lim = float(np.interp(a_, EM28['a'], EM28['r'])) + 0.003 if 56.0 <= a_ <= 246.0 else 0.028
            ear[i, j] = math.hypot(dx, dz) < lim
    bad = np.isnan(K) | ear
    if bad.mean() > 0.8:
        raise RuntimeError('H30 stop: skin_map')
    K = np.where(bad, float(np.nanmedian(K[~bad])), K)
    for _ in range(3000):
        p = np.pad(K, 1, mode='edge')
        K = np.where(bad, 0.25 * (p[:-2, 1:-1] + p[2:, 1:-1] + p[1:-1, :-2] + p[1:-1, 2:]), K)
    H = np.where(np.isnan(H), K + 0.003, H)
    def soft(g, fs):
        for f in fs:
            p = np.pad(g, 1, mode='edge'); n0, n1 = g.shape
            g = f(np.stack([p[a_:a_ + n0, b_:b_ + n1] for a_ in range(3) for b_ in range(3)]), axis=0)
        return g
    K = soft(K, (np.mean, np.mean)) + 0.0012; H = soft(H, (np.max, np.mean, np.mean))
    mp = lambda g, X, Z: samp30(g, X, Z, float(gx[0]), float(gz[0]), st)

    braid, clip = objs[-2], objs[-1]
    B = to_local(verts17(braid)); BX, BD, BZ = B[:, 0] - cf, cl - B[:, 1], B[:, 2]
    zs = np.arange(zE + 0.001, 0.130, 0.001); T = np.full(len(zs), np.nan); XC = T.copy()
    for i, z in enumerate(zs):
        q = np.abs(BZ - z) < 0.0025
        if q.any():
            T[i] = BD[q].max(); XC[i] = np.median(BX[q])
    ok = ~np.isnan(T)
    if ok.sum() < 40:
        raise RuntimeError('H30 stop: braid_rows')
    T = np.interp(zs, zs[ok], T[ok]); XC = np.interp(zs, zs[ok], XC[ok])
    s = np.maximum(T - np.interp(zs, lz, ld), 0.0) * np.array([1 - sm((float(z) - zT) / 0.018) for z in zs])
    p = np.pad(s, 3, mode='edge'); s = np.max(np.stack([p[i:i + len(s)] for i in range(7)]), axis=0)
    g_ = np.exp(-0.5 * (np.arange(-9, 10) / 3.0) ** 2); g_ = g_ / g_.sum()
    s = np.convolve(np.pad(s, 9, mode='edge'), g_, mode='valid')
    XC = np.convolve(np.pad(XC, 9, mode='edge'), g_, mode='valid')

    def low(X, Z, S):
        h = mp(H, X, Z); g = mp(K, X, Z)
        return h, g, np.maximum(h - S, np.minimum(h, g + 0.0012))

    # 意図: 青と赤は、表面から肌までの間を縮めて押し込む。
    moved = {}
    for o in objs[:-2]:
        L = to_local(verts17(o)); X, D, Z = L[:, 0] - cf, cl - L[:, 1], L[:, 2]
        dx = X - np.interp(Z, zs, XC)
        w = np.where(dx > 0, 1 - ss19((dx - 0.013) / 0.028), 1 - ss19((-dx - 0.010) / 0.024))
        S = np.interp(Z, zs, s) * w * (1 - ss19((zE - Z) / 0.045))
        S = np.where(D > 0.02, S, 0.0)
        h, g, hn = low(X, Z, S)
        r = (hn - g) / np.maximum(h - g, 1e-6)
        D2 = np.where((S > 1e-5) & (D > g) & (h > g + 0.0002), g + (D - g) * np.clip(r, 0.0, 1.0), D)
        L[:, 1] = cl - D2
        for v, q in zip(o.data.vertices, to_world(L)):
            v.co = Vector(q)
        o.data.update()
        moved[o.name.split('.')[0]] = round(float((D - D2).max()) * 1000, 1)

    # 意図: 編み込みは厚みをできるだけ保ち、場所が足りない所だけ薄くする。
    info = {}
    def shift(X, D, Z):
        S = np.interp(Z, zs, s); h, g, hn = low(X, Z, S); e = hn - (h - S)
        den = np.maximum(np.interp(Z, zs, T) - h, 0.004)
        e2 = np.maximum(e - 0.5 * den, 0.0); e1 = e - e2; fr = np.clip((D - h) / den, 0.0, 1.0)
        info['thin_min'] = round(float((1 - e1 / den).min()), 2); info['short_mm'] = round(float(e2.max()) * 1000, 1)
        return D - S + e2 + e1 * (1 - fr)
    C = to_local(verts17(clip)); CX, CD, CZ = C[:, 0] - cf, cl - C[:, 1], C[:, 2]
    t0 = tree18(braid)
    CD2 = shift(CX, CD, CZ); BD2 = shift(BX, BD, BZ); tuck = 0
    BD2, tuck = tuck31(BX, BD2, BZ)
    B[:, 1] = cl - BD2
    for v, q in zip(braid.data.vertices, to_world(B)):
        v.co = Vector(q)
    braid.data.update()
    t1_ = tree18(braid); sink = [0.0]
    for i in range(len(C)):
        a_ = dep28(t0, float(CX[i]), float(CZ[i])); b_ = dep28(t1_, float(CX[i]), float(CZ[i]))
        if a_ is not None and b_ is not None:
            sink.append((CD[i] - a_) - (CD2[i] - b_))
    up = cl15(max(sink), 0.0, 0.004)
    C[:, 1] = cl - (CD2 + up)
    for v, q in zip(clip.data.vertices, to_world(C)):
        v.co = Vector(q)
    clip.data.update()

    q = (BZ > zE) & (BZ < zT); over = BD2[q] - np.interp(BZ[q], lz, ld)
    rows = []
    for y in (100, 200, 300, 400, 450, 500, 550):
        z = 0.030 - (y - 480) * k
        x = np.array([np.interp(z, zs, XC)]); zz = np.array([z])
        rows.append([y, round(float(np.interp(z, zs, s)) * 1000, 1), round(float((mp(H, x, zz) - mp(K, x, zz))[0]) * 1000, 1)])
    log('H30PRESS', json.dumps(dict(info, over_line_mm=round(float(over.max()) * 1000, 1), over_share=round(float((over > 0.001).mean()), 3),
                                    y_push_room_mm=rows, moved_mm=moved, tucked=tuck, clip_up_mm=round(up * 1000, 1))))
    TR = [tree18(o) for o in objs[:-2]] + [seen18()]; W = verts17(braid)
    ix = [i for i in range(len(W)) if (i // 10) % 170 >= 130 and delta28(float(BX[i]), float(BZ[i])) < -0.001]
    out = {'n': len(ix)}
    for yd in (0, 315, 270, 225):
        y = math.radians(yd); d = Fv * math.cos(y) + Lv * math.sin(y)
        out['%03d' % yd] = sum(all(t_.ray_cast(Vector(W[i] + d * 0.5), Vector(-d), 0.4985)[0] is None for t_ in TR) for i in ix)
    log('H30BEHIND', json.dumps(out))
    m = dict(metrics(objs)); MET['h11'].clear(); MET['h11'].update(m)

# ===== H31 =====
def fill31(v, what):
    """意図: 測れなかった所を前後の値で埋める。"""
    v = np.array(v, float); ok = ~np.isnan(v)
    if ok.mean() < 0.5:
        raise RuntimeError('H31 stop: %s' % what)
    return np.interp(np.arange(len(v)), np.nonzero(ok)[0], v[ok])


def even31(v, f=np.median):
    """意図: 飛び出した値を除き、なめらかな線にする。"""
    p = np.pad(v, 2, mode='edge'); v = f(np.stack([p[k:k + len(v)] for k in range(5)]), axis=0)
    g = np.exp(-0.5 * (np.arange(-6, 7) / 2.2) ** 2); g = g / g.sum()
    return np.convolve(np.pad(v, 6, mode='edge'), g, mode='valid')


def pol31(a_, of):
    """意図: 耳の輪郭からの距離で、真横の位置を決める。"""
    r = float(np.interp(a_, EM28['a'], EM28['r'])) + of
    return XC28 + r * math.cos(math.radians(a_)), ZC28 + r * math.sin(math.radians(a_))


def tuck31(X, D, Z):
    """意図: 先端を点ごとにつぶさず、段ごとにまとめて耳の縁の裏へ沈める。"""
    P = ON20['path']; D = D.copy(); R = (np.arange(len(D)) // 10) % 170
    xr = np.array([float(np.interp(r / 169.0, P['t'], P['x'])) for r in range(170)])
    AA = np.arange(70.0, 141.0, 2.0); rd = []
    for a_ in AA:
        q = dep28(seen18(), *pol31(float(a_), -0.0020)); rd.append(np.nan if q is None else q)
    rd = even31(fill31(rd, 'ear_rim'))
    dl = np.ones(len(D)); an = np.zeros(len(D))
    for i in np.nonzero(R >= 130)[0]:
        x, z = float(X[i]), float(Z[i])
        dl[i] = delta28(x, z); an[i] = math.degrees(math.atan2(z - ZC28, x - XC28)) % 360.0
    need = np.zeros(170); top_ = np.array([D[R == r].max() for r in range(170)])
    for r in range(130, 170):
        k = (R == r) & (dl < 0.0005)
        if k.any():
            need[r] = max(0.0, float((D[k] - (np.interp(np.clip(an[k], 84.0, 130.0), AA, rd) - 0.0015)).max()))
    need = np.maximum.accumulate(np.minimum(need, 0.012))
    # 意図: 耳へ入る手前 13 mm を使って、ゆるやかに沈める。
    s = np.array([max(need[q] * sm(1 - (xr[q] - xr[r]) / 0.013) for q in range(r, 170)) for r in range(170)])
    f = np.array([1 - 0.40 * sm((x - (xr[-1] - 0.015)) / 0.010) for x in xr])
    p = np.pad(top_, 2, mode='edge'); tp = np.mean(np.stack([p[k:k + 170] for k in range(5)]), axis=0)
    D = tp[R] - s[R] - (tp[R] - D) * f[R]
    n = 0; poke = 0
    for i in np.nonzero(dl < -0.0005)[0]:
        q = dep28(seen18(), float(X[i]), float(Z[i]))
        if q is None:
            continue
        if D[i] > q - 0.0006:
            D[i] = max(q - 0.0006, D[i] - 0.0015); n += 1
        poke += int(D[i] > q)
    sl = np.diff(s) / np.maximum(np.diff(xr), 1e-5)
    log('H31TIP', json.dumps({'sink_mm': round(float(s.max()) * 1000, 1), 'bend_deg': round(math.degrees(math.atan(float(sl[:154].max()))), 1),
                              'behind_n': int((dl < -0.0005).sum()), 'touch_n': n, 'poke_n': poke,
                              'rim_mm': [round(float(np.interp(q, AA, rd)) * 1000, 1) for q in (84, 94, 104, 114, 124)]}))
    return D, n


def lock31(objs):
    """意図: 耳の縁と後ろ髪の間に、影色のなめらかな面を張ってすき間をふさぐ。"""
    name = 'h15_side.ear'; EM28['T'] = [tree18(o) for o in objs[:-2]]
    OF = np.array([6.0, 4.5, 3.2, 2.3, 1.6, 0.9, 0.2, -1.2, -2.5]) / 1000
    FR = [1.0, 1.0, 1.0, 1.0, 0.67, 0.33, 0.0, 0.0, 0.0]
    DN = np.array([1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.8, 2.5]) / 1000
    NR, NC = 44, len(OF); A = np.linspace(102.0, 243.0, NR)
    M = []
    for j in range(4):
        v = [hair28(*pol31(float(a_), float(OF[j]))) for a_ in A]
        M.append(even31(fill31([np.nan if q is None else q for q in v], 'back_hair'), np.min) - 0.0015)
    v = [dep28(seen18(), *pol31(float(a_), -0.0015)) for a_ in A]
    Q_ = even31(fill31([np.nan if q is None else q for q in v], 'ear_back'))
    D = np.zeros((NR, NC))
    for i, a_ in enumerate(A):
        e = sm((float(a_) - 102.0) / 12.0) * (1 - sm((float(a_) - 226.0) / 17.0))
        for j in range(NC):
            b_ = Q_[i] - DN[j]; m = M[min(j, 3)][i]; o_ = min(m, b_ + (m - b_) * e)
            D[i, j] = b_ + (o_ - b_) * FR[j]
    FLOW.clear(); V = []; G = []; S = []; W = []; FL = []
    for i, a_ in enumerate(A):
        for j in range(NC):
            x, z = pol31(float(a_), float(OF[j])); d = float(D[i, j])
            HOLD18[(name, len(V))] = 1.0
            V.append(np.array([cf + x, cl - d, z])); G.append(0.0); S.append(-0.60); W.append(0.0)
            FL.append(flow11(PE15 - 10.0 * (1 - j / (NC - 1)), l_of_z(math.atan2(-d, x), z)))
    o = finalize11(name, (V, grid_faces(NR, NC, 0), G, S, W, FL), M_OUT)
    h_ = o.modifiers.get('hull')
    if h_ is not None:
        o.modifiers.remove(h_)
    fl_ = np.array(FLOW, float); FLOW.clear()
    s = {'kind': 'cap', 'n': (NR, NC), 'row': (0, 0, 0, 0, 0, 0, 1.0), 'id': 500, 'rect': (2432, 0, 128, 512), 'base': 0}
    g = fl_[:NR * NC].reshape(NR, NC, 2); s['th'] = g[0, :, 0].copy(); s['L'] = g[:, :, 1].copy()
    PARTS12.append((o, [s], False)); objs.insert(len(objs) - 2, o)
    T = [tree18(q) for q in objs[:-3]] + [tree18(objs[-2]), seen18()]; Z = verts17(o); out = {}
    for yd in (0, 315, 270, 225):
        y = math.radians(yd); d = Fv * math.cos(y) + Lv * math.sin(y)
        out['%03d' % yd] = round(float(np.mean([all(t_.ray_cast(Vector(p + d * 0.5), Vector(-d), 0.4985)[0] is None for t_ in T) for p in Z])), 3)
    log('H31LOCK', json.dumps({'shown': out, 'wall_mm': [round(float(D[i, 3] - D[i, 6]) * 1000, 1) for i in range(0, NR, 6)]}))


def dent31(objs):
    """意図: 編み込み側の輪郭のくびれを、正面から mm で測る。"""
    L = np.concatenate([to_local(verts17(o)) for o in objs[:-2]]); D = cl - L[:, 1]
    zs = np.arange(chin + 0.05 * Hh, top - 0.01, 0.005); R = []
    for z in zs:
        k = np.abs(L[:, 2] - z) < 0.004
        R.append(float(D[k].max()) if k.any() else 0.0)
    best = (0.0, 0.0)
    for i in range(1, len(zs) - 1):
        for a_ in range(i):
            for b_ in range(i + 1, len(zs)):
                best = max(best, (R[a_] + (R[b_] - R[a_]) * (i - a_) / (b_ - a_) - R[i], float(zs[i])))
    return [round(best[0] * 1000, 1), round(best[1], 3)]


def run31(objs):
    """意図: 押し込みの前後でくびれを比べ、最後にすき間をふさぐ。"""
    a_ = dent31(objs); press30(objs); b_ = dent31(objs)
    log('H31DENT', json.dumps({'before_mm_z': a_, 'after_mm_z': b_}))
    lock31(objs)

# ===== H32 =====
def hair32(T, x, z):
    """意図: 押し込んだ後の髪の表面を、真横から測る。"""
    v = [dep28(t_, x, z) for t_ in T]
    v = [q for q in v if q is not None]
    return max(v) if v else None


def tuck31(X, D, Z):
    """意図: 先の両脇を髪に埋めず、太く見えるまま耳の縁の裏へ入れる。"""
    P = ON20['path']; D = D.copy(); R = (np.arange(len(D)) // 10) % 170
    T = [tree18(o) for o in EM28['objs'][:-2]]
    xr = np.array([float(np.interp(r / 169.0, P['t'], P['x'])) for r in range(170)])
    AA = np.arange(70.0, 141.0, 2.0); rd = []
    for a_ in AA:
        q = dep28(seen18(), *pol31(float(a_), -0.0020)); rd.append(np.nan if q is None else q)
    rd = even31(fill31(rd, 'ear_rim'))
    tip = np.nonzero(R >= 130)[0]
    dl = np.ones(len(D)); an = np.zeros(len(D)); hv = np.full(len(D), np.nan)
    for i in tip:
        x, z = float(X[i]), float(Z[i])
        dl[i] = delta28(x, z); an[i] = math.degrees(math.atan2(z - ZC28, x - XC28)) % 360.0
        h = hair32(T, x, z)
        if h is not None:
            hv[i] = h
    need = np.zeros(170)
    for r in range(130, 170):
        k = (R == r) & (dl < 0.0005)
        if k.any():
            need[r] = max(0.0, float((D[k] - (np.interp(np.clip(an[k], 84.0, 130.0), AA, rd) - 0.0015)).max()))
    need = np.maximum.accumulate(np.minimum(need, 0.012))
    # 意図: 曲がりをゆるめるため、耳の手前 22 mm を使って沈める。
    s = np.array([max(need[q] * sm(1 - (xr[q] - xr[r]) / 0.022) for q in range(r, 170)) for r in range(170)])
    D = D - s[R]
    hi = np.array([D[R == r].max() for r in range(170)]); lo = np.array([D[R == r].min() for r in range(170)])
    raised = [0.0]; dive = 0; seen = []
    for i in tip:
        if np.isnan(hv[i]):
            continue
        r = R[i]; q_ = (D[i] - lo[r]) / max(hi[r] - lo[r], 1e-4)
        fl = hv[i] + 0.0022 * (q_ - 0.3) / 0.7
        if 70.0 <= an[i] <= 140.0:
            fl = min(fl, float(np.interp(an[i], AA, rd)) - 0.0006 + max(dl[i], 0.0) * 0.8)
        if fl > D[i]:
            u = (fl - D[i]) * sm(s[r] / 0.0015); D[i] += u; raised.append(u)
        # 意図: 耳の裏に入った先は髪の中へ沈め、後ろから切れ端を見せない。
        k = sm((-dl[i] - 0.001) / 0.003); lim = hv[i] - 0.0008
        if k > 0 and D[i] > lim:
            D[i] -= (D[i] - lim) * k; dive += 1
        if dl[i] > 0.001 and q_ > 0.5:
            seen.append(D[i] > hv[i])
    n = 0; poke = 0
    for i in np.nonzero(dl < -0.0005)[0]:
        q = dep28(seen18(), float(X[i]), float(Z[i]))
        if q is None:
            continue
        if D[i] > q - 0.0006:
            D[i] = max(q - 0.0006, D[i] - 0.0015); n += 1
        poke += int(D[i] > q)
    sl = np.diff(s) / np.maximum(np.diff(xr), 1e-5)
    log('H32TIP', json.dumps({'sink_mm': round(float(s.max()) * 1000, 1),
                              'bend_deg': round(math.degrees(math.atan(float(sl[:154].max()))), 1),
                              'raised_mm': round(float(max(raised)) * 1000, 1), 'dive_n': dive,
                              'above_hair': round(float(np.mean(seen)), 3) if seen else None,
                              'touch_n': n, 'poke_n': poke}))
    return D, n


def seat32(objs):
    """意図: 髪留めを編み込みの傾きに合わせ、浮かない高さへ付け直す。"""
    clip = objs[-1]; bt = tree18(objs[-2]); T = [tree18(o) for o in objs[:-1]]
    C = to_local(verts17(clip)); X, D, Z = C[:, 0] - cf, cl - C[:, 1], C[:, 2]
    b_ = [dep28(bt, float(x), float(z)) for x, z in zip(X, Z)]
    b_ = np.array([np.nan if q is None else q for q in b_], float); ok = ~np.isnan(b_)
    if ok.sum() < 12:
        raise RuntimeError('H32 stop: clip_no_braid')
    x0 = float(X.mean()); z0 = float(Z.mean())
    A = np.stack([np.ones(len(X)), X - x0, Z - z0], axis=1)
    fc = np.linalg.lstsq(A, D, rcond=None)[0]
    fb = np.linalg.lstsq(A[ok], b_[ok], rcond=None)[0]
    fb[1:] = np.clip(fb[1:], -0.9, 0.9)
    rs = D - A @ fc; D2 = A @ fb + rs
    al = [hair32(T, float(x), float(z)) for x, z in zip(X, Z)]
    al = np.array([np.nan if q is None else q for q in al], float)
    k = (rs >= np.median(rs)) & ~np.isnan(al)
    if not k.any():
        raise RuntimeError('H32 stop: clip_no_surface')
    D2 = D2 + float((al[k] + 0.0004 - D2[k]).max())
    C[:, 1] = cl - D2; W = to_world(C)
    for v, q in zip(clip.data.vertices, W):
        v.co = Vector(q)
    clip.data.update()
    TT = T + [seen18()]; sh = []
    for yd in (0, 315, 270):
        y = math.radians(yd); d = Fv * math.cos(y) + Lv * math.sin(y)
        sh.append(round(float(np.mean([all(t_.ray_cast(Vector(q + d * 0.5), Vector(-d), 0.4985)[0] is None for t_ in TT) for q in W])), 3))
    log('H32CLIP', json.dumps({'gap_before_mm': round(float(np.median(D[ok] - b_[ok])) * 1000, 1),
                               'gap_after_mm': round(float(np.median(D2[ok] - b_[ok])) * 1000, 1),
                               'move_mm': round(float(np.median(D2 - D)) * 1000, 1), 'shown_0_315_270': sh}))


def lock31(objs):
    """意図: 耳の縁の段を覆い、後ろ髪まで段差のない影色の面でつなぐ。"""
    name = 'h15_side.ear'; EM28['T'] = [tree18(o) for o in objs[:-2]]
    OF = np.array([6.0, 4.5, 3.2, 2.3, 1.6, 0.9, 0.2, -1.2, -2.5]) / 1000
    FR = [1.0, 1.0, 1.0, 1.0, 0.67, 0.33, 0.0, 0.0, 0.0]
    DN = np.array([1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.8, 2.5]) / 1000
    NR, NC = 72, len(OF); A = np.linspace(102.0, 243.0, NR)
    nn = lambda q: np.nan if q is None else q
    M = [even31(fill31([nn(hair28(*pol31(float(a_), float(OF[j])))) for a_ in A], 'back_hair'), np.min) - 0.0015 for j in range(4)]
    K = np.stack([fill31([nn(dep28(seen18(), *pol31(float(a_), float(o_)))) for a_ in A], 'skin') for o_ in OF], axis=1)
    KS = np.stack([even31(K[:, j]) for j in range(NC)], axis=1)
    # 意図: 耳の縁を1点で外しても奥へ飛ばないよう、3か所の一番外を使う。
    rim = [fill31([nn(dep28(seen18(), *pol31(float(a_), o_))) for a_ in A], 'ear_back') for o_ in (-0.0015, -0.0025, -0.0035)]
    Q_ = even31(np.max(np.stack(rim), axis=0))
    E_ = np.array([sm((float(a_) - 102.0) / 12.0) * (1 - sm((float(a_) - 226.0) / 17.0)) for a_ in A])
    D = np.zeros((NR, NC))
    for i in range(NR):
        for j in range(NC):
            b_ = Q_[i] - DN[j]; m = M[min(j, 3)][i]; o_ = min(m, b_ + (m - b_) * E_[i])
            D[i, j] = b_ + (o_ - b_) * FR[j]
    def cover(D):
        for j in range(NC):
            if OF[j] >= 0.0008:
                D[:, j] += np.maximum(KS[:, j] + 0.0007 - D[:, j], 0.0) * E_
        return D
    D = cover(D); st0 = float(np.abs(np.diff(D[:, 3:7], axis=0)).max())
    for _ in range(6):
        p = np.pad(D, ((1, 1), (0, 0)), mode='edge'); D = 0.25 * p[:-2] + 0.5 * p[1:-1] + 0.25 * p[2:]
    for j in range(4):
        D[:, j] = np.minimum(D[:, j], M[j])
    D = cover(D)
    for j in range(NC):
        if OF[j] < 0:
            D[:, j] = np.where(Q_ - K[:, j] < 0.006, np.minimum(D[:, j], K[:, j] - 0.0008), D[:, j])
    st1 = float(np.abs(np.diff(D[:, 3:7], axis=0)).max())
    FLOW.clear(); V = []; G = []; S = []; W = []; FL = []
    for i, a_ in enumerate(A):
        for j in range(NC):
            x, z = pol31(float(a_), float(OF[j])); d = float(D[i, j])
            HOLD18[(name, len(V))] = 1.0
            V.append(np.array([cf + x, cl - d, z])); G.append(0.0); S.append(-0.60); W.append(0.0)
            FL.append(flow11(PE15 - 10.0 * (1 - j / (NC - 1)), l_of_z(math.atan2(-d, x), z)))
    o = finalize11(name, (V, grid_faces(NR, NC, 0), G, S, W, FL), M_OUT)
    h_ = o.modifiers.get('hull')
    if h_ is not None:
        o.modifiers.remove(h_)
    fl_ = np.array(FLOW, float); FLOW.clear()
    s = {'kind': 'cap', 'n': (NR, NC), 'row': (0, 0, 0, 0, 0, 0, 1.0), 'id': 500, 'rect': (2432, 0, 128, 512), 'base': 0}
    g = fl_[:NR * NC].reshape(NR, NC, 2); s['th'] = g[0, :, 0].copy(); s['L'] = g[:, :, 1].copy()
    PARTS12.append((o, [s], False)); objs.insert(len(objs) - 2, o)
    log('H32LOCK', json.dumps({'step_mm': [round(st0 * 1000, 1), round(st1 * 1000, 1)],
                               'wall_mm': [round(float(D[i, 3] - D[i, 6]) * 1000, 1) for i in range(0, NR, 6)]}))


def run31(objs):
    """意図: 押し込み、髪留めの付け直し、すき間ふさぎの順に行う。"""
    EM28['objs'] = objs
    press30(objs); seat32(objs); lock31(objs)


# ===== H33 =====
def tuck31(X, D, Z):
    """意図: 先を耳の裏へ押し込まず、髪の上に乗せたまま丸く終わらせる。"""
    P = ON20['path']; D = D.copy(); R = (np.arange(len(D)) // 10) % 170
    T = [tree18(o) for o in EM28['objs'][:-2]]
    xr = np.array([float(np.interp(r / 169.0, P['t'], P['x'])) for r in range(170)])
    tip = np.nonzero(R >= 130)[0]; hv = np.full(len(D), np.nan)
    for i in tip:
        h = hair32(T, float(X[i]), float(Z[i]))
        if h is not None:
            hv[i] = h
    hi = np.array([D[R == r].max() for r in range(170)]); lo = np.array([D[R == r].min() for r in range(170)])
    rp = np.array([sm((float(x) - float(xr[140])) / 0.004) for x in xr])
    # 意図: 下側が髪から浮いている段だけ、まとめて下げる。
    fg = np.zeros(170)
    for r in range(130, 170):
        k = (R == r) & ~np.isnan(hv) & (D <= lo[r] + 0.35 * (hi[r] - lo[r]))
        if k.any():
            fg[r] = min(max(float(np.median(D[k] - hv[k])) + 0.0006, 0.0), 0.005)
    s = np.zeros(170); s[130:] = even31(fg[130:]) * rp[130:]
    q_ = (D - lo[R]) / np.maximum(hi[R] - lo[R], 1e-4)
    D = D - s[R]; raised = [0.0]; n = 0; seen = []
    # 意図: 上側が髪に埋まる所だけ持ち上げ、太さを見せる。
    for i in tip:
        if np.isnan(hv[i]):
            continue
        fl = hv[i] + 0.0030 * (q_[i] - 0.3) / 0.7
        if q_[i] > 0.3 and fl > D[i]:
            u = (fl - D[i]) * rp[R[i]]; D[i] += u; raised.append(u); n += 1
        if q_[i] > 0.5:
            seen.append(D[i] > hv[i])
    dl = [delta28(float(X[i]), float(Z[i])) for i in tip]
    log('H33TIP', json.dumps({'down_mm': round(float(s.max()) * 1000, 1), 'raised_mm': round(float(max(raised)) * 1000, 1),
                              'above_hair': round(float(np.mean(seen)), 3) if seen else None,
                              'to_ear_mm': round(float(min(dl)) * 1000, 1),
                              'thick_mm': [round(float(D[R == r].max() - D[R == r].min()) * 1000, 1) for r in (140, 150, 160)]}))
    return D, n


def seat33(objs):
    """意図: 髪留めを、耳に重ならない一番下まで下げて編み終わりに付ける。"""
    P = ON20['path']; clip = objs[-1]; bt = tree18(objs[-2]); T = [tree18(o) for o in objs[:-1]]
    C = to_local(verts17(clip)); X, D, Z = C[:, 0] - cf, cl - C[:, 1], C[:, 2]
    ox = X - X.mean(); oz = Z - Z.mean(); z_old = float(Z.mean()); best = None
    for c_ in np.arange(0.0020, 0.0166, 0.0005):
        t = float(np.interp(P['xe'] - float(c_), P['x'], P['t'])); p = at20(t)[0]
        X1 = ox + float(p[0]) - cf; Z1 = oz + float(p[2])
        m = min(delta28(float(x), float(z)) for x, z in zip(X1, Z1))
        if best is None or m > best[0]:
            best = (m, X1, Z1, float(c_))
        if m >= 0.0:
            break
    m, X, Z, c_ = best
    b_ = [dep28(bt, float(x), float(z)) for x, z in zip(X, Z)]
    b_ = np.array([np.nan if q is None else q for q in b_], float); ok = ~np.isnan(b_)
    if ok.sum() < 8:
        raise RuntimeError('H33 stop: clip_no_braid')
    x0 = float(X.mean()); z0 = float(Z.mean())
    A = np.stack([np.ones(len(X)), X - x0, Z - z0], axis=1)
    fc = np.linalg.lstsq(A, D, rcond=None)[0]; rs = D - A @ fc
    # 意図: 丸い端の落ち込みで傾かないよう、編み込みの上面だけに合わせる。
    fit = ok & (np.where(ok, b_, -9.0) >= float(np.median(b_[ok])) - 0.0030)
    fb = np.linalg.lstsq(A[fit], b_[fit], rcond=None)[0]; fb[1:] = np.clip(fb[1:], -0.7, 0.7)
    D2 = A @ fb + rs
    al = [hair32(T, float(x), float(z)) for x, z in zip(X, Z)]
    al = np.array([np.nan if q is None else q for q in al], float)
    k = (rs >= np.median(rs)) & ~np.isnan(al)
    if not k.any():
        raise RuntimeError('H33 stop: clip_no_surface')
    D2 = D2 + float((al[k] + 0.0004 - D2[k]).max())
    W = to_world(np.stack([X + cf, cl - D2, Z], axis=1))
    for v, q in zip(clip.data.vertices, W):
        v.co = Vector(q)
    clip.data.update()
    TT = T + [seen18()]; sh = []
    for yd in (0, 315, 270):
        y = math.radians(yd); d = Fv * math.cos(y) + Lv * math.sin(y)
        sh.append(round(float(np.mean([all(t_.ray_cast(Vector(q + d * 0.5), Vector(-d), 0.4985)[0] is None for t_ in TT) for q in W])), 3))
    log('H33CLIP', json.dumps({'down_mm': round((z_old - z0) * 1000, 1), 'to_ear_mm': round(m * 1000, 1),
                               'above_end_mm': round(c_ * 1000, 1), 'gap_mm': round(float(np.median(D2[ok] - b_[ok])) * 1000, 1),
                               'slope': [round(float(q), 2) for q in fb[1:]], 'shown_0_315_270': sh}))


def skin33(objs):
    """意図: 耳の上の縁で、髪の代わりに肌が見えている割合を測る。"""
    T = [tree18(o) for o in objs]; bad = []; n = 0
    for a_ in np.arange(74.0, 131.0, 2.0):
        for of in (0.0008, 0.0016, 0.0024, 0.0032):
            x, z = pol31(float(a_), of); q = dep28(seen18(), x, z); h = hair32(T, x, z); n += 1
            if q is not None and (h is None or q > h):
                bad.append(float(a_))
    log('H33EDGE', json.dumps({'skin_share': round(len(bad) / n, 3), 'at_deg': sorted(set(bad))}))


def run31(objs):
    """意図: 押し込み、髪留めの付け直し、すき間ふさぎの順に行う。"""
    EM28['objs'] = objs
    press30(objs); seat33(objs); lock31(objs); skin33(objs)


# ===== H34 =====
def color34(objs):
    """意図: すき間をふさぐ面を、真横で隣り合う髪と同じ色にする。"""
    o = next((q for q in objs if q.name.startswith('h15_side.ear')), None)
    if o is None:
        raise RuntimeError('H34 stop: lock_missing')
    im = bpy.data.images.load(os.path.join(argv[4], 'h15_ear_270.png'))
    w_, h_ = im.size[0], im.size[1]
    px = np.array(im.pixels[:], np.float32).reshape(h_, w_, 4)[:, :, :3]
    bpy.data.images.remove(im)
    k = 0.62 * Hh / w_
    AA = np.arange(118.0, 171.0, 2.0); L = []
    for a_ in AA:
        c_ = []
        for da in (-1.5, 0.0, 1.5):
            for of in np.arange(0.0050, 0.0081, 0.0003):
                x, z = pol31(float(a_ + da), float(of))
                u = int(round(w_ / 2 + x / k)); v = int(round(h_ / 2 - (z - 0.030) / k))
                if 0 <= u < w_ and 0 <= v < h_:
                    c_.append(px[h_ - 1 - v, u])
        if not c_:
            raise RuntimeError('H34 stop: sample_out')
        L.append(np.median(np.array(c_), axis=0))
    L = np.array(L, float)
    L = np.stack([even31(L[:, m]) for m in range(3)], axis=1)
    if float(L.min()) < 0.5 or float((L.max(axis=1) - L.min(axis=1)).max()) > 0.15:
        raise RuntimeError('H34 stop: sample_color %s' % np.round(L.mean(axis=0), 2).tolist())
    Q = to_local(verts17(o)); col = np.ones((len(Q), 4), np.float32)
    for i, q in enumerate(Q):
        a_ = math.degrees(math.atan2(float(q[2]) - ZC28, float(q[0] - cf) - XC28)) % 360.0
        c_ = np.array([np.interp(a_, AA, L[:, m]) for m in range(3)])
        # 意図: 耳の後ろの奥まった所は影のまま残し、板に見せない。
        c_ = c_ * (1 - 0.15 * sm((a_ - 165.0) / 25.0))
        col[i, :3] = [srgb2lin(float(v)) for v in c_]
    at = o.data.color_attributes.new('h34_col', 'FLOAT_COLOR', 'POINT')
    at.data.foreach_set('color', col.ravel())
    m = bpy.data.materials.new('h34_fill'); m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear()
    a = nt.nodes.new('ShaderNodeAttribute'); a.attribute_name = 'h34_col'
    e = nt.nodes.new('ShaderNodeEmission'); t = nt.nodes.new('ShaderNodeOutputMaterial')
    nt.links.new(a.outputs['Color'], e.inputs['Color']); nt.links.new(e.outputs[0], t.inputs['Surface'])
    if len(o.data.materials):
        o.data.materials[0] = m
    else:
        o.data.materials.append(m)
    o.data.update()
    log('H34COLOR', json.dumps({'verts': len(Q), 'rgb': {str(int(q)): [int(round(float(np.interp(q, AA, L[:, n])) * 255)) for n in range(3)]
                                                          for q in (120, 135, 150, 165)}}))


# ===== H35 =====
def run31(objs):
    """意図: 耳の後ろの面は、色を塗った後に color34 で作る。"""
    EM28['objs'] = objs
    press30(objs); seat33(objs)


def pix35(name):
    im = bpy.data.images.load(os.path.join(argv[4], name)); w_, h_ = im.size[0], im.size[1]
    px = np.array(im.pixels[:], np.float32).reshape(h_, w_, 4)[::-1, :, :3].copy()
    bpy.data.images.remove(im)
    return px


def mesh35(name, A, OF, D, C):
    """意図: 頂点ごとの色を持つ、影の付かない面を作る。"""
    n, m = D.shape; V = []
    for i in range(n):
        for j in range(m):
            x, z = pol31(float(A[i]), float(OF[i, j])); V.append([cf + x, cl - float(D[i, j]), z])
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(float(c_) for c_ in v) for v in to_world(np.array(V))], [], grid_faces(n, m)); me.update()
    col = np.ones((n * m, 4), np.float32)
    col[:, :3] = [[srgb2lin(float(v)) for v in c_] for c_ in C.reshape(-1, 3)]
    me.color_attributes.new('h35_col', 'FLOAT_COLOR', 'POINT').data.foreach_set('color', col.ravel())
    mt = bpy.data.materials.new(name); mt.use_nodes = True; nt = mt.node_tree; nt.nodes.clear()
    a = nt.nodes.new('ShaderNodeAttribute'); a.attribute_name = 'h35_col'
    e = nt.nodes.new('ShaderNodeEmission'); t = nt.nodes.new('ShaderNodeOutputMaterial')
    nt.links.new(a.outputs['Color'], e.inputs['Color']); nt.links.new(e.outputs[0], t.inputs['Surface'])
    me.materials.append(mt)
    o = bpy.data.objects.new(name, me); sc.collection.objects.link(o)
    return o


def soft35(D, k):
    for _ in range(k):
        p = np.pad(D, 1, mode='edge')
        D = 0.5 * D + 0.125 * (p[:-2, 1:-1] + p[2:, 1:-1] + p[1:-1, :-2] + p[1:-1, 2:])
    return D


def color34(objs):
    """意図: 耳にかぶせる髪の縁と、耳の裏を通す影の面を分けて作る。"""
    T = [tree18(o) for o in objs[:-2]]; bt = tree18(objs[-2])
    A = np.arange(96.0, 246.1, 1.0); g = np.arange(-0.006, 0.0221, 0.0005); n = len(A)
    K = np.full((n, len(g)), np.nan); H = K.copy(); B = K.copy()
    for i, a_ in enumerate(A):
        for j, of in enumerate(g):
            x, z = pol31(float(a_), float(of))
            for M_, v in ((K, dep28(seen18(), x, z)), (H, hair32(T, x, z)), (B, dep28(bt, x, z))):
                if v is not None:
                    M_[i, j] = v
    K = np.where(np.isnan(K), 0.05, K); H = np.where(np.isnan(H), K - 0.002, H)
    j0 = int(np.argmin(np.abs(g)))
    Q_ = even31(K[:, (g > -0.0037) & (g < -0.0013)].max(axis=1))
    # 意図: 髪が耳より外に戻る所(oe)と、耳の本当の輪郭(sil)を探す。
    oe = np.zeros(n); sil = np.full(n, np.nan)
    for i in range(n):
        k = np.nonzero(H[i, j0:] > K[i, j0:] + 0.0003)[0]
        oe[i] = min(g[j0 + k[0]], 0.010) if len(k) else 0.010
        k = np.nonzero(K[i, j0:] < Q_[i] - 0.006)[0]
        if len(k) and g[j0 + k[0]] <= 0.012:
            sil[i] = g[j0 + k[0]]
    ok = ~np.isnan(sil)
    sil = even31(np.interp(A, A[ok], sil[ok])) if ok.any() else np.full(n, 0.003)

    # 色: 真横の隣の髪と、斜めで面のすぐ下に見える髪から読む。
    px = pix35('h15_ear_270.png'); w_ = px.shape[1]; h_ = px.shape[0]; k_ = 0.62 * Hh / w_
    AA = np.arange(118.0, 171.0, 2.0); L = []
    for a_ in AA:
        c_ = []
        for da in (-1.5, 0.0, 1.5):
            for of in np.arange(0.0050, 0.0081, 0.0003):
                x, z = pol31(float(a_ + da), float(of))
                u = int(round(w_ / 2 + x / k_)); v = int(round(h_ / 2 - (z - 0.030) / k_))
                if 0 <= u < w_ and 0 <= v < h_:
                    c_.append(px[v, u])
        if not c_:
            raise RuntimeError('H35 stop: sample_out')
        L.append(np.median(np.array(c_), axis=0))
    L = np.array(L, float); L = np.stack([even31(L[:, m]) for m in range(3)], axis=1)
    if float(L.min()) < 0.5 or float((L.max(axis=1) - L.min(axis=1)).max()) > 0.15:
        raise RuntimeError('H35 stop: sample_color')
    light = np.stack([np.interp(A, AA, L[:, m]) for m in range(3)], axis=1)
    sh = np.median(pix35('h15_ear_315.png')[895:930, 285:310].reshape(-1, 3), axis=0).astype(float)
    sampled = bool(0.45 < sh.min() and sh.max() < 0.82 and sh[2] >= sh[0])
    if not sampled:
        sh = np.array([0.66, 0.63, 0.70])
    LINE = np.array([0.50, 0.46, 0.54])

    # 1) 耳にかぶせる縁。端は交線ではなく、面そのもののなめらかな線にする。
    lip = None; iu = np.nonzero((oe > 0.0004) & (A >= 104) & (A <= 205))[0]
    if len(iu):
        e_ = min(int(iu.max()) + 5, n); I = np.arange(0, e_)
        p = np.pad(oe, 2, mode='edge'); ow = even31(np.max(np.stack([p[q:q + n] for q in range(5)]), axis=0))
        OF = np.stack([np.concatenate([[0.0, 0.00032, 0.00040], np.linspace(0.0010, max(ow[i], 0.0) + 0.0030, 14)]) for i in I])
        lo = np.zeros(OF.shape); hh = lo.copy(); bb = np.full(OF.shape, np.nan)
        for r, i in enumerate(I):
            i0, i1 = max(i - 1, 0), min(i + 2, n)
            for j in range(OF.shape[1]):
                q = np.abs(g - OF[r, j]) <= 0.00076
                lo[r, j] = K[i0:i1][:, q].max() + 0.0006
                hh[r, j] = np.interp(OF[r, j], g, H[i])
                bb[r, j] = B[i, int(np.argmin(np.abs(g - OF[r, j])))]
        D = np.maximum(lo, hh - 0.0005)
        D = np.maximum(soft35(D, 8), lo)
        D[:, -1] = np.minimum(D[:, -1], hh[:, -1] - 0.0005)
        D = np.where(~np.isnan(bb), np.minimum(D, bb - 0.0003), D)
        C = np.repeat(light[I][:, None, :], OF.shape[1], axis=1); C[:, :2] = LINE
        lip = mesh35('h35_lip', A[I], OF, D, C)

    # 2) 耳の裏を通す影の面。耳の表面より必ず内側に置く。
    I = np.nonzero(A >= 130)[0]
    add = np.array([8.0, 6.0, 4.5, 3.0, 1.5, 0.6, -0.6, -2.0, -4.0]) / 1000
    fr = np.array([1.0, 1.0, 1.0, 1.0, 0.5, 0.15, 0.0, 0.0, 0.0])
    OF = np.clip(sil[I][:, None] + add[None, :], -0.006, 0.0215)
    kk = np.stack([np.interp(OF[r], g, K[i]) for r, i in enumerate(I)])
    hh = np.stack([np.interp(OF[r], g, H[i]) for r, i in enumerate(I)])
    hh = np.stack([even31(hh[:, j], np.min) for j in range(len(add))], axis=1) - 0.0015
    base = Q_[I][:, None] - 0.0020
    D = soft35(base + (hh - base) * fr[None, :], 4)
    D = np.minimum(D, np.where(fr[None, :] > 0.4, hh, 9.0))
    ear = kk > Q_[I][:, None] - 0.006
    D = np.where(ear, np.minimum(D, kk - 0.0012), np.where(add[None, :] > 0.001, np.maximum(D, kk + 0.0007), D))
    mix = np.clip(np.linspace(0.25, -0.10, len(add)), 0.0, 1.0)[None, :, None]
    dark = np.linspace(1.0, 0.93, len(add))[None, :, None]
    C = (sh[None, None, :] * (1 - mix) + light[I][:, None, :] * mix) * dark
    back_ = mesh35('h35_back', A[I], OF, D, C)

    # 検査: 影の面が耳にかぶった点と、上の縁に残った肌を数える。
    tb = tree18(back_); cov = {}; tot = 0
    pts = [(float(a_), float(of)) for i, a_ in enumerate(A) if a_ >= 130 for of in np.arange(-0.005, max(sil[i] - 0.0005, 0.0), 0.001)]
    for yd in (315, 270):
        y = math.radians(yd); d = Fv * math.cos(y) + Lv * math.sin(y); c_ = 0; tot = 0
        for a_, of in pts:
            x, z = pol31(a_, of); q = dep28(seen18(), x, z)
            if q is None:
                continue
            w = to_world(np.array([cf + x, cl - q, z])); tot += 1
            if seen18().ray_cast(Vector(w + d * 0.0005), Vector(d), 0.3)[0] is None:
                c_ += int(tb.ray_cast(Vector(w + d * 0.0003), Vector(d), 0.3)[0] is not None)
        cov[str(yd)] = c_
    TT = T + [bt, tb] + ([tree18(lip)] if lip else []); bad = 0; m_ = 0
    for a_ in np.arange(104.0, 171.0, 2.0):
        for of in (0.0008, 0.0016, 0.0024, 0.0040):
            x, z = pol31(float(a_), of); q = dep28(seen18(), x, z); h = hair32(TT, x, z); m_ += 1
            bad += int(q is not None and (h is None or q > h))
    pick = [int(np.argmin(np.abs(A - q))) for q in (105, 120, 135, 150, 165, 180, 200, 220, 240)]
    log('H35EAR', json.dumps({'ear_covered': cov, 'ear_points': tot, 'edge_skin': round(bad / m_, 3),
                              'lip_deg': [float(A[0]), float(A[e_ - 1])] if lip else None,
                              'lip_mm': [round(float(oe[i]) * 1000, 1) for i in pick], 'ear_edge_mm': [round(float(sil[i]) * 1000, 1) for i in pick],
                              'shade': [int(round(float(v) * 255)) for v in sh], 'shade_sampled': sampled}))


# ===== H36 =====
def color34(objs):
    """意図: 耳の本当の縁まで髪をかぶせ、影の面は耳より奥に通す。"""
    T = [tree18(o) for o in objs[:-2]]; bt = tree18(objs[-2])
    A = np.arange(96.0, 246.1, 1.0); g = np.arange(-0.010, 0.0221, 0.0005); n = len(A)
    K = np.full((n, len(g)), np.nan); H = K.copy(); B = K.copy()
    for i, a_ in enumerate(A):
        for j, of in enumerate(g):
            x, z = pol31(float(a_), float(of))
            for M_, v in ((K, dep28(seen18(), x, z)), (H, hair32(T, x, z)), (B, dep28(bt, x, z))):
                if v is not None:
                    M_[i, j] = v
    K = np.where(np.isnan(K), 0.05, K)
    Q_ = even31(K[:, (g > -0.0077) & (g < -0.0012)].max(axis=1))
    js = int(np.argmin(np.abs(g + 0.0065)))
    # 意図: 耳の縁(si)と髪の始まり(hs)を、すき間の内側から探す。
    si = np.full(n, np.nan); hs = np.full(n, 0.010); Hf = np.zeros(H.shape)
    for i in range(n):
        k = np.nonzero(K[i, js:] < Q_[i] - 0.006)[0]
        if len(k) and g[js + k[0]] <= 0.012:
            si[i] = g[js + k[0]]
        k = np.nonzero(~np.isnan(H[i, js:]) & (np.nan_to_num(H[i, js:], nan=-9.0) > K[i, js:] + 0.0003))[0]
        if len(k):
            hs[i] = min(float(g[js + k[0]]), 0.010)
        q = ~np.isnan(H[i])
        Hf[i] = np.interp(g, g[q], H[i][q]) if q.any() else K[i] - 0.002
    okg = ~np.isnan(si)
    sf = even31(np.interp(A, A[okg], si[okg])) if okg.any() else np.full(n, 0.003)

    # 色: H34 の絵から、隣の髪の色と影の色を読む。
    px = pix35('h15_ear_270.png'); w_ = px.shape[1]; h_ = px.shape[0]; k_ = 0.62 * Hh / w_
    AA = np.arange(118.0, 171.0, 2.0); L = []
    for a_ in AA:
        c_ = []
        for da in (-1.5, 0.0, 1.5):
            for of in np.arange(0.0050, 0.0081, 0.0003):
                x, z = pol31(float(a_ + da), float(of))
                u = int(round(w_ / 2 + x / k_)); v = int(round(h_ / 2 - (z - 0.030) / k_))
                if 0 <= u < w_ and 0 <= v < h_:
                    c_.append(px[v, u])
        if not c_:
            raise RuntimeError('H36 stop: sample_out')
        L.append(np.median(np.array(c_), axis=0))
    L = np.array(L, float); L = np.stack([even31(L[:, m]) for m in range(3)], axis=1)
    if float(L.min()) < 0.5 or float((L.max(axis=1) - L.min(axis=1)).max()) > 0.15:
        raise RuntimeError('H36 stop: sample_color')
    light = np.stack([np.interp(A, AA, L[:, m]) for m in range(3)], axis=1)
    sh = np.median(pix35('h15_ear_315.png')[895:930, 285:310].reshape(-1, 3), axis=0).astype(float)
    if not (0.45 < sh.min() and sh.max() < 0.82 and sh[2] >= sh[0]):
        sh = np.array([0.71, 0.68, 0.73])
    LINE = np.array([0.50, 0.46, 0.54])

    # 1) 髪の縁。耳の縁から髪までを橋渡しし、終わりは髪の下へ潜らせる。
    I = np.nonzero(A <= 184.0)[0]; tp = ss19((A - 170.0) / 12.0)
    st = np.where(okg, np.minimum(np.nan_to_num(si, nan=0.0), 0.0), 0.0)
    st = np.maximum(even31(st, np.min) - 0.0008, -0.0085)
    st = st * (1 - tp) + 0.0012 * tp
    ow = np.maximum(even31(hs, np.max), st)
    OF = np.stack([np.concatenate([st[i] + np.array([0.0, 0.00032, 0.00040]), np.linspace(st[i] + 0.0010, ow[i] + 0.0032, 17)]) for i in I])
    lo = np.zeros(OF.shape); hh = lo.copy(); D = lo.copy(); bb = np.full(OF.shape, np.nan)
    for r, i in enumerate(I):
        i0, i1 = max(i - 1, 0), min(i + 2, n)
        for j in range(OF.shape[1]):
            q = np.abs(g - OF[r, j]) <= 0.00076
            lo[r, j] = K[i0:i1][:, q].max() + 0.0006
            bb[r, j] = B[i, int(np.argmin(np.abs(g - OF[r, j])))]
        hh[r] = np.interp(OF[r], g, Hf[i])
        up = hh[r] + 0.0006 - 0.0014 * ss19((OF[r] - hs[i]) / 0.0032)
        ed = min(float(si[i]), float(hs[i])) if okg[i] else float(hs[i])
        e_ = OF[r] <= ed; e_[0] = True
        f_ = (OF[r] >= hs[i]) & ~e_; f_[-1] = True
        s_ = e_ | f_
        D[r] = np.interp(OF[r], OF[r][s_], np.where(e_, lo[r], up)[s_])
    D = np.maximum(D, lo); D = np.maximum(soft35(D, 4), lo)
    D[:, -1] = np.minimum(D[:, -1], hh[:, -1] - 0.0008)
    t_ = tp[I][:, None]; D = D * (1 - t_) + (hh - 0.0012) * t_
    D = np.where(~np.isnan(bb), np.minimum(D, bb - 0.0003), D)
    C = np.repeat(light[I][:, None, :], OF.shape[1], axis=1); C[:, :2] = LINE
    lip = mesh35('h36_lip', A[I], OF, D, C)

    # 2) 奥の影の面。耳の丸みと交わらない深さに置く。
    J = np.nonzero(A >= 130)[0]
    add = np.array([8.0, 6.0, 4.5, 3.0, 1.5, 0.6, -0.6, -2.0, -4.0]) / 1000
    fr = np.array([1.0, 1.0, 1.0, 1.0, 0.5, 0.15, 0.0, 0.0, 0.0])
    OB = np.clip(sf[J][:, None] + add[None, :], -0.0100, 0.0215)
    kk = np.stack([np.interp(OB[r], g, K[i]) for r, i in enumerate(J)])
    hb_ = np.stack([np.interp(OB[r], g, Hf[i]) for r, i in enumerate(J)])
    hb_ = np.stack([even31(hb_[:, j], np.min) for j in range(len(add))], axis=1) - 0.0015
    base = Q_[J][:, None] - 0.0060
    DB = soft35(base + (hb_ - base) * fr[None, :], 4)
    DB = np.minimum(DB, np.where(fr[None, :] > 0.4, hb_, 9.0))
    ear = kk > Q_[J][:, None] - 0.006
    DB = np.where(ear, np.minimum(DB, kk - 0.0030), np.where(add[None, :] > 0.001, np.maximum(DB, kk + 0.0007), DB))
    ta = ss19((A[J] - 150.0) / 30.0)[:, None, None]
    dark = 1 - (1 - np.linspace(1.0, 0.93, len(add))[None, :, None]) * ta
    CB = (light[J][:, None, :] * (1 - ta) + sh[None, None, :] * ta) * dark
    back_ = mesh35('h36_back', A[J], OB, DB, CB)

    # 検査: 影の面が耳にかぶった点と、上の縁に残った肌を数える。
    tb = tree18(back_); cov = {}; tot = 0
    pts = [(float(a_), float(of)) for i, a_ in enumerate(A) if a_ >= 130 for of in np.arange(-0.0085, sf[i] - 0.0005, 0.001)]
    for yd in (315, 270):
        y = math.radians(yd); d = Fv * math.cos(y) + Lv * math.sin(y); c_ = 0; tot = 0
        for a_, of in pts:
            x, z = pol31(a_, of); q = dep28(seen18(), x, z)
            if q is None:
                continue
            w = to_world(np.array([cf + x, cl - q, z])); tot += 1
            if seen18().ray_cast(Vector(w + d * 0.0005), Vector(d), 0.3)[0] is None:
                c_ += int(tb.ray_cast(Vector(w + d * 0.0003), Vector(d), 0.3)[0] is not None)
        cov[str(yd)] = c_
    TT = T + [bt, tb, tree18(lip)]; bad = 0; m_ = 0
    for a_ in np.arange(104.0, 171.0, 2.0):
        for of in (0.0008, 0.0016, 0.0024, 0.0040):
            x, z = pol31(float(a_), of); q = dep28(seen18(), x, z); h = hair32(TT, x, z); m_ += 1
            bad += int(q is not None and (h is None or q > h))
    pick = [int(np.argmin(np.abs(A - q))) for q in (105, 120, 135, 145, 155, 165, 175, 185, 200, 220)]
    log('H36EAR', json.dumps({'ear_covered': cov, 'ear_points': tot, 'edge_skin': round(bad / m_, 3),
                              'ear_edge_mm': [None if np.isnan(si[i]) else round(float(si[i]) * 1000, 1) for i in pick],
                              'hair_edge_mm': [round(float(hs[i]) * 1000, 1) for i in pick],
                              'lip_start_mm': [round(float(st[i]) * 1000, 1) for i in pick],
                              'shade': [int(round(float(v) * 255)) for v in sh]}))


def rows42(X, D, Z):
    R = (np.arange(len(X)) // 10) % 170
    c = lambda V: np.array([V[R == r].mean() for r in range(170)])
    return R, c(X), c(D), c(Z)


def tail42(objs):
    # end the braid above the ear, without the outward flick
    o = objs[-2]; X, D, Z = read40(o)
    if len(X) != 5100:
        raise RuntimeError('H42 stop: braid_size %d' % len(X))
    R, cx, cd, cz = rows42(X, D, Z)
    s = np.concatenate([[0.0], np.cumsum(np.hypot(np.diff(cx), np.diff(cz)))]); e = s[-1] - s
    at = lambda V, q: np.interp(q, e[::-1], V[::-1])
    tip = np.nonzero(R >= 120)[0]; before = None
    for T in np.arange(0.0, 0.0091, 0.0005):
        e1 = e + T * (1 - ss19(e / 0.018))
        X1 = X + (at(cx, e1) - cx)[R]; Z1 = Z + (at(cz, e1) - cz)[R]
        m = min(delta28(float(X1[i]), float(Z1[i])) for i in tip)
        if before is None:
            before = m
        if m >= -0.0022:
            break
    T = float(T); LA = 0.030; cs = even31(cd)
    dA = float(at(cs, LA)); mA = (dA - float(at(cs, LA + 0.006))) / 0.006
    dT = float(cs[e < 0.022].min())
    k = None
    for r in range(130, 170):
        xr, zr = float(X1[R == r].mean()), float(Z1[R == r].mean())
        if delta28(xr, zr) > 0.0015:
            q = dep28(seen18(), xr, zr)
            k = q if q is not None else k
    if k is not None:
        dT = max(dT, k + 0.0015)
    dT = min(dT, dA - 0.001); ch = dT - dA; L = LA - T
    u = np.clip((LA - e1) / L, 0.0, 1.0)
    dn = herm40(u, dA, float(np.clip(mA * L, 3 * ch, 0.0)), dT, 0.6 * ch)
    sh = (dn - cd) * ss19((LA - e) / 0.005)
    q = 0.62 * Hh / 960.0
    lz = np.array([0.030 - (p[1] - 480) * q for p in LINE30])[::-1]
    ld = np.array([0.075 - (p[0] - 480) * q for p in LINE30])[::-1] - 0.0008
    hi = np.array([D[R == r].max() for r in range(170)])
    room = np.maximum(np.interp(at(cz, e1), lz, ld) - hi, 0.0)
    sh = even31(np.where(sh > 0, np.minimum(sh, room), sh))
    D1 = D + sh[R]; nd = np.zeros(170)
    # the part that overlaps the ear goes behind the ear
    for i in tip:
        if delta28(float(X1[i]), float(Z1[i])) < 0.0:
            q = dep28(seen18(), float(X1[i]), float(Z1[i]))
            if q is not None and q > dT + 0.001:
                nd[R[i]] = max(nd[R[i]], D1[i] - q + 0.0010)
    nd = even31(np.clip(nd, 0.0, 0.004), np.max)
    D1 = D1 - nd[R]; put40(o, X1, D1, Z1)
    log('H43TUCK', json.dumps({'behind_ear_mm': round(float(nd.max()) * 1000, 1)}))
    cn = rows42(X1, D1, Z1)[2]; w = e < 0.022
    flick = lambda v: round(float(v[w][-1] - v[w].min()) * 1000, 1)
    log('H42TAIL', json.dumps({'trim_mm': round(T * 1000, 1), 'to_ear_mm': [round(before * 1000, 1), round(m * 1000, 1)],
        'flick_mm': [flick(cd), flick(cn)], 'shift_mm': [round(float(sh.min()) * 1000, 1), round(float(sh.max()) * 1000, 1)],
        'depth_mm': [round(float(np.interp(v, e[::-1], cn[::-1])) * 1000, 1) for v in (0.03, 0.02, 0.01, 0.0)]}))


def sink42(by, objs, G):
    # hair near the tail stays below the braid and the clip
    bt = tree18(objs[-2]); ct = tree18(objs[-1]); zt = 0.044
    X, D, Z = read40(objs[-2]); _, cx, _, cz = rows42(X, D, Z)
    Cx, Cd, Cz = read40(objs[-1]); near = Z < zt
    xs = np.arange(min(X[near].min(), Cx.min()), max(X[near].max(), Cx.max()) + 0.001, 0.001)
    zs = np.arange(min(Z.min(), Cz.min()), zt, 0.001); P = []
    for x in xs:
        for z in zs:
            x_, z_ = float(x), float(z)
            v = [h for h in (dep28(bt, x_, z_), dep28(ct, x_, z_)) if h is not None]
            if v:
                k = dep28(seen18(), x_, z_); lim = max(v) - 0.0010
                P.append((x_, z_, lim if k is None else max(lim, k + 0.0008)))
    out = {}
    def run(o, pts, cover):
        X, D, Z = read40(o); D0 = D.copy(); n = 0
        def hits(tr, x, z):
            h = tr.ray_cast(Vector(to_world(np.array([cf + x, cl - 0.2, z]))), Vector(Lv), 0.19)
            return None if h[0] is None else (0.2 - h[3], o.data.polygons[h[2]].vertices)
        for it in range(30):
            tr = tree18(o); dn = {}; up = {}
            for x, z, lim in pts:
                h = hits(tr, x, z)
                if h is not None and h[0] > lim + 0.0001:
                    for v in h[1]:
                        dn[v] = max(dn.get(v, 0.0), h[0] - lim + 0.0003)
            if it < 22:
                for x, z, k in cover:
                    h = hits(tr, x, z)
                    if h is not None and h[0] < k + 0.0006:
                        for v in h[1]:
                            if v not in dn:
                                up[v] = max(up.get(v, 0.0), k + 0.0009 - h[0])
            n = len(dn)
            if not dn and not up:
                break
            for v, q in dn.items():
                D[v] = max(D[v] - q, D0[v] - 0.007)
            for v, q in up.items():
                D[v] = min(D[v] + q, D0[v] + 0.004)
            put40(o, X, D, Z)
        out[o.name.split('.')[0]] = [round(float((D0 - D).max()) * 1000, 1), n]
    run(by['h15_sweep'], P, [])
    tw = tree18(by['h15_sweep']); F = []
    for z in np.arange(0.016, 0.046, 0.001):
        xb = float(np.interp(z, cz[::-1], cx[::-1]))
        for x in np.arange(xb + 0.002, xb + 0.028, 0.001):
            if dep28(bt, float(x), float(z)) is None:
                h = dep28(tw, float(x), float(z))
                if h is not None:
                    F.append((float(x), float(z), h - 0.0012))
    E_ = [(x, z, k - 0.0015) for x, z, k in G['ear']]
    run(by['h15_side'], P + F + E_, G['cover'])
    run(by['h15_under'], P + F + E_, [])
    first = dict(out); ts = tree18(by['h15_side']); Q = []
    for z in np.arange(0.012, 0.046, 0.0007):
        xb = float(np.interp(z, cz[::-1], cx[::-1]))
        for x in np.arange(xb - 0.016, xb - 0.001, 0.0007):
            h = dep28(ts, float(x), float(z))
            if h is not None:
                Q.append((float(x), float(z), h - 0.0012))
    run(by['h15_sweep'], Q, []); run(by['h15_under'], Q, [])
    log('H43TIDY', json.dumps({'points': len(Q), 'down_mm_left': {n_: out[n_] for n_ in ('h15_sweep', 'h15_under')}}))
    out.update(first)
    T = [tree18(by[n_]) for n_ in ('h15_side', 'h15_under', 'h15_sweep')]; ok = []
    for x, d, z in zip(Cx, Cd, Cz):
        h = hair32(T, float(x), float(z)); ok.append(h is None or d > h - 0.0005)
    log('H42SINK', json.dumps({'down_mm_left': out, 'clip_free': round(float(np.mean(ok)), 3)}))


def rad40(a):
    if a <= 246.0:
        return float(np.interp(a, EM28['a'], EM28['r']))
    return float(EM28['r'][-1]) * 1.08


def delta40(x, z):
    dx = x - XC28; dz = z - ZC28; a = math.degrees(math.atan2(dz, dx)) % 360.0
    if not 56.0 <= a <= 300.0:
        return a, 0.03
    return a, math.hypot(dx, dz) - rad40(a)


def cols40(o):
    strips = None
    for p in PARTS12:
        if p[0].name == o.name:
            strips = p[1]
    if strips is None:
        raise RuntimeError('H40 stop: no_strips %s' % o.name)
    out = []; nv = len(o.data.vertices); top = 0
    for s in strips:
        nr, nc = s['n']; b = s['base']; top = max(top, b + nr * nc)
        if top > nv:
            raise RuntimeError('H40 stop: grid_size %s' % o.name)
        for j in range(nc):
            out.append(b + np.arange(nr) * nc + j)
    return out, top


def turns40(v):
    # number of direction changes larger than 1 mm
    n = 0; d = 0; ref = float(v[0])
    for q in v[1:]:
        q = float(q)
        if d == 0:
            if abs(q - ref) > 0.001:
                d = 1 if q > ref else -1; ref = q
        elif (q - ref) * d > 0:
            ref = q
        elif abs(q - ref) > 0.001:
            n += 1; d = -d; ref = q
    return n


def even40(v, order):
    v = np.array(v, float); r = np.empty(len(v)); r[order] = even31(v[order]); return r


def herm40(u, p0, m0, p1, m1):
    return ((2 * u ** 3 - 3 * u ** 2 + 1) * p0 + (u ** 3 - 2 * u ** 2 + u) * m0
            + (-2 * u ** 3 + 3 * u ** 2) * p1 + (u ** 3 - u ** 2) * m1)


def put40(o, X, D, Z):
    W = to_world(np.stack([X + cf, cl - D, Z], axis=1))
    for v, q in zip(o.data.vertices, W):
        v.co = Vector(q)
    o.data.update()


def read40(o):
    C = to_local(verts17(o))
    return C[:, 0] - cf, cl - C[:, 1], C[:, 2]


def flow40(o, G, side_new=None):
    X, D, Z = read40(o); X0, D0 = X.copy(), D.copy()
    cols, top = cols40(o); za, zt, zl = G['za'], G['zt'], G['zl']; L = []; skip = 0
    for c in cols:
        z = Z[c]
        if z[0] < z[-1]:
            c = c[::-1]; z = Z[c]
        up = np.nonzero(z > za)[0]
        if len(up):
            k = int(up[-1])
            if k >= len(c) - 5:
                continue
            f = (z[k] - za) / max(z[k] - z[k + 1], 1e-6)
            xA = X[c[k]] + (X[c[k + 1]] - X[c[k]]) * f; dA = D[c[k]] + (D[c[k + 1]] - D[c[k]]) * f; zA = za
        else:
            k = 0; xA, dA, zA = X[c[0]], D[c[0]], z[0]
        an = math.degrees(math.atan2(dA, xA))
        if dA < 0.02 or an > 162.0:
            continue
        if zA < zt or z[-1] > zl - 0.02:
            skip += 1
            continue
        H = zA - z[-1]; j = max(k - 3, 0); dz = z[j] - zA
        xT, dT = X[c[-1]], D[c[-1]]
        mx = (xA - X[c[j]]) / dz if dz > 0.004 else (xT - xA) / H
        md = (dA - D[c[j]]) / dz if dz > 0.004 else 0.1
        r = c[k + 1:]; u = np.clip((zA - Z[r]) / H, 0.0, 1.0)
        L.append({'r': r, 'u': u, 'z': Z[r], 'xA': xA, 'dA': dA, 'xT': xT, 'dT': dT, 'H': H, 'an': an,
                  'mx': float(np.clip(mx, -0.35, 0.35)) * H, 'md': float(np.clip(md, -0.15, 0.30)) * H})
    if len(L) < 20:
        raise RuntimeError('H40 stop: columns %s %d' % (o.name, len(L)))
    od = np.argsort([q['an'] for q in L])
    mx = even40([q['mx'] for q in L], od); md = even40([q['md'] for q in L], od)
    sb = lambda u: u ** 1.5 * (1 - u) / 0.1859
    sw = lambda u: (u / 0.45) ** 2.4 * ((1 - u) / 0.55) ** 2.9
    b = []
    for i, q in enumerate(L):
        q['bx'] = herm40(q['u'], q['xA'], mx[i], q['xT'], q['xT'] - q['xA'])
        q['bd'] = herm40(q['u'], q['dA'], md[i], q['dT'], q['dT'] - q['dA'])
        m = (q['u'] > 0.5) & (q['u'] < 0.88)
        b.append(float(np.median((D[q['r'][m]] - q['bd'][m]) / sb(q['u'][m]))) if m.any() else 0.004)
    b = even40(np.clip(b, 0.001, 0.014), od)

    # sideways: one long bow, so that the front edge passes behind the ear
    if 'B0' not in G:
        need = 0.0
        for q in L:
            m = (q['z'] < ZC28 + 0.002) & (q['z'] > zl)
            if m.any():
                need = max(need, float(((q['bx'][m] - G['xlim']) / np.maximum(sw(q['u'][m]), 0.3)).max()))
        lim = 9.0
        for z in np.arange(ZC28 + 0.004, zt - 0.002, 0.002):
            e = -9.0; ue = 0.2
            for q in L:
                if q['z'][0] >= z >= q['z'][-1]:
                    x = float(np.interp(-z, -q['z'], q['bx']))
                    if x > e:
                        e = x; ue = float(np.interp(-z, -q['z'], q['u']))
            if e > -9.0:
                ox = float(np.interp(z, G['oz'], G['ox']))
                lim = min(lim, (e - ox - 0.003) / max(float(sw(ue)), 0.05))
        need = min(need, 0.028)
        G['B0'] = max(min(need, lim), 0.6 * need)
        G['bow'] = [round(need * 1000, 1), round(lim * 1000, 1)]
        G['xf'] = max(float(np.interp(0.35, q['u'], q['bx'])) for q in L)
    for q in L:
        xb = float(np.interp(0.35, q['u'], q['bx']))
        q['x'] = q['bx'] - G['B0'] * (1 - ss19((G['xf'] - xb) / 0.050)) * sw(q['u'])

    # depth: spread the clearance needed at the ear over the whole length
    A = []
    for i, q in enumerate(L):
        q['d'] = q['bd'] + b[i] * sb(q['u']); a_ = 0.0
        for x, z, d, u in zip(q['x'], q['z'], q['d'], q['u']):
            if z > zt or z < zl:
                continue
            an, dl = delta40(float(x), float(z))
            if dl < 0.012:
                c = float(np.interp(an, G['A2'], G['Q'])) - 0.003 + max(dl, 0.0)
                a_ = max(a_, (float(d) - c) / max(math.sin(math.pi * float(u)), 0.35))
        A.append(min(a_, 0.018))
    A = np.array(A); s = A[od]; p = np.pad(s, 3, mode='edge')
    s = np.max(np.stack([p[k:k + len(s)] for k in range(7)]), axis=0); A[od] = even31(s)

    t0 = []; t1 = []; pushed = 0
    for i, q in enumerate(L):
        d = q['d'] - A[i] * np.sin(math.pi * q['u']); w = 1 - float(ss19((q['an'] - 128.0) / 32.0))
        x = X0[q['r']] * (1 - w) + q['x'] * w; d = D0[q['r']] * (1 - w) + d * w
        for k in range(len(x)):
            xx, zz = float(x[k]), float(q['z'][k]); an, dl = delta40(xx, zz)
            if zz > G['zm'] and any(dep28(t_, xx, zz) is not None for t_ in G['braid']):
                h = dep28(G['old'], xx, zz)
                if h is not None:
                    d[k] = min(d[k], h)
                h = dep28(G['braid'][0], xx, zz)
                if h is not None:
                    d[k] = min(d[k], h - 0.004)
            sk = dep28(seen18(), xx, zz)
            if sk is not None and dl >= 0 and d[k] < sk + 0.0012:
                d[k] = min(sk + 0.0012, d[k] + 0.008 * w); pushed += 1
            if side_new is not None:
                h = dep28(side_new, xx, zz)
                if h is not None:
                    d[k] = d[k] * (1 - w) + min(d[k], h - 0.0042) * w
        X[q['r']] = x; D[q['r']] = d
        if q['an'] < 125:
            t0.append(turns40(X0[q['r']]) + turns40(D0[q['r']])); t1.append(turns40(x) + turns40(d))
    # vertices outside of the grid follow the nearest grid vertex
    if len(X) > top:
        P = np.stack([X0, D0, Z], axis=1)
        for i in range(top, len(X)):
            n = int(np.argmin(((P[:top] - P[i]) ** 2).sum(axis=1)))
            X[i] += X[n] - X0[n]; D[i] += D[n] - D0[n]
    put40(o, X, D, Z)

    # nothing may come out through the ear
    left = 0
    lift = np.zeros(len(D)); up = {}
    for it in range(25):
        up = {}
        if side_new is None and it < 15:
            tr = tree18(o)
            for x, z, k in G['cover']:
                h = tr.ray_cast(Vector(to_world(np.array([cf + x, cl - 0.2, z]))), Vector(Lv), 0.19)
                if h[0] is None:
                    continue
                e = k + 0.0012 - (0.2 - h[3])
                if e > 0:
                    for v in o.data.polygons[h[2]].vertices:
                        up[v] = max(up.get(v, 0.0), e + 0.0003)
            for v, e in up.items():
                e = max(min(e, 0.008 - lift[v]), 0.0); D[v] += e; lift[v] += e
            put40(o, X, D, Z)
        tr = tree18(o); push = {}
        for x, z, k in G['ear']:
            h = tr.ray_cast(Vector(to_world(np.array([cf + x, cl - 0.2, z]))), Vector(Lv), 0.19)
            if h[0] is None:
                continue
            e = 0.2 - h[3] - k + 0.0015
            if e > 0:
                for v in o.data.polygons[h[2]].vertices:
                    push[v] = max(push.get(v, 0.0), e + 0.0005)
        left = len(push)
        if not left and not up:
            break
        for v, e in push.items():
            D[v] -= e
        put40(o, X, D, Z)
    mv = np.sqrt((X - X0) ** 2 + (D - D0) ** 2)
    return {'cols': len(L), 'skipped': skip, 'extra_verts': len(X) - top, 'moved_mm': round(float(mv.max()) * 1000, 1),
            'turns_before': round(float(np.mean(t0)), 2) if t0 else None, 'turns_after': round(float(np.mean(t1)), 2) if t1 else None,
            'bulge_mm': [round(float(b[od[k]]) * 1000, 1) for k in np.linspace(0, len(L) - 1, 6).astype(int)],
            'clear_mm': [round(float(A[od[k]]) * 1000, 1) for k in np.linspace(0, len(L) - 1, 6).astype(int)],
            'skin_push': pushed, 'poke_left': left}


def hang40(objs):
    by = {o.name.split('.')[0]: o for o in objs}
    if 'h15_side' not in by or 'h15_under' not in by:
        raise RuntimeError('H40 stop: parts %s' % list(by))
    A2 = np.arange(56.0, 300.1, 2.0); Q = np.full(len(A2), np.nan)
    for i, a in enumerate(A2):
        v = []
        for of in np.arange(-0.0077, -0.0011, 0.0011):
            r = rad40(float(a)) + of
            q = dep28(seen18(), XC28 + r * math.cos(math.radians(a)), ZC28 + r * math.sin(math.radians(a)))
            if q is not None:
                v.append(q)
        if v:
            Q[i] = max(v)
    ztop = ZC28 + rad40(90.0); zlow = ZC28 - rad40(246.0) * 1.08
    ear = []
    for x in np.arange(XC28 - 0.045, XC28 + 0.030, 0.001):
        for z in np.arange(ZC28 - 0.045, ZC28 + 0.045, 0.001):
            if delta40(float(x), float(z))[1] < -0.0008:
                k = dep28(seen18(), float(x), float(z))
                if k is not None:
                    ear.append((float(x), float(z), k))
    G = {'za': ztop + 0.024, 'zt': ztop, 'zm': ztop - 0.006, 'zl': zlow, 'xlim': XC28 - 0.0030,
         'A2': A2, 'Q': even31(fill31(Q, 'rim40')), 'ear': ear,
         'old': tree18(by['h15_side']), 'braid': [tree18(objs[-2]), tree18(objs[-1])]}
    te = np.zeros(len(A2))
    for i, a in enumerate(A2):
        if not 95.0 <= a <= 246.0:
            continue
        for of in np.arange(-0.0065, 0.0021, 0.0005):
            r = rad40(float(a)) + float(of)
            k = dep28(seen18(), XC28 + r * math.cos(math.radians(a)), ZC28 + r * math.sin(math.radians(a)))
            if k is None or k < G['Q'][i] - 0.005:
                te[i] = min(float(of), 0.0)
                break
    te = even31(te)
    G['ear'] = []; G['cover'] = []
    for x in np.arange(XC28 - 0.045, XC28 + 0.030, 0.001):
        for z in np.arange(ZC28 - 0.045, ZC28 + 0.045, 0.001):
            x_, z_ = float(x), float(z); a, dl = delta40(x_, z_); e = float(np.interp(a, A2, te))
            if dl >= 0.009:
                continue
            k = dep28(seen18(), x_, z_)
            if k is None:
                continue
            if dl < e - 0.0006:
                G['ear'].append((x_, z_, k))
            elif dl > e + 0.0004 and 95.0 <= a <= 215.0 and all(dep28(b_, x_, z_) is None for b_ in G['braid']):
                G['cover'].append((x_, z_, k))
    ar = np.arange(180.0, 89.0, -2.0)
    oz = np.array([ZC28 + rad40(float(a)) * math.sin(math.radians(a)) for a in ar])
    ox = np.array([XC28 + rad40(float(a)) * math.cos(math.radians(a)) for a in ar])
    od = np.argsort(oz); G['oz'] = oz[od]; G['ox'] = ox[od]
    r1 = flow40(by['h15_side'], G)
    r2 = flow40(by['h15_under'], G, tree18(by['h15_side']))
    # only the hidden rear end of the sweep goes below the side hair
    ts = tree18(by['h15_side']); sw_ = by['h15_sweep']; X, D, Z = read40(sw_); D0 = D.copy()
    for i in range(len(X)):
        if D[i] < 0.02:
            continue
        w = float(1 - ss19((X[i] - (XC28 - 0.002)) / 0.005)) * float(ss19((0.034 - Z[i]) / 0.008))
        if w <= 0:
            continue
        h = dep28(ts, float(X[i]), float(Z[i]))
        if h is not None:
            D[i] = D[i] * (1 - w) + min(D[i], h - 0.0022) * w
    put40(sw_, X, D, Z)
    sink42(by, objs, G); ts = tree18(by['h15_side']); tw = tree18(sw_); tu = tree18(by['h15_under']); cnt = {'side': 0, 'sweep': 0, 'under': 0, 'skin': 0}
    for x, z, k in G['cover']:
        v = {'side': dep28(ts, x, z), 'sweep': dep28(tw, x, z), 'under': dep28(tu, x, z), 'skin': k}
        v = {n_: q for n_, q in v.items() if q is not None}
        cnt[max(v, key=v.get)] += 1
    log('H41COVER', json.dumps({'points': len(G['cover']), 'top': cnt, 'bow_need_limit_mm': G['bow'],
        'sweep_down_mm': round(float((D0 - D).max()) * 1000, 1),
        'ear_true_edge_mm': [round(float(np.interp(a, A2, te)) * 1000, 1) for a in (105, 120, 135, 150, 165, 180, 210)]}))
    log('H40SIDE', json.dumps(r1)); log('H40UNDER', json.dumps(r2))
    log('H40GEOM', json.dumps({'bow_mm': round(G['B0'] * 1000, 1), 'front_x_mm': round(G['xf'] * 1000, 1),
        'anchor_z_mm': round(G['za'] * 1000, 1), 'ear_z_mm': [round(zlow * 1000, 1), round(ztop * 1000, 1)],
        'ear_c_mm': [round(XC28 * 1000, 1), round(ZC28 * 1000, 1)],
        'rim_mm': [round(float(np.interp(a, A2, G['Q'])) * 1000, 1) for a in (90, 120, 150, 180, 210, 240, 270)]}))


def run31(objs):
    EM28['objs'] = objs
    press30(objs); tail42(objs); seat33(objs); hang40(objs)


def color34(objs):
    T = [tree18(o) for o in objs[:-2]]; hid = 0; tot = 0; gap = 0; ng = 0
    for a in np.arange(110.0, 245.0, 3.0):
        for of in (-0.006, -0.004, -0.002, 0.001, 0.002, 0.003, 0.005):
            x, z = pol31(float(a), of); k = dep28(seen18(), x, z); h = hair32(T, x, z)
            if k is None:
                continue
            if of < 0:
                tot += 1; hid += int(h is not None and h > k)
            else:
                ng += 1; gap += int(h is None or h < k)
    log('H40EAR', json.dumps({'ear_hidden': round(hid / max(tot, 1), 3), 'skin_gap': round(gap / max(ng, 1), 3)}))


# ===== H44 =====
def hit44(tr, x, z):
    h = tr.ray_cast(Vector(to_world(np.array([cf + x, cl - 0.2, z]))), Vector(Lv), 0.19)
    return None if h[0] is None else (0.2 - h[3], h[2])


def all44(objs):
    cs = []; ps = []; k = 0
    for o in objs:
        cs += [tuple(v.co) for v in o.data.vertices]
        ps += [tuple(i + k for i in p.vertices) for p in o.data.polygons]
        k = len(cs)
    return BVHTree.FromPolygons(cs, ps)


def raise44(by, pts, pre):
    # lift only the hair that went below the skin, never above its place before the sink
    names = ('h15_side', 'h15_sweep', 'h15_under')
    C = {n: read40(by[n]) for n in names}; D1 = {n: C[n][1].copy() for n in names}
    lock = {n: set() for n in names}
    for it in range(24):
        tr = {n: tree18(by[n]) for n in names}; up = {n: {} for n in names}
        for x, z, k, left, v in pts:
            g = {n: hit44(tr[n], x, z) for n in names}
            g = {n: q for n, q in g.items() if q is not None}
            if not g or max(q[0] for q in g.values()) >= k + 0.0004:
                continue
            n = 'h15_side' if left else 'h15_sweep'
            if n not in g:
                n = max(g, key=lambda m: g[m][0])
            tgt = k + 0.0009
            if v is not None:
                tgt = min(tgt, v - 0.0004)
            e = tgt - g[n][0]
            if e <= 0.00005:
                continue
            for i in by[n].data.polygons[g[n][1]].vertices:
                if i not in lock[n]:
                    up[n][i] = max(up[n].get(i, 0.0), e)
        moved = False
        for n in names:
            X, D, Z = C[n]
            for i, e in up[n].items():
                q = min(D[i] + e, max(pre[n][i], D[i]))
                if q - D[i] > 0.00001:
                    D[i] = q; moved = True
            put40(by[n], X, D, Z)
        if not moved:
            break
        # give way to the braid, the clip and the order of the hair
        tr = {n: tree18(by[n]) for n in names}; dn = {n: {} for n in names}
        for x, z, k, left, v in pts:
            s = hit44(tr['h15_side'], x, z) if left and v is None else None
            for n in names:
                if v is not None:
                    lim = v - 0.0002
                elif s is not None and n != 'h15_side':
                    lim = s[0] - 0.0004
                else:
                    continue
                h = hit44(tr[n], x, z)
                if h is not None and h[0] > lim:
                    for i in by[n].data.polygons[h[1]].vertices:
                        dn[n][i] = max(dn[n].get(i, 0.0), h[0] - lim + 0.0002)
        for n in names:
            X, D, Z = C[n]
            for i, e in dn[n].items():
                if D[i] > D1[n][i]:
                    D[i] = max(D1[n][i], D[i] - e); lock[n].add(i)
            put40(by[n], X, D, Z)
    return {n: round(float((C[n][1] - D1[n]).max()) * 1000, 1) for n in names}


def sliver44(objs, ztop):
    # hair that only grazes the skin in front of the ear goes below the skin
    xs = np.arange(XC28 + 0.002, XC28 + 0.030, 0.0005); zs = np.arange(ztop + 0.004, ZC28 - 0.005, -0.0005)
    hair = list(objs[:-2]); T = [tree18(o) for o in hair]; ed = np.full(len(xs), np.nan); P = []
    for j, x in enumerate(xs):
        on = False
        for z in zs:
            x_, z_ = float(x), float(z); k = dep28(seen18(), x_, z_)
            if k is None:
                continue
            if np.isnan(ed[j]):
                h = hair32(T, x_, z_)
                if h is not None and h > k:
                    on = True
                elif on:
                    ed[j] = z_
            elif z_ < ed[j] - 0.0010:
                P.append((x_, z_, k))
    ok = ~np.isnan(ed)
    if ok.sum() < 5:
        return {'edge': int(ok.sum())}
    info = {}
    for o in hair:
        X, D, Z = read40(o); D0 = D.copy(); n0 = None; n = 0
        free = Z < np.interp(X, xs[ok], ed[ok]) - 0.0010
        for it in range(10):
            tr = tree18(o); dn = {}; n = 0
            for x, z, k in P:
                h = hit44(tr, x, z)
                if h is not None and h[0] > k - 0.0012:
                    n += 1
                    for i in o.data.polygons[h[1]].vertices:
                        if free[i]:
                            dn[i] = max(dn.get(i, 0.0), h[0] - k + 0.0020)
            if n0 is None:
                n0 = n
            if not dn:
                break
            for i, e in dn.items():
                D[i] = max(D[i] - e, D0[i] - 0.004)
            put40(o, X, D, Z)
        if n0:
            info[o.name] = [n0, n, round(float((D0 - D).max()) * 1000, 1)]
    return info


def body44():
    cs = []; ps = []; off = []; k = 0
    for o in BODY:
        hid = {i for i, m_ in enumerate(o.data.materials) if m_ == M_HIDE}
        c_, p_ = world_mesh(o)
        ps += [tuple(i + k for i in vs) for vs, p in zip(p_, o.data.polygons) if p.material_index not in hid]
        cs.append(c_); off.append((o, k, len(c_))); k += len(c_)
    return np.concatenate(cs), ps, off


def look44(H, B, pts):
    # which skin points are seen, and from which side
    P = []; seen = {}; vis = set(); none = []; over = 0
    for x, z in pts:
        h = hit44(B, x, z)
        if h is None:
            continue
        s = dep28(H, x, z)
        if s is None:
            none.append((round(x * 1000, 1), round(z * 1000, 1)))
        elif s < h[0]:
            over += 1
        P.append((x, z, h[0], h[1], s))
    for yd in (0, 315, 270, 225):
        y = math.radians(yd); d = Fv * math.cos(y) + Lv * math.sin(y); n = 0; dv = Vector(-d)
        for j, (x, z, k, f, s) in enumerate(P):
            O = Vector(to_world(np.array([cf + x, cl - k, z])) + d * 0.5)
            if H.ray_cast(O, dv, 0.4997)[0] is None and B.ray_cast(O, dv, 0.4985)[0] is None:
                n += 1; vis.add(j)
        seen['%03d' % yd] = n
    return P, vis, {'points': len(P), 'skin_over_hair': over, 'seen': seen, 'no_hair': len(none), 'no_hair_at': none[:6]}


def skin44(objs, pts, ztop):
    # the skin that is hidden by the hair steps back, the ear and the face stay
    H = all44(objs); co0, ps, off = body44()
    _, idx, inv = np.unique(np.round(co0 / 0.00002).astype(np.int64), axis=0, return_index=True, return_inverse=True)
    inv = np.asarray(inv).ravel(); e = np.zeros(len(idx)); L = to_local(co0[idx])
    B0 = BVHTree.FromPolygons([tuple(v) for v in co0], ps); memo = {}
    def free(g):
        if g not in memo:
            x, d, z = float(L[g, 0] - cf), float(cl - L[g, 1]), float(L[g, 2])
            ok = d > 0.02 and z >= ztop and XC28 - 0.045 <= x <= XC28 + 0.030 and delta28(x, z) > 0.0008
            if ok:
                s = dep28(H, x, z); ok = s is not None and s > d - 0.008
            if ok and x > XC28 + 0.004:
                s = dep28(H, x, z - 0.002); k = dep28(B0, x, z - 0.002)
                ok = s is not None and k is not None and s > k - 0.0005
            memo[g] = ok
        return memo[g]
    first = None; B = B0
    for it in range(14):
        P, vis, st = look44(H, B, pts)
        if first is None:
            first = st
        need = {}
        for j, (x, z, k, f, s) in enumerate(P):
            if s is None:
                continue
            q = k + 0.0008 - s if s < k + 0.0005 else (0.0008 if j in vis else 0.0)
            if q <= 0:
                continue
            for v in ps[f]:
                g = int(inv[v])
                if free(g):
                    need[g] = max(need.get(g, 0.0), q)
        e2 = e.copy()
        for g, q in need.items():
            e2[g] = min(e[g] + q, 0.005)
        if float((e2 - e).max()) < 0.00001:
            break
        e = e2; co = co0 + np.outer(e[inv], Lv)
        B = BVHTree.FromPolygons([tuple(v) for v in co], ps)
    ev = e[inv]; co = co0 + np.outer(ev, Lv)
    for o, k, n in off:
        ix = np.nonzero(ev[k:k + n] > 0)[0]
        if not len(ix):
            continue
        Mi = np.linalg.inv(np.array(o.matrix_world)[:3, :3]); me = o.data
        for i in ix:
            i = int(i); dv = Vector(Mi @ (Lv * ev[k + i]))
            if me.shape_keys:
                for kb in me.shape_keys.key_blocks:
                    kb.data[i].co = kb.data[i].co + dv
            me.vertices[i].co = me.vertices[i].co + dv
        me.update(); o.update_tag()
    bpy.context.view_layer.update(); EM18.pop('bv', None)
    co2, ps2, _ = body44()
    last = look44(H, BVHTree.FromPolygons([tuple(v) for v in co2], ps2), pts)[2]
    return first, last, {'verts': int((e > 0).sum()), 'back_mm': round(float(e.max()) * 1000, 1),
                         'apply_error_mm': round(float(np.abs(co2 - co).max()) * 1000, 2)}


def rim44(objs):
    # outermost position of the hair for each 1 mm of height
    r = np.full(80, -9.0)
    for o in objs:
        X, D, Z = read40(o); i = np.floor(Z / 0.001).astype(int); q = (i >= 0) & (i < 80)
        np.maximum.at(r, i[q], D[q])
    return r


sink43 = sink42


def sink42(by, objs, G):
    names = ('h15_side', 'h15_sweep', 'h15_under')
    pre = {n: read40(by[n])[1].copy() for n in names}
    sink43(by, objs, G)
    r0 = rim44(objs); ztop = G['zt']
    bt = tree18(objs[-2]); ct = tree18(objs[-1])
    X, D, Z = read40(objs[-2]); _, cx, _, cz = rows42(X, D, Z); pts = []; full = []
    for x in np.arange(XC28 - 0.030, XC28 + 0.022, 0.0008):
        for z in np.arange(ztop + 0.001, 0.050, 0.0008):
            x_, z_ = float(x), float(z)
            if delta28(x_, z_) < 0.0015:
                continue
            k = dep28(seen18(), x_, z_)
            if k is None:
                continue
            v = [h for h in (dep28(bt, x_, z_), dep28(ct, x_, z_)) if h is not None]
            pts.append((x_, z_))
            full.append((x_, z_, k, x_ < float(np.interp(z_, cz[::-1], cx[::-1])), max(v) if v else None))
    h43 = look44(all44(objs), seen18(), pts)[2]
    up = raise44(by, full, pre)
    log('H44RAISE', json.dumps({'up_mm': up}))
    log('H44SLIVER', json.dumps(sliver44(objs, ztop)))
    a_, b_, c_ = skin44(objs, pts, ztop)
    log('H44SKIN', json.dumps(c_))
    log('H44SEEN', json.dumps({'h43': h43, 'after_hair': a_, 'after_skin': b_}))
    r1 = rim44(objs); q = (r0 > -1) & (r1 > -1)
    log('H44RIM', json.dumps({'out_vs_h43_mm': round(float((r1[q] - r0[q]).max()) * 1000, 2)}))

# ===== H46 =====
CUR46 = {'o': None, 'V': None, 'dark': 0.0, 'stat': {}}
BASE46 = r'B:\outputs\3d\h44_20261227-201203\h15.blend'
setuv44 = setuv12
maps44 = maps12
paint44 = paint12


def setuv12(o, strips, wrap):
    # remember the part that is painted now
    CUR46['o'] = o; CUR46['V'] = to_local(verts17(o))
    setuv44(o, strips, wrap)


def pos46(s, u, t, wrap):
    # real position of each pixel: depth below the head top (Hh) and angle from the front
    nr, nc = s['n']; b0 = s['base']; V = CUR46['V']
    if b0 + nr * nc > len(V):
        raise RuntimeError('H46 stop: grid_size %s' % CUR46['o'].name)
    P = V[b0:b0 + nr * nc].reshape(nr, nc, 3)
    if wrap:
        P = np.concatenate([P, P[:, :1]], axis=1); nc += 1
    p = u * (nc - 1); j = np.minimum(p.astype(int), nc - 2); fc = p - j
    q = t * (nr - 1); i = np.minimum(q.astype(int), nr - 2); fr = (q - i)[:, None]
    def at(G):
        C = G[:, j] * (1 - fc) + G[:, j + 1] * fc
        return C[i] * (1 - fr) + C[i + 1] * fr
    az = np.abs(np.degrees(np.arctan2(at(P[:, :, 1]) - cl, at(P[:, :, 0]) - cf)))
    return (top - at(P[:, :, 2])) / Hh, az


def maps12(s, u, t, wrap, RG, SK):
    # gloss made of strands with uneven length and thin soft ends
    tone, eg, gl, ln = maps44(s, u, t, wrap, RG, SK)
    if s['kind'] == 'inner':
        return tone, eg, gl, ln
    th = np.asarray(s['th'], float)
    if wrap:
        th = np.append(th, th[0] + 360.0)
    an = np.interp(u * (len(th) - 1), np.arange(len(th)), th)
    zero = np.zeros((1, 1))
    nz = lambda n, seed: ss19((vn12(an, zero, n, seed)[0] - 0.22) / 0.56)
    big = nz(40, 81); mid = nz(110, 82); f1 = nz(300, 83); m2 = nz(130, 84); f2 = nz(260, 85); wav = nz(24, 86)
    part = CUR46['o'].name.split('.')[0]
    q, az = pos46(s, u, t, wrap)
    wf = 1 - ss19((az - 40.0) / 45.0)
    mf = 1 - ss19((az - 12.0) / 30.0)
    c0 = 0.285 + 0.04 * (1 - wf) + 0.050 * (wav - 0.5)
    hi = 0.050 + 0.070 * mid + 0.060 * f1
    lo = 0.045 + 0.095 * m2 + 0.085 * f2
    d = np.where(q < c0, (c0 - q) / hi, (q - c0) / lo)
    g = ss19(np.clip(1 - d, 0.0, 1.0) * 1.35)
    fine = 0.40 + 0.60 * (0.5 * mid + 0.5 * f1)
    wide = np.maximum(0.35 + 0.65 * big, 0.80 * mf)
    g = g * fine * wide * (0.26 + 0.74 * wf)
    if part == 'h15_sweep':
        g = g * 0.65
    root = 1 - ss19((q + 0.03) / 0.24)
    tip = ss19((q - 0.50) / 0.50)
    CUR46['dark'] = (0.050 + 0.080 * root * (0.75 + 0.50 * mid) + 0.045 * tip)[..., None]
    k = '%s/%s' % (part, s['kind'])
    r = CUR46['stat'].setdefault(k, [0, 0.0, 0.0])
    r[0] += 1; r[1] = max(r[1], float(g.max())); r[2] = max(r[2], float((g > 0.3).mean()))
    return tone, eg, np.maximum(gl, g), ln


def shape46():
    # the shape must be the same as H44
    now = {o.name: np.array([list(v.co) for v in o.data.vertices], float) for o in H9}
    names = list(now)
    with bpy.data.libraries.load(BASE46, link=False) as (src_, dst_):
        have = [n for n in names if n in src_.objects]
        dst_.objects = list(have)
    worst = 0.0; bad = [n for n in names if n not in have]; n_ok = 0; got = list(dst_.objects)
    for n, o in zip(have, got):
        W = None if o is None else np.array([list(v.co) for v in o.data.vertices], float)
        if W is None or W.shape != now[n].shape:
            bad.append(n)
            continue
        worst = max(worst, float(np.abs(W - now[n]).max())); n_ok += 1
    for o in got:
        if o is not None:
            bpy.data.objects.remove(o, do_unlink=True)
    log('H46SHAPE', json.dumps({'parts': len(names), 'compared': n_ok, 'max_diff_mm': round(worst * 1000, 4), 'not_compared': bad}))


def paint12():
    paint44()
    log('H46GLOSS', json.dumps({k: [v[0], round(v[1], 2), round(v[2], 3)] for k, v in CUR46['stat'].items()}))
    shape46()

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

LM = [1.0, 0.6]

def render_row(tag, scale, cen):
    cd.ortho_scale = scale
    files = []
    for yd in VIEWS:
        y = math.radians(yd)
        d = Fv * math.cos(y) + Lv * math.sin(y)
        sdv = Lv * math.cos(y) - Fv * math.sin(y)
        cam.location = Vector(cen + d * 1.5)
        cam.rotation_euler = Vector(-d).to_track_quat('-Z', 'Y').to_euler()
        setlight(d + Uv * LM[0] + sdv * LM[1])
        lo.rotation_euler = Vector(-(d + Uv * LM[0] + sdv * LM[1])).to_track_quat('-Z', 'Y').to_euler()
        f = os.path.join(OUT, f'{tag}_{yd:03d}.png')
        sc.render.filepath = f
        bpy.ops.render.render(write_still=True)
        files.append(f)
    return files

rows = []
setvis(ORIG, True)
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
# 意図: 耳の周りに残る素体の生え際(階段状の面)を消し、肌を見せる。
M_HIDE = bpy.data.materials.new('h15_hide'); M_HIDE.use_nodes = True
nt_ = M_HIDE.node_tree; nt_.nodes.clear()
no_ = nt_.nodes.new('ShaderNodeOutputMaterial'); tr_ = nt_.nodes.new('ShaderNodeBsdfTransparent')
nt_.links.new(tr_.outputs[0], no_.inputs['Surface'])
M_SKIN = line_mat(tuple(srgb2lin(v) for v in (0.99, 0.91, 0.86)))
HID = {'transparent': 0, 'painted': 0}
cs_ = []; ps_ = []; of_ = 0
for o in BODY:
    nap_ = {i for i, m_ in enumerate(o.data.materials) if m_ == M_NAPE}
    c_, p_ = world_mesh(o)
    ps_ += [tuple(i + of_ for i in vs) for vs, p in zip(p_, o.data.polygons) if p.material_index not in nap_]
    cs_.append(c_); of_ += len(c_)
BVS = BVHTree.FromPolygons([tuple(v) for v in np.concatenate(cs_)], ps_)
for o in BODY:
    nap_ = {i for i, m_ in enumerate(o.data.materials) if m_ == M_NAPE}
    if not nap_:
        continue
    c_, p_ = world_mesh(o)
    o.data.materials.append(M_HIDE); o.data.materials.append(M_SKIN)
    ih_ = len(o.data.materials) - 2
    for p, vs in zip(o.data.polygons, p_):
        if p.material_index not in nap_:
            continue
        q_ = c_[list(vs)]; mid_ = q_.mean(axis=0); lq_ = to_local(mid_[None, :])[0]
        az_ = math.degrees(math.atan2(lq_[1] - cl, lq_[0] - cf))
        if not (-142.0 < az_ < -28.0) or lq_[2] > float(np.interp(az_, [-70.0, -50.0, -40.0, -28.0], [0.045, 0.075, 0.095, 0.105])):
            continue
        n_ = np.cross(q_[1] - q_[0], q_[2] - q_[0]); n_ = n_ / max(float(np.linalg.norm(n_)), 1e-12)
        hit_ = BVS.ray_cast(Vector(mid_ + n_ * 0.003), Vector(-n_), 0.013)
        if hit_[0] is not None:
            p.material_index = ih_; HID['transparent'] += 1
        else:
            p.material_index = ih_ + 1; HID['painted'] += 1
    o.data.update()
MET['hairline'] = HID
log('HAIRLINE', json.dumps(HID))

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
    TGT['back'] = max(-0.08, min(-0.05, low - 0.03))
    TGT['side'] = TGT['back'] - 0.010
MET['target_h11c'] = {k: round(v, 3) for k, v in TGT.items()}
log('TARGET', json.dumps(MET['target_h11c']), 'nape_low', MET.get('nape_low'))
H9, MET['h11'] = calibrate()
run31(H9)
patch18()
paint12()
color34(H9)

def openrate(P, D):
    """意図: 髪で隠れるはずの点が見えている割合を数える。"""
    if len(P) == 0:
        return None
    co_, po_ = join(H9)
    bv = BVHTree.FromPolygons([tuple(v) for v in co_], po_)
    n = sum(1 for p, d in zip(P, D) if bv.ray_cast(Vector(p + d * 0.001), Vector(d), 0.3)[0] is None)
    return round(n / len(P), 3)

MET['nape_open'] = openrate(NP, [-Fv] * len(NP))
if len(NP):
    pt_ = to_local(NP); at_ = np.degrees(np.arctan2(pt_[:, 1] - cl, pt_[:, 0] - cf))
    kt_ = (at_ > -88) & (at_ < -50) & (pt_[:, 2] > -0.03)
    dt_ = [math.cos(math.radians(x)) * Fv + math.sin(math.radians(x)) * Lv for x in at_[kt_]]
    MET['temple_open'] = openrate(NP[kt_], dt_)
    log('TEMPLE', MET['temple_open'], 'n', int(kt_.sum()), 'low', MET.get('temple_low'))
an_ = np.degrees(np.arctan2(Q[:, 1] - cl, Q[:, 0] - cf))
ok_ = (an_ > 52) & (an_ < 110) & (Q[:, 2] > -0.3 * Hh) & (Q[:, 2] < 0.25 * Hh)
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
MET['ear_show'] = openrate(to_world(EAR14), [-Lv] * len(EAR14)) if len(EAR14) else None
log('EARSHOW', MET['ear_show'])
MET['sweep_check'] = check18(H9)
log('SWEEP', json.dumps(MET['sweep_check']))
MET['ear_line'] = earline18()
log('EARLINE', json.dumps(MET['ear_line']))
log('SHELL', json.dumps(MET['hidden_shell_mm']))
log('CALM', json.dumps(MET['calm_mm']))
log('TUCK', json.dumps(MET['cap_tuck']))
MET['sweep_front'] = show18(H9)
log('SHOW', json.dumps(MET['sweep_front']))
MET['wave_mm'] = wave15(H9)
log('WAVE', json.dumps(MET['wave_mm']))
log('FLOW', json.dumps({'err_deg': MET['flow_err'], 'az': MET['flow_az']}))
log('RED', json.dumps({'sweep': MET['red_sweep'], 'bang': MET['red_bang']}))
setvis(H9, True)
log('METRIC', json.dumps(MET['h11']))
old = [os.path.join(argv[4], f'h15_head_{y:03d}.png') for y in VIEWS]
if all(os.path.isfile(f) for f in old):
    rows.append(('h21_prev_head', old))
rows.append(('h15', render_row('h15', 2.3 * Hh, CEN_FULL)))
big12 = render_row('h15_head', 1.45 * Hh, CEN_HEAD)
rows.append(('h15_head', big12))
VIEWS[:] = [0, 315, 270, 225]
render_row('h15_ear', 0.62 * Hh, to_world(np.array([cf, cl - 0.075, 0.030])))
parts18(H9)
ims20 = []
for y_ in (0, 315, 270, 225):
    im_ = bpy.data.images.load(os.path.join(OUT, f'h15_ear_{y_:03d}.png'))
    ims20.append(np.array(im_.pixels[:], np.float32).reshape(im_.size[1], im_.size[0], 4))
    bpy.data.images.remove(im_)
savepng12(np.concatenate(ims20, axis=1), os.path.join(OUT, 'contact_h22_ear.png'))
VIEWS[:] = [315]
diag_ = render_row('h15_diag', 1.45 * Hh, CEN_HEAD)
VIEWS[:] = [0, 45, 90, 180, 270]
close12([big12[0], '', '', diag_[0], big12[4]])
# 意図: 影が多く入る光でも、輪と裾が破綻しないかを同じ向きで見る。
LM[:] = [0.5, -1.6]
rows.append(('h15_shadow', render_row('h15_shadow', 1.45 * Hh, CEN_HEAD)))
LM[:] = [1.0, 0.6]
MET['pushed_verts'] = PUSH['n']
MET['target_noel_eye'] = {'width_over_hairH': 0.95, 'depth_over_hairH': 0.92, 'side_bottom_vs_chin': -0.06, 'back_bottom_vs_chin': -0.05, 'eyes': 'visible'}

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
img.filepath_raw = os.path.join(OUT, 'contact_h22.png'); img.file_format = 'PNG'; img.save()
MET['rows'] = [r[0] for r in rows]; MET['cols'] = VIEWS
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, 'h15.blend'))
MET['sec'] = round(time.time() - T0, 1)
log('RESULT', json.dumps(MET))
