# 패드 고정용 대리 winmm.dll 빌드 (개발용. 배포 ZIP 에는 빌드된 winmm.dll 이 들어 있다)
# 필요: MinGW-w64 gcc (x86_64), 파이썬
# 사용: powershell -ExecutionPolicy Bypass -File _b\steam_input_fix\build.ps1
$ErrorActionPreference = "Stop"
$here = $PSScriptRoot
$src = Join-Path $env:SystemRoot "System32\winmm.dll"
$def = Join-Path $here "winmm.def"
$stubs = Join-Path $here "stubs.c"
$out = Join-Path $here "winmm.dll"
& py -I (Join-Path $here "gen_stubs.py") $src "winmm.dll" $def $stubs
if ($LASTEXITCODE -ne 0) { throw "gen_stubs.py failed" }
& gcc -shared -O2 -s -o $out (Join-Path $here "proxy.c") $def -static-libgcc
if ($LASTEXITCODE -ne 0) { throw "gcc failed" }
Remove-Item -LiteralPath $def, $stubs -Force
Write-Host ("built: " + $out)
