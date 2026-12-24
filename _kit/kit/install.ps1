param([string]$GameDir)

. (Join-Path $PSScriptRoot "common.ps1")
$P = Get-KitPaths
Invoke-KitCleanup

Write-Head (Tr "설치" "Install")

# ---- 1. Python 与依赖 ----
Write-Info (Tr "[1/5] 파이썬 확인" "[1/5] Checking Python")
$py = Get-PythonExe
if (-not $py) {
    Write-Warn2 (Tr "이 PC에 파이썬이 없어서 키트 전용 파이썬을 받습니다 (이 폴더의 _runtime 안에만 들어가고 윈도우에는 설치하지 않음)" "No Python on this PC, downloading the kit's own Python (goes only into _runtime in this folder, nothing is installed into Windows)")
    if (Install-KitPython) { $py = Get-PythonExe }
}
if (-not $py) {
    Write-Err2 (Tr "파이썬을 준비하지 못했습니다. 인터넷 연결을 확인하고 [1] 을 다시 하세요. 계속 안 되면 python.org 에서 파이썬을 직접 설치한 뒤 [1] 을 하세요." "Could not prepare Python. Check your internet connection and run [1] again. If it keeps failing, install Python from python.org yourself and run [1].")
    return
}
$bundled = ($py -like "*\_runtime\python\*")
$ver = (& $py -c "import sys;print('%d.%d'%sys.version_info[:2])" 2>$null)
Write-Ok ("Python " + $ver + "  " + $py + $(if ($bundled) { (Tr "  (키트 전용 파이썬)" "  (kit's own Python)") } else { "" }))

$depsOk = Test-PythonImport "import msgpack, h2, cryptography"
if (-not $depsOk) {
    Write-Warn2 (Tr "부품(msgpack / h2 / cryptography)이 없어서 설치합니다 ..." "Packages (msgpack / h2 / cryptography) missing, installing ...")
    $prevEap = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    & $py -m pip install --quiet msgpack h2 cryptography 2>&1 | Out-Null
    $ErrorActionPreference = $prevEap
    $depsOk = Test-PythonImport "import msgpack, h2, cryptography"
    if (-not $depsOk -and -not $bundled) {
        # PC의 파이썬이 오래됐거나 pip 이 망가진 경우: 키트 전용 파이썬으로 다시 시도
        Write-Warn2 (Tr "PC의 파이썬으로 부품을 설치하지 못해 키트 전용 파이썬을 받아 다시 해 봅니다 ..." "Could not install packages with this PC's Python, downloading the kit's own Python and trying again ...")
        if (Install-KitPython) {
            $py = Get-PythonExe
            $bundled = $true
            Write-Ok ("Python " + $KIT_PY_VERSION + "  " + $py + (Tr "  (키트 전용 파이썬)" "  (kit's own Python)"))
            $ErrorActionPreference = "Continue"
            & $py -m pip install --quiet --disable-pip-version-check --no-warn-script-location msgpack h2 cryptography 2>&1 | Out-Null
            $ErrorActionPreference = $prevEap
            $depsOk = Test-PythonImport "import msgpack, h2, cryptography"
        }
    }
}
if ($depsOk) { Write-Ok (Tr "파이썬 부품 준비됨 (msgpack, h2, cryptography)" "Python packages ready (msgpack, h2, cryptography)") } else { Write-Err2 (Tr "부품 설치 실패. 인터넷 연결을 확인하고 [1] 을 다시 하세요. 계속 안 되면 진단.cmd 를 실행하세요" "Package install failed. Check your internet connection and run [1] again. If it keeps failing, run 진단.cmd") }

# ---- 2. 证书 ----
Write-Info (Tr "[2/5] 인증서 만들기 (있으면 그대로 사용)" "[2/5] Creating certificates (reused if present)")
$mk = Join-Path $P.Certs "make_certs.py"
if (-not (Test-Path $mk)) { Write-Err2 ((Tr "파일이 없습니다: " "File not found: ") + $mk); return }
& $py $mk 2>&1 | ForEach-Object { Write-Host ("    " + $_) -ForegroundColor DarkGray }

$defCrt = Join-Path $P.Certs "leaf\_default.crt"
$defKey = Join-Path $P.Certs "leaf\_default.key"
if ((Test-Path $defCrt) -and (Test-Path $defKey)) {
    Write-Ok (Tr "기본 서버 인증서 준비됨" "Default server certificate ready")
} else {
    Write-Warn2 (Tr "기본 서버 인증서가 없습니다. [2] 시작 때 다시 만들어 봅니다" "No default server certificate. Will try again on [2] Start")
}

# ---- 3. 根证书 ----
Write-Info (Tr "[3/5] 루트 인증서 신뢰 등록 (보안 경고 창이 뜨면 '예')" "[3/5] Trusting the root certificate (click 'Yes' on the security warning)")
$caPath = Join-Path $P.Certs "ca\rootCA.crt"
if (Test-CaInstalled) {
    Write-Ok (Tr "루트 인증서가 이미 신뢰 목록에 있습니다" "The root certificate is already trusted")
} elseif ((@(Get-InstalledCaThumbprints).Count -gt 0) -and (Test-Path $caPath)) {
    # 예전 ZIP의 인증서만 있음 → 이 폴더의 새 인증서를 추가로 설치 (보안 경고 창이 뜸)
    Write-Warn2 (Tr "신뢰 목록에 예전 버전의 인증서만 있어서, 이 폴더의 새 인증서를 등록합니다" "Only an old version of the certificate is trusted, registering this folder's new certificate")
    certutil -addstore -user Root $caPath 2>&1 | Out-Null
    if (Test-CaInstalled) { Write-Ok (Tr "루트 인증서 등록 완료" "Root certificate registered") }
    else { Write-Err2 (Tr "등록 실패 (보안 경고 창에서 '예'를 눌러야 합니다). [1] 을 다시 하세요" "Registration failed (you need to click 'Yes' on the security warning). Run [1] again") }
} elseif (Test-Path $caPath) {
    certutil -addstore -user Root $caPath 2>&1 | Out-Null
    if (Test-CaInstalled) { Write-Ok (Tr "루트 인증서 등록 완료" "Root certificate registered") }
    else { Write-Err2 (Tr "등록 실패. [1] 을 다시 하세요 (보안 경고 창에서 '예')" "Registration failed. Run [1] again (click 'Yes' on the security warning)") }
} else { Write-Err2 ((Tr "파일이 없습니다: " "File not found: ") + $caPath) }

# ---- 4. hosts ----
# hosts 는 [2] 로 게임을 켤 때만 적용하고 게임이 꺼지면 되돌린다 (계속 켜 두면 본편이 R1152).
Write-Info (Tr "[4/5] hosts (캡콤 서버 주소를 내 PC로)" "[4/5] hosts (point Capcom server addresses to this PC)")
Write-Ok (Tr "hosts 는 [2] 로 게임을 켤 때만 적용되고, 게임을 끄면 자동으로 되돌려집니다" "hosts is applied only while the game runs via [2] and is undone automatically when you close the game")
if ((Test-HostsConfigured) -and -not (Get-HostsSessionPid) -and -not (Test-GameRunning)) {
    Write-Warn2 (Tr "예전 방식으로 hosts 가 계속 켜져 있습니다 (본편 R1152 원인). 지웁니다" "hosts is still permanently on from an old version (causes R1152 in the main game). Removing it")
    [void](Stop-HostsSession)
}

# ---- 收尾 ----

# ---- 5. 游戏 exe 补丁 + steam_appid ----
Write-Info (Tr "[5/5] 게임 실행 파일 수정 (스팀 확인 우회)" "[5/5] Patching the game exe (Steam check bypass)")
$patch = Join-Path $P.Tools "patch_exe.py"
$game = Get-GameDir -Override $GameDir -Interactive
if ($game) { Save-GameDir $game }      # 다음부터 크래시 로그 보내기 등이 바로 찾는다 (F57)
if ($game -and (Test-Path $patch) -and ((Get-LaunchPref) -eq "steam")) {
    # [6] 에서 '스팀으로 실행'을 고른 사용자: 게임 파일을 고치지 않는다
    Write-Ok (Tr "실행 방식이 '스팀으로 실행'이라 게임 파일을 고치지 않습니다 (바꾸려면 메뉴 [6])" "Launch mode is 'Run via Steam', so game files are not patched (change it in menu [6])")
    & $py $patch --game $game --uninstall 2>&1 | ForEach-Object { Write-Host ("    " + $_) -ForegroundColor DarkGray }
    [void](Uninstall-SteamInputFix $game -Quiet)
} elseif ($game -and (Test-Path $patch)) {
    & $py $patch --game $game --install 2>&1 | ForEach-Object { Write-Host ("    " + $_) -ForegroundColor DarkGray }
    [void](Install-SteamInputFix $game)
    Write-Info (Tr "  참고: 이 방식으로 켰을 때 켜자마자 튕기는데 스팀 플레이 버튼으로는 켜지는 계정이면, 메뉴 [6] 에서 '스팀으로 실행'을 고르세요." "  Note: if the game crashes right away with this mode but starts from Steam's Play button on your account, choose 'Run via Steam' in menu [6].")
} elseif (-not $game) {
    Write-Warn2 (Tr "게임 폴더를 못 찾아서 게임 수정을 건너뜁니다. [1] 을 다시 하고 게임 폴더를 끌어다 놓으세요" "Game folder not found, skipping the game patch. Run [1] again and drag in the game folder")
} else {
    Write-Warn2 ((Tr "파일이 없습니다: " "File not found: ") + $patch)
}

Write-Head (Tr "설치 결과" "Install result")
Write-Info ((Tr "인증서: " "Certificate: ") + $(if (Test-CaInstalled) { "OK" } else { (Tr "안 됨" "not set") }))
Write-Info (Tr "hosts : 게임을 켤 때만 적용 (관리자 권한 창에서 '예')" "hosts : applied only while playing (click 'Yes' on the administrator prompt)")
Write-Info ""
Write-Info (Tr "다음: 메뉴에서 [2] 시작을 고르세요." "Next: choose [2] Start in the menu.")
