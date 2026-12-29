param([switch]$Quick)

. (Join-Path $PSScriptRoot "common.ps1")
$P = Get-KitPaths

$stub  = if (Test-StubRunning) { (Tr "켜짐 (PID " "on (PID ") + (Get-StubPid) + ")" } else { (Tr "꺼짐" "off") }
$hosts = if (-not (Test-HostsConfigured)) { (Tr "꺼짐(게임 켤 때만)" "off (only while playing)") }
         elseif (-not (Test-HostsValid)) { (Tr "잘못됨(0.0.0.0) [3] 으로 지우기" "broken (0.0.0.0) - clear with [3]") }
         elseif ((Get-HostsSessionPid) -or (Test-GameRunning)) { (Tr "켜짐(게임 끄면 해제)" "on (cleared when the game closes)") }
         else { (Tr "남아 있음 [3] 으로 지우기" "left over - clear with [3]") }
$ca    = if (Test-CaInstalled) { (Tr "됨" "OK") } else { (Tr "안 됨" "not set") }
$gdir  = Get-GameDir

# 供 Start.cmd 解析的三行
Write-Output ("STUB="  + $stub)
Write-Output ("HOSTS=" + $hosts)
Write-Output ("CA="    + $ca)
$upd = Get-UpdateInfo
if ($upd) { Write-Output ("UPDATE=" + $upd.Version) }
Write-Output ("MODE=" + $(switch (Get-LaunchPref) { "steam" { (Tr "스팀으로 실행" "Run via Steam") } "shortcut" { (Tr "스팀 바로가기" "Steam shortcut") } default { (Tr "exe 직접 실행 (기본)" "Run exe directly (default)") } }))

$monsters = switch (Get-ContentState $gdir) {
    "none" { Tr "설치 안 됨 - 추가하려면 [+]" "not installed - add them with [+]" }
    "ok"   { Tr "최신 버전" "up to date" }
    "old"  { Tr "예전 버전 - [2] 시작 때 자동으로 맞춤, [+] 로 지금 받기" "older version - [2] Start updates them, or use [+] now" }
    "cut"  { Tr "설치가 중간에 끊김 - [+] 를 다시 하세요" "the install was cut off - run [+] again" }
    "gone" { Tr "설치한 파일이 지워짐 - [+] 를 다시 하세요" "installed files are missing - run [+] again" }
}
if ($monsters) { Write-Output ("MONSTERS=" + $monsters) }

if ($Quick) { return }

$game = Get-GameDir -Interactive
Write-Head (Tr "자세한 상태" "Detailed status")

Write-Info ((Tr "핵심 폴더  : " "Core folder : ") + $P.Core)
Write-Info ((Tr "게임 폴더  : " "Game folder : ") + $(if ($game) { $game } else { (Tr "못 찾음 ([1] 을 다시 하고 폴더를 끌어다 놓기)" "not found (run [1] again and drag in the folder)") }))
Write-Info ((Tr "가짜 서버  : " "Fake server : ") + $stub)
Write-Info ("hosts      : " + $hosts)
Write-Info ((Tr "인증서     : " "Certificate : ") + $ca)
if ($monsters) { Write-Info ((Tr "본편 몬스터: " "Monsters    : ") + $monsters) }
if (Test-GameRunning) { Write-Info (Tr "게임       : 실행 중" "Game        : running") } else { Write-Info (Tr "게임       : 꺼짐" "Game        : off") }

if (Test-Path $P.Steam) {
    $payload = Join-Path $P.Steam "payload\steam_api64.dll"
    $manifest = Join-Path $P.Steam "install_manifest.json"
    if (Test-Path $manifest) { Write-Warn2 (Tr "스팀 에뮬   : 설치됨" "Steam emu   : installed") }
    elseif (Test-Path $payload) { Write-Info (Tr "스팀 에뮬   : 설치 안 됨 (정상)" "Steam emu   : not installed (normal)") }
    else { Write-Info (Tr "스팀 에뮬   : 설치 안 됨 (정상)" "Steam emu   : not installed (normal)") }
}

Write-Head (Tr "hosts 에 들어 있는 주소" "Addresses in hosts")
$h = Join-Path $env:SystemRoot "System32\drivers\etc\hosts"
if (Test-Path $h) {
    $lines = [System.IO.File]::ReadAllLines($h) | Where-Object { $_ -match "^127\.0\.0\.1\s+" }
    if ($lines) { $lines | ForEach-Object { Write-Host ("    " + $_.Trim()) } }
    else { Write-Info (Tr "(없음)" "(none)") }
}

Write-Head ((Tr "서버 포트 " "Server port ") + (Get-StubAddress))
$c = Get-NetTCPConnection -LocalPort $STUB_PORT -State Listen -ErrorAction SilentlyContinue
if ($c) { $c | ForEach-Object { Write-Info ((Tr "사용 중 " "in use ") + $_.LocalAddress + ":" + $_.LocalPort + "  PID " + $_.OwningProcess) } }
else { Write-Info (Tr "아무도 안 씀 (서버 꺼짐)" "unused (server off)") }

$other = Get-Loopback443Owner
if ($other) {
    Write-Info ((Tr "참고: 127.0.0.1:443 을 " "Note: 127.0.0.1:443 is used by ") + $other + (Tr " 가 쓰고 있습니다 (이 도구와 무관)" " (unrelated to this tool)"))
}

Write-Head (Tr "최근 로그" "Recent logs")
$log = Get-ChildItem (Join-Path $P.Logs "stub_*.log") -ErrorAction SilentlyContinue |
       Sort-Object LastWriteTime -Descending | Select-Object -First 1
if ($log) {
    Write-Info ($log.Name + "   " + [math]::Round($log.Length/1KB,1) + " KB   " + $log.LastWriteTime)
    Get-Content $log.FullName | Where-Object { $_ -notmatch 'STATS' } | Select-Object -Last 8 |
        ForEach-Object { Write-Host ("    " + $_) -ForegroundColor DarkGray }
} else { Write-Info (Tr "(없음)" "(none)") }
