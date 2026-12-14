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

function Test-GameRoot([string]$dir) {
    if (-not $dir) { return $false }
    try {
        $probe = Join-Path $dir "MonsterHunterWilds.exe"
        return (Test-Path -LiteralPath $probe -ErrorAction SilentlyContinue)
    } catch {
        return $false      # 盘符不存在 / 路径非法
    }
}

function Resolve-GameCandidate([string]$pathInput) {
    # 把用户输入/拖入的路径解析成游戏根目录；失败返回 $null。
    if (-not $pathInput) { return $null }
    $p = $pathInput.Trim()
    $p = $p.Trim('"').Trim("'").Trim()
    # 去掉拖拽时附带的尾部空白与换行
    $p = $p -replace "[\r\n]+$", ""
    if (-not $p) { return $null }

    if (Test-GameRoot $p) { return $p }

    # 常见上级目录 -> 自动补全
    $suffixes = @(
        "MonsterHunterWildsBetatest",
        "steamapps\common\MonsterHunterWildsBetatest",
        "common\MonsterHunterWildsBetatest"
    )
    foreach ($s in $suffixes) {
        try { $cand = Join-Path $p $s } catch { continue }
        if (Test-GameRoot $cand) { return $cand }
    }

    # 用户可能拖了 exe 本身
    if ($p -like "*MonsterHunterWilds.exe") {
        $dir = Split-Path $p -Parent
        if (Test-GameRoot $dir) { return $dir }
    }
    return $null
}

function Get-GameDir {
    param(
        [string]$Override,
        [switch]$Interactive
    )

    # 1) 显式指定
    if ($Override) {
        $r = Resolve-GameCandidate $Override
        if ($r) { return $r }
        Write-Warn2 ("指定的路径里没有 MonsterHunterWilds.exe: " + $Override)
    }

    # 2) 已知默认位置
    $guess = "<GAME_DIR>"
    if (Test-GameRoot $guess) { return $guess }

    # 3) 从 Steam 库配置里找
    $vdfs = @(
        "C:\Program Files (x86)\Steam\steamapps\libraryfolders.vdf",
        "C:\Program Files\Steam\steamapps\libraryfolders.vdf"
    )
    foreach ($vdf in $vdfs) {
        if (-not (Test-Path $vdf)) { continue }
        $txt = Get-Content $vdf -Raw
        foreach ($m in [regex]::Matches($txt, '"path"\s+"([^"]+)"')) {
            $lib = $m.Groups[1].Value -replace '\\\\', '\'
            $cand = Join-Path $lib "steamapps\common\MonsterHunterWildsBetatest"
            if (Test-GameRoot $cand) { return $cand }
        }
    }

    # 4) 常见盘符快速扫（只扫一层，避免卡）
    foreach ($drive in (Get-PSDrive -PSProvider FileSystem | Where-Object { $_.Used -ne $null })) {
        foreach ($rel in @(
            "SteamLibrary\steamapps\common\MonsterHunterWildsBetatest",
            "Steam\steamapps\common\MonsterHunterWildsBetatest",
            "Program Files (x86)\Steam\steamapps\common\MonsterHunterWildsBetatest"
        )) {
            $cand = Join-Path ($drive.Name + ":\") $rel
            if (Test-GameRoot $cand) { return $cand }
        }
    }

    if (-not $Interactive) { return $null }

    # 5) 手动输入 / 拖入
    Write-Warn2 "自动查找失败，需要手动指定游戏目录。"
    Write-Info  "  可以接受这几种输入："
    Write-Info  "    - 游戏根目录（含 MonsterHunterWilds.exe）"
    Write-Info  "    - Steam 库根目录（含 steamapps）"
    Write-Info  "    - steamapps 目录、common 目录"
    Write-Info  "    - 直接把文件夹拖进这个窗口"
    Write-Info  ""

    for ($i = 0; $i -lt 5; $i++) {
        $raw = Read-Host "  游戏目录（直接回车跳过）"
        if (-not $raw) { return $null }
        $r = Resolve-GameCandidate $raw
        if ($r) {
            Write-Ok ("已定位: " + $r)
            return $r
        }
        Write-Err2 "这个路径下找不到 MonsterHunterWilds.exe，再试一次。"
    }
    Write-Err2 "多次未成功，已放弃。"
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
