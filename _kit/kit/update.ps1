# 업데이트: GitHub 최신 릴리즈를 받아 이 폴더에 덮어쓴다.
#  (인자 없음) 확인하고 물어본다. 받기로 하면 종료 코드 10 -> Start.cmd 가 새 창으로 -Apply 를 띄우고 스스로 닫힌다.
#              Start.cmd 가 실행 중인 동안 그 파일을 덮어쓰면 cmd 가 엉뚱한 줄을 읽기 때문.
#  -Apply      실제로 받아서 덮어쓰고 Start.cmd 를 다시 연다.
# 지키는 것: 인증서(_b\certs\ca, leaf), 로그, 실행 방식(_b\launch_mode.txt), bind.conf, 세이브 백업, _runtime
param([switch]$Apply, [switch]$Gate, [string]$Relaunch)

. (Join-Path $PSScriptRoot "common.ps1")
$P = Get-KitPaths
$root = $P.Root
$isGit = Test-Path -LiteralPath (Join-Path $root ".git")

function Stop-Here([string]$msg) {
    Write-Err2 $msg
    if ($Apply) { Read-Host "  엔터를 누르면 닫힙니다" | Out-Null }
    exit 1
}

if ($Gate) {
    # 메뉴에서 아무 번호나 눌렀는데 새 버전이 있을 때: 먼저 받으라고 안내. 넘기면 누른 메뉴를 그대로 실행
    $upd = Get-UpdateInfo
    if (-not $upd) { exit 0 }
    Write-Head "새 버전이 나왔습니다. 먼저 최신 버전을 받아 주세요"
    Write-Info ("지금 버전 : " + (Get-KitVersion) + "   ->   새 버전 : " + $upd.Version)
    if ($upd.Notes) {
        Write-Info ""
        ($upd.Notes -split "`r?`n") | Select-Object -First 10 | ForEach-Object { Write-Info ("  " + $_) }
    }
    Write-Info ""
    if (Test-GameRunning) { Write-Warn2 "게임이 켜져 있어 지금은 받을 수 없습니다. 게임을 끈 뒤 [8] 로 받으세요."; Start-Sleep -Seconds 2; exit 0 }
    $yn = Read-Host "  지금 받을까요? 끝나면 메뉴가 다시 열립니다 (Y/n, 엔터 = 받기)"
    if ($yn -match '^[nN]') { Write-Info "이번만 넘어가고 누른 메뉴를 실행합니다."; exit 0 }
    if (Test-StubRunning) { & (Join-Path $PSScriptRoot "stop.ps1") | Out-Null }
    exit 10
}

if (-not $Apply) {
    Write-Head "업데이트 확인"
    Write-Info ("지금 버전 : " + (Get-KitVersion))
    $upd = Get-UpdateInfo -Force
    if (-not $upd) { Write-Ok "최신 버전입니다 (또는 인터넷에 연결되지 않음)"; exit 0 }
    Write-Info ("새 버전   : " + $upd.Version)
    Write-Info ("릴리즈    : " + $upd.Url)
    if ($upd.Notes) {
        Write-Info ""
        ($upd.Notes -split "`r?`n") | Select-Object -First 15 | ForEach-Object { Write-Info ("  " + $_) }
    }
    Write-Info ""
    if (Test-GameRunning) { Write-Err2 "게임을 끈 뒤에 다시 하세요"; exit 0 }
    $yn = Read-Host "  지금 업데이트할까요? (Y/n, 엔터 = 받기)"
    if ($yn -match '^[nN]') { Write-Info "돌아갑니다"; exit 0 }
    if (Test-StubRunning) { & (Join-Path $PSScriptRoot "stop.ps1") | Out-Null }
    exit 10
}

# ---- 실제 업데이트 (새 창) ----
Write-Head "업데이트"
Start-Sleep -Seconds 2   # 메뉴 창이 완전히 닫히길 기다림
if (Test-GameRunning) { Stop-Here "게임을 끈 뒤에 다시 하세요" }

if ($isGit) {
    # 저장소를 git 으로 받은 경우: ZIP 을 덮어쓰지 않고 git 으로 받는다
    Write-Info "git 저장소라서 git pull 로 받습니다"
    $prev = $ErrorActionPreference; $ErrorActionPreference = "Continue"
    & git -C $root pull --ff-only 2>&1 | ForEach-Object { Write-Host ("    " + $_) }
    $rc = $LASTEXITCODE
    $ErrorActionPreference = $prev
    if ($rc -ne 0) { Stop-Here "git pull 에 실패했습니다. 위 메시지를 확인하세요" }
} else {
    $upd = Get-UpdateInfo   # 방금 확인 단계가 받아 둔 정보
    if (-not $upd) { $upd = Get-UpdateInfo -Force }
    if (-not $upd) { Stop-Here "새 버전 정보를 받지 못했습니다 (인터넷 연결 확인)" }
    $tmp = Join-Path $env:TEMP ("mhw_update_" + [guid]::NewGuid().ToString("N"))
    New-Item -ItemType Directory -Force -Path $tmp | Out-Null
    try {
        $zip = Join-Path $tmp "update.zip"
        Write-Info ("받는 중: " + $upd.Asset)
        [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
        $ProgressPreference = "SilentlyContinue"
        Invoke-WebRequest -Uri $upd.Asset -OutFile $zip -UseBasicParsing -Headers @{ "User-Agent" = "mhwilds-offline-lab" }
        Unblock-File -LiteralPath $zip
        $ex = Join-Path $tmp "x"
        Expand-Archive -LiteralPath $zip -DestinationPath $ex -Force
        $src = Get-ChildItem -LiteralPath $ex -Recurse -Filter "Start.cmd" -File |
               Where-Object { Test-Path -LiteralPath (Join-Path $_.DirectoryName "_kit\kit\common.ps1") } |
               Select-Object -First 1
        if (-not $src) { Stop-Here "받은 파일의 구조가 예상과 다릅니다. 업데이트하지 않았습니다" }
        $src = $src.DirectoryName

        $keep = @("_b\certs\ca", "_b\certs\leaf", "_b\logs", "_b\launch_mode.txt", "_b\stub\bind.conf",
                  "_backup_save", "_backup_game", "_runtime")
        $n = 0
        foreach ($f in (Get-ChildItem -LiteralPath $src -Recurse -File)) {
            $rel = $f.FullName.Substring($src.Length).TrimStart('\')
            if ($keep | Where-Object { $rel -eq $_ -or $rel.StartsWith($_ + "\") }) { continue }
            $dst = Join-Path $root $rel
            $dir = Split-Path $dst -Parent
            if (-not (Test-Path -LiteralPath $dir)) { New-Item -ItemType Directory -Force -Path $dir | Out-Null }
            Copy-Item -LiteralPath $f.FullName -Destination $dst -Force
            Unblock-File -LiteralPath $dst -ErrorAction SilentlyContinue
            $n++
        }
        Write-Ok ("파일 " + $n + "개를 새 버전으로 바꿨습니다")
        # 새 버전에서 없어진 파일 지우기 (_b\removed_files.txt 에 적힌 것만)
        $rmList = Join-Path $src "_b\removed_files.txt"
        if (Test-Path -LiteralPath $rmList) {
            foreach ($line in [System.IO.File]::ReadAllLines($rmList)) {
                $rel = $line.Trim()
                if (-not $rel -or $rel.StartsWith("#") -or $rel.Contains("..")) { continue }
                $old = Join-Path $root $rel
                if (Test-Path -LiteralPath $old -PathType Leaf) {
                    Remove-Item -LiteralPath $old -Force -ErrorAction SilentlyContinue
                    Write-Info ("  지움: " + $rel)
                    $dir = Split-Path -Parent $old
                    if ($dir -and ($dir.TrimEnd('\') -ne $root.TrimEnd('\')) -and (Test-Path -LiteralPath $dir) -and -not (Get-ChildItem -LiteralPath $dir -Force -ErrorAction SilentlyContinue)) {
                        Remove-Item -LiteralPath $dir -Force -ErrorAction SilentlyContinue   # 비면 폴더도 정리
                    }
                }
            }
        }
    } catch {
        Stop-Here ("업데이트 중 오류: " + $_.Exception.Message)
    } finally {
        Remove-Item -LiteralPath $tmp -Recurse -Force -ErrorAction SilentlyContinue
    }
}

# 다음 메뉴에서 다시 묻지 않도록 확인 기록을 지움
Remove-Item -LiteralPath (Join-Path $P.Logs "update_check.json") -Force -ErrorAction SilentlyContinue
Write-Ok ("업데이트 완료: 지금 버전 " + (Get-KitVersion))
Write-Info "  게임 파일 수정 방식이 바뀌었을 수 있으니 [1] 설치를 한 번 다시 해 두면 안전합니다."
Start-Sleep -Seconds 2
$menu = $Relaunch
if (-not $menu -or -not (Test-Path -LiteralPath $menu)) { $menu = Join-Path $root "_kit\Start.cmd" }
Start-Process -FilePath $menu
