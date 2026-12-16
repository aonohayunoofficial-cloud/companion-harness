# r2d_vram_E.ps1 - TASK-05 E: VRAM with VRoid Studio open. Based on the D recorder (PS history 19510-19600).
# No key presses: steps move on by time. The person only opens a model in VRoid (E2) and closes VRoid (E6).
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
Add-Type -AssemblyName System.Net.Http
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$R = 'A:\workspace\results'
$csv = "$R\r2d_vram_E_$stamp.csv"
$sumf = "$R\r2d_vram_E_$stamp.summary.txt"
$Vr = 'A:\VRoidStudio\2.3.0\VRoidStudio.exe'
$Model = 'glm-4.7-flash:latest'
$enc = New-Object System.Text.UTF8Encoding($false)
$w = New-Object System.IO.StreamWriter($csv, $false, $enc)
$rows = New-Object System.Collections.Generic.List[object]
$head = New-Object System.Collections.Generic.List[string]
$script:luid = ''; $script:last = $null; $stopMsg = ''; $status = 'ERROR'
$cols = 'smi_used','ollama_vram','comfy_torch_total','comfy_vram_free','cim_comfy','cim_ollama','cim_vroid'
function MiB($b) { if ($null -eq $b) { $null } else { [int64][math]::Round([double]$b / 1MB) } }
function S($v) { if ($null -eq $v) { '' } else { [string]$v } }
function VroidIds { @(Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.Path -like 'A:\VRoidStudio\*' } | ForEach-Object { $_.Id }) }
function Sample([string]$mark) {
  $t0 = Get-Date
  $r = [ordered]@{ time = $t0.ToString('HH:mm:ss'); mark = $mark; models = '' }
  foreach ($c in $cols) { $r[$c] = $null }
  try { $r.smi_used = [int64]((& nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits) | Select-Object -First 1).Trim() } catch {}
  try { $ps = Invoke-RestMethod -Uri 'http://127.0.0.1:11435/api/ps' -TimeoutSec 2
        $r.models = (@($ps.models) | ForEach-Object { $_.name }) -join ';'
        $r.ollama_vram = MiB ((@($ps.models) | Measure-Object -Property size_vram -Sum).Sum) } catch {}
  try { $d = @((Invoke-RestMethod -Uri 'http://127.0.0.1:8188/system_stats' -TimeoutSec 2).devices)[0]
        $r.comfy_torch_total = MiB $d.torch_vram_total; $r.comfy_vram_free = MiB $d.vram_free } catch {}
  try {
    $procs = Get-Process -ErrorAction SilentlyContinue
    $comfy = @($procs | Where-Object { $_.ProcessName -eq 'python' -and $_.Path -like 'A:\ComfyUI\*' } | ForEach-Object { $_.Id })
    $oll = @($procs | Where-Object { $_.ProcessName -like 'ollama*' } | ForEach-Object { $_.Id })
    $vro = @($procs | Where-Object { $_.Path -like 'A:\VRoidStudio\*' } | ForEach-Object { $_.Id })
    $cim = Get-CimInstance Win32_PerfFormattedData_GPUPerformanceCounters_GPUProcessMemory -ErrorAction Stop
    $parsed = foreach ($x in $cim) { if ($x.Name -match '^pid_(\d+)_luid_(0x[0-9A-Fa-f]+_0x[0-9A-Fa-f]+)_') { [pscustomobject]@{ pid = [int]$Matches[1]; luid = $Matches[2]; ded = [double]$x.DedicatedUsage } } }
    if (-not $script:luid -and $comfy.Count) { $hit = @($parsed | Where-Object { $comfy -contains $_.pid } | Sort-Object ded -Descending); if ($hit.Count) { $script:luid = $hit[0].luid; $head.Add("luid（ComfyUI と同じ GPU）: $($script:luid)") } }
    if ($script:luid) {
      $g = @($parsed | Where-Object { $_.luid -eq $script:luid })
      $r.cim_comfy = MiB (($g | Where-Object { $comfy -contains $_.pid } | Measure-Object ded -Sum).Sum)
      $r.cim_ollama = MiB (($g | Where-Object { $oll -contains $_.pid } | Measure-Object ded -Sum).Sum)
      $r.cim_vroid = MiB (($g | Where-Object { $vro -contains $_.pid } | Measure-Object ded -Sum).Sum)
    }
  } catch {}
  $w.WriteLine(($r.time, $r.mark, (S $r.smi_used), $r.models, (S $r.ollama_vram), (S $r.comfy_torch_total), (S $r.comfy_vram_free), (S $r.cim_comfy), (S $r.cim_ollama), (S $r.cim_vroid)) -join ',')
  $w.Flush()
  $script:last = [pscustomobject]$r
  $rows.Add($script:last)
  Write-Host ("{0} {1}  全体={2}  ComfyUI={3}  VRoid={4}  LLM={5}" -f $r.time, $mark, (S $r.smi_used), (S $r.cim_comfy), (S $r.cim_vroid), $r.models)
  $el = ((Get-Date) - $t0).TotalMilliseconds
  if ($el -lt 1000) { Start-Sleep -Milliseconds ([int](1000 - $el)) }
}
try {
  $head.Add("start: $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')  user: $(whoami)")
  $w.WriteLine('time,mark,smi_used_mib,ollama_models,ollama_vram_mib,comfy_torch_total_mib,comfy_vram_free_mib,cim_comfy_mib,cim_ollama_mib,cim_vroid_mib')
  if ($env:USERNAME -ne 'AgentUser') { $stopMsg = 'AgentUser ではない'; throw 'stop' }
  if (-not (Test-Path $Vr)) { $stopMsg = 'VRoidStudio.exe が見つからない'; throw 'stop' }
  if ((VroidIds).Count) { $stopMsg = 'VRoid Studio がもう開いている（閉じてからやり直す）'; throw 'stop' }
  try { Invoke-RestMethod -Uri 'http://127.0.0.1:8188/system_stats' -TimeoutSec 5 | Out-Null } catch { $stopMsg = 'ComfyUI（8188）が動いていない'; throw 'stop' }
  try { Invoke-RestMethod -Uri 'http://127.0.0.1:11435/api/ps' -TimeoutSec 5 | Out-Null } catch { $stopMsg = 'Ollama（11435）が動いていない'; throw 'stop' }

  Write-Host '== E0: 今の状態を10秒測ります'
  1..10 | ForEach-Object { Sample 'E0' }

  Write-Host '== E1: LLM を降ろします'
  Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:11435/api/generate' -ContentType 'application/json' -Body ('{"model":"' + $Model + '","keep_alive":0}') -TimeoutSec 30 | Out-Null
  $head.Add("E1 unload sent: $(Get-Date -Format 'HH:mm:ss')")
  $n = 0
  do { Sample 'E1'; $n++ } until (($n -ge 5 -and $null -ne $script:last.smi_used -and $script:last.smi_used -lt 6000) -or $n -ge 60)
  if ($null -eq $script:last.smi_used -or $script:last.smi_used -ge 6000) { $stopMsg = 'LLM を降ろしても全体が 6000 MiB 未満に下がらない'; throw 'stop' }
  1..5 | ForEach-Object { Sample 'E1' }

  Write-Host '== E2: VRoid Studio を開きます。モデルを1体開いて（新規作成でサンプルを選べば十分）、編集画面のまま触らずに待ってください。90秒測ります'
  Start-Process -FilePath $Vr -WorkingDirectory (Split-Path $Vr) | Out-Null
  $head.Add("E2 VRoid started: $(Get-Date -Format 'HH:mm:ss')")
  1..90 | ForEach-Object { Sample 'E2' }
  if (-not (VroidIds).Count) { $stopMsg = 'VRoid Studio が E2 のうちに閉じられた'; throw 'stop' }

  Write-Host '== E3: VRoid を開いたまま1枚生成します（VRoid は触らずに待ってください）'
  $wf = Get-Content -LiteralPath 'A:\workspace\companion\workflows\sdxl_txt2img.json' -Raw -Encoding UTF8 | ConvertFrom-Json
  foreach ($p in $wf.PSObject.Properties) {
    $node = $p.Value
    if ($node.class_type -eq 'KSampler') { $node.inputs.seed = Get-Random -Minimum 1 -Maximum 2147483647 }
    if ($node.class_type -match 'Checkpoint') { $head.Add("model: $($node.inputs.ckpt_name)") }
    if ($node.class_type -eq 'EmptyLatentImage') { $head.Add("size: $($node.inputs.width)x$($node.inputs.height)") }
  }
  $body = @{ prompt = $wf; client_id = 'vram-probe' } | ConvertTo-Json -Depth 20 -Compress
  $res = Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8188/prompt' -ContentType 'application/json; charset=utf-8' -Body ([System.Text.Encoding]::UTF8.GetBytes($body)) -TimeoutSec 30
  $id = $res.prompt_id
  $head.Add("E3 prompt sent: $(Get-Date -Format 'HH:mm:ss')")
  $done = $false; $n = 0
  do {
    Sample 'E3'; $n++
    try { $h = Invoke-RestMethod -Uri "http://127.0.0.1:8188/history/$id" -TimeoutSec 5; $done = $null -ne $h.PSObject.Properties[$id] } catch {}
  } until ($done -or $n -ge 300)
  $head.Add("E3 done=$done  $n 秒  $(Get-Date -Format 'HH:mm:ss')")
  if (-not $done) { $stopMsg = '生成が300秒で終わらない'; throw 'stop' }
  1..10 | ForEach-Object { Sample 'E3' }

  Write-Host '== E4: /free を送って20秒測ります'
  try {
    Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8188/free' -ContentType 'application/json' -Body '{"unload_models": true, "free_memory": true}' -TimeoutSec 10 | Out-Null
    $head.Add("E4 /free sent ok: $(Get-Date -Format 'HH:mm:ss')")
  } catch { $head.Add("E4 /free error: $($_.Exception.GetType().Name)") }
  1..20 | ForEach-Object { Sample 'E4' }

  Write-Host '== E5: VRoid を開いたまま LLM を読み込みます（VRoid は触らずに待ってください）'
  $hc = New-Object System.Net.Http.HttpClient
  $hc.Timeout = [TimeSpan]::FromSeconds(180)
  $content = New-Object System.Net.Http.StringContent(('{"model":"' + $Model + '"}'), [System.Text.Encoding]::UTF8, 'application/json')
  $task = $hc.PostAsync('http://127.0.0.1:11435/api/generate', $content)
  $head.Add("E5 load sent: $(Get-Date -Format 'HH:mm:ss')")
  $n = 0
  do { Sample 'E5'; $n++ } until ($task.IsCompleted -or $n -ge 180)
  if ($task.IsCompleted -and -not $task.IsFaulted) { $head.Add("E5 load done: status=$([int]$task.Result.StatusCode)  $n 秒") } else { $head.Add("E5 load done=False faulted=$($task.IsFaulted)  $n 秒") }
  1..20 | ForEach-Object { Sample 'E5' }
  try { $ps = Invoke-RestMethod -Uri 'http://127.0.0.1:11435/api/ps' -TimeoutSec 5
        foreach ($m in @($ps.models)) { $head.Add("E5 model=$($m.name) size_MiB=$(MiB $m.size) size_vram_MiB=$(MiB $m.size_vram)") } } catch {}

  Write-Host '== E6: VRoid Studio を閉じてください（保存しなくてかまいません）。閉じるまで測ります'
  $n = 0
  do { Sample 'E6'; $n++ } until ((VroidIds).Count -eq 0 -or $n -ge 300)
  $head.Add("E6 VRoid closed=$((VroidIds).Count -eq 0)  $n 秒")
  Write-Host '== E7: 閉じたあとを10秒測ります'
  1..10 | ForEach-Object { Sample 'E7' }
  $status = 'DONE'
} catch {
  if ($stopMsg) { $status = 'STOP'; $head.Add("STOP: $stopMsg") } else { $head.Add("ERROR: $($_.Exception.GetType().Name)") }
} finally {
  $w.Close()
  $lines = New-Object System.Collections.Generic.List[string]
  foreach ($x in $head) { $lines.Add($x) }
  $lines.Add("rows: $($rows.Count)  csv: $csv")
  $marks = @($rows | ForEach-Object { $_.mark } | Select-Object -Unique)
  foreach ($m in $marks) {
    $g = @($rows | Where-Object { $_.mark -eq $m })
    $models = (@($g | ForEach-Object { $_.models } | Where-Object { $_ } | Select-Object -Unique)) -join ' / '
    $lines.Add("== $m  $($g[0].time)〜$($g[-1].time)  $($g.Count) 秒  models: $models")
    foreach ($c in $cols) {
      $v = @($g | ForEach-Object { $_.$c } | Where-Object { $null -ne $_ })
      if ($v.Count) { $st = $v | Measure-Object -Minimum -Maximum; $lines.Add(('   {0,-18} min={1} max={2} last={3}' -f $c, $st.Minimum, $st.Maximum, $v[-1])) }
      else { $lines.Add(('   {0,-18} (値なし)' -f $c)) }
    }
  }
  $lines.Add($status)
  [System.IO.File]::WriteAllLines($sumf, $lines, $enc)
  $lines | ForEach-Object { Write-Host $_ }
  Write-Host "SAVED: $sumf"
}