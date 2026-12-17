. (Join-Path $PSScriptRoot "common.ps1")
$P = Get-KitPaths

Write-Head (Tr "정식 베타 세이브 가져오기" "Import official beta save")

if ((Get-LaunchPref) -eq "steam") {
    Write-Ok (Tr "실행 방식이 '스팀으로 실행'이라 게임이 정식 베타 세이브를 그대로 씁니다. 가져올 필요가 없습니다." "Launch mode is 'Run via Steam', so the game already uses the official beta save. No need to import.")
    return
}
if (Test-GameRunning) { Write-Err2 (Tr "먼저 게임을 완전히 끄세요" "Close the game completely first"); return }
$py = Get-PythonExe
if (-not $py) { Write-Err2 (Tr "파이썬을 찾을 수 없습니다. 먼저 [1] 설치를 하세요" "Python not found. Run [1] Install first"); return }
if (-not (Test-PythonImport "import cryptography")) { Write-Err2 (Tr "파이썬 부품(cryptography)이 없습니다. 먼저 [1] 설치를 하세요" "Python package (cryptography) is missing. Run [1] Install first"); return }

Write-Info (Tr "정식 베타 때 하던 캐릭터(외형·장비·아이템 전부)를 키트 세이브로 옮깁니다." "Moves the character you played in the official beta (looks, gear, items, everything) into the kit save.")
Write-Info (Tr "키트에서 같은 칸에 있던 캐릭터는 베타 캐릭터로 통째로 바뀝니다 (바꾸기 전에 백업합니다)." "The character in the same slot of the kit save is replaced by the beta character (backed up first).")
Write-Info (Tr "  키트에서 진행한 내용과 [5]로 합친 본편 장비도 그 칸에서는 사라지니, 필요하면 이 뒤에 [5]를 다시 하세요." "  Progress made in the kit and main-game gear merged with [5] will be gone from that slot; run [5] again afterwards if needed.")
Write-Info ""
$yn = Read-Host (Tr "  베타 세이브를 이어서 가져오시겠습니까? (y/n)" "  Import the beta save? (y/n)")
if ($yn -notmatch '^[yY]') { Write-Info (Tr "돌아갑니다" "Going back"); return }
Write-Info ""

$game = Get-GameDir
$pyArgs = @((Join-Path $P.Tools "beta_save.py"), "--backup-root", $P.Root)
if ($game) { $pyArgs += @("--game", $game) }
$prev = $ErrorActionPreference
$ErrorActionPreference = "Continue"
& $py @pyArgs 2>&1 | ForEach-Object { Write-Host ("    " + $_) -ForegroundColor DarkGray }
$rc = $LASTEXITCODE
$ErrorActionPreference = $prev

Write-Info ""
if ($rc -eq 0) {
    Write-Ok (Tr "가져오기 완료. [2] 시작으로 게임을 켜면 베타 캐릭터로 이어서 할 수 있습니다." "Import done. Start the game with [2] Start to continue with your beta character.")
    Write-Info (Tr "  되돌리려면 _backup_save 안의 가장 최근 폴더에 있는 SS4_ 파일들을 위 '키트 세이브' 폴더에 다시 넣으세요." "  To undo, copy the SS4_ files from the newest folder in _backup_save back into the 'kit save' folder shown above.")
} else {
    Write-Err2 (Tr "가져오지 못했습니다. 위 메시지를 확인하세요 (키트 세이브는 바뀌지 않았습니다)." "Import failed. Check the messages above (the kit save was not changed).")
}
