& {
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$Root = 'A:\workspace'
$ts = Get-Date -Format 'yyyyMMdd-HHmmss'
$OutFile = Join-Path $Root "results\task17_pilot3b_$ts.txt"
$OutDir = "B:\outputs\3d\pilot3b_$ts"
$Blender = 'A:\Blender\blender-5.3.1-windows-x64\blender.exe'
$SrcDir = 'B:\outputs\3d\pilot3_20261219-180302'
$Tags = '01_s1001', '02_s2002', '03_s3003', '04_s4004', '05_s5005'
$Py = Join-Path $Root 'scripts\task17_rig_test2.py'
$Log = New-Object 'System.Collections.Generic.List[string]'
function L([string]$s) { Write-Host $s; $Log.Add($s) }
$t0 = Get-Date
try {
  try { $sb = $MyInvocation.MyCommand.ScriptBlock.ToString(); [IO.File]::WriteAllText((Join-Path $Root 'scripts\task17_pilot3b.ps1'), "& {" + $sb + "}", (New-Object Text.UTF8Encoding($true))) } catch { }
  Add-Type -AssemblyName System.Drawing
  L ('# TASK-17 ピロット3-2 腕の重みを直して胴体の引っ張りを比べる {0}' -f $ts)
  L ('入力: {0}\<tag>_rig.blend / 腕のボーンから 0.06H〜0.09H で腕の重みを減らし、0.09H より遠ければ 0（減らした分は Chest・Spine・Hips へ）' -f $SrcDir)
  if (-not (Test-Path $Blender)) { throw ('T17: Blender がない: {0}' -f $Blender) }
  foreach ($t in $Tags) { $f = Join-Path $SrcDir ('{0}_rig.blend' -f $t); if (-not (Test-Path $f)) { throw ('T17: 入力がない: {0}' -f $f) } }
  $pyText = @'
import bpy, sys, math, json, traceback
import numpy as np
from mathutils import Vector, Matrix

a = sys.argv[sys.argv.index('--') + 1:]
prefix = a[0]
st = {}

def r4(x):
    return round(float(x), 4)

def coords(me):
    co = np.empty(len(me.vertices) * 3, dtype=np.float32)
    me.vertices.foreach_get('co', co)
    return co.reshape(-1, 3).astype(np.float64)

def segd(P, A, B):
    AB = B - A
    t = np.clip(((P - A) @ AB) / max(float(AB @ AB), 1e-12), 0.0, 1.0)
    return np.linalg.norm(P - (A + t[:, None] * AB), axis=1)

def main():
    sc = bpy.context.scene
    vl = bpy.context.view_layer
    meshes = [o for o in sc.objects if o.type == 'MESH']
    st['meshes'] = len(meshes)
    obj = max(meshes, key=lambda o: len(o.data.vertices))
    arm_o = sc.objects['t17rig']
    ad = arm_o.data
    cam = sc.objects['t17cam']
    cd = cam.data
    sc.camera = cam
    sc.render.engine = 'BLENDER_WORKBENCH'
    sc.render.resolution_x = 384
    sc.render.resolution_y = 384
    sc.display.shading.color_type = 'SINGLE'
    sc.display.shading.show_xray = False
    me = obj.data
    try:
        me.shade_smooth()
        st['smooth'] = 1
    except Exception:
        try:
            me.polygons.foreach_set('use_smooth', [True] * len(me.polygons))
            st['smooth'] = 2
        except Exception:
            st['smooth'] = 0
    R0 = coords(me)
    Z = R0[:, 2] - R0[:, 2].min()
    X = R0[:, 0]
    H = float(Z.max())
    n = len(me.vertices)
    names = [b.name for b in ad.bones]
    col = {nm: i for i, nm in enumerate(names)}
    for nm in names:
        if obj.vertex_groups.get(nm) is None:
            obj.vertex_groups.new(name=nm)
    gname = {g.index: g.name for g in obj.vertex_groups}
    W0 = np.zeros((n, len(names)))
    for v in me.vertices:
        for g in v.groups:
            nm = gname.get(g.group)
            if nm in col:
                W0[v.index, col[nm]] = g.weight
    E2 = np.empty(len(me.edges) * 2, dtype=np.int32)
    me.edges.foreach_get('vertices', E2)
    E2 = E2.reshape(-1, 2)
    L0 = np.linalg.norm(R0[E2[:, 1]] - R0[E2[:, 0]], axis=1)
    okE = L0 > 1e-9

    def armdist(sfx):
        b = ad.bones
        p = [np.array(b['UpperArm.' + sfx].head_local[:]), np.array(b['LowerArm.' + sfx].head_local[:]),
             np.array(b['Hand.' + sfx].head_local[:]), np.array(b['Hand.' + sfx].tail_local[:])]
        return np.minimum.reduce([segd(R0, p[i], p[i + 1]) for i in range(3)])

    dL = armdist('L')
    dR = armdist('R')
    r0, r1 = 0.06 * H, 0.09 * H
    W1 = W0.copy()
    tgt = np.where(Z >= 0.62 * H, col['Chest'], np.where(Z >= 0.52 * H, col['Spine'], col['Hips']))
    rows = np.arange(n)
    for sfx, d in (('L', dL), ('R', dR)):
        f = np.clip((r1 - d) / (r1 - r0), 0.0, 1.0)
        for bn in ('UpperArm.', 'LowerArm.', 'Hand.'):
            j = col[bn + sfx]
            mv = W1[:, j] * (1.0 - f)
            W1[:, j] -= mv
            np.add.at(W1, (rows, tgt), mv)
    st['verts'] = n
    st['verts_changed'] = int((np.abs(W1 - W0).sum(1) > 1e-4).sum())
    cur = [W0.copy()]

    def apply(W):
        C = cur[0]
        for j, nm in enumerate(names):
            vg = obj.vertex_groups[nm]
            idx = np.where(np.abs(W[:, j] - C[:, j]) > 1e-6)[0]
            for i in idx:
                w = float(W[i, j])
                if w > 1e-6:
                    vg.add([int(i)], w, 'REPLACE')
                else:
                    vg.remove([int(i)])
        cur[0] = W.copy()

    def reset():
        for pb in arm_o.pose.bones:
            pb.matrix_basis = Matrix.Identity(4)
        vl.update()

    def rot(bname, axis, deg):
        pb = arm_o.pose.bones[bname]
        M = pb.matrix.copy()
        piv = M.to_translation()
        R = Matrix.Rotation(math.radians(deg), 4, axis)
        pb.matrix = Matrix.Translation(piv) @ R @ Matrix.Translation(-piv) @ M
        vl.update()

    def evco():
        vl.update()
        dg = bpy.context.evaluated_depsgraph_get()
        ev = obj.evaluated_get(dg)
        m = ev.to_mesh()
        P = coords(m)
        ev.to_mesh_clear()
        return P

    def stretch(P):
        L1 = np.linalg.norm(P[E2[:, 1]] - P[E2[:, 0]], axis=1)
        return r4((L1[okE] / L0[okE] > 2).mean())

    def shoot(tag, angs, P):
        lo = P.min(0)
        hi = P.max(0)
        size = hi - lo
        ctr = Vector(((lo + hi) / 2).tolist())
        m = float(size.max())
        cd.ortho_scale = m * 1.15
        d = m * 3 + 1
        cd.clip_end = d * 3
        for ang in angs:
            rr = math.radians(ang)
            cam.location = ctr + Vector((math.sin(rr) * d, -math.cos(rr) * d, 0))
            cam.rotation_euler = (ctr - cam.location).to_track_quat('-Z', 'Y').to_euler()
            sc.render.filepath = '%s_%s_%03d.png' % (prefix, tag, ang)
            bpy.ops.render.render(write_still=True)

    mask = (dL > 0.08 * H) & (Z > 0.40 * H) & (Z < 0.72 * H) & (X > -0.02 * H)
    st['torso_mask_verts'] = int(mask.sum())
    FULL = (('Spine', 'X', 10), ('Head', 'Z', 25), ('UpperArm.L', 'Y', -55), ('LowerArm.L', 'Y', -35),
            ('UpperArm.R', 'Y', 20), ('LowerArm.R', 'X', -60), ('UpperLeg.R', 'X', -35), ('LowerLeg.R', 'X', 55))

    def measure(label):
        reset()
        rot('UpperArm.L', 'Y', -55)
        rot('LowerArm.L', 'Y', -35)
        P = evco()
        disp = np.linalg.norm(P - R0, axis=1)
        if mask.any():
            st[label + '_drag'] = r4((disp[mask] > 0.02).mean())
            st[label + '_drag_max_mm'] = round(float(disp[mask].max()) * 1000, 1)
        st[label + '_arm_stretch'] = stretch(P)
        shoot(label + '_arm', (0, 30), P)
        reset()
        for bname, axis, deg in FULL:
            rot(bname, axis, deg)
        P = evco()
        st[label + '_pose_stretch'] = stretch(P)
        shoot(label + '_pose', (0,), P)
        reset()

    measure('auto')
    apply(W1)
    measure('clean')
    bpy.ops.wm.save_as_mainfile(filepath=prefix + '_rig2.blend', copy=True)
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
  L '## 1体ずつ（自動の重み → 直した重み）'
  $done = @()
  foreach ($t in $Tags) {
    $blend = Join-Path $SrcDir ('{0}_rig.blend' -f $t)
    $prefix = Join-Path $OutDir $t
    $so = Join-Path $OutDir ('{0}_blender_out.txt' -f $t); $se = Join-Path $OutDir ('{0}_blender_err.txt' -f $t)
    $t1 = Get-Date
    $p = Start-Process -FilePath $Blender -ArgumentList @('-b', $blend, '--python-exit-code', '1', '-P', $Py, '--', $prefix) -RedirectStandardOutput $so -RedirectStandardError $se -NoNewWindow -PassThru
    if (-not $p.WaitForExit(600000)) { try { $p.Kill() } catch { }; L ('{0}: Blender が 600 秒で終わらない' -f $t); continue }
    $sec = ((Get-Date) - $t1).TotalSeconds
    $outTxt = [string](Get-Content $so -Raw -ErrorAction SilentlyContinue)
    $errLine = ([regex]::Match($outTxt, 'T17ERR (.*)')).Groups[1].Value
    $stat = ([regex]::Match($outTxt, 'T17STAT (\{.*\})')).Groups[1].Value
    if (-not $stat) { L ('{0}: Blender から数字が取れない（exit={1}）' -f $t, $p.ExitCode); continue }
    $j = $stat | ConvertFrom-Json
    L ('{0} {1:N0}s: 重みを直した頂点 {2:N0} / {3:N0}、見張る胴体の頂点 {4:N0}、陰影 {5}' -f $t, $sec, $j.verts_changed, $j.verts, $j.torso_mask_verts, $j.smooth)
    L ('   左腕だけ上げた時、胴体が 2cm 以上動いた割合: 自動 {0:P1}（最大 {1} mm） → 直した後 {2:P1}（最大 {3} mm）' -f [double]$j.auto_drag, $j.auto_drag_max_mm, [double]$j.clean_drag, $j.clean_drag_max_mm)
    L ('   辺の伸び 2 倍以上: 腕だけ {0:P2} → {1:P2} / 全身ポーズ {2:P2} → {3:P2}' -f [double]$j.auto_arm_stretch, [double]$j.clean_arm_stretch, [double]$j.auto_pose_stretch, [double]$j.clean_pose_stretch)
    if ($errLine) { L ('   エラー: {0}' -f $errLine) }
    $ok = (-not $errLine) -and ($null -ne $j.clean_drag) -and ([double]$j.clean_drag -le 0.02) -and ([double]$j.clean_pose_stretch -lt 0.01)
    L ('   自動判定（直した後）: {0}' -f $(if ($ok) { 'OK' } else { 'NG' }))
    $done += ,$t
  }

  $cell = 176; $lab = 18; $cols = @('auto_arm_000', 'auto_arm_030', 'auto_pose_000', 'clean_arm_000', 'clean_arm_030', 'clean_pose_000')
  $cb = New-Object Drawing.Bitmap ($cell * $cols.Count), ([math]::Max(1, $done.Count) * ($cell + $lab))
  $g = [Drawing.Graphics]::FromImage($cb); $g.Clear([Drawing.Color]::FromArgb(110, 110, 110)); $g.InterpolationMode = 'HighQualityBicubic'
  $font = New-Object Drawing.Font 'Segoe UI', 9; $wb = [Drawing.Brushes]::White
  $r = 0
  foreach ($t in $done) {
    $oy = $r * ($cell + $lab)
    $g.DrawString(('{0}: 自動の重み 腕だけ 正面 / 斜め / 全身 | 直した重み 腕だけ 正面 / 斜め / 全身' -f $t), $font, $wb, 2, $oy + 1)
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
  L ('一覧: {0}\preview.png / 直した結果: {0}\<tag>_rig2.blend' -f $OutDir)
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