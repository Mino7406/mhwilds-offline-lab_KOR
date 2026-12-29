// README 그림의 한국어 문구. 틀은 cards.html, PNG 만들기는 render.ps1
// 메뉴와 실행 창 문구는 Start.cmd, _kit/kit/*.ps1, _b/tools/*.py 에 있는 그대로 적는다.
// 버전, 용량, 실제 세이브 숫자, 사용자 이름이나 경로는 적지 않는다.
const TEXT = {
  lang: 'ko',

  // Start.cmd 의 :menu 와 같게
  menu: {
    title: 'MHWilds Ascendance OBT  -  오프라인 도구  vX.Y.Z',
    status: {
      1: '상태:  서버 꺼짐   |   hosts 꺼짐(게임 켤 때만)   |   인증서 안 됨',
      2: '상태:  서버 꺼짐   |   hosts 꺼짐(게임 켤 때만)   |   인증서 됨',
    },
    rows: [
      '■ 게임',
      ['1', '설치', '인증서 만들기, 인증서 신뢰, 게임 수정'],
      ['2', '시작', '가짜 서버 + hosts 켜고 게임 실행 (게임 끄면 hosts 자동 해제)'],
      ['3', '정지', '가짜 서버 끄기 + hosts 되돌리기'],
      '',
      ['+', '본편 몬스터 추가', '본편에서 추출 · 설치 / 복구 (와일즈 본편이 있어야 합니다)'],
      '',
      '■ 세이브',
      ['4', '베타 세이브', '정식 베타 때 캐릭터를 이어서 가져오기'],
      ['5', '본편 세이브', '장비·아이템·돈 합치기, 덧입기·마이 세트·키 설정·옵션·숏컷 가져오기 (본편 세이브 그대로)'],
      ['C', '임시 캠프', '세 지역의 임시 캠프를 모두 설치하거나 모두 철거'],
      '',
      '■ 설정',
      ['6', '실행 방식', '지금: exe 직접 실행 (기본)'],
      ['7', '초기화', '이 도구가 바꾼 것을 모두 되돌리기 (다음 베타·본편 DLC 전에 해 주세요)'],
      ['8', '업데이트', '새 버전 확인하고 받기'],
      ['9', '고급', '상태 자세히 / 스팀 에뮬 / 시간·기간 / 로그 폴더'],
      '',
      ['0', 'English Change', '화면 언어를 영어로 바꾸기 / Switch to English'],
    ],
    prompt: '번호 또는 +, C 입력:',
  },

  cards: {
    '00_how-it-works': {
      title: '어떻게 되는 건가요?',
      game: '게임',
      closed: '캡콤 베타 서버',
      closed_note: '(종료됨)',
      with_kit: '▼ 이 도구를 쓰면 ▼',
      local: '내 PC 안의 가짜 서버',
      local_note: '베타 때 녹화한 응답을 대신 보내 줌',
      yes1: '혼자 플레이 (캐릭터 생성·로비·퀘스트·저장)',
      yes2: '베타 세이브 이어 하기',
      yes3: '본편 장비·아이템·덧입기·키 설정 가져오기',
      yes4: '본편 몬스터 16종 사냥 (본편 필요)',
      no1: '멀티플레이',
    },

    '02_download': {
      title: '이 프로그램 받기 (Releases)',
      url: 'github.com/Mino7406/mhwilds-offline-lab_KOR/releases',
      page: `<b style="font-size:17px">vX.Y.Z</b><span class="tag">Latest</span>
        <div style="margin-top:4px"><small>▼</small> <b>Assets</b></div>
        <div class="asset hit">📦 <a>mhwilds-offline-lab_KOR-vX.Y.Z.zip</a></div>
        <div class="asset">📄 <a>Source code (zip)</a></div>`,
      tree: [
        'mhwilds-offline-lab\\   <em>← 이름은 바꿔도 됨</em>',
        ' ├ _b',
        ' ├ _kit',
        ' ├ docs',
        ' ├ LICENSE · README.md 등',
        ' ├ <mark>Start.cmd</mark>   <em>← 이것만 쓰면 됨</em>',
        ' ├ VERSION',
        ' └ 진단.cmd    <em>← 안 될 때</em>',
      ],
      note: '① 오른쪽 <b>Releases</b> → 최신 버전 <b>Assets</b>의 <b>…zip</b> 받기 &nbsp; ② 오른쪽 클릭 → <b>모두 압축 풀기</b><br>③ 바탕화면 같은 알기 쉬운 곳에 두기',
    },

    '03_install': {
      title: '설치 (Start.cmd → 1)',
      win_title: '보안 경고',
      win_text: '이 인증서를 설치하시겠습니까?',
      yes: '예',
      no: '아니요',
      result: [
        '  [5/5] 게임 실행 파일 수정 (스팀 확인 우회)',
        ['dim', '    <span class="hit">게임 수정 완료: 4곳 바뀜</span>'],
        ['dim', '    steam_appid.txt 만듦 = 2246340'],
      ],
      result_note: '이렇게 나오면 성공. 이미 설치한 뒤에는 <b>0곳 바뀜</b>이 정상',
      note: '<b>Start.cmd</b> 더블클릭 → <b>1</b> 입력 후 엔터 → 인증서 창은 <b>예</b>. 필요한 파이썬도 자동으로 준비됩니다.<br>끝나면 메뉴로 돌아옵니다. <b>창은 닫지 말고 그대로</b>',
    },

    '04_run': {
      title: '실행 (Start.cmd → 2)',
      uac_title: '사용자 계정 컨트롤',
      uac_text: '이 앱이 디바이스를 변경하도록 허용하시겠어요?',
      yes: '예',
      no: '아니요',
      fw_title: 'Windows 보안 경고',
      fw_text: 'Windows Defender 방화벽에서 이 앱의 일부 기능을 차단했습니다.',
      fw_allow: '액세스 허용',
      fw_cancel: '취소',
      note: '관리자 권한 창은 <b>예</b> (매번 뜸, 게임을 끄면 hosts 자동 해제) · 방화벽 창은 <b>취소</b> (내 PC 안에서만 씀)<br>다음부터는 <b>2</b>만 누르면 됩니다. 다 하고 나면 <b>3</b> 정지',
    },

    '05_first-screen': {
      title: '처음 켤 때 당황하지 마세요',
      country: '나라/지역',
      picked: '대한민국', row1: '미국', row2: '일본',   // _b/stub/routes.json 의 /v1/consent/countries/ko
      country_note: '어느 나라를 골라도 됩니다<br>목록이 비어 보이면 초록색 강조된 줄을 그대로 선택',
      terms: '데이터 분석 동의',                          // 같은 파일의 /consents/EAR-BX-WW/analysis/1/ko.json
      terms_text: '이 글은 캡콤이 아니라 오프라인 키트가 보여 주는 안내입니다. …',
      link: '키트 안내 페이지',
      agree: '동의',
      agree_note: '이거 클릭',
      disagree: '동의하지 않음',
      terms_note: '<b>동의</b>를 누르기 (글자가 안 보이면 버튼 3개 중 가운데)<br><br>그다음 캐릭터 만들기 (또는 <b>6번 세이브 가져오기</b>) → 로비 → 플레이 🎉',
    },

    '06_save': {
      title: '세이브 가져오기 (4 베타 · 5 본편)',
      console: [
        ['cy', '=== 본편 세이브 가져오기 (장비·아이템·돈·덧입기·마이 세트·…) ==='],
        ['dim', '  ...'],
        '  본편 세이브를 가져오시겠습니까? (y/n): <b class="hit">y</b>',
        ['dim', '  ...'],
        '  - 아이템 상자: 새 아이템 120종, 개수 늘림 15종',
        '  - 장비 추가: 무기 30, 방어구(남) 40, 방어구(여) 40,',
        '    사냥벌레 5, 호석 60',
        '  - 본편 장비 중 키트에 있는 것: 방어구(남) 40/40, ...',
        '  - 장식주 상자: 새 장식주 80종, 개수 늘림 10종',
        '  - 덧입기 방어구: 남성 200개, 여성 200개 새로 켬',
        '  - 사냥벌레 외형: 12개 새로 켬',
        '  - 숏컷: 본편 팔레트 8장과 숏컷 세트 4개를 같은 번호에 덮어씀',
        ['dim', '  ...'],
        ['gr', '  [OK]   가져오기 완료. ...'],
      ],
      beta: '<h3>4 베타 세이브</h3>정식 베타 캐릭터를 <b>통째로</b> 가져와 이어 하기',
      main: '<h3>5 본편 세이브</h3>본편의 장비·장식주·아이템·돈을 키트 캐릭터에 <b>합치고</b> (없는 것만 더함) 덧입기·마이 세트·키 설정·옵션·숏컷도 가져오기',
      both: '둘 다 하려면 <b>4 → 5</b> 순서',
      first: '먼저',
      first_note: '스팀 켜고 로그인 → <b>게임을 끈 상태</b>에서 4 또는 5 → <b>y</b> (5는 키트 캐릭터가 있어야 함)',
      safe: '안심',
      safe_note: '본편 세이브는 안 바뀜 · 키트 세이브는 <b>_backup_save</b> 폴더에 자동 백업',
    },

    '07_update': {
      title: '업데이트 (새 버전이 나오면)',
      before: [
        '  상태:  서버 꺼짐   |   hosts 꺼짐(게임 켤 때만)   |   인증서 됨',
        '  <span class="hit ye">[새 버전 X.Y.Z 이 나왔습니다]  메뉴 [8] 로 업데이트하세요</span>',
        ['sp', ''],
        '  ■ 게임',
        ['m', '<span>[1]</span><span>설치</span><span>인증서 만들기, 인증서 신뢰, 게임 수정</span>'],
        ['dim', '  ...'],
        '  번호 또는 +, C 입력: <b>2</b>',
      ],
      after: [
        ['cy', '=== 새 버전이 나왔습니다. 먼저 최신 버전을 받아 주세요 ==='],
        '  지금 버전 : A.B.C   -&gt;   새 버전 : X.Y.Z',
        ['dim', '  (바뀐 점)'],
        ['sp', ''],
        '  지금 받을까요? 끝나면 메뉴가 다시 열립니다 (Y/n, 엔터 = 받기): <span class="hit">⏎</span>',
      ],
      note: '새 버전이 있으면 <b>어떤 번호를 눌러도 먼저 안내</b>합니다 → <b>엔터</b>를 누르면 받아서 덮어쓰고 메뉴가 다시 열림<br><b>n</b> = 이번만 넘기고 누른 메뉴 실행 · 인증서·설정·세이브 백업은 그대로 유지',
    },

    '08_steam-error': {
      title: '스팀에서 「게임이 출시되지 않음」 이 뜨면',
      error: '게임 실행 중 오류 발생: 게임이 출시되지 않음',
      close: '닫기',
      why: '베타가 끝나면서 스팀이 베타 실행 권한을 회수해서 <b>스팀 플레이 버튼</b>으로 켜면 뜨는 창입니다.',
      fix: '해결',
      fix_note: '<b>따로 할 일 없음</b> — 스팀으로 켜지 말고 <b>Start.cmd → 2</b> 로 켜기 (1번 설치가 게임을 고쳐 둠)',
    },

    '09_next-time': {
      title: '다음부터 할 때 / 다 쓰면',
      again: '다음부터 플레이',
      again_note: 'PC를 껐다 켜면 서버도 꺼지니 매번 이렇게 · 끝나면 3 정지',
      done: '다 쓰면 (꼭)',
      done_note: '서버 · hosts · 인증서 · 게임 실행 파일 · [+] 파일 모두 원래대로',
      save_note: '<b>YES</b> = 키트 캐릭터는 남기고 모두 되돌리기 · <b>SAVE</b> = 캐릭터도 백업한 뒤 지우기',
      warning: '주의',
      warning_note: '폴더 안 파일은 절대 남에게 보내지 말 것 (이 PC 전용 인증서의 개인 키)',
    },
  },
};
