# donor (left) | built single (right) head close-ups, N rows per sheet. usage: qa_pairs.ps1 <donors_dir> <heads_dir> <out_dir> [rows=7]
param([string]$Don, [string]$Heads, [string]$Out, [int]$Rows = 7)
Add-Type -AssemblyName System.Drawing
New-Item -ItemType Directory -Force $Out | Out-Null
$pngs = @(Get-ChildItem $Heads -Filter *.png | Where-Object { $_.Name -notlike 'sheet_*' } | Sort-Object Name)
$w = 900; $h = 300
for ($s = 0; $s -lt $pngs.Count; $s += $Rows) {
  $chunk = @($pngs[$s..([Math]::Min($s + $Rows, $pngs.Count) - 1)])
  $bmp = New-Object System.Drawing.Bitmap ($w * 2), ($h * $chunk.Count)
  $g = [System.Drawing.Graphics]::FromImage($bmp); $g.Clear([System.Drawing.Color]::FromArgb(95, 95, 100))
  $font = New-Object System.Drawing.Font 'Arial', 14
  for ($i = 0; $i -lt $chunk.Count; $i++) {
    $d = Join-Path $Don $chunk[$i].Name
    if (Test-Path $d) { $a = [System.Drawing.Image]::FromFile($d); $g.DrawImage($a, 0, $i * $h, $w, $h); $a.Dispose() }
    $a = [System.Drawing.Image]::FromFile($chunk[$i].FullName); $g.DrawImage($a, $w, $i * $h, $w, $h); $a.Dispose()
    $g.DrawString($chunk[$i].BaseName, $font, [System.Drawing.Brushes]::White, 4, $i * $h + 2)
  }
  $bmp.Save((Join-Path $Out ('pair_{0:D2}.png' -f ($s / $Rows)))); $g.Dispose(); $bmp.Dispose()
}
"pairs: $([Math]::Ceiling($pngs.Count / $Rows))"
