# 公共函数：被 kit\*.ps1 点 source 引用
# 约定：$CORE 由各脚本自己算出来 = <根>\_b

$ErrorActionPreference = "Stop"

function Get-KitPaths {
    $kitDir  = Split-Path $PSScriptRoot -Parent          # _kit
    $root    = Split-Path $kitDir -Parent                # 项目根
    return @{
        Kit    = $kitDir
        Root   = $root
        Core   = Join-Path $root "_b"
        Stub   = Join-Path $root "_b\stub"
        Tools  = Join-Path $root "_b\tools"
        Certs  = Join-Path $root "_b\certs"
        Logs   = Join-Path $root "_b\logs"
        Steam  = Join-Path $root "_b\steam_emu"
    }
}

function Get-GameDir {
    param([string]$Override)
    if ($Override) { return $Override }
    $guess = "<GAME_DIR>"
    if (Test-Path $guess) { return $guess }
    # 从 steam 库配置里找
    $vdf = "C:\Program Files (x86)\Steam\steamapps\libraryfolders.vdf"
    if (Test-Path $vdf) {
        $txt = Get-Content $vdf -Raw
        foreach ($m in [regex]::Matches($txt, '"path"\s+"([^"]+)"')) {
            $p = $m.Groups[1].Value -replace '\\\\', '\'
            $cand = Join-Path $p "steamapps\common\MonsterHunterWildsBetatest"
            if (Test-Path $cand) { return $cand }
        }
    }
    return $null
}

function Test-Admin {
    $id = [Security.Principal.WindowsIdentity]::GetCurrent()
    $pr = New-Object Security.Principal.WindowsPrincipal($id)
    return $pr.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

function Test-StubRunning {
    $c = Get-NetTCPConnection -LocalPort 443 -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
    return [bool]$c
}

function Get-StubPid {
    $c = Get-NetTCPConnection -LocalPort 443 -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($c) { return $c.OwningProcess }
    return $null
}

function Test-HostsConfigured {
    $h = Join-Path $env:SystemRoot "System32\drivers\etc\hosts"
    if (-not (Test-Path $h)) { return $false }
    $t = [System.IO.File]::ReadAllText($h)
    return ($t -match [regex]::Escape("# === MHWilds offline stub begin ==="))
}

function Test-CaInstalled {
    $c = Get-ChildItem Cert:\CurrentUser\Root -ErrorAction SilentlyContinue |
         Where-Object { $_.Subject -like "*MHWilds Beta Offline*" }
    return [bool]$c
}

function Test-GameRunning {
    return [bool](Get-Process MonsterHunterWilds -ErrorAction SilentlyContinue)
}

function Write-Head([string]$text) {
    Write-Host ""
    Write-Host ("=== " + $text + " ===") -ForegroundColor Cyan
}

function Write-Ok([string]$text)   { Write-Host ("  [OK]   " + $text) -ForegroundColor Green }
function Write-Warn2([string]$text){ Write-Host ("  [注意] " + $text) -ForegroundColor Yellow }
function Write-Err2([string]$text) { Write-Host ("  [失败] " + $text) -ForegroundColor Red }
function Write-Info([string]$text) { Write-Host ("  " + $text) }
