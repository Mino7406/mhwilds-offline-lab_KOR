# Draw the README pictures again: cards.html + text.js -> PNG files in the parent folder
#
#   powershell -ExecutionPolicy Bypass -File docs\images\src\render.ps1                    all
#   powershell -ExecutionPolicy Bypass -File docs\images\src\render.ps1 -Card 03_install   one
#
# To change wording edit text.js and run this again, for example before a release that changes the menu.
# Needs only Edge (part of Windows) or Chrome; nothing is installed or downloaded.
# A card whose text runs out of its box is reported as BAD and the script fails. Look at the PNG files too.
param([string]$Card)
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Drawing

$out = Split-Path $PSScriptRoot -Parent
$width = 900
$browser = foreach ($base in ${env:ProgramFiles(x86)}, $env:ProgramFiles, $env:LOCALAPPDATA) {
    foreach ($exe in "Microsoft\Edge\Application\msedge.exe", "Google\Chrome\Application\chrome.exe") {
        $p = Join-Path $base $exe
        if (Test-Path -LiteralPath $p) { $p }
    }
}
$browser = @($browser)[0]
if (-not $browser) { throw "Edge or Chrome was not found" }
$tmp = Join-Path $env:TEMP ("readme_cards_" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory $tmp | Out-Null

function Invoke-Browser([string]$page, [int]$height, [string]$job) {
    $id = [guid]::NewGuid().ToString("N")
    $a = @("--headless=new", "--disable-gpu", "--no-first-run", "--hide-scrollbars", "--disable-extensions",
           "--disable-background-networking", "--disable-sync", "--force-device-scale-factor=1",
           "--default-background-color=00000000", "`"--user-data-dir=$tmp\$id`"", "--window-size=$width,$height", $job, "`"$page`"")
    $proc = Start-Process $browser -ArgumentList $a -RedirectStandardOutput "$tmp\$id.out" -RedirectStandardError "$tmp\$id.err" -PassThru -WindowStyle Hidden
    if (-not $proc.WaitForExit(30000)) {
        & taskkill /T /F /PID $proc.Id | Out-Null      # only the browser started here
        throw "The browser did not finish within 30 seconds. Try again"
    }
    # shared read: a child process may keep the file open for a moment
    $r = New-Object System.IO.StreamReader ([System.IO.File]::Open("$tmp\$id.out", "Open", "Read", "ReadWrite"))
    try { $r.ReadToEnd() } finally { $r.Dispose() }
}

$bad = @(); $made = 0
try {
    # show all cards on one page, measure them, take one screenshot and cut it into the cards
    $page = ([uri](Join-Path $PSScriptRoot "cards.html")).AbsoluteUri
    $dom = Invoke-Browser $page 1200 "--dump-dom"
    $cards = [System.Net.WebUtility]::HtmlDecode([regex]::Match($dom, 'data-cards="([^"]*)"').Groups[1].Value) | ConvertFrom-Json
    if (-not $cards) { throw "The page did not load. Is text.js valid?" }
    $height = ($cards | ForEach-Object { $_.top + $_.height } | Measure-Object -Maximum).Maximum
    Invoke-Browser $page $height "`"--screenshot=$tmp\sheet.png`"" | Out-Null
    $sheet = [System.Drawing.Bitmap]::FromFile("$tmp\sheet.png")
    try {
        if ($sheet.Width -ne $width -or $sheet.Height -ne $height) { throw "Wrong screenshot size: $($sheet.Width)x$($sheet.Height), needed ${width}x$height" }
        foreach ($c in $cards) {
            if ($Card -and $c.name -ne $Card) { continue }
            $cut = $sheet.Clone((New-Object System.Drawing.Rectangle 0, $c.top, $width, $c.height), $sheet.PixelFormat)
            $cut.Save((Join-Path $out ($c.name + ".png")), [System.Drawing.Imaging.ImageFormat]::Png)
            $cut.Dispose(); $made++
            Write-Host ("{0,-4}{1} {2}x{3} {4}" -f $(if ($c.clipped) { "BAD" } else { "ok" }), $c.name, $width, $c.height, $c.clipped)
            if ($c.clipped) { $bad += $c.name }
        }
    } finally { $sheet.Dispose() }
} finally { Remove-Item -LiteralPath $tmp -Recurse -Force -ErrorAction SilentlyContinue }
if (-not $made) { throw "No such picture: $Card" }
if ($bad) { Write-Host ("Text does not fit: " + ($bad -join ", ")) -ForegroundColor Red; exit 1 }
