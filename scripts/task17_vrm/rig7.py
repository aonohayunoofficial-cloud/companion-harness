import bpy, sys, os, json, math, traceback
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

OUT, RES = sys.argv[sys.argv.index('--') + 1:][:2]
LOG = []

def log(k, v):
    s = k + ' ' + (v if isinstance(v, str) else json.dumps(v, ensure_ascii=False))
    LOG.append(s)
    print(s, flush=True)
    with open(RES, 'w', encoding='utf-8') as f:
        f.write('\n'.join(LOG) + '\n')

def ev(o):
    dg = bpy.context.evaluated_depsgraph_get()
    oe = o.evaluated_get(dg)
    me = oe.to_mesh()
    V = np.empty(len(me.vertices) * 3, np.float32)
    me.vertices.foreach_get('co', V)
    me.calc_loop_triangles()
    T = np.empty(len(me.loop_triangles) * 3, np.int32)
    me.loop_triangles.foreach_get('vertices', T)
    W = np.array(oe.matrix_world, dtype=float)
    V = V.reshape(-1, 3).astype(float) @ W[:3, :3].T + W[:3, 3]
    oe.to_mesh_clear()
    return V, T.reshape(-1, 3)

def tree(parts):
    VV, TT, k = [], [], 0
    for V, T in parts:
        VV.append(V)
        TT.append(T + k)
        k += len(V)
    return BVHTree.FromPolygons(np.vstack(VV).tolist(), np.vstack(TT).tolist(), all_triangles=True)

def smooth(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)

def wrap(a):
    return (a + 180.0) % 360.0 - 180.0

SOFT = ['h15_bangs', 'h15_side', 'h15_under', 'h15_sweep', 'h15_cap']
RIGID = ['h15_braid', 'h15_clip', 'h15_skinpatch']
CX, CY = 0.0, -0.028
ZT = [-180, -110, -80, -50, -25, 25, 50, 80, 110, 180]
ZV = [1.450, 1.450, 1.465, 1.500, 1.510, 1.505, 1.475, 1.450, 1.450, 1.450]
CENTERS = [-145, -110, -80, -50, -25, 0, 25, 50, 80, 110, 145, 180]

import copy, shutil, struct

def main():
    SPR, VRM, TEX = sys.argv[sys.argv.index('--') + 3:][:3]
    sc = bpy.context.scene
    ob = bpy.data.objects
    arm = ob['Armature']
    hair = [ob[n] for n in SOFT + RIGID]
    aw = arm.matrix_world.copy()
    with open(SPR, encoding='utf-8') as f:
        sp = json.load(f)

    def hp(n):
        return aw @ arm.data.bones[n].head_local

    def about(p, q):
        return Matrix.Translation(p) @ q.to_matrix().to_4x4() @ Matrix.Translation(-p)

    HEAD = 'J_Bip_C_Head'
    F = {HEAD: Matrix.Identity(4)}
    chains = []
    for c in sp['chains']:
        names = list(c['target_dirs'])
        seq = names + [names[0].rsplit('_', 1)[0] + '_end']
        M = Matrix.Identity(4)
        js, par = [], HEAD
        for a, b in zip(seq[:-1], seq[1:]):
            h, t = hp(a), hp(b)
            q = Vector(c['target_dirs'][a]).normalized().rotation_difference((t - h).normalized())
            M = about(h, q) @ M
            F[a] = M.copy()
            iv = M.inverted()
            js.append({'n': a, 'par': par, 'hb': iv @ h, 'tb': iv @ t, 't': t.copy(), 'end': b})
            par = a
        chains.append((c, js))
    JN = [HEAD] + [j['n'] for _c, js in chains for j in js]
    log('CHAINS', {'n': len(chains), 'joints': len(JN) - 1})

    # ---- renders
    S = 600
    VIEWS = [0, 315, 225]
    ctr = Vector((0, -0.025, 1.47))
    big = np.ones((S * 3, S * 3, 4), np.float32)

    def setup():
        s = bpy.context.scene
        cd = bpy.data.cameras.new('rigcam')
        cam = bpy.data.objects.new('rigcam', cd)
        s.collection.objects.link(cam)
        cd.type = 'ORTHO'
        cd.ortho_scale = 0.42
        cd.clip_start = 0.01
        cd.clip_end = 10
        s.camera = cam
        r = s.render
        r.engine = 'BLENDER_EEVEE'
        r.film_transparent = True
        r.resolution_x = S
        r.resolution_y = S
        r.resolution_percentage = 100
        r.use_border = False
        try:
            r.image_settings.media_type = 'IMAGE'
        except Exception:
            pass
        r.image_settings.file_format = 'PNG'
        r.image_settings.color_mode = 'RGBA'
        s.view_settings.view_transform = 'Standard'
        return cam

    def shoot(cam, col, nm):
        for row, y in enumerate(VIEWS):
            a = math.radians(y)
            d = Vector((-math.sin(a), math.cos(a), 0))
            cam.location = ctr + d * 2.0
            cam.rotation_mode = 'QUATERNION'
            cam.rotation_quaternion = (-d).to_track_quat('-Z', 'Y')
            fp = os.path.join(OUT, '%s_%03d.png' % (nm, y))
            bpy.context.scene.render.filepath = fp
            bpy.ops.render.render(write_still=True)
            im = bpy.data.images.load(fp)
            px = np.empty(S * S * 4, np.float32)
            im.pixels.foreach_get(px)
            bpy.data.images.remove(im)
            px = px.reshape(S, S, 4)
            al = px[..., 3:4].copy()
            px[..., :3] = px[..., :3] * al + 0.8 * (1 - al)
            px[..., 3] = 1
            y0 = (2 - row) * S
            big[y0:y0 + S, col * S:(col + 1) * S] = px
        log('RENDERED', nm)

    shoot(setup(), 0, 'approved')

    # ---- read the source VRM
    raw = open(VRM, 'rb').read()
    if raw[:4] != b'glTF':
        raise RuntimeError('not a glb')
    jl = struct.unpack('<I', raw[12:16])[0]
    J = json.loads(raw[20:20 + jl])
    b0 = 20 + jl
    bl_ = struct.unpack('<I', raw[b0:b0 + 4])[0]
    BIN = raw[b0 + 8:b0 + 8 + bl_]
    VX = J['extensions']['VRM']
    views = []
    for v in J['bufferViews']:
        o0 = v.get('byteOffset', 0)
        views.append((BIN[o0:o0 + v['byteLength']], {k: v[k] for k in ('byteStride', 'target') if k in v}))
    acc = J['accessors']

    def read3(i):
        a = acc[i]
        if a['componentType'] != 5126 or a['type'] != 'VEC3' or 'sparse' in a or 'bufferView' not in a:
            raise RuntimeError('unexpected accessor %d' % i)
        data, info = views[a['bufferView']]
        st = info.get('byteStride', 12)
        o0 = a.get('byteOffset', 0)
        return np.array([np.frombuffer(data, '<f4', 3, o0 + st * k) for k in range(a['count'])], dtype=float)

    def add_acc(x, ct, ty, target=None, mm=False):
        x = np.ascontiguousarray(x, dtype={5126: '<f4', 5123: '<u2', 5125: '<u4'}[ct])
        views.append((x.tobytes(), {'target': target} if target else {}))
        a = {'bufferView': len(views) - 1, 'byteOffset': 0, 'componentType': ct, 'count': len(x), 'type': ty}
        if mm:
            a['min'] = [float(v) for v in x.min(axis=0)]
            a['max'] = [float(v) for v in x.max(axis=0)]
        acc.append(a)
        return len(acc) - 1

    def G3(v):
        v = np.asarray(v, dtype=float)
        return np.stack([v[..., 0], v[..., 2], -v[..., 1]], -1)

    nodes = J['nodes']
    byname = {n.get('name'): i for i, n in enumerate(nodes)}
    mnode = {n['name']: n for n in nodes if 'mesh' in n}
    log('SOURCE', {'mesh_nodes': {k: [v['mesh'], v.get('skin')] for k, v in mnode.items()}, 'materials': len(J['materials'])})
    for k in ('Body', 'Face', 'Hair_gen'):
        if k not in mnode:
            raise RuntimeError('mesh node missing: ' + k)
    parent = {c: i for i, n in enumerate(nodes) for c in n.get('children', [])}

    def gpos(i):
        p = np.zeros(3)
        while i is not None:
            n = nodes[i]
            if 'matrix' in n or np.abs(np.array(n.get('rotation', [0, 0, 0, 1])) - [0, 0, 0, 1]).max() > 1e-4 \
                    or np.abs(np.array(n.get('scale', [1, 1, 1])) - 1).max() > 1e-4:
                raise RuntimeError('node is not normalised: %s' % n.get('name'))
            p += np.array(n.get('translation', [0, 0, 0]), dtype=float)
            i = parent.get(i)
        return p

    e = float(np.linalg.norm(gpos(byname[HEAD]) - G3(hp(HEAD)))) * 1000
    log('HEAD_NODE_DIFF_mm', round(e, 4))
    if e > 0.1:
        raise RuntimeError('head node does not match')

    # ---- bones
    pool = [i for i, n in enumerate(nodes) if str(n.get('name', '')).startswith('HairGen_')]
    ps = set(pool)
    for n in nodes:
        if 'children' in n:
            n['children'] = [c for c in n['children'] if c not in ps]
            if not n['children']:
                del n['children']
    nid = {HEAD: byname[HEAD]}
    npos = {HEAD: hp(HEAD)}

    def new_node(name, pos, par):
        if pool:
            i = pool.pop(0)
        else:
            nodes.append({})
            i = len(nodes) - 1
        nodes[i] = {'name': name, 'translation': [float(v) for v in G3(pos - npos[par])]}
        nodes[nid[par]].setdefault('children', []).append(i)
        nid[name] = i
        npos[name] = pos.copy()

    for _c, js in chains:
        for j in js:
            new_node(j['n'], j['hb'], j['par'])
        new_node(js[-1]['end'], js[-1]['tb'], js[-1]['n'])
    log('NODES', {'total': len(nodes), 'old_hair_nodes_left': len(pool)})

    # ---- materials
    mats, props = J['materials'], VX['materialProperties']
    mi = {m['name']: i for i, m in enumerate(mats)}
    T_HAIR = copy.deepcopy(props[mi['N00_000_00_HairBack_00_HAIR']])
    T_FACE = copy.deepcopy(props[mi['N00_000_00_Face_00_SKIN']])
    free = [mi['Hair_gen_MToon'], mi['N00_000_00_HairBack_00_HAIR']]
    for p in J['meshes'][mnode['Face']['mesh']]['primitives']:
        if p.get('material') in free:
            raise RuntimeError('face uses a hair material')

    def scan(x, got):
        if isinstance(x, dict):
            for k, v in x.items():
                if k.lower().endswith('texture') and isinstance(v, dict) and 'index' in v:
                    got.add(v['index'])
                scan(v, got)
        elif isinstance(x, list):
            for v in x:
                scan(v, got)

    used = set()
    for i, m in enumerate(mats):
        if i not in free:
            scan(m, used)
            used.update(props[i].get('textureProperties', {}).values())
    if VX['meta'].get('texture', -1) is not None and VX['meta'].get('texture', -1) >= 0:
        used.add(VX['meta']['texture'])
    ftex = [i for i in range(len(J['textures'])) if i not in used]
    uimg = {J['textures'][i]['source'] for i in used}
    fimg = [i for i in range(len(J['images'])) if i not in uimg]
    samp = J['textures'][0].get('sampler')

    def add_tex(fn):
        im = bpy.data.images.load(os.path.join(TEX, fn))
        im.scale(2048, 2048)
        dst = os.path.join(OUT, fn)
        im.filepath_raw = dst
        im.file_format = 'PNG'
        im.save()
        bpy.data.images.remove(im)
        views.append((open(dst, 'rb').read(), {}))
        img = {'name': 'noel_' + os.path.splitext(fn)[0], 'mimeType': 'image/png', 'bufferView': len(views) - 1}
        if fimg:
            ii = fimg.pop(0)
            J['images'][ii] = img
        else:
            J['images'].append(img)
            ii = len(J['images']) - 1
        t = {'source': ii}
        if samp is not None:
            t['sampler'] = samp
        if ftex:
            ti = ftex.pop(0)
            J['textures'][ti] = t
        else:
            J['textures'].append(t)
            ti = len(J['textures']) - 1
        return ti

    t_lit, t_shd = add_tex('hair_lit.png'), add_tex('hair_shade.png')
    log('TEXTURES', {'lit': t_lit, 'shade': t_shd, 'unused_textures_left': len(ftex), 'unused_images_left': len(fimg)})

    def srgb(c):
        return [float(12.92 * v if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055) for v in c]

    def put_mat(name, lin, shade, tmpl, double, tex=None):
        g = {'name': name, 'alphaMode': 'OPAQUE', 'doubleSided': double,
             'pbrMetallicRoughness': {'baseColorFactor': [float(v) for v in lin] + [1.0], 'metallicFactor': 0.0, 'roughnessFactor': 0.9},
             'extensions': {'KHR_materials_unlit': {}}}
        p = copy.deepcopy(tmpl)
        p['name'] = name
        p['shader'] = 'VRM/MToon'
        p['renderQueue'] = 2000
        p['textureProperties'] = {}
        if tex:
            g['pbrMetallicRoughness']['baseColorTexture'] = {'index': tex[0]}
            p['textureProperties'] = {'_MainTex': tex[0], '_ShadeTexture': tex[1]}
        p.setdefault('floatProperties', {}).update({
            '_BlendMode': 0, '_SrcBlend': 1, '_DstBlend': 0, '_ZWrite': 1, '_AlphaToMask': 0,
            '_CullMode': 0 if double else 2, '_OutlineWidthMode': 0, '_OutlineWidth': 0, '_ShadeShift': 0.0,
            '_ShadeToony': 0.9, '_RimLift': 0, '_RimLightingMix': 0})
        vp = p.setdefault('vectorProperties', {})
        for k in list(vp):
            if k.endswith(('Texture', 'Tex', 'Map', 'Add', 'Mask')):
                vp[k] = [0, 0, 1, 1]
        vp.update({'_Color': srgb(lin) + [1.0], '_ShadeColor': [float(v) for v in shade] + [1.0],
                   '_EmissionColor': [0, 0, 0, 1], '_RimColor': [0, 0, 0, 1]})
        p['keywordMap'] = {}
        p['tagMap'] = {'RenderType': 'Opaque'}
        if free:
            i = free.pop(0)
            mats[i], props[i] = g, p
        else:
            mats.append(g)
            props.append(p)
            i = len(mats) - 1
        return i

    def flat(name):
        for n in bpy.data.materials[name].node_tree.nodes:
            if n.bl_idname == 'ShaderNodeEmission':
                return [float(v) for v in n.inputs['Color'].default_value][:3]
        raise RuntimeError('no colour in ' + name)

    skin_shade = T_FACE.get('vectorProperties', {}).get('_ShadeColor', [0.9, 0.8, 0.8, 1])[:3]
    ln, cl, sk, na, sk2 = (flat(n) for n in ('h9_line', 'h9_line.001', 'h9_line.004', 'h9_line.002', 'h9_line.003'))
    M_HAIR = put_mat('Noel_Hair', [1, 1, 1], [1, 1, 1], T_HAIR, True, (t_lit, t_shd))
    M_LINE = put_mat('Noel_HairLine', ln, srgb(ln), T_HAIR, False)
    M_CLIP = put_mat('Noel_Clip', cl, [v * 0.85 for v in srgb(cl)], T_HAIR, True)
    M_SKIN = put_mat('Noel_EarBack', sk, [a * b for a, b in zip(srgb(sk), skin_shade)], T_FACE, True)
    new_body = {'h9_line.002': put_mat('Noel_Nape', na, [v * 0.9 for v in srgb(na)], T_HAIR, True),
                'h9_line.003': put_mat('Noel_BodySkin', sk2, [a * b for a, b in zip(srgb(sk2), skin_shade)], T_FACE, True)}

    # ---- mesh helpers
    def corner_data(o, me):
        me.calc_loop_triangles()
        nt = len(me.loop_triangles)
        tl = np.empty(nt * 3, np.int32)
        me.loop_triangles.foreach_get('loops', tl)
        tv = np.empty(nt * 3, np.int32)
        me.loop_triangles.foreach_get('vertices', tv)
        tm = np.empty(nt, np.int32)
        me.loop_triangles.foreach_get('material_index', tm)
        V = np.empty(len(me.vertices) * 3, np.float32)
        me.vertices.foreach_get('co', V)
        W = np.array(o.matrix_world, dtype=float)
        V = V.reshape(-1, 3).astype(float) @ W[:3, :3].T + W[:3, 3]
        uv = np.zeros((len(me.loops), 2), np.float32)
        if len(me.uv_layers):
            u = np.empty(len(me.loops) * 2, np.float32)
            me.uv_layers['UVMap'].data.foreach_get('uv', u)
            uv = u.reshape(-1, 2)
        return V, tl.reshape(-1, 3), tv.reshape(-1, 3), tm, uv

    def top4(o, me, index):
        n = len(me.vertices)
        J4, W4 = np.zeros((n, 4), np.uint16), np.zeros((n, 4))
        nm = [g.name for g in o.vertex_groups]
        for v in me.vertices:
            w = sorted(((g.weight, index[nm[g.group]]) for g in v.groups if nm[g.group] in index and g.weight > 1e-6), reverse=True)[:4]
            if not w:
                raise RuntimeError('vertex without weight in ' + o.name)
            t = sum(x[0] for x in w)
            for k, (a, b) in enumerate(w):
                J4[v.index, k] = b
                W4[v.index, k] = a / t
        return J4, W4

    stats = {}

    def prim(name, vi, V, N, U, J4, W4, mat):
        key = np.c_[vi, np.round(N * 1e4), np.round(U * 1e6)]
        _u, idx, inv = np.unique(key, axis=0, return_index=True, return_inverse=True)
        inv = inv.reshape(-1)
        n = len(idx)
        s = vi[idx]
        at = {'POSITION': add_acc(G3(V[s]), 5126, 'VEC3', 34962, True),
              'NORMAL': add_acc(G3(N[idx]), 5126, 'VEC3', 34962),
              'TEXCOORD_0': add_acc(np.c_[U[idx, 0], 1 - U[idx, 1]], 5126, 'VEC2', 34962),
              'JOINTS_0': add_acc(J4[s], 5123, 'VEC4', 34962),
              'WEIGHTS_0': add_acc(W4[s], 5126, 'VEC4', 34962)}
        stats[name] = {'verts': n, 'tris': len(inv) // 3}
        return {'attributes': at, 'indices': add_acc(inv, 5123 if n < 65535 else 5125, 'SCALAR', 34963), 'material': mat, 'mode': 4}

    def unit(x):
        return x / np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-9)

    # ---- body
    bo = ob['Body']
    me = bo.data
    V, tl, tv, tm, uv = corner_data(bo, me)
    cn = np.empty(len(me.loops) * 3, np.float32)
    me.corner_normals.foreach_get('vector', cn)
    cn = unit(cn.reshape(-1, 3).astype(float))
    bskin = J['skins'][mnode['Body']['skin']]
    J4, W4 = top4(bo, me, {nodes[n]['name']: k for k, n in enumerate(bskin['joints'])})
    pr = []
    for k, m in enumerate(me.materials):
        if m.name == 'h15_hide':
            stats['Body hidden tris'] = int((tm == k).sum())
            continue
        s = tm == k
        if not s.any():
            continue
        l = tl[s].ravel()
        pr.append(prim('Body ' + m.name, tv[s].ravel(), V, cn[l], uv[l], J4, W4, new_body[m.name] if m.name in new_body else mi[m.name]))
    bm = J['meshes'][mnode['Body']['mesh']]
    if any(p.get('targets') for p in bm['primitives']):
        raise RuntimeError('body has morph targets')
    bm['primitives'] = pr

    # ---- face: only moved points
    fo = ob['Face']
    FV = np.empty(len(fo.data.vertices) * 3, np.float32)
    fo.data.vertices.foreach_get('co', FV)
    W = np.array(fo.matrix_world, dtype=float)
    FV = G3(FV.reshape(-1, 3).astype(float) @ W[:3, :3].T + W[:3, 3])
    from mathutils.kdtree import KDTree
    fp = J['meshes'][mnode['Face']['mesh']]['primitives']
    old_ = {i: read3(i) for i in {p['attributes']['POSITION'] for p in fp}}

    def kd(X):
        t = KDTree(len(X))
        for i, x in enumerate(X):
            t.insert(x, i)
        t.balance()
        return t

    kb, kg = kd(FV), kd(np.vstack(list(old_.values())))
    lone = [i for i, x in enumerate(FV) if kg.find(x)[2] > 2e-5]
    moved, far = 0, 0.0
    kl = kd(FV[lone]) if lone else None
    for i, X in old_.items():
        ch = 0
        for k, x in enumerate(X):
            if kb.find(x)[2] > 2e-5 and kl is not None:
                co, _i, d = kl.find(x)
                if d < 0.006:
                    X[k] = co
                    ch += 1
                    far = max(far, d)
        if ch:
            a = add_acc(X, 5126, 'VEC3', 34962, True)
            for p in fp:
                if p['attributes']['POSITION'] == i:
                    p['attributes']['POSITION'] = a
            moved += ch
    log('FACE', {'moved_in_blend': len(lone), 'moved_in_vrm': moved, 'max_mm': round(far * 1000, 2)})
    if len(lone) > 300:
        raise RuntimeError('face does not match the source VRM')

    # ---- hair
    for o in hair:
        for m in o.modifiers:
            if m.name in ('sub', 'solid'):
                m.show_viewport = False
                m.show_render = False
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    index = {n: k for k, n in enumerate(JN)}
    FM = np.stack([np.array(F[n].inverted().inverted(), dtype=float) for n in JN])
    hp_, light = [], []
    for o in hair:
        oe = o.evaluated_get(dg)
        me = oe.to_mesh(preserve_all_data_layers=True, depsgraph=dg)
        V, tl, tv, tm, uv = corner_data(o, me)
        light.append((V, tv.copy()))
        N = np.empty(len(me.vertices) * 3, np.float32)
        me.vertices.foreach_get('normal', N)
        N = unit(N.reshape(-1, 3).astype(float))
        J4, W4 = top4(o, me, index)
        lw = np.zeros(len(V))
        gi = o.vertex_groups['ln'].index if 'ln' in o.vertex_groups else -1
        for v in me.vertices:
            for g in v.groups:
                if g.group == gi:
                    lw[v.index] = g.weight
        if 'bn' in me.attributes:
            bn = np.empty(len(V) * 3, np.float32)
            me.attributes['bn'].data.foreach_get('vector', bn)
            N = unit(N * 0.2 + bn.reshape(-1, 3))
        oe.to_mesh_clear()
        B = np.einsum('nk,nkij->nij', W4, FM[J4])
        VB = np.linalg.solve(B, np.c_[V, np.ones(len(V))][:, :, None])[:, :3, 0]
        NB = unit(np.linalg.solve(B[:, :3, :3], N[:, :, None])[:, :, 0])
        mn = [s.material.name for s in o.material_slots]
        for k in sorted(set(tm.tolist())):
            s = tm == k
            name = mn[min(k, len(mn) - 1)]
            if name == 'h9_line':
                s = s & (lw[tv].max(axis=1) > 0.01)
            if not s.any():
                continue
            m = {'h9_outer': M_HAIR, 'h9_braid': M_HAIR, 'h9_line': M_LINE, 'h9_line.001': M_CLIP, 'h9_line.004': M_SKIN}[name]
            hp_.append((m, o.name + ' ' + name, tv[s].ravel(), VB, NB, uv[tl[s].ravel()], J4, W4))
    hm = {'name': 'Noel_Hair', 'primitives': []}
    for m in (M_HAIR, M_LINE, M_CLIP, M_SKIN):
        q = [x for x in hp_ if x[0] == m]
        if not q:
            raise RuntimeError('no faces for material %d' % m)
        off, vi, u = 0, [], []
        for x in q:
            vi.append(x[2] + off)
            off += len(x[3])
        vi = np.concatenate(vi)
        hm['primitives'].append(prim('Hair ' + mats[m]['name'], vi, np.vstack([x[3] for x in q]), np.vstack([x[4] for x in q])[vi],
                                     np.vstack([x[5] for x in q]), np.vstack([x[6] for x in q]), np.vstack([x[7] for x in q]), m))
    hn = mnode['Hair_gen']
    J['meshes'][hn['mesh']] = hm
    hn['name'] = 'Noel_Hair'
    ibm = np.tile(np.eye(4), (len(JN), 1, 1))
    for k, n in enumerate(JN):
        ibm[k, 3, :3] = -G3(npos[n])
    J['skins'].append({'joints': [nid[n] for n in JN], 'inverseBindMatrices': add_acc(ibm.reshape(-1, 16), 5126, 'MAT4')})
    olds = hn['skin']
    if any(n.get('skin') == olds for n in nodes if n is not hn):
        hn['skin'] = len(J['skins']) - 1
    else:
        J['skins'][olds] = J['skins'].pop()
    rn = {i: n for n, i in nid.items() if n != HEAD}
    fixed = {}
    for k_, s in enumerate(J['skins']):
        if k_ == hn['skin'] or 'inverseBindMatrices' not in s:
            continue
        at = [k for k, i in enumerate(s['joints']) if i in rn]
        if not at:
            continue
        a = acc[s['inverseBindMatrices']]
        if a['componentType'] != 5126 or a['type'] != 'MAT4' or 'sparse' in a or 'bufferView' not in a:
            raise RuntimeError('unexpected bind matrices in skin %d' % k_)
        data, info = views[a['bufferView']]
        st_ = info.get('byteStride', 64)
        o0 = a.get('byteOffset', 0)
        X = np.array([np.frombuffer(data, '<f4', 16, o0 + st_ * k) for k in range(a['count'])], dtype=float)
        for k in at:
            m = np.eye(4)
            m[3, :3] = -G3(npos[rn[s['joints'][k]]])
            X[k] = m.ravel()
        s['inverseBindMatrices'] = add_acc(X, 5126, 'MAT4')
        fixed[str(k_)] = len(at)
    log('BIND_FIX', fixed)
    log('MESH', stats)

    # ---- springs
    sa = VX['secondaryAnimation']
    sa['boneGroups'] = [g for g in sa['boneGroups'] if not str(g.get('comment', '')).startswith('HairGen')]
    inuse = {c for g in sa['boneGroups'] for c in g.get('colliderGroups', [])}
    ids = []
    for bn in (HEAD, 'J_Bip_C_Neck', 'J_Bip_C_UpperChest'):
        cs = []
        for c in sp['colliders']:
            if c['bone'] == bn:
                d = Vector(c['pos']) - hp(bn)
                cs.append({'offset': {'x': d.x, 'y': d.z, 'z': d.y}, 'radius': c['r']})
        if not cs:
            continue
        g = {'node': byname[bn], 'colliders': cs}
        at = [i for i, q in enumerate(sa['colliderGroups']) if q['node'] == byname[bn] and i not in inuse]
        if at:
            sa['colliderGroups'][at[0]] = g
            ids.append(at[0])
        else:
            sa['colliderGroups'].append(g)
            ids.append(len(sa['colliderGroups']) - 1)
    for c, js in chains:
        sa['boneGroups'].append({'comment': c['root'].rsplit('_', 1)[0], 'stiffiness': c['stiffness'], 'gravityPower': c['gravity'],
                                 'gravityDir': {'x': 0.0, 'y': -1.0, 'z': 0.0}, 'dragForce': c['drag'], 'center': -1,
                                 'hitRadius': sp['hit'], 'bones': [nid[c['root']]], 'colliderGroups': ids})
    log('SPRING', {'groups': len(sa['boneGroups']), 'collider_groups': ids,
                   'colliders': sum(len(sa['colliderGroups'][i]['colliders']) for i in ids)})

    # ---- compact and write
    ua = set()
    for m in J['meshes']:
        for p in m['primitives']:
            ua.update(p['attributes'].values())
            if 'indices' in p:
                ua.add(p['indices'])
            for t in p.get('targets', []):
                ua.update(t.values())
    for s in J['skins']:
        if 'inverseBindMatrices' in s:
            ua.add(s['inverseBindMatrices'])
    for an in J.get('animations', []):
        for s in an['samplers']:
            ua.update((s['input'], s['output']))
    am = {o_: i for i, o_ in enumerate(sorted(ua))}
    J['accessors'] = [acc[i] for i in sorted(ua)]
    for m in J['meshes']:
        for p in m['primitives']:
            p['attributes'] = {k: am[v] for k, v in p['attributes'].items()}
            if 'indices' in p:
                p['indices'] = am[p['indices']]
            if 'targets' in p:
                p['targets'] = [{k: am[v] for k, v in t.items()} for t in p['targets']]
    for s in J['skins']:
        if 'inverseBindMatrices' in s:
            s['inverseBindMatrices'] = am[s['inverseBindMatrices']]
    for an in J.get('animations', []):
        for s in an['samplers']:
            s['input'], s['output'] = am[s['input']], am[s['output']]
    holders = [a for a in J['accessors'] if 'bufferView' in a] + [i for i in J['images'] if 'bufferView' in i]
    for a in J['accessors']:
        if 'sparse' in a:
            holders += [a['sparse']['indices'], a['sparse']['values']]
    vm, blob, J['bufferViews'] = {}, bytearray(), []
    for h in holders:
        i = h['bufferView']
        if i not in vm:
            blob += b'\0' * (-len(blob) % 4)
            data, info = views[i]
            vm[i] = len(J['bufferViews'])
            J['bufferViews'].append(dict(buffer=0, byteOffset=len(blob), byteLength=len(data), **info))
            blob += data
        h['bufferView'] = vm[i]
    blob += b'\0' * (-len(blob) % 4)
    J['buffers'] = [{'byteLength': len(blob)}]
    js_ = json.dumps(J, separators=(',', ':'), ensure_ascii=False, allow_nan=False).encode('utf-8')
    js_ += b' ' * (-len(js_) % 4)
    dst = os.path.join(OUT, 'noel_hair_r7.vrm')
    with open(dst, 'wb') as f:
        f.write(struct.pack('<III', 0x46546C67, 2, 28 + len(js_) + len(blob)))
        f.write(struct.pack('<II', len(js_), 0x4E4F534A) + js_)
        f.write(struct.pack('<II', len(blob), 0x004E4942) + bytes(blob))
    log('WROTE', {'path': dst, 'MB': round(os.path.getsize(dst) / 1e6, 1), 'materials': len(mats), 'props': len(props)})
    if len(mats) != len(props):
        raise RuntimeError('material count mismatch')

    # ---- read it back
    loc = {}
    for _c, js in chains:
        for j in js:
            loc[j['n']] = (F[j['par']].to_3x3().inverted() @ F[j['n']].to_3x3()).copy()
    ends = [(j['n'], j['tb'].copy(), j['t'].copy()) for _c, js in chains for j in js]
    glb = os.path.join(OUT, 'check.glb')
    shutil.copyfile(dst, glb)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=glb)
    os.remove(glb)
    objs = list(bpy.data.objects)
    log('REIMPORT', {o.name: len(o.data.vertices) for o in objs if o.type == 'MESH'})
    for o in objs:
        if o.name.startswith('Icosphere'):
            o.hide_render = True
    a2 = [o for o in objs if o.type == 'ARMATURE'][0]
    h2 = [o for o in objs if o.type == 'MESH' and o.name.startswith('Noel_Hair')][0]
    cam = setup()
    bpy.context.view_layer.update()
    shoot(cam, 2, 'vrm_unsettled')
    A3 = a2.matrix_world.to_3x3().normalized()
    for n, R in loc.items():
        pb = a2.pose.bones[n]
        M = pb.bone.matrix_local.to_3x3()
        pb.matrix_basis = (M.inverted() @ (A3.inverted() @ R @ A3) @ M).to_4x4()
    bpy.context.view_layer.update()
    w2 = a2.matrix_world.copy()
    er = 0.0
    for n, tb_, t in ends:
        D = w2 @ a2.pose.bones[n].matrix @ a2.data.bones[n].matrix_local.inverted() @ w2.inverted()
        er = max(er, ((D @ tb_) - t).length * 1000)
    tr = tree(light)
    dd = [tr.find_nearest(Vector(p))[3] * 1000 for p in ev(h2)[0]]
    log('SETTLED_DIFF_mm', {'bones': round(er, 4), 'hair_mean': round(float(np.mean(dd)), 4), 'hair_max': round(float(np.max(dd)), 4)})
    shoot(cam, 1, 'vrm_settled')
    im = bpy.data.images.new('sheet', S * 3, S * 3, alpha=True)
    im.pixels.foreach_set(big.ravel())
    im.filepath_raw = os.path.join(OUT, 'sheet_vrm.png')
    im.file_format = 'PNG'
    im.save()
    log('SHEET', im.filepath_raw)
    if er > 0.5 or max(dd) > 0.5:
        raise RuntimeError('settled shape does not match')
    log('DONE', 'ok')

try:
    main()
except Exception:
    log('ERROR', traceback.format_exc())
    raise