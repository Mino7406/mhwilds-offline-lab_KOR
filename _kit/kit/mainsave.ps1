. (Join-Path $PSScriptRoot "common.ps1")
$P = Get-KitPaths

Write-Head (Tr "본편 세이브 가져오기 (장비·아이템·돈·덧입기·마이 세트·키 설정·옵션·숏컷)" "Import main-game save (gear, items, money, layered gear, loadouts, keys, options, shortcuts)")

if (Test-GameRunning) { Write-Err2 (Tr "먼저 게임을 완전히 끄세요" "Close the game completely first"); return }
$py = Get-PythonExe
if (-not $py) { Write-Err2 (Tr "파이썬을 찾을 수 없습니다. 먼저 [1] 설치를 하세요" "Python not found. Run [1] Install first"); return }
if (-not (Test-PythonImport "import cryptography")) { Write-Err2 (Tr "파이썬 부품(cryptography)이 없습니다. 먼저 [1] 설치를 하세요" "Python package (cryptography) is missing. Run [1] Install first"); return }

Write-Info (Tr "본편 캐릭터의 무기·방어구·호석·사냥벌레·장식주·아이템·아티아 파츠·덧입기 장비 해금·소지금을" "Merges the main-game character's weapons, armor, talismans, kinsects, decorations, items, Artian parts, layered unlocks and money")
Write-Info (Tr "키트 캐릭터에 합칩니다. 키트에 이미 있는 것은 그대로 두고 없는 것만 더합니다." "into the kit character. Things the kit already has stay; only missing ones are added.")
Write-Info (Tr "본편 세이브는 읽기만 하고 절대 바꾸지 않습니다. 키트 세이브는 바꾸기 전에 백업합니다." "The main-game save is only read, never changed. The kit save is backed up before changing.")
Write-Info ""
Write-Info (Tr "덧입기 장비도 한꺼번에 열립니다." "Layered equipment is unlocked at the same time.")
Write-Info (Tr "  - 본편에서 열어 둔 방어구(남·여)와 무기 외형" "  - Armor (male and female) and weapon looks you unlocked in the main game")
Write-Info (Tr "  - EX시엘 세트(남·여): [+] 본편 몬스터 추가도 설치해야 게임 목록에 나옵니다" "  - EX Ciel set (male and female): listed in game only if [+] Main-game monsters is installed too")
Write-Info (Tr "  - 가지고 있는 사냥벌레와 그 전 단계 벌레의 외형" "  - Looks of the kinsects you own and of their earlier stages")
Write-Info ""
Write-Info (Tr "장비 마이 세트와 아이템 마이 세트도 함께 가져옵니다." "Your equipment and item loadouts are imported too.")
Write-Info (Tr "  - 본편과 같은 번호의 칸에 덮어씁니다 (이름, 장비, 장식주, 방어구 색, 복장 / 아이템과 개수)" "  - They overwrite the same slot numbers (names, gear, decorations, armor colors, mantles / items and counts)")
Write-Info (Tr "  - 그 칸에 있던 베타 세트는 뒤쪽 빈칸으로 옮기고, 덮어쓰기 전 세이브도 _backup_save 에 백업합니다" "  - Beta sets in those slots move to free slots at the back, and the save is backed up to _backup_save first")
Write-Info (Tr "  - 복장(부동·재생·회피·식공)과 고우키 방어구는 [+] 본편 몬스터 추가를 먼저 설치해야 들어옵니다" "  - Mantles and Akuma armor come in only after installing [+] Main-game monsters")
Write-Info ""
Write-Info (Tr "키 설정·옵션·숏컷도 본편 것으로 바꿉니다." "Key settings, options and shortcuts are replaced with the main game's.")
Write-Info (Tr "  - 키보드·마우스 키 설정과 옵션(조작, 카메라, 게임 설정, 소리)은 베타의 모든 캐릭터에 적용됩니다" "  - Keyboard/mouse keys and options (controls, camera, game settings, audio) apply to every beta character")
Write-Info (Tr "  - 화면·그래픽·밝기·언어·온라인 옵션은 그대로 둡니다" "  - Display, graphics, brightness, language and online options are left alone")
Write-Info (Tr "  - 숏컷은 고른 캐릭터에만 들어가고, 베타에 없는 것이 든 칸은 비웁니다" "  - Shortcuts go to the chosen character only; entries the beta does not have are left blank")
Write-Info ""
Write-Info (Tr "예전 판에서 [5]를 이미 했다면 [2] 시작이 새로 생긴 것만 한 번 자동으로 가져옵니다. 다시 하지 않아도 됩니다." "Already ran [5] in an older version? [2] Start imports what is new by itself, once. No need to run this again.")
Write-Info ""
$yn = Read-Host (Tr "  본편 세이브를 가져오시겠습니까? (y/n)" "  Import the main-game save? (y/n)")
if ($yn -notmatch '^[yY]') { Write-Info (Tr "돌아갑니다" "Going back"); return }
Write-Info ""

$game = Get-GameDir
$pyArgs = @("-u", (Join-Path $P.Tools "main_save.py"), "--backup-root", $P.Root)
if ((Get-LaunchPref) -eq "steam") {
    # 스팀으로 실행하면 게임이 정식 베타 세이브 폴더를 쓰므로 그쪽에 합친다
    Write-Info (Tr "실행 방식이 '스팀으로 실행'이라 정식 베타 세이브에 합칩니다." "Launch mode is 'Run via Steam', so it is merged into the official beta save.")
    $pyArgs += "--steam-mode"
}
if ($game) { $pyArgs += @("--game", $game) }   # 스팀 에뮬 세이브 찾기, [+] 가 깐 복장 모델 확인
$prev = $ErrorActionPreference
$ErrorActionPreference = "Continue"
# 캐릭터가 여러 개면 번호를 물으므로 출력을 가로채지 않고 그대로 보여 준다
& $py @pyArgs
$rc = $LASTEXITCODE
$ErrorActionPreference = $prev

Write-Info ""
if ($rc -eq 0) {
    Write-Ok (Tr "가져오기 완료. [2] 시작으로 게임을 켜서 장비 상자와 아이템 상자, 키 설정을 확인하세요." "Import done. Start the game with [2] Start and check your equipment box, item box and key settings.")
    Write-Info (Tr "  덧입기 확인: 텐트 → 아이템 BOX 메뉴 → 장비 관리 → 헌터 장비 외형 설정" "  Layered equipment: Tent > Item Box Menu > Manage Equipment > Layered Equipment")
    Write-Info (Tr "  사냥벌레 칸은 메인이나 서브 무기가 조충곤일 때만 나옵니다." "  The kinsect slot appears only when your primary or secondary weapon is an insect glaive.")
    # EX시엘을 목록에 넣는 표는 [+] 가 게임 폴더에 설치한다
    $table = if ($game) { Join-Path $game "natives\stm\gamedesign\common\equip\outerarmordata_mr.user.3" }
    if (-not $table -or -not (Test-Path -LiteralPath $table)) {
        Write-Warn2 (Tr "EX시엘은 [+] 본편 몬스터 추가를 설치한 뒤에 나옵니다 (예전 판에서 설치했다면 한 번 더)." "EX Ciel is listed only after installing [+] Main-game monsters (again, if an older version installed it).")
    }
    Write-Info (Tr "  되돌리려면 _backup_save 안의 가장 최근 폴더에 있는 SS4_ 파일들을 위 '키트 세이브' 폴더에 다시 넣으세요." "  To undo, copy the SS4_ files from the newest folder in _backup_save back into the 'kit save' folder shown above.")
} else {
    Write-Err2 (Tr "가져오지 못했습니다. 위 메시지를 확인하세요 (키트 세이브는 바뀌지 않았습니다)." "Import failed. Check the messages above (the kit save was not changed).")
}
