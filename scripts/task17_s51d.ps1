& {
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
Add-Type -AssemblyName System.Drawing
$ts = Get-Date -Format 'yyyyMMdd-HHmmss'
$Root = 'A:\workspace'
$Out = "$Root\results\task17_s51d_$ts.txt"
$Dir = "B:\outputs\3d\s51d_$ts"
$LogDir = "A:\SkinTokens\_log\s51d_$ts"
$Blender = 'A:\Blender\blender-5.3.1-windows-x64\blender.exe'
$StRepo = 'A:\SkinTokens\repo'
$StPy = 'A:\SkinTokens\.venv\Scripts\python.exe'
$S51 = 'B:\outputs\3d\s51_20261220-174908'
$S51c = 'B:\outputs\3d\s51c_20261220-183915'
$P5 = 'B:\outputs\3d\pilot5_20261219-221344'
$P4 = 'B:\outputs\3d\pilot4_20261219-181145'
$RefVrm = 'B:\outputs\3d\ref\vroid_sample.vrm'
$Tags = 'a_s1001','a_s2002','a_s3003','a_s4004','a_s5005','b_s1001','b_s2002','b_s3003','b_s4004','b_s5005'
$MaxTry = 2
$Py = "$Root\scripts\task17_st_inspect4.py"
$PySm = "$Root\scripts\task17_smooth.py"
$L = New-Object System.Collections.Generic.List[string]
function W($s) { $L.Add($s); Write-Host $s }
function Vram { try { [int](((& nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits) | Select-Object -First 1).Trim()) } catch { -1 } }
function KillSt {
  Get-Process -Name 'python*' -ErrorAction SilentlyContinue | Where-Object { $pp = ''; try { $pp = $_.Path } catch { }; $pp -like 'A:\SkinTokens*' } | ForEach-Object {
    W "  残っていた SkinTokens の python を止めた pid $($_.Id)"; Stop-Process -Id $_.Id -Force -ErrorAction SilentlyContinue }
}
try { $self = $MyInvocation.MyCommand.ScriptBlock.ToString(); [IO.File]::WriteAllText("$Root\scripts\task17_s51d.ps1", "& {$self}", (New-Object Text.UTF8Encoding $true)) } catch { }

$code = @'
import bpy, sys, math
import numpy as np
from mathutils import Vector, Quaternion
from mathutils.bvhtree import BVHTree
argv = sys.argv[sys.argv.index("--") + 1:]
src, outdir, tag = argv[0], argv[1], argv[2]
mode = argv[3] if len(argv) > 3 else "full"
GATE = mode in ("full", "bad")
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
if mode == "ref":
    ms = [o for o in bpy.data.objects if o.type == "MESH"]
    for o in ms:
        if o.data.shape_keys: o.shape_key_clear()
    if len(ms) > 1:
        for o in bpy.context.view_layer.objects: o.select_set(False)
        for o in ms: o.select_set(True)
        bpy.context.view_layer.objects.active = ms[0]
        with bpy.context.temp_override(active_object=ms[0], object=ms[0], selected_objects=ms, selected_editable_objects=ms):
            bpy.ops.object.join()
    P("ref_join", len(ms))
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
key = np.round(V0 / (1e-5 * h)).astype(np.int64)
_u, inv, cnt = np.unique(key, axis=0, return_inverse=True, return_counts=True)
inv = np.asarray(inv).reshape(-1); ng = int(cnt.size); multi = cnt[inv] > 1
P("split verts %d unique %d ratio %.2f" % (nv, ng, nv / max(ng, 1)))
def crack(Vp):
    if not multi.any(): return (0.0, 0.0)
    sm_ = np.zeros((ng, 3)); np.add.at(sm_, inv, Vp)
    d = np.linalg.norm(Vp - (sm_ / cnt[:, None])[inv], axis=1) * s * 1000
    return (float(d.max()), float(np.percentile(d[multi], 99.9)))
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
UP = np.array([0, 0, 1.0])
mp = {}; why = ""; root = None; fy = -1.0
bn = set(b.name for b in bones)
def J(c, x): return "J_Bip_%s_%s" % (c, x)
if J("C", "Hips") in bn:
    for k, x in (("hips", "Hips"), ("spine", "Spine"), ("chest", "Chest"), ("upperChest", "UpperChest"), ("neck", "Neck"), ("head", "Head")):
        if J("C", x) in bn: mp[k] = J("C", x)
    for sd, c in (("left", "L"), ("right", "R")):
        for k, x in (("Shoulder", "Shoulder"), ("UpperArm", "UpperArm"), ("LowerArm", "LowerArm"), ("Hand", "Hand"), ("UpperLeg", "UpperLeg"), ("LowerLeg", "LowerLeg"), ("Foot", "Foot"), ("Toes", "ToeBase")):
            if J(c, x) in bn: mp[sd + k] = J(c, x)
    try:
        td = 0.0
        for sd in ("left", "right"):
            ft = mp[sd + "Foot"]
            td += (H[mp[sd + "Toes"]][1] if (sd + "Toes") in mp else T[ft][1]) - H[ft][1]
        fy = -1.0 if td < 0 else 1.0
    except Exception as e:
        why = "name_" + str(e)
    P("map_by name")
else:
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
        F = np.array([0, fy, 0.0]); LV = np.cross(UP, F)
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
    except Exception as e:
        why = str(e)
F = np.array([0, fy, 0.0]); LV = np.cross(UP, F)
if not why:
    if "leftUpperArm" in mp and "rightUpperArm" in mp and float(np.dot(H[mp["leftUpperArm"]] - H[mp["rightUpperArm"]], LV)) < 0:
        sw = {}
        for k, v in mp.items():
            if k.startswith("left"): sw["right" + k[4:]] = v
            elif k.startswith("right"): sw["left" + k[5:]] = v
            else: sw[k] = v
        mp = sw; P("lr_swapped")
    req = ["hips", "spine", "head"] + [s_ + k for s_ in ("left", "right") for k in ("UpperArm", "LowerArm", "Hand", "UpperLeg", "LowerLeg", "Foot")]
    miss = [k for k in req if k not in mp]
    if miss: why = "missing_" + "+".join(miss)
P("front", "-Y" if fy < 0 else "+Y")
P("map", "OK" if not why else "NG " + why, ";".join("%s=%s" % kv for kv in mp.items()))
if why:
    if root is not None: P("tree", " ".join(tree(root))[:1500])
    fin("MAPNG", why)
hp = H[mp["hips"]]
def L_(a, b): return float(np.linalg.norm(H[mp[b]] - H[mp[a]]))
outj = []; lout = []; armr = 1.0; legr = 1.0
if GATE:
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
    for k in [k for k in mp if not k.endswith("Toes")]:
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
    for a, b in segs:
        for f in (0.25, 0.5, 0.75):
            if wind(H[mp[a]] * (1 - f) + H[mp[b]] * f) <= 0.5: lout.append("%s-%s@%.2f" % (a, b, f))
    P("lines_out", len(lout), ",".join(lout[:12]))
    armr = L_("leftUpperArm", "leftHand") / L_("rightUpperArm", "rightHand"); legr = L_("leftUpperLeg", "leftFoot") / L_("rightUpperLeg", "rightFoot")
    P("sym arm %.2f leg %.2f" % (armr, legr))
def rot(k, axis, deg):
    if k not in mp: return
    pb = A.pose.bones[mp[k]]; ax = Vector(axis)
    if ax.length < 1e-9: return
    ax = (AM.to_3x3().inverted() @ ax).normalized()
    Ml = pb.bone.matrix_local.to_quaternion()
    pb.rotation_quaternion = Ml.inverted() @ Quaternion(ax, math.radians(deg)) @ Ml
QI = Quaternion((1, 0, 0, 0))
def rotq(k, q):
    if k not in mp: return
    pb = A.pose.bones[mp[k]]; AMq = AM.to_quaternion()
    qa = AMq.inverted() @ q @ AMq
    Ml = pb.bone.matrix_local.to_quaternion()
    pb.rotation_quaternion = Ml.inverted() @ qa @ Ml
def dirv(a, b): v = H[mp[b]] - H[mp[a]]; return v / np.linalg.norm(v)
def raise_arm(sd, total, coupled):
    ax = np.cross(dirv(sd + "UpperArm", sd + "LowerArm"), UP)
    if coupled and (sd + "Shoulder") in mp:
        rot(sd + "Shoulder", ax, total / 3.0); rot(sd + "UpperArm", ax, total * 2.0 / 3.0)
    else:
        rot(sd + "UpperArm", ax, total)
def aim(sd, target, coupled):
    d = Vector(dirv(sd + "UpperArm", sd + "LowerArm")); q = d.rotation_difference(Vector(target).normalized())
    if coupled and (sd + "Shoulder") in mp:
        rotq(sd + "Shoulder", QI.slerp(q, 1.0 / 3.0)); rotq(sd + "UpperArm", QI.slerp(q, 2.0 / 3.0))
    else:
        rotq(sd + "UpperArm", q)
ck = "upperChest" if "upperChest" in mp else ("chest" if "chest" in mp else "spine")
nk = "neck" if "neck" in mp else "head"
sh_z = min(H[mp["leftUpperArm"]][2], H[mp["rightUpperArm"]][2]) - 0.03 / s
half = 0.8 * min(abs(np.dot(H[mp["leftUpperArm"]] - hp, LV)), abs(np.dot(H[mp["rightUpperArm"]] - hp, LV)))
torso = (V0[:, 2] > hp[2]) & (V0[:, 2] < sh_z) & (np.abs((V0 - hp) @ LV) < half)
P("torso_verts", int(torso.sum()))
if torso.sum() < 500:
    if outj: fin("FAIL1", ",".join(outj) + "+torso_small")
    fin("ERR", "torso_small")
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
    return (float(a.sum() / TA0[nm].sum()), 100.0 * np.mean(r < 0.5), 100.0 * np.mean(r > 2.0), t[r < 0.5], t[r > 2.0])
def pose_full():
    rot("spine", np.cross(UP, F), 10); rot(nk, UP, 30)
    rot("leftUpperArm", np.cross(dirv("leftUpperArm", "leftLowerArm"), UP), 90)
    rot("rightUpperArm", np.cross(dirv("rightUpperArm", "rightLowerArm"), F), 40)
    rot("rightLowerArm", np.cross(dirv("rightLowerArm", "rightHand"), F), 60)
    rot("rightUpperLeg", np.cross(dirv("rightUpperLeg", "rightLowerLeg"), F), 30)
    rot("rightLowerLeg", np.cross(dirv("rightLowerLeg", "rightFoot"), -F), 50)
def add_helpers():
    for o in bpy.context.view_layer.objects: o.select_set(False)
    A.select_set(True); bpy.context.view_layer.objects.active = A
    nm = {}
    with bpy.context.temp_override(active_object=A, object=A, selected_objects=[A], selected_editable_objects=[A]):
        bpy.ops.object.mode_set(mode="EDIT")
        eb = A.data.edit_bones
        for sd in ("left", "right"):
            ua = eb[mp[sd + "UpperArm"]]
            b = eb.new("t17h_" + sd)
            b.head = ua.head.copy(); b.tail = ua.head + (ua.tail - ua.head) * 0.5
            b.roll = ua.roll; b.parent = ua.parent; b.use_connect = False; b.use_deform = True
            nm[sd] = b.name
        bpy.ops.object.mode_set(mode="OBJECT")
    for sd in ("left", "right"):
        pb = A.pose.bones[nm[sd]]; pb.rotation_mode = "QUATERNION"
        c = pb.constraints.new("COPY_ROTATION"); c.target = A; c.subtarget = mp[sd + "UpperArm"]
        c.owner_space = "LOCAL"; c.target_space = "LOCAL"; c.mix_mode = "REPLACE"; c.influence = 0.5
        vu = M.vertex_groups.get(mp[sd + "UpperArm"])
        if vu is None: P("helper", sd, "no_group"); continue
        gi = vu.index; vh = M.vertex_groups.new(name=nm[sd])
        d = np.linalg.norm(V0 - H[mp[sd + "UpperArm"]], axis=1) * s
        moved = 0
        for i in np.nonzero(d < 0.09)[0].tolist():
            w = 0.0
            for g in M.data.vertices[i].groups:
                if g.group == gi: w = g.weight; break
            if w <= 1e-4: continue
            t_ = 0.5 * w * (1.0 - d[i] / 0.09)
            vu.add([i], w - t_, "REPLACE"); vh.add([i], t_, "REPLACE"); moved += 1
        P("helper", sd, "verts", moved)
    M.data.update()
if mode == "bad":
    reg = torso & (V0[:, 2] > sh_z - 0.20 / s) & (((V0 - hp) @ LV) > 0)
    idx = np.nonzero(reg)[0].tolist()
    for g in M.vertex_groups: g.add(idx, 0.0, "REPLACE")
    vg = M.vertex_groups.get(mp["leftUpperArm"])
    if vg is None: fin("ERR", "no_group_leftUpperArm")
    vg.add(idx, 1.0, "REPLACE"); M.data.update()
    P("corrupt_left verts %d pct_of_torso %.1f" % (len(idx), 100.0 * len(idx) / torso.sum()))
if mode == "badsh":
    vg = M.vertex_groups.get(mp[ck])
    if vg is None: fin("ERR", "no_group_chest")
    cnt_ = 0
    for sd in ("left", "right"):
        hu = H[mp[sd + "UpperArm"]]
        reg = (np.linalg.norm(V0 - hu, axis=1) * s < 0.10) & (V0[:, 2] > hu[2] - 0.02 / s)
        idx = np.nonzero(reg)[0].tolist()
        for g in M.vertex_groups: g.add(idx, 0.0, "REPLACE")
        vg.add(idx, 1.0, "REPLACE"); cnt_ += len(idx)
    M.data.update(); P("corrupt_shoulder verts", cnt_)
if mode == "helper":
    try: add_helpers()
    except Exception as e: fin("ERR", "helper_" + str(e)[:120])
mvL = None; mvLc = None; SQ = {}
if GATE:
    res = {}
    for sd in ("left", "right"):
        clear(); raise_arm(sd, 90, False)
        mv = np.linalg.norm(ev() - V0, axis=1) * s
        if sd == "left": mvL = mv
        res[sd] = (100.0 * np.mean(mv[torso] > 0.02), 1000 * mv[torso].max())
    P("drag L %.1f%% max %d mm / R %.1f%% max %d mm" % (res["left"][0], res["left"][1], res["right"][0], res["right"][1]))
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
ctrS = H[mp[ck]] + UP * (0.05 / s)
if mode == "bad":
    setcol(torso & (mvL > 0.03))
    clear(); raise_arm("left", 90, False)
    shot("2_raise_front", F, False)
    P("DONE"); sys.exit(0)
if mode == "full":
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
    clear(); pose_full(); shot("4_pose", F + LV, False)
    if mvLc is not None:
        setcol(torso & (mvLc > 0.03))
        clear(); raise_arm("left", 90, True)
        shot("5_raise_front_c", F, False)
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
c10, s10 = math.cos(math.radians(10)), math.sin(math.radians(10))
c60, s60 = math.cos(math.radians(60)), math.sin(math.radians(60))
def sv(sd): return LV if sd == "left" else -LV
TESTS = (("down", lambda sd: sv(sd) * s10 - UP * c10, False),
         ("fwd", lambda sd: F + sv(sd) * 0.15, False),
         ("side", lambda sd: sv(sd) + UP * 0.0, False),
         ("up", lambda sd: sv(sd) * c60 + UP * s60, False),
         ("upc", lambda sd: sv(sd) * c60 + UP * s60, True))
A.data.pose_position = "POSE"; sh.color_type = "VERTEX"
for name, fn, cp in TESTS:
    clear()
    for sd in ("left", "right"): aim(sd, fn(sd), cp)
    Vp = ev(); mv = np.linalg.norm(Vp - V0, axis=1) * s
    dr = 100.0 * np.mean(mv[torso] > 0.02); dm = 1000 * float(mv[torso].max())
    msk = torso & (mv > 0.03); vals = {}
    for sd in ("left", "right"):
        r_ = shoulder_m(Vp, sd)
        if r_ is None: vals[sd] = (-1.0, -1.0, -1.0, -1.0); continue
        vals[sd] = (r_[1] + r_[2], r_[1], r_[2], r_[0])
        if len(r_[3]): msk[r_[3].ravel()] = True
        if len(r_[4]): msk[r_[4].ravel()] = True
    Lv, Rv = vals["left"], vals["right"]
    cm, c9 = crack(Vp)
    P("ang %s bad %.1f L %.1f R %.1f sq %.1f st %.1f area %.2f drag %.1f%% max %d mm crack %d mm p999 %d mm" % (name, (Lv[0] + Rv[0]) / 2, Lv[0], Rv[0], (Lv[1] + Rv[1]) / 2, (Lv[2] + Rv[2]) / 2, (Lv[3] + Rv[3]) / 2, dr, dm, cm, c9))
    setcol(msk)
    shot("a_" + name, (F + LV) if name == "fwd" else F, False, ctrS, 0.85 / s, (384, 384))
    if name == "upc": shot("a_upc_back", -F, False, ctrS, 0.85 / s, (384, 384))
if mode != "full": P("RESULT ANG")
P("DONE")
'@
[IO.File]::WriteAllText($Py, $code, (New-Object Text.UTF8Encoding $false))

$codeS = @'
import bpy, bmesh, sys
import numpy as np
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree
argv = sys.argv[sys.argv.index("--") + 1:]
lst, outdir = argv[0], argv[1]
VOX_M = 0.006; ITER = 6; FACT = 0.5; TMAX = 80000; HREAL = 1.55
def P(tag, *a): print("T17S", tag, *a, flush=True)
def coords(me):
    co = np.empty(len(me.vertices) * 3, dtype=np.float64); me.vertices.foreach_get("co", co); return co.reshape(-1, 3)
def bake(o):
    dg = bpy.context.evaluated_depsgraph_get(); dg.update()
    me = bpy.data.meshes.new_from_object(o.evaluated_get(dg))
    old = o.data; o.modifiers.clear(); o.data = me
    if old.users == 0: bpy.data.meshes.remove(old)
def ntri(me):
    me.calc_loop_triangles(); return len(me.loop_triangles)
def bvh_of(me):
    V = coords(me); me.calc_loop_triangles()
    t = np.empty(len(me.loop_triangles) * 3, dtype=np.int32); me.loop_triangles.foreach_get("vertices", t)
    return BVHTree.FromPolygons(V.tolist(), t.reshape(-1, 3).tolist())
def dist_to(bvh, pts, s):
    d = np.empty(len(pts))
    for i, p in enumerate(pts):
        r = bvh.find_nearest(Vector(p)); d[i] = r[3] if r[3] is not None else np.nan
    return d * s * 1000
def cam_setup():
    scn = bpy.context.scene
    if scn.world is None: scn.world = bpy.data.worlds.new("w")
    scn.world.color = (1, 1, 1)
    scn.render.engine = "BLENDER_WORKBENCH"; scn.render.resolution_percentage = 100
    scn.display.shading.light = "STUDIO"
    scn.render.resolution_x = 384; scn.render.resolution_y = 384
    tgt = bpy.data.objects.new("t17t", None); scn.collection.objects.link(tgt)
    cd = bpy.data.cameras.new("t17c"); cd.type = "ORTHO"
    cam = bpy.data.objects.new("t17c", cd); scn.collection.objects.link(cam); scn.camera = cam
    tc = cam.constraints.new("TRACK_TO"); tc.target = tgt; tc.track_axis = "TRACK_NEGATIVE_Z"; tc.up_axis = "UP_Y"
    return (tgt, cam, cd)
def shot(rig, path, c, d, scale, h):
    tgt, cam, cd = rig
    tgt.location = Vector(c); cam.location = Vector(np.array(c) + np.array(d, dtype=float) * 10 * h)
    cd.clip_end = 100 * h; cd.ortho_scale = scale
    bpy.context.scene.render.filepath = path
    bpy.ops.render.render(write_still=True)
for line in open(lst, encoding="utf-8-sig"):
    line = line.strip()
    if not line or "|" not in line: continue
    tag, src = line.split("|", 1)
    try:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.gltf(filepath=src)
        ms = [o for o in bpy.data.objects if o.type == "MESH"]
        if not ms: raise Exception("no_mesh")
        for o in ms:
            mw = o.matrix_world.copy(); o.parent = None; o.data.transform(mw); o.matrix_world = Matrix.Identity(4)
        for o in list(bpy.data.objects):
            if o.type != "MESH": bpy.data.objects.remove(o, do_unlink=True)
        if len(ms) > 1:
            for o in ms: o.select_set(True)
            bpy.context.view_layer.objects.active = ms[0]
            with bpy.context.temp_override(active_object=ms[0], object=ms[0], selected_objects=ms, selected_editable_objects=ms):
                bpy.ops.object.join()
        M = ms[0]
        V = coords(M.data); h = V[:, 2].max() - V[:, 2].min(); s = HREAL / h
        nv0 = len(M.data.vertices); nt0 = ntri(M.data)
        bm = bmesh.new(); bm.from_mesh(M.data)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6 * h); bm.to_mesh(M.data); bm.free()
        P(tag, "in verts %d tris %d welded_verts %d height %.3f" % (nv0, nt0, len(M.data.vertices), h))
        bvh0 = bvh_of(M.data); V0 = coords(M.data)
        ctr = np.array([V0[:, 0].mean(), V0[:, 1].mean(), V0[:, 2].min() + 0.75 * h])
        rig = cam_setup()
        try: M.data.shade_smooth()
        except Exception: pass
        shot(rig, "%s\\%s_before_front.png" % (outdir, tag), ctr, (0, -1, 0), 0.55 * h, h)
        shot(rig, "%s\\%s_before_back.png" % (outdir, tag), ctr, (0, 1, 0), 0.55 * h, h)
        r = M.modifiers.new("r", "REMESH"); r.mode = "VOXEL"; r.voxel_size = VOX_M / s; r.adaptivity = 0.0
        sm = M.modifiers.new("s", "SMOOTH"); sm.factor = FACT; sm.iterations = ITER
        bake(M)
        bm = bmesh.new(); bm.from_mesh(M.data); bm.verts.ensure_lookup_table()
        n = len(bm.verts); seen = np.zeros(n, dtype=bool); comps = []
        for v in bm.verts:
            if seen[v.index]: continue
            seen[v.index] = True; stk = [v]; cp = []
            while stk:
                x = stk.pop(); cp.append(x.index)
                for e in x.link_edges:
                    y = e.other_vert(x)
                    if not seen[y.index]: seen[y.index] = True; stk.append(y)
            comps.append(cp)
        drop = [i for cp in comps if len(cp) < 0.02 * n for i in cp]
        if drop: bmesh.ops.delete(bm, geom=[bm.verts[i] for i in drop], context="VERTS")
        bm.to_mesh(M.data); bm.free()
        P(tag, "remesh parts %d kept %d dropped_verts %d" % (len(comps), sum(1 for cp in comps if len(cp) >= 0.02 * n), len(drop)))
        nt = ntri(M.data)
        if nt > TMAX:
            d = M.modifiers.new("d", "DECIMATE"); d.ratio = TMAX / nt; bake(M)
        try: M.data.shade_smooth()
        except Exception: pass
        V1 = coords(M.data); nt1 = ntri(M.data)
        dn = dist_to(bvh0, V1, s)
        bvh1 = bvh_of(M.data)
        idx = np.linspace(0, len(V0) - 1, min(len(V0), 30000)).astype(int)
        do = dist_to(bvh1, V0[idx], s)
        P(tag, "out verts %d tris %d" % (len(V1), nt1))
        P(tag, "dev new_to_old p50 %.1f p95 %.1f max %.1f mm / old_to_new p95 %.1f p99 %.1f max %.1f mm" % (np.nanpercentile(dn, 50), np.nanpercentile(dn, 95), np.nanmax(dn), np.nanpercentile(do, 95), np.nanpercentile(do, 99), np.nanmax(do)))
        shot(rig, "%s\\%s_after_front.png" % (outdir, tag), ctr, (0, -1, 0), 0.55 * h, h)
        shot(rig, "%s\\%s_after_back.png" % (outdir, tag), ctr, (0, 1, 0), 0.55 * h, h)
        for o in bpy.context.view_layer.objects: o.select_set(False)
        M.select_set(True); bpy.context.view_layer.objects.active = M
        out = "%s\\%s.glb" % (outdir, tag)
        bpy.ops.export_scene.gltf(filepath=out, export_format="GLB", use_selection=True, export_materials="NONE")
        P(tag, "OK", out)
    except Exception as e:
        P(tag, "ERR", repr(e)[:300])
'@
[IO.File]::WriteAllText($PySm, $codeS, (New-Object Text.UTF8Encoding $false))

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
    return @{ code = 'CRASH'; extra = ''; lines = $lines; file = $src }
  }
  $parts = $r[0].Substring(7).Trim() -split ' ', 2
  $ex = ''; if ($parts.Count -gt 1) { $ex = $parts[1] }
  return @{ code = $parts[0]; extra = $ex; lines = $lines; file = $src }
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
function Grid($rows, $names, $hdr, $c, $file) {
  $lh = 22
  $bmp = [Drawing.Bitmap]::new($names.Count * $c, $lh + $rows.Count * ($c + $lh))
  $g = [Drawing.Graphics]::FromImage($bmp); $g.Clear([Drawing.Color]::White); $g.InterpolationMode = 'HighQualityBicubic'
  $font = [Drawing.Font]::new('Meiryo', 9)
  for ($i = 0; $i -lt $names.Count; $i++) { $g.DrawString($hdr[$i], $font, [Drawing.Brushes]::Black, ($i * $c + 4), 4) }
  $y = $lh
  foreach ($r in $rows) {
    $g.FillRectangle([Drawing.Brushes]::Gainsboro, 0, $y, $names.Count * $c, $lh)
    $g.DrawString(("{0} / {1}" -f $r.tag, $r.label), $font, [Drawing.Brushes]::Black, 4, ($y + 4))
    for ($i = 0; $i -lt $names.Count; $i++) {
      $f = Join-Path $r.cells ("{0}_{1}.png" -f $r.tag, $names[$i])
      if (Test-Path -LiteralPath $f) { $im = [Drawing.Image]::FromFile($f); $g.DrawImage($im, $i * $c, $y + $lh, $c, $c); $im.Dispose() }
    }
    $y += $c + $lh
  }
  $g.Dispose(); $bmp.Save($file, [Drawing.Imaging.ImageFormat]::Png); $bmp.Dispose(); W "  一覧: $file"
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
      if ($Res[$t] -and $Res[$t].cells) {
        $f = Join-Path ([string]$Res[$t].cells) ("{0}_{1}.png" -f $t, $n)
        if (Test-Path -LiteralPath $f) { $im = [Drawing.Image]::FromFile($f); $g.DrawImage($im, $i * $cw, $y + $lh, $cw, $chh); $im.Dispose() }
      }
      $i++
    }
    $y += $chh + $lh
  }
  $g.Dispose(); $bmp.Save($file, [Drawing.Imaging.ImageFormat]::Png); $bmp.Dispose(); W "  一覧: $file"
}
function AngVals($lines) {
  $hh = @{}
  foreach ($x in @($lines)) { if ($x -match '^ang (\S+) bad (-?[\d.]+) .*max (\d+) mm crack (\d+) mm') { $hh[$matches[1]] = @{ bad = [double]$matches[2]; max = [int]$matches[3]; crack = [int]$matches[4] } } }
  return $hh
}
function Med($arr) {
  $q = @($arr | Where-Object { $null -ne $_ } | Sort-Object)
  if ($q.Count -eq 0) { return $null }
  $m = [math]::Floor($q.Count / 2)
  if ($q.Count % 2) { return $q[$m] } else { return ($q[$m - 1] + $q[$m]) / 2 }
}
function Fm($v) { if ($null -eq $v) { '-' } else { '{0:N1}' -f [double]$v } }

try {
  W "# TASK-17 試験5-1d（形をならす・肩の補助ボーン・角度別に見本と比べる） $ts"
  New-Item -ItemType Directory -Force -Path $Dir, $LogDir | Out-Null
  W "== 1. 安全と GPU"
  W ("  ファイアウォール許可ルール: " + @(Get-NetFirewallApplicationFilter | Where-Object { $_.Program -like 'A:\SkinTokens*' }).Count + " 件")
  $bs = Get-Content -LiteralPath "$StRepo\src\server\bpy_server.py" -Raw
  if ($bs -notmatch "host='127\.0\.0\.1'" -or $bs -match '0\.0\.0\.0') { throw "T17: bpy_server の待ち受けが 127.0.0.1 になっていない" }
  W "  bpy_server の待ち受け: 127.0.0.1"
  try { Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8188/free' -ContentType 'application/json' -Body '{"unload_models":true,"free_memory":true}' | Out-Null; W "  ComfyUI /free 送信" } catch { W "  ComfyUI /free 送れず" }
  try { $ps = Invoke-RestMethod -Uri 'http://127.0.0.1:11435/api/ps'; foreach ($m in $ps.models) { if ($m.name) { Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:11435/api/generate' -ContentType 'application/json' -Body (@{ model = $m.name; keep_alive = 0 } | ConvertTo-Json) | Out-Null; W "  LLM を降ろした: $($m.name)" } } } catch { W "  Ollama 11435 応答なし" }
  Start-Sleep -Seconds 3
  W "  VRAM 使用中 $(Vram) MiB"

  W "== 2. 入力（試験5-1 の octree 512）"
  $Raw = @{}
  foreach ($t in $Tags) {
    $g = "$S51\glb\${t}_o512.glb"
    if (-not (Test-Path -LiteralPath $g)) { throw "T17: 512 の形がない: $g" }
    $Raw[$t] = $g
  }
  W "  10 体あり"

  W "== 3. A: 表面をならす（6mm 格子で作り直し → なめらか 6 回 → 8 万面以下）"
  $SmDir = "$Dir\smooth"; New-Item -ItemType Directory -Force -Path $SmDir | Out-Null
  $lst = "$Dir\smooth_list.txt"
  ($Tags | ForEach-Object { "{0}|{1}" -f $_, $Raw[$_] }) | Set-Content -LiteralPath $lst -Encoding UTF8
  $lo = "$LogDir\smooth.out.txt"
  $p = Start-Process -FilePath $Blender -ArgumentList @('-b', '--factory-startup', '--python', $PySm, '--', $lst, $SmDir) -NoNewWindow -PassThru -RedirectStandardOutput $lo -RedirectStandardError "$lo.err"
  $null = $p.Handle; $t0 = Get-Date
  if (-not $p.WaitForExit(1800000)) { try { $p.Kill() } catch { }; W "  時間切れ（1800 秒）" }
  W ("  {0:N0} 秒" -f ((Get-Date) - $t0).TotalSeconds)
  $SmOf = @{}
  foreach ($x in @(Get-Content -LiteralPath $lo -Encoding UTF8 | Where-Object { $_.StartsWith('T17S ') })) {
    $y = $x.Substring(5); W "  $y"
    if ($y -match '^(\S+) OK (.+)$') { $SmOf[$matches[1]] = $matches[2].Trim() }
  }
  W "  ならし成功: $($SmOf.Count) / 10"
  if ($SmOf.Count -eq 0) {
    foreach ($e in @(Get-Content -LiteralPath $lo, "$lo.err" -Encoding UTF8 -ErrorAction SilentlyContinue | Select-String -Pattern 'Error|Traceback' | Select-Object -Last 5)) { W "  | $($e.Line)" }
    throw "T17: ならしが 1 体も成功しない"
  }
  Grid @($Tags | Where-Object { $SmOf[$_] } | ForEach-Object { @{ tag = $_; cells = $SmDir; label = 'ならす前 / 後' } }) @('before_front', 'after_front', 'before_back', 'after_back') @('前（正面）', '後（正面）', '前（背中）', '後（背中）') 256 "$Dir\smooth_compare.png"

  W "== 4. R1: ならした形に SkinTokens"
  $env:PYTHONUTF8 = '1'; $env:HF_HUB_OFFLINE = '1'; $env:TRANSFORMERS_OFFLINE = '1'
  $InOf = $SmOf
  $T1 = @($Tags | Where-Object { $SmOf[$_] })
  $od0 = RunSt 0 $T1
  $Res = @{}; $Hist = @{}
  foreach ($t in $T1) {
    W "== R1 $t"
    $g = "$od0\$t.glb"
    if (-not (Test-Path -LiteralPath $g)) { W "   書き出しなし"; $Res[$t] = @{ code = 'NOFILE'; extra = ''; cells = ''; src = '1回目'; lines = @() }; $Hist[$t] = '1回目:なし'; continue }
    $cd = "$Dir\cells\r1_try0"
    $r = Inspect $g $t 'full' $cd; $r.cells = $cd; $r.src = '1回目'; $Res[$t] = $r; $Hist[$t] = "1回目:$($r.code)"
  }
  for ($n = 1; $n -le $MaxTry; $n++) {
    $failed = @($T1 | Where-Object { $Res[$_].code -ne 'PASS2' })
    if ($failed.Count -eq 0) { break }
    W "-- R1 作り直し ${n} 回目: $($failed -join ', ')"
    $od = RunSt $n $failed; $cd = "$Dir\cells\r1_try$n"
    foreach ($t in $failed) {
      $g = "$od\$t.glb"
      if (-not (Test-Path -LiteralPath $g)) { $Hist[$t] += " / 作り直し${n}:なし"; continue }
      W "== R1 $t（作り直し ${n} 回目）"
      $r = Inspect $g $t 'full' $cd; $r.cells = $cd; $r.src = "作り直し${n}回目"; $Res[$t] = $r; $Hist[$t] += " / 作り直し${n}:$($r.code)"
    }
  }
  $Pass1 = @($T1 | Where-Object { $Res[$_].code -eq 'PASS2' })
  W "  R1 二次まで合格: $($Pass1 -join ', ')"

  W "== 5. R0: 今までの形（試験5-1c のボーン）を角度別に測る"
  $R0 = @{}
  foreach ($t in $Tags) {
    $g = $null
    foreach ($n in 3, 2, 1, 0) { $c = "$S51c\rig\try$n\$t.glb"; if (Test-Path -LiteralPath $c) { $g = $c; break } }
    if (-not $g) { W "  ${t}: 5-1c のボーンなし"; continue }
    W "== R0 $t（$((Split-Path (Split-Path $g -Parent) -Leaf))）"
    $R0[$t] = Inspect $g $t 'ang' "$Dir\cells\r0"
  }

  W "== 6. R1h: ならした形＋肩の補助ボーン"
  $R1h = @{}
  foreach ($t in $Pass1) {
    W "== R1h $t"
    $R1h[$t] = Inspect $Res[$t].file $t 'helper' "$Dir\cells\r1h"
  }

  W "== 7. 見本（VRoid）を角度別に測る"
  $RefRes = $null
  if (Test-Path -LiteralPath $RefVrm) {
    $rg = "$Dir\ref_vroid.glb"; Copy-Item -LiteralPath $RefVrm -Destination $rg -Force
    $RefRes = Inspect $rg 'ref_vroid' 'ref' "$Dir\cells\ref"
  } else { W "  見本 VRM なし: $RefVrm" }

  W "== 8. 物差しの確認（合格した骨から悪い体を作る）"
  $rd = "$Dir\cells\ruler"; $chk = New-Object System.Collections.Generic.List[string]; $RulerOK = $true
  $base = @($Pass1 | Where-Object { $_ -in 'a_s3003', 'b_s3003', 'a_s5005' } | Select-Object -First 1)
  if ($base.Count -eq 0) { $base = @($Pass1 | Select-Object -First 1) }
  if ($base.Count -eq 0) { $RulerOK = $false; $chk.Add('合格した体がなく作れず') }
  else {
    $bt = $base[0]
    W "-- 脇を壊した体（元: $bt R1 合格）"
    $r = Inspect $Res[$bt].file $bt 'bad' $rd
    if ($r.code -eq 'FAIL2' -and $r.extra -match 'drag') { $chk.Add("脇壊し:正しく不合格") } else { $RulerOK = $false; $chk.Add("脇壊し:見逃し($($r.code) $($r.extra))") }
    W "-- 肩を壊した体（元: $bt R1 合格）"
    $r = Inspect $Res[$bt].file $bt 'badsh' $rd
    $vb = AngVals $r.lines; $vo = AngVals $Res[$bt].lines
    if ($vb['side'] -and $vo['side'] -and ($vb['side'].bad -ge 2 * $vo['side'].bad) -and ($vb['side'].bad -ge $vo['side'].bad + 5)) { $chk.Add(("肩壊し:見分けた（横 {0:N1} → {1:N1}）" -f $vo['side'].bad, $vb['side'].bad)) }
    else { $RulerOK = $false; $chk.Add("肩壊し:見分けられず") }
  }
  foreach ($o in @(@{ tag = 'old_p5_a_s3003'; f = "$P5\a_s3003_rig.blend" }, @{ tag = 'old_p4_a_s1001'; f = "$P4\a_s1001_rig.blend" })) {
    if (-not (Test-Path -LiteralPath $o.f)) { $chk.Add("$($o.tag):なし"); continue }
    W "-- 前の悪い体 $($o.tag)"
    $r = Inspect $o.f $o.tag 'full' $rd
    if ($r.code -in 'FAIL1', 'FAIL2') { $chk.Add("$($o.tag):正しく不合格") } elseif ($r.code -eq 'PASS2') { $RulerOK = $false; $chk.Add("$($o.tag):見逃し") } else { $chk.Add("$($o.tag):測れず($($r.code))") }
  }
  $RulerTxt = "{0}（{1}）" -f $(if ($RulerOK) { 'OK' } else { 'NG' }), ($chk -join ' / ')
  W "  物差し: $RulerTxt"

  W "== 9. 一覧"
  $Label = @{}
  foreach ($t in $Tags) {
    if (-not $Res[$t]) { $Label[$t] = 'ならし失敗'; continue }
    $r = $Res[$t]
    $s0 = switch ($r.code) { 'PASS2' { '機械は二次まで合格（目視待ち）' } 'FAIL1' { "不合格（関節が体の外: $($r.extra)）" } 'FAIL2' { "不合格（$($r.extra)）" } 'MAPNG' { "不合格（骨の並び: $($r.extra)）" } default { "測れない（$($r.code)）" } }
    if (-not $RulerOK) { $s0 = "判定不能（物差しNG）/ 機械: $s0" }
    $Label[$t] = "R1 $s0 [$($r.src)]"
  }
  Sheet @($Tags[0..4]) "$Dir\sheet_1.png"
  Sheet @($Tags[5..9]) "$Dir\sheet_2.png"
  $an = @('a_down', 'a_fwd', 'a_side', 'a_up', 'a_upc', 'a_upc_back')
  $ah = @('腕を下ろす', '前へ水平', '横へ水平', '上60度・肩止め', '上60度・肩も', '上60度・肩も（後ろ）')
  foreach ($grp in @(@{ n = 1; t = $Tags[0..4] }, @{ n = 2; t = $Tags[5..9] })) {
    $rows = @()
    if ($RefRes) { $rows += @{ tag = 'ref_vroid'; cells = "$Dir\cells\ref"; label = '見本 VRoid' } }
    foreach ($t in $grp.t) {
      if ($R0[$t]) { $rows += @{ tag = $t; cells = "$Dir\cells\r0"; label = 'R0 今までの形' } }
      if ($Res[$t] -and $Res[$t].cells) { $rows += @{ tag = $t; cells = $Res[$t].cells; label = 'R1 ならした形' } }
      if ($R1h[$t]) { $rows += @{ tag = $t; cells = "$Dir\cells\r1h"; label = 'R1h ならした形＋補助ボーン' } }
    }
    Grid $rows $an $ah 192 "$Dir\angles_$($grp.n).png"
  }

  W "== まとめ（角度別の肩の崩れ = つぶれ%＋伸び%、左右平均。数字は記録のみ、合否は見本比較と目視）"
  W "  物差し: $RulerTxt"
  $angs = 'down', 'fwd', 'side', 'up', 'upc'
  $RefV = @{}; if ($RefRes) { $RefV = AngVals $RefRes.lines }
  W ("  見本 VRoid        : " + (($angs | ForEach-Object { "{0} {1}" -f $_, (Fm $(if ($RefV[$_]) { $RefV[$_].bad })) }) -join ' / '))
  $agg = @{ R0 = @{}; R1 = @{}; R1h = @{} }
  foreach ($t in $Tags) {
    W ("  {0}: {1}  経過: {2}" -f $t, $Label[$t], $Hist[$t])
    foreach ($kv in @(@{ k = 'R0'; r = $R0[$t] }, @{ k = 'R1'; r = $Res[$t] }, @{ k = 'R1h'; r = $R1h[$t] })) {
      if (-not $kv.r) { continue }
      $v = AngVals $kv.r.lines
      if ($v.Count -eq 0) { continue }
      W ("     {0,-4}: {1}  割れ目最大 {2} mm" -f $kv.k, (($angs | ForEach-Object { "{0} {1}" -f $_, (Fm $(if ($v[$_]) { $v[$_].bad })) }) -join ' / '), (($v.Values | ForEach-Object { $_.crack } | Measure-Object -Maximum).Maximum))
      foreach ($a in $angs) { if ($v[$a]) { if (-not $agg[$kv.k][$a]) { $agg[$kv.k][$a] = @() }; $agg[$kv.k][$a] += $v[$a].bad } }
    }
    foreach ($x in @($Res[$t].lines | Where-Object { $_ -match '^(split|drag|stretch_full)' })) { W "     $x" }
  }
  foreach ($k in 'R0', 'R1', 'R1h') { W ("  中央値 {0,-4}: " -f $k + (($angs | ForEach-Object { "{0} {1}" -f $_, (Fm (Med $agg[$k][$_])) }) -join ' / ')) }
  W ("  R1 二次まで合格: " + ($Pass1 -join ', '))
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