# Stack PNGs of equal size vertically into one sheet. usage: stack_png.ps1 <out.png> <w> <h> <png> [<png> ...]
param([string]$OutPng, [int]$W, [int]$H, [Parameter(ValueFromRemainingArguments=$true)][string[]]$Pngs)
Add-Type -AssemblyName System.Drawing
$bmp = New-Object System.Drawing.Bitmap $W, ($H * $Pngs.Count)
$g = [System.Drawing.Graphics]::FromImage($bmp); $g.Clear([System.Drawing.Color]::FromArgb(110,110,115))
$font = New-Object System.Drawing.Font 'Arial', 16
for ($i = 0; $i -lt $Pngs.Count; $i++) {
  $im = [System.Drawing.Image]::FromFile($Pngs[$i]); $g.DrawImage($im, 0, $i * $H, $W, $H); $im.Dispose()
  $g.DrawString([IO.Path]::GetFileNameWithoutExtension($Pngs[$i]), $font, [System.Drawing.Brushes]::White, 4, $i * $H + 4)
}
$bmp.Save($OutPng); $g.Dispose(); $bmp.Dispose()
