# 추가 몬스터에 필요한 고침 여덟 가지를 담은 REFramework 플러그인 빌드. 고침마다 소스와 설명은 parts 폴더에 있다 (개발용. 배포 ZIP 에는 빌드된 DLL 이 _b\content 에 들어 있다)
# 필요: MinGW-w64 gcc (x86_64). 같은 gcc 로 빌드하면 바이트가 늘 같다 (_b\content\monster_common.json 의 SHA-256 과 비교)
# 사용: powershell -ExecutionPolicy Bypass -File _b\texture_close_fix\build.ps1
$ErrorActionPreference = "Stop"
# 소스는 상대 경로로 준다. 절대 경로로 주면 만들어진 DLL 의 바이트가 달라진다
Set-Location -LiteralPath $PSScriptRoot
$out = "offline_lab_f62.dll"
& gcc -shared -O2 -s -Wall "-Wl,--no-insert-timestamp" -o $out offline_lab_f62.c -luser32 -static-libgcc
if ($LASTEXITCODE -ne 0) { throw "gcc failed" }
Write-Host ("built: " + $out + "  " + (Get-FileHash -LiteralPath $out).Hash.ToLower())
