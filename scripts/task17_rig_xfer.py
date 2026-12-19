import bpy, sys, os, json, math, traceback
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree
from mathutils.interpolate import poly_3d_calc

def emit(kind, obj):
    print(kind + ' ' + json.dumps(obj, ensure_ascii=True), flush=True)

def norm(n):
    return ''.join(ch for ch in n.lower() if ch.isalnum())

def side_of(name):
    n = name.lower()
    if 'left' in n or n.endswith(('.l', '_l', '-l')) or n.startswith(('l_', 'l.')):
        return 'L'
    if 'right' in n or n.endswith(('.r', '_r', '-r')) or n.startswith(('r_', 'r.')):
        return 'R'
    return None

def pick(objs):
    arms = [o for o in objs if o.type == 'ARMATURE']
    meshes = [o for o in objs if o.type == 'MESH' and len(o.vertex_groups) > 0]
    if len(arms) != 1 or not meshes:
        raise RuntimeError('armature=%d mesh_with_groups=%d' % (len(arms), len(meshes)))
    return arms[0], max(meshes, key=lambda o: len(o.data.vertices))

class Rig:
    def __init__(self, arm):
        self.arm = arm
        self.mw = arm.matrix_world.copy()
        self.lsign = None
        self.hips = None
    def head(self, name):
        return self.mw @ self.arm.data.bones[name].head_local
    def tail(self, name):
        return self.mw @ self.arm.data.bones[name].tail_local
    def find(self, key, side=None):
        c = [b.name for b in self.arm.data.bones if key in norm(b.name)]
        if side is None:
            if not c:
                raise RuntimeError('no bone ' + key)
            return min(c, key=len)
        s = [n for n in c if side_of(n) == side]
        if s:
            return min(s, key=len)
        if len(c) < 2 or self.lsign is None:
            raise RuntimeError('no bone %s %s' % (key, side))
        hx = self.head(self.hips).x
        f = lambda n: (self.head(n).x - hx) * self.lsign
        return max(c, key=f) if side == 'L' else min(c, key=f)

def main():
    argv = sys.argv[sys.argv.index('--') + 1:]
    src_path, out_dir, tag = argv[0], argv[1], argv[2]
    scene = bpy.context.scene
    vl = bpy.context.view_layer
    t_arm, t_mesh = pick(list(scene.objects))
    R = Rig(t_arm)
    R.hips = R.find('hips')
    tmw = t_mesh.matrix_world.copy()
    tv = [tmw @ v.co for v in t_mesh.data.vertices]
    minz = min(p.z for p in tv)
    feet = [p for p in tv if p.z < minz + 0.04]
    legs = [b.name for b in t_arm.data.bones if 'lowerleg' in norm(b.name)]
    if not legs or not feet:
        raise RuntimeError('no feet or lowerleg')
    ank_y = sum(R.tail(n).y for n in legs) / len(legs)
    fy = sum(p.y for p in feet) / len(feet) - ank_y
    fs = 1.0 if fy > 0 else -1.0
    R.lsign = 1.0 if fs < 0 else -1.0
    B = {'hips': R.hips, 'spine': R.find('spine'), 'neck': R.find('neck')}
    for k in ('upperarm', 'lowerarm', 'upperleg', 'lowerleg'):
        for s in ('L', 'R'):
            B[k + s] = R.find(k, s)
    side_by = 'name' if side_of(B['upperarmL']) == 'L' else 'x'

    with bpy.data.libraries.load(src_path, link=False) as (df, dt):
        dt.objects = list(df.objects)
    s_objs = [o for o in dt.objects if o is not None]
    s_arm, s_mesh = pick(s_objs)
    SR = Rig(s_arm)
    s_hips = SR.find('hips')
    sh = SR.head(s_hips)
    dh = R.head(R.hips)
    off = Vector((dh.x - sh.x, dh.y - sh.y, 0.0))
    smw = s_mesh.matrix_world.copy()
    sv = [smw @ v.co + off for v in s_mesh.data.vertices]
    polys = [tuple(p.vertices) for p in s_mesh.data.polygons]
    bvh = BVHTree.FromPolygons(sv, polys)
    bone_names = set(b.name for b in t_arm.data.bones)
    gname = {g.index: g.name for g in s_mesh.vertex_groups}
    names = sorted(bone_names & set(gname.values()))
    if len(names) < 10:
        raise RuntimeError('common groups %d' % len(names))
    sw = []
    for v in s_mesh.data.vertices:
        d = {}
        for ge in v.groups:
            n = gname.get(ge.group)
            if n in bone_names and ge.weight > 0.0:
                d[n] = ge.weight
        sw.append(d)

    xo = t_mesh.copy()
    xo.data = t_mesh.data.copy()
    xo.name = 'T17_XFER'
    scene.collection.objects.link(xo)
    xo.vertex_groups.clear()
    G = {n: xo.vertex_groups.new(name=n) for n in names}
    dists = []
    zero = 0
    for v in xo.data.vertices:
        loc, nrm, idx, dist = bvh.find_nearest(tmw @ v.co)
        if idx is None:
            zero += 1
            continue
        pv = polys[idx]
        bw = poly_3d_calc([sv[i] for i in pv], loc)
        acc = {}
        for i, b in zip(pv, bw):
            for n, w in sw[i].items():
                acc[n] = acc.get(n, 0.0) + b * w
        tot = sum(acc.values())
        if tot <= 1e-6:
            zero += 1
            continue
        for n, w in acc.items():
            if w / tot >= 0.01:
                G[n].add([v.index], w / tot, 'REPLACE')
        dists.append(dist)
    for o in s_objs:
        bpy.data.objects.remove(o, do_unlink=True)
    dists.sort()

    AW = t_arm.matrix_world.copy()
    AWi3 = AW.inverted().to_3x3()
    def reset():
        for pb in t_arm.pose.bones:
            pb.matrix_basis = Matrix.Identity(4)
        vl.update()
    def rot(key, axis_w, deg, dir_w):
        pb = t_arm.pose.bones[B[key]]
        vl.update()
        M = pb.matrix.copy()
        head = M.translation.copy()
        tail0 = AW @ pb.tail
        ax = (AWi3 @ Vector(axis_w)).normalized()
        best = None
        for sgn in (1.0, -1.0):
            Rm = Matrix.Translation(head) @ Matrix.Rotation(math.radians(deg * sgn), 4, ax) @ Matrix.Translation(-head)
            pb.matrix = Rm @ M
            vl.update()
            score = (AW @ pb.tail - tail0).dot(Vector(dir_w))
            if best is None or score > best[0]:
                best = (score, Rm)
        pb.matrix = best[1] @ M
        vl.update()
    UP = (0.0, 0.0, 1.0)
    FRONT = (0.0, fs, 0.0)
    BACK = (0.0, -fs, 0.0)
    def pose_arm():
        reset()
        rot('upperarmL', (0, 1, 0), 55, UP)
        rot('lowerarmL', (0, 1, 0), 35, UP)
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

    def eval_co(o):
        vl.update()
        dg = bpy.context.evaluated_depsgraph_get()
        ev = o.evaluated_get(dg)
        me = ev.to_mesh()
        mw = ev.matrix_world.copy()
        co = [mw @ v.co for v in me.vertices]
        ed = [tuple(e.vertices) for e in me.edges]
        ev.to_mesh_clear()
        return co, ed

    hz = dh.z
    hx = dh.x
    ua = [R.head(B['upperarmL']), R.head(B['upperarmR'])]
    top = min(p.z for p in ua) - 0.03
    half = 0.8 * min(abs(p.x - hx) for p in ua)

    scene.render.engine = 'BLENDER_WORKBENCH'
    scene.render.resolution_x = 384
    scene.render.resolution_y = 384
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.display.shading.light = 'STUDIO'
    scene.display.shading.color_type = 'SINGLE'
    cd = bpy.data.cameras.new('T17Cam')
    cd.type = 'ORTHO'
    cd.ortho_scale = 2.1
    cam = bpy.data.objects.new('T17Cam', cd)
    scene.collection.objects.link(cam)
    scene.camera = cam
    t_arm.hide_render = True
    cells = os.path.join(out_dir, 'cells')
    os.makedirs(cells, exist_ok=True)
    def render(name, yaw):
        c = Vector((hx, dh.y, 0.85))
        d = Vector((0.0, fs * 6.0, 0.0))
        d.rotate(Matrix.Rotation(math.radians(yaw), 3, 'Z'))
        cam.location = c + d
        cam.rotation_euler = (c - cam.location).to_track_quat('-Z', 'Y').to_euler()
        scene.render.filepath = os.path.join(cells, name + '.png')
        bpy.ops.render.render(write_still=True)

    def stats(o, label):
        for m in (t_mesh, xo):
            m.hide_render = (m is not o)
        reset()
        rest, ed = eval_co(o)
        tor = [i for i, p in enumerate(rest) if hz <= p.z <= top and abs(p.x - hx) <= half]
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
            return n / max(m, 1)
        pose_arm()
        cur, _ = eval_co(o)
        mv = [(cur[i] - rest[i]).length for i in tor]
        drag = sum(1 for d in mv if d > 0.02) / max(len(tor), 1)
        dmax = max(mv) if mv else 0.0
        arm_st = stretch(cur)
        render('%s_%s_arm' % (tag, label), 0)
        pose_full()
        cur2, _ = eval_co(o)
        full_st = stretch(cur2)
        render('%s_%s_pose' % (tag, label), 45)
        reset()
        return {'drag': round(drag, 4), 'drag_max_mm': round(dmax * 1000, 1), 'arm_st': round(arm_st, 5), 'full_st': round(full_st, 5)}, len(tor)

    a, ntor = stats(t_mesh, 'auto')
    x, _ = stats(xo, 'xfer')
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out_dir, tag + '_xfer.blend'), copy=True, check_existing=False)
    p95 = dists[int(0.95 * (len(dists) - 1))] if dists else 0.0
    emit('T17STAT', {
        'tag': tag, 'front': fs, 'fy_mm': round(fy * 1000, 1), 'side_by': side_by,
        'groups': len(names), 'off_mm': [round(off.x * 1000, 1), round(off.y * 1000, 1)],
        'verts': len(xo.data.vertices), 'zero': zero, 'torso': ntor,
        'dist_mean_mm': round(sum(dists) / max(len(dists), 1) * 1000, 1),
        'dist_p95_mm': round(p95 * 1000, 1),
        'dist_max_mm': round((dists[-1] if dists else 0.0) * 1000, 1),
        'auto': a, 'xfer': x})

try:
    main()
    print('T17DONE', flush=True)
except Exception:
    print('T17ERR ' + traceback.format_exc().replace('\n', ' | '), flush=True)
    sys.exit(1)