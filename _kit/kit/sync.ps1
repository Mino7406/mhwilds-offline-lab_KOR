# [2] 시작이 게임을 켜기 전에 부른다: 예전 판으로 해 둔 [1]·[+]·[C]·[4]·[5] 를 이 판에 맞춘다. 묻지 않는다.
# 할 일이 없으면 아무것도 적지 않는다. 실패해도 게임은 그대로 켠다 (start.ps1 은 결과를 보지 않는다).
param([Parameter(Mandatory = $true)][string]$GameDir)
. (Join-Path $PSScriptRoot "common.ps1")
$ErrorActionPreference = "Continue"
$P = Get-KitPaths
$py = Get-PythonExe
if (-not $py -or (Test-GameRunning)) { return }      # 켜져 있는 게임의 파일과 세이브는 건드리지 않는다
$pref = Get-LaunchPref

# ---- [1] 게임 실행 파일: 예전 판이 일부만 고쳐 둔 것 ----
if ((Get-GamePatchMode $GameDir) -eq "partial") {
    Write-Info (Tr "게임 실행 파일을 이 버전에 맞추는 중 ..." "Bringing the game exe up to this version ...")
    $what = if ($pref -eq "steam") { "--uninstall" } else { "--install" }
    & $py -B (Join-Path $P.Tools "patch_exe.py") --game $GameDir $what | ForEach-Object { Write-Host ("    " + $_) -ForegroundColor DarkGray }
    if ($LASTEXITCODE -ne 0) { Write-Warn2 (Tr "맞추지 못했습니다. 게임이 안 켜지면 [1] 설치를 다시 하세요." "Could not do it. If the game does not start, run [1] Install again.") }
}

# ---- [+]·[C] 추가 콘텐츠: 설치한 적이 있고 이 판에서 달라진 파일이 있을 때만 ----
$tool = Join-Path $P.Tools "content.py"
& $py -B $tool --game $GameDir --pending | Out-Null
if ($LASTEXITCODE -eq 20) {
    # 본편이 없는 등으로 실패하면 시작할 때마다 되풀이하지 않게 그날은 쉰다
    $failed = Join-Path $P.Logs "sync_failed.txt"
    $today = (Get-KitVersion) + "|" + (Get-Date -Format "yyyy-MM-dd")
    $was = if (Test-Path -LiteralPath $failed) { ([IO.File]::ReadAllText($failed)).Trim() } else { "" }
    if ($was -eq $today) {
        Write-Warn2 (Tr "추가 몬스터가 아직 예전 버전입니다. [+] 를 눌러 받으세요." "Additional monsters are still the older version. Use [+] to update them.")
    } else {
        Write-Head (Tr "추가 몬스터를 이 버전에 맞추는 중 (한 번만 합니다)" "Updating additional monsters to this version (once only)")
        & $py -B -u $tool --game $GameDir
        if ($LASTEXITCODE -eq 0) {
            Remove-Item -LiteralPath $failed -Force -ErrorAction SilentlyContinue
            Write-Ok (Tr "추가 몬스터 업데이트 완료" "Additional monsters updated")
        } else {
            New-Item -ItemType Directory -Force -Path $P.Logs | Out-Null
            [IO.File]::WriteAllText($failed, $today)
            Write-Warn2 (Tr "추가 몬스터를 맞추지 못해 예전 것으로 켭니다. 위 메시지를 확인하고 [+] 를 누르세요." "Could not update the additional monsters, so the game starts with the older ones. See the message above and use [+].")
        }
    }
}

# ---- [4]·[5] 키트 세이브 (복장·고우키는 [+] 가 깐 자료를 보고 정하므로 마지막에) ----
$saveArgs = @("-B", "-u", (Join-Path $P.Tools "save_sync.py"), "--backup-root", $P.Root, "--game", $GameDir)
if ($pref -eq "steam") { $saveArgs += "--steam-mode" }
& $py @saveArgs
