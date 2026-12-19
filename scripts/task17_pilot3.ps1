& {
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$Root = 'A:\workspace'
$ts = Get-Date -Format 'yyyyMMdd-HHmmss'
$OutFile = Join-Path $Root "results\task17_pilot3_$ts.txt"
$OutDir = "B:\outputs\3d\pilot3_$ts"
$Blender = 'A:\Blender\blender-5.3.1-windows-x64\blender.exe'
$SrcDir = 'B:\outputs\3d\pilot2c_20261219-175417'
$Tags = '01_s1001', '02_s2002', '03_s3003', '04_s4004', '05_s5005'
$HeightM = '1.55'; $TargetFaces = 40000
$Py = Join-Path $Root 'scripts\task17_rig_test.py'
$Log = New-Object 'System.Collections.Generic.List[string]'
function L([string]$s) { Write-Host $s; $Log.Add($s) }
$t0 = Get-Date
try {
  try { $sb = $MyInvocation.MyCommand.ScriptBlock.ToString(); [IO.File]::WriteAllText((Join-Path $Root 'scripts\task17_pilot3.ps1'), "& {" + $sb + "}", (New-Object Text.UTF8Encoding($true))) } catch { }
  Add-Type -AssemblyName System.Drawing
  L ('# TASK-17 ピロット3 Blender でボーンを入れて動かす {0}' -f $ts)
  L ('入力: {0}\<tag>_v1w.glb / 身長 {1} m / 面 {2} まで減らす / 自動ウェイト ARMATURE_AUTO' -f $SrcDir, $HeightM, $TargetFaces)
  if (-not (Test-Path $Blender)) { throw ('T17: Blender がない: {0}' -f $Blender) }
  foreach ($t in $Tags) { $f = Join-Path $SrcDir ('{0}_v1w.glb' -f $t); if (-not (Test-Path $f)) { throw ('T17: 入力がない: {0}' -f $f) } }
  $pyText = @'
import bpy, bmesh, sys, math, json, traceback
import numpy as np
from mathutils import Vector, Matrix

a = sys.argv[sys.argv.index('--') + 1:]
glb, prefix, height_m, target_faces = a[0], a[1], float(a[2]), int(a[3])
st = {}

def r4(x):
    return round(float(x), 4)

def coords(me):
    co = np.empty(len(me.vertices) * 3, dtype=np.float32)
    me.vertices.foreach_get('co', co)
    return co.reshape(-1, 3).astype(np.float64)

def main():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    bpy.ops.import_scene.gltf(filepath=glb)
    sc = bpy.context.scene
    vl = bpy.context.view_layer
    meshes = [o for o in sc.objects if o.type == 'MESH']
    st['objects_in'] = len(meshes)
    obj = max(meshes, key=lambda o: len(o.data.vertices))
    mw = obj.matrix_world.copy()
    obj.parent = None
    obj.data.transform(mw)
    obj.matrix_world = Matrix.Identity(4)
    for o in list(sc.objects):
        if o is not obj:
            bpy.data.objects.remove(o, do_unlink=True)
    me = obj.data
    st['verts_in'] = len(me.vertices)
    st['faces_in'] = len(me.polygons)

    # 掃除: 重なった頂点をまとめ、1% 未満の浮いた破片を消す
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=1e-6)
    bm.verts.ensure_lookup_table()
    bm.verts.index_update()
    seen = bytearray(len(bm.verts))
    comps = []
    for v in bm.verts:
        if seen[v.index]:
            continue
        seen[v.index] = 1
        stack = [v]
        comp = []
        while stack:
            x = stack.pop()
            comp.append(x)
            for e in x.link_edges:
                y = e.other_vert(x)
                if not seen[y.index]:
                    seen[y.index] = 1
                    stack.append(y)
        comps.append(comp)
    comps.sort(key=len, reverse=True)
    total = len(bm.verts)
    small = [c for c in comps[1:] if len(c) < 0.01 * total]
    st['parts'] = len(comps)
    st['parts_dropped'] = len(small)
    st['parts_dropped_verts'] = sum(len(c) for c in small)
    if small:
        bmesh.ops.delete(bm, geom=[v for c in small for v in c], context='VERTS')
    bm.to_mesh(me)
    bm.free()

    # 面を減らす
    nf = len(me.polygons)
    st['faces_clean'] = nf
    if nf > target_faces:
        mod = obj.modifiers.new('t17dec', 'DECIMATE')
        mod.ratio = target_faces / nf
        dg = bpy.context.evaluated_depsgraph_get()
        newme = bpy.data.meshes.new_from_object(obj.evaluated_get(dg))
        obj.modifiers.remove(mod)
        old = obj.data
        obj.data = newme
        bpy.data.meshes.remove(old)
    me = obj.data

    # 身長に合わせ、足元を z=0 に
    V = coords(me)
    mn = V.min(0)
    mx = V.max(0)
    s = height_m / (mx[2] - mn[2])
    me.transform(Matrix.Scale(s, 4) @ Matrix.Translation(Vector((-(mn[0] + mx[0]) / 2, -(mn[1] + mx[1]) / 2, -mn[2]))))
    V = coords(me)
    H = height_m
    st['verts_out'] = len(me.vertices)
    st['faces_out'] = len(me.polygons)
    st['size_m'] = [r4(x) for x in (V.max(0) - V.min(0))]

    # 関節の位置: 骨格の見本の高さの割合 + 形に合わせて直す（前は -Y、キャラの左は +X）
    X, Y, Z = V[:, 0], V[:, 1], V[:, 2]

    def sel(z, dz, x0, x1):
        return (np.abs(Z - z) < dz) & (X >= x0) & (X <= x1)

    def ymid(m, d):
        return float((Y[m].min() + Y[m].max()) / 2) if m.sum() >= 5 else d

    def xmid(m, d):
        return float((X[m].min() + X[m].max()) / 2) if m.sum() >= 5 else d

    tw = 0.08 * H

    def torso(z):
        return Vector((0.0, ymid(sel(z, 0.015 * H, -tw, tw), 0.0), z))

    def leg(sgn):
        lo, hi = (0.005 * H, 0.3 * H) if sgn > 0 else (-0.3 * H, -0.005 * H)
        zk = 0.26 * H
        za = 0.06 * H
        mk = sel(zk, 0.015 * H, lo, hi)
        ma = sel(za, 0.012 * H, lo, hi)
        xk = xmid(mk, sgn * 0.065 * H)
        xa = xmid(ma, sgn * 0.075 * H)
        knee = Vector((xk, ymid(mk, 0.0), zk))
        ankle = Vector((xa, ymid(ma, 0.0), za))
        mf = (Z < 0.04 * H) & (X >= lo) & (X <= hi)
        ymin = float(Y[mf].min()) if mf.sum() >= 5 else ankle.y - 0.06 * H
        toe = Vector((xa, ankle.y + (ymin - ankle.y) * 0.8, 0.02 * H))
        xh = sgn * min(max(abs(xk) * 0.85, 0.04 * H), 0.09 * H)
        hip = Vector((xh, torso(0.48 * H).y, 0.48 * H))
        return hip, knee, ankle, toe

    def arm(sgn):
        zs = 0.79 * H
        S = Vector((sgn * 0.09 * H, torso(zs).y, zs))
        if sgn > 0:
            m = (X > 0.12 * H) & (Z > 0.30 * H) & (Z < 0.80 * H)
        else:
            m = (X < -0.12 * H) & (Z > 0.30 * H) & (Z < 0.80 * H)
        if m.sum() < 20:
            P = Vector((sgn * 0.23 * H, S.y, 0.47 * H))
        else:
            idx = np.where(m)[0]
            k = idx[np.argsort(-sgn * X[idx])[:40]]
            P = Vector((float(X[k].mean()), float(Y[k].mean()), float(Z[k].mean())))
        W = S + (P - S) * 0.86
        E = S + (W - S) * 0.5
        r = 0.03 * H
        E.y = ymid((np.abs(X - E.x) < r) & (np.abs(Z - E.z) < r), E.y)
        W.y = ymid((np.abs(X - W.x) < r) & (np.abs(Z - W.z) < r), W.y)
        return S, E, W, P

    J = {'hips': torso(0.48 * H), 'spine': torso(0.55 * H), 'chest': torso(0.66 * H), 'neck': torso(0.81 * H), 'head': torso(0.87 * H)}
    top = Vector((0.0, J['head'].y, H))

    ad = bpy.data.armatures.new('t17rig')
    ad.display_type = 'STICK'
    arm_o = bpy.data.objects.new('t17rig', ad)
    sc.collection.objects.link(arm_o)
    for o in sc.objects:
        o.select_set(False)
    vl.objects.active = arm_o
    arm_o.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    eb = ad.edit_bones

    def B(name, h, t, parent=None, conn=False):
        b = eb.new(name)
        b.head = h
        b.tail = t
        if parent:
            b.parent = eb[parent]
            b.use_connect = conn
        return b

    B('Hips', J['hips'], J['spine'])
    B('Spine', J['spine'], J['chest'], 'Hips', True)
    B('Chest', J['chest'], J['neck'], 'Spine', True)
    B('Neck', J['neck'], J['head'], 'Chest', True)
    B('Head', J['head'], top, 'Neck', True)
    st['j'] = {}
    for sgn, sfx in ((1, 'L'), (-1, 'R')):
        S, E, W, P = arm(sgn)
        hip, knee, ankle, toe = leg(sgn)
        B('Shoulder.' + sfx, Vector((sgn * 0.02 * H, S.y, J['neck'].z - 0.01 * H)), S, 'Chest')
        B('UpperArm.' + sfx, S, E, 'Shoulder.' + sfx, True)
        B('LowerArm.' + sfx, E, W, 'UpperArm.' + sfx, True)
        B('Hand.' + sfx, W, P, 'LowerArm.' + sfx, True)
        B('UpperLeg.' + sfx, hip, knee, 'Hips')
        B('LowerLeg.' + sfx, knee, ankle, 'UpperLeg.' + sfx, True)
        B('Foot.' + sfx, ankle, toe, 'LowerLeg.' + sfx, True)
        for nm, p in (('elbow', E), ('wrist', W), ('knee', knee), ('ankle', ankle)):
            st['j'][nm + sfx] = [r4(p.x / H), r4(p.y / H), r4(p.z / H)]
    bpy.ops.object.mode_set(mode='OBJECT')
    st['bones'] = len(ad.bones)

    # 自動ウェイト
    for o in sc.objects:
        o.select_set(False)
    obj.select_set(True)
    arm_o.select_set(True)
    vl.objects.active = arm_o
    bpy.ops.object.parent_set(type='ARMATURE_AUTO')
    names = [b.name for b in ad.bones]
    gi = {g.index: g.name for g in obj.vertex_groups}
    cnt = {n: 0 for n in names}
    zero = 0
    for v in obj.data.vertices:
        tot = 0.0
        for g in v.groups:
            tot += g.weight
            nm = gi.get(g.group)
            if g.weight > 0.1 and nm in cnt:
                cnt[nm] += 1
        if tot < 1e-4:
            zero += 1
    st['zero_weight_verts'] = zero
    st['bones_without_verts'] = [n for n in names if cnt[n] == 0]
    st['bone_verts_min'] = min(cnt.values()) if cnt else 0

    # 描く準備
    sc.render.engine = 'BLENDER_WORKBENCH'
    sc.render.resolution_x = 384
    sc.render.resolution_y = 384
    sh = sc.display.shading
    sh.light = 'STUDIO'
    sh.color_type = 'SINGLE'
    if sc.world is None:
        sc.world = bpy.data.worlds.new('t17')
    sc.world.color = (1, 1, 1)
    cd = bpy.data.cameras.new('t17cam')
    cd.type = 'ORTHO'
    cam = bpy.data.objects.new('t17cam', cd)
    sc.collection.objects.link(cam)
    sc.camera = cam

    def shoot(tag, angs):
        vl.update()
        dg = bpy.context.evaluated_depsgraph_get()
        ev = obj.evaluated_get(dg)
        m = ev.to_mesh()
        P = coords(m)
        ev.to_mesh_clear()
        lo = Vector(P.min(0).tolist())
        hi = Vector(P.max(0).tolist())
        size = hi - lo
        ctr = (lo + hi) / 2
        cd.ortho_scale = max(size) * 1.15
        d = max(size) * 3 + 1
        cd.clip_end = d * 3
        for ang in angs:
            rr = math.radians(ang)
            cam.location = ctr + Vector((math.sin(rr) * d, -math.cos(rr) * d, 0))
            cam.rotation_euler = (ctr - cam.location).to_track_quat('-Z', 'Y').to_euler()
            sc.render.filepath = '%s_%s_%03d.png' % (prefix, tag, ang)
            bpy.ops.render.render(write_still=True)
        return P

    # 休みの姿勢: 体を半透明に、関節を赤い玉で
    spheres = []
    pts = [b.head_local.copy() for b in ad.bones] + [ad.bones[n].tail_local.copy() for n in ('Head', 'Hand.L', 'Hand.R', 'Foot.L', 'Foot.R')]
    for p in pts:
        m = bpy.data.meshes.new('t17j')
        b2 = bmesh.new()
        bmesh.ops.create_uvsphere(b2, u_segments=12, v_segments=8, radius=0.015)
        b2.to_mesh(m)
        b2.free()
        o = bpy.data.objects.new('t17j', m)
        o.location = p
        o.color = (1.0, 0.1, 0.1, 1.0)
        sc.collection.objects.link(o)
        spheres.append(o)
    obj.color = (0.85, 0.85, 0.85, 1.0)
    sh.color_type = 'OBJECT'
    sh.show_xray = True
    sh.xray_alpha = 0.35
    shoot('rest', (0, 90))
    for o in spheres:
        bpy.data.objects.remove(o, do_unlink=True)
    sh.show_xray = False
    sh.color_type = 'SINGLE'
    bpy.ops.wm.save_as_mainfile(filepath=prefix + '_rig.blend', copy=True)

    # ポーズ（世界の軸で回す）
    E2 = np.empty(len(obj.data.edges) * 2, dtype=np.int32)
    obj.data.edges.foreach_get('vertices', E2)
    E2 = E2.reshape(-1, 2)
    R0 = coords(obj.data)
    L0 = np.linalg.norm(R0[E2[:, 1]] - R0[E2[:, 0]], axis=1)

    def rot(bname, axis, deg):
        pb = arm_o.pose.bones[bname]
        M = pb.matrix.copy()
        piv = M.to_translation()
        R = Matrix.Rotation(math.radians(deg), 4, axis)
        pb.matrix = Matrix.Translation(piv) @ R @ Matrix.Translation(-piv) @ M
        vl.update()

    for bname, axis, deg in (('Spine', 'X', 10), ('Head', 'Z', 25),
                             ('UpperArm.L', 'Y', -55), ('LowerArm.L', 'Y', -35),
                             ('UpperArm.R', 'Y', 20), ('LowerArm.R', 'X', -60),
                             ('UpperLeg.R', 'X', -35), ('LowerLeg.R', 'X', 55)):
        rot(bname, axis, deg)
    P1 = shoot('pose', (0, 90, 30))
    L1 = np.linalg.norm(P1[E2[:, 1]] - P1[E2[:, 0]], axis=1)
    ok = L0 > 1e-9
    ratio = L1[ok] / L0[ok]
    st['edges_stretch_2x'] = r4((ratio > 2).mean())
    st['edges_squash_half'] = r4((ratio < 0.5).mean())
    st['edge_ratio_max'] = r4(ratio.max())
    print('T17STAT ' + json.dumps(st))
    print('T17DONE')

try:
    main()
except Exception as e:
    traceback.print_exc()
    print('T17STAT ' + json.dumps(st))
    print('T17ERR ' + type(e).__name__ + ': ' + str(e)[:200])
    sys.exit(1)
'@
  [IO.File]::WriteAllText($Py, $pyText, (New-Object Text.UTF8Encoding($false)))
  New-Item -ItemType Directory -Force $OutDir | Out-Null
  L ''
  L '## 1体ずつ（面: 元→掃除後→減らした後、破片、大きさ m、重みのない頂点、頂点のないボーン、伸び2倍以上の辺の割合、自動判定）'
  $done = @()
  foreach ($t in $Tags) {
    $glb = Join-Path $SrcDir ('{0}_v1w.glb' -f $t)
    $prefix = Join-Path $OutDir $t
    $so = Join-Path $OutDir ('{0}_blender_out.txt' -f $t); $se = Join-Path $OutDir ('{0}_blender_err.txt' -f $t)
    $t1 = Get-Date
    $p = Start-Process -FilePath $Blender -ArgumentList @('-b', '--factory-startup', '--python-exit-code', '1', '-P', $Py, '--', $glb, $prefix, $HeightM, [string]$TargetFaces) -RedirectStandardOutput $so -RedirectStandardError $se -NoNewWindow -PassThru
    if (-not $p.WaitForExit(600000)) { try { $p.Kill() } catch { }; L ('{0}: Blender が 600 秒で終わらない' -f $t); continue }
    $sec = ((Get-Date) - $t1).TotalSeconds
    $outTxt = [string](Get-Content $so -Raw -ErrorAction SilentlyContinue)
    $errTxt = [string](Get-Content $se -Raw -ErrorAction SilentlyContinue)
    $heat = ($outTxt + $errTxt).Contains('Bone Heat')
    $errLine = ([regex]::Match($outTxt, 'T17ERR (.*)')).Groups[1].Value
    $stat = ([regex]::Match($outTxt, 'T17STAT (\{.*\})')).Groups[1].Value
    if (-not $stat) { L ('{0}: Blender から数字が取れない（exit={1}）{2}' -f $t, $p.ExitCode, $errLine); continue }
    $j = $stat | ConvertFrom-Json
    $noBone = @($j.bones_without_verts)
    $zeroPct = 0.0; if ($j.verts_out) { $zeroPct = 100.0 * [double]$j.zero_weight_verts / [double]$j.verts_out }
    $ok = (-not $errLine) -and (-not $heat) -and ($zeroPct -le 0.5) -and ($noBone.Count -eq 0) -and ($null -ne $j.edges_stretch_2x) -and ([double]$j.edges_stretch_2x -lt 0.01)
    L ('{0} {1:N0}s: 面 {2:N0}→{3:N0}→{4:N0}、破片 {5} 個中 {6} 個を消した（{7} 頂点）、大きさ {8}、ボーン {9}' -f $t, $sec, $j.faces_in, $j.faces_clean, $j.faces_out, $j.parts, $j.parts_dropped, $j.parts_dropped_verts, (@($j.size_m) -join ' x '), $j.bones)
    L ('   重みのない頂点 {0}（{1:N2}%）、頂点のないボーン [{2}]、ボーンごとの最少頂点 {3}、Bone Heat の警告 {4}' -f $j.zero_weight_verts, $zeroPct, ($noBone -join ','), $j.bone_verts_min, $(if ($heat) { 'あり' } else { 'なし' }))
    L ('   ポーズ: 伸び2倍以上 {0:P2}、半分以下 {1:P2}、最大 {2} 倍 / 関節(x,z の身長比) ひじL {3} 手首L {4} ひざL {5} 足首L {6}' -f [double]$j.edges_stretch_2x, [double]$j.edges_squash_half, $j.edge_ratio_max, ((@($j.j.elbowL)[0,2]) -join ','), ((@($j.j.wristL)[0,2]) -join ','), ((@($j.j.kneeL)[0,2]) -join ','), ((@($j.j.ankleL)[0,2]) -join ','))
    if ($errLine) { L ('   エラー: {0}' -f $errLine) }
    L ('   自動判定: {0}' -f $(if ($ok) { 'OK' } else { 'NG' }))
    $done += ,$t
  }

  $cell = 192; $lab = 18; $cols = @('rest_000', 'rest_090', 'pose_000', 'pose_090', 'pose_030')
  $cb = New-Object Drawing.Bitmap ($cell * $cols.Count), ([math]::Max(1, $done.Count) * ($cell + $lab))
  $g = [Drawing.Graphics]::FromImage($cb); $g.Clear([Drawing.Color]::FromArgb(110, 110, 110)); $g.InterpolationMode = 'HighQualityBicubic'
  $font = New-Object Drawing.Font 'Segoe UI', 9; $wb = [Drawing.Brushes]::White
  $r = 0
  foreach ($t in $done) {
    $oy = $r * ($cell + $lab)
    $g.DrawString(('{0}: 休み 正面 / 休み 横（赤=関節） | ポーズ 正面 / 横 / 斜め' -f $t), $font, $wb, 2, $oy + 1)
    $c = 0
    foreach ($col in $cols) {
      $f = Join-Path $OutDir ('{0}_{1}.png' -f $t, $col)
      if (Test-Path $f) { $im = [Drawing.Image]::FromFile($f); $g.DrawImage($im, $c * $cell, $oy + $lab, $cell, $cell); $im.Dispose() }
      $c++
    }
    $r++
  }
  $g.Dispose(); $cb.Save((Join-Path $OutDir 'preview.png'), [Drawing.Imaging.ImageFormat]::Png); $cb.Dispose()
  L ''
  L ('一覧: {0}\preview.png / 重みを付けた結果: {0}\<tag>_rig.blend' -f $OutDir)
} catch {
  $err = $_; $m = $err.Exception.Message
  if ($m -like 'T17:*') { L ('止めた: ' + $m.Substring(4).Trim()) }
  else { L ('失敗: ' + $err.Exception.GetType().FullName + ' 行=' + $err.InvocationInfo.ScriptLineNumber) }
} finally {
  L ('全体 {0:N0} 秒' -f ((Get-Date) - $t0).TotalSeconds)
  New-Item -ItemType Directory -Force (Split-Path $OutFile) | Out-Null
  [IO.File]::WriteAllLines($OutFile, $Log, (New-Object Text.UTF8Encoding($false)))
  Write-Host "保存: $OutFile"
}
}