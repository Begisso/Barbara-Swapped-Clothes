# Head close-ups (front | left | back) of every built single in a folder -> contact sheets of 8 rows.
# usage: powershell -File qa_heads.ps1 <singles_dir> <out_dir> [parallel=4]
param([string]$Dir, [string]$Out, [int]$Par = 4)
$L = Split-Path -Parent $MyInvocation.MyCommand.Path
$B = 'C:\Program Files\Blender Foundation\Blender 5.2\blender.exe'
New-Item -ItemType Directory -Force $Out | Out-Null
$files = Get-ChildItem $Dir -Filter *.blend | Sort-Object Name
$running = @()
foreach ($f in $files) {
  $png = Join-Path $Out ($f.BaseName + '.png')
  if (Test-Path $png) { continue }
  while (($running | Where-Object { -not $_.HasExited }).Count -ge $Par) { Start-Sleep -Milliseconds 500 }
  $running += Start-Process -FilePath $B -ArgumentList @('-b', "`"$($f.FullName)`"", '--python', "`"$L\render_head.py`"", '--', "`"$png`"", '"| Rig"') -NoNewWindow -PassThru -RedirectStandardOutput (Join-Path $Out ($f.BaseName + '.log'))
  $null = $running[-1].Handle
}
foreach ($p in $running) { $p.WaitForExit() }
Add-Type -AssemblyName System.Drawing
$pngs = Get-ChildItem $Out -Filter *.png | Where-Object { $_.Name -notlike 'sheet_*' } | Sort-Object Name
$rows = 8; $w = 1200; $h = 400
for ($s = 0; $s -lt $pngs.Count; $s += $rows) {
  $chunk = $pngs[$s..([Math]::Min($s + $rows, $pngs.Count) - 1)]
  $bmp = New-Object System.Drawing.Bitmap $w, ($h * $chunk.Count)
  $g = [System.Drawing.Graphics]::FromImage($bmp); $g.Clear([System.Drawing.Color]::FromArgb(85, 85, 90))
  $font = New-Object System.Drawing.Font 'Arial', 16
  for ($i = 0; $i -lt $chunk.Count; $i++) {
    $a = [System.Drawing.Image]::FromFile($chunk[$i].FullName)
    $g.DrawImage($a, 0, $i * $h, $w, $h); $a.Dispose()
    $g.DrawString($chunk[$i].BaseName, $font, [System.Drawing.Brushes]::White, 6, $i * $h + 4)
  }
  $bmp.Save((Join-Path $Out ('sheet_{0:D2}.png' -f ($s / $rows)))); $g.Dispose(); $bmp.Dispose()
}
"sheets: $([Math]::Ceiling($pngs.Count / $rows))"
