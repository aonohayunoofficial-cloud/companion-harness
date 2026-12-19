import bpy, sys, math, json
from mathutils import Vector
a = sys.argv[sys.argv.index('--') + 1:]
glb, prefix = a[0], a[1]
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o, do_unlink=True)
bpy.ops.import_scene.gltf(filepath=glb)
sc = bpy.context.scene
objs = [o for o in sc.objects if o.type == 'MESH']
vs = [o.matrix_world @ v.co for o in objs for v in o.data.vertices]
mn = Vector((min(p.x for p in vs), min(p.y for p in vs), min(p.z for p in vs)))
mx = Vector((max(p.x for p in vs), max(p.y for p in vs), max(p.z for p in vs)))
size = mx - mn
ctr = (mn + mx) / 2
h = size.z
def band(lo, hi):
    ys = [p.y for p in vs if mn.z + lo * h <= p.z <= mn.z + hi * h]
    return (min(ys), max(ys)) if ys else (0.0, 0.0)
b = band(0.42, 0.56)
c = band(0.66, 0.76)
st = {'objects': len(objs), 'verts': len(vs), 'faces': sum(len(o.data.polygons) for o in objs),
      'size_xyz': [round(v, 4) for v in size],
      'belly_depth': round(b[1] - b[0], 4), 'chest_depth': round(c[1] - c[0], 4), 'belly_fwd': round(c[0] - b[0], 4)}
print('T17STAT ' + json.dumps(st))
sc.render.engine = 'BLENDER_WORKBENCH'
sc.render.resolution_x = 384
sc.render.resolution_y = 384
sc.display.shading.light = 'STUDIO'
sc.display.shading.color_type = 'SINGLE'
if sc.world is None:
    sc.world = bpy.data.worlds.new('t17')
sc.world.color = (1, 1, 1)
cd = bpy.data.cameras.new('t17')
cd.type = 'ORTHO'
cd.ortho_scale = max(size) * 1.1
cam = bpy.data.objects.new('t17', cd)
sc.collection.objects.link(cam)
sc.camera = cam
d = max(size) * 3 + 1
cd.clip_end = d * 3
for ang in (0, 90, 180, 270):
    r = math.radians(ang)
    cam.location = ctr + Vector((math.sin(r) * d, -math.cos(r) * d, 0))
    cam.rotation_euler = (ctr - cam.location).to_track_quat('-Z', 'Y').to_euler()
    sc.render.filepath = '%s_%03d.png' % (prefix, ang)
    bpy.ops.render.render(write_still=True)
print('T17DONE')