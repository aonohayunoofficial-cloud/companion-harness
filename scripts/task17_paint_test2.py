import bpy, sys, os, json, math, traceback
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

def out(s):
    print('T17OUT ' + s, flush=True)

class Stop(Exception):
    pass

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
    if a.shape[2] == 3:
        a = np.concatenate([a, np.ones((h, w, 1), np.float32)], 2)
    img = bpy.data.images.new('t17tmp', w, h, alpha=True)
    img.pixels.foreach_set(np.ascontiguousarray(a[::-1]).astype(np.float32).ravel())
    img.filepath_raw = path
    img.file_format = 'PNG'
    img.save()
    bpy.data.images.remove(img)

def halve(a):
    h, w = a.shape[:2]
    a = a[:h // 2 * 2, :w // 2 * 2]
    return (a[0::2, 0::2] + a[1::2, 0::2] + a[0::2, 1::2] + a[1::2, 1::2]) / 4.0

def resize(a, nw, nh):
    while a.shape[1] >= nw * 2 and a.shape[0] >= nh * 2:
        a = halve(a)
    h, w = a.shape[:2]
    ys = np.clip((np.arange(nh) + 0.5) * h / nh - 0.5, 0, h - 1)
    xs = np.clip((np.arange(nw) + 0.5) * w / nw - 0.5, 0, w - 1)
    y0 = np.floor(ys).astype(int); x0 = np.floor(xs).astype(int)
    y1 = np.minimum(y0 + 1, h - 1); x1 = np.minimum(x0 + 1, w - 1)
    wy = (ys - y0)[:, None, None]; wx = (xs - x0)[None, :, None]
    top = a[y0][:, x0] * (1 - wx) + a[y0][:, x1] * wx
    bot = a[y1][:, x0] * (1 - wx) + a[y1][:, x1] * wx
    return (top * (1 - wy) + bot * wy).astype(np.float32)

def prep(sheet, outd):
    os.makedirs(outd, exist_ok=True)
    S = load_np(sheet)
    H, W = S.shape[:2]
    t = W // 3; cw = t // 8 * 8; ch = H // 8 * 8
    info = {'sheet_w': W, 'sheet_h': H, 'crop_w': cw, 'crop_h': ch, 'views': {}}
    crops = {}
    for i, n in enumerate(['front', 'side', 'back']):
        x0 = i * t + (t - cw) // 2
        c = S[:ch, x0:x0 + cw, :].copy(); c[..., 3] = 1.0
        k = 16
        corners = np.concatenate([c[:k, :k, :3].reshape(-1, 3), c[:k, -k:, :3].reshape(-1, 3),
                                  c[-k:, :k, :3].reshape(-1, 3), c[-k:, -k:, :3].reshape(-1, 3)])
        bg = np.median(corners, 0)
        body = np.abs(c[..., :3] - bg).max(2) > 24.0 / 255.0
        rows = np.nonzero(body.sum(1) >= 3)[0]; cols = np.nonzero(body.sum(0) >= 3)[0]
        if len(rows) < 20 or len(cols) < 20:
            raise Stop('no body in %s' % n)
        bb = [int(cols[0]), int(rows[0]), int(cols[-1]) + 1, int(rows[-1]) + 1]
        info['views'][n] = {'bbox': bb, 'bg': [int(round(float(v) * 255)) for v in bg]}
        save_np(c, os.path.join(outd, n + '.png'))
        crops[n] = c
        out('view %s bbox %s bg %s' % (n, bb, info['views'][n]['bg']))
    c = crops['front']
    x0, y0, x1, y1 = info['views']['front']['bbox']; bw = x1 - x0; bh = y1 - y0
    reg = c[y0:y0 + int(0.2 * bh), x0:x1, :3]
    r, g, b = reg[..., 0], reg[..., 1], reg[..., 2]
    blue = (b - r > 0.18) & (b - g > 0.04) & (b > 0.30)
    ys, xs = np.nonzero(blue)
    out('eye blue pixels %d' % len(ys))
    if len(ys) < 15:
        raise Stop('eyes not found (blue pixels %d)' % len(ys))
    ex0, ex1 = np.percentile(xs, [2, 98]) + x0
    ey0, ey1 = np.percentile(ys, [2, 98]) + y0
    span = max(float(ex1 - ex0), 8.0)
    out('eye box x %d-%d y %d-%d / span %.2f of body width / center at %.3f of body height'
        % (ex0, ex1, ey0, ey1, span / bw, ((ey0 + ey1) / 2 - y0) / bh))
    ecx = (ex0 + ex1) / 2; ecy = (ey0 + ey1) / 2
    side = int(np.clip(span * 2.6, 96, min(cw, ch)))
    fx0 = int(np.clip(ecx - side / 2, 0, cw - side)); fy0 = int(np.clip(ecy - side * 0.45, 0, ch - side))
    face = c[fy0:fy0 + side, fx0:fx0 + side]
    f1024 = resize(face, 1024, 1024); f1024[..., 3] = 1.0
    s = 1024.0 / side
    mx0 = (ex0 - fx0) * s; mx1 = (ex1 - fx0) * s; my0 = (ey0 - fy0) * s; my1 = (ey1 - fy0) * s
    padx = (mx1 - mx0) * 0.18 + 16; pady = (my1 - my0) * 0.9 + 20
    yy, xx = np.mgrid[0:1024, 0:1024].astype(np.float32)
    dx = np.maximum(np.maximum(mx0 - padx - xx, xx - (mx1 + padx)), 0)
    dy = np.maximum(np.maximum(my0 - pady - yy, yy - (my1 + pady)), 0)
    m = np.clip(1.0 - np.sqrt(dx * dx + dy * dy) / 24.0, 0, 1).astype(np.float32)
    save_np(f1024, os.path.join(outd, 'face_1024.png'))
    save_np(np.stack([m, m, m, np.ones_like(m)], 2), os.path.join(outd, 'mask_1024.png'))
    view = f1024.copy()
    view[..., 0] = np.clip(view[..., 0] + 0.5 * m, 0, 1)
    save_np(view, os.path.join(outd, 'face_mask_view.png'))
    info['face'] = {'x': fx0, 'y': fy0, 'side': side}
    info['eye'] = [float(ex0), float(ey0), float(ex1), float(ey1)]
    out('face box x %d y %d side %d (x%.1f)' % (fx0, fy0, side, s))
    with open(os.path.join(outd, 'info.json'), 'w', encoding='utf-8') as f:
        json.dump(info, f)

def render(blend, outd, infop, cos_t, closed):
    info = json.load(open(infop, encoding='utf-8'))
    front = load_np(os.path.join(outd, 'front.png'))
    fb = info['face']; fx0, fy0, side = fb['x'], fb['y'], fb['side']
    msm = resize(load_np(os.path.join(outd, 'mask_1024.png')), side, side)[..., 0:1]
    closed_paths = []
    for k, p in enumerate(closed):
        rs = resize(load_np(p), side, side)
        o = front.copy()
        reg = o[fy0:fy0 + side, fx0:fx0 + side, :3]
        o[fy0:fy0 + side, fx0:fx0 + side, :3] = reg * (1 - msm) + rs[..., :3] * msm
        q = os.path.join(outd, 'front_closed_%d.png' % k)
        save_np(o, q); closed_paths.append(q)
    bpy.ops.wm.open_mainfile(filepath=blend)
    sc = bpy.context.scene
    meshes = [o for o in bpy.data.objects if o.type == 'MESH']
    if len(meshes) != 1:
        raise Stop('mesh count %d' % len(meshes))
    ob = meshes[0]; mw = ob.matrix_world.copy()
    for md in list(ob.modifiers):
        ob.modifiers.remove(md)
    ob.parent = None; ob.matrix_world = mw
    for o in list(bpy.data.objects):
        if o.type in ('ARMATURE', 'CAMERA', 'LIGHT'):
            bpy.data.objects.remove(o, do_unlink=True)
    ob.hide_render = False; ob.hide_viewport = False
    me = ob.data
    nv = len(me.vertices); npoly = len(me.polygons); nl = len(me.loops)
    co = np.empty(nv * 3, np.float32); me.vertices.foreach_get('co', co); co = co.reshape(-1, 3)
    M = np.array(mw, dtype=np.float32)
    wco = co @ M[:3, :3].T + M[:3, 3]
    xmin, ymin, zmin = wco.min(0); xmax, ymax, zmax = wco.max(0); Hh = zmax - zmin
    NM = np.array(mw.to_3x3().inverted().transposed(), dtype=np.float32)
    pn = np.empty(npoly * 3, np.float32); me.polygons.foreach_get('normal', pn)
    wn = pn.reshape(-1, 3) @ NM.T
    wn = wn / np.clip(np.linalg.norm(wn, axis=1, keepdims=True), 1e-9, None)
    pc = np.empty(npoly * 3, np.float32); me.polygons.foreach_get('center', pc)
    pc = pc.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3]
    bvh = BVHTree.FromPolygons([Vector(v) for v in wco.tolist()], [tuple(p.vertices) for p in me.polygons], all_triangles=False)
    dF = Vector((0.0, -1.0, 0.0)); dB = Vector((0.0, 1.0, 0.0))
    eps = 0.002
    def vis(i, d):
        o = Vector((pc[i] + wn[i] * eps).tolist()) + d * eps
        return bvh.ray_cast(o, d, 10.0)[0] is None
    idx = np.ones(npoly, np.int32)
    hidF = 0; hidB = 0
    for i in range(npoly):
        ny = float(wn[i, 1])
        if -ny > cos_t:
            if vis(i, dF):
                idx[i] = 0; continue
            hidF += 1
        elif ny > cos_t:
            if vis(i, dB):
                idx[i] = 2; continue
            hidB += 1
    me.polygons.foreach_set('use_smooth', np.ones(npoly, dtype=bool))
    me.materials.clear()
    texs = {}
    for n in ['front', 'side', 'back']:
        m = bpy.data.materials.new('t17_' + n)
        try:
            m.use_nodes = True
        except Exception:
            pass
        nt = m.node_tree
        bsdf = next((x for x in nt.nodes if x.type == 'BSDF_PRINCIPLED'), None)
        if bsdf is None:
            bsdf = nt.nodes.new('ShaderNodeBsdfPrincipled')
            outn = next((x for x in nt.nodes if x.type == 'OUTPUT_MATERIAL'), None) or nt.nodes.new('ShaderNodeOutputMaterial')
            nt.links.new(bsdf.outputs[0], outn.inputs[0])
        tex = nt.nodes.new('ShaderNodeTexImage')
        tex.image = bpy.data.images.load(os.path.join(outd, n + '.png'))
        nt.links.new(tex.outputs['Color'], bsdf.inputs['Base Color'])
        nt.nodes.active = tex
        me.materials.append(m)
        texs[n] = tex
    me.polygons.foreach_set('material_index', idx)
    for u in list(me.uv_layers):
        me.uv_layers.remove(u)
    uvl = me.uv_layers.new(name='proj')
    lv = np.empty(nl, np.int32); me.loops.foreach_get('vertex_index', lv)
    ls = np.empty(npoly, np.int32); me.polygons.foreach_get('loop_start', ls)
    lt = np.empty(npoly, np.int32); me.polygons.foreach_get('loop_total', lt)
    lp = np.repeat(np.arange(npoly, dtype=np.int32), lt)
    order = np.argsort(np.repeat(ls, lt) + (np.arange(nl) - np.repeat(np.cumsum(lt) - lt, lt)), kind='stable')
    lp2 = np.empty(nl, np.int32); lp2[order] = lp
    lp = lp2
    p = wco[lv]; view = idx[lp]
    Wc = float(info['crop_w']); Hc = float(info['crop_h'])
    zt = (zmax - p[:, 2]) / Hh
    u = np.zeros(nl, np.float32); v = np.zeros(nl, np.float32)
    for k, n in enumerate(['front', 'side', 'back']):
        s = view == k
        bx0, by0, bx1, by1 = info['views'][n]['bbox']
        if n == 'front':
            t = (p[s, 0] - xmin) / (xmax - xmin)
        elif n == 'back':
            t = (xmax - p[s, 0]) / (xmax - xmin)
        else:
            t = (p[s, 1] - ymin) / (ymax - ymin)
        u[s] = (bx0 + t * (bx1 - bx0)) / Wc
        v[s] = 1.0 - (by0 + zt[s] * (by1 - by0)) / Hc
    uvl.data.foreach_set('uv', np.stack([u, v], 1).astype(np.float32).ravel())
    me.uv_layers.active = uvl
    uvl.active_render = True
    me.update()
    frac = [float((idx == k).mean()) for k in range(3)]
    out('faces %d / share front %.2f side %.2f back %.2f / hidden front-facing %d back-facing %d' % (npoly, frac[0], frac[1], frac[2], hidF, hidB))
    hv_mask = pc[:, 2] > zmax - 0.16 * Hh
    out('head faces %d / share front %.2f side %.2f back %.2f' % (int(hv_mask.sum()), float((idx[hv_mask] == 0).mean()), float((idx[hv_mask] == 1).mean()), float((idx[hv_mask] == 2).mean())))
    sc.render.engine = 'BLENDER_WORKBENCH'
    sh = sc.display.shading; sh.light = 'STUDIO'; sh.color_type = 'TEXTURE'
    sc.render.resolution_x = 384; sc.render.resolution_y = 384; sc.render.resolution_percentage = 100
    sc.render.film_transparent = False
    sc.render.image_settings.file_format = 'PNG'
    try:
        sc.view_settings.view_transform = 'Standard'
    except Exception:
        pass
    cells = os.path.join(outd, 'cells'); os.makedirs(cells, exist_ok=True)
    camd = bpy.data.cameras.new('t17cam'); camd.type = 'ORTHO'; camd.clip_start = 0.01; camd.clip_end = 20
    cam = bpy.data.objects.new('t17cam', camd); sc.collection.objects.link(cam); sc.camera = cam
    cx = float((xmin + xmax) / 2); cy = float((ymin + ymax) / 2); cz = float((zmin + zmax) / 2)
    def shoot(name, yaw, px, py, pz, scale):
        a = math.radians(yaw); d = 4.0
        cam.location = (px + d * math.sin(a), py - d * math.cos(a), pz)
        cam.rotation_euler = (math.radians(90), 0.0, a)
        camd.ortho_scale = scale
        q = os.path.join(cells, name + '.png'); sc.render.filepath = q
        bpy.ops.render.render(write_still=True)
        return q
    hv = wco[wco[:, 2] > zmax - 0.16 * Hh]
    fcx = float(hv[:, 0].mean()); fcy = float(hv[:, 1].mean()); fcz = float(zmax - 0.075 * Hh); fsc = float(0.2 * Hh)
    rows = [[], [], [], []]
    for yaw in (0, 90, 180, 45):
        rows[0].append(shoot('body_%03d' % yaw, yaw, cx, cy, cz, float(Hh * 1.12)))
    for ri, yaw in ((1, 0), (2, 30), (3, 60)):
        rows[ri].append(shoot('face_open_%03d' % yaw, yaw, fcx, fcy, fcz, fsc))
    for k, q in enumerate(closed_paths):
        texs['front'].image = bpy.data.images.load(q)
        for ri, yaw in ((1, 0), (2, 30), (3, 60)):
            rows[ri].append(shoot('face_closed%d_%03d' % (k, yaw), yaw, fcx, fcy, fcz, fsc))
    gap = 4; cs = 384; ncol = max(len(r) for r in rows); nrow = len(rows)
    G = np.full((nrow * cs + (nrow - 1) * gap, ncol * cs + (ncol - 1) * gap, 4), 0.16, np.float32); G[..., 3] = 1
    for ri, r in enumerate(rows):
        for ci, q in enumerate(r):
            a = load_np(q)
            G[ri * (cs + gap):ri * (cs + gap) + cs, ci * (cs + gap):ci * (cs + gap) + cs] = a[:cs, :cs]
    save_np(G, os.path.join(outd, 'grid.png'))
    out('grid saved')

try:
    argv = sys.argv[sys.argv.index('--') + 1:]
    if argv[0] == 'prep':
        prep(argv[1], argv[2])
    elif argv[0] == 'render':
        render(argv[1], argv[2], argv[3], float(argv[4]), argv[5:])
    else:
        raise Stop('unknown mode')
    print('T17DONE', flush=True)
except Stop as e:
    print('T17ERR ' + str(e), flush=True)
except Exception:
    print('T17ERR ' + traceback.format_exc().replace('\n', ' | '), flush=True)