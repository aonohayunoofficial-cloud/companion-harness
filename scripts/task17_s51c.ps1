& {
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
Add-Type -AssemblyName System.Drawing
$ts = Get-Date -Format 'yyyyMMdd-HHmmss'
$Root = 'A:\workspace'
$Out = "$Root\results\task17_s51c_$ts.txt"
$Dir = "B:\outputs\3d\s51c_$ts"
$LogDir = "A:\SkinTokens\_log\s51c_$ts"
$Blender = 'A:\Blender\blender-5.3.1-windows-x64\blender.exe'
$StRepo = 'A:\SkinTokens\repo'
$StPy = 'A:\SkinTokens\.venv\Scripts\python.exe'
$S51 = 'B:\outputs\3d\s51_20261220-174908'
$P5 = 'B:\outputs\3d\pilot5_20261219-221344'
$P4 = 'B:\outputs\3d\pilot4_20261219-181145'
$Tags = 'a_s1001','a_s2002','a_s3003','a_s4004','a_s5005','b_s1001','b_s2002','b_s3003','b_s4004','b_s5005'
$MaxTry = 3
$Py = "$Root\scripts\task17_st_inspect3.py"
$L = New-Object System.Collections.Generic.List[string]
function W($s) { $L.Add($s); Write-Host $s }
function Vram { try { [int](((& nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits) | Select-Object -First 1).Trim()) } catch { -1 } }
function KillSt {
  Get-Process -Name 'python*' -ErrorAction SilentlyContinue | Where-Object { $pp = ''; try { $pp = $_.Path } catch { }; $pp -like 'A:\SkinTokens*' } | ForEach-Object {
    W "  残っていた SkinTokens の python を止めた pid $($_.Id)"; Stop-Process -Id $_.Id -Force -ErrorAction SilentlyContinue }
}
try { $self = $MyInvocation.MyCommand.ScriptBlock.ToString(); [IO.File]::WriteAllText("$Root\scripts\task17_s51c.ps1", "& {$self}", (New-Object Text.UTF8Encoding $true)) } catch { }

$code = @'
import bpy, sys, math
import numpy as np
from mathutils import Vector, Quaternion
from mathutils.bvhtree import BVHTree
argv = sys.argv[sys.argv.index("--") + 1:]
src, outdir, tag = argv[0], argv[1], argv[2]
mode = argv[3] if len(argv) > 3 else "normal"
HREAL = 1.55
def P(*a): print("T17R", tag, *a, flush=True)
def fin(code, extra=""):
    P("RESULT", code, extra); P("DONE"); sys.exit(0)
if src.lower().endswith(".blend"):
    bpy.ops.wm.open_mainfile(filepath=src)
else:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=src)
rm = []
for o in list(bpy.data.objects):
    if o.type == "MESH" and len(o.data.vertices) < 1000:
        rm.append(o.name); bpy.data.objects.remove(o, do_unlink=True)
P("mode", mode, "small_meshes_removed", ",".join(rm) if rm else "none")
arms = [o for o in bpy.data.objects if o.type == "ARMATURE"]
meshes = [o for o in bpy.data.objects if o.type == "MESH"]
if len(arms) != 1 or len(meshes) != 1:
    fin("ERR", "armatures=%d_meshes=%d" % (len(arms), len(meshes)))
A = arms[0]; M = meshes[0]; AM = A.matrix_world
linked = any(md.type == "ARMATURE" and md.object == A for md in M.modifiers) or (M.parent == A and M.parent_type == "ARMATURE")
if not linked: fin("ERR", "mesh_not_linked_to_armature")
def clear():
    for pb in A.pose.bones:
        pb.rotation_mode = "QUATERNION"; pb.rotation_quaternion = (1, 0, 0, 0); pb.location = (0, 0, 0); pb.scale = (1, 1, 1)
clear()
nv = len(M.data.vertices)
zero = sum(1 for v in M.data.vertices if not any(g.weight > 1e-4 for g in v.groups))
P("verts", nv, "bones", len(A.data.bones), "groups", len(M.vertex_groups), "noweight_pct %.2f" % (100.0 * zero / nv))
def ev():
    dg = bpy.context.evaluated_depsgraph_get(); dg.update()
    eo = M.evaluated_get(dg); me = eo.to_mesh()
    co = np.empty(len(me.vertices) * 3, dtype=np.float32); me.vertices.foreach_get("co", co)
    eo.to_mesh_clear()
    mw = np.array(M.matrix_world, dtype=np.float64)
    co = co.reshape(-1, 3).astype(np.float64)
    return co @ mw[:3, :3].T + mw[:3, 3]
A.data.pose_position = "REST"; V0 = ev(); A.data.pose_position = "POSE"
if V0.shape[0] != nv: fin("ERR", "modifier_changes_topology")
me = M.data; me.calc_loop_triangles()
tri = np.empty(len(me.loop_triangles) * 3, dtype=np.int32); me.loop_triangles.foreach_get("vertices", tri); tri = tri.reshape(-1, 3)
ed = np.empty(len(me.edges) * 2, dtype=np.int32); me.edges.foreach_get("vertices", ed); ed = ed.reshape(-1, 2)
zmin, zmax = V0[:, 2].min(), V0[:, 2].max(); h = zmax - zmin; s = HREAL / h
TRI = V0[tri]
bvh = BVHTree.FromPolygons(V0.tolist(), tri.tolist())
l0 = np.linalg.norm(V0[ed[:, 0]] - V0[ed[:, 1]], axis=1); ok_e = l0 > 1e-9
def wind(p):
    a = TRI[:, 0] - p; b = TRI[:, 1] - p; c = TRI[:, 2] - p
    la = np.linalg.norm(a, axis=1); lb = np.linalg.norm(b, axis=1); lc = np.linalg.norm(c, axis=1)
    num = np.einsum("ij,ij->i", a, np.cross(b, c))
    den = la * lb * lc + np.einsum("ij,ij->i", a, b) * lc + np.einsum("ij,ij->i", b, c) * la + np.einsum("ij,ij->i", c, a) * lb
    return abs(float(np.arctan2(num, den).sum() / (2 * np.pi)))
def surf(p):
    r = bvh.find_nearest(Vector(p)); return r[3] * s * 1000 if r[3] is not None else -1
bones = A.data.bones
H = {b.name: np.array(AM @ b.head_local) for b in bones}
T = {b.name: np.array(AM @ b.tail_local) for b in bones}
def nd(b): return 1 + sum(nd(c) for c in b.children)
def allz(b):
    z = [H[b.name][2], T[b.name][2]]
    for c in b.children: z += allz(c)
    return z
def allx(b):
    x = [H[b.name][0]]
    for c in b.children: x += allx(c)
    return x
def chain(b):
    c = [b]
    while len(c[-1].children) == 1: c.append(c[-1].children[0])
    return c
def tree(b, d=0):
    out = ["%s%s(%d)" % ("." * d, b.name, len(b.children))]
    if d < 3:
        for c in b.children: out += tree(c, d + 1)
    return out
mp = {}; why = ""; root = None
try:
    root = max([b for b in bones if b.parent is None], key=nd)
    hb = root
    while len(hb.children) == 1: hb = hb.children[0]
    if len(hb.children) < 3: raise Exception("hips_children_%d" % len(hb.children))
    ch = sorted(hb.children, key=lambda c: np.mean(allz(c)))
    legs = ch[:2]; up = max(ch[2:], key=lambda c: max(allz(c)))
    sc = chain(up); br = sc[-1]
    if len(br.children) < 3: raise Exception("chest_children_%d" % len(br.children))
    neck = max(br.children, key=lambda c: max(allz(c)))
    rest = [c for c in br.children if c != neck]
    hx = H[hb.name][0]
    rest = sorted(rest, key=lambda c: abs(np.mean(allx(c)) - hx), reverse=True)[:2]
    lc0 = chain(legs[0]); lc1 = chain(legs[1])
    def toe_dir(lc):
        if len(lc) >= 4: return H[lc[3].name][1] - H[lc[2].name][1]
        if len(lc) >= 3: return T[lc[2].name][1] - H[lc[2].name][1]
        return 0.0
    fy = -1.0 if (toe_dir(lc0) + toe_dir(lc1)) < 0 else 1.0
    F = np.array([0, fy, 0.0]); UP = np.array([0, 0, 1.0]); LV = np.cross(UP, F)
    P("front", "-Y" if fy < 0 else "+Y")
    def side(b): return "left" if (np.mean(allx(b)) - hx) * LV[0] > 0 else "right"
    mp["hips"] = hb.name; mp["spine"] = sc[0].name
    if len(sc) >= 2: mp["chest"] = sc[1].name
    if len(sc) >= 3: mp["upperChest"] = sc[-1].name
    nc = chain(neck)
    if len(nc) >= 2: mp["neck"] = nc[0].name; mp["head"] = nc[1].name
    else: mp["head"] = nc[0].name
    for a in rest:
        sd = side(a); ac = chain(a)
        if len(ac) < 3: raise Exception("arm_chain_%d" % len(ac))
        mp[sd + "Hand"] = ac[-1].name; mp[sd + "LowerArm"] = ac[-2].name; mp[sd + "UpperArm"] = ac[-3].name
        if len(ac) >= 4: mp[sd + "Shoulder"] = ac[-4].name
        P("arm", sd, "chain", len(ac), "fingers_under_hand", nd(ac[-1]) - 1)
    for lg in legs:
        sd = side(lg); lc = chain(lg)
        if len(lc) < 3: raise Exception("leg_chain_%d" % len(lc))
        mp[sd + "UpperLeg"] = lc[0].name; mp[sd + "LowerLeg"] = lc[1].name; mp[sd + "Foot"] = lc[2].name
        if len(lc) >= 4: mp[sd + "Toes"] = lc[3].name
    req = ["hips", "spine", "head"] + [s_ + k for s_ in ("left", "right") for k in ("UpperArm", "LowerArm", "Hand", "UpperLeg", "LowerLeg", "Foot")]
    miss = [k for k in req if k not in mp]
    if miss: raise Exception("missing_" + "+".join(miss))
except Exception as e:
    why = str(e)
P("map", "OK" if not why else "NG " + why, ";".join("%s=%s" % kv for kv in mp.items()))
if why:
    if root is not None: P("tree", " ".join(tree(root))[:1500])
    fin("MAPNG", why)
hp = H[mp["hips"]]
ins = []
for frac in (0.60, 0.72, 0.92):
    z = zmin + frac * h; o = Vector((hp[0], V0[:, 1].min() - 0.5 * h, z)); d = Vector((0, 1, 0))
    r1 = bvh.ray_cast(o, d)
    if r1[0] is None: continue
    r2 = bvh.ray_cast(r1[0] + d * 1e-4, d)
    if r2[0] is None: continue
    ins.append(np.array((r1[0] + r2[0]) / 2))
lo = V0.min(axis=0) - 0.05 * h; hi = V0.max(axis=0) + 0.05 * h
outs = [np.array([x, y, z]) for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]
outs.append(np.array([hp[0], (lo[1] + hi[1]) / 2, zmax + 0.05 * h]))
gap = np.array([hp[0], np.mean(V0[V0[:, 2] < zmin + 0.2 * h][:, 1]), zmin + 0.15 * h])
if surf(gap) >= 10: outs.append(gap)
c_in = sum(1 for p in ins if wind(p) > 0.5); c_out = sum(1 for p in outs if wind(p) < 0.5)
ok0 = len(ins) == 3 and c_in == 3 and c_out == len(outs)
P("check0", "OK" if ok0 else "NG", "in %d/%d out %d/%d" % (c_in, len(ins), c_out, len(outs)))
if not ok0: fin("RULERNG")
main = [k for k in mp if not k.endswith("Toes")]
outj = []
for k in main:
    p = H[mp[k]]; w = wind(p); sm = surf(p)
    P("joint", k, "in" if w > 0.5 else "out", "w %.2f" % w, "surf %d mm" % sm)
    if w <= 0.5: outj.append(k)
P("primary", "OK" if not outj else "NG " + ",".join(outj))
segs = []
for seq in (["hips", "spine", "chest", "upperChest", "neck", "head"],
            ["upperChest", "leftShoulder", "leftUpperArm", "leftLowerArm", "leftHand"], ["upperChest", "rightShoulder", "rightUpperArm", "rightLowerArm", "rightHand"],
            ["hips", "leftUpperLeg", "leftLowerLeg", "leftFoot"], ["hips", "rightUpperLeg", "rightLowerLeg", "rightFoot"]):
    q = [k for k in seq if k in mp]
    if seq[0] == "upperChest" and "upperChest" not in mp: q = [("chest" if "chest" in mp else "spine")] + q
    segs += list(zip(q[:-1], q[1:]))
lout = []
for a, b in segs:
    for f in (0.25, 0.5, 0.75):
        if wind(H[mp[a]] * (1 - f) + H[mp[b]] * f) <= 0.5: lout.append("%s-%s@%.2f" % (a, b, f))
P("lines_out", len(lout), ",".join(lout[:12]))
def L_(a, b): return float(np.linalg.norm(H[mp[b]] - H[mp[a]]))
armr = L_("leftUpperArm", "leftHand") / L_("rightUpperArm", "rightHand"); legr = L_("leftUpperLeg", "leftFoot") / L_("rightUpperLeg", "rightFoot")
P("sym arm %.2f leg %.2f" % (armr, legr))
def rot(k, axis, deg):
    if k not in mp: return
    pb = A.pose.bones[mp[k]]; ax = Vector(axis)
    if ax.length < 1e-9: return
    ax = (AM.to_3x3().inverted() @ ax).normalized()
    Ml = pb.bone.matrix_local.to_quaternion()
    pb.rotation_quaternion = Ml.inverted() @ Quaternion(ax, math.radians(deg)) @ Ml
def dirv(a, b): v = H[mp[b]] - H[mp[a]]; return v / np.linalg.norm(v)
def raise_arm(sd, total, coupled):
    ax = np.cross(dirv(sd + "UpperArm", sd + "LowerArm"), UP)
    if coupled and (sd + "Shoulder") in mp:
        rot(sd + "Shoulder", ax, total / 3.0); rot(sd + "UpperArm", ax, total * 2.0 / 3.0)
    else:
        rot(sd + "UpperArm", ax, total)
ck = "upperChest" if "upperChest" in mp else ("chest" if "chest" in mp else "spine")
nk = "neck" if "neck" in mp else "head"
sh_z = min(H[mp["leftUpperArm"]][2], H[mp["rightUpperArm"]][2]) - 0.03 / s
half = 0.8 * min(abs(np.dot(H[mp["leftUpperArm"]] - hp, LV)), abs(np.dot(H[mp["rightUpperArm"]] - hp, LV)))
torso = (V0[:, 2] > hp[2]) & (V0[:, 2] < sh_z) & (np.abs((V0 - hp) @ LV) < half)
P("torso_verts", int(torso.sum()))
if torso.sum() < 500:
    if outj: fin("FAIL1", ",".join(outj) + "+torso_small")
    fin("ERR", "torso_small")
if mode == "bad":
    reg = torso & (V0[:, 2] > sh_z - 0.20 / s) & (((V0 - hp) @ LV) > 0)
    idx = np.nonzero(reg)[0].tolist()
    for g in M.vertex_groups: g.add(idx, 0.0, "REPLACE")
    vg = M.vertex_groups.get(mp["leftUpperArm"])
    if vg is None: fin("ERR", "no_group_leftUpperArm")
    vg.add(idx, 1.0, "REPLACE"); M.data.update()
    P("corrupt_left verts %d pct_of_torso %.1f" % (len(idx), 100.0 * len(idx) / torso.sum()))
res = {}; mvL = None
for sd in ("left", "right"):
    clear(); raise_arm(sd, 90, False)
    mv = np.linalg.norm(ev() - V0, axis=1) * s
    if sd == "left": mvL = mv
    res[sd] = (100.0 * np.mean(mv[torso] > 0.02), 1000 * mv[torso].max())
P("drag L %.1f%% max %d mm / R %.1f%% max %d mm" % (res["left"][0], res["left"][1], res["right"][0], res["right"][1]))
TA0 = 0.5 * np.linalg.norm(np.cross(TRI[:, 1] - TRI[:, 0], TRI[:, 2] - TRI[:, 0]), axis=1)
CEN0 = TRI.mean(axis=1)
SHN = {}
for sd in ("left", "right"):
    SHN[sd] = (np.linalg.norm(CEN0 - H[mp[sd + "UpperArm"]], axis=1) * s < 0.10) & (TA0 > 1e-14)
def shoulder_m(Vp, sd):
    nm = SHN[sd]
    if not nm.any(): return None
    t = tri[nm]
    a = 0.5 * np.linalg.norm(np.cross(Vp[t[:, 1]] - Vp[t[:, 0]], Vp[t[:, 2]] - Vp[t[:, 0]]), axis=1)
    r = a / TA0[nm]
    return (float(a.sum() / TA0[nm].sum()), 100.0 * np.mean(r < 0.5), 100.0 * np.mean(r > 2.0), t[r < 0.5])
mvLc = None; SQ = {}
if mode != "bad":
    hasSh = [sd for sd in ("left", "right") if (sd + "Shoulder") in mp]
    P("shoulder_bones", ",".join(hasSh) if hasSh else "none")
    rc = {}
    for sd in ("left", "right"):
        clear(); raise_arm(sd, 90, True)
        mv = np.linalg.norm(ev() - V0, axis=1) * s
        if sd == "left": mvLc = mv
        rc[sd] = (100.0 * np.mean(mv[torso] > 0.02), 1000 * mv[torso].max())
    P("drag_coupled L %.1f%% max %d mm / R %.1f%% max %d mm" % (rc["left"][0], rc["left"][1], rc["right"][0], rc["right"][1]))
    for md, cp in (("fixed", False), ("coupled", True)):
        clear(); raise_arm("left", 90, cp); raise_arm("right", 90, cp); Vp = ev()
        msk = np.zeros(nv, dtype=bool); parts = []
        for sd in ("left", "right"):
            r_ = shoulder_m(Vp, sd)
            if r_ is None:
                parts.append("%s n/a" % sd[0].upper()); continue
            parts.append("%s area %.2f sq %.1f%% st %.1f%%" % (sd[0].upper(), r_[0], r_[1], r_[2]))
            if len(r_[3]): msk[r_[3].ravel()] = True
        SQ[md] = msk
        P("shoulder", md, " / ".join(parts))
def pose_full():
    rot("spine", np.cross(UP, F), 10); rot(nk, UP, 30)
    rot("leftUpperArm", np.cross(dirv("leftUpperArm", "leftLowerArm"), UP), 90)
    rot("rightUpperArm", np.cross(dirv("rightUpperArm", "rightLowerArm"), F), 40)
    rot("rightLowerArm", np.cross(dirv("rightLowerArm", "rightHand"), F), 60)
    rot("rightUpperLeg", np.cross(dirv("rightUpperLeg", "rightLowerLeg"), F), 30)
    rot("rightLowerLeg", np.cross(dirv("rightLowerLeg", "rightFoot"), -F), 50)
clear(); pose_full(); V2 = ev()
l2 = np.linalg.norm(V2[ed[:, 0]] - V2[ed[:, 1]], axis=1)
st = 100.0 * np.mean(l2[ok_e] / l0[ok_e] > 2.0)
P("stretch_full %.2f%%" % st)
sec = []
if lout: sec.append("lines")
if not (0.9 <= armr <= 1.1): sec.append("arm_LR")
if not (0.9 <= legr <= 1.1): sec.append("leg_LR")
if res["left"][0] > 5 or res["right"][0] > 5: sec.append("drag")
if res["left"][1] > 100 or res["right"][1] > 100: sec.append("drag_max")
if st >= 1.0: sec.append("stretch")
if outj: P("RESULT FAIL1", ",".join(outj))
elif sec: P("RESULT FAIL2", ",".join(sec))
else: P("RESULT PASS2")
col0 = np.tile(np.array([0.82, 0.82, 0.82, 1.0], dtype=np.float32), (nv, 1))
at = M.data.color_attributes.new("t17", "FLOAT_COLOR", "POINT")
M.data.color_attributes.active_color = at
def setcol(mask):
    col = col0.copy(); col[mask] = [1.0, 0.1, 0.1, 1.0]
    at.data.foreach_set("color", col.ravel()); M.data.update()
scn = bpy.context.scene
if scn.world is None: scn.world = bpy.data.worlds.new("w")
scn.world.color = (1, 1, 1)
scn.render.engine = "BLENDER_WORKBENCH"; scn.render.resolution_percentage = 100
sh = scn.display.shading; sh.light = "STUDIO"
ctr = (V0.min(axis=0) + V0.max(axis=0)) / 2
tgt = bpy.data.objects.new("t17t", None); scn.collection.objects.link(tgt)
cd = bpy.data.cameras.new("t17c"); cd.type = "ORTHO"; cd.clip_end = 100 * h
cam = bpy.data.objects.new("t17c", cd); scn.collection.objects.link(cam); scn.camera = cam
tc = cam.constraints.new("TRACK_TO"); tc.target = tgt; tc.track_axis = "TRACK_NEGATIVE_Z"; tc.up_axis = "UP_Y"
def shot(name, dvec, xray, center=None, scale=None, res_=(320, 400)):
    c0 = np.array(ctr if center is None else center, dtype=float)
    d = np.array(dvec, dtype=float); d /= np.linalg.norm(d)
    tgt.location = Vector(c0); cam.location = Vector(c0 + d * 10 * h)
    cd.ortho_scale = 1.2 * h if scale is None else scale
    scn.render.resolution_x, scn.render.resolution_y = res_
    sh.show_xray = xray; sh.xray_alpha = 0.35
    scn.render.filepath = "%s\\%s_%s.png" % (outdir, tag, name)
    bpy.ops.render.render(write_still=True)
sh.color_type = "VERTEX"
if mode == "bad":
    setcol(torso & (mvL > 0.03))
    clear(); raise_arm("left", 90, False)
    shot("2_raise_front", F, False)
    P("DONE"); sys.exit(0)
A.data.pose_position = "REST"; sh.color_type = "OBJECT"; M.color = (0.85, 0.85, 0.85, 1)
sph = []
for k in mp:
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.012 * h, location=Vector(H[mp[k]]), segments=12, ring_count=8)
    o = bpy.context.active_object; o.color = (1, 0.1, 0.1, 1); sph.append(o)
shot("1_joints", F, True)
for o in sph: bpy.data.objects.remove(o, do_unlink=True)
A.data.pose_position = "POSE"; sh.color_type = "VERTEX"
setcol(torso & (mvL > 0.03))
clear(); raise_arm("left", 90, False)
shot("2_raise_front", F, False)
shot("3_raise_back", -F + LV, False)
clear(); pose_full(); shot("4_pose", F + LV, False)
if mvLc is not None:
    setcol(torso & (mvLc > 0.03))
    clear(); raise_arm("left", 90, True)
    shot("5_raise_front_c", F, False)
ctrS = H[mp[ck]] + UP * (0.05 / s)
for md, cp, n1, n2 in (("fixed", False, "s1_fixed_front", "s2_fixed_back"), ("coupled", True, "s3_coupled_front", "s4_coupled_back")):
    setcol(SQ.get(md, np.zeros(nv, dtype=bool)))
    clear(); raise_arm("left", 90, cp); raise_arm("right", 90, cp)
    shot(n1, F, False, ctrS, 0.60 / s, (512, 512))
    shot(n2, -F, False, ctrS, 0.60 / s, (512, 512))
def local_m(Vp, center, r_m):
    near = (np.linalg.norm(V0[ed[:, 0]] - center, axis=1) * s < r_m) & ok_e
    if not near.any(): return (-1.0, -1.0)
    r = np.linalg.norm(Vp[ed[near, 0]] - Vp[ed[near, 1]], axis=1) / l0[near]
    return (100.0 * np.mean(r > 2.0), 100.0 * np.mean(r < 0.3))
def p_arm():
    raise_arm("left", 90, False); raise_arm("right", 90, False)
def p_elbow(): rot("leftLowerArm", np.cross(dirv("leftLowerArm", "leftHand"), F), 90)
def p_knee(): rot("leftLowerLeg", np.cross(dirv("leftLowerLeg", "leftFoot"), -F), 90)
def p_crotch():
    rot("leftUpperLeg", np.cross(dirv("leftUpperLeg", "leftLowerLeg"), F), 60)
    rot("rightUpperLeg", np.cross(dirv("rightUpperLeg", "rightLowerLeg"), -F), 20)
def p_neck(): rot(nk, UP, 45)
closes = [
    ("c1_armpits_front", p_arm, F, H[mp[ck]], 0.75, None),
    ("c2_armpits_back", p_arm, -F, H[mp[ck]], 0.75, None),
    ("c3_elbow_left", p_elbow, LV, H[mp["leftLowerArm"]], 0.40, ("elbow", H[mp["leftLowerArm"]], 0.08)),
    ("c4_knee_left", p_knee, LV, H[mp["leftLowerLeg"]], 0.50, ("knee", H[mp["leftLowerLeg"]], 0.10)),
    ("c5_crotch", p_crotch, F + 0.6 * LV, hp - UP * 0.08 / s, 0.60, ("crotch", hp, 0.15)),
    ("c6_neck", p_neck, F, H[mp[nk]], 0.45, ("neck", H[mp[nk]], 0.10)),
]
for name, fn, dv, cc, sc_m, loc in closes:
    clear(); fn(); Vp = ev()
    mv = np.linalg.norm(Vp - V0, axis=1) * s
    setcol(torso & (mv > 0.03))
    if loc:
        a_, b_ = local_m(Vp, loc[1], loc[2])
        P("local", loc[0], "st %.2f%% sq %.2f%%" % (a_, b_))
    shot(name, dv, False, cc, sc_m / s, (512, 512))
P("DONE")
'@
[IO.File]::WriteAllText($Py, $code, (New-Object Text.UTF8Encoding $false))

function Inspect($src, $tag, $mode, $cd) {
  New-Item -ItemType Directory -Force -Path $cd | Out-Null
  $lo = "{0}\insp_{1}_{2}_{3}.out.txt" -f $LogDir, $tag, $mode, (Split-Path $cd -Leaf)
  $al = @('-b', '--factory-startup', '--python', $Py, '--', $src, $cd, $tag, $mode)
  $p = Start-Process -FilePath $Blender -ArgumentList $al -NoNewWindow -PassThru -RedirectStandardOutput $lo -RedirectStandardError "$lo.err"
  $null = $p.Handle
  if (-not $p.WaitForExit(900000)) { try { $p.Kill() } catch { }; W "   時間切れ（900 秒）" }
  $pre = "T17R $tag "
  $lines = @(Get-Content -LiteralPath $lo -Encoding UTF8 | Where-Object { $_.StartsWith($pre) } | ForEach-Object { $_.Substring($pre.Length) })
  foreach ($x in $lines) { W "   $x" }
  $r = @($lines | Where-Object { $_.StartsWith('RESULT ') } | Select-Object -Last 1)
  if ($r.Count -eq 0) {
    foreach ($e in @(Get-Content -LiteralPath $lo, "$lo.err" -Encoding UTF8 -ErrorAction SilentlyContinue | Select-String -Pattern 'Error|Traceback' | Select-Object -Last 3)) { W "   | $($e.Line)" }
    return @{ code = 'CRASH'; extra = ''; lines = $lines }
  }
  $parts = $r[0].Substring(7).Trim() -split ' ', 2
  $ex = ''; if ($parts.Count -gt 1) { $ex = $parts[1] }
  return @{ code = $parts[0]; extra = $ex; lines = $lines }
}
function RunSt($n, $list) {
  $in = "$Dir\in\try$n"; $od = "$Dir\rig\try$n"
  New-Item -ItemType Directory -Force -Path $in, $od | Out-Null
  foreach ($t in $list) { Copy-Item -LiteralPath $InOf[$t] -Destination "$in\$t.glb" -Force }
  $lo = "$LogDir\demo_try$n.out.txt"
  $lim = 300 + 150 * @($list).Count
  $p = Start-Process -FilePath $StPy -ArgumentList @('demo.py', '--input', $in, '--output', $od) -WorkingDirectory $StRepo -NoNewWindow -PassThru -RedirectStandardOutput $lo -RedirectStandardError "$lo.err"
  $null = $p.Handle; $t0 = Get-Date; $peak = 0
  while (-not $p.HasExited) {
    $v = Vram; if ($v -gt $peak) { $peak = $v }
    if (((Get-Date) - $t0).TotalSeconds -gt $lim) { W "  時間切れ（$lim 秒）で止めた"; try { & taskkill /T /F /PID $p.Id | Out-Null } catch { }; break }
    Start-Sleep -Seconds 2
  }
  $p.WaitForExit(); KillSt
  W ("  exit {0} / {1:N0} 秒 / VRAM 最大 {2} MiB" -f $p.ExitCode, ((Get-Date) - $t0).TotalSeconds, $peak)
  foreach ($e in @(Get-Content -LiteralPath $lo, "$lo.err" -Encoding UTF8 -ErrorAction SilentlyContinue | Select-String -Pattern '\[Error\]|Traceback|Error:' | Select-Object -Last 5)) { W "  | $($e.Line)" }
  return $od
}
function Sheet($tags, $file) {
  $cw = 240; $chh = 300; $lh = 26
  $names = '1_joints', '2_raise_front', '5_raise_front_c', '4_pose'
  $bmp = [Drawing.Bitmap]::new(4 * $cw, $tags.Count * ($chh + $lh) + $lh)
  $g = [Drawing.Graphics]::FromImage($bmp); $g.Clear([Drawing.Color]::White); $g.InterpolationMode = 'HighQualityBicubic'
  $font = [Drawing.Font]::new('Meiryo', 10)
  $hdr = '関節（透かし）', '左腕上げ・肩を止めて', '左腕上げ・肩も動かす', '全身ポーズ'
  for ($i = 0; $i -lt 4; $i++) { $g.DrawString($hdr[$i], $font, [Drawing.Brushes]::Black, ($i * $cw + 4), 4) }
  $y = $lh
  foreach ($t in $tags) {
    $g.FillRectangle([Drawing.Brushes]::Gainsboro, 0, $y, 4 * $cw, $lh)
    $g.DrawString(("{0} / {1}" -f $t, $Label[$t]), $font, [Drawing.Brushes]::Black, 4, ($y + 4))
    $i = 0
    foreach ($n in $names) {
      $f = Join-Path ([string]$Res[$t].cells) ("{0}_{1}.png" -f $t, $n)
      if ($Res[$t].cells -and (Test-Path -LiteralPath $f)) { $im = [Drawing.Image]::FromFile($f); $g.DrawImage($im, $i * $cw, $y + $lh, $cw, $chh); $im.Dispose() }
      $i++
    }
    $y += $chh + $lh
  }
  $g.Dispose(); $bmp.Save($file, [Drawing.Imaging.ImageFormat]::Png); $bmp.Dispose(); W "  一覧: $file"
}
function CloseSheet($t, $cells, $label, $file) {
  $names = 'c1_armpits_front', 'c2_armpits_back', 'c3_elbow_left', 'c4_knee_left', 'c5_crotch', 'c6_neck'
  $titles = '両脇（両腕上げ・正面）', '両脇（両腕上げ・後ろ）', '左ひじ 90 度（横から）', '左ひざ 90 度（横から）', '股（脚を前後）', '首 45 度'
  if (-not (Test-Path -LiteralPath (Join-Path $cells ("{0}_{1}.png" -f $t, $names[0])))) { return }
  $c = 512; $lh = 28
  $bmp = [Drawing.Bitmap]::new(3 * $c, $lh + 2 * ($c + $lh))
  $g = [Drawing.Graphics]::FromImage($bmp); $g.Clear([Drawing.Color]::White)
  $font = [Drawing.Font]::new('Meiryo', 11)
  $g.FillRectangle([Drawing.Brushes]::Gainsboro, 0, 0, 3 * $c, $lh)
  $g.DrawString(("{0} / {1}" -f $t, $label), $font, [Drawing.Brushes]::Black, 4, 4)
  for ($i = 0; $i -lt 6; $i++) {
    $x = ($i % 3) * $c; $y = $lh + [math]::Floor($i / 3) * ($c + $lh)
    $g.DrawString($titles[$i], $font, [Drawing.Brushes]::Black, ($x + 4), ($y + 4))
    $f = Join-Path $cells ("{0}_{1}.png" -f $t, $names[$i])
    if (Test-Path -LiteralPath $f) { $im = [Drawing.Image]::FromFile($f); $g.DrawImage($im, $x, $y + $lh, $c, $c); $im.Dispose() }
  }
  $g.Dispose(); $bmp.Save($file, [Drawing.Imaging.ImageFormat]::Png); $bmp.Dispose(); W "  近写し: $file"
}
function ShoulderAll($rows, $file) {
  $c = 256; $lh = 24
  $names = 's1_fixed_front', 's2_fixed_back', 's3_coupled_front', 's4_coupled_back'
  $hdr = '肩を止めて（正面）', '肩を止めて（後ろ）', '肩も動かす（正面）', '肩も動かす（後ろ）'
  $bmp = [Drawing.Bitmap]::new(4 * $c, $lh + $rows.Count * ($c + $lh))
  $g = [Drawing.Graphics]::FromImage($bmp); $g.Clear([Drawing.Color]::White); $g.InterpolationMode = 'HighQualityBicubic'
  $font = [Drawing.Font]::new('Meiryo', 9)
  for ($i = 0; $i -lt 4; $i++) { $g.DrawString($hdr[$i], $font, [Drawing.Brushes]::Black, ($i * $c + 4), 4) }
  $y = $lh
  foreach ($r in $rows) {
    $g.FillRectangle([Drawing.Brushes]::Gainsboro, 0, $y, 4 * $c, $lh)
    $g.DrawString(("{0} / {1}" -f $r.tag, $r.label), $font, [Drawing.Brushes]::Black, 4, ($y + 4))
    for ($i = 0; $i -lt 4; $i++) {
      $f = Join-Path $r.cells ("{0}_{1}.png" -f $r.tag, $names[$i])
      if (Test-Path -LiteralPath $f) { $im = [Drawing.Image]::FromFile($f); $g.DrawImage($im, $i * $c, $y + $lh, $c, $c); $im.Dispose() }
    }
    $y += $c + $lh
  }
  $g.Dispose(); $bmp.Save($file, [Drawing.Imaging.ImageFormat]::Png); $bmp.Dispose(); W "  肩の一覧: $file"
}

try {
  W "# TASK-17 試験5-1c（octree 512 の形に SkinTokens、肩も動かす腕上げ） $ts"
  New-Item -ItemType Directory -Force -Path $Dir, $LogDir | Out-Null
  W "== 1. 安全と GPU"
  W ("  ファイアウォール許可ルール: " + @(Get-NetFirewallApplicationFilter | Where-Object { $_.Program -like 'A:\SkinTokens*' }).Count + " 件")
  $bs = Get-Content -LiteralPath "$StRepo\src\server\bpy_server.py" -Raw
  if ($bs -notmatch "host='127\.0\.0\.1'" -or $bs -match '0\.0\.0\.0') { throw "T17: bpy_server の待ち受けが 127.0.0.1 になっていない" }
  W "  bpy_server の待ち受け: 127.0.0.1"
  try { Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8188/free' -ContentType 'application/json' -Body '{"unload_models":true,"free_memory":true}' | Out-Null; W "  ComfyUI /free 送信" } catch { W "  ComfyUI /free 送れず（起動していない？）" }
  try { $ps = Invoke-RestMethod -Uri 'http://127.0.0.1:11435/api/ps'; foreach ($m in $ps.models) { if ($m.name) { Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:11435/api/generate' -ContentType 'application/json' -Body (@{ model = $m.name; keep_alive = 0 } | ConvertTo-Json) | Out-Null; W "  LLM を降ろした: $($m.name)" } } } catch { W "  Ollama 11435 応答なし" }
  Start-Sleep -Seconds 3
  W "  VRAM 使用中 $(Vram) MiB"

  W "== 2. 入力（試験5-1 の octree 512、10 体すべて）"
  $InOf = @{}
  foreach ($t in $Tags) {
    $g = "$S51\glb\${t}_o512.glb"
    if (-not (Test-Path -LiteralPath $g)) { throw "T17: 512 の形がない: $g" }
    $InOf[$t] = $g; W ("  {0}  {1:N0} B" -f $g, (Get-Item -LiteralPath $g).Length)
  }

  W "== 3. SkinTokens で 10 体にボーン（1 回目、試験3 の出力は使わない）"
  $env:PYTHONUTF8 = '1'; $env:HF_HUB_OFFLINE = '1'; $env:TRANSFORMERS_OFFLINE = '1'
  $od0 = RunSt 0 $Tags
  $RigOf = @{}
  foreach ($t in $Tags) { $g = "$od0\$t.glb"; if (Test-Path -LiteralPath $g) { $RigOf[$t] = $g } else { W "  ${t}: 書き出しなし" } }
  W "  書き出し: $($RigOf.Count) / 10"

  W "== 4. 物差しの確認（悪い体が不合格になるか）"
  $rd = "$Dir\cells\ruler"; $synN = 0; $synOk = 0; $oldOk = 0; $oldBad = 0; $OldRes = @{}
  foreach ($t in 'a_s3003', 'b_s5005') {
    if (-not $RigOf[$t]) { W "  人工の悪い体 ${t}: 元がなく作れず"; continue }
    W "-- 人工の悪い体（$t の脇の胴体を左上腕に 100% つないだもの）"
    $r = Inspect $RigOf[$t] $t 'bad' $rd
    if ($r.code -in 'MAPNG', 'ERR', 'CRASH', 'RULERNG') { W "   → 元の体が測れず作れず（$($r.code)）。数えない"; continue }
    $synN++
    if ($r.code -eq 'FAIL2' -and $r.extra -match 'drag') { $synOk++; W "   → 正しく不合格" } else { W "   → 見逃した: $($r.code) $($r.extra)" }
  }
  $olds = @(@{ tag = 'old_p5_a_s3003'; f = "$P5\a_s3003_rig.blend" }, @{ tag = 'old_p4_a_s1001'; f = "$P4\a_s1001_rig.blend" })
  foreach ($o in $olds) {
    if (-not (Test-Path -LiteralPath $o.f)) { W "  $($o.tag): ファイルなし"; continue }
    W "-- 前の悪い体 $($o.tag)（Bone Heat、不合格になるべき）"
    $r = Inspect $o.f $o.tag 'normal' $rd; $OldRes[$o.tag] = $r
    if ($r.code -eq 'PASS2') { $oldBad++; W "   → 見逃した" } elseif ($r.code -in 'FAIL1', 'FAIL2') { $oldOk++; W "   → 正しく不合格" } else { W "   → 測れず（$($r.code) $($r.extra)）" }
  }
  $RulerOK = ($synN -ge 1 -and $synOk -eq $synN -and $oldBad -eq 0)
  $RulerTxt = "{0}（人工の悪い体 {1}/{2} 不合格、前の悪い体 不合格 {3}・見逃し {4}）" -f $(if ($RulerOK) { 'OK' } else { 'NG' }), $synOk, $synN, $oldOk, $oldBad
  W "  物差し: $RulerTxt"

  W "== 5. 10 体の検査（512 の形、1 回目）"
  $Res = @{}; $Hist = @{}
  foreach ($t in $Tags) {
    W "== $t"
    if (-not $RigOf[$t]) { $Res[$t] = @{ code = 'NOFILE'; extra = ''; cells = ''; src = '1回目'; lines = @() }; $Hist[$t] = '1回目:なし'; continue }
    $r = Inspect $RigOf[$t] $t 'normal' "$Dir\cells\try0"; $r.cells = "$Dir\cells\try0"; $r.src = '1回目'
    $Res[$t] = $r; $Hist[$t] = "1回目:$($r.code)"
  }

  W "== 6. 不合格の体を作り直す（512 の形から引き直す、最大 $MaxTry 回）"
  for ($n = 1; $n -le $MaxTry; $n++) {
    $failed = @($Tags | Where-Object { $Res[$_].code -ne 'PASS2' })
    if ($failed.Count -eq 0) { W "  作り直す体なし"; break }
    W "-- 作り直し ${n} 回目: $($failed -join ', ')"
    $od = RunSt $n $failed; $cd = "$Dir\cells\try$n"
    foreach ($t in $failed) {
      $g = "$od\$t.glb"
      if (-not (Test-Path -LiteralPath $g)) { W "  ${t}: 書き出しなし"; $Hist[$t] += " / 作り直し${n}:なし"; continue }
      W "== $t（作り直し ${n} 回目）"
      $r = Inspect $g $t 'normal' $cd; $r.cells = $cd; $r.src = "作り直し${n}回目"
      $Hist[$t] += " / 作り直し${n}:$($r.code)"; $Res[$t] = $r
    }
  }

  W "== 7. 一覧と近写し"
  $Label = @{}
  foreach ($t in $Tags) {
    $r = $Res[$t]
    $s = switch ($r.code) {
      'PASS2' { '機械は二次まで合格（目視待ち）' }
      'FAIL1' { "不合格（関節が体の外: $($r.extra)）" }
      'FAIL2' { "不合格（$($r.extra)）" }
      'MAPNG' { "不合格（骨の並びが型と違う: $($r.extra)）" }
      'RULERNG' { '判定不能（検査0）' }
      default { "測れない（$($r.code) $($r.extra)）" }
    }
    if (-not $RulerOK) { $s = "判定不能（物差しNG）/ 機械: $s" }
    $Label[$t] = "$s [$($r.src)]"
  }
  Sheet @($Tags[0..4]) "$Dir\sheet_1.png"
  Sheet @($Tags[5..9]) "$Dir\sheet_2.png"
  foreach ($t in $Tags) { if ($Res[$t].cells) { CloseSheet $t $Res[$t].cells $Label[$t] "$Dir\close_$t.png" } }
  foreach ($o in $olds) { CloseSheet $o.tag $rd '前の悪い体（比較用、不合格になるべき）' "$Dir\close_$($o.tag).png" }
  $rows1 = @(); $rows2 = @()
  foreach ($t in $Tags[0..4]) { if ($Res[$t].cells) { $rows1 += @{ tag = $t; cells = $Res[$t].cells; label = $Label[$t] } } }
  foreach ($o in $olds) { $rows1 += @{ tag = $o.tag; cells = $rd; label = '前の悪い体（Bone Heat、比較用）' } }
  foreach ($t in $Tags[5..9]) { if ($Res[$t].cells) { $rows2 += @{ tag = $t; cells = $Res[$t].cells; label = $Label[$t] } } }
  if ($rows1.Count -gt 0) { ShoulderAll $rows1 "$Dir\shoulders_1.png" }
  if ($rows2.Count -gt 0) { ShoulderAll $rows2 "$Dir\shoulders_2.png" }

  W "== まとめ（肩の数字は記録のみ。area=肩まわり10cmの面積の残り、sq=半分未満につぶれた三角形の割合）"
  W "  物差し: $RulerTxt"
  foreach ($t in $Tags) {
    W ("  {0}: {1}  経過: {2}" -f $t, $Label[$t], $Hist[$t])
    foreach ($x in @($Res[$t].lines | Where-Object { $_ -match '^(drag|drag_coupled|shoulder|shoulder_bones) ' })) { W "      $x" }
  }
  foreach ($k in $OldRes.Keys) {
    W "  ${k}（前の悪い体）: $($OldRes[$k].code)"
    foreach ($x in @($OldRes[$k].lines | Where-Object { $_ -match '^(drag|drag_coupled|shoulder|shoulder_bones) ' })) { W "      $x" }
  }
  W ("  二次まで合格: " + (($Tags | Where-Object { $Res[$_].code -eq 'PASS2' }) -join ', '))
} catch {
  W ("止めた: " + $_.Exception.Message)
} finally {
  KillSt
  W "VRAM 使用中（終わり） $(Vram) MiB"
  W "記録: $LogDir"
  $L | Set-Content -LiteralPath $Out -Encoding UTF8
  Write-Host "保存: $Out"
}
}