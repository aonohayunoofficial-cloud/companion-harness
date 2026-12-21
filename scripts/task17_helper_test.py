import bpy, sys, os, math, shutil, traceback
import numpy as np
from mathutils import Matrix, Vector

def P(*a):
    print(*a, flush=True)

def main():
    argv = sys.argv[sys.argv.index('--') + 1:]
    src, tag, outdir, mapstr = argv[0], argv[1], argv[2], argv[3]
    os.makedirs(outdir, exist_ok=True)
    M = dict(kv.split('=', 1) for kv in mapstr.split(';') if kv)
    sides = ('left', 'right')
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    path = src
    if src.lower().endswith('.vrm'):
        path = os.path.join(outdir, tag + '_tmp.glb')
        shutil.copyfile(src, path)
    bpy.ops.import_scene.gltf(filepath=path)
    if path != src:
        os.remove(path)
    arms = [o for o in bpy.data.objects if o.type == 'ARMATURE']
    if len(arms) != 1:
        P('T17ERR armatures', len(arms)); sys.exit(1)
    arm = arms[0]
    meshes = [o for o in bpy.data.objects if o.type == 'MESH']
    big = max(len(o.data.vertices) for o in meshes)
    for o in list(meshes):
        skinned = any(m.type == 'ARMATURE' for m in o.modifiers)
        if o.name.lower().startswith('icosphere') or len(o.data.vertices) < big * 0.01 or not skinned:
            P('removed', o.name, len(o.data.vertices))
            bpy.data.objects.remove(o, do_unlink=True)
    meshes = [o for o in bpy.data.objects if o.type == 'MESH']
    for o in meshes:
        if o.data.shape_keys:
            o.shape_key_clear()
    bpy.ops.object.select_all(action='DESELECT')
    for o in meshes:
        o.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    if len(meshes) > 1:
        bpy.ops.object.join()
    obj = bpy.context.view_layer.objects.active
    me0 = obj.data
    for k in ('leftShoulder', 'leftUpperArm', 'rightShoulder', 'rightUpperArm'):
        if k not in M or M[k] not in arm.data.bones:
            P('T17ERR bone', k); sys.exit(1)
    for s in sides:
        u = arm.data.bones[M[s + 'UpperArm']]
        pn = u.parent.name if u.parent else None
        if pn != M[s + 'Shoulder']:
            P('WARN parent', s, pn)

    def reset_pose():
        for pb in arm.pose.bones:
            pb.matrix_basis = Matrix.Identity(4)
        bpy.context.view_layer.update()

    def eval_co():
        bpy.context.view_layer.update()
        dg = bpy.context.evaluated_depsgraph_get()
        oe = obj.evaluated_get(dg)
        me = oe.to_mesh()
        n = len(me.vertices)
        co = np.empty(n * 3, dtype=np.float32)
        me.vertices.foreach_get('co', co)
        co = co.reshape(-1, 3).astype(np.float64)
        mw = np.array(oe.matrix_world)
        co = co @ mw[:3, :3].T + mw[:3, 3]
        oe.to_mesh_clear()
        return co

    reset_pose()
    me0.calc_loop_triangles()
    nt = len(me0.loop_triangles)
    tri = np.empty(nt * 3, dtype=np.int32)
    me0.loop_triangles.foreach_get('vertices', tri)
    tri = tri.reshape(-1, 3)
    pidx = np.empty(nt, dtype=np.int32)
    me0.loop_triangles.foreach_get('polygon_index', pidx)
    co_rest = eval_co()
    if len(co_rest) != len(me0.vertices):
        P('T17ERR vertex count changed'); sys.exit(1)
    H = co_rest[:, 2].max() - co_rest[:, 2].min()
    sc = H / 1.55
    R = 0.10 * sc
    heads = {s: np.array(arm.matrix_world @ arm.data.bones[M[s + 'UpperArm']].head_local) for s in sides}
    cx = (heads['left'][0] + heads['right'][0]) / 2
    SG = {s: (1.0 if heads[s][0] > cx else -1.0) for s in sides}
    P('INFO height %.3f verts %d tris %d' % (H, len(co_rest), nt))

    def areas(co):
        a = co[tri[:, 1]] - co[tri[:, 0]]
        b = co[tri[:, 2]] - co[tri[:, 0]]
        return 0.5 * np.linalg.norm(np.cross(a, b), axis=1)

    A0 = areas(co_rest)
    cen = co_rest[tri].mean(axis=1)
    reg = {s: (np.linalg.norm(cen - heads[s], axis=1) < R) & (A0 > 1e-12) for s in sides}
    for s in sides:
        P('REGION', s, int(reg[s].sum()))
        if reg[s].sum() < 50:
            P('WARN region small', s)

    def measure(co):
        r = areas(co) / np.maximum(A0, 1e-12)
        res = {}
        bad = np.zeros(nt, dtype=bool)
        for s in sides:
            rr = r[reg[s]]
            res[s] = ((rr < 0.5).mean() * 100, (rr > 2.0).mean() * 100, rr.mean())
            bad |= reg[s] & ((r < 0.5) | (r > 2.0))
        return res, bad

    A3inv = arm.matrix_world.to_3x3().inverted()

    def rotate_bone(name, axis_w, deg):
        if deg == 0:
            return
        pb = arm.pose.bones[name]
        ax = (A3inv @ Vector(axis_w)).normalized()
        Rm = Matrix.Rotation(math.radians(deg), 4, ax)
        piv = pb.head.copy()
        pb.matrix = Matrix.Translation(piv) @ Rm @ Matrix.Translation(-piv) @ pb.matrix
        bpy.context.view_layer.update()

    POSES = {
        'down': [('S', (0, 1, 0), 0), ('U', (0, 1, 0), 75)],
        'fwd': [('S', (0, 0, 1), -15), ('U', (0, 0, 1), -75)],
        'up60': [('S', (0, 1, 0), -20), ('U', (0, 1, 0), -40)],
    }

    def apply_pose(p):
        reset_pose()
        for s in sides:
            for which, ax, deg in POSES[p]:
                rotate_bone(M[s + ('Shoulder' if which == 'S' else 'UpperArm')], ax, deg * SG[s])

    mat_g = bpy.data.materials.new('g'); mat_g.diffuse_color = (0.72, 0.72, 0.72, 1)
    mat_r = bpy.data.materials.new('r'); mat_r.diffuse_color = (0.85, 0.1, 0.1, 1)
    me0.materials.clear(); me0.materials.append(mat_g); me0.materials.append(mat_r)
    npoly = len(me0.polygons)
    scn = bpy.context.scene
    scn.render.engine = 'BLENDER_WORKBENCH'
    scn.display.shading.light = 'STUDIO'
    scn.display.shading.color_type = 'MATERIAL'
    scn.render.resolution_x = 300; scn.render.resolution_y = 300
    scn.render.resolution_percentage = 100
    scn.render.film_transparent = False
    w = bpy.data.worlds.new('w'); w.color = (0.8, 0.8, 0.8); scn.world = w
    cd = bpy.data.cameras.new('c'); cd.type = 'ORTHO'; cd.clip_end = 20
    cam = bpy.data.objects.new('cam', cd); scn.collection.objects.link(cam); scn.camera = cam
    span = abs(heads['left'][0] - heads['right'][0])
    cd.ortho_scale = max(0.5 * sc, span * 2.4)
    cz = (heads['left'][2] + heads['right'][2]) / 2 + 0.06 * sc
    cy = co_rest[:, 1].mean()

    def render(fn, view):
        if view == 'F':
            cam.location = (cx, cy - 3, cz); cam.rotation_euler = (math.radians(90), 0, 0)
        else:
            cam.location = (cx, cy + 3, cz); cam.rotation_euler = (math.radians(90), 0, math.radians(180))
        scn.render.filepath = os.path.join(outdir, fn)
        bpy.ops.render.render(write_still=True)

    def paint(bad):
        mi = np.zeros(npoly, dtype=np.int32)
        if bad.any():
            mi[np.unique(pidx[bad])] = 1
        me0.polygons.foreach_set('material_index', mi)
        me0.update()

    VIEWS = {'down': ['F'], 'fwd': ['F', 'B'], 'up60': ['F', 'B']}

    def run(variant):
        for p in ('down', 'fwd', 'up60'):
            apply_pose(p)
            res, bad = measure(eval_co())
            L = res['left']; Rr = res['right']
            P('HM %s %s %s bad %.1f sq %.1f st %.1f area %.2f Lbad %.1f Rbad %.1f' % (
                tag, variant, p, (L[0] + L[1] + Rr[0] + Rr[1]) / 2, (L[0] + Rr[0]) / 2,
                (L[1] + Rr[1]) / 2, (L[2] + Rr[2]) / 2, L[0] + L[1], Rr[0] + Rr[1]))
            paint(bad)
            for v in VIEWS[p]:
                render('%s_%s_%s_%s.png' % (tag, variant, p, v), v)
        reset_pose()
        paint(np.zeros(nt, dtype=bool))

    run('none')

    bpy.ops.object.select_all(action='DESELECT')
    arm.select_set(True)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode='EDIT')
    eb = arm.data.edit_bones
    for s in sides:
        u = eb[M[s + 'UpperArm']]
        h = eb.new('helper_deltoid_' + s)
        h.head = u.head.copy()
        h.tail = u.head + (u.tail - u.head) * 0.5
        h.roll = u.roll
        h.parent = u.parent
        h.use_connect = False
        h.use_deform = True
    bpy.ops.object.mode_set(mode='OBJECT')
    for s in sides:
        pb = arm.pose.bones['helper_deltoid_' + s]
        c = pb.constraints.new('COPY_ROTATION')
        c.target = arm; c.subtarget = M[s + 'UpperArm']
        c.owner_space = 'LOCAL'; c.target_space = 'LOCAL'
        c.mix_mode = 'REPLACE'; c.influence = 0.5
    vgs = obj.vertex_groups
    for s in sides:
        vu = vgs.get(M[s + 'UpperArm'])
        if vu is None:
            P('T17ERR vgroup', s); sys.exit(1)
        vh = vgs.new(name='helper_deltoid_' + s)
        ui = vu.index
        dist = np.linalg.norm(co_rest - heads[s], axis=1)
        cnt = 0; fmax = 0.0
        for i in np.where(dist < R)[0]:
            i = int(i)
            for g in me0.vertices[i].groups:
                if g.group == ui:
                    wv = g.weight
                    if wv > 0:
                        x = 1.0 - dist[i] / R
                        f = 0.5 * x * x * (3 - 2 * x)
                        vu.add([i], wv * (1 - f), 'REPLACE')
                        vh.add([i], wv * f, 'REPLACE')
                        cnt += 1; fmax = max(fmax, f)
                    break
        P('HELPER %s verts %d fmax %.2f' % (s, cnt, fmax))

    def dang(pb):
        b = pb.bone
        rest = b.parent.matrix_local.inverted() @ b.matrix_local
        cur = pb.parent.matrix.inverted() @ pb.matrix
        return (rest.inverted() @ cur).to_quaternion().angle

    apply_pose('up60')
    for s in sides:
        hu = dang(arm.pose.bones[M[s + 'UpperArm']])
        hh = dang(arm.pose.bones['helper_deltoid_' + s])
        P('HCHK %s ratio %.2f' % (s, hh / max(hu, 1e-6)))

    run('helper')
    bdir = os.path.join(os.path.dirname(outdir), 'blend')
    os.makedirs(bdir, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(bdir, tag + '_helper.blend'))
    P('DONE')

try:
    main()
except SystemExit:
    raise
except Exception:
    P('T17ERR ' + traceback.format_exc().replace('\n', ' | '))
    sys.exit(1)