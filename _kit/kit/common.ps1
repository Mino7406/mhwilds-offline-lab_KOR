# 公共函数：被 kit\*.ps1 点 source 引用
# 约定：$CORE 由各脚本自己算出来 = <根>\_b

$ErrorActionPreference = "Stop"
# 한국어 Windows(cp949)에서 중국어 로그 출력 시 Python이 죽지 않도록 UTF-8 모드 사용
$env:PYTHONUTF8 = "1"
# 파이썬이 UTF-8 로 출력하므로 받는 쪽도 UTF-8 로 읽는다 (Start.cmd 밖에서 직접 실행해도 글자가 안 깨지게)
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch { }

# 화면 문구 언어: _b\lang.txt 에 en 이면 English, 아니면 한국어 (메뉴 [0] 으로 바꿈)
# 파이썬 도구와 관리자 권한 창에도 같은 언어가 가도록 환경 변수로 넘긴다
$script:KitLang = "ko"
try {
    $kitLangFile = Join-Path (Split-Path (Split-Path $PSScriptRoot -Parent) -Parent) "_b\lang.txt"
    if (Test-Path -LiteralPath $kitLangFile) { if (([IO.File]::ReadAllText($kitLangFile)).Trim().ToLower() -eq "en") { $script:KitLang = "en" } }
} catch { }
$env:KIT_LANG = $script:KitLang
function Tr([string]$ko, [string]$en) { if ($script:KitLang -eq "en") { $en } else { $ko } }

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

# 스팀 콘솔 download_depot 으로 베타를 받으면 steamapps\common 이 아니라 여기에 풀린다
$script:DEPOT_REL = "content\app_3065170\depot_3065171"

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
        "common\MonsterHunterWildsBetatest",
        # 스팀 콘솔 download_depot 3065170 3065171 ... 로 받은 경우
        $script:DEPOT_REL,
        ("steamapps\" + $script:DEPOT_REL),
        "depot_3065171"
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

# 게임 폴더를 기억하는 파일: 직접 넣었거나 [1] 설치·[+] 추가 콘텐츠 때 찾은 폴더 (업데이트 때도 지킴, 초기화 [7] 때 지움)
function Get-GameDirFile { return (Join-Path (Get-KitPaths).Core "game_dir.txt") }

function Get-SavedGameDir {
    try {
        $f = Get-GameDirFile
        if (-not (Test-Path -LiteralPath $f)) { return $null }
        $d = ([IO.File]::ReadAllText($f)).Trim()
        if (Test-GameRoot $d) { return $d }
    } catch { }
    return $null   # 기록이 없거나, 게임을 옮겨서 그 폴더에 exe 가 없으면 다시 찾는다
}

function Save-GameDir([string]$dir) {
    try { [IO.File]::WriteAllText((Get-GameDirFile), $dir, (New-Object System.Text.UTF8Encoding($false))) } catch { }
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
        Write-Warn2 ((Tr "지정한 경로에 MonsterHunterWilds.exe 가 없습니다: " "MonsterHunterWilds.exe is not in that path: ") + $Override)
    }

    # 2) 예전에 찾은(직접 넣은) 게임 폴더: _b\game_dir.txt
    $saved = Get-SavedGameDir
    if ($saved) { return $saved }

    # 3) 已知默认位置
    $guess = "<GAME_DIR>"
    if (Test-GameRoot $guess) { return $guess }

    # 3) 从 Steam 库配置里找
    $vdfs = @(
        "C:\Program Files (x86)\Steam\steamapps\libraryfolders.vdf",
        "C:\Program Files\Steam\steamapps\libraryfolders.vdf"
    )
    # 스팀을 C: 가 아닌 곳에 설치한 경우: 레지스트리의 실제 스팀 경로
    foreach ($rk in @("HKCU:\Software\Valve\Steam", "HKLM:\SOFTWARE\WOW6432Node\Valve\Steam")) {
        try {
            $sp = (Get-ItemProperty -LiteralPath $rk -ErrorAction Stop)
            foreach ($v in @($sp.SteamPath, $sp.InstallPath)) {
                if ($v) { $vdfs += (Join-Path ($v -replace '/', '\') "steamapps\libraryfolders.vdf") }
            }
        } catch { }
    }
    foreach ($vdf in $vdfs) {
        if (-not (Test-Path $vdf)) { continue }
        $txt = Get-Content $vdf -Raw -Encoding UTF8      # 스팀은 UTF-8 로 쓴다 (한글 라이브러리 폴더)
        foreach ($m in [regex]::Matches($txt, '"path"\s+"([^"]+)"')) {
            $lib = $m.Groups[1].Value -replace '\\\\', '\'
            foreach ($rel in @("steamapps\common\MonsterHunterWildsBetatest", ("steamapps\" + $script:DEPOT_REL))) {
                # Join-Path 는 지금 없는 드라이브(뽑은 외장 디스크 등)에서 오류를 내므로 글자로 잇는다 (F65)
                $cand = $lib.TrimEnd('\') + '\' + $rel
                if (Test-GameRoot $cand) { return $cand }
            }
        }
    }

    # 4) 常见盘符快速扫（只扫一层，避免卡）
    foreach ($drive in (Get-PSDrive -PSProvider FileSystem | Where-Object { $_.Used -ne $null })) {
        foreach ($rel in @(
            "SteamLibrary\steamapps\common\MonsterHunterWildsBetatest",
            "Steam\steamapps\common\MonsterHunterWildsBetatest",
            "Program Files (x86)\Steam\steamapps\common\MonsterHunterWildsBetatest",
            ("SteamLibrary\steamapps\" + $script:DEPOT_REL),
            ("Steam\steamapps\" + $script:DEPOT_REL),
            ("Program Files (x86)\Steam\steamapps\" + $script:DEPOT_REL)
        )) {
            $cand = Join-Path ($drive.Name + ":\") $rel
            if (Test-GameRoot $cand) { return $cand }
        }
    }

    if (-not $Interactive) { return $null }

    # 5) 手动输入 / 拖入
    Write-Warn2 (Tr "게임 폴더를 자동으로 찾지 못했습니다. 직접 알려 주세요." "Could not find the game folder automatically. Please tell me where it is.")
    Write-Info  (Tr "  이런 것을 넣을 수 있습니다:" "  You can enter any of these:")
    Write-Info  (Tr "    - 게임 폴더 (MonsterHunterWilds.exe 가 있는 곳)" "    - the game folder (where MonsterHunterWilds.exe is)")
    Write-Info  (Tr "    - 스팀 라이브러리 폴더 (steamapps 가 있는 곳)" "    - a Steam library folder (where steamapps is)")
    Write-Info  (Tr "    - steamapps 폴더, common 폴더" "    - the steamapps folder or the common folder")
    Write-Info  (Tr "    - 폴더를 이 창에 끌어다 놓기" "    - or drag and drop the folder onto this window")
    Write-Info  ""

    for ($i = 0; $i -lt 5; $i++) {
        $raw = Read-Host (Tr "  게임 폴더 (그냥 엔터 = 건너뛰기)" "  Game folder (just Enter = skip)")
        if (-not $raw) { return $null }
        $r = Resolve-GameCandidate $raw
        if ($r) {
            Write-Ok ((Tr "찾았습니다: " "Found: ") + $r)
            Save-GameDir $r
            Write-Info (Tr "  다음부터는 이 폴더를 기억해서 다시 묻지 않습니다." "  This folder is remembered, so you will not be asked again.")
            return $r
        }
        Write-Err2 (Tr "이 경로에서 MonsterHunterWilds.exe 를 찾을 수 없습니다. 다시 넣어 주세요." "Could not find MonsterHunterWilds.exe in that path. Please try again.")
    }
    Write-Err2 (Tr "여러 번 실패해서 건너뜁니다." "Skipping after several failed attempts.")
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
# 파이썬 찾기. PATH 에 없어도(설치 때 'Add python.exe to PATH' 를 안 눌러도) 찾는다.
# Windows 에 기본으로 있는 Microsoft Store 안내용 가짜 python.exe 는 실행해 보면 걸러진다.
$script:KitPythonExe = $null
function Test-PythonCandidate {
    param([string]$Exe)
    if (-not $Exe -or -not (Test-Path -LiteralPath $Exe)) { return $null }
    $prev = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        $out = (& $Exe -c "import sys;print('__PY__'+str(sys.version_info[0]*100+sys.version_info[1])+'|'+sys.executable)" 2>$null | Out-String)
    } catch { $out = "" } finally { $ErrorActionPreference = $prev }
    if ($out -match "__PY__(\d+)\|(.+)") {
        if ([int]$Matches[1] -ge 309) { return $Matches[2].Trim() }
    }
    return $null
}
function Get-PythonExe {
    if ($script:KitPythonExe) { return $script:KitPythonExe }
    $root = (Get-KitPaths).Root
    $cand = Join-Path $root "_runtime\python\python.exe"
    if (Test-Path -LiteralPath $cand) { $script:KitPythonExe = $cand; return $cand }
    $list = New-Object System.Collections.Generic.List[string]
    # 1) PATH 의 python (Store 안내용 가짜는 뒤로 미룬다)
    $onPath = @(Get-Command python -All -CommandType Application -ErrorAction SilentlyContinue | ForEach-Object { $_.Source })
    $onPath | Where-Object { $_ -notlike "*\WindowsApps\*" } | ForEach-Object { $list.Add($_) }
    # 2) py 실행기 (python.org 설치 시 기본으로 깔림, PATH 체크와 무관)
    $pyl = Get-Command py -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($pyl) {
        $prev = $ErrorActionPreference; $ErrorActionPreference = "Continue"
        try { $e = (& $pyl.Source -3 -c "import sys;print(sys.executable)" 2>$null | Select-Object -First 1) } catch { $e = $null } finally { $ErrorActionPreference = $prev }
        if ($e) { $list.Add(([string]$e).Trim()) }
    }
    # 3) 기본 설치 폴더 (새 버전 먼저)
    foreach ($base in @((Join-Path $env:LOCALAPPDATA "Programs\Python"), $env:ProgramFiles, ${env:ProgramFiles(x86)})) {
        if (-not $base -or -not (Test-Path -LiteralPath $base)) { continue }
        Get-ChildItem -LiteralPath $base -Directory -Filter "Python3*" -ErrorAction SilentlyContinue |
            Sort-Object { [int](($_.Name -replace '\D', '') + '0') } -Descending |
            ForEach-Object { $list.Add((Join-Path $_.FullName "python.exe")) }
    }
    # 4) 마지막으로 WindowsApps (Store 에서 설치한 진짜 파이썬일 수도 있음)
    $onPath | Where-Object { $_ -like "*\WindowsApps\*" } | ForEach-Object { $list.Add($_) }
    foreach ($c in $list) {
        $ok = Test-PythonCandidate $c
        if ($ok) { $script:KitPythonExe = $ok; return $ok }
    }
    return $null
}

# ---- 파일 받기 (업데이트 ZIP, 키트 전용 파이썬) ----
# 연결이 멈춘 채로 끝없이 기다리지 않는다: 이 시간(초) 동안 아무것도 오지 않으면 그만두고,
# 윈도우에 들어 있는 curl.exe 로 한 번 더 받는다. 그래도 안 되면 오류를 던진다.
# 받은 파일이 맞는지(SHA-256)는 부르는 쪽이 확인한다.
$KIT_DOWNLOAD_STALL = 30

function Save-Download([string]$Uri, [string]$OutFile) {
    try { Save-DownloadNet $Uri $OutFile; return }
    catch { $why = $_.Exception.GetBaseException().Message }
    $curl = Join-Path $env:SystemRoot "System32\curl.exe"
    if (-not (Test-Path -LiteralPath $curl)) { throw $why }
    Write-Warn2 ((Tr "받지 못해 다른 방법으로 다시 받습니다: " "Download failed, trying another way: ") + $why)
    # curl.exe 는 한글이 든 경로에 못 쓸 수 있어, 그 폴더로 들어가 파일 이름만 넘긴다
    $prev = $ErrorActionPreference; $ErrorActionPreference = "Continue"
    Push-Location -LiteralPath (Split-Path -Parent $OutFile)
    try {
        & $curl "-L" "--fail" "-#" "--retry" "1" "--connect-timeout" $KIT_DOWNLOAD_STALL "--speed-limit" "1000" "--speed-time" $KIT_DOWNLOAD_STALL "-o" (Split-Path -Leaf $OutFile) $Uri
        $rc = $LASTEXITCODE
    } finally { Pop-Location; $ErrorActionPreference = $prev }
    if ($rc -ne 0) { throw ($why + " / curl " + $rc) }
}

function Save-DownloadNet([string]$Uri, [string]$OutFile) {
    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
    $ms = $KIT_DOWNLOAD_STALL * 1000
    $req = [Net.WebRequest]::Create($Uri)
    $req.UserAgent = "mhwilds-offline-lab"
    $req.Timeout = $ms
    $resp = $null; $out = $null
    try {
        $resp = $req.GetResponse()
        $in = $resp.GetResponseStream()
        $out = [IO.File]::Create($OutFile)
        $total = $resp.ContentLength; $got = 0; $shown = -1
        $buf = New-Object byte[] 65536
        while ($true) {
            $task = $in.ReadAsync($buf, 0, $buf.Length)
            if (-not $task.Wait($ms)) { throw ((Tr "받다가 연결이 멈췄습니다" "The connection stopped during the download") + " ($KIT_DOWNLOAD_STALL s)") }
            if ($task.Result -le 0) { break }
            $out.Write($buf, 0, $task.Result)
            $got += $task.Result
            if ($total -gt 0) {
                $pct = [int][Math]::Floor(100 * $got / $total)
                if ($pct -ne $shown) { Write-Host ("`r    " + $pct + "%  ") -NoNewline; $shown = $pct }
            }
        }
        if ($total -gt 0 -and $got -ne $total) { throw (Tr "파일이 덜 받아졌습니다" "The download is incomplete") }
    } finally {
        if ($shown -ge 0) { Write-Host "" }
        $req.Abort()          # 멈춘 연결은 닫기만 하면 남은 내용을 기다리므로 끊는다
        if ($out) { $out.Dispose() }
        if ($resp) { $resp.Dispose() }
    }
}

# ---- 키트 전용 파이썬 (PC에 파이썬이 없을 때 1번 설치가 받음) ----
# python.org 공식 embeddable 패키지를 이 폴더의 _runtime\python 에만 풀어 쓴다.
# 윈도우에 설치하지 않으므로 PATH·다른 프로그램에 영향이 없다. 받은 파일은 SHA256 으로 확인한다.
$KIT_PY_VERSION = "3.13.17"
$KIT_PY_URL     = "https://www.python.org/ftp/python/3.13.17/python-3.13.17-embed-amd64.zip"
$KIT_PY_SHA256  = "9e35319bffedab8b36ad44d8f377cb4f1733bcec257a0b6d04d94f01486ddb38"
$KIT_PIP_URL    = "https://files.pythonhosted.org/packages/81/58/267b69da183283de67d6f1567dca30b7725f556a5a96451a096e426097e4/pip-26.3.1-py3-none-any.whl"
$KIT_PIP_SHA256 = "5a08f47025d7d2502ca1434017098ba9ad26ab253cbfde8065aa4accc0d22afb"

function Install-KitPython {
    $root = (Get-KitPaths).Root
    $dest = Join-Path $root "_runtime\python"
    if (-not [Environment]::Is64BitOperatingSystem) { Write-Err2 (Tr "64비트 윈도우가 아니라 키트 전용 파이썬을 받을 수 없습니다" "Windows is not 64-bit, so the kit's own Python cannot be downloaded"); return $false }
    $tmp = Join-Path ([IO.Path]::GetTempPath()) ("mhw_py_" + [guid]::NewGuid().ToString("N"))
    $stage = $dest + ".new"
    try {
        New-Item -ItemType Directory -Force $tmp | Out-Null
        $pyZip = Join-Path $tmp "python.zip"; $pipZip = Join-Path $tmp "pip.zip"
        Write-Info ((Tr "  파이썬 " "  Downloading Python ") + $KIT_PY_VERSION + (Tr " 받는 중 (python.org, 약 11MB) ..." " (python.org, about 11MB) ..."))
        Save-Download $KIT_PY_URL $pyZip
        Write-Info (Tr "  pip 받는 중 (pypi.org, 약 2MB) ..." "  Downloading pip (pypi.org, about 2MB) ...")
        Save-Download $KIT_PIP_URL $pipZip
        if ((Get-FileHash -Algorithm SHA256 -LiteralPath $pyZip).Hash -ne $KIT_PY_SHA256.ToUpper() -or
            (Get-FileHash -Algorithm SHA256 -LiteralPath $pipZip).Hash -ne $KIT_PIP_SHA256.ToUpper()) {
            Write-Err2 (Tr "받은 파일이 공식 파일과 다릅니다 (중간에 바뀌었거나 덜 받아짐). 설치하지 않았습니다" "The downloaded file does not match the official file (changed in transit or incomplete). Not installed")
            return $false
        }
        Add-Type -AssemblyName System.IO.Compression.FileSystem
        if (Test-Path -LiteralPath $stage) { Remove-Item -LiteralPath $stage -Recurse -Force }
        [IO.Compression.ZipFile]::ExtractToDirectory($pyZip, $stage)
        # ._pth 가 있으면 스크립트 폴더를 import 경로에서 빼므로 지운다 (보통 파이썬처럼 동작)
        Get-ChildItem -LiteralPath $stage -Filter "*._pth" | Remove-Item -Force
        $site = Join-Path $stage "Lib\site-packages"
        New-Item -ItemType Directory -Force $site | Out-Null
        [IO.Compression.ZipFile]::ExtractToDirectory($pipZip, $site)   # 휠은 풀면 그대로 설치된 상태
        if (Test-Path -LiteralPath $dest) { Remove-Item -LiteralPath $dest -Recurse -Force }
        New-Item -ItemType Directory -Force (Split-Path -Parent $dest) | Out-Null
        Move-Item -LiteralPath $stage -Destination $dest
        $script:KitPythonExe = $null
        return [bool](Test-PythonCandidate (Join-Path $dest "python.exe"))
    } catch {
        Write-Err2 ((Tr "파이썬을 받지 못했습니다: " "Could not download Python: ") + $_.Exception.Message)
        return $false
    } finally {
        Remove-Item -LiteralPath $tmp -Recurse -Force -ErrorAction SilentlyContinue
        if (Test-Path -LiteralPath $stage) { Remove-Item -LiteralPath $stage -Recurse -Force -ErrorAction SilentlyContinue }
    }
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

# ---- hosts: 게임을 켜 둔 동안만 적용 ----
# 베타와 본편이 같은 캡콤 도메인을 써서, hosts 를 계속 켜 두면 본편이 R1152 가 난다.
# _b\tools\hosts_session.ps1 (관리자, 창 없음)이 hosts 를 쓰고, 게임이 꺼지면 스스로 되돌린다.
function Get-HostsSessionFiles {
    $logs = (Get-KitPaths).Logs
    return @{ Pid = (Join-Path $logs "hosts_session.pid"); Stop = (Join-Path $logs "hosts_session.stop"); Log = (Join-Path $logs "hosts_session.log") }
}

# 실행 중인 hosts_session 의 PID (없으면 $null)
function Get-HostsSessionPid {
    $f = Get-HostsSessionFiles
    if (-not (Test-Path -LiteralPath $f.Pid)) { return $null }
    $n = 0
    if (-not [int]::TryParse(([System.IO.File]::ReadAllText($f.Pid)).Trim(), [ref]$n)) { return $null }
    $p = Get-Process -Id $n -ErrorAction SilentlyContinue
    if ($p -and $p.ProcessName -eq "powershell") { return $n }
    return $null
}

# hosts 를 적용하고 게임이 꺼질 때 되돌리는 도우미를 켠다 (관리자 권한 창이 한 번 뜸).
# hosts 가 제대로 적용되면 $true.
function Start-HostsSession([string]$Game = "") {
    $f = Get-HostsSessionFiles
    $old = Get-HostsSessionPid
    if ($old -and (Test-HostsConfigured) -and (Test-HostsValid)) {
        Write-Ok ((Tr "hosts 적용 중 (도우미 PID " "hosts active (helper PID ") + $old + ")")
        return $true
    }
    if ($old) { [void](Stop-HostsSession -Quiet) }
    New-Item -ItemType Directory -Force -Path (Split-Path $f.Pid -Parent) | Out-Null
    Remove-Item -LiteralPath $f.Stop -Force -ErrorAction SilentlyContinue

    $hs = Join-Path (Get-KitPaths).Tools "hosts_session.ps1"
    if (-not (Test-Path $hs)) { Write-Err2 ((Tr "파일이 없습니다: " "File not found: ") + $hs); return $false }
    Write-Info (Tr "hosts 적용: 관리자 권한 창이 뜨면 '예'를 누르세요 (게임을 끄면 자동으로 되돌립니다)" "Applying hosts: click 'Yes' when the administrator prompt appears (it is undone automatically when you close the game)")
    try {
        Start-Process powershell -Verb RunAs -WindowStyle Hidden -ErrorAction Stop `
            -ArgumentList '-NoProfile','-ExecutionPolicy','Bypass','-WindowStyle','Hidden','-File',"`"$hs`"",'-BetaExe',"`"$(if ($Game) { [IO.Path]::Combine($Game, 'MonsterHunterWilds.exe') })`"" | Out-Null
    } catch {
        Write-Err2 ((Tr "관리자 권한 창이 거부됐습니다. hosts 없이는 게임이 접속하지 못합니다 (R1152): " "The administrator prompt was declined. Without hosts the game cannot connect (R1152): ") + $_.Exception.Message)
        return $false
    }
    for ($i = 0; $i -lt 30; $i++) {
        Start-Sleep -Milliseconds 500
        if ((Test-HostsConfigured) -and (Test-HostsValid)) {
            Write-Ok (Tr "hosts 적용됨 (게임을 끄면 자동으로 되돌립니다)" "hosts applied (undone automatically when you close the game)")
            return $true
        }
    }
    Write-Err2 (Tr "hosts 가 적용되지 않았습니다. 백신(V3·알약 등)의 hosts 보호 기능을 끄고 다시 하세요" "hosts was not applied. Turn off your antivirus' hosts protection and try again")
    Write-Info ((Tr "  기록: " "  Log: ") + $f.Log)
    return $false
}

# hosts 를 지금 되돌린다. 도우미가 있으면 신호만 보내고(권한 창 없음), 없는데 hosts 가 남아 있으면
# uninstall_hosts.ps1 을 관리자 권한으로 실행한다. hosts 가 지워졌으면 $true.
function Stop-HostsSession([switch]$Quiet) {
    $f = Get-HostsSessionFiles
    $sp = Get-HostsSessionPid
    if ($sp) {
        [System.IO.File]::WriteAllText($f.Stop, "stop")
        for ($i = 0; $i -lt 30; $i++) {
            Start-Sleep -Milliseconds 500
            if (-not (Get-HostsSessionPid)) { break }
        }
    }
    if (-not (Test-HostsConfigured)) {
        if (-not $Quiet) { Write-Ok (Tr "hosts 되돌림 (본편이 진짜 서버에 접속 가능)" "hosts restored (the main game can reach the real servers)") }
        return $true
    }
    $hs = Join-Path (Get-KitPaths).Tools "uninstall_hosts.ps1"
    if (-not $Quiet) { Write-Info (Tr "hosts 를 지웁니다: 관리자 권한 창이 뜨면 '예'를 누르세요" "Removing hosts: click 'Yes' when the administrator prompt appears") }
    Remove-Item -LiteralPath (Get-HostsWriteErrorFile) -Force -ErrorAction SilentlyContinue
    try {
        Start-Process powershell -Verb RunAs -WindowStyle Hidden -Wait -ErrorAction Stop `
            -ArgumentList '-NoProfile','-ExecutionPolicy','Bypass','-File',"`"$hs`"" | Out-Null
    } catch {
        if (-not $Quiet) { Write-Err2 ((Tr "관리자 권한 창이 거부됐습니다: " "The administrator prompt was declined: ") + $_.Exception.Message) }
        return $false
    }
    Start-Sleep -Milliseconds 500
    if (Test-HostsConfigured) {
        if (-not $Quiet) { Write-HostsStuckHelp }
        return $false
    }
    if (-not $Quiet) { Write-Ok (Tr "hosts 되돌림 (본편이 진짜 서버에 접속 가능)" "hosts restored (the main game can reach the real servers)") }
    return $true
}

# uninstall_hosts.ps1 / install_hosts.ps1 이 hosts 쓰기에 실패한 이유를 남기는 파일 (_b\tools\hosts_file.ps1)
function Get-HostsWriteErrorFile { return (Join-Path (Get-KitPaths).Logs "hosts_write_error.txt") }

# hosts 가 안 지워질 때의 안내. [7] 도 같은 스크립트로 지우므로 다시 해도 같은 이유로 막힌다.
# 그래서 이유(숨김 창이라 안 보이던 것)와 직접 지우는 법을 보여 준다.
function Write-HostsStuckHelp {
    $h = Join-Path $env:SystemRoot "System32\drivers\etc\hosts"
    $ef = Get-HostsWriteErrorFile
    Write-Err2 (Tr "hosts 를 지우지 못했습니다 (이대로 두면 본편이 R1152 가 납니다)" "Could not remove the hosts entries (the main game gets R1152 while they stay)")
    if (Test-Path -LiteralPath $ef) {
        Write-Info ((Tr "  이유: " "  Reason: ") + ([System.IO.File]::ReadAllText($ef)).Trim())
    }
    Write-Info (Tr "  1) 백신(V3·알약 등)의 hosts 보호 기능을 잠깐 끄고 [3] 을 다시 하세요" "  1) Turn off your antivirus' hosts protection for a moment and run [3] again")
    Write-Info (Tr "  2) 그래도 남으면 메모장을 '관리자 권한으로 실행'해서 아래 파일을 열고" "  2) If it is still there, run Notepad 'as administrator', open the file below,")
    Write-Info ("     " + $h)
    Write-Info (Tr "     '# === MHWilds offline stub begin ===' 줄부터 '... end ===' 줄까지 지운 뒤 저장하세요" "     delete the lines from '# === MHWilds offline stub begin ===' to '... end ===' and save")
}

# ---- 실행 방식 ----
# direct : exe 3곳 수정 + steam_appid.txt=2246340, exe 를 직접 실행 (기본값)
#          스팀이 베타 실행 권한을 회수한 계정용
# steam  : exe 원본 그대로, 스팀(steam://rungameid/3065170)으로 실행
#          스팀 플레이 버튼으로 베타가 아직 켜지는 계정용. 이런 계정은 direct 로 하면
#          로그인 단계(system.json 다음)에서 튕길 수 있다.
# shortcut: direct 와 같은 수정된 exe 를, 스팀에 추가한 「비 Steam 게임」 바로가기로 켠다.
#          스팀이 게임에 붙어서 Steam Input(PS·스위치·일반 패드 변환)이 동작한다. 1번에서 패드가 안 될 때용.
# 선택은 _b\launch_mode.txt 에 저장한다 (없으면 direct).
$BETA_APPID = "3065170"

function Get-LaunchPref {
    $f = Join-Path (Get-KitPaths).Core "launch_mode.txt"
    if (Test-Path -LiteralPath $f) {
        $v = ([System.IO.File]::ReadAllText($f)).Trim().ToLower()
        if ($v -eq "steam") { return "steam" }
        if ($v -eq "shortcut") { return "shortcut" }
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

# 스팀에 비 Steam 게임으로 추가한 MonsterHunterWilds.exe 바로가기 찾기.
# 찾으면 @{ GameId; Name; Account } 아니면 $null. shortcuts.vdf 는 읽기만 한다.
function Find-GameShortcut([string]$game) {
    $py = Get-PythonExe
    $tool = Join-Path (Get-KitPaths).Tools "steam_shortcut.py"
    if (-not $py -or -not $game -or -not (Test-Path -LiteralPath $tool)) { return $null }
    $steam = $null; $acc = ""
    try { $steam = (Get-ItemProperty "HKCU:\Software\Valve\Steam" -ErrorAction Stop).SteamPath } catch { }
    if (-not $steam) { return $null }
    try { $au = (Get-ItemProperty "HKCU:\Software\Valve\Steam\ActiveProcess" -ErrorAction Stop).ActiveUser; if ($au) { $acc = [string]$au } } catch { }
    $exe = [IO.Path]::Combine($game, "MonsterHunterWilds.exe")
    $prev = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        # 스팀을 막 켠 직후에는 로그인 전이라 계정 값이 0/빈 값이다. 빈 인자는 PowerShell 5.1 이 빼 버려서
        # 파이썬이 인자 오류로 끝나므로, 계정이 있을 때만 넘긴다 (없으면 모든 계정을 찾음)
        $pyArgs = @($tool, "--steam-root", $steam, "--exe", $exe)
        if ($acc -and $acc -ne "0") { $pyArgs += @("--account", $acc) }
        $out = (& $py @pyArgs 2>$null | Out-String).Trim()
        $j = $out | ConvertFrom-Json
        if ($j.found) { return @{ GameId = [string]$j.gameid; Name = [string]$j.name; Account = [string]$j.account } }
    } catch { } finally { $ErrorActionPreference = $prev }
    return $null
}

# 키트가 스팀에 자동으로 넣는 바로가기 이름 (steam_shortcut.py 의 KIT_NAME 과 같아야 함)
$KIT_SHORTCUT_NAME = "MonsterHunterWilds (Offline Kit)"

# 스팀 바로가기 자동 추가(-Remove 면 삭제). 스팀이 켜져 있으면 정상 종료 → 파일 수정 → 다시 켬.
# 게임이 켜져 있거나 스팀이 안 꺼지면 아무것도 바꾸지 않는다. 성공하면 $true.
function Invoke-GameShortcutChange([string]$game, [switch]$Remove) {
    if (Test-GameRunning) { Write-Err2 (Tr "게임이 켜져 있어서 스팀 바로가기를 바꾸지 않습니다. 게임을 끈 뒤 다시 하세요." "The game is running, so the Steam shortcut is not changed. Close the game and try again."); return $false }
    $py = Get-PythonExe
    $tool = Join-Path (Get-KitPaths).Tools "steam_shortcut.py"
    if (-not $py) { Write-Err2 (Tr "파이썬이 없습니다. 먼저 [1] 설치를 하세요" "No Python. Run [1] Install first"); return $false }
    $reg = $null; try { $reg = Get-ItemProperty "HKCU:\Software\Valve\Steam" -ErrorAction Stop } catch { }
    if (-not $reg -or -not $reg.SteamPath -or -not (Test-Path -LiteralPath $reg.SteamPath)) { Write-Err2 (Tr "스팀 설치 폴더를 찾지 못했습니다" "Could not find the Steam install folder"); return $false }
    $steamRoot = [string]$reg.SteamPath
    $steamExe = if ($reg.SteamExe) { [string]$reg.SteamExe } else { Join-Path $steamRoot "steam.exe" }
    # 스팀을 끄면 로그인 계정 정보가 사라지므로 먼저 읽어 둔다
    $acc = ""
    try { $au = (Get-ItemProperty "HKCU:\Software\Valve\Steam\ActiveProcess" -ErrorAction Stop).ActiveUser; if ($au -and [int64]$au -gt 0) { $acc = [string]$au } } catch { }
    if (-not $acc) {
        $dirs = @(Get-ChildItem -LiteralPath (Join-Path $steamRoot "userdata") -Directory -ErrorAction SilentlyContinue | Where-Object { $_.Name -match '^\d+$' -and $_.Name -ne "0" })
        if ($dirs.Count -eq 1) { $acc = $dirs[0].Name }
    }
    if (-not $acc) { Write-Err2 (Tr "어느 스팀 계정인지 알 수 없습니다. 스팀을 켜고 로그인한 뒤 다시 하세요." "Cannot tell which Steam account to use. Start Steam, log in, then try again."); return $false }

    $wasRunning = [bool](Get-Process -Name steam -ErrorAction SilentlyContinue)
    if ($wasRunning) {
        Write-Info (Tr "스팀을 잠깐 끕니다 (스팀이 켜져 있으면 바로가기 파일을 덮어쓰기 때문) ..." "Closing Steam for a moment (Steam would overwrite the shortcut file while running) ...")
        try { Start-Process -FilePath $steamExe -ArgumentList "-shutdown" -ErrorAction Stop } catch { }
        $t0 = Get-Date
        while ((Get-Process -Name steam -ErrorAction SilentlyContinue) -and ((Get-Date) - $t0).TotalSeconds -lt 60) { Start-Sleep -Milliseconds 500 }
        if (Get-Process -Name steam -ErrorAction SilentlyContinue) {
            Write-Err2 (Tr "스팀이 꺼지지 않아서 그만둡니다 (아무것도 바꾸지 않음). 스팀을 직접 종료한 뒤 다시 하세요." "Steam did not close, stopping (nothing changed). Exit Steam yourself and try again.")
            return $false
        }
        Start-Sleep -Seconds 2
    }
    $exe = [IO.Path]::Combine($game, "MonsterHunterWilds.exe")
    $mode = if ($Remove) { "--remove" } else { "--add" }
    $prev = $ErrorActionPreference; $ErrorActionPreference = "Continue"
    $out = (& $py $tool --steam-root $steamRoot --exe $exe --account $acc $mode 2>$null | Out-String).Trim()
    $ErrorActionPreference = $prev
    $r = $null; try { $r = $out | ConvertFrom-Json } catch { }
    $ok = ($r -and $r.ok)
    if ($ok -and $r.changed) {
        if ($Remove) { Write-Ok (Tr "스팀에서 키트 바로가기를 지웠습니다" "Removed the kit shortcut from Steam") }
        else { Write-Ok ((Tr "스팀에 바로가기를 추가했습니다: " "Added a shortcut to Steam: ") + $KIT_SHORTCUT_NAME) }
    } elseif ($ok) {
        Write-Info (Tr "바꿀 것이 없습니다 (이미 그 상태)" "Nothing to change (already done)")
    } else {
        $why = if (-not $r) { $out } else { switch ([string]$r.error) {
            "game"    { Tr "게임이 켜져 있음" "the game is running" }
            "steam"   { Tr "스팀이 아직 켜져 있음" "Steam is still running" }
            "account" { Tr "스팀 계정 폴더를 찾지 못함" "Steam account folder not found" }
            "verify"  { Tr "쓴 결과 확인 실패 (원래대로 둠)" "could not verify the result (left as it was)" }
            default   { [string]$r.error } } }
        Write-Err2 ((Tr "스팀 바로가기를 바꾸지 못했습니다 (아무것도 바꾸지 않음): " "Could not change the Steam shortcut (nothing changed): ") + $why)
    }
    if ($wasRunning) {
        Write-Info (Tr "스팀을 다시 켭니다" "Starting Steam again")
        try { Start-Process -FilePath $steamExe -ErrorAction Stop } catch { Write-Warn2 (Tr "스팀을 직접 켜 주세요" "Please start Steam yourself") }
    }
    return [bool]$ok
}

function Write-ShortcutHowTo([string]$game) {
    Write-Info (Tr "  스팀에 게임을 「비 Steam 게임」으로 한 번만 추가해 주세요:" "  Add the game to Steam once as a 'Non-Steam Game':")
    Write-Info (Tr "    1) 스팀 왼쪽 아래 「+ 게임 추가」 → 「비 Steam 게임 추가...」" "    1) Steam, bottom left: '+ Add a Game' -> 'Add a Non-Steam Game...'")
    Write-Info (Tr "    2) 「찾아보기」 → 아래 파일 선택 → 「선택한 프로그램 추가」" "    2) 'Browse' -> pick the file below -> 'Add Selected Programs'")
    Write-Info ("       " + [IO.Path]::Combine($game, "MonsterHunterWilds.exe"))
    Write-Info (Tr "    3) 추가한 뒤 스팀을 완전히 껐다 켜면 확실합니다 (스팀이 바로가기를 파일에 저장)" "    3) After adding it, fully quit and restart Steam to be sure (Steam then saves the shortcut)")
    Write-Info (Tr "  패드 설정은 라이브러리에서 그 바로가기 → 톱니 → 컨트롤러 설정에서 바꿀 수 있습니다." "  Gamepad settings: Library -> that shortcut -> gear icon -> Controller settings.")
}

# ---- 패드 고정 (대리 winmm.dll) ----
# 게임은 패드를 Steam Input 으로만 받는데, 스팀은 버튼 정의(액션 매니페스트)를 본편 설치 폴더에서만 찾는다.
# 본편이 없는 PC 는 패드가 아예 안 먹으므로, 게임 폴더에 둔 대리 winmm.dll 이 스팀 API 로
# 게임 폴더(베타)의 actionManifest 를 직접 지정한다. steam_api64.dll 을 바꾸면 게임이 튕겨서 winmm 을 쓴다.
# 소스: _b\steam_input_fix
function Get-SteamInputFixPayload { Join-Path (Get-KitPaths).Core "steam_input_fix\winmm.dll" }

# 키트가 만든 winmm.dll 인지 (안에 로그 파일 이름이 들어 있음)
function Test-KitWinmm([string]$path) {
    try { return ([System.Text.Encoding]::ASCII.GetString([System.IO.File]::ReadAllBytes($path))).Contains("steam_input_fix.log") } catch { return $false }
}

# 결과: installed / outdated / none / other (다른 모드의 winmm.dll)
function Get-SteamInputFixState([string]$game) {
    $dll = Join-Path $game "winmm.dll"
    if (-not (Test-Path -LiteralPath $dll)) { return "none" }
    if (-not (Test-KitWinmm $dll)) { return "other" }
    $payload = Get-SteamInputFixPayload
    if ((Test-Path -LiteralPath $payload) -and ((Get-FileHash -LiteralPath $dll).Hash -eq (Get-FileHash -LiteralPath $payload).Hash)) { return "installed" }
    return "outdated"
}

# 대리 DLL 을 깔거나 최신으로 바꾼다. 게임이 켜져 있으면 건드리지 않는다. 성공(또는 이미 됨)이면 $true.
function Install-SteamInputFix([string]$game, [switch]$Quiet) {
    if (-not $game) { return $false }
    $payload = Get-SteamInputFixPayload
    if (-not (Test-Path -LiteralPath $payload)) { if (-not $Quiet) { Write-Warn2 ((Tr "파일이 없습니다: " "File not found: ") + $payload) }; return $false }
    $state = Get-SteamInputFixState $game
    if ($state -eq "installed") { if (-not $Quiet) { Write-Ok (Tr "패드 고정: 이미 적용됨" "Gamepad fix: already applied") }; return $true }
    if ($state -eq "other") {
        if (-not $Quiet) { Write-Warn2 (Tr "게임 폴더에 다른 모드의 winmm.dll 이 있어서 패드 고정을 건너뜁니다" "Another mod's winmm.dll is in the game folder, skipping the gamepad fix") }
        return $false
    }
    if (Test-GameRunning) { if (-not $Quiet) { Write-Warn2 (Tr "게임이 켜져 있어서 패드 고정을 건너뜁니다" "The game is running, skipping the gamepad fix") }; return $false }
    try { Copy-Item -LiteralPath $payload -Destination (Join-Path $game "winmm.dll") -Force -ErrorAction Stop } catch {
        if (-not $Quiet) { Write-Err2 ((Tr "패드 고정 실패: " "Gamepad fix failed: ") + $_.Exception.Message) }
        return $false
    }
    if (-not $Quiet) { Write-Ok (Tr "패드 고정 적용 (본편이 안 깔려 있어도 패드가 되게 함)" "Gamepad fix applied (pads work even without the main game installed)") }
    return $true
}

# 키트의 winmm.dll 을 지운다. 성공(또는 원래 없음)이면 $true.
function Uninstall-SteamInputFix([string]$game, [switch]$Quiet) {
    if (-not $game) { return $false }
    $state = Get-SteamInputFixState $game
    if ($state -notin @("installed", "outdated")) { return $true }
    if (Test-GameRunning) { if (-not $Quiet) { Write-Warn2 (Tr "게임이 켜져 있어서 패드 고정을 되돌리지 못했습니다" "The game is running, could not undo the gamepad fix") }; return $false }
    try {
        Remove-Item -LiteralPath (Join-Path $game "winmm.dll") -Force -ErrorAction Stop
        Remove-Item -LiteralPath (Join-Path $game "steam_input_fix.log") -Force -ErrorAction SilentlyContinue
    } catch {
        if (-not $Quiet) { Write-Err2 ((Tr "패드 고정 되돌리기 실패: " "Undoing the gamepad fix failed: ") + $_.Exception.Message) }
        return $false
    }
    if (-not $Quiet) { Write-Ok (Tr "패드 고정 되돌림 (winmm.dll 삭제)" "Gamepad fix undone (winmm.dll removed)") }
    return $true
}

# 실행 방식에 맞게 게임을 켠다.
function Start-GameByPref([string]$game) {
    $pref = Get-LaunchPref
    if ($pref -eq "steam") {
        Start-Process ("steam://rungameid/" + $BETA_APPID) | Out-Null
    } elseif ($pref -eq "shortcut" -and ($sc = Find-GameShortcut $game)) {
        Start-Process ("steam://rungameid/" + $sc.GameId) | Out-Null
    } else {
        if ($pref -eq "shortcut") {
            Write-Warn2 (Tr "스팀에서 게임 바로가기를 찾지 못해 exe 로 바로 켭니다 (패드 변환은 안 됨)." "Could not find the game shortcut in Steam, so the exe is started directly (no gamepad translation).")
            Write-ShortcutHowTo $game
        }
        $exe = Join-Path $game "MonsterHunterWilds.exe"
        Start-Process -FilePath $exe -WorkingDirectory $game | Out-Null
    }
}

# ---- 업데이트 확인 ----
# 루트의 VERSION 과 GitHub 최신 릴리즈 태그(vX.Y.Z)를 비교한다.
# 메뉴를 열 때마다 묻지 않도록 결과를 _b\logs\update_check.json 에 보관한다 (성공 1시간, 실패 30분).
$UPDATE_REPO = "Mino7406/mhwilds-offline-lab_KOR"

function Get-KitVersion {
    $f = Join-Path (Get-KitPaths).Root "VERSION"
    if (Test-Path -LiteralPath $f) { return ([System.IO.File]::ReadAllText($f)).Trim() }
    return "0.0.0"
}

function ConvertTo-KitVersion([string]$s) {
    $s = ($s -replace '^[vV]', '').Trim()
    $v = $null
    if ([version]::TryParse($s, [ref]$v)) { return $v }
    return $null
}

# 새 버전이 있으면 @{ Version; Url; Notes; Asset } 아니면 $null. 인터넷이 안 되면 조용히 $null.
function Get-UpdateInfo([switch]$Force) {
    $logs = (Get-KitPaths).Logs
    $cache = Join-Path $logs "update_check.json"
    $rel = $null
    if (-not $Force -and (Test-Path -LiteralPath $cache)) {
        try {
            $c = [System.IO.File]::ReadAllText($cache, [System.Text.Encoding]::UTF8) | ConvertFrom-Json
            # 성공한 확인은 1시간, 실패(인터넷 끊김·GitHub 일시 오류)는 30분만 믿는다
            # (GitHub 는 릴리즈 직후 1~2분 동안 이전 버전을 "최신"으로 알려 주기도 한다)
            $ttl = if ($c.tag) { 1 } else { 0.5 }
            if (((Get-Date) - [datetime]$c.checked).TotalHours -lt $ttl) { $rel = $c }
        } catch { $rel = $null }
    }
    if (-not $rel) {
        try {
            [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
            # Windows PowerShell 5.1 은 응답 한글을 UTF-8 로 읽지 않으므로 바이트를 직접 UTF-8 로 푼다
            $resp = Invoke-WebRequest -Uri ("https://api.github.com/repos/" + $UPDATE_REPO + "/releases/latest") `
                 -Headers @{ "User-Agent" = "mhwilds-offline-lab"; "Accept" = "application/vnd.github+json" } -TimeoutSec 4 -UseBasicParsing
            $ms = New-Object System.IO.MemoryStream
            $resp.RawContentStream.Position = 0
            $resp.RawContentStream.CopyTo($ms)
            $r = [System.Text.Encoding]::UTF8.GetString($ms.ToArray()) | ConvertFrom-Json
            $asset = @($r.assets | Where-Object { $_.name -like "*.zip" }) | Select-Object -First 1
            $rel = [pscustomobject]@{
                checked = (Get-Date).ToString("o")
                tag     = [string]$r.tag_name
                url     = [string]$r.html_url
                notes   = [string]$r.body
                asset   = $(if ($asset) { [string]$asset.browser_download_url } else { [string]$r.zipball_url })
                # GitHub 가 계산해 둔 첨부 파일 SHA-256 ("sha256:..."). 받은 ZIP 이 이것과 같아야 덮어쓴다
                digest  = $(if ($asset -and $asset.digest) { [string]$asset.digest } else { "" })
            }
            if (-not (Test-Path -LiteralPath $logs)) { New-Item -ItemType Directory -Force -Path $logs | Out-Null }
            [System.IO.File]::WriteAllText($cache, ($rel | ConvertTo-Json), (New-Object System.Text.UTF8Encoding($false)))
        } catch {
            # 인터넷이 안 되면 메뉴를 열 때마다 기다리지 않도록 실패도 기록해 둔다
            try {
                if (-not (Test-Path -LiteralPath $logs)) { New-Item -ItemType Directory -Force -Path $logs | Out-Null }
                [System.IO.File]::WriteAllText($cache, (@{ checked = (Get-Date).ToString("o"); tag = "" } | ConvertTo-Json))
            } catch { }
            return $null
        }
    }
    $latest = ConvertTo-KitVersion $rel.tag
    $mine = ConvertTo-KitVersion (Get-KitVersion)
    if ($latest -and $mine -and $latest -gt $mine) {
        return @{ Version = ($rel.tag -replace '^[vV]', ''); Url = $rel.url; Notes = $rel.notes; Asset = $rel.asset; Digest = [string]$rel.digest }
    }
    return $null
}

# 옛 버전에 있다가 없어진 파일 지우기 (새 ZIP 을 옛 폴더에 덮어 푼 경우 등).
# 목록(_b\removed_files.txt)에 적힌 것만, 이 키트 폴더 안에서만 지운다. 폴더 이름은 상관없다.
function Invoke-KitCleanup {
    $root = (Get-KitPaths).Root
    $list = Join-Path $root "_b\removed_files.txt"
    if (-not (Test-Path -LiteralPath $list)) { return }
    foreach ($line in [System.IO.File]::ReadAllLines($list)) {
        $rel = $line.Trim()
        if (-not $rel -or $rel.StartsWith("#") -or $rel.Contains("..") -or [System.IO.Path]::IsPathRooted($rel)) { continue }
        $old = Join-Path $root $rel
        if (Test-Path -LiteralPath $old -PathType Leaf) {
            Remove-Item -LiteralPath $old -Force -ErrorAction SilentlyContinue
            if (-not (Test-Path -LiteralPath $old)) { Write-Info ((Tr "옛 버전 파일 정리: " "Cleaned up old files: ") + $rel) }
            $dir = Split-Path -Parent $old
            if ($dir -and ($dir.TrimEnd('\') -ne $root.TrimEnd('\')) -and (Test-Path -LiteralPath $dir) -and -not (Get-ChildItem -LiteralPath $dir -Force -ErrorAction SilentlyContinue)) {
                Remove-Item -LiteralPath $dir -Force -ErrorAction SilentlyContinue   # 비면 폴더도 정리
            }
        }
    }
}

function Write-Head([string]$text) {
    Write-Host ""
    Write-Host ("=== " + $text + " ===") -ForegroundColor Cyan
}

function Write-Ok([string]$text)   { Write-Host ("  [OK]   " + $text) -ForegroundColor Green }
function Write-Warn2([string]$text){ Write-Host ((Tr "  [주의] " "  [WARN] ") + $text) -ForegroundColor Yellow }
function Write-Err2([string]$text) { Write-Host ((Tr "  [실패] " "  [FAIL] ") + $text) -ForegroundColor Red }
function Write-Info([string]$text) { Write-Host ("  " + $text) }
