# Menu [C]: temporary camps of three regions, all set up or all removed (user 2026-12-22: taken out of [+]).
#  Set up: the camp limit file first (content.py --camp-limits on, that one file only; exit 4 = [+] was never run and
#          nothing was changed), then temp_camps.py writes the kit character's save after a backup.
#  Remove: temp_camps.py --remove first; only when it succeeded the limit file goes back to the beta's (off).
#  The main game's save is never opened. Exit 0 done, 1 failed, 10 back (the menu does not pause).
. (Join-Path $PSScriptRoot "common.ps1")
$P = Get-KitPaths
$camp = Join-Path $P.Tools "temp_camps.py"
$content = Join-Path $P.Tools "content.py"

function Stop-IfGameRunning {
    if (Test-GameRunning) {
        Write-Err2 (Tr "먼저 게임을 종료하세요. 바뀐 것은 없습니다." "Close the game first. Nothing was changed.")
        exit 1
    }
}

Write-Head (Tr "임시 캠프 (모래 평원 / 기름 솟는 계곡 / 운거의 유적군)" "Temporary camps (Windward Plains / Oilwell Basin / Skybound Eyrie)")
Stop-IfGameRunning
$game = Get-GameDir -Interactive
if (-not $game) { exit 1 }
$py = Get-PythonExe
if (-not $py) {
    Write-Err2 (Tr "먼저 [1] 설치로 Python을 준비하세요." "Run [1] Install to set up Python.")
    exit 1
}
& $py -B -u $camp --game $game --status
$code = $LASTEXITCODE
if ($code -eq 2) {
    Write-Warn2 (Tr "아직 키트 세이브나 캐릭터가 없습니다. [4]로 베타 캐릭터를 가져오거나 [2] 시작으로 게임을 켜서 캐릭터를 만든 뒤 다시 하세요." "No kit save or character yet. Import the beta character with [4], or start the game with [2] and make one, then try again.")
    exit 0
}
if ($code -ne 0) {
    Write-Err2 (Tr "캠프 상태를 읽지 못했습니다. 위 메시지를 확인하세요." "Could not read the camps. See the message above.")
    exit 1
}
Write-Info ""
Write-Info (Tr "[1]  모두 설치   모든 임시 캠프 자리(13 / 8 / 4곳)에 캠프를 놓고, 캠프 상한도 올림" "[1]  Set up all   a camp at every temporary camp spot (13 / 8 / 4), camp limits raised too")
Write-Info (Tr "[2]  모두 철거   지금 놓인 임시 캠프를 모두 걷고, 캠프 상한을 베타 기본값으로 되돌림" "[2]  Remove all   take down every temporary camp, camp limits back to the beta default")
Write-Info (Tr "[0]  뒤로" "[0]  Back")
Write-Info (Tr "키트 캐릭터 세이브만 바꾸며, 바꾸기 전에 백업합니다. 본편 세이브는 건드리지 않습니다." "Only the kit character's save is changed, after a backup. The main game's save is not touched.")
Write-Info ""
$sel = ""
while ($sel -notmatch '^[012]$') { $sel = ([string](Read-Host (Tr "  번호 선택" "  Choose a number"))).Trim() }
if ($sel -eq "0") { exit 10 }

if ($sel -eq "1") {
    Stop-IfGameRunning
    & $py -B -u $content --game $game --camp-limits on
    $code = $LASTEXITCODE
    if ($code -eq 4) {
        Write-Warn2 (Tr "먼저 메뉴 [+]로 추가 몬스터를 설치해 주세요. 바뀐 것은 없습니다." "Install the additional monsters with menu [+] first. Nothing was changed.")
        exit 1
    }
    if ($code -ne 0) {
        Write-Err2 (Tr "캠프 상한을 올리지 못해 캠프를 설치하지 않았습니다. 위 메시지를 확인하세요." "Could not raise the camp limits, so no camp was set up. See the message above.")
        exit 1
    }
    & $py -B -u $camp --game $game
    if ($LASTEXITCODE -ne 0) {
        Write-Err2 (Tr "임시 캠프를 설치하지 못했습니다. 위 메시지를 확인하세요." "Could not set up the temporary camps. See the message above.")
        exit 1
    }
    Write-Ok (Tr "임시 캠프를 모두 설치했습니다" "All temporary camps are set up")
    exit 0
}

$yn = ""
while ($yn -notmatch '^[yYnN]$') {
    $yn = ([string](Read-Host (Tr "  직접 놓은 것까지 임시 캠프를 모두 철거합니다. 계속할까요? (Y/N)" "  This removes every temporary camp, including those you placed yourself. Continue? (Y/N)"))).Trim()
}
if ($yn -match '^[nN]$') {
    Write-Info (Tr "그만두었습니다. 바뀐 것은 없습니다." "Stopped. Nothing was changed.")
    exit 0
}
Stop-IfGameRunning
& $py -B -u $camp --game $game --remove
if ($LASTEXITCODE -ne 0) {
    Write-Err2 (Tr "임시 캠프를 철거하지 못했습니다. 캠프 상한은 그대로 두었습니다. 위 메시지를 확인하세요." "Could not remove the temporary camps. The camp limits were left as they are. See the message above.")
    exit 1
}
& $py -B -u $content --game $game --camp-limits off
if ($LASTEXITCODE -ne 0) {
    Write-Err2 (Tr "캠프는 철거했지만 캠프 상한을 되돌리지 못했습니다. [C]에서 모두 철거를 한 번 더 하세요." "The camps were removed, but the camp limits could not be restored. Run Remove all in [C] once more.")
    exit 1
}
Write-Ok (Tr "임시 캠프를 모두 철거했습니다" "All temporary camps are removed")
exit 0
