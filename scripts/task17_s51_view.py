import bpy, sys, os, json, math
from mathutils import Vector
argv = sys.argv[sys.argv.index('--') + 1:]
jobs = json.load(open(argv[0], encoding='utf-8'))
out = argv[1]
os.makedirs(out, exist_ok=True)
def P(s):
    print('T17V ' + s, flush=True)
VIEWS = [('full', 0.0, 0.50, 1.10), ('up35', 35.0, 0.78, 0.46), ('back', 180.0, 0.78, 0.46)]
for job in jobs:
    key = job['key']
    try:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.gltf(filepath=job['glb'])
        ms = [o for o in bpy.context.scene.objects if o.type == 'MESH']
        if not ms:
            P(key + ' ERR nomesh')
            continue
        nv = sum(len(o.data.vertices) for o in ms)
        nf = sum(len(o.data.polygons) for o in ms)
        for o in ms:
            try:
                o.data.shade_smooth()
            except Exception:
                for p in o.data.polygons:
                    p.use_smooth = True
        pts = [o.matrix_world @ Vector(c) for o in ms for c in o.bound_box]
        mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
        mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
        h = mx.z - mn.z
        P('%s verts=%d faces=%d w=%.3f d=%.3f h=%.3f' % (key, nv, nf, mx.x - mn.x, mx.y - mn.y, h))
        sc = bpy.context.scene
        sc.render.engine = 'BLENDER_WORKBENCH'
        sc.display.shading.light = 'STUDIO'
        sc.display.shading.color_type = 'SINGLE'
        sc.display.shading.single_color = (0.8, 0.8, 0.8)
        sc.view_settings.view_transform = 'Standard'
        w = bpy.data.worlds.new('W')
        w.color = (1.0, 1.0, 1.0)
        sc.world = w
        sc.render.resolution_x = 300
        sc.render.resolution_y = 300
        cd = bpy.data.cameras.new('C')
        cd.type = 'ORTHO'
        cd.clip_end = 100.0
        cam = bpy.data.objects.new('C', cd)
        sc.collection.objects.link(cam)
        sc.camera = cam
        cx = (mn.x + mx.x) / 2
        cy = (mn.y + mx.y) / 2
        for name, yaw, zr, sr in VIEWS:
            t = Vector((cx, cy, mn.z + zr * h))
            a = math.radians(yaw)
            d = Vector((-math.sin(a), math.cos(a), 0.0))
            cam.location = t - d * 10.0
            cam.rotation_euler = (math.pi / 2, 0.0, a)
            cd.ortho_scale = sr * h
            sc.render.filepath = os.path.join(out, '%s_%s.png' % (key, name))
            bpy.ops.render.render(write_still=True)
        P(key + ' OK')
    except Exception as e:
        P('%s ERR %s' % (key, type(e).__name__))
P('DONE')