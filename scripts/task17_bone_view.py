import bpy, bmesh, sys, os, json, math, traceback
from mathutils import Vector, Matrix

def emit(kind, obj):
    print(kind + ' ' + json.dumps(obj, ensure_ascii=True), flush=True)

def norm(n):
    return ''.join(ch for ch in n.lower() if ch.isalnum())

def side_of(name):
    n = name.lower()
    if 'left' in n or '_l_' in n or n.endswith(('.l', '_l', '-l')) or n.startswith(('l_', 'l.')):
        return 'L'
    if 'right' in n or '_r_' in n or n.endswith(('.r', '_r', '-r')) or n.startswith(('r_', 'r.')):
        return 'R'
    return None

def main():
    argv = sys.argv[sys.argv.index('--') + 1:]
    out_dir, tag = argv[0], argv[1]
    scene = bpy.context.scene
    vl = bpy.context.view_layer
    arms = [o for o in scene.objects if o.type == 'ARMATURE']
    meshes = [o for o in scene.objects if o.type == 'MESH' and len(o.vertex_groups) > 0]
    if len(arms) != 1 or not meshes:
        raise RuntimeError('armature=%d mesh_with_groups=%d' % (len(arms), len(meshes)))
    arm = arms[0]
    mesh = max(meshes, key=lambda o: len(o.data.vertices))
    for pb in arm.pose.bones:
        pb.matrix_basis = Matrix.Identity(4)
    vl.update()
    AW = arm.matrix_world.copy()
    bones = arm.data.bones
    def H(n):
        return AW @ bones[n].head_local
    def cands(key):
        return [b.name for b in bones if key in norm(b.name)]
    hc = cands('hips')
    if not hc:
        raise RuntimeError('no bone hips')
    hips = min(hc, key=len)
    def find(key, side=None, need=True):
        c = cands(key)
        if not c:
            if need:
                raise RuntimeError('no bone ' + key)
            return None
        if side is None:
            return min(c, key=len)
        s = [n for n in c if side_of(n) == side]
        if s:
            return min(s, key=len)
        if len(c) < 2:
            if need:
                raise RuntimeError('no bone %s %s' % (key, side))
            return None
        hx0 = H(hips).x
        fx = lambda n: H(n).x - hx0
        return max(c, key=fx) if side == 'L' else min(c, key=fx)
    B = {'hips': hips}
    for k in ('spine', 'chest', 'neck', 'head'):
        n = find(k, need=False)
        if n:
            B[k] = n
    for k in ('upperarm', 'lowerarm', 'hand', 'upperleg', 'lowerleg', 'foot'):
        for s in 'LR':
            B[k + s] = find(k, s)
    toeL = find('toe', 'L', need=False)
    if toeL:
        fs = 1.0 if (H(toeL) - H(B['footL'])).y > 0 else -1.0
        fby = 'toe'
    else:
        fs = -1.0
        fby = 'fixed'
    FRONT = Vector((0.0, fs, 0.0))

    dg = bpy.context.evaluated_depsgraph_get()
    ev = mesh.evaluated_get(dg)
    me = ev.to_mesh()
    mw = ev.matrix_world.copy()
    co = [mw @ v.co for v in me.vertices]
    ev.to_mesh_clear()
    dh = H(hips)
    hx = dh.x
    sgnL = 1.0 if H(B['upperarmL']).x > hx else -1.0

    def section(name, J, u, rad):
        u = u.normalized()
        pts = []
        for p in co:
            q = p - J
            a = q.dot(u)
            if abs(a) > 0.008:
                continue
            if (q - u * a).length > rad:
                continue
            pts.append(p)
        if len(pts) < 12:
            return {'name': name, 'n': len(pts)}
        c = Vector((0.0, 0.0, 0.0))
        for p in pts:
            c += p
        c /= len(pts)
        jr = J - c
        jr = jr - u * jr.dot(u)
        r = sum(((p - c) - u * (p - c).dot(u)).length for p in pts) / len(pts)
        return {'name': name, 'n': len(pts), 'off_mm': round(jr.length * 1000, 1),
                'front_mm': round(jr.dot(FRONT) * 1000, 1), 'r_mm': round(r * 1000, 1)}
    secs = []
    for s in 'LR':
        ua, la, hd = H(B['upperarm' + s]), H(B['lowerarm' + s]), H(B['hand' + s])
        ul, ll, ft = H(B['upperleg' + s]), H(B['lowerleg' + s]), H(B['foot' + s])
        secs.append(section('upperarm' + s, (ua + la) / 2.0, la - ua, 0.06))
        secs.append(section('elbow' + s, la, hd - ua, 0.06))
        secs.append(section('thigh' + s, (ul + ll) / 2.0, ll - ul, 0.08))
        secs.append(section('knee' + s, ll, ft - ul, 0.07))

    for o in scene.objects:
        if o.type == 'MESH' and o is not mesh:
            o.hide_render = True
    arm.hide_render = True
    mesh.color = (0.8, 0.8, 0.8, 1.0)
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=16, v_segments=10, radius=0.018)
    sm = bpy.data.meshes.new('T17J')
    bm.to_mesh(sm)
    bm.free()
    for n in sorted(set(B.values())):
        o = bpy.data.objects.new('T17J_' + n, sm)
        o.location = H(n)
        o.color = (1.0, 0.0, 0.0, 1.0)
        scene.collection.objects.link(o)

    scene.render.engine = 'BLENDER_WORKBENCH'
    scene.render.resolution_x = 384
    scene.render.resolution_y = 384
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    sh = scene.display.shading
    sh.light = 'STUDIO'
    sh.color_type = 'OBJECT'
    sh.show_xray = True
    sh.xray_alpha = 0.4
    cd = bpy.data.cameras.new('T17Cam')
    cd.type = 'ORTHO'
    cam = bpy.data.objects.new('T17Cam', cd)
    scene.collection.objects.link(cam)
    scene.camera = cam
    cells = os.path.join(out_dir, 'cells')
    os.makedirs(cells, exist_ok=True)
    def render(name, c, d, scale, half=None):
        cd.ortho_scale = scale
        if half is None:
            cd.clip_start = 0.1
            cd.clip_end = 100.0
        else:
            cd.clip_start = d.length - half
            cd.clip_end = d.length + half
        cam.location = c + d
        cam.rotation_euler = (c - cam.location).to_track_quat('-Z', 'Y').to_euler()
        scene.render.filepath = os.path.join(cells, '%s_%s.png' % (tag, name))
        bpy.ops.render.render(write_still=True)
    c0 = Vector((hx, dh.y, 0.8))
    FD = FRONT * 3.0
    SD = Vector((sgnL * 3.0, 0.0, 0.0))
    eL = H(B['lowerarmL'])
    kL = H(B['lowerlegL'])
    render('front', c0, FD, 1.8)
    render('side', c0, SD, 1.8)
    render('elbowF', eL, FD, 0.5)
    render('elbowS', eL, SD, 0.5, 0.12)
    render('kneeF', kL, FD, 0.6)
    render('kneeS', kL, SD, 0.6, 0.07)
    emit('T17STAT', {'tag': tag, 'verts': len(co), 'joints': len(set(B.values())), 'front_by': fby, 'secs': secs})

try:
    main()
    print('T17DONE', flush=True)
except Exception:
    print('T17ERR ' + traceback.format_exc().replace('\n', ' | '), flush=True)
    sys.exit(1)