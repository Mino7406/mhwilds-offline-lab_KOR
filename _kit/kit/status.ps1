param([switch]$Quick)

. (Join-Path $PSScriptRoot "common.ps1")
$P = Get-KitPaths

$stub  = if (Test-StubRunning) { "켜짐 (PID " + (Get-StubPid) + ")" } else { "꺼짐" }
$hosts = if (-not (Test-HostsConfigured)) { "꺼짐(게임 켤 때만)" }
         elseif (-not (Test-HostsValid)) { "잘못됨(0.0.0.0) [3] 으로 지우기" }
         elseif ((Get-HostsSessionPid) -or (Test-GameRunning)) { "켜짐(게임 끄면 해제)" }
         else { "남아 있음 [3] 으로 지우기" }
$ca    = if (Test-CaInstalled) { "됨" } else { "안 됨" }
$gdir  = Get-GameDir

# 供 Start.cmd 解析的三行
Write-Output ("STUB="  + $stub)
Write-Output ("HOSTS=" + $hosts)
Write-Output ("CA="    + $ca)
$upd = Get-UpdateInfo
if ($upd) { Write-Output ("UPDATE=" + $upd.Version) }
Write-Output ("MODE=" + $(switch (Get-LaunchPref) { "steam" { "스팀으로 실행" } "shortcut" { "스팀 바로가기 (패드용)" } default { "exe 직접 실행 (기본)" } }))

if ($Quick) { return }

$game = Get-GameDir -Interactive
Write-Head "자세한 상태"

Write-Info ("핵심 폴더  : " + $P.Core)
Write-Info ("게임 폴더  : " + $(if ($game) { $game } else { "못 찾음 ([1] 을 다시 하고 폴더를 끌어다 놓기)" }))
Write-Info ("가짜 서버  : " + $stub)
Write-Info ("hosts      : " + $hosts)
Write-Info ("인증서     : " + $ca)
if (Test-GameRunning) { Write-Info "게임       : 실행 중" } else { Write-Info "게임       : 꺼짐" }

if (Test-Path $P.Steam) {
    $payload = Join-Path $P.Steam "payload\steam_api64.dll"
    $manifest = Join-Path $P.Steam "install_manifest.json"
    if (Test-Path $manifest) { Write-Warn2 "스팀 에뮬   : 설치됨" }
    elseif (Test-Path $payload) { Write-Info "스팀 에뮬   : 설치 안 됨 (정상)" }
    else { Write-Info "스팀 에뮬   : 설치 안 됨 (정상)" }
}

Write-Head "hosts 에 들어 있는 주소"
$h = Join-Path $env:SystemRoot "System32\drivers\etc\hosts"
if (Test-Path $h) {
    $lines = [System.IO.File]::ReadAllLines($h) | Where-Object { $_ -match "^127\.0\.0\.1\s+" }
    if ($lines) { $lines | ForEach-Object { Write-Host ("    " + $_.Trim()) } }
    else { Write-Info "(없음)" }
}

Write-Head ("서버 포트 " + (Get-StubAddress))
$c = Get-NetTCPConnection -LocalPort $STUB_PORT -State Listen -ErrorAction SilentlyContinue
if ($c) { $c | ForEach-Object { Write-Info ("사용 중 " + $_.LocalAddress + ":" + $_.LocalPort + "  PID " + $_.OwningProcess) } }
else { Write-Info "아무도 안 씀 (서버 꺼짐)" }

$other = Get-Loopback443Owner
if ($other) {
    Write-Info ("참고: 127.0.0.1:443 을 " + $other + " 가 쓰고 있습니다 (이 도구와 무관)")
}

Write-Head "최근 로그"
$log = Get-ChildItem (Join-Path $P.Logs "stub_*.log") -ErrorAction SilentlyContinue |
       Sort-Object LastWriteTime -Descending | Select-Object -First 1
if ($log) {
    Write-Info ($log.Name + "   " + [math]::Round($log.Length/1KB,1) + " KB   " + $log.LastWriteTime)
    Get-Content $log.FullName | Where-Object { $_ -notmatch 'STATS' } | Select-Object -Last 8 |
        ForEach-Object { Write-Host ("    " + $_) -ForegroundColor DarkGray }
} else { Write-Info "(없음)" }
