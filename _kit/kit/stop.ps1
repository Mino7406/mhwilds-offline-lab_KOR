. (Join-Path $PSScriptRoot "common.ps1")
$P = Get-KitPaths

Write-Head (Tr "가짜 서버 끄기" "Stop fake server")
# 서버가 둘 이상 떠 있을 수 있다 (창을 두 개 열었거나 옛 키트의 서버가 남은 경우)
$n = 0
while ($n -lt 10 -and ($sp = Get-StubPid)) {
    Stop-Process -Id $sp -Force -ErrorAction SilentlyContinue
    Write-Ok ((Tr "껐습니다 PID " "Stopped PID ") + $sp)
    $n++
    Start-Sleep -Milliseconds 300
}
if ($n -eq 0) {
    Write-Info (Tr "서버가 원래 꺼져 있습니다" "The server was already off")
}

# hosts 도 되돌린다 (남아 있으면 본편이 R1152)
$hostsOk = Stop-HostsSession

if (Test-GameRunning) {
    Write-Warn2 (Tr "게임이 아직 켜져 있습니다. 서버가 꺼져서 통신 오류가 납니다. 게임도 메뉴에서 정상 종료하세요." "The game is still running. With the server off it will get connection errors. Quit the game from its menu too.")
}

# Start.cmd 가 안내를 읽을 수 있게 멈추도록 실패를 알린다
if (-not $hostsOk) { exit 1 }
