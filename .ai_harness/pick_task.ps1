# pick_task.ps1 - checklist window for the 3AI harness (2026-12-13).
# Intent: let the human see every task and choose; it only returns the checked ids.
# ASCII only on purpose: PowerShell 5.1 reads a BOM-less script as Shift_JIS, so all
# Japanese text comes from the JSON written by runner.py (ensure_ascii).
param([string]$InPath, [string]$OutPath)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
$enc = New-Object System.Text.UTF8Encoding($false)
$data = [System.IO.File]::ReadAllText($InPath, $enc) | ConvertFrom-Json
$tasks = @($data.tasks)
$form = New-Object System.Windows.Forms.Form
$form.Text = [string]$data.ui.title
$form.ClientSize = New-Object System.Drawing.Size(860, 560)
$form.StartPosition = 'CenterScreen'
$form.TopMost = $true
$form.Font = New-Object System.Drawing.Font('Yu Gothic UI', 10)
$hint = New-Object System.Windows.Forms.Label
$hint.Text = [string]$data.ui.hint
$hint.SetBounds(10, 8, 840, 24)
$list = New-Object System.Windows.Forms.CheckedListBox
$list.CheckOnClick = $true
$list.HorizontalScrollbar = $true
$list.SetBounds(10, 36, 840, 240)
foreach ($t in $tasks) { [void]$list.Items.Add([string]$t.label, [bool]$t.checked) }
$list.add_ItemCheck({ param($s, $e) if (-not $tasks[$e.Index].selectable) { $e.NewValue = $e.CurrentValue } })
$detail = New-Object System.Windows.Forms.TextBox
$detail.Multiline = $true
$detail.ReadOnly = $true
$detail.ScrollBars = 'Vertical'
$detail.SetBounds(10, 284, 840, 220)
$list.add_SelectedIndexChanged({ if ($list.SelectedIndex -ge 0) { $detail.Text = ([string]$tasks[$list.SelectedIndex].block) -replace "`r?`n", "`r`n" } })
$ok = New-Object System.Windows.Forms.Button
$ok.Text = [string]$data.ui.ok
$ok.SetBounds(640, 515, 100, 32)
$ok.DialogResult = [System.Windows.Forms.DialogResult]::OK
$cancel = New-Object System.Windows.Forms.Button
$cancel.Text = [string]$data.ui.cancel
$cancel.SetBounds(750, 515, 100, 32)
$cancel.DialogResult = [System.Windows.Forms.DialogResult]::Cancel
$form.AcceptButton = $ok
$form.CancelButton = $cancel
$form.Controls.AddRange([System.Windows.Forms.Control[]]@($hint, $list, $detail, $ok, $cancel))
$r = $form.ShowDialog()
if ($r -ne [System.Windows.Forms.DialogResult]::OK) { exit 2 }
$ids = @()
foreach ($i in $list.CheckedIndices) { $ids += [string]$tasks[$i].id }
[System.IO.File]::WriteAllText($OutPath, ($ids -join "`n"), $enc)
exit 0
