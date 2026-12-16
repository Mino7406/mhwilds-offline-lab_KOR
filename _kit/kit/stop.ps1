. (Join-Path $PSScriptRoot "common.ps1")
$P = Get-KitPaths

Write-Head "가짜 서버 끄기"
$sp = Get-StubPid
if ($sp) {
    Stop-Process -Id $sp -Force -ErrorAction SilentlyContinue
    Write-Ok ("껐습니다 PID " + $sp)
} else {
    Write-Info "서버가 원래 꺼져 있습니다"
}

# hosts 도 되돌린다 (남아 있으면 본편이 R1152)
[void](Stop-HostsSession)

if (Test-GameRunning) {
    Write-Warn2 "게임이 아직 켜져 있습니다. 서버가 꺼져서 통신 오류가 납니다. 게임도 메뉴에서 정상 종료하세요."
}
