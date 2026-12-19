import bpy, sys, math, json, traceback
import numpy as np
from mathutils import Vector, Matrix

a = sys.argv[sys.argv.index('--') + 1:]
prefix = a[0]
st = {}

def r4(x):
    return round(float(x), 4)

def coords(me):
    co = np.empty(len(me.vertices) * 3, dtype=np.float32)
    me.vertices.foreach_get('co', co)
    return co.reshape(-1, 3).astype(np.float64)

def segd(P, A, B):
    AB = B - A
    t = np.clip(((P - A) @ AB) / max(float(AB @ AB), 1e-12), 0.0, 1.0)
    return np.linalg.norm(P - (A + t[:, None] * AB), axis=1)

def main():
    sc = bpy.context.scene
    vl = bpy.context.view_layer
    meshes = [o for o in sc.objects if o.type == 'MESH']
    st['meshes'] = len(meshes)
    obj = max(meshes, key=lambda o: len(o.data.vertices))
    arm_o = sc.objects['t17rig']
    ad = arm_o.data
    cam = sc.objects['t17cam']
    cd = cam.data
    sc.camera = cam
    sc.render.engine = 'BLENDER_WORKBENCH'
    sc.render.resolution_x = 384
    sc.render.resolution_y = 384
    sc.display.shading.color_type = 'SINGLE'
    sc.display.shading.show_xray = False
    me = obj.data
    try:
        me.shade_smooth()
        st['smooth'] = 1
    except Exception:
        try:
            me.polygons.foreach_set('use_smooth', [True] * len(me.polygons))
            st['smooth'] = 2
        except Exception:
            st['smooth'] = 0
    R0 = coords(me)
    Z = R0[:, 2] - R0[:, 2].min()
    X = R0[:, 0]
    H = float(Z.max())
    n = len(me.vertices)
    names = [b.name for b in ad.bones]
    col = {nm: i for i, nm in enumerate(names)}
    for nm in names:
        if obj.vertex_groups.get(nm) is None:
            obj.vertex_groups.new(name=nm)
    gname = {g.index: g.name for g in obj.vertex_groups}
    W0 = np.zeros((n, len(names)))
    for v in me.vertices:
        for g in v.groups:
            nm = gname.get(g.group)
            if nm in col:
                W0[v.index, col[nm]] = g.weight
    E2 = np.empty(len(me.edges) * 2, dtype=np.int32)
    me.edges.foreach_get('vertices', E2)
    E2 = E2.reshape(-1, 2)
    L0 = np.linalg.norm(R0[E2[:, 1]] - R0[E2[:, 0]], axis=1)
    okE = L0 > 1e-9

    def armdist(sfx):
        b = ad.bones
        p = [np.array(b['UpperArm.' + sfx].head_local[:]), np.array(b['LowerArm.' + sfx].head_local[:]),
             np.array(b['Hand.' + sfx].head_local[:]), np.array(b['Hand.' + sfx].tail_local[:])]
        return np.minimum.reduce([segd(R0, p[i], p[i + 1]) for i in range(3)])

    dL = armdist('L')
    dR = armdist('R')
    r0, r1 = 0.06 * H, 0.09 * H
    W1 = W0.copy()
    tgt = np.where(Z >= 0.62 * H, col['Chest'], np.where(Z >= 0.52 * H, col['Spine'], col['Hips']))
    rows = np.arange(n)
    for sfx, d in (('L', dL), ('R', dR)):
        f = np.clip((r1 - d) / (r1 - r0), 0.0, 1.0)
        for bn in ('UpperArm.', 'LowerArm.', 'Hand.'):
            j = col[bn + sfx]
            mv = W1[:, j] * (1.0 - f)
            W1[:, j] -= mv
            np.add.at(W1, (rows, tgt), mv)
    st['verts'] = n
    st['verts_changed'] = int((np.abs(W1 - W0).sum(1) > 1e-4).sum())
    cur = [W0.copy()]

    def apply(W):
        C = cur[0]
        for j, nm in enumerate(names):
            vg = obj.vertex_groups[nm]
            idx = np.where(np.abs(W[:, j] - C[:, j]) > 1e-6)[0]
            for i in idx:
                w = float(W[i, j])
                if w > 1e-6:
                    vg.add([int(i)], w, 'REPLACE')
                else:
                    vg.remove([int(i)])
        cur[0] = W.copy()

    def reset():
        for pb in arm_o.pose.bones:
            pb.matrix_basis = Matrix.Identity(4)
        vl.update()

    def rot(bname, axis, deg):
        pb = arm_o.pose.bones[bname]
        M = pb.matrix.copy()
        piv = M.to_translation()
        R = Matrix.Rotation(math.radians(deg), 4, axis)
        pb.matrix = Matrix.Translation(piv) @ R @ Matrix.Translation(-piv) @ M
        vl.update()

    def evco():
        vl.update()
        dg = bpy.context.evaluated_depsgraph_get()
        ev = obj.evaluated_get(dg)
        m = ev.to_mesh()
        P = coords(m)
        ev.to_mesh_clear()
        return P

    def stretch(P):
        L1 = np.linalg.norm(P[E2[:, 1]] - P[E2[:, 0]], axis=1)
        return r4((L1[okE] / L0[okE] > 2).mean())

    def shoot(tag, angs, P):
        lo = P.min(0)
        hi = P.max(0)
        size = hi - lo
        ctr = Vector(((lo + hi) / 2).tolist())
        m = float(size.max())
        cd.ortho_scale = m * 1.15
        d = m * 3 + 1
        cd.clip_end = d * 3
        for ang in angs:
            rr = math.radians(ang)
            cam.location = ctr + Vector((math.sin(rr) * d, -math.cos(rr) * d, 0))
            cam.rotation_euler = (ctr - cam.location).to_track_quat('-Z', 'Y').to_euler()
            sc.render.filepath = '%s_%s_%03d.png' % (prefix, tag, ang)
            bpy.ops.render.render(write_still=True)

    mask = (dL > 0.08 * H) & (Z > 0.40 * H) & (Z < 0.72 * H) & (X > -0.02 * H)
    st['torso_mask_verts'] = int(mask.sum())
    FULL = (('Spine', 'X', 10), ('Head', 'Z', 25), ('UpperArm.L', 'Y', -55), ('LowerArm.L', 'Y', -35),
            ('UpperArm.R', 'Y', 20), ('LowerArm.R', 'X', -60), ('UpperLeg.R', 'X', -35), ('LowerLeg.R', 'X', 55))

    def measure(label):
        reset()
        rot('UpperArm.L', 'Y', -55)
        rot('LowerArm.L', 'Y', -35)
        P = evco()
        disp = np.linalg.norm(P - R0, axis=1)
        if mask.any():
            st[label + '_drag'] = r4((disp[mask] > 0.02).mean())
            st[label + '_drag_max_mm'] = round(float(disp[mask].max()) * 1000, 1)
        st[label + '_arm_stretch'] = stretch(P)
        shoot(label + '_arm', (0, 30), P)
        reset()
        for bname, axis, deg in FULL:
            rot(bname, axis, deg)
        P = evco()
        st[label + '_pose_stretch'] = stretch(P)
        shoot(label + '_pose', (0,), P)
        reset()

    measure('auto')
    apply(W1)
    measure('clean')
    bpy.ops.wm.save_as_mainfile(filepath=prefix + '_rig2.blend', copy=True)
    print('T17STAT ' + json.dumps(st))
    print('T17DONE')

try:
    main()
except Exception as e:
    traceback.print_exc()
    print('T17STAT ' + json.dumps(st))
    print('T17ERR ' + type(e).__name__ + ': ' + str(e)[:200])
    sys.exit(1)