# Accessory detection scan of all donors (flat-colour head renders + contact sheets), low priority.
# usage: powershell -File scan_all.ps1 <out_dir> [parts=4] [only=a,b,c]
param([string]$Out, [int]$Parts = 4, [string]$Only = '')
$L = Split-Path -Parent $MyInvocation.MyCommand.Path
$B52 = 'C:\Program Files\Blender Foundation\Blender 5.2\blender.exe'
New-Item -ItemType Directory -Force $Out | Out-Null
$ps = @()
for ($k = 0; $k -lt $Parts; $k++) {
  $js = Join-Path $Out "scan_$k.json"
  if (Test-Path $js) { Remove-Item $js -Force }
  $a = @('-b', '"<ART>\Barbara Genshin Shaded\Barbara.blend"', '--python', "`"$L\build_lineup.py`"", '--', "`"$L\jobs2.json`"", "`"$L\scan_out.blend`"", "`"$js`"", "`"tex=$L\test5\tex2`"", 'reuse_tex=1', 'scanacc=1', "`"scanrender=$Out`"", "part=$k/$Parts")
  if ($Only) { $a += "`"only=$Only`"" }
  $p = Start-Process -FilePath $B52 -ArgumentList $a -RedirectStandardOutput (Join-Path $Out "scan_$k.log") -RedirectStandardError (Join-Path $Out "scan_$k.err") -NoNewWindow -PassThru
  try { $p.PriorityClass = 'BelowNormal' } catch {}
  $ps += $p
}
$ps | Wait-Process
for ($k = 0; $k -lt $Parts; $k++) { "part $k : json $(Test-Path (Join-Path $Out "scan_$k.json")) measured $((Select-String -Path (Join-Path $Out "scan_$k.log") -Pattern 'MEASURED').Count)" }
Add-Type -AssemblyName System.Drawing
$pngs = @(Get-ChildItem $Out -Filter *.png | Where-Object { $_.Name -notlike 'sheet*' } | Sort-Object { $_.BaseName.Substring(4) })
$per = 16; $cw = 900; $ch = 300
$font = New-Object System.Drawing.Font 'Arial', 15, ([System.Drawing.FontStyle]::Bold)
for ($s = 0; $s -lt $pngs.Count; $s += $per) {
  $chunk = @($pngs[$s..([Math]::Min($s + $per, $pngs.Count) - 1)])
  $bmp = New-Object System.Drawing.Bitmap ($cw * 2), ($ch * [Math]::Ceiling($chunk.Count / 2))
  $g = [System.Drawing.Graphics]::FromImage($bmp); $g.Clear([System.Drawing.Color]::FromArgb(60, 60, 64))
  for ($i = 0; $i -lt $chunk.Count; $i++) {
    $x = ($i % 2) * $cw; $y = [Math]::Floor($i / 2) * $ch
    $a = [System.Drawing.Image]::FromFile($chunk[$i].FullName); $g.DrawImage($a, $x, $y, $cw, $ch); $a.Dispose()
    $g.DrawString($chunk[$i].BaseName.Substring(4), $font, [System.Drawing.Brushes]::Yellow, $x + 4, $y + 2)
  }
  $bmp.Save((Join-Path $Out ('sheet_{0:D2}.png' -f ($s / $per)))); $g.Dispose(); $bmp.Dispose()
}
"pngs $($pngs.Count)"
