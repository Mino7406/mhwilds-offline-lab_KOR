# 메뉴 [7] 초기화: 이 도구가 PC 에 남긴 것을 모두 되돌린다.
# 한 번 확인한 뒤에는 묻지 않고, 한 단계가 실패해도 나머지는 끝까지 한다. 마지막에 처음부터 다시 검사해서
# 「준비 끝」이나 남은 것과 할 일을 보여 준다. 몇 번을 눌러도 된다. 남은 것이 있으면 종료 코드 1.
param([switch]$All)   # -All 은 예전 호환용 (이제 항상 전부 되돌림)

. (Join-Path $PSScriptRoot "common.ps1")
$P = Get-KitPaths
. (Join-Path $P.Tools "hosts_file.ps1")   # Read-HostsText, Undo-HostsText

# 이 키트의 흔적이 있을 수 있는 게임 폴더. 스팀에서 베타를 지웠으면 exe 가 없어 Get-GameDir 이 못 찾지만,
# 키트가 넣은 파일은 그 폴더에 남아 다음 베타가 읽게 된다.
function Get-ResetFolders([string]$known) {
    $dirs = New-Object System.Collections.Generic.List[string]
    if ($known) { $dirs.Add($known) }
    $saved = Get-GameDirFile
    if (Test-Path -LiteralPath $saved) { $dirs.Add(([IO.File]::ReadAllText($saved)).Trim()) }
    $steams = @("C:\Program Files (x86)\Steam", "C:\Program Files\Steam")
    foreach ($rk in @("HKCU:\Software\Valve\Steam", "HKLM:\SOFTWARE\WOW6432Node\Valve\Steam")) {
        try {
            $sp = Get-ItemProperty -LiteralPath $rk -ErrorAction Stop
            foreach ($v in @($sp.SteamPath, $sp.InstallPath)) { if ($v) { $steams += ($v -replace '/', '\') } }
        } catch { }
    }
    $libs = @()
    foreach ($s in $steams) {
        $vdf = $s.TrimEnd('\') + "\steamapps\libraryfolders.vdf"
        try {
            if (-not (Test-Path -LiteralPath $vdf)) { continue }
            foreach ($m in [regex]::Matches((Get-Content -LiteralPath $vdf -Raw -Encoding UTF8), '"path"\s+"([^"]+)"')) { $libs += ($m.Groups[1].Value -replace '\\\\', '\') }
        } catch { }
    }
    foreach ($d in @(Get-PSDrive -PSProvider FileSystem | Where-Object { $_.Used -ne $null })) {
        foreach ($rel in @("SteamLibrary", "Steam", "Program Files (x86)\Steam")) { $libs += ($d.Name + ":\" + $rel) }
    }
    foreach ($lib in $libs) {
        foreach ($rel in @("steamapps\common\MonsterHunterWildsBetatest", ("steamapps\" + $script:DEPOT_REL))) { $dirs.Add($lib.TrimEnd('\') + '\' + $rel) }
        # 예전에 본편 폴더로 [1]을 했으면 패드 고정 파일이 본편에 남아 있다. game_dir.txt 가 베타로 바뀐 뒤에도 찾아서 알린다 (지우지는 않음)
        try {
            $m = [regex]::Match([IO.File]::ReadAllText($lib.TrimEnd('\') + '\steamapps\appmanifest_2246340.acf'), '"installdir"\s+"([^"]+)"')
            $main = $lib.TrimEnd('\') + '\steamapps\common\' + $m.Groups[1].Value
            if ($m.Success -and (Test-KitWinmm ($main + '\winmm.dll'))) { $dirs.Add($main) }
        } catch { }
    }
    $seen = @{}; $out = @()
    foreach ($d in $dirs) {
        if (-not $d) { continue }
        $key = $d.TrimEnd('\').ToLowerInvariant()
        if ($seen[$key]) { continue }
        $seen[$key] = $true
        try { if (Test-Path -LiteralPath $d -PathType Container) { $out += $d.TrimEnd('\') } } catch { }
    }
    return $out
}

# hosts 에 이 도구가 쓴 줄이 남아 있는지 (우리 블록, 또는 주석으로 꺼 둔 사용자의 줄)
function Test-HostsLeft {
    if (Test-HostsConfigured) { return $true }
    try { $t = Read-HostsText; return ((Undo-HostsText $t) -cne $t) } catch { return $false }
}

# 스팀 기록에서 본편(2246340)의 폴더인지. 두 게임은 exe 이름이 같다. (reset_game.py 의 main_game 과 같은 확인)
function Test-MainGameDir([string]$dir) {
    try {
        $common = Split-Path $dir -Parent
        $acf = (Split-Path $common -Parent).TrimEnd('\') + '\appmanifest_2246340.acf'
        if (-not (Test-Path -LiteralPath $acf)) { return $false }
        $m = [regex]::Match([IO.File]::ReadAllText($acf), '"installdir"\s+"([^"]+)"')
        return ($m.Success -and $m.Groups[1].Value -eq (Split-Path $dir -Leaf))
    } catch { return $true }      # 알 수 없으면 건드리지 않는다
}

$script:Todo = New-Object System.Collections.Generic.List[string]
function Add-Todo([string]$what, [string]$do) { $script:Todo.Add($what); if ($do) { $script:Todo.Add("    -> " + $do) } }
function Invoke-Step([string]$title, [scriptblock]$work) {
    Write-Info ""
    Write-Info $title
    try { & $work } catch { Write-Err2 $_.Exception.Message }
}
# 파이썬 도구를 돌린다. 종료 코드는 $script:rc, -Quiet 면 나온 줄은 화면 대신 $script:PyOut 에.
# 값을 돌려주지 않는다: 받아 쓰면 파이썬이 창에 직접 쓰지 못해 움직이는 진행 숫자가 안 보인다.
function Invoke-KitPython([string[]]$pyArgs, [switch]$Quiet) {
    $prev = $ErrorActionPreference; $ErrorActionPreference = "Continue"
    try {
        if ($Quiet) { $script:PyOut = @(& $script:py -B @pyArgs 2>$null) }
        else { & $script:py -B -u @pyArgs }
        $script:rc = $LASTEXITCODE
    } finally { $ErrorActionPreference = $prev }
}

Write-Head (Tr "초기화 (이 도구를 쓰기 전 상태로)" "Reset (back to the state before this tool)")
if (Test-GameRunning) { Write-Err2 (Tr "먼저 게임을 완전히 끄고 [7]을 다시 하세요" "Close the game completely, then run [7] again"); exit 1 }

Write-Info (Tr "  다음 베타나 DLC 출시 때 게임이 정상으로 켜지도록 이 도구가 바꾼 것을 전부 되돌립니다:" "  Undoes everything this tool changed, so the game starts normally for the next beta or the DLC:")
Write-Info (Tr "    - 가짜 서버, hosts 설정 (관리자 권한 창이 뜨면 '예')" "    - the fake server and the hosts entries (click 'Yes' if an administrator prompt appears)")
Write-Info (Tr "    - 인증서 (윈도우가 지울지 물으면 '예')" "    - the certificate (click 'Yes' if Windows asks about deleting it)")
Write-Info (Tr "    - 게임 실행 파일, 패드 고정, [+] 추가 콘텐츠, 스팀 에뮬레이터, 스팀 바로가기 (스팀이 잠깐 꺼졌다 켜질 수 있음)" "    - the game exe, the gamepad fix, [+] additional content, the Steam emulator, the Steam shortcut (Steam may restart)")
Write-Info (Tr "  직접 넣은 다른 모드와 본편은 건드리지 않습니다." "  Other mods you installed and the main game are not touched.")
$game = Get-GameDir
$script:py = Get-PythonExe
$folders = @(Get-ResetFolders $game)
# [C]로 놓은 캠프는 초기화해도 세이브에 남는다. 베타 상한보다 많을 때만 알리고, 읽지 못하면 그냥 넘어간다.
$camps = Join-Path $P.Tools "temp_camps.py"
if ($game -and $script:py -and (Test-Path -LiteralPath $camps)) {
    Invoke-KitPython @($camps, "--game", $game, "--over-limit") -Quiet
    if ($script:rc -eq 5) {
        Write-Warn2 (Tr "임시 캠프가 베타 기본 상한보다 많이 놓여 있고, 초기화해도 세이브에 남습니다. 캠프를 걷으려면 먼저 [C] → [2]를 하세요." "More temporary camps are set than the beta's default limit, and a reset leaves them in the save. To take them down, run [C] -> [2] first.")
    }
}
if (-not $script:py -and $folders.Count -gt 0) {
    Write-Info (Tr "  파이썬이 없어 키트 전용 파이썬(약 13MB)을 먼저 받습니다." "  There is no Python, so the kit's own Python (about 13 MB) is downloaded first.")
}
Write-Info ""
Write-Info (Tr "  YES  = 초기화 (키트 세이브는 남김)" "  YES  = reset (the kit save stays)")
Write-Info (Tr "  SAVE = 초기화하고 키트 세이브(이 도구로 하던 캐릭터)도 지움. 지우기 전에 _backup_save 폴더에 백업합니다" "  SAVE = reset and also delete the kit save (your character in this tool). It is backed up to _backup_save first")
$yn = ([string](Read-Host (Tr "  YES 나 SAVE 를 입력하세요 (대문자, 그냥 엔터 = 취소)" "  Type YES or SAVE (capital letters, just Enter = cancel)"))).Trim()
if ($yn -cne "YES" -and $yn -cne "SAVE") { Write-Info (Tr "취소했습니다" "Cancelled"); exit 0 }
if (Test-GameRunning) { Write-Err2 (Tr "먼저 게임을 완전히 끄고 [7]을 다시 하세요" "Close the game completely, then run [7] again"); exit 1 }

Invoke-Step (Tr "[1/6] 가짜 서버 끄기" "[1/6] Stopping the fake server") {
    $n = 0
    while ($n -lt 10 -and ($sp = Get-StubPid)) {       # 둘 이상 떠 있을 수 있다
        Stop-Process -Id $sp -Force -ErrorAction SilentlyContinue
        $n++
        Start-Sleep -Milliseconds 300
    }
    if ($n) { Write-Ok (Tr "껐습니다" "Stopped") } else { Write-Info (Tr "원래 꺼져 있음" "already off") }
}

Invoke-Step (Tr "[2/6] hosts 설정 지우기" "[2/6] Removing hosts entries") {
    if (-not (Test-HostsLeft) -and -not (Get-HostsSessionPid)) { Write-Info (Tr "원래 설정 안 돼 있음" "was not set"); return }
    # 관리자 권한 창은 한 번만 띄운다: Stop-HostsSession 이 이미 물었으면(false) 다시 묻지 않는다
    $asked = $false
    if ((Get-HostsSessionPid) -or (Test-HostsConfigured)) { $asked = -not (Stop-HostsSession -Quiet) }
    if ((Test-HostsLeft) -and -not $asked) {
        $hs = Join-Path $P.Tools "uninstall_hosts.ps1"
        try {
            Start-Process powershell -Verb RunAs -WindowStyle Hidden -Wait -ErrorAction Stop -ArgumentList '-NoProfile','-ExecutionPolicy','Bypass','-File',"`"$hs`"" | Out-Null
        } catch { }
        Start-Sleep -Milliseconds 500
    }
    if (Test-HostsLeft) { Write-HostsStuckHelp } else { Write-Ok (Tr "지웠습니다" "Removed") }
}

Invoke-Step (Tr "[3/6] 인증서 신뢰 해제" "[3/6] Untrusting the certificate") {
    # 예전 ZIP에서 등록한 인증서까지 이름이 같은 것은 모두 지운다
    if (@(Get-InstalledCaThumbprints).Count -eq 0) { Write-Info (Tr "원래 없음" "was not there"); return }
    & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $P.Tools "uninstall_ca.ps1") | Out-Host
    if (@(Get-InstalledCaThumbprints).Count -eq 0) { Write-Ok (Tr "지웠습니다" "Removed") }
}

$caches = @($folders | ForEach-Object { $_ + "\shader.cache2" } | Where-Object { Test-Path -LiteralPath $_ })
Invoke-Step (Tr "[4/6] 게임 폴더 되돌리기" "[4/6] Restoring the game folder") {
    if ($folders.Count -eq 0) { Write-Info (Tr "베타 게임 폴더가 없습니다 (지웠으면 정상)" "No beta game folder (normal if you deleted it)"); return }
    if (-not $script:py) {
        [void](Install-KitPython)
        $script:py = Get-PythonExe
    }
    if ($script:py) {
        Invoke-KitPython (@((Join-Path $P.Tools "reset_game.py"), "--game") + $folders)
        if ($script:rc -eq 0) { Write-Ok (Tr "되돌렸습니다" "Restored") }
        return
    }
    # 파이썬을 못 받았을 때: 파이썬 없이 되돌릴 수 있는 것만
    foreach ($d in $folders) {
        if (Test-MainGameDir $d) { continue }
        [void](Uninstall-SteamInputFix $d)
        $appid = Join-Path $d "steam_appid.txt"
        if ((Test-Path -LiteralPath $appid) -and ([IO.File]::ReadAllText($appid)).Trim() -eq "2246340") { Remove-Item -LiteralPath $appid -Force }
    }
}

Invoke-Step (Tr "[5/6] 스팀 바로가기와 실행 방식" "[5/6] Steam shortcut and launch mode") {
    foreach ($d in $folders) {
        $sc = Find-GameShortcut $d
        if (-not $sc) { continue }
        # 키트가 자동으로 넣은 바로가기는 키트가 지운다 (스팀이 잠깐 꺼졌다 켜짐)
        if ($sc.Name -eq $KIT_SHORTCUT_NAME) { [void](Invoke-GameShortcutChange $d -Remove) }
        else { Write-Info ((Tr "  스팀에 추가했던 바로가기 '" "  Remove the shortcut '") + $sc.Name + (Tr "' 는 스팀 라이브러리에서 우클릭 → 관리 → 「라이브러리에서 숨기기」 또는 바로가기 제거로 지우세요" "' you added to Steam yourself: right-click it in the Steam library -> Manage -> 'Hide this game' or remove the shortcut")) }
    }
    Remove-Item -LiteralPath (Join-Path $P.Core "launch_mode.txt") -Force -ErrorAction SilentlyContinue
    Write-Info (Tr "실행 방식은 기본값입니다" "The launch mode is the default")
}

Invoke-Step (Tr "[6/6] 키트 세이브" "[6/6] Kit save") {
    if ($yn -cne "SAVE") { Write-Info (Tr "그대로 둡니다. 지우려면 [7]을 다시 하고 SAVE 를 입력하세요" "Kept. To delete it, run [7] again and type SAVE"); return }
    if (-not $script:py) { Add-Todo (Tr "키트 세이브: 파이썬이 없어 지우지 못함" "Kit save: not deleted, no Python") (Tr "인터넷에 연결하고 [7]을 다시 하세요" "Connect to the internet and run [7] again"); return }
    Invoke-KitPython @((Join-Path $P.Tools "reset_save.py"), "--backup-root", $P.Root, "--delete")
    if ($script:rc -eq 0) { Write-Ok (Tr "키트 세이브를 지웠습니다 (백업은 _backup_save)" "Kit save deleted (backup in _backup_save)") }
    elseif ($script:rc -ne 3) { Add-Todo (Tr "키트 세이브를 지우지 못함" "The kit save could not be deleted") (Tr "위 [6/6] 의 이유를 보고 [7] → SAVE 를 다시 하세요" "See the reason under [6/6] above, then run [7] -> SAVE again") }
}

# ---- 처음부터 다시 검사 ----
Write-Info ""
Write-Info (Tr "남은 것이 있는지 다시 검사합니다 ..." "Checking again for anything left ...")
if (Get-StubPid) { Add-Todo (Tr "가짜 서버가 아직 켜져 있음" "The fake server is still running") (Tr "PC를 다시 켜면 꺼집니다" "It is gone after a PC restart") }
if (Test-HostsLeft) { Add-Todo (Tr "hosts 설정 (남아 있으면 본편이 R1152)" "hosts entries (the main game gets R1152 while they stay)") (Tr "[7]을 다시 하고 관리자 권한 창에서 '예'를 누르세요. 창이 안 뜨거나 그래도 남으면 백신의 hosts 보호를 잠깐 끄세요" "Run [7] again and click 'Yes' on the administrator prompt. If it still stays, turn off your antivirus' hosts protection for a moment") }
if (@(Get-InstalledCaThumbprints).Count -gt 0) { Add-Todo (Tr "인증서 'MHWilds Beta Offline'" "The certificate 'MHWilds Beta Offline'") (Tr "[7]을 다시 하고 윈도우 확인 창에서 '예'를 누르세요 (또는 certmgr.msc 에서 지우기)" "Run [7] again and click 'Yes' when Windows asks (or delete it in certmgr.msc)") }
$folderOk = $true
if ($folders.Count -gt 0) {
    if ($script:py) {
        Invoke-KitPython (@((Join-Path $P.Tools "reset_game.py"), "--check", "--game") + $folders) -Quiet
        if ($script:rc -ne 0) {
            $folderOk = $false
            foreach ($l in $script:PyOut) { Add-Todo ([string]$l) "" }
            if ($script:PyOut.Count -eq 0) { Add-Todo (Tr "게임 폴더를 검사하지 못함" "The game folder could not be checked") "" }
            if ($script:rc -ne 3) { $script:Todo.Add("    -> " + (Tr "게임과 게임 폴더를 쓰는 다른 프로그램을 끄고 [7]을 다시 하세요. 실행 파일만 남으면 스팀의 '게임 파일 무결성 확인'으로도 됩니다" "Close the game and any program that uses its folder, then run [7] again. For the exe alone, Steam's 'Verify integrity of game files' works too")) }      # 3 = 본편 폴더의 것만 (줄마다 할 일이 적혀 있음)
        }
    } else {
        $folderOk = $false
        Add-Todo (Tr "게임 실행 파일과 [+] 추가 콘텐츠: 파이썬을 받지 못해 되돌리지 못함" "The game exe and the [+] content: not undone, Python could not be downloaded") (Tr "인터넷에 연결하고 [7]을 다시 하세요" "Connect to the internet and run [7] again")
    }
}
# 기억해 둔 게임 폴더는 다 되돌린 뒤에만 지운다. 먼저 지우면 다음 [7] 이 그 폴더를 못 찾는다
if ($folderOk) { Remove-Item -LiteralPath (Get-GameDirFile) -Force -ErrorAction SilentlyContinue }

function Write-CacheNote {
    if (@($caches | Where-Object { -not (Test-Path -LiteralPath $_) }).Count) { Write-Info (Tr "다음에 게임을 처음 켤 때 셰이더를 다시 만드느라 시간이 걸립니다." "The next first start of the game takes longer, because it builds its shaders again.") }
}
if ($script:Todo.Count -eq 0) {
    Write-Head (Tr "준비 끝" "Ready")
    Write-Ok (Tr "이 도구가 바꾼 것이 남아 있지 않습니다. 다음 베타나 DLC 출시 때 스팀에서 그냥 실행하면 됩니다." "Nothing this tool changed is left. For the next beta or the DLC, just start the game from Steam.")
    Write-Info (Tr "이 도구를 다시 쓰려면 [1] 설치부터 하면 됩니다. 필요 없으면 이 키트 폴더를 지워도 됩니다 (세이브 백업은 _backup_save)." "To use this tool again, start with [1] Install. If you no longer need it, you can delete this kit folder (save backups are in _backup_save).")
    Write-CacheNote
    exit 0
}
Write-Head (Tr "남은 것이 있습니다" "Something is left")
foreach ($l in $script:Todo) { if ($l.StartsWith("    ->")) { Write-Info $l } else { Write-Warn2 $l } }
Write-CacheNote
Write-Info (Tr "나머지는 모두 되돌렸습니다. [7]은 몇 번을 다시 해도 됩니다." "Everything else was undone. You can run [7] as often as you like.")
exit 1
