# 크래시 로그 보내기: 게임이 튕긴 회차의 로그·덤프를 ZIP 하나로 묶는다 (텍스트의 사용자·PC 이름은 <USER>·<PC> 로 바꿈).
# 묻고 나서만 개발자 디스코드로 보낸다 (_b\crash_relay.txt 에 주소가 있을 때만). 바탕화면 ZIP 은 지우지 않는다.
#   crashlog.ps1            고급 메뉴: 바탕화면 ZIP 만들기 -> 파일 목록 -> 보낼까요 (Y/N)
#   crashlog.ps1 -Check     키트를 켤 때, 메뉴보다 먼저: 지난번 확인 뒤 새 크래시가 있으면 한 번만 묻는다
#                           Y = 임시 폴더에 ZIP 을 만들어 바로 보냄 (실패하면 ZIP 을 바탕화면으로), N = 아무것도 안 함
#                           Y 든 N 이든 그 크래시는 다시 묻지 않는다. 주소가 없으면 "바탕화면에 저장할까요" 로 묻는다
# 답은 Y 나 N 만 받는다 (대소문자 무관). 엔터나 다른 키는 다시 묻는다 (사용자 지시).
# 시험용 인자: -GameDir -OutDir -RelayFile -StateFile -NoExplorer (답은 표준 입력으로 넣는다)
param(
    [switch]$Check,
    [string]$GameDir,
    [string]$OutDir,
    [string]$RelayFile,
    [string]$StateFile,
    [switch]$NoExplorer
)

. (Join-Path $PSScriptRoot "common.ps1")
$ErrorActionPreference = "Stop"
$P = Get-KitPaths
$MaxSend = 8MB
if (-not $RelayFile) { $RelayFile = Join-Path $P.Core "crash_relay.txt" }
if (-not $StateFile) { $StateFile = Join-Path $P.Core "crash_checked.txt" }
if (-not $OutDir) { $OutDir = [Environment]::GetFolderPath("Desktop") }
if (-not $GameDir) { $GameDir = Get-GameDir }       # 기억한 폴더 -> 스팀 라이브러리 -> 드라이브 순으로 찾는다, 묻지 않음 (F57)
$Utf8 = New-Object System.Text.UTF8Encoding($false)

# Y 나 N 만 받는다 (대소문자 무관). 엔터만 치거나 다른 키를 누르면 다시 묻는다: 잘못 눌러 보내거나 넘기지 않게
function Ask([string]$question, [string]$note) {
    Write-Host ("  " + $question)
    if ($note) { Write-Host ("  " + $note) -ForegroundColor DarkGray }
    while ($true) {
        $a = Read-Host "  Y/N"
        if ($null -eq $a) { return $false }          # input closed (not a console): never loop forever
        $a = $a.Trim().ToUpper()
        if ($a -eq "Y") { return $true }
        if ($a -eq "N") { return $false }
        Write-Host ("  " + (Tr "Y 또는 N을 입력하세요" "Please type Y or N")) -ForegroundColor Yellow
    }
}

function Wait-Menu { Write-Host ""; [void](Read-Host (Tr "  Enter 를 누르면 메뉴로" "  Press Enter for the menu")) }

function Get-FreeName([string]$dir, [string]$stem) {
    $p = Join-Path $dir ($stem + ".zip"); $n = 2
    while (Test-Path -LiteralPath $p) { $p = Join-Path $dir ($stem + "-" + $n + ".zip"); $n++ }
    return $p
}

# ---- 크래시 흔적: reframework_crash.dmp 와 CrashReport\<날짜> 폴더 ----
function Get-CrashTime([string]$game) {
    $times = @()
    $dmp = Join-Path $game "reframework_crash.dmp"
    if (Test-Path -LiteralPath $dmp) { $times += (Get-Item -LiteralPath $dmp).LastWriteTime }
    $cr = Join-Path $game "CrashReport"
    if (Test-Path -LiteralPath $cr) {
        $d = Get-ChildItem -LiteralPath $cr -Directory -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending | Select-Object -First 1
        if ($d) { $times += $d.LastWriteTime }
    }
    if ($times.Count -eq 0) { return $null }
    return ($times | Sort-Object -Descending | Select-Object -First 1)
}

function Get-CheckedTime {
    try {
        if (Test-Path -LiteralPath $StateFile) {
            return [datetime]::ParseExact(([IO.File]::ReadAllText($StateFile)).Trim(), "o", [Globalization.CultureInfo]::InvariantCulture,
                                          [Globalization.DateTimeStyles]::RoundtripKind)
        }
    } catch { }
    return $null
}

function Set-CheckedTime { try { [IO.File]::WriteAllText($StateFile, (Get-Date).ToString("o"), $Utf8) } catch { } }

# ---- 사용자 이름·PC 이름 가리기 (텍스트 파일만) ----
function Hide-Personal([string]$text) {
    $text = [regex]::Replace($text, '(?i)([A-Z]:[\\/]+Users[\\/]+)[^\\/\r\n"''<>|]+', '${1}<USER>')
    foreach ($name in @($env:USERNAME, $env:COMPUTERNAME)) {
        if ($name -and $name.Length -ge 3) {
            $tag = if ($name -eq $env:COMPUTERNAME) { "<PC>" } else { "<USER>" }
            $text = [regex]::Replace($text, '(?i)(?<![A-Za-z0-9])' + [regex]::Escape($name) + '(?![A-Za-z0-9])', $tag)
        }
    }
    return $text
}

function Copy-Text([string]$src, [string]$dst) {
    $raw = [IO.File]::ReadAllBytes($src)
    $text = [Text.Encoding]::UTF8.GetString($raw)
    [IO.File]::WriteAllText($dst, (Hide-Personal $text), $Utf8)
}

# ---- 튕긴 회차의 로그: 예외 기록이 있는 쪽 (게임을 다시 켜면 .prev.txt 로 바뀐다) ----
function Get-CrashLog([string]$game) {
    foreach ($n in @("re2_framework_log.txt", "re2_framework_log.prev.txt")) {
        $f = Join-Path $game $n
        if ((Test-Path -LiteralPath $f) -and (Select-String -LiteralPath $f -SimpleMatch "Exception occurred" -Quiet)) { return $f }
    }
    return $null
}

function Get-Label([string]$s) {
    if (-not $s) { return "?" }
    $t = ($s -replace '[^A-Za-z0-9._:+\- ]', '').Trim()
    if ($t.Length -gt 80) { $t = $t.Substring(0, 80) }
    if (-not $t) { return "?" }
    return $t
}

# 로그 줄 앞의 시각 "[2026-12-22 18:01:34.326]" (게임 PC 의 현지 시각). 없으면 $null
function Get-LineTime([string]$l) {
    if ($l -notmatch '^\[(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)') { return $null }
    $t = [datetime]::MinValue
    if ([datetime]::TryParseExact($Matches[1], "yyyy-MM-dd HH:mm:ss", [Globalization.CultureInfo]::InvariantCulture,
                                  [Globalization.DateTimeStyles]::None, [ref]$t)) { return $t }
    return $null
}

# Windows 예외 코드 이름 (로그의 "Exception occurred: <코드>")
$ExceptionNames = @{ "c0000005" = "access violation"; "80000003" = "breakpoint"; "c0000409" = "fail fast";
                     "c00000fd" = "stack overflow"; "c0000374" = "heap corruption"; "e06d7363" = "C++ exception";
                     "c000001d" = "illegal instruction"; "c0000094" = "divide by zero" }

# REFramework 가 예외 뒤에 적는 호출 스택: "Call stack:" 다음에 " 이름" 줄과 "  경로 + 0x오프셋" 줄이 번갈아 온다
function Get-StackFrames([string[]]$lines, [int]$from) {
    $frames = New-Object System.Collections.Generic.List[object]
    $in = $false; $name = $null
    for ($j = $from; $j -lt $lines.Count; $j++) {
        $l = $lines[$j]
        if (-not $in) { if ($l -match '\] Call stack:') { $in = $true }; continue }
        if ($l -match '^\s+(\S.*?) \+ 0x([0-9a-fA-F]+)\s*$') {
            $frames.Add(@{ Name = $name; Module = [IO.Path]::GetFileName($Matches[1].Trim()); Off = $Matches[2].ToLower() })
            $name = $null
        } elseif ($l -match '^ (\S.*)$') { $name = $Matches[1].Trim() }
        elseif ($l.StartsWith("[") -and $frames.Count -gt 0) { break }
    }
    return ,$frames
}

# 예외 주소가 게임 exe 밖일 때 (DebugBreak, DLL 안): "<종류> at <모듈>+0x.., game MonsterHunterWilds.exe+0x.."
# 게임 감시 스레드가 멈춘 게임을 DebugBreak 로 끝낸 꼴이면 "hang: watchdog DebugBreak at MonsterHunterWilds.exe+0x.."
#   멈춤 = 화면이 안 그려져 REFramework 가 D3D 를 다시 거는 "Last chance encountered for hooking" 이 예외 앞 90초 안에 2번 이상
#   (15k, 2026-12-22: 109014 멈춤 ZIP 이 "crash: ?" 였다. 예외는 KERNELBASE DebugBreak, 부른 곳 exe+0xe1560ba)
function Get-OutsideCrash([string[]]$lines, [int]$at, [string]$code, $rip, $time) {
    $kind = $ExceptionNames[$code]
    if (-not $kind) { $kind = "exception " + $code }
    $frames = Get-StackFrames $lines $at
    $k = -1
    for ($j = 0; $j -lt $frames.Count; $j++) { if ($frames[$j].Name -eq "KiUserExceptionDispatcher") { $k = $j } }
    $fault = $null; $gf = $null
    if ($k + 1 -lt $frames.Count) { $fault = $frames[$k + 1] }
    for ($j = $k + 1; $j -lt $frames.Count; $j++) { if ($frames[$j].Module -eq "MonsterHunterWilds.exe") { $gf = $frames[$j]; break } }
    $where = "?"
    if ($fault) { $where = $fault.Module + "+0x" + $fault.Off }
    elseif ($rip -ne $null) {         # 스택이 없으면 예외 뒤 "Module: <주소> <경로>" 줄로
        for ($j = $at; $j -lt $lines.Count; $j++) {
            if ($lines[$j] -match '\] Module:\s*([0-9a-fA-F]+)\s+(.+)$') {
                $mb = [Convert]::ToInt64($Matches[1], 16)
                if ($rip -ge $mb) { $where = [IO.Path]::GetFileName($Matches[2].Trim()) + "+0x" + ($rip - $mb).ToString("x") }
                break
            }
        }
    }
    if ($code -eq "80000003" -and $fault -and $fault.Name -eq "DebugBreak" -and $gf) {
        $last = 0
        if ($time) {
            for ($j = $at - 1; $j -ge 0; $j--) {
                $t = Get-LineTime $lines[$j]
                if ($t -eq $null) { continue }
                if (($time - $t).TotalSeconds -gt 90) { break }
                if ($lines[$j] -match 'Last chance encountered for hooking') { $last++ }
            }
        }
        $pre = if ($last -ge 2) { "hang: watchdog DebugBreak at " } else { "DebugBreak at " }
        return $pre + "MonsterHunterWilds.exe+0x" + $gf.Off
    }
    $s = $kind + " at " + $where
    if ($gf) { $s += ", game MonsterHunterWilds.exe+0x" + $gf.Off }
    return $s
}

# 크래시 위치 "MonsterHunterWilds.exe+0x..." (exe 밖이면 Get-OutsideCrash), 퀘스트 번호, 몬스터 이름(offline_lab_quests 의
# 파일 이름), 예외 시각(Time, 로그 줄의 시각)
function Get-CrashInfo([string]$game, [string]$log) {
    $info = @{ Crash = "?"; Mission = "?"; Monster = "?"; Time = $null }
    if (-not $log) { return $info }
    $lines = [IO.File]::ReadAllLines($log)
    $base = $null; $size = $null; $rip = $null; $mission = $null; $code = $null; $at = -1
    for ($i = 0; $i -lt $lines.Count; $i++) {
        $l = $lines[$i]
        if ($l -match 'Game Module Addr:\s*([0-9a-fA-F]+)') { $base = [Convert]::ToInt64($Matches[1], 16) }
        elseif ($l -match 'Game Module Size:\s*([0-9a-fA-F]+)') { $size = [Convert]::ToInt64($Matches[1], 16) }
        elseif ($l -match '\[SizeSeed\] mission (\d+)') { $mission = $Matches[1] }
        elseif ($l -match 'Exception occurred:\s*([0-9a-fA-F]+)') { $code = $Matches[1].ToLower(); $info.Time = Get-LineTime $l }
        elseif ($l -match 'RIP \(exception record\):\s*([0-9a-fA-F]+)') { $rip = [Convert]::ToInt64($Matches[1], 16); $at = $i; break }
    }
    if ($rip -ne $null -and $base -ne $null -and $size -ne $null -and $rip -ge $base -and $rip -lt ($base + $size)) {
        $info.Crash = "MonsterHunterWilds.exe+0x" + ($rip - $base).ToString("x")
    } elseif ($at -ge 0) {
        try { $info.Crash = Get-OutsideCrash $lines $at $code $rip $info.Time } catch { }
    }
    if ($mission) {
        $info.Mission = $mission
        $qdir = Join-Path $game "reframework\data\offline_lab_quests"
        foreach ($q in @(Get-ChildItem -LiteralPath $qdir -Filter *.json -ErrorAction SilentlyContinue)) {
            try {
                $j = [IO.File]::ReadAllText($q.FullName) | ConvertFrom-Json
                if (@($j.missions) -contains [int]$mission) { $info.Monster = $q.BaseName; break }
            } catch { }
        }
    }
    return $info
}

# 까닭을 아는 크래시 자리 (베타 1.110.2.0). 모르면 빈 글.
#   +0xe79eca3: 패드를 찾는 시작 코드가 비어 있는 SteamInput() 을 부름 = 스팀이 꺼져 있거나 게임이 스팀에 닿지 못함 (켠 지 9초, 12-26·12-28)
function Get-KnownCause([string]$crash) {
    if ($crash -eq "MonsterHunterWilds.exe+0xe79eca3") { return "스팀 연결 실패 (Steam connection failed)" }
    return ""
}

# 본편 셰이더 팩(retail_shaders, 15l부터 필수)의 파일을 이 키트의 목록과 SHA-256으로 대조: "retail shaders: 35/35"
function Get-ShaderLine([string]$game) {
    $pk = Join-Path (Split-Path $P.Tools -Parent) "content\retail_shaders.json"
    if (-not (Test-Path -LiteralPath $pk)) { return "retail shaders: no pack in this kit" }
    try { $files = @(([IO.File]::ReadAllText($pk) | ConvertFrom-Json).files) } catch { return "retail shaders: ?" }
    $sha = [Security.Cryptography.SHA256]::Create()
    $ok = 0
    foreach ($it in $files) {
        $path = Join-Path $game ($it.path -replace '/', '\')
        if (-not (Test-Path -LiteralPath $path)) { continue }
        $s = [IO.File]::OpenRead($path)
        try { $h = -join ($sha.ComputeHash($s) | ForEach-Object { $_.ToString("x2") }) } finally { $s.Dispose() }
        if ($h -eq $it.sha) { $ok++ }
    }
    return ("retail shaders: " + $ok + "/" + $files.Count)
}

# 설치 기록과 디스크 파일 비교 (SHA-256): 정상·다름·없음 개수
function Get-ContentSummary([string]$game) {
    $f = Join-Path $game "_offline_lab_content\installed.json"
    if (-not (Test-Path -LiteralPath $f)) { return @("content: not installed") }
    $rec = [IO.File]::ReadAllText($f) | ConvertFrom-Json
    $ok = 0; $bad = New-Object System.Collections.Generic.List[string]; $miss = New-Object System.Collections.Generic.List[string]
    $sha = [Security.Cryptography.SHA256]::Create()
    $names = @($rec.PSObject.Properties.Name)
    $i = 0
    foreach ($rel in $names) {
        $i++
        if ($i % 1000 -eq 0) { Write-Host ("    " + (Tr "설치 파일 점검 " "Checking installed files ") + $i + "/" + $names.Count) -ForegroundColor DarkGray }
        $want = $rec.$rel.sha
        $path = Join-Path $game ($rel -replace '/', '\')
        if (-not (Test-Path -LiteralPath $path)) { $miss.Add($rel); continue }
        $s = [IO.File]::OpenRead($path)
        try { $h = -join ($sha.ComputeHash($s) | ForEach-Object { $_.ToString("x2") }) } finally { $s.Dispose() }
        if ($h -eq $want) { $ok++ } else { $bad.Add($rel) }
    }
    $out = @("content: files " + $names.Count + " ok " + $ok + " changed " + $bad.Count + " missing " + $miss.Count)
    foreach ($r in ($bad | Select-Object -First 20)) { $out += "  changed " + $r }
    foreach ($r in ($miss | Select-Object -First 20)) { $out += "  missing " + $r }
    return $out
}

# 게임의 그래픽 설정 (1.2.1): config.ini 에서 그래픽 구역만 골라 graphics.txt 로 넣는다. 모니터 목록·CPU·소리·입력 구역은 넣지 않는다.
# 라데온에서만 몬스터가 까맣게 보인다는 제보가 있었는데, 설정을 알 수 없어 원인을 가르지 못했다.
function Get-GraphicsText([string]$game) {
    $out = @()
    $ini = Join-Path $game "config.ini"
    if (Test-Path -LiteralPath $ini) {
        $keep = $false
        foreach ($l in [IO.File]::ReadAllLines($ini)) {
            if ($l -match '^\s*\[(.+)\]\s*$') { $keep = $Matches[1] -match '^(Graphics(/.+)?|Render|Render/Adapter|RenderConfig|RenderDeviceDirectX12)$' }
            if ($keep -and $l.Trim()) { $out += $l }
        }
    }
    $fw = Join-Path $game "re2_fw_config.txt"
    if (Test-Path -LiteralPath $fw) {
        $out += "[REFramework]"
        $out += @([IO.File]::ReadAllLines($fw) | Where-Object { $_ -match '^Loose(File|Texture)Loader_\w+=' })
    }
    return ($out -join "`r`n")
}

function Get-SystemLines {
    $out = @()
    try {
        $os = Get-CimInstance Win32_OperatingSystem
        $out += "windows: " + $os.Caption + " " + $os.Version + " (build " + $os.BuildNumber + ")"
    } catch { $out += "windows: " + [Environment]::OSVersion.VersionString }
    try {
        $g = @(Get-CimInstance Win32_VideoController | ForEach-Object { $_.Name + " / driver " + $_.DriverVersion })
        $out += "gpu: " + ($g -join "; ")
    } catch { $out += "gpu: ?" }
    return $out
}

# 이번 크래시의 CrashReport\<yyyy_MMdd_HHmm> 폴더 (게임이 만든다). 크래시 시각(로그의 예외 시각, 없으면
# reframework_crash.dmp 시각) 앞뒤 10분 안에서 가장 가까운 것. 시각을 모르면 로그가 시작된 뒤의 가장 새 폴더.
# 없으면 $null: 옛 크래시의 보고는 넣지 않는다 (15k, 2026-12-22: 12-20 폴더가 12-22 멈춤 ZIP 에 들어갔다)
function Get-FolderTime($d) {
    $t = [datetime]::MinValue
    if ([datetime]::TryParseExact($d.Name, "yyyy_MMdd_HHmm", [Globalization.CultureInfo]::InvariantCulture,
                                  [Globalization.DateTimeStyles]::None, [ref]$t)) { return $t }
    return $d.LastWriteTime
}

function Get-CrashReportDir([string]$game, $time) {
    $cr = Join-Path $game "CrashReport"
    if (-not (Test-Path -LiteralPath $cr)) { return $null }
    $dirs = @(Get-ChildItem -LiteralPath $cr -Directory -ErrorAction SilentlyContinue)
    if ($dirs.Count -eq 0) { return $null }
    if (-not $time) {
        $dmp = Join-Path $game "reframework_crash.dmp"
        if (Test-Path -LiteralPath $dmp) { $time = (Get-Item -LiteralPath $dmp).LastWriteTime }
    }
    if ($time) {
        $best = $null; $gap = 11.0
        foreach ($d in $dirs) {
            $g = [Math]::Abs(((Get-FolderTime $d) - $time).TotalMinutes)
            if ($g -le 10 -and $g -lt $gap) { $best = $d; $gap = $g }
        }
        return $best
    }
    $start = $null
    foreach ($n in @("re2_framework_log.prev.txt", "re2_framework_log.txt")) {
        $f = Join-Path $game $n
        if (-not (Test-Path -LiteralPath $f)) { continue }
        foreach ($l in @(Get-Content -LiteralPath $f -TotalCount 20 -Encoding UTF8)) { $start = Get-LineTime $l; if ($start) { break } }
        if ($start) { break }
    }
    $newest = $dirs | Sort-Object { Get-FolderTime $_ } -Descending | Select-Object -First 1
    if ($start -and (Get-FolderTime $newest) -lt $start.AddMinutes(-1)) { return $null }
    return $newest
}

function New-CrashZip([string]$game, [string]$Dir, [switch]$NoDumps) {
    if (-not $Dir) { $Dir = $OutDir }
    $zip = Get-FreeName $Dir ("mhwilds-crash-" + (Get-Date -Format "yyyyMMdd-HHmm"))
    $stage = Join-Path ([IO.Path]::GetTempPath()) ("mhwilds-crash-" + [Guid]::NewGuid().ToString("N"))
    New-Item -ItemType Directory -Force -Path $stage | Out-Null
    try {
        $log = Get-CrashLog $game
        foreach ($nm in @("re2_framework_log.txt", "re2_framework_log.prev.txt")) {
            $f = Join-Path $game $nm
            if (Test-Path -LiteralPath $f) { Copy-Text $f (Join-Path $stage $nm) }
        }
        # 게임 화면에 노란 글로 뜬 없는 파일의 경로 (1.3.0). REFramework 가 적고 게임을 켤 때 비운다. 비어 있으면 넣지 않는다
        try {
            $f = Join-Path $game "reframework_faulty_files.txt"
            if ((Test-Path -LiteralPath $f) -and (Get-Item -LiteralPath $f).Length -gt 0) { Copy-Text $f (Join-Path $stage "reframework_faulty_files.txt") }
        } catch { }                                          # 게임이 쓰는 중이라 못 읽어도 로그는 보낸다
        $dmp = Join-Path $game "reframework_crash.dmp"
        if (-not $NoDumps -and (Test-Path -LiteralPath $dmp)) { Copy-Item -LiteralPath $dmp -Destination $stage }
        $info = Get-CrashInfo $game $log
        $newest = Get-CrashReportDir $game $info.Time
        $crNote = "none"
        if ($newest) {
            $crNote = $newest.Name
            # CrashReport.txt 와 MiniDump.dmp 만. DxDiag.txt·systeminfo.nfo·event.evtx·ContactId.txt·config.ini 는 넣지 않는다
            $t = Join-Path $newest.FullName "CrashReport.txt"
            if (Test-Path -LiteralPath $t) { Copy-Text $t (Join-Path $stage "CrashReport.txt") }
            $m = Join-Path $newest.FullName "MiniDump.dmp"
            if (-not $NoDumps -and (Test-Path -LiteralPath $m) -and (Get-Item -LiteralPath $m).Length -gt 0) { Copy-Item -LiteralPath $m -Destination $stage }
        } else {
            $cr = Join-Path $game "CrashReport"
            $old = @(Get-ChildItem -LiteralPath $cr -Directory -ErrorAction SilentlyContinue) | Sort-Object { Get-FolderTime $_ } -Descending | Select-Object -First 1
            if ($old) { $crNote = "none (newest " + $old.Name + " is not from this crash)" }
        }
        $state = Join-Path $game "_offline_lab_content"
        foreach ($nm in @("installed.json", "options.json")) {
            $f = Join-Path $state $nm
            if (Test-Path -LiteralPath $f) { Copy-Text $f (Join-Path $stage $nm) }
        }
        try {
            $gfx = Get-GraphicsText $game
            if ($gfx) { [IO.File]::WriteAllText((Join-Path $stage "graphics.txt"), (Hide-Personal ($gfx + "`r`n")), $Utf8) }
        } catch { }                                          # 설정을 못 읽어도 로그는 보낸다
        # F62 고침(플러그인)이 튕긴 회차의 로그에 남긴 한 줄: "[OfflineLabF62] result=1 fixed"
        $fix = "not installed"
        if (Test-Path -LiteralPath (Join-Path $game "reframework\plugins\offline_lab_f62.dll")) { $fix = "installed, no line in the crash log" }
        if ($log) {
            $hit = Select-String -LiteralPath $log -Pattern '\[OfflineLabF62\] (result=.*)$' -Encoding UTF8 | Select-Object -Last 1
            if ($hit) { $fix = $hit.Matches[0].Groups[1].Value.Trim() }
        }
        # 같은 플러그인의 다른 고침들(F100, F103, F104, F105, 역전왕 지도 아이콘, 0식 체력 감소, F86 끝나지 않는 로딩, 방어구 시리즈 탭)이 남긴 한 줄씩: "[OfflineLabPrevRandom] result=1 changed"
        $parts = @()
        foreach ($pf in @(@("attack draw fix", "PrevRandom"), @("monster health fix", "EmHealth"), @("guide line fix", "ListIndex"), @("monster rank fix", "MrId"), @("icon frame fix", "IconFrame"), @("health cut fix", "HpCut"), @("texture file fix", "FileKey"), @("armor tab fix", "ArmorTab"), @("hero proof fix", "HeroProof"), @("hub meal fix", "HubMeal"))) {
            $said = "no line in the crash log"
            if ($log) {
                $hit = Select-String -LiteralPath $log -Pattern ('\[OfflineLab' + $pf[1] + '\] (result=.*)$') -Encoding UTF8 | Select-Object -Last 1
                if ($hit) { $said = $hit.Matches[0].Groups[1].Value.Trim() }
            }
            $parts += ($pf[0] + ": " + $said)
        }
        $opt = "?"
        try { $opt = (@(([IO.File]::ReadAllText((Join-Path $state "options.json")) | ConvertFrom-Json).optional) -join ",") } catch { }
        if (-not $opt) { $opt = "none" }
        # each item in parentheses: "," binds tighter than "+" and would join the strings into one line
        $sum = @(
            ("kit: " + (Get-KitVersion)),
            ("collected: " + (Get-Date -Format "yyyy-MM-dd HH:mm:ss")),
            ("crash: " + $info.Crash)
        ) + @(Get-KnownCause $info.Crash | Where-Object { $_ } | ForEach-Object { "cause: " + $_ }) + @(
            ("mission: " + $info.Mission),
            ("monster: " + $info.Monster),
            ("crash log: " + $(if ($log) { Split-Path $log -Leaf } else { "none" })),
            ("crash report: " + $crNote),
            ("optional packs: " + $opt),
            ("texture close fix: " + $fix)
        ) + $parts + @(Get-ShaderLine $game) + @(Get-SystemLines) + @(Get-ContentSummary $game)
        [IO.File]::WriteAllText((Join-Path $stage "summary.txt"), (Hide-Personal (($sum -join "`r`n") + "`r`n")), $Utf8)
        Add-Type -AssemblyName System.IO.Compression.FileSystem
        [IO.Compression.ZipFile]::CreateFromDirectory($stage, $zip, [IO.Compression.CompressionLevel]::Optimal, $false)
        return @{ Zip = $zip; Info = $info; Files = @(Get-ChildItem -LiteralPath $stage -File | Sort-Object Name) }
    } finally {
        Remove-Item -LiteralPath $stage -Recurse -Force -ErrorAction SilentlyContinue
    }
}

function Show-Manual([string]$zip) {
    Write-Host ""
    Write-Host ("  " + (Tr "이 파일을 디스코드에 올려 주세요: " "Please post this file on Discord: ") + $zip) -ForegroundColor Yellow
    if (-not $NoExplorer) { Start-Process explorer.exe -ArgumentList ('/select,"' + $zip + '"') }
}

function Get-RelayUrl {
    if (-not (Test-Path -LiteralPath $RelayFile)) { return $null }
    $u = ([IO.File]::ReadAllText($RelayFile)).Trim()
    if ($u -notmatch '^https?://[A-Za-z0-9.\-]+(:\d+)?(/[A-Za-z0-9._\-/]*)?$') { return $null }
    return $u.TrimEnd("/")
}

# 보내기: curl.exe 로 POST <주소>/crash. 결과 문구만 돌려준다 (ZIP 은 그대로 둔다)
function Send-Crash([string]$url, [string]$zip, $info) {
    $curl = Join-Path $env:SystemRoot "System32\curl.exe"
    if (-not (Test-Path -LiteralPath $curl)) { return "fail" }
    $failBody = @()
    try {
        $v = (& $curl --version 2>$null | Select-Object -First 1)
        if ($v -match 'curl (\d+)\.(\d+)') { if ([int]$Matches[1] -gt 7 -or ([int]$Matches[1] -eq 7 -and [int]$Matches[2] -ge 76)) { $failBody = @("--fail-with-body") } }
    } catch { }
    $resp = Join-Path ([IO.Path]::GetTempPath()) ("mhwilds-crash-resp-" + [Guid]::NewGuid().ToString("N") + ".txt")
    # curl.exe may not open a path with non-ASCII letters (a Korean Desktop folder): send a copy from an ASCII folder
    $sendZip = $zip
    if ($zip -match '[^\x00-\x7F]') {
        $dir = [IO.Path]::GetTempPath()
        if ($dir -match '[^\x00-\x7F]') { $dir = Join-Path $env:SystemDrive "Users\Public" }
        $sendZip = Join-Path $dir ("mhwilds-crash-send-" + [Guid]::NewGuid().ToString("N") + ".zip")
        Copy-Item -LiteralPath $zip -Destination $sendZip
    }
    $curlArgs = @("-sS") + $failBody + @("-o", $resp, "-w", "%{http_code}", "--max-time", "120", "-X", "POST", ($url + "/crash"),
        "-H", "X-Offline-Lab: crash-v1",
        "-H", "Content-Type: application/zip",
        "-H", ("X-Kit-Version: " + (Get-Label (Get-KitVersion))),
        "-H", ("X-Monster: " + (Get-Label $info.Monster)),
        "-H", ("X-Mission: " + (Get-Label $info.Mission)),
        "-H", ("X-Crash: " + (Get-Label $info.Crash)),
        "--data-binary", ("@" + $sendZip))
    $code = ""
    try {
        $prev = $ErrorActionPreference; $ErrorActionPreference = "Continue"
        $code = (& $curl @curlArgs 2>$null | Out-String).Trim()
        $ErrorActionPreference = $prev
    } catch { $code = "" }
    Remove-Item -LiteralPath $resp -Force -ErrorAction SilentlyContinue
    if ($sendZip -ne $zip) { Remove-Item -LiteralPath $sendZip -Force -ErrorAction SilentlyContinue }   # the copy only
    if ($code -eq "200") { return "sent" }
    if ($code -eq "429") { return "later" }
    return "fail"
}

# 8MB 를 넘으면 덤프를 빼고 다시 만들어 보낸다. Result: sent / later / fail / big (덤프를 빼도 8MB 초과)
function Send-Best([string]$url, [string]$game, $r, [string]$dir) {
    $zip = $r.Zip
    if ((Get-Item -LiteralPath $zip).Length -gt $MaxSend) {
        Write-Info (Tr "파일이 커서 덤프를 빼고 다시 만듭니다." "The file is too large; making it again without the dumps.")
        $zip = (New-CrashZip $game -Dir $dir -NoDumps).Zip
        if ((Get-Item -LiteralPath $zip).Length -gt $MaxSend) { return @{ Result = "big"; NoDumps = $true } }
        return @{ Result = (Send-Crash $url $zip $r.Info); NoDumps = $true }
    }
    return @{ Result = (Send-Crash $url $zip $r.Info); NoDumps = $false }
}

# 고급 메뉴: 바탕화면 ZIP -> 파일 목록 -> 보낼까요 (Y/N)
function Invoke-Collect([string]$game) {
    Write-Head (Tr "크래시 로그 보내기" "Send crash logs")
    if (-not $game) {
        Write-Err2 (Tr "게임 폴더를 모릅니다. 먼저 [1] 설치를 하세요." "Game folder unknown. Run [1] Install first.")
        return
    }
    $r = New-CrashZip $game
    Write-Info ((Tr "만든 파일: " "Created: ") + $r.Zip)
    foreach ($f in $r.Files) { Write-Info ("  " + $f.Name + "  " + [math]::Ceiling($f.Length / 1KB) + " KB") }
    Write-Info ((Tr "크래시 위치: " "Crash: ") + $r.Info.Crash + "   " + (Tr "퀘스트: " "Quest: ") + $r.Info.Mission + "   " + (Tr "몬스터: " "Monster: ") + $r.Info.Monster)
    if (Get-KnownCause $r.Info.Crash) { Write-Warn2 (Tr "까닭: 스팀 연결 실패. 스팀을 켜고 로그인한 뒤 [2] 를 하세요. 그래도 꺼지면 스팀과 키트를 같은 권한으로 켜거나 메뉴 [6] → 2 를 써 보세요." "Cause: Steam connection failed. Start Steam, log in, then use [2]. If it still closes, run Steam and the kit with the same rights, or use menu [6] -> 2.") }
    Write-Info (Tr "텍스트 파일의 사용자 이름은 <USER> 로 바꿨습니다. 덤프(.dmp)는 그대로입니다." "User names in text files were replaced with <USER>. Dump files (.dmp) are as they are.")
    $url = Get-RelayUrl
    if (-not $url) { Show-Manual $r.Zip; return }
    Write-Host ""
    if (-not (Ask (Tr "이 로그를 개발자 디스코드로 보낼까요? (Y/N)" "Send these logs to the developer's Discord? (Y/N)"))) { Show-Manual $r.Zip; return }
    $res = Send-Best $url $game $r $OutDir
    switch ($res.Result) {
        "sent"  { Write-Ok (Tr "보냈습니다. 고맙습니다" "Sent. Thank you") }
        "later" { Write-Warn2 (Tr "잠시 뒤 다시 보내 주세요 (전송이 너무 잦음)" "Please try again in a while (too many sends)") }
        "big"   { Write-Warn2 (Tr "덤프를 빼도 8MB가 넘어 보내지 않았습니다." "Still over 8 MB without the dumps; not sent."); Show-Manual $r.Zip }
        default { Write-Err2 (Tr "전송 실패, 바탕화면 ZIP을 디스코드에 올려 주세요" "Sending failed; please post the ZIP on your Desktop to Discord"); Show-Manual $r.Zip }
    }
}

# 키트를 켤 때: 질문 한 번. Y 면 임시 폴더에 ZIP 을 만들어 바로 보내고, 실패하면 ZIP 을 바탕화면으로 옮긴다
function Invoke-Startup([string]$game) {
    $url = Get-RelayUrl
    Write-Host ""
    if ($url) {
        $yes = Ask (Tr "지난번 게임이 튕겼습니다. 크래시 로그를 개발자에게 보낼까요? (Y/N)" "The game crashed last time. Send the crash log to the developer? (Y/N)") `
                   (Tr "보내는 것: 게임 로그·그래픽 설정(PC 사용자 이름은 지움)과 크래시 덤프(그대로)" "What is sent: game logs and graphics settings (PC user names removed), and crash dumps (as they are)")
    } else {
        $yes = Ask (Tr "지난번 게임이 튕겼습니다. 로그를 모아 바탕화면에 저장할까요? (Y/N)" "The game crashed last time. Collect the logs and save them on the Desktop? (Y/N)") `
                   (Tr "담는 것: 게임 로그·그래픽 설정(PC 사용자 이름은 지움)과 크래시 덤프(그대로)" "Included: game logs and graphics settings (PC user names removed), and crash dumps (as they are)")
    }
    Set-CheckedTime                              # Y 든 N 이든 이 크래시는 다시 묻지 않는다
    if (-not $yes) { return }
    try {
        if (-not $url) { Invoke-Collect $game; Wait-Menu; return }
        Write-Info (Tr "로그를 모아 보내는 중..." "Collecting and sending the logs...")
        $tmp = Join-Path ([IO.Path]::GetTempPath()) ("mhwilds-crash-out-" + [Guid]::NewGuid().ToString("N"))
        New-Item -ItemType Directory -Force -Path $tmp | Out-Null
        try {
            $r = New-CrashZip $game -Dir $tmp
            $res = Send-Best $url $game $r $tmp
            if ($res.Result -eq "sent") {
                Write-Ok (Tr "보냈습니다. 고맙습니다" "Sent. Thank you")
                if ($res.NoDumps) {                  # 덤프가 커서 빼고 보냈다: 덤프가 든 ZIP 은 바탕화면에 남긴다
                    $kept = Get-FreeName $OutDir ([IO.Path]::GetFileNameWithoutExtension($r.Zip))
                    Move-Item -LiteralPath $r.Zip -Destination $kept
                    Write-Info ((Tr "덤프가 커서 빼고 보냈습니다. 덤프가 든 ZIP: " "The dumps were too large and were left out. ZIP with the dumps: ") + $kept)
                }
            } else {
                $kept = Get-FreeName $OutDir ([IO.Path]::GetFileNameWithoutExtension($r.Zip))
                Move-Item -LiteralPath $r.Zip -Destination $kept
                $why = switch ($res.Result) {
                    "later" { Tr "서버가 잠시 받지 않음 (전송이 너무 잦음)" "server busy (too many sends)" }
                    "big"   { Tr "덤프를 빼도 8MB 초과" "over 8 MB even without the dumps" }
                    default { Tr "네트워크 또는 서버 오류" "network or server error" }
                }
                Write-Err2 ((Tr "전송 실패: 바탕화면의 ZIP을 디스코드에 올려 주세요" "Sending failed: please post the ZIP on your Desktop to Discord") + " (" + $why + ")")
                Show-Manual $kept
            }
        } finally {
            Remove-Item -LiteralPath $tmp -Recurse -Force -ErrorAction SilentlyContinue
        }
    } catch {
        Write-Err2 ((Tr "크래시 로그를 만들지 못했습니다: " "Could not make the crash log: ") + $_.Exception.Message)
    }
    Wait-Menu
}

if ($Check) {
    if (-not $GameDir) { return }
    $crash = Get-CrashTime $GameDir
    if (-not $crash) { return }
    $seen = Get-CheckedTime
    if (-not $seen) { $seen = (Get-Date).AddDays(-7) }      # 처음: 최근 7일 안의 크래시만 묻는다
    if ($crash -le $seen) { return }
    Invoke-Startup $GameDir
    return
}

Invoke-Collect $GameDir
Set-CheckedTime
