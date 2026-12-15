param([string]$GameDir)

. (Join-Path $PSScriptRoot "common.ps1")
$P = Get-KitPaths

Write-Head "一键安装"

# ---- 1. Python 与依赖 ----
Write-Info "[1/5] 检查 Python 运行时"
$py = Get-PythonExe
if (-not $py) {
    Write-Err2 "找不到 python：发布包应带内置运行时（_runtime\python\python.exe）。若缺失可安装 Python 3.11+ 并加入 PATH。"
    return
}
$bundled = ($py -like "*\_runtime\python\*")
$ver = (& $py -c "import sys;print('%d.%d'%sys.version_info[:2])" 2>$null)
Write-Ok ("Python " + $ver + "  " + $py + $(if ($bundled) { "  (内置运行时)" } else { "" }))

$depsOk = Test-PythonImport "import msgpack, h2, cryptography"
if (-not $depsOk) {
    Write-Warn2 "缺少依赖（msgpack / h2 / cryptography），尝试安装 ..."
    $prevEap = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    & $py -m pip install --quiet msgpack h2 cryptography 2>&1 | Out-Null
    $ErrorActionPreference = $prevEap
    $depsOk = Test-PythonImport "import msgpack, h2, cryptography"
}
if ($depsOk) { Write-Ok "Python 依赖就绪（msgpack, h2, cryptography）" } else { Write-Err2 "依赖安装失败；桩至少需要 msgpack，签发证书需要 cryptography" }

# ---- 2. 证书 ----
Write-Info "[2/5] 生成/复用证书"
$mk = Join-Path $P.Certs "make_certs.py"
if (-not (Test-Path $mk)) { Write-Err2 ("缺少 " + $mk); return }
& $py $mk 2>&1 | ForEach-Object { Write-Host ("    " + $_) -ForegroundColor DarkGray }

$defCrt = Join-Path $P.Certs "leaf\_default.crt"
$defKey = Join-Path $P.Certs "leaf\_default.key"
if ((Test-Path $defCrt) -and (Test-Path $defKey)) {
    Write-Ok "_default 兜底证书就绪（无 SNI 连接用，SAN 含回环 IP）"
} else {
    Write-Warn2 "缺少 _default 证书，稍后启动时会再尝试自动签发"
}

# ---- 3. 根证书 ----
Write-Info "[3/5] 安装根证书到 CurrentUser\Root"
$caPath = Join-Path $P.Certs "ca\rootCA.crt"
if (Test-CaInstalled) {
    Write-Ok "根证书已在信任列表"
} elseif ((@(Get-InstalledCaThumbprints).Count -gt 0) -and (Test-Path $caPath)) {
    # 예전 ZIP의 인증서만 있음 → 이 폴더의 새 인증서를 추가로 설치 (보안 경고 창이 뜸)
    Write-Warn2 "信任列表里是旧的根证书（以前下载的版本），安装这个文件夹的新证书"
    certutil -addstore -user Root $caPath 2>&1 | Out-Null
    if (Test-CaInstalled) { Write-Ok "已安装根证书" }
    else { Write-Err2 "安装失败（安全警告里要点「是」），可重新运行 [1]" }
} elseif (Test-Path $caPath) {
    certutil -addstore -user Root $caPath 2>&1 | Out-Null
    if (Test-CaInstalled) { Write-Ok "已安装根证书" }
    else { Write-Err2 "安装失败，请手动运行 install_ca.ps1" }
} else { Write-Err2 ("找不到 " + $caPath) }

# ---- 4. hosts（需要管理员）----
Write-Info "[4/5] 配置 hosts 重定向"
if ((Test-HostsConfigured) -and (Test-HostsValid)) {
    Write-Ok "hosts 已配置（13 个域名）"
} else {
    if (Test-HostsConfigured) { Write-Warn2 "hosts 里是 0.0.0.0（旧版本的问题），重新写入 127.0.0.1" }
    $hs = Join-Path $P.Tools "install_hosts.ps1"
    if (-not (Test-Path $hs)) { Write-Err2 ("缺少 " + $hs); return }
    Write-Warn2 "需要管理员权限写入 hosts，稍后会弹 UAC，请点「是」"
    Start-Sleep -Milliseconds 600
    try {
        Start-Process powershell -Verb RunAs -ArgumentList '-NoProfile','-ExecutionPolicy','Bypass','-File',"`"$hs`"" -Wait -ErrorAction Stop
        Start-Sleep -Seconds 1
        if (Test-HostsConfigured) { Write-Ok "hosts 已写入" }
        else { Write-Err2 "hosts 写入未生效，可手动运行 tools\install_hosts.ps1" }
    } catch {
        Write-Err2 ("UAC 被拒绝或失败：" + $_.Exception.Message)
        Write-Info "可手动以管理员身份运行："
        Write-Info ("    powershell -ExecutionPolicy Bypass -File `"" + $hs + "`"")
    }
}

# ---- 收尾 ----

# ---- 5. 游戏 exe 补丁 + steam_appid ----
Write-Info "[5/5] 游戏 exe 补丁（绕过 Steam 授权校验）"
$patch = Join-Path $P.Tools "patch_exe.py"
$game = Get-GameDir -Override $GameDir -Interactive
if ($game -and (Test-Path $patch)) {
    & $py $patch --game $game --install 2>&1 | ForEach-Object { Write-Host ("    " + $_) -ForegroundColor DarkGray }
} elseif (-not $game) {
    Write-Warn2 "未找到游戏目录，跳过 exe 补丁；可稍后加 -GameDir 再跑一次 install.ps1"
} else {
    Write-Warn2 ("缺少 " + $patch)
}

Write-Head "安装结果"
Write-Info ("证书 : " + $(if (Test-CaInstalled) { "OK" } else { "未完成" }))
Write-Info ("hosts: " + $(if (Test-HostsConfigured) { "OK" } else { "未完成" }))
Write-Info ""
Write-Info "下一步：回到菜单选 [2] 启动。"
