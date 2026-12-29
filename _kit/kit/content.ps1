# Content is optional. Never launch the game or edit the main install or any save. Temporary camps are menu [C] (camps.ps1).
#  -AfterUpdate  menu start (Start.cmd): once per kit version, when this game had a [+] install and this version
#                changes its files, ask "추가 몬스터가 업데이트 되었습니다. 받을까요?" (Enter = yes). Exit 11 after
#                an install so the menu pauses; 0 when nothing was asked or the answer was no.
param([switch]$AfterUpdate)
. (Join-Path $PSScriptRoot "common.ps1")
$P = Get-KitPaths
if ($AfterUpdate) {
    $mark = Join-Path $P.Logs "content_checked.txt"
    $ver = Get-KitVersion
    if ((Test-Path -LiteralPath $mark) -and (([IO.File]::ReadAllText($mark)).Trim() -eq $ver)) { exit 0 }
    if (Test-GameRunning) { exit 0 }                 # asked at the next menu start, with the game closed
    $game = Get-GameDir
    $py = Get-PythonExe
    # never installed with [+] (server only): no question
    if (-not $game -or -not $py -or -not (Test-Path -LiteralPath (Join-Path $game "_offline_lab_content\installed.json"))) { exit 0 }
    & $py -B (Join-Path $P.Tools "content.py") --game $game --pending | Out-Null
    $code = $LASTEXITCODE
    if ($code -ne 0 -and $code -ne 20) { exit 0 }    # could not check: ask again next time
    New-Item -ItemType Directory -Force -Path $P.Logs | Out-Null
    [IO.File]::WriteAllText($mark, $ver)
    if ($code -eq 0) { exit 0 }
    cls
    Write-Head (Tr "추가 몬스터 업데이트" "Additional monsters update")
    $yn = Read-Host (Tr "  추가 몬스터가 업데이트 되었습니다. 받을까요? (Y/N, 엔터 = 받기)" "  Additional monsters were updated. Install them now? (Y/N, Enter = install)")
    if ($yn -match '^[nN]') {
        Write-Info (Tr "나중에 메뉴 [+] 로 받을 수 있습니다." "You can install them later with menu [+].")
        Start-Sleep -Seconds 2
        exit 0
    }
}
Write-Head (Tr "추가 콘텐츠 설치 · 복구" "Install or repair additional content")
if (Test-GameRunning) {
    Write-Err2 (Tr "먼저 게임을 종료하세요." "Close the game first.")
    exit 1
}
$game = Get-GameDir -Interactive
if (-not $game) { exit 1 }
Save-GameDir $game      # 다음부터 크래시 로그 보내기 등이 바로 찾는다 (F57)
$py = Get-PythonExe
if (-not $py) {
    Write-Err2 (Tr "먼저 [1] 설치로 Python을 준비하세요." "Run [1] Install to set up Python.")
    exit 1
}
Write-Info (Tr "베타 폴더에만 적용합니다. 본편과 세이브는 변경하지 않습니다." "Only the beta will be modified. No changes to the main game or saves.")
Write-Info (Tr "필요한 경우 공식 추출기와 REFramework를 자동으로 받습니다." "The official extractor and REFramework will be downloaded if needed.")
Write-Info (Tr "진행 숫자가 계속 바뀝니다. 끝났다고 나올 때까지 창을 닫지 마세요. (닫아도 다음 [+] 때 되돌리고 다시 합니다)" "The numbers keep moving while it works. Please keep this window open until it says done. (If it is closed, the next [+] undoes it and starts again.)")
Write-Info ("  " + $game)
# Optional packs (tests, off by default): show each with its state and let one be switched.
$extra = @()
$data = Join-Path (Split-Path $P.Tools -Parent) "content"
$optFile = Join-Path $game "_offline_lab_content\options.json"
$on = @()
if (Test-Path -LiteralPath $optFile) {
    $on = @((Get-Content -LiteralPath $optFile -Raw -Encoding UTF8 | ConvertFrom-Json).optional)
}
$opts = @()
foreach ($id in (Get-Content -LiteralPath (Join-Path $data "packs.json") -Raw -Encoding UTF8 | ConvertFrom-Json)) {
    $pk = Get-Content -LiteralPath (Join-Path $data ($id + ".json")) -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($pk.camp) { continue }       # the camp limit pack: menu [C] switches it; [+] keeps it as it is
    if ($pk.optional) {
        $title = if ($script:KitLang -eq "en") { $pk.name.en } else { $pk.name.ko }
        $opts += ,@($id, $title, ($on -contains $id))
    }
}
if ($opts.Count -gt 0) {
    Write-Info (Tr "선택 항목 (시험용, 기본은 꺼짐):" "Optional items (tests, off by default):")
    for ($i = 0; $i -lt $opts.Count; $i++) {
        $state = if ($opts[$i][2]) { Tr "켜짐" "on" } else { Tr "꺼짐" "off" }
        Write-Info ("  [" + ($i + 1) + "] " + $opts[$i][1] + "  ·  " + $state)
    }
    $sel = Read-Host (Tr "  켜거나 끌 번호 (그냥 엔터 = 그대로 설치)" "  Number to switch on or off (just Enter = install as is)")
    if ($sel -match '^[0-9]+$' -and [int]$sel -ge 1 -and [int]$sel -le $opts.Count) {
        $o = $opts[[int]$sel - 1]
        $extra = @("--option", ($o[0] + "=" + $(if ($o[2]) { "off" } else { "on" })))
    }
}
# content.py exits with 3 when it cannot find the main game (or the folder given is not it):
# ask for the folder and run again with --retail until it is accepted or the user just presses Enter.
$retailArg = @()
while ($true) {
    & $py -B -u (Join-Path $P.Tools "content.py") --game $game @extra @retailArg
    $code = $LASTEXITCODE
    if ($code -ne 3) { break }
    $retailArg = @()
    Write-Warn2 (Tr "본편 폴더를 직접 입력하세요. MonsterHunterWilds.exe가 있는 폴더입니다. 예: D:\SteamLibrary\steamapps\common\MonsterHunterWilds" "Enter the main game folder: the one with MonsterHunterWilds.exe. Example: D:\SteamLibrary\steamapps\common\MonsterHunterWilds")
    while ($retailArg.Count -eq 0) {
        $raw = (Read-Host (Tr "  본편 폴더 (그냥 엔터 = 취소)" "  Main game folder (just Enter = cancel)")).Trim().Trim('"')
        if (-not $raw) { break }
        # a drive that is not there or letters a path cannot have: ask again instead of stopping (F65)
        $isMain = $false
        try {
            $isMain = (Test-Path -LiteralPath (Join-Path $raw "MonsterHunterWilds.exe") -PathType Leaf) -and
                      (Test-Path -LiteralPath (Join-Path $raw "re_chunk_000.pak") -PathType Leaf)
        } catch { }
        if ($isMain) {
            $retailArg = @("--retail", $raw)
        } else {
            Write-Warn2 ((Tr "이 폴더에는 MonsterHunterWilds.exe와 re_chunk_000.pak이 없습니다: " "MonsterHunterWilds.exe and re_chunk_000.pak are not in this folder: ") + $raw)
        }
    }
    if ($retailArg.Count -eq 0) { break }
}
if ($code -ne 0) {
    Write-Err2 (Tr "설치를 완료하지 못했습니다. 위 메시지를 확인하세요." "Installation failed. See the message above.")
    exit 1
}
Write-Ok (Tr "추가 콘텐츠 확인 완료" "Additional content verified")
if ($AfterUpdate) { exit 11 }
