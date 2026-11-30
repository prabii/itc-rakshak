param([string]$In, [string]$Pdf, [string]$PngDir)
$pp = New-Object -ComObject PowerPoint.Application
$p = $pp.Presentations.Open($In, $true, $false, $false)
$p.SaveAs($Pdf, 32)
if ($PngDir) { New-Item -ItemType Directory -Force $PngDir | Out-Null; foreach ($s in $p.Slides) { $s.Export((Join-Path $PngDir ("s{0:D2}.png" -f $s.SlideIndex)), "PNG", 1600, 900) } }
$p.Close(); $pp.Quit()
