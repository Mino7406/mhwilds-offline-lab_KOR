param([switch]$Quick)

. (Join-Path $PSScriptRoot "common.ps1")
$P = Get-KitPaths

$stub  = if (Test-StubRunning) { "运行中 (PID " + (Get-StubPid) + ")" } else { "未运行" }
$hosts = if (-not (Test-HostsConfigured)) { "未配置" } elseif (Test-HostsValid) { "已配置" } else { "错误(0.0.0.0) 请重跑[1]" }
$ca    = if (Test-CaInstalled) { "已安装" } else { "未安装" }
$gdir  = Get-GameDir

# 供 Start.cmd 解析的三行
Write-Output ("STUB="  + $stub)
Write-Output ("HOSTS=" + $hosts)
Write-Output ("CA="    + $ca)

if ($Quick) { return }

$game = Get-GameDir -Interactive
Write-Head "详细状态"

Write-Info ("核心目录   : " + $P.Core)
Write-Info ("游戏目录   : " + $(if ($game) { $game } else { "未找到（可在 start.ps1 里用 -GameDir 指定）" }))
Write-Info ("桩         : " + $stub)
Write-Info ("hosts      : " + $hosts)
Write-Info ("根证书     : " + $ca)
if (Test-GameRunning) { Write-Info "游戏进程   : 运行中" } else { Write-Info "游戏进程   : 未运行" }

if (Test-Path $P.Steam) {
    $payload = Join-Path $P.Steam "payload\steam_api64.dll"
    $manifest = Join-Path $P.Steam "install_manifest.json"
    if (Test-Path $manifest) { Write-Warn2 "Steam 伪装   : 已安装" }
    elseif (Test-Path $payload) { Write-Info "Steam 伪装   : 未安装（载荷已就绪）" }
    else { Write-Info "Steam 伪装   : 未安装（载荷缺失，需自行下载 Goldberg）" }
}

Write-Head "hosts 里的重定向条目"
$h = Join-Path $env:SystemRoot "System32\drivers\etc\hosts"
if (Test-Path $h) {
    $lines = [System.IO.File]::ReadAllLines($h) | Where-Object { $_ -match "^127\.0\.0\.1\s+" }
    if ($lines) { $lines | ForEach-Object { Write-Host ("    " + $_.Trim()) } }
    else { Write-Info "（无）" }
}

Write-Head ("监听端口 " + (Get-StubAddress))
$c = Get-NetTCPConnection -LocalPort $STUB_PORT -State Listen -ErrorAction SilentlyContinue
if ($c) { $c | ForEach-Object { Write-Info ("监听 " + $_.LocalAddress + ":" + $_.LocalPort + "  PID " + $_.OwningProcess) } }
else { Write-Info "未监听" }

$other = Get-Loopback443Owner
if ($other) {
    Write-Info ("提示：127.0.0.1:443 由 " + $other + " 占用（与本工具无关，不影响桩）")
}

Write-Head "最近日志"
$log = Get-ChildItem (Join-Path $P.Logs "stub_*.log") -ErrorAction SilentlyContinue |
       Sort-Object LastWriteTime -Descending | Select-Object -First 1
if ($log) {
    Write-Info ($log.Name + "   " + [math]::Round($log.Length/1KB,1) + " KB   " + $log.LastWriteTime)
    Get-Content $log.FullName | Where-Object { $_ -notmatch 'STATS' } | Select-Object -Last 8 |
        ForEach-Object { Write-Host ("    " + $_) -ForegroundColor DarkGray }
} else { Write-Info "（无）" }
