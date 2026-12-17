. (Join-Path $PSScriptRoot "common.ps1")
$P = Get-KitPaths

Write-Head "본편 세이브 가져오기 (장비·아이템·돈 합치기)"

if (Test-GameRunning) { Write-Err2 "먼저 게임을 완전히 끄세요"; return }
$py = Get-PythonExe
if (-not $py) { Write-Err2 "파이썬을 찾을 수 없습니다. 먼저 [1] 설치를 하세요"; return }
if (-not (Test-PythonImport "import cryptography")) { Write-Err2 "파이썬 부품(cryptography)이 없습니다. 먼저 [1] 설치를 하세요"; return }

Write-Info "본편 캐릭터의 무기·방어구·호석·조충·장식주·아이템·아티아 파츠·덧입기 해금·소지금을"
Write-Info "키트 캐릭터에 합칩니다. 키트에 이미 있는 것은 그대로 두고 없는 것만 더합니다."
Write-Info "본편 세이브는 읽기만 하고 절대 바꾸지 않습니다. 키트 세이브는 바꾸기 전에 백업합니다."
Write-Info ""
$yn = Read-Host "  본편 세이브를 가져오시겠습니까? (y/n)"
if ($yn -notmatch '^[yY]') { Write-Info "돌아갑니다"; return }
Write-Info ""

$game = Get-GameDir
$pyArgs = @("-u", (Join-Path $P.Tools "main_save.py"), "--backup-root", $P.Root)
if ((Get-LaunchPref) -eq "steam") {
    # 스팀으로 실행하면 게임이 정식 베타 세이브 폴더를 쓰므로 그쪽에 합친다
    Write-Info "실행 방식이 '스팀으로 실행'이라 정식 베타 세이브에 합칩니다."
    $pyArgs += "--steam-mode"
} elseif ($game) { $pyArgs += @("--game", $game) }
$prev = $ErrorActionPreference
$ErrorActionPreference = "Continue"
# 캐릭터가 여러 개면 번호를 물으므로 출력을 가로채지 않고 그대로 보여 준다
& $py @pyArgs
$rc = $LASTEXITCODE
$ErrorActionPreference = $prev

Write-Info ""
if ($rc -eq 0) {
    Write-Ok "가져오기 완료. [2] 시작으로 게임을 켜서 장비 상자와 아이템 상자를 확인하세요."
    Write-Info "  되돌리려면 _backup_save 안의 가장 최근 폴더에 있는 SS4_ 파일들을 위 '키트 세이브' 폴더에 다시 넣으세요."
} else {
    Write-Err2 "가져오지 못했습니다. 위 메시지를 확인하세요 (키트 세이브는 바뀌지 않았습니다)."
}
