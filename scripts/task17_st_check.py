import bpy, sys, math, mathutils
argv = sys.argv[sys.argv.index("--") + 1:]
src, png, tag = argv[0], argv[1], argv[2]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=src)
for o in list(bpy.data.objects):
    if o.name.startswith("glTF_not_exported"):
        bpy.data.objects.remove(o, do_unlink=True)
arms = [o for o in bpy.data.objects if o.type == "ARMATURE"]
meshes = [o for o in bpy.data.objects if o.type == "MESH"]
print("T17STAT %s armatures %d meshes %d" % (tag, len(arms), len(meshes)))
pts = []
for a in arms:
    names = [b.name for b in a.data.bones]
    print("T17STAT %s bones %d vroid_named %d" % (tag, len(names), sum(1 for n in names if n.startswith("J_Bip"))))
    print("T17NAMES %s %s" % (tag, ",".join(names)))
    for b in a.data.bones:
        pts.append(a.matrix_world @ b.head_local)
        if not b.children:
            pts.append(a.matrix_world @ b.tail_local)
lo = mathutils.Vector((1e9, 1e9, 1e9)); hi = mathutils.Vector((-1e9, -1e9, -1e9))
for m in meshes:
    me = m.data
    nv = len(me.vertices)
    zero = sum(1 for v in me.vertices if not any(g.weight > 1e-4 for g in v.groups))
    print("T17STAT %s mesh %s verts %d groups %d noweight %.2f%%" % (tag, m.name, nv, len(m.vertex_groups), 100.0 * zero / max(nv, 1)))
    for v in me.vertices:
        w = m.matrix_world @ v.co
        lo = mathutils.Vector(map(min, lo, w)); hi = mathutils.Vector(map(max, hi, w))
h = max(hi.z - lo.z, 1e-6); c = (lo + hi) / 2
print("T17STAT %s size x %.3f y %.3f z %.3f" % (tag, hi.x - lo.x, hi.y - lo.y, h))
for m in meshes:
    m.color = (0.85, 0.85, 0.85, 1)
for p in pts:
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.012 * h, location=p, segments=12, ring_count=8)
    bpy.context.active_object.color = (1, 0.1, 0.1, 1)
scn = bpy.context.scene
if scn.world is None:
    scn.world = bpy.data.worlds.new("w")
scn.world.color = (1, 1, 1)
scn.render.engine = "BLENDER_WORKBENCH"
sh = scn.display.shading
sh.light = "STUDIO"; sh.color_type = "OBJECT"; sh.show_xray = True; sh.xray_alpha = 0.35
scn.render.resolution_x = 384; scn.render.resolution_y = 512
cd = bpy.data.cameras.new("c"); cd.type = "ORTHO"; cd.ortho_scale = 1.1 * max(h, hi.x - lo.x, hi.y - lo.y); cd.clip_end = 100 * h
cam = bpy.data.objects.new("c", cd); scn.collection.objects.link(cam); scn.camera = cam
for name, loc, rot in [("front", (c.x, c.y - 10 * h, c.z), (math.radians(90), 0, 0)), ("side", (c.x + 10 * h, c.y, c.z), (math.radians(90), 0, math.radians(90)))]:
    cam.location = loc; cam.rotation_euler = rot
    scn.render.filepath = png.replace(".png", "_%s.png" % name)
    bpy.ops.render.render(write_still=True)
print("T17DONE", tag)