# 업데이트: GitHub 최신 릴리즈를 받아 이 폴더에 덮어쓴다.
#  (인자 없음) 확인하고 물어본다. 받기로 하면 종료 코드 10 -> Start.cmd 가 새 창으로 -Apply 를 띄우고 스스로 닫힌다.
#              Start.cmd 가 실행 중인 동안 그 파일을 덮어쓰면 cmd 가 엉뚱한 줄을 읽기 때문.
#  -Apply      실제로 받아서 덮어쓰고 Start.cmd 를 다시 연다.
# 지키는 것: 인증서(_b\certs\ca, leaf), 로그, 실행 방식(_b\launch_mode.txt), bind.conf, 세이브 백업, _runtime
param([switch]$Apply, [switch]$Gate, [string]$Relaunch)

. (Join-Path $PSScriptRoot "common.ps1")
$P = Get-KitPaths
$root = $P.Root
# .git 이 있어도 이 PC에 git 이 없으면 (GitHub Desktop 으로 받았거나 폴더째 옮겨 온 경우) ZIP 으로 받는다
$isGit = (Test-Path -LiteralPath (Join-Path $root ".git")) -and [bool](Get-Command git -CommandType Application -ErrorAction SilentlyContinue)

function Stop-Here([string]$msg) {
    Write-Err2 $msg
    if ($Apply) { Read-Host (Tr "  엔터를 누르면 닫힙니다" "  Press Enter to close") | Out-Null }
    exit 1
}

if ($Gate) {
    # 메뉴에서 아무 번호나 눌렀는데 새 버전이 있을 때: 먼저 받으라고 안내. 넘기면 누른 메뉴를 그대로 실행
    $upd = Get-UpdateInfo
    if (-not $upd) { exit 0 }
    Write-Head (Tr "새 버전이 나왔습니다. 먼저 최신 버전을 받아 주세요" "A new version is out. Please get the latest version first")
    Write-Info ((Tr "지금 버전 : " "Current version: ") + (Get-KitVersion) + (Tr "   ->   새 버전 : " "   ->   new version: ") + $upd.Version)
    if ($upd.Notes) {
        Write-Info ""
        ($upd.Notes -split "`r?`n") | Select-Object -First 10 | ForEach-Object { Write-Info ("  " + $_) }
    }
    Write-Info ""
    if (Test-GameRunning) { Write-Warn2 (Tr "게임이 켜져 있어 지금은 받을 수 없습니다. 게임을 끈 뒤 [8] 로 받으세요." "The game is running, so it cannot be downloaded now. Close the game and use [8]."); Start-Sleep -Seconds 2; exit 0 }
    $yn = Read-Host (Tr "  지금 받을까요? 끝나면 메뉴가 다시 열립니다 (Y/n, 엔터 = 받기)" "  Download now? The menu reopens when done (Y/n, Enter = download)")
    if ($yn -match '^[nN]') { Write-Info (Tr "이번만 넘어가고 누른 메뉴를 실행합니다." "Skipping this time and running the menu item you chose."); exit 0 }
    if (Test-StubRunning) { & (Join-Path $PSScriptRoot "stop.ps1") | Out-Null }
    exit 10
}

if (-not $Apply) {
    Write-Head (Tr "업데이트 확인" "Check for updates")
    Write-Info ((Tr "지금 버전 : " "Current version: ") + (Get-KitVersion))
    $upd = Get-UpdateInfo -Force
    if (-not $upd) { Write-Ok (Tr "최신 버전입니다 (또는 인터넷에 연결되지 않음)" "You have the latest version (or no internet connection)"); exit 0 }
    Write-Info ((Tr "새 버전   : " "New version : ") + $upd.Version)
    Write-Info ((Tr "릴리즈    : " "Release     : ") + $upd.Url)
    if ($upd.Notes) {
        Write-Info ""
        ($upd.Notes -split "`r?`n") | Select-Object -First 15 | ForEach-Object { Write-Info ("  " + $_) }
    }
    Write-Info ""
    if (Test-GameRunning) { Write-Err2 (Tr "게임을 끈 뒤에 다시 하세요" "Close the game and try again"); exit 0 }
    $yn = Read-Host (Tr "  지금 업데이트할까요? (Y/n, 엔터 = 받기)" "  Update now? (Y/n, Enter = download)")
    if ($yn -match '^[nN]') { Write-Info (Tr "돌아갑니다" "Going back"); exit 0 }
    if (Test-StubRunning) { & (Join-Path $PSScriptRoot "stop.ps1") | Out-Null }
    exit 10
}

# ---- 실제 업데이트 (새 창) ----
Write-Head (Tr "업데이트" "Update")
Start-Sleep -Seconds 2   # 메뉴 창이 완전히 닫히길 기다림
if (Test-GameRunning) { Stop-Here (Tr "게임을 끈 뒤에 다시 하세요" "Close the game and try again") }

if ($isGit) {
    # 저장소를 git 으로 받은 경우: ZIP 을 덮어쓰지 않고 git 으로 받는다
    Write-Info (Tr "git 저장소라서 git pull 로 받습니다" "This is a git repository, updating with git pull")
    $prev = $ErrorActionPreference; $ErrorActionPreference = "Continue"
    & git -C $root pull --ff-only 2>&1 | ForEach-Object { Write-Host ("    " + $_) }
    $rc = $LASTEXITCODE
    $ErrorActionPreference = $prev
    if ($rc -ne 0) {
        Write-Info (Tr "  이 폴더의 파일을 직접 고친 적이 없다면, 숨김 폴더 .git 을 지우고 [8] 을 다시 하면 ZIP 으로 받습니다." "  If you never edited files in this folder, delete the hidden .git folder and run [8] again to update with the ZIP.")
        Stop-Here (Tr "git pull 에 실패했습니다. 위 메시지를 확인하세요" "git pull failed. Check the messages above")
    }
} else {
    $upd = Get-UpdateInfo   # 방금 확인 단계가 받아 둔 정보
    if (-not $upd) { $upd = Get-UpdateInfo -Force }
    if (-not $upd) { Stop-Here (Tr "새 버전 정보를 받지 못했습니다 (인터넷 연결 확인)" "Could not get the new version info (check your internet connection)") }
    # 이 키트의 GitHub 저장소 릴리즈에서만 받는다 (다른 주소로 바뀌어 있으면 받지 않음)
    $okPrefix = @("https://github.com/$UPDATE_REPO/releases/download/", "https://api.github.com/repos/$UPDATE_REPO/zipball/")
    if (-not ($okPrefix | Where-Object { ([string]$upd.Asset).StartsWith($_, [StringComparison]::OrdinalIgnoreCase) })) {
        Stop-Here ((Tr "받을 주소가 이 키트의 GitHub 릴리즈가 아니라서 받지 않습니다: " "The download address is not this kit's GitHub release, not downloading: ") + $upd.Asset)
    }
    $tmp = Join-Path $env:TEMP ("mhw_update_" + [guid]::NewGuid().ToString("N"))
    New-Item -ItemType Directory -Force -Path $tmp | Out-Null
    try {
        $zip = Join-Path $tmp "update.zip"
        Write-Info ((Tr "받는 중: " "Downloading: ") + $upd.Asset)
        try { Save-Download $upd.Asset $zip } catch {
            Write-Err2 ((Tr "받지 못했습니다: " "Could not download: ") + $_.Exception.Message)
            Write-Info (Tr "  직접 받아서 업데이트할 수 있습니다:" "  You can update by hand:")
            Write-Info ((Tr "  1) 인터넷 브라우저로 이 주소를 열고 ZIP 파일을 받습니다: " "  1) Open this address in your browser and download the ZIP file: ") + $upd.Url)
            Write-Info ((Tr "  2) 이 창을 닫고, ZIP 안의 mhwilds-offline-lab 폴더에 든 것을 모두 이 폴더에 덮어씁니다: " "  2) Close this window and copy everything inside the ZIP's mhwilds-offline-lab folder over this folder: ") + $root)
            Stop-Here (Tr "업데이트하지 않았습니다" "Not updated")
        }
        # GitHub 가 알려 준 SHA-256 과 받은 파일이 같은지 확인 (중간에 바뀌거나 깨진 파일은 덮어쓰지 않음)
        if ($upd.Digest -match '^sha256:([0-9a-fA-F]{64})$') {
            $want = $Matches[1].ToLower()
            $got = (Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash.ToLower()
            if ($got -ne $want) { Stop-Here (Tr "받은 파일이 GitHub 릴리즈 파일과 다릅니다(SHA-256 불일치). 업데이트하지 않았습니다" "The downloaded file does not match the GitHub release file (SHA-256 mismatch). Not updated") }
            Write-Ok ((Tr "파일 확인 완료 (SHA-256 " "File verified (SHA-256 ") + $got.Substring(0, 12) + "...)")
        }
        Unblock-File -LiteralPath $zip
        $ex = Join-Path $tmp "x"
        Write-Info (Tr "압축 푸는 중 ..." "Unpacking ...")
        Add-Type -AssemblyName System.IO.Compression.FileSystem
        [IO.Compression.ZipFile]::ExtractToDirectory($zip, $ex)
        $src = Get-ChildItem -LiteralPath $ex -Recurse -Filter "Start.cmd" -File |
               Where-Object { Test-Path -LiteralPath (Join-Path $_.DirectoryName "_kit\kit\common.ps1") } |
               Select-Object -First 1
        if (-not $src) { Stop-Here (Tr "받은 파일의 구조가 예상과 다릅니다. 업데이트하지 않았습니다" "The downloaded file has an unexpected layout. Not updated") }
        $src = $src.DirectoryName

        $keep = @("_b\certs\ca", "_b\certs\leaf", "_b\logs", "_b\launch_mode.txt", "_b\game_dir.txt", "_b\stub\bind.conf",
                  "_backup_save", "_backup_game", "_runtime")
        $n = 0; $seen = 0
        # VERSION 은 맨 마지막에: 바꾸다가 끊기면 예전 버전으로 남아 있어야 [8] 이 업데이트를 다시 권한다
        $ver = Join-Path $src "VERSION"
        $all = @(Get-ChildItem -LiteralPath $src -Recurse -File)
        $files = @($all | Where-Object { $_.FullName -ne $ver }) + @($all | Where-Object { $_.FullName -eq $ver })
        foreach ($f in $files) {
            $seen++
            if ($seen % 10 -eq 0) { Write-Live ("    " + (Tr "새 파일로 바꾸는 중  " "Replacing files  ") + $seen + "/" + $files.Count) }
            $rel = $f.FullName.Substring($src.Length).TrimStart('\')
            if ($keep | Where-Object { $rel -eq $_ -or $rel.StartsWith($_ + "\") }) { continue }
            $dst = Join-Path $root $rel
            $dir = Split-Path $dst -Parent
            if (-not (Test-Path -LiteralPath $dir)) { New-Item -ItemType Directory -Force -Path $dir | Out-Null }
            Copy-Item -LiteralPath $f.FullName -Destination $dst -Force
            Unblock-File -LiteralPath $dst -ErrorAction SilentlyContinue
            $n++
        }
        Write-Live ("    " + (Tr "새 파일로 바꾸기  " "Replacing files  ") + $files.Count + "/" + $files.Count) -End
        Write-Ok ((Tr "파일 " "Replaced ") + $n + (Tr "개를 새 버전으로 바꿨습니다" " files with the new version"))
        # 새 버전에서 없어진 파일 지우기 (_b\removed_files.txt 에 적힌 것만)
        $rmList = Join-Path $src "_b\removed_files.txt"
        if (Test-Path -LiteralPath $rmList) {
            foreach ($line in [System.IO.File]::ReadAllLines($rmList)) {
                $rel = $line.Trim()
                if (-not $rel -or $rel.StartsWith("#") -or $rel.Contains("..")) { continue }
                $old = Join-Path $root $rel
                if (Test-Path -LiteralPath $old -PathType Leaf) {
                    Remove-Item -LiteralPath $old -Force -ErrorAction SilentlyContinue
                    Write-Info ((Tr "  지움: " "  Removed: ") + $rel)
                    $dir = Split-Path -Parent $old
                    if ($dir -and ($dir.TrimEnd('\') -ne $root.TrimEnd('\')) -and (Test-Path -LiteralPath $dir) -and -not (Get-ChildItem -LiteralPath $dir -Force -ErrorAction SilentlyContinue)) {
                        Remove-Item -LiteralPath $dir -Force -ErrorAction SilentlyContinue   # 비면 폴더도 정리
                    }
                }
            }
        }
    } catch {
        Stop-Here ((Tr "업데이트 중 오류: " "Error during update: ") + $_.Exception.Message)
    } finally {
        Remove-Item -LiteralPath $tmp -Recurse -Force -ErrorAction SilentlyContinue
    }
}

# 다음 메뉴에서 다시 묻지 않도록 확인 기록을 지움
Remove-Item -LiteralPath (Join-Path $P.Logs "update_check.json") -Force -ErrorAction SilentlyContinue
Write-Ok ((Tr "업데이트 완료: 지금 버전 " "Update done: now version ") + (Get-KitVersion))
Write-Info (Tr "  게임 파일 수정 방식이 바뀌었을 수 있으니 [1] 설치를 한 번 다시 해 두면 안전합니다." "  The game patch may have changed, so running [1] Install once more is the safe choice.")
if ((Get-ContentState (Get-GameDir)) -in @("old", "cut", "gone")) {
    Write-Info (Tr "  본편 몬스터는 아직 예전 버전입니다. 다음에 [2] 시작을 누르면 자동으로 맞추고, [+] 로 지금 받을 수도 있습니다." "  The main-game monsters are still the older version. [2] Start brings them up to date, or get them now with [+].")
    Start-Sleep -Seconds 3
}
Start-Sleep -Seconds 2
$menu = $Relaunch
if (-not $menu -or -not (Test-Path -LiteralPath $menu)) { $menu = Join-Path $root "_kit\Start.cmd" }
Start-Process -FilePath $menu
