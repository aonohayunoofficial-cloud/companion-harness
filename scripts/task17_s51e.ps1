& {
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
Add-Type -AssemblyName System.Drawing
$ts = Get-Date -Format 'yyyyMMdd-HHmmss'
$Root = 'A:\workspace'
$Out = "$Root\results\task17_s51e_$ts.txt"
$Dir = "B:\outputs\3d\s51e_$ts"
$LogDir = "$Dir\log"
$Blender = 'A:\Blender\blender-5.3.1-windows-x64\blender.exe'
$S51d = 'B:\outputs\3d\s51d_20261220-191647'
$Py4 = "$Root\scripts\task17_st_inspect4.py"
$Py5 = "$Root\scripts\task17_st_inspect5.py"
$Tags = 'a_s1001','a_s2002','a_s3003','a_s4004','b_s1001','b_s2002','b_s3003','b_s4004','b_s5005'
$L = New-Object System.Collections.Generic.List[string]
function W($s) { $L.Add($s); Write-Host $s }
try { $self = $MyInvocation.MyCommand.ScriptBlock.ToString(); [IO.File]::WriteAllText("$Root\scripts\task17_s51e.ps1", "& {$self}", (New-Object Text.UTF8Encoding $true)) } catch { }
$ins = @'
if mode == "tpose":
    AMq = AM.to_quaternion()
    for sd in ("left", "right"):
        pb = A.pose.bones[mp[sd + "UpperArm"]]
        d0 = Vector(H[mp[sd + "LowerArm"]] - H[mp[sd + "UpperArm"]]).normalized()
        tv = Vector(LV if sd == "left" else -LV).normalized()
        q = d0.rotation_difference(tv)
        P("tpose", sd, "deg %.1f" % math.degrees(d0.angle(tv)))
        Ml = pb.bone.matrix_local.to_quaternion()
        pb.rotation_mode = "QUATERNION"; pb.rotation_quaternion = Ml.inverted() @ (AMq.inverted() @ q @ AMq) @ Ml
    bpy.context.view_layer.update()
    mds = [m for m in M.modifiers if m.type == "ARMATURE"]
    if not mds: fin("ERR", "tpose_no_armature_modifier")
    for o in bpy.context.view_layer.objects: o.select_set(False)
    M.select_set(True); bpy.context.view_layer.objects.active = M
    with bpy.context.temp_override(active_object=M, object=M, selected_objects=[M], selected_editable_objects=[M]):
        bpy.ops.object.modifier_apply(modifier=mds[0].name)
    M.select_set(False); A.select_set(True); bpy.context.view_layer.objects.active = A
    with bpy.context.temp_override(active_object=A, object=A, selected_objects=[A], selected_editable_objects=[A]):
        bpy.ops.object.mode_set(mode="POSE")
        bpy.ops.pose.armature_apply(selected=False)
        bpy.ops.object.mode_set(mode="OBJECT")
    nm_ = M.modifiers.new("Armature", "ARMATURE"); nm_.object = A
    M.select_set(True); A.select_set(True)
    out = "%s\\%s_T.glb" % (outdir, tag)
    bpy.ops.export_scene.gltf(filepath=out, export_format="GLB", use_selection=True, export_materials="NONE")
    fin("TPOSE", out)
'@
function Inspect($src, $tag, $mode, $cd) {
  New-Item -ItemType Directory -Force -Path $cd | Out-Null
  $lo = "{0}\insp_{1}_{2}.out.txt" -f $LogDir, $tag, $mode
  $al = @('-b', '--factory-startup', '--python', $Py5, '--', $src, $cd, $tag, $mode)
  $p = Start-Process -FilePath $Blender -ArgumentList $al -NoNewWindow -PassThru -RedirectStandardOutput $lo -RedirectStandardError "$lo.err"
  $null = $p.Handle
  if (-not $p.WaitForExit(900000)) { try { $p.Kill() } catch { }; W "   時間切れ（900 秒）" }
  $pre = "T17R $tag "
  $lines = @(Get-Content -LiteralPath $lo -Encoding UTF8 | Where-Object { $_.StartsWith($pre) } | ForEach-Object { $_.Substring($pre.Length) })
  foreach ($x in $lines) { W "   $x" }
  $r = @($lines | Where-Object { $_.StartsWith('RESULT ') } | Select-Object -Last 1)
  if ($r.Count -eq 0) {
    foreach ($e in @(Get-Content -LiteralPath $lo, "$lo.err" -Encoding UTF8 -ErrorAction SilentlyContinue | Select-String -Pattern 'Error|Traceback' | Select-Object -Last 3)) { W "   | $($e.Line)" }
    return @{ code = 'CRASH'; extra = ''; lines = $lines }
  }
  $parts = $r[0].Substring(7).Trim() -split ' ', 2
  $ex = ''; if ($parts.Count -gt 1) { $ex = $parts[1].Trim() }
  return @{ code = $parts[0]; extra = $ex; lines = $lines }
}
function Grid($rows, $file) {
  $names = 'a_down', 'a_fwd', 'a_side', 'a_up', 'a_upc', 'a_upc_back'
  $hdr = '腕を下ろす', '前へ水平', '横へ水平', '上60度・肩止め', '上60度・肩も', '上60度・肩も（後ろ）'
  $c = 192; $lh = 22
  $bmp = [Drawing.Bitmap]::new($names.Count * $c, $lh + $rows.Count * ($c + $lh))
  $g = [Drawing.Graphics]::FromImage($bmp); $g.Clear([Drawing.Color]::White); $g.InterpolationMode = 'HighQualityBicubic'
  $font = [Drawing.Font]::new('Meiryo', 9)
  for ($i = 0; $i -lt $names.Count; $i++) { $g.DrawString($hdr[$i], $font, [Drawing.Brushes]::Black, ($i * $c + 4), 4) }
  $y = $lh
  foreach ($r in $rows) {
    $g.FillRectangle([Drawing.Brushes]::Gainsboro, 0, $y, $names.Count * $c, $lh)
    $g.DrawString(("{0} / {1}" -f $r.tag, $r.label), $font, [Drawing.Brushes]::Black, 4, ($y + 4))
    for ($i = 0; $i -lt $names.Count; $i++) {
      $f = Join-Path $r.cells ("{0}_{1}.png" -f $r.tag, $names[$i])
      if (Test-Path -LiteralPath $f) { $im = [Drawing.Image]::FromFile($f); $g.DrawImage($im, $i * $c, $y + $lh, $c, $c); $im.Dispose() }
    }
    $y += $c + $lh
  }
  $g.Dispose(); $bmp.Save($file, [Drawing.Imaging.ImageFormat]::Png); $bmp.Dispose(); W "  一覧: $file"
}
function AngVals($lines) {
  $hh = @{}
  foreach ($x in @($lines)) { if ($x -match '^ang (\S+) bad (-?[\d.]+) ') { $hh[$matches[1]] = [double]$matches[2] } }
  return $hh
}
function Med($arr) {
  $q = @($arr | Where-Object { $null -ne $_ } | Sort-Object)
  if ($q.Count -eq 0) { return $null }
  $m = [math]::Floor($q.Count / 2)
  if ($q.Count % 2) { return $q[$m] } else { return ($q[$m - 1] + $q[$m]) / 2 }
}
function Fm($v) { if ($null -eq $v) { '-' } else { '{0:N1}' -f [double]$v } }
try {
  W "# TASK-17 試験5-1e（休みの姿勢を T ポーズに変えて角度別に測る） $ts"
  New-Item -ItemType Directory -Force -Path $Dir, $LogDir, "$Dir\t", "$Dir\cells\t" | Out-Null
  if (-not (Test-Path -LiteralPath $Py4)) { throw "T17: inspect4 がない: $Py4" }
  $src = [IO.File]::ReadAllText($Py4)
  $anchor = 'hp = H[mp["hips"]]'
  $n = [regex]::Matches($src, [regex]::Escape($anchor)).Count
  if ($n -ne 1) { throw "T17: 差し込み位置が 1 つでない: $n" }
  $i = $src.IndexOf($anchor); $j = $src.IndexOf("`n", $i)
  $src2 = $src.Substring(0, $j + 1) + ($ins -replace "`r`n", "`n") + "`n" + $src.Substring($j + 1)
  [IO.File]::WriteAllText($Py5, $src2, (New-Object Text.UTF8Encoding $false))
  W "  検査コード: $Py5（inspect4 に T ポーズ化を 1 か所差し込み）"
  $Res = @{}
  foreach ($t in $Tags) {
    $g = "$S51d\rig\try0\$t.glb"
    if (-not (Test-Path -LiteralPath $g)) { W "  ${t}: R1 のボーンなし"; continue }
    W "== $t T ポーズ化"
    $r = Inspect $g $t 'tpose' "$Dir\t"
    if ($r.code -ne 'TPOSE' -or -not (Test-Path -LiteralPath $r.extra)) { W "   → T ポーズ化できず（$($r.code) $($r.extra)）"; continue }
    W "== $t T 休みで角度別"
    $Res[$t] = Inspect $r.extra $t 'ang' "$Dir\cells\t"
  }
  W "== 一覧"
  foreach ($grp in @(@{ n = 1; t = $Tags[0..3] }, @{ n = 2; t = $Tags[4..8] })) {
    $rows = @(@{ tag = 'ref_vroid'; cells = "$S51d\cells\ref"; label = '見本 VRoid（T 休み）' })
    foreach ($t in $grp.t) {
      $rows += @{ tag = $t; cells = "$S51d\cells\r1_try0"; label = 'R1 A 休み（前回）' }
      if ($Res[$t]) { $rows += @{ tag = $t; cells = "$Dir\cells\t"; label = 'R1 T 休み（今回）' } }
    }
    Grid $rows "$Dir\angles_t$($grp.n).png"
  }
  W "== まとめ（肩の崩れ = つぶれ%＋伸び%、左右平均。記録のみ）"
  W "  見本 VRoid（前回の値）: down 5.6 / fwd 5.8 / side 0.0 / up 3.8 / upc 1.9"
  $angs = 'down', 'fwd', 'side', 'up', 'upc'; $agg = @{}
  foreach ($t in $Tags) {
    if (-not $Res[$t]) { W "  ${t}: なし"; continue }
    $v = AngVals $Res[$t].lines
    W ("  {0} T休み: {1}" -f $t, (($angs | ForEach-Object { "{0} {1}" -f $_, (Fm $v[$_]) }) -join ' / '))
    foreach ($a in $angs) { if ($null -ne $v[$a]) { if (-not $agg[$a]) { $agg[$a] = @() }; $agg[$a] += $v[$a] } }
  }
  W ("  中央値 T休み: " + (($angs | ForEach-Object { "{0} {1}" -f $_, (Fm (Med $agg[$_])) }) -join ' / '))
  W "  中央値 A休み（前回 R1）: down 1.5 / fwd 10.5 / side 4.4 / up 22.7 / upc 17.5"
} catch {
  W ("止めた: " + $_.Exception.Message)
} finally {
  W "記録: $LogDir"
  $L | Set-Content -LiteralPath $Out -Encoding UTF8
  Write-Host "保存: $Out"
}
}