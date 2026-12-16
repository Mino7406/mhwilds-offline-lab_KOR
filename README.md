# 몬헌 와일즈 어센던스 베타 — 오프라인으로 하는 법 (한국어 PC용)

[![디시인사이드 몬헌 갤러리 원글][dc-badge]][dc-post]

베타 서버가 닫혀서 게임을 못 켜는 분들을 위한 도구입니다.
**내 PC 안에 가짜 서버를 띄워서 게임이 거기에 접속하게** 해 줍니다.

![작동 원리](docs/images/00_how-it-works.png)

- ✅ **되는 것**: 혼자 플레이 (캐릭터 생성, 로비, 퀘스트, 저장)
- ❌ **안 되는 것**: 멀티플레이

> 원본은 중국 개발자의 [OranImp/mhwilds-offline-lab](https://github.com/OranImp/mhwilds-offline-lab)입니다.
> 원본을 한국어 PC에서 그대로 쓰면 두 군데서 막히는데(`cp949` 오류, 「네트워크에 접속하지 못했습니다」),
> **이 저장소에는 그 수정이 이미 들어 있습니다.** 따로 패치 파일을 받을 필요가 없습니다.

> ⚠️ 비공식 도구입니다. PC 설정(hosts 파일, 인증서)과 게임 실행 파일을 바꿉니다. **본인 판단으로 사용하세요.**
> 다 쓴 뒤에는 [그만 쓸 때](#그만-쓸-때-꼭-하세요) 항목대로 원래대로 돌려놓을 수 있습니다.

---

## 목차

0. [준비물](#0-준비물)
1. [파이썬 설치](#1-파이썬-설치)
2. [PowerShell 여는 법](#2-powershell-여는-법-계속-씁니다)
3. [이 프로그램 받기](#3-이-프로그램-받기)
4. [필요한 부품 설치](#4-필요한-부품-설치-한-번만)
5. [설치 (Start.cmd → 1)](#5-설치-startcmd--1)
6. [스팀 "게임이 출시되지 않음" 오류](#6-스팀에서-게임이-출시되지-않음이-뜨면)
7. [한국어 응답 확인](#7-한국어-응답-확인-네트워크-오류-방지)
8. [실행 (Start.cmd → 2)](#8-실행-startcmd--2)
9. [처음 켤 때 당황하지 마세요](#9-처음-켤-때-당황하지-마세요)
10. [다음부터 할 때](#10-다음부터-할-때)

[안 될 때](#안-될-때) · [그만 쓸 때](#그만-쓸-때-꼭-하세요) · [기술 문서 (개발자용)](docs/기술_문서.md)

---

## 0. 준비물

- 스팀에 **Monster Hunter Wilds: Ascendance Beta test** 가 설치되어 있어야 합니다
- 인터넷 (파이썬과 부품을 받을 때만 필요)

---

## 1. 파이썬 설치

![파이썬 설치](docs/images/01_python.png)

1. [python.org](https://www.python.org/downloads/) 접속 → 노란색 **Download Python** 버튼
2. 받은 파일 실행
3. ⭐ **첫 화면 맨 아래 「Add python.exe to PATH」에 꼭 체크** ⭐
4. **Install Now** → 끝날 때까지 기다리기

> 체크를 안 하고 설치하면 나중에 「python을 찾을 수 없다」고 나옵니다. 그럴 땐 다시 설치하면서 체크하면 됩니다.

---

## 2. PowerShell 여는 법 (계속 씁니다)

![PowerShell 여는 법](docs/images/02_powershell.png)

1. 키보드 **윈도우 키** 누르기
2. `powershell` 입력
3. **Windows PowerShell** 클릭

파란(또는 검은) 창이 뜹니다. 이 설명서의 회색 상자 안 명령어를
**복사 → 창에 마우스 오른쪽 클릭(붙여넣기) → 엔터** 하면 됩니다.

---

## 3. 이 프로그램 받기

![프로그램 받기](docs/images/03_download.png)

1. 이 페이지 위쪽의 초록색 **`<> Code`** 버튼 → **Download ZIP**
2. 받은 ZIP 파일을 **압축 풀기** (오른쪽 클릭 → 모두 압축 풀기)
3. 풀린 폴더 이름을 **`mhwilds-offline-lab`** 으로 바꿔서 **바탕화면**에 두기

이렇게 되어 있으면 맞습니다.

```
바탕화면\mhwilds-offline-lab\
   _b
   _kit
   korean      ← 한국어 수정 파일 (이 저장소에는 이미 들어 있음)
   Play.cmd
   README.md
   Start.cmd
   진단.cmd    ← 안 될 때 실행
```

> 그림은 원본 저장소 기준이라 `korean` 폴더를 따로 넣으라고 되어 있지만,
> **이 저장소에서 받았다면 이미 들어 있으니 아무것도 넣지 않아도 됩니다.**

---

## 4. 필요한 부품 설치 (한 번만)

![부품 설치](docs/images/04_packages.png)

PowerShell을 열고 아래 두 줄을 **한 줄씩** 붙여넣고 엔터:

```powershell
pip install msgpack h2 cryptography
```

→ 글자가 주르륵 나오다가 마지막에 `Successfully installed ...` 가 나오면 성공

```powershell
setx PYTHONUTF8 1
```

→ `성공: 지정한 값을 저장했습니다.` 가 나오면 성공
(한국어 PC에서 빨간 글씨 `cp949` 오류가 나며 멈추는 걸 막아 줍니다)

👉 **다 했으면 PowerShell 창을 닫으세요.** 설정은 새로 연 창부터 적용됩니다.

---

## 5. 설치 (Start.cmd → 1)

![설치](docs/images/05_install.png)

1. `바탕화면\mhwilds-offline-lab\_kit\Start.cmd` 더블클릭
2. 메뉴가 나오면 **`1`** 입력 후 엔터
3. **「보안 경고: 이 인증서를 설치하시겠습니까?」** → **예**
4. **「이 앱이 디바이스를 변경하도록 허용하시겠어요?」** → **예**
5. 끝나면 메뉴로 돌아옵니다. **창을 닫지 말고 그대로 두세요.**

> 게임이 다른 드라이브(예: `D:\SteamLibrary`)에 있으면 보통 자동으로 찾지만,
> 못 찾으면 게임 폴더를 물어봅니다. 그때는 **게임 폴더를 이 창에 끌어다 놓고 엔터**를 누르세요.
> (스팀 → 게임 우클릭 → 관리 → 로컬 파일 보기로 폴더를 열 수 있습니다)

메뉴 번호 뜻:

| 번호 | 뜻 |
|---|---|
| 1 | 설치 |
| 2 | 시작 (서버 켜고 게임 실행) |
| 3 | 정지 (서버 끄기) |
| 4 | 상태 확인 |
| 7 | 제거 (원래대로) |
| 8 | 로그 폴더 열기 |
| 9 | 실행 방식 바꾸기 (켜자마자 튕길 때, [안 될 때](#안-될-때) 참고) |
| 0 | 끝내기 |

> 위 그림은 예전 버전이라 메뉴가 중국어로 보입니다. 지금은 한국어로 나오고, 번호는 같습니다.

> **설치가 하는 일**: 이 PC 전용 인증서 등록, hosts 파일로 캡콤 서버 주소를 내 PC로 돌리기,
> 그리고 스팀 없이 켜지도록 게임 실행 파일 수정(6번 참고). 자세한 내용은 [기술 문서](docs/기술_문서.md)에 있습니다.

---

## 6. 스팀에서 "게임이 출시되지 않음"이 뜨면

![스팀 오류](docs/images/06_steam-error.png)

베타가 끝나면서 스팀이 베타 실행 권한을 회수해서, **스팀의 플레이 버튼으로 켜면** 이 창이 뜹니다.

### 따로 할 일은 없습니다

**5번 설치 때 자동으로 해결됩니다.** 게임을 켜는 방법만 바꾸면 됩니다.

| ❌ 이렇게 켜지 마세요 | ✅ 이렇게 켜세요 |
|---|---|
| 스팀 라이브러리의 **플레이** 버튼 | `Start.cmd` → **`2`** (8번) 또는 **`Play.cmd`** (10번)<br>서버를 켜 둔 상태라면 게임 폴더의 **`MonsterHunterWilds.exe`** 를 직접 실행해도 됩니다 |

> 💡 스팀 프로그램은 **로그인한 채로 켜 두세요.** 게임은 스팀이 아니라 `Start.cmd`로 켜지만, 스팀은 실행 중이어야 합니다.

> **예외: 스팀 플레이 버튼으로 베타가 아직 켜지는 계정**
> 계정에 따라 스팀이 베타 실행을 막지 않는 경우가 있습니다(켜지지만 「게임 시작」에서 서버 오류).
> 이런 계정은 게임 수정이 필요 없고, 수정한 채로 `Start.cmd`로 켜면 **창이 뜨자마자 튕길 수 있습니다.**
> `Start.cmd` → **`9`** → **`2`**(스팀으로 실행)를 고르면 게임 파일을 원본으로 되돌리고, 이후 `Start.cmd` → `2`·`Play.cmd`가 게임을 스팀으로 켭니다.

### 잘 됐는지 확인하는 법

5번 설치 창의 마지막 단계 **`[5/5]`** 에 아래 두 줄이 보이면 성공입니다.

```
게임 수정 완료: 3곳 바뀜
steam_appid.txt 만듦 = 2246340
```

- 설치를 두 번 이상 했다면 `게임 수정 완료: 0곳 바뀜` 이 나옵니다. **이미 수정돼 있다는 뜻이라 정상**입니다.
- 창을 이미 닫았다면 게임 폴더에 **`steam_appid.txt`** 파일이 있는지 보세요. 있으면 된 것입니다.
  (게임 폴더 여는 법: 스팀 → 게임 우클릭 → **관리** → **로컬 파일 보기**)

### 이런 게 나오면

| 화면에 나오는 것 | 뜻 | 할 일 |
|---|---|---|
| `게임 버전이 달라서 수정하지 않습니다` | 게임 버전이 달라서 **수정을 거부**했습니다 (파일은 안 망가짐) | 이 도구가 지원하는 베타 버전이 아닙니다. 게임을 다시 받아 보세요 |
| `게임 폴더를 못 찾아서 게임 수정을 건너뜁니다` / 게임 폴더를 묻는 질문 | 게임 폴더를 못 찾았습니다 | 게임 폴더를 창에 **끌어다 놓고 엔터** → 5번 설치를 다시 |
| 스팀 **플레이 버튼으로는 켜지는데**, 이 도구로 켜면 창이 뜨자마자 **튕김**(크래시 보고 창) | 스팀이 아직 베타 실행을 허락하는 계정입니다. 이런 계정은 게임 수정이 필요 없고 오히려 튕길 수 있습니다 | `Start.cmd` → **`9`** → **`2`**(스팀으로 실행). 그다음부터는 평소처럼 `Start.cmd` → `2` 또는 `Play.cmd` |
| 잘 되다가 갑자기 다시 「출시되지 않음」 | 스팀 **무결성 확인**이나 업데이트로 원래 파일로 돌아갔습니다 | 5번 설치(`Start.cmd` → `1`)를 한 번 더 |

### 원래대로 되돌리려면

스팀 → 게임 우클릭 → **속성** → **설치된 파일** → **「게임 파일 무결성 확인」**.
스팀이 원래 파일로 다시 받아 줍니다.

<details>
<summary><b>무엇을 바꾸나요? (자세한 설명, 개발자용)</b></summary>

OBT가 끝나면서 Steam이 appid **3065170**의 권한을 회수했습니다. 원본 `steam_api64.dll`의 `SteamAPI_Init`이 실패 → `SteamInternal_ContextInit`이 돌려주는 `SteamInput006`이 비어 있음 → 크래시(`+0xE79ECA3`). 실측으로 통한 방법(**Goldberg 불필요**):

1. `steam_appid.txt`를 **2246340**(정식판, 권한 있음)으로 써서 원본 `SteamAPI_Init` 통과
2. `MonsterHunterWilds.exe`에 시작 패치 3곳(되돌릴 수 있음):
   - `+0xE6BB564`: `call [SteamAPI_RestartAppIfNecessary]` → `xor eax,eax; nop*4` (항상 0)
   - `+0xD89BB96`: `GetAppID()==3065170`의 `je` → `jmp`
   - `+0xD89BBD6`: `BIsSubscribedApp(3065170)`의 `jne` → `jmp`
3. `steam_api64.dll`은 **원본 Valve 것 그대로** (에뮬레이터로 바꾸지 않음)

설치(1번)의 5단계가 1+2를 자동으로 합니다. 따로 하려면:

```powershell
python _b\tools\patch_exe.py --game "<게임 폴더>" --install   # 패치 + steam_appid.txt
python _b\tools\patch_exe.py --game "<게임 폴더>" --status    # 3곳 상태 확인
python _b\tools\patch_exe.py --game "<게임 폴더>" --restore   # 원래대로
```

> 패치는 바이트를 확인한 뒤 적용합니다. 빌드가 다르면 수정을 거부하므로 exe가 망가지지 않습니다.

`_b/steam_emu/`의 Goldberg 에뮬레이터는 선택 사항으로 남아 있습니다(이 빌드에서는 3065170으로 실행되지 않음).
쓰려면 [Goldberg](https://github.com/alex47exe/gse_fork)의 `steam_api64.dll`(`release/regular/x64/`)을 `_b/steam_emu/payload/`에 직접 넣어야 합니다. 이 프로젝트는 그 DLL을 배포하지 않습니다.

</details>

---

## 7. 한국어 응답 확인 (네트워크 오류 방지)

![한국어 응답](docs/images/07_korean-routes.png)

원래 녹화된 서버 응답은 **중국어용뿐**이라, 게임 언어가 한국어면
「네트워크에 접속하지 못했습니다」가 뜨거나 오프닝 영상만 무한 반복됩니다.

**이 저장소에는 한국어 응답이 이미 들어 있어서 건너뛰어도 됩니다.**
혹시 확인하고 싶다면 PowerShell을 새로 열고:

```powershell
python "$env:USERPROFILE\Desktop\mhwilds-offline-lab\korean\add_ko_routes.py"
```

→ `이미 적용되어 있습니다` 가 나오면 정상입니다.

> 바탕화면이 OneDrive 안에 있는 PC는 `can't open file` 오류가 날 수 있습니다.
> 그때는 `korean` 폴더를 열고 **위쪽 주소창에 `powershell` 입력 → 엔터** 한 뒤 `python add_ko_routes.py` 를 입력하세요.

---

## 8. 실행 (Start.cmd → 2)

![실행](docs/images/08_run.png)

아까 열어 둔 `Start.cmd` 메뉴에서 **`2`** 입력 후 엔터 → 가짜 서버가 켜지고 게임이 실행됩니다.

- **「Windows 보안 경고 – 방화벽」** 창이 뜨면 → **취소**
  (내 PC 안에서만 쓰므로 허용할 필요가 없고, 취소하는 게 더 안전합니다)

---

## 9. 처음 켤 때 당황하지 마세요

![첫 화면](docs/images/09_first-screen.png)

| 이런 화면이 나오면 | 이렇게 하세요 |
|---|---|
| 나라/지역 목록이 **텅 비어 보임** | **정상**입니다. 초록색으로 강조된 줄을 그대로 선택 |
| 약관 글자가 없거나 중국어 | **정상**입니다. 버튼 3개 중 **가운데** 클릭 (⚠️ 왼쪽은 게임이 꺼짐) |

그다음 캐릭터 만들기 → 로비 → 플레이! 🎉

---

## 10. 다음부터 할 때

![다음부터](docs/images/10_next-time.png)

`_kit\Start.cmd` 더블클릭 → **`2`**. 이것만 하면 됩니다.
(PC를 껐다 켜면 가짜 서버도 꺼지므로 매번 이렇게 실행)

> **더 간단한 방법**: 폴더 맨 위의 **`Play.cmd`** 를 더블클릭하면
> 설치 상태 확인 → 서버 켜기 → 게임 실행까지 한 번에 하고, 게임을 끄면 서버도 같이 꺼집니다.
> 게임 폴더는 자동으로 찾고, 못 찾으면 폴더를 끌어다 놓으라고 물어봅니다.
> 문제가 있으면 창을 닫지 않고 이유를 한국어로 보여 줍니다.

---

## 안 될 때

### 먼저 `진단.cmd`를 실행하세요

폴더 맨 위의 **`진단.cmd`** 를 더블클릭하면 파이썬·인증서·hosts·가짜 서버·게임 수정·스팀·방해 프로그램을 한 번에 검사하고,
**[문제]** 로 표시된 항목마다 고치는 방법을 알려 줍니다. 아무것도 바꾸지 않는 검사라 안심하고 실행해도 됩니다.

- 게임을 켜 본 **뒤**에 실행하면 더 정확합니다 (게임 요청이 서버에 들어왔는지까지 봅니다)
- 결과가 자동으로 **클립보드에 복사**됩니다. 질문할 때 그대로 붙여넣으세요 (사용자 이름은 가려집니다)

| 증상 | 해결 |
|---|---|
| 빨간 글씨로 `cp949` 오류 | 4번의 `setx` 를 했는지 확인 → **PowerShell·메뉴 창을 전부 닫고** 다시 열기 |
| 「네트워크에 접속하지 못했습니다」 | 7번 확인 → 메뉴에서 `3` → `2` 순서로 서버 다시 켜기 |
| 게임 **도중** 「네트워크에 연결하지 못했습니다」 | 가짜 서버가 꺼진 것입니다. `Start.cmd` → `2` 로 다시 켜고 타이틀에서 게임 시작.<br>⚠️ 마지막 저장 이후 진행은 사라질 수 있으니, 게임은 **메뉴에서 정상 종료**하세요 (끌 때 저장됩니다) |
| `python` 을 찾을 수 없다고 나옴 | 파이썬을 다시 설치하면서 **Add python.exe to PATH** 체크 |
| 게임 가속기(UU 등)를 쓰는 중 | 가속기가 설정을 덮어씁니다. **가속기를 끄고** 실행 |
| 스팀에서 「게임이 출시되지 않음」 | 스팀으로 켜지 말고 `Start.cmd` → `2` (6번 참고) |
| 갑자기 안 켜짐 (무결성 확인 후 등) | 5번 설치를 다시 하기 |
| 창이 뜨자마자 튕김(크래시 보고 창), 그런데 **원본 게임을 스팀 플레이 버튼으로 켜면 잘 됨** | `Start.cmd` → **`9`** → **`2`** (스팀으로 실행). 6번 「이런 게 나오면」 참고 |
| `'\logs'을(를) 찾을 수 없습니다` 창이 뜸 / `_b` 안에 `logs` 폴더가 없음 | 예전에 받은 ZIP의 버그입니다. **ZIP을 새로 받아** 처음부터 다시 하세요 |
| 언어 선택 뒤 `R1152` 반복 | 게임이 가짜 서버에 닿지 않는 것입니다. **`진단.cmd`** 를 실행해 [문제] 항목을 고치세요 (백신 hosts 보호·VPN·프록시가 흔한 원인) |
| `Play.cmd` 가 검은 창만 뜨고 꺼짐 / 게임이 로딩 중 튕김 | ZIP을 새로 받은 뒤 다시 실행하면 이유가 표시됩니다. 스팀이 켜져 있는지, `Start.cmd` → `1` 을 다시 했는지 확인 |
| 뭐가 문제인지 모르겠음 | **`진단.cmd`** 실행 (또는 `Start.cmd` → **`4`** 상태 확인) |

---

## 그만 쓸 때 (꼭 하세요)

1. `Start.cmd` → **`7`** 입력 후 엔터
2. 확인을 물으면 대문자로 **`YES`** 입력 후 엔터
3. 「이 앱이 디바이스를 변경하도록 허용하시겠어요?」 → **예**

가짜 서버, hosts 설정, 인증서가 원래대로 돌아갑니다.

4. **게임 파일**은 7번으로 돌아오지 않습니다. 스팀 → 게임 우클릭 → 속성 → 설치된 파일 → **「게임 파일 무결성 확인」** 을 하세요.

> ⚠️ `mhwilds-offline-lab\_b\certs` 폴더 안의 파일은 **절대 다른 사람에게 보내지 마세요.**
> 이 PC 전용 인증서의 열쇠 파일이 들어 있습니다.

---

## 이 저장소에 들어 있는 것 / 없는 것

| 들어 있음 | 들어 있지 않음 |
|---|---|
| 가짜 서버 프로그램과 설치 도구 (`_b`, `_kit`) | 게임 파일 (스팀에서 받은 것을 그대로 씀) |
| 녹화된 서버 응답 (개인정보 제거됨) + 한국어 응답 | 인증서 (5번 설치 때 내 PC에서 새로 만듦) |
| 한국어 수정 (`korean`, `Play.cmd`) | 파이썬 (1번에서 직접 설치) |

---

## 더 알고 싶다면

- [기술 문서](docs/기술_문서.md) — 작동 원리, 오류 코드 분석, 명령어로 직접 실행하는 법
- [원본 저장소](https://github.com/OranImp/mhwilds-offline-lab) — OranImp (중국어)

세이브 보존과 연구 목적의 프로젝트입니다. 게임 본편과 Capcom 리소스는 포함하지 않습니다.

[dc-post]: https://gall.dcinside.com/mgallery/board/view/?id=capcommh&no=1558534
[dc-badge]: https://img.shields.io/badge/%EB%94%94%EC%8B%9C%EC%9D%B8%EC%82%AC%EC%9D%B4%EB%93%9C-%EB%AA%AC%ED%97%8C%20%EA%B0%A4%EB%9F%AC%EB%A6%AC%20%EC%9B%90%EA%B8%80-3b4690?style=flat&logo=data%3Aimage%2Fpng%3Bbase64%2CiVBORw0KGgoAAAANSUhEUgAAACAAAAAgCAYAAABzenr0AAAECUlEQVR4nMWWeWwUVRzHv%2B%2FN7BZ6s7a1Bttq5CqGWFIUKpBCMYtpE4EmGrAqFAVTqohKJNEaIpSQqtF6JHhVubacgZAWodgS27gp1RYCKR4otoiUgrK2trvdYw7zZrfLznaW7m7r8vlnMu%2Flve933u94Q%2BBhtrGSACgEsBpADoA4jC59AJoBfAbgkPnEOpkNEo94DAATgEWIDEcAFJlPrLMSz5cfjqC4r4kl1HPskRaHR7OQemJ%2Bu1hNPQl3u8ihoWZ7cdFMPL44CzqeGw0DccyAJnq9tkBvnx0vleSiuuoZLFwwBZQohRQ2VGtw%2BZMP4WTNC6j6eBlmPXiPas5udynPu1Lj8eZrC7Ht%2FSdG30CBcarynDwxBe%2BWL8IHFYWYMulOzQ0y0seNyACvNZicHKt6z85KwxcfLcXx%2Bp9wrr1rRIJBGdD5JVh%2FvwOxsVF49JFMZKQbVHNWq1N5chyFMW8y7rs3CZev9KCh8YKyLiwD%2FmzcegyUEpQ8OweZfqFgDZ2Z21JWgOzpad7xNc%2FNQfWBNuw7dMabN1pQBIHTKaL5%2B06sKDHhZNOv6g2IW8xXnBETrceq5TnYv30FFhdMU04obAODSJKM1tN%2FwJfEhOhb9gTDuGisX5sH0%2BdPY%2F7cifCvWooQiYpSR81%2Fw7Yzl7GytBqvb6pFx6Ub3vG7xydic1k%2BKt56bPgcsA04ET1Wr2mA5YIvsnKruzladx4VlQ3KSV347S%2BYT3Ug3zgVzxc%2FjMSEsei62osPP2lS7wcNOjotCIR%2FrGWPgy93t2Dre%2FWK%2BCCiKKHmWDtWrd2Lix1%2Fo%2BSVA%2Fizq2f4E%2Fj6mx9xf2aq951l%2BWA8Z2ZnDDGw3dSCK1d7A5q%2Bdq0Ppa8eRL91aFnyWgtqj5%2FH%2FLkTMGN6uvL%2Bcuk86HiK%2BLgxQ7LZ8o%2FtluIMSZY1xRmaIWBHt2FjDUz7W%2BFyiUhJisWmN%2FKVO8If20DgGg8GGmjC4RCwrcqMZSt3oK7hZyXZkpPULZoxwssQw5Zh9%2FU%2BbH67DsVrTDj1QydaWi%2Bp5jPSDMrlxfMhV7QCmW2s9Cmk4UmIH4Odnz6FOwzsR%2FomNyxWnG3vQv23v6DJfDHo%2FagsS6Hoo%2FdfO5YUVSk9XhBurmWGWEJ%2B1%2Fx70HsxbTJrwTsyx%2BkQDuyvaf2LeciaNh6Ha89hz8HTIa0XRRfIjHlb7FH6GHehRxiH0%2BqgguDskUIMw2jANJk2pZTbZRvo8bbUSMC0mCbTpoTQDQSku99mgSC6%2F27%2BT5gG02Kabm12weSWp4ii66wgOlMp5cFzOhASXl0HgmW8ILogSQJ4Tt%2FNcboH2hrLrnv7WHZuOSvJClESiiVJMMiyPMIep4YQIlPKWzjKf8W%2BvK2xTEm8%2FwC92XQ8J%2BHbdAAAAABJRU5ErkJggg%3D%3D
