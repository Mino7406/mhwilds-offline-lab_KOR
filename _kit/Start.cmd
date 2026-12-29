@echo off
rem ============================================================
rem  MHWilds Ascendance OBT - offline kit launcher
rem
rem  [UTF-8 BOOTSTRAP - keep this block pure ASCII]
rem  This file is UTF-8 without BOM. cmd.exe parses script bytes
rem  using the current console code page. On a Chinese Windows the
rem  default is 936 (GBK), so UTF-8 Chinese text gets mis-decoded
rem  and split into broken commands such as 'em' / '_b' / 'CA'.
rem  Fix: switch to 65001 first, then re-enter this file once with
rem  a sentinel argument so the whole file is parsed as UTF-8.
rem ============================================================
if /i "%~1"=="--utf8" goto utf8_ready
chcp 65001 >nul 2>&1
rem Path is expanded inside the child cmd, within quotes, so "&" in it is safe.
set "MHW_SELF=%~f0"
"%ComSpec%" /s /c ""%%MHW_SELF%%" --utf8"
exit /b

:utf8_ready
chcp 65001 >nul 2>&1
rem 경로에 ! ( ) & 가 있어도 깨지지 않도록 지연 확장을 쓰지 않고,
rem 경로가 들어가는 줄은 괄호 블록 밖에 둔다.
setlocal DisableDelayedExpansion
title MHWilds Ascendance - Offline Kit

cd /d "%~dp0"

rem ============================================================
rem  MHWilds Ascendance OBT - 一站式离站工具
rem  目录约定: _kit\Start.cmd 与 _b\ 同级
rem ============================================================

set "PS=powershell -NoProfile -ExecutionPolicy Bypass -File"
rem 优先使用内置 PowerShell 7（包里有 _runtime\pwsh\pwsh.exe 时）
if exist "%~dp0_runtime\pwsh\pwsh.exe" set "PS="%~dp0_runtime\pwsh\pwsh.exe" -NoProfile -ExecutionPolicy Bypass -File"
if exist "%~dp0..\_runtime\pwsh\pwsh.exe" set "PS="%~dp0..\_runtime\pwsh\pwsh.exe" -NoProfile -ExecutionPolicy Bypass -File"

rem ---- 路径自适应：支持 Start.cmd 放在根目录，也支持放在 _kit\ 里 ----
set "KITPS="
set "CORE="
if exist "%~dp0_b\stub\stub_server.py" set "CORE=%~dp0_b"
if exist "%~dp0_b\stub\stub_server.py" set "KITPS=%~dp0_kit\kit"
if defined CORE goto core_found
if exist "%~dp0..\_b\stub\stub_server.py" set "CORE=%~dp0..\_b"
if exist "%~dp0..\_b\stub\stub_server.py" set "KITPS=%~dp0kit"
if defined CORE goto core_found

cls
echo ============================================================
echo   핵심 폴더 _b 를 찾을 수 없습니다 / Core folder _b not found
echo ============================================================
echo.
echo   현재 위치 / Current: "%~dp0"
echo   찾아본 곳 / Looked in: "%~dp0_b"
echo             "%~dp0..\_b"
echo.
echo   압축이 완전히 풀렸는지, _b 폴더가 Start.cmd 와 같은 곳에 있는지 확인하세요.
echo   Make sure the ZIP is fully extracted and _b is next to Start.cmd.
echo.
pause
exit /b 1

:core_found
if exist "%KITPS%\status.ps1" goto kit_found
cls
echo ============================================================
echo   kit 스크립트 폴더를 찾을 수 없습니다 / kit script folder not found
echo ============================================================
echo.
echo   찾아본 곳 / Looked in: "%KITPS%"
echo.
pause
exit /b 1

:kit_found
for /F %%a in ('echo prompt $E ^| cmd') do set "ESC=%%a"
rem 메뉴보다 먼저: 지난번에 게임이 튕겼으면 크래시 로그를 보낼지 한 번 묻는다 (새 크래시가 없으면 아무것도 하지 않음)
%PS% "%KITPS%\crashlog.ps1" -Check

:menu
cls
call :getlang
call :banner
call :quickstatus
echo.
if "%KLANG%"=="en" goto menu_en
echo   ■ 게임
echo   [1]  설치            인증서 만들기, 인증서 신뢰, 게임 수정
echo   [2]  시작            가짜 서버 + hosts 켜고 게임 실행 (게임 끄면 hosts 자동 해제)
echo   [3]  정지            가짜 서버 끄기 + hosts 되돌리기
echo.
echo   %ESC%[91m[+]  본편 몬스터 추가  본편에서 추출 · 설치 / 복구 (와일즈 본편이 있어야 합니다)%ESC%[0m
echo.
echo   ■ 세이브
echo   [4]  베타 세이브     정식 베타 때 캐릭터를 이어서 가져오기
echo   [5]  본편 세이브     장비·아이템·돈 합치기, 덧입기·마이 세트·키 설정·옵션·숏컷 가져오기 (본편 세이브 그대로)
echo                        - 덧입기 해금: 본편에서 연 방어구·무기 외형, EX시엘 세트, 가진 사냥벌레의 외형
echo                        - 마이 세트: 장비·아이템 세트를 같은 번호에 덮어쓰기, 있던 세트는 백업 (복장은 [+] 먼저)
echo   [C]  임시 캠프       세 지역의 임시 캠프를 모두 설치하거나 모두 철거
echo.
echo   ■ 설정
echo   [6]  실행 방식       지금: %ST_MODE%
echo   [7]  초기화          이 도구가 바꾼 것을 모두 되돌리기 (다음 베타·본편 DLC 전에 해 주세요)
echo   [8]  업데이트        새 버전 확인하고 받기
echo   [9]  고급            상태 자세히 / 스팀 에뮬 / 시간·기간 / 로그 폴더
echo.
echo   [0]  English Change  화면 언어를 영어로 바꾸기 / Switch to English
echo.
call :guardnote
set "SEL="
set /p "SEL=  번호 또는 +, C 입력: "
goto menu_sel

:menu_en
echo   ■ Game
echo   [1]  Install         make certificates, trust certificate, patch game
echo   [2]  Start           fake server + hosts on, launch game (hosts cleared when game closes)
echo   [3]  Stop            stop fake server + restore hosts
echo.
echo   %ESC%[91m[+]  Main-game monsters  Extract from main game / install or repair (requires Monster Hunter Wilds)%ESC%[0m
echo.
echo   ■ Save
echo   [4]  Beta save       continue with your official-beta character
echo   [5]  Main save       merge gear, items, money, layered gear, loadouts, keys, options, shortcuts (main save untouched)
echo                        - Layered gear: armor and weapon looks you unlocked, EX Ciel set, looks of kinsects you own
echo                        - Loadouts: gear and item sets overwrite the same slots, old ones backed up (mantles need [+])
echo   [C]  Temp camps      set up or remove every temporary camp in the three regions
echo.
echo   ■ Settings
echo   [6]  Launch mode     now: %ST_MODE%
echo   [7]  Reset           undo everything this tool changed (do this before the next beta or the main game's DLC)
echo   [8]  Update          check for and download a new version
echo   [9]  Advanced        detailed status / Steam emu / time and period / log folder
echo.
echo   [0]  한국어 변경     Switch to Korean / 화면 언어를 한국어로 바꾸기
echo.
call :guardnote
set "SEL="
set /p "SEL=  Choose a number, + or C: "

:menu_sel
if "%SEL%"=="0" goto do_lang
if "%SEL%"=="8" goto do_update
if not defined ST_UPD goto dispatch
rem 새 버전이 나와 있으면 어떤 메뉴든 실행하기 전에 먼저 받으라고 안내한다
for %%s in (1 2 3 4 5 6 7 9 + C) do if /i "%SEL%"=="%%s" goto update_gate
goto menu

:update_gate
cls
%PS% "%KITPS%\update.ps1" -Gate
if errorlevel 10 goto do_update_apply

:dispatch
if "%SEL%"=="+" goto do_content
if /i "%SEL%"=="C" goto do_camps
if "%SEL%"=="1" goto do_install
if "%SEL%"=="2" goto do_start
if "%SEL%"=="3" goto do_stop
if "%SEL%"=="4" goto do_betasave
if "%SEL%"=="5" goto do_mainsave
if "%SEL%"=="6" goto do_mode
if "%SEL%"=="7" goto do_uninstall
if "%SEL%"=="8" goto do_update
if "%SEL%"=="9" goto advanced
goto menu

:advanced
cls
call :banner
echo.
if "%KLANG%"=="en" goto advanced_en
echo   고급 메뉴
echo.
echo   [1]  상태 자세히     서버 / hosts / 인증서 / 게임
echo   [2]  스팀 에뮬       에뮬레이터 설치·제거 (보통 필요 없음)
echo   [3]  시간·기간       베타 기간·토큰 만료 점검
echo   [4]  로그 폴더 열기
echo   [5]  크래시 로그 보내기  튕긴 회차의 로그를 바탕화면 ZIP으로 모으고 보낼지 물어봄
echo   [0]  돌아가기
echo.
set "SEL="
set /p "SEL=  번호 선택: "
goto advanced_sel

:advanced_en
echo   Advanced menu
echo.
echo   [1]  Status          server / hosts / certificate / game
echo   [2]  Steam emu       install or remove the emulator (usually not needed)
echo   [3]  Time / period   check beta period and token expiry
echo   [4]  Open log folder
echo   [5]  Send crash logs collect the crashed run's logs into a Desktop ZIP, asks before sending
echo   [0]  Back
echo.
set "SEL="
set /p "SEL=  Choose a number: "

:advanced_sel
if "%SEL%"=="1" goto do_status
if "%SEL%"=="2" goto do_steam
if "%SEL%"=="3" goto do_time
if "%SEL%"=="4" goto do_logs
if "%SEL%"=="5" goto do_crashlog
goto menu

rem ------------------------------------------------------------
rem 본편 와일즈가 켜져서 hosts 도우미가 자동 정지했으면 (_b\logs\main_guard.flag) 한 번 알려 준다
:guardnote
if not exist "%CORE%\logs\main_guard.flag" exit /b 0
for /F %%a in ('echo prompt $E ^| cmd') do set "ESC=%%a"
if "%KLANG%"=="en" goto guardnote_en
echo   %ESC%[96m※ 몬스터 헌터 와일즈(본편) 실행을 감지했습니다.%ESC%[0m
echo   %ESC%[96m   안전장치가 작동해 가짜 서버를 끄고 hosts 를 되돌려 정지 상태로 바꿨습니다.%ESC%[0m
goto guardnote_done
:guardnote_en
echo   %ESC%[96m※ Detected that Monster Hunter Wilds (main game) was started.%ESC%[0m
echo   %ESC%[96m   The safety guard stopped the fake server and restored hosts (now in the stopped state).%ESC%[0m
:guardnote_done
echo.
del "%CORE%\logs\main_guard.flag" >nul 2>&1
exit /b 0

rem ------------------------------------------------------------
rem 화면 언어: _b\lang.txt 에 en 이 있으면 English (메뉴 [0] 으로 바꿈)
:getlang
set "KLANG=ko"
if exist "%CORE%\lang.txt" set /p KLANG=<"%CORE%\lang.txt"
if /i "%KLANG%"=="en" (set "KLANG=en") else (set "KLANG=ko")
exit /b 0

:do_lang
rem 경로에 괄호가 있을 수 있으므로 괄호 블록 안에서 경로를 쓰지 않는다
set "NEWLANG=en"
if "%KLANG%"=="en" set "NEWLANG=ko"
>"%CORE%\lang.txt" echo %NEWLANG%
goto menu

:banner
set "KITVER="
if exist "%CORE%\..\VERSION" set /p KITVER=<"%CORE%\..\VERSION"
echo ============================================================
set "KITNAME=오프라인 도구"
if "%KLANG%"=="en" set "KITNAME=Offline Kit"
if defined KITVER (echo   MHWilds Ascendance OBT  -  %KITNAME%  v%KITVER%) else (echo   MHWilds Ascendance OBT  -  %KITNAME%)
echo ============================================================
exit /b 0

:quickstatus
set "ST_STUB=꺼짐"
set "ST_HOSTS=안 됨"
set "ST_CA=안 됨"
set "ST_UPD="
set "ST_MON="
set "ST_MODE=exe 직접 실행 (기본)"
if not "%KLANG%"=="en" goto qs_run
set "ST_STUB=off"
set "ST_HOSTS=not set"
set "ST_CA=not set"
set "ST_MODE=Run exe directly (default)"
:qs_run
rem 缓存文件带本进程 PID，避免同时开两个窗口时互相占用同一个文件
set "ST_FILE=%TEMP%\_kit_st_%RANDOM%%RANDOM%.txt"
rem 확인하는 몇 초 동안 빈 화면으로 보이지 않게 한 줄 적어 두고, 끝나면 그 줄을 지운다
if "%KLANG%"=="en" (<nul set /p "=  Checking the status ...") else (<nul set /p "=  상태를 확인하는 중 ...")
%PS% "%KITPS%\status.ps1" -Quick >"%ST_FILE%" 2>nul
<nul set /p "=%ESC%[2K%ESC%[G"
if exist "%ST_FILE%" (
  for /f "usebackq tokens=1,* delims==" %%a in ("%ST_FILE%") do (
    if "%%a"=="STUB"  set "ST_STUB=%%b"
    if "%%a"=="HOSTS" set "ST_HOSTS=%%b"
    if "%%a"=="CA"    set "ST_CA=%%b"
    if "%%a"=="UPDATE" set "ST_UPD=%%b"
    if "%%a"=="MODE" set "ST_MODE=%%b"
    if "%%a"=="MONSTERS" set "ST_MON=%%b"
  )
  del "%ST_FILE%" >nul 2>&1
)
echo.
if "%KLANG%"=="en" goto qs_en
echo   상태:  서버 %ST_STUB%   ^|   hosts %ST_HOSTS%   ^|   인증서 %ST_CA%
if defined ST_MON echo   본편 몬스터:  %ST_MON%
if defined ST_UPD echo   [새 버전 %ST_UPD% 이 나왔습니다]  메뉴 [8] 로 업데이트하세요
exit /b 0
:qs_en
echo   Status:  server %ST_STUB%   ^|   hosts %ST_HOSTS%   ^|   certificate %ST_CA%
if defined ST_MON echo   Main-game monsters:  %ST_MON%
if defined ST_UPD echo   [New version %ST_UPD% is out]  Update with menu [8]
exit /b 0

rem ------------------------------------------------------------
:do_install
cls
%PS% "%KITPS%\install.ps1"
echo.
pause
goto menu

:do_start
cls
%PS% "%KITPS%\start.ps1"
if "%errorlevel%"=="77" goto menu
echo.
pause
goto menu

:do_stop
cls
%PS% "%KITPS%\stop.ps1"
rem hosts 를 못 지웠으면(종료 코드 1) 안내를 읽을 수 있게 멈춘다
if errorlevel 1 (
    echo.
    pause
) else (
    timeout /t 4 >nul
)
goto menu

:do_status
cls
%PS% "%KITPS%\status.ps1"
echo.
pause
goto menu

:do_steam
cls
%PS% "%KITPS%\steam.ps1"
echo.
pause
goto menu

:do_time
cls
%PS% "%KITPS%\time.ps1"
echo.
pause
goto menu

:do_crashlog
cls
%PS% "%KITPS%\crashlog.ps1"
echo.
pause
goto menu

:do_mode
cls
%PS% "%KITPS%\mode.ps1"
echo.
pause
goto menu

:do_betasave
cls
%PS% "%KITPS%\betasave.ps1"
echo.
pause
goto menu

:do_content
cls
%PS% "%KITPS%\content.ps1"
echo.
pause
goto menu

:do_camps
cls
%PS% "%KITPS%\camps.ps1"
rem 10 = [0] 뒤로: 멈추지 않고 메뉴로
if errorlevel 10 goto menu
echo.
pause
goto menu

:do_mainsave
cls
%PS% "%KITPS%\mainsave.ps1"
echo.
pause
goto menu

:do_update
cls
%PS% "%KITPS%\update.ps1"
if errorlevel 10 goto do_update_apply
echo.
pause
goto menu

:do_update_apply
rem 이 창이 Start.cmd 를 읽고 있는 동안 덮어쓰면 안 되므로 새 창에서 업데이트하고 이 창은 닫는다
start "MHWilds update" %PS% "%KITPS%\update.ps1" -Apply -Relaunch "%~f0"
endlocal
exit

:do_uninstall
cls
%PS% "%KITPS%\uninstall.ps1"
echo.
pause
goto menu

:do_logs
if not exist "%CORE%\logs\" goto no_logs
start "" "%CORE%\logs"
goto menu
:no_logs
if "%KLANG%"=="en" (echo   No log folder yet. Try [2] Start first.) else (echo   로그 폴더가 아직 없습니다. 먼저 [2] 시작을 해 보세요.)
timeout /t 2 >nul
goto menu

