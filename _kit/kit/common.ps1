# 公共函数：被 kit\*.ps1 点 source 引用
# 约定：$CORE 由各脚本自己算出来 = <根>\_b

$ErrorActionPreference = "Stop"
# 한국어 Windows(cp949)에서 중국어 로그 출력 시 Python이 죽지 않도록 UTF-8 모드 사용
$env:PYTHONUTF8 = "1"
# 파이썬이 UTF-8 로 출력하므로 받는 쪽도 UTF-8 로 읽는다 (Start.cmd 밖에서 직접 실행해도 글자가 안 깨지게)
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch { }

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

# 读取桩的绑定地址：_b\stub\bind.conf 里一行 "IP PORT"
# 默认 127.0.0.1 443；需要避开 127.0.0.1:443 占用时改成 127.0.0.2 443。
# hosts 里写的 IP 必须与这里一致，所以 install_hosts.ps1 也读同一个文件。
function Get-StubBind {
    $conf = Join-Path (Get-KitPaths).Stub "bind.conf"
    $hostAddr = "127.0.0.1"
    $portAddr = 443
    if (Test-Path $conf) {
        foreach ($line in (Get-Content $conf -Encoding UTF8)) {
            $t = $line.Trim()
            if (-not $t) { continue }
            if ($t.StartsWith("#")) { continue }
            $parts = $t -split '\s+'
            if ($parts.Count -ge 1) { $hostAddr = $parts[0] }
            if ($parts.Count -ge 2) {
                $n = 0
                if ([int]::TryParse($parts[1], [ref]$n) -and $n -gt 0 -and $n -lt 65536) { $portAddr = $n }
            }
            break
        }
    }
    return @{ Host = $hostAddr; Port = $portAddr }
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
        Write-Warn2 ("지정한 경로에 MonsterHunterWilds.exe 가 없습니다: " + $Override)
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
    Write-Warn2 "게임 폴더를 자동으로 찾지 못했습니다. 직접 알려 주세요."
    Write-Info  "  이런 것을 넣을 수 있습니다:"
    Write-Info  "    - 게임 폴더 (MonsterHunterWilds.exe 가 있는 곳)"
    Write-Info  "    - 스팀 라이브러리 폴더 (steamapps 가 있는 곳)"
    Write-Info  "    - steamapps 폴더, common 폴더"
    Write-Info  "    - 폴더를 이 창에 끌어다 놓기"
    Write-Info  ""

    for ($i = 0; $i -lt 5; $i++) {
        $raw = Read-Host "  게임 폴더 (그냥 엔터 = 건너뛰기)"
        if (-not $raw) { return $null }
        $r = Resolve-GameCandidate $raw
        if ($r) {
            Write-Ok ("찾았습니다: " + $r)
            return $r
        }
        Write-Err2 "이 경로에서 MonsterHunterWilds.exe 를 찾을 수 없습니다. 다시 넣어 주세요."
    }
    Write-Err2 "여러 번 실패해서 건너뜁니다."
    return $null
}

function Test-Admin {
    $id = [Security.Principal.WindowsIdentity]::GetCurrent()
    $pr = New-Object Security.Principal.WindowsPrincipal($id)
    return $pr.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

# 桩的监听地址来自 _b\stub\bind.conf（默认 127.0.0.1 443）
$script:STUB_BIND = Get-StubBind
$script:STUB_HOST = $script:STUB_BIND.Host
$script:STUB_PORT = $script:STUB_BIND.Port

function Get-StubAddress {
    return ($script:STUB_HOST + ":" + $script:STUB_PORT)
}

# 判断某个 PID 是不是我们的桩：看命令行里有没有 stub_server.py
# 只按端口判定会误伤占用 443 的其它程序（例如 steamcommunity_302、其它本地代理）
function Test-StubProcess([int]$processId) {
    if (-not $processId) { return $false }
    try {
        $p = Get-CimInstance Win32_Process -Filter ("ProcessId=" + $processId) -ErrorAction Stop
    } catch {
        return $false
    }
    if (-not $p -or -not $p.CommandLine) { return $false }
    return ($p.CommandLine -match 'stub_server\.py')
}

function Get-StubPid {
    # 1) 先按命令行精确找桩（最可靠，不依赖端口）
    $procs = Get-CimInstance Win32_Process -Filter "Name='python.exe'" -ErrorAction SilentlyContinue |
             Where-Object { $_.CommandLine -and $_.CommandLine -match 'stub_server\.py' }
    if ($procs) { return ($procs | Select-Object -First 1).ProcessId }

    # 2) 兜底：我们自己的监听地址上有连接，且确实是 python 起的桩
    $c = Get-NetTCPConnection -LocalPort $script:STUB_PORT -State Listen -ErrorAction SilentlyContinue |
         Where-Object { $_.LocalAddress -eq $script:STUB_HOST } | Select-Object -First 1
    if ($c -and (Test-StubProcess $c.OwningProcess)) { return $c.OwningProcess }
    return $null
}

function Test-StubRunning {
    return [bool](Get-StubPid)
}

# 我们的监听地址被非桩程序占用时给出明确提示
function Get-StubPortOwner {
    $c = Get-NetTCPConnection -LocalPort $script:STUB_PORT -State Listen -ErrorAction SilentlyContinue |
         Where-Object { $_.LocalAddress -eq $script:STUB_HOST } | Select-Object -First 1
    if (-not $c) { return $null }
    $name = "PID " + $c.OwningProcess
    try {
        $p = Get-Process -Id $c.OwningProcess -ErrorAction Stop
        $name = $p.ProcessName + " (PID " + $c.OwningProcess + ")"
    } catch { }
    return $name
}

# 443 上的其它占用者（当桩不在 127.0.0.1 时用于诊断提示）
function Get-Loopback443Owner {
    $c = Get-NetTCPConnection -LocalPort 443 -State Listen -ErrorAction SilentlyContinue |
         Where-Object { $_.LocalAddress -eq "127.0.0.1" } | Select-Object -First 1
    if (-not $c) { return $null }
    try {
        $p = Get-Process -Id $c.OwningProcess -ErrorAction Stop
        return ($p.ProcessName + " (PID " + $c.OwningProcess + ")")
    } catch { }
    return ("PID " + $c.OwningProcess)
}

function Test-HostsConfigured {
    $h = Join-Path $env:SystemRoot "System32\drivers\etc\hosts"
    if (-not (Test-Path $h)) { return $false }
    $t = [System.IO.File]::ReadAllText($h)
    return ($t -match [regex]::Escape("# === MHWilds offline stub begin ==="))
}

# 우리 블록 안의 주소들(예: 127.0.0.1). 블록이 없으면 빈 배열.
function Get-HostsBlockIPs {
    $h = Join-Path $env:SystemRoot "System32\drivers\etc\hosts"
    if (-not (Test-Path $h)) { return @() }
    $in = $false; $ips = @()
    foreach ($l in [System.IO.File]::ReadAllLines($h)) {
        if ($l -eq "# === MHWilds offline stub begin ===") { $in = $true; continue }
        if ($l -eq "# === MHWilds offline stub end ===") { break }
        if ($in -and $l -match '^\s*([0-9a-fA-F\.:]+)\s+\S') { $ips += $Matches[1] }
    }
    return @($ips | Select-Object -Unique)
}

# 블록이 있고, 실제로 접속 가능한 주소(0.0.0.0 아님)로만 돼 있는지.
# 예전 버전은 bind.conf의 0.0.0.0을 그대로 hosts에 써서 이름 찾기가 실패했다.
function Test-HostsValid {
    $ips = @(Get-HostsBlockIPs)
    if ($ips.Count -eq 0) { return $false }
    return (-not ($ips | Where-Object { $_ -in @("0.0.0.0", "::") }))
}

# ---- Python 解释器 ----
# 发布包自带 _runtime\python（嵌入版 Python + 依赖），优先用它；
# 没有时才退回 PATH 里的 python。
function Get-PythonExe {
    $root = (Get-KitPaths).Root
    $cand = Join-Path $root "_runtime\python\python.exe"
    if (Test-Path -LiteralPath $cand) { return $cand }
    $cmd = Get-Command python -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    return $null
}

# 安全地测试 python 导入：Windows PowerShell 5.1 下原生命令的 stderr 在
# $ErrorActionPreference="Stop" 时会变成 NativeCommandError 抛出，
# 所以这里临时切回 Continue 并把 stderr 丢掉。
function Test-PythonImport {
    param([string]$Code)
    $exe = Get-PythonExe
    if (-not $exe) { return $false }
    $prev = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        $out = & $exe -c ($Code + ";print('__PYOK__')") 2>$null
        return (($out | Out-String) -match "__PYOK__")
    } catch {
        return $false
    } finally {
        $ErrorActionPreference = $prev
    }
}

# 이 폴더의 rootCA.crt 지문. 파일이 없으면 $null.
function Get-CaFileThumbprint {
    $f = Join-Path (Get-KitPaths).Certs "ca\rootCA.crt"
    if (-not (Test-Path $f)) { return $null }
    try { return (New-Object System.Security.Cryptography.X509Certificates.X509Certificate2($f)).Thumbprint } catch { return $null }
}

# 신뢰 목록에 있는 이 도구의 루트 인증서 지문들 (예전 ZIP에서 설치한 것 포함)
function Get-InstalledCaThumbprints {
    # 用 X509Store 而不是 Cert: 盘：从 pwsh 7 派生的 PS 5.1 子进程里
    # Cert: 驱动器可能不可用，会导致永远返回 false 的误报。
    try {
        $s = New-Object System.Security.Cryptography.X509Certificates.X509Store("Root", "CurrentUser")
        $s.Open([System.Security.Cryptography.X509Certificates.OpenFlags]::ReadOnly)
        $t = @($s.Certificates | Where-Object { $_.Subject -like "*MHWilds Beta Offline*" } | ForEach-Object { $_.Thumbprint })
        $s.Close()
        return $t
    } catch {
        return @()
    }
}

# 이 폴더의 인증서가 신뢰 목록에 있는지 (이름만이 아니라 지문으로 비교).
# ZIP을 새로 받으면 인증서가 새로 만들어지므로, 예전 인증서만 설치돼 있으면 false.
function Test-CaInstalled {
    $installed = @(Get-InstalledCaThumbprints)
    $mine = Get-CaFileThumbprint
    if (-not $mine) { return ($installed.Count -gt 0) }
    return ($installed -contains $mine)
}

function Test-GameRunning {
    return [bool](Get-Process MonsterHunterWilds -ErrorAction SilentlyContinue)
}

# ---- 실행 방식 ----
# direct : exe 3곳 수정 + steam_appid.txt=2246340, exe 를 직접 실행 (기본값)
#          스팀이 베타 실행 권한을 회수한 계정용
# steam  : exe 원본 그대로, 스팀(steam://rungameid/3065170)으로 실행
#          스팀 플레이 버튼으로 베타가 아직 켜지는 계정용. 이런 계정은 direct 로 하면
#          로그인 단계(system.json 다음)에서 튕길 수 있다.
# 선택은 _b\launch_mode.txt 에 저장한다 (없으면 direct).
$BETA_APPID = "3065170"

function Get-LaunchPref {
    $f = Join-Path (Get-KitPaths).Core "launch_mode.txt"
    if (Test-Path -LiteralPath $f) {
        $v = ([System.IO.File]::ReadAllText($f)).Trim().ToLower()
        if ($v -eq "steam") { return "steam" }
    }
    return "direct"
}

function Set-LaunchPref([string]$mode) {
    $f = Join-Path (Get-KitPaths).Core "launch_mode.txt"
    [System.IO.File]::WriteAllText($f, $mode)
}

# patch_exe.py --mode 결과: patched / original / partial / unknown / missing (실패 시 $null)
function Get-GamePatchMode([string]$game) {
    $exe = Get-PythonExe
    $patch = Join-Path (Get-KitPaths).Tools "patch_exe.py"
    if (-not $exe -or -not $game -or -not (Test-Path $patch)) { return $null }
    $prev = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        $out = & $exe $patch --game $game --mode 2>$null | Out-String
        $w = $out.Trim()
        if ($w -in @("patched", "original", "partial", "unknown", "missing")) { return $w }
        return $null
    } catch {
        return $null
    } finally {
        $ErrorActionPreference = $prev
    }
}

# 실행 방식에 맞게 게임을 켠다.
function Start-GameByPref([string]$game) {
    if ((Get-LaunchPref) -eq "steam") {
        Start-Process ("steam://rungameid/" + $BETA_APPID) | Out-Null
    } else {
        $exe = Join-Path $game "MonsterHunterWilds.exe"
        Start-Process -FilePath $exe -WorkingDirectory $game | Out-Null
    }
}

function Write-Head([string]$text) {
    Write-Host ""
    Write-Host ("=== " + $text + " ===") -ForegroundColor Cyan
}

function Write-Ok([string]$text)   { Write-Host ("  [OK]   " + $text) -ForegroundColor Green }
function Write-Warn2([string]$text){ Write-Host ("  [주의] " + $text) -ForegroundColor Yellow }
function Write-Err2([string]$text) { Write-Host ("  [실패] " + $text) -ForegroundColor Red }
function Write-Info([string]$text) { Write-Host ("  " + $text) }
