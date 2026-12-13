$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Drawing

$root = Split-Path -Parent $PSScriptRoot
$out = Join-Path $PSScriptRoot "nafas-studio-x-thumbnail.png"
$logoPath = Join-Path $root "assets\syria-made.png"
$bmp = [System.Drawing.Bitmap]::new(1280, 720, [System.Drawing.Imaging.PixelFormat]::Format32bppArgb)
$g = [System.Drawing.Graphics]::FromImage($bmp)
$g.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::AntiAlias
$g.TextRenderingHint = [System.Drawing.Text.TextRenderingHint]::AntiAliasGridFit

$bg = [System.Drawing.Color]::FromArgb(255, 12, 25, 19)
$panel = [System.Drawing.Color]::FromArgb(255, 20, 38, 29)
$lime = [System.Drawing.Color]::FromArgb(255, 183, 240, 104)
$white = [System.Drawing.Color]::FromArgb(255, 246, 248, 244)
$muted = [System.Drawing.Color]::FromArgb(255, 170, 187, 175)
$green = [System.Drawing.Color]::FromArgb(255, 57, 165, 105)
$g.Clear($bg)

# Soft brand glow and a clean title band.
$glow = [System.Drawing.Drawing2D.LinearGradientBrush]::new(
    [System.Drawing.Rectangle]::new(0, 0, 1280, 720),
    [System.Drawing.Color]::FromArgb(85, 31, 116, 72),
    [System.Drawing.Color]::FromArgb(0, 12, 25, 19), 25)
$g.FillRectangle($glow, 0, 0, 1280, 720)
$glow.Dispose()

$titleFont = [System.Drawing.Font]::new("Segoe UI", 53, [System.Drawing.FontStyle]::Bold, [System.Drawing.GraphicsUnit]::Pixel)
$subFont = [System.Drawing.Font]::new("Segoe UI", 23, [System.Drawing.FontStyle]::Regular, [System.Drawing.GraphicsUnit]::Pixel)
$cardFont = [System.Drawing.Font]::new("Segoe UI", 20, [System.Drawing.FontStyle]::Bold, [System.Drawing.GraphicsUnit]::Pixel)
$smallFont = [System.Drawing.Font]::new("Segoe UI", 16, [System.Drawing.FontStyle]::Regular, [System.Drawing.GraphicsUnit]::Pixel)
$brandFont = [System.Drawing.Font]::new("Segoe UI", 22, [System.Drawing.FontStyle]::Bold, [System.Drawing.GraphicsUnit]::Pixel)
$right = [System.Drawing.StringFormat]::new()
$right.Alignment = [System.Drawing.StringAlignment]::Near
$right.LineAlignment = [System.Drawing.StringAlignment]::Center
$right.FormatFlags = [System.Drawing.StringFormatFlags]::DirectionRightToLeft
$center = [System.Drawing.StringFormat]::new()
$center.Alignment = [System.Drawing.StringAlignment]::Center
$center.LineAlignment = [System.Drawing.StringAlignment]::Center
function New-RoundedPath([System.Drawing.Rectangle]$rectangle, [int]$radius) {
    $path = [System.Drawing.Drawing2D.GraphicsPath]::new()
    $d = $radius * 2
    $path.AddArc($rectangle.X, $rectangle.Y, $d, $d, 180, 90)
    $path.AddArc($rectangle.Right - $d, $rectangle.Y, $d, $d, 270, 90)
    $path.AddArc($rectangle.Right - $d, $rectangle.Bottom - $d, $d, $d, 0, 90)
    $path.AddArc($rectangle.X, $rectangle.Bottom - $d, $d, $d, 90, 90)
    $path.CloseFigure()
    return $path
}

# Wordmark and creator identity.
$g.DrawString("نَفَس Studio", $brandFont, [System.Drawing.Brushes]::White, [System.Drawing.RectangleF]::new(48, 42, 1184, 48), $right)
$g.FillRectangle([System.Drawing.SolidBrush]::new($lime), 44, 49, 8, 58)
$g.DrawString("تنظيف ذكي للصوت والفيديو", $smallFont, [System.Drawing.SolidBrush]::new($muted), [System.Drawing.RectangleF]::new(48, 92, 1184, 33), $right)

$g.DrawString("خلّ صوتك صافي", $titleFont, [System.Drawing.SolidBrush]::new($white), [System.Drawing.RectangleF]::new(48, 160, 1184, 74), $right)
$g.DrawString("قص السكتات والتكرار… مع الحفاظ على أطراف الكلمات", $subFont, [System.Drawing.SolidBrush]::new($lime), [System.Drawing.RectangleF]::new(48, 244, 1184, 45), $right)

# Four readable feature cards.
$cards = @(
    @{X=48; Text="إزالة السكتات"},
    @{X=349; Text="رصد النحنحة"},
    @{X=650; Text="تصحيح التكرار"},
    @{X=951; Text="كابتشن عربي"}
)
foreach ($card in $cards) {
    $rect = [System.Drawing.Rectangle]::new($card.X, 353, 281, 72)
    $path = New-RoundedPath $rect 14
    $g.FillPath([System.Drawing.SolidBrush]::new($panel), $path)
    $g.DrawPath([System.Drawing.Pen]::new([System.Drawing.Color]::FromArgb(255, 50, 76, 59), 1), $path)
    $path.Dispose()
    $g.FillEllipse([System.Drawing.SolidBrush]::new($lime), $card.X + 20, 383, 11, 11)
    $g.DrawString($card.Text, $cardFont, [System.Drawing.SolidBrush]::new($white), [System.Drawing.RectangleF]::new($card.X + 30, 358, 235, 62), $center)
}

# Waveform motif anchors the lower half without competing with the text.
$g.DrawLine([System.Drawing.Pen]::new([System.Drawing.Color]::FromArgb(255, 43, 64, 50), 1), 48, 467, 1232, 467)
$rand = [System.Random]::new(71)
for ($i = 0; $i -lt 156; $i++) {
    $x = 56 + ($i * 7.5)
    $h = 12 + $rand.Next(12, 73)
    if (($i % 19) -lt 3) { $h = 8 + $rand.Next(0, 8) }
    $pen = [System.Drawing.Pen]::new([System.Drawing.Color]::FromArgb(210, $green), 3)
    $g.DrawLine($pen, [single]$x, [single](520 - $h / 2), [single]$x, [single](520 + $h / 2))
    $pen.Dispose()
}
$g.DrawString("معالجة محلية • خصوصيتك محفوظة • مجاني ومفتوح المصدر", $smallFont, [System.Drawing.SolidBrush]::new($muted), 48, 624)
$g.DrawString("creators.sa/a7atem", $smallFont, [System.Drawing.SolidBrush]::new($lime), 1033, 624)

$logo = [System.Drawing.Image]::FromFile($logoPath)
$g.DrawImage($logo, 49, 662, 170, 43)
$logo.Dispose()

$bmp.Save($out, [System.Drawing.Imaging.ImageFormat]::Png)
$center.Dispose(); $right.Dispose(); $titleFont.Dispose(); $subFont.Dispose(); $cardFont.Dispose(); $smallFont.Dispose(); $brandFont.Dispose(); $g.Dispose(); $bmp.Dispose()
Write-Host "Created $out"
