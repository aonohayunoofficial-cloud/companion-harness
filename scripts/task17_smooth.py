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