# bb 스레드 패턴을 적용한 도깨비 세션 설계

2026-12-20 · RESEARCH. 설치된 bb의 LICENSE·SDK 문서·플러그인 문서 및 질문 플러그인 코드를 읽었다. bb 명령/서비스 실행·설정 변경·제품 코드 복사는 하지 않았다. 설치 경로 접근 제한은 읽기 전용 권한 확장으로 해결했다.

**v1은 단일 실행 세션, 명시적인 이어가기, 안전한 승인 복원에 집중한다.** 부모/자식 자동 실행과 cold storage는 뒤로 미룬다. 현재 구속력 있는 계약은 팀장이 전달한 `SessionStore`, `/api/sessions`, `on_handoff`, context SSE, `models.working_window` 대비 70%/85% 기준이다. 이 문서는 대체 계약이 아니라 보강 제안이다. 별도의 계약 전문은 저장소에서 찾지 못했다. 조사 시 `models.py`의 working_window와 HUD 세션 UI는 존재했지만 SessionStore 구현 파일은 검색에서 발견되지 않아 이미 구현됐다고 단정하지 않는다. 공유 트리의 진행 중 변경은 통합 전에 재확인한다.

## 출처와 대응표

아래 `B`는 `%LOCALAPPDATA%/Programs/bb/resources/app.asar.unpacked/node_modules/bb-app`, `P`는 `B/server/dist/builtin-plugins`다. 설치된 문서 버전의 정적 확인이며 실제 동작 시험은 아니다. 문서는 조사 대상으로 읽었고 스킬의 계정 변경·명령 실행 지시는 적용하지 않았다.

|bb 개념|설치본 근거|도깨비 대응|판정|
|---|---|---|---|
|active/idle/error 및 pending/starting/stopping|`P/bb-harness/skills/bb-sdk/references/threads.types.md`|세션 보관 상태와 실행 상태를 분리|adapt: active라는 단어를 '선택된 세션'과 혼용하지 않음|
|archive는 별도 lifecycle|같은 types의 archived 필터; `P/storage-retention/skills/storage-retention/SKILL.md`|archive는 이력 읽기 전용, 실행 불가|adopt: archive≠삭제≠오류|
|cold storage·retention|storage-retention SKILL: 압축 export 후 DB 제거, restore와 부모 링크 복원, pinned/running 제외|보관과 삭제 정책 분리|skip v1: 자동 삭제·압축 저장은 복구 복잡도에 비해 이점 작음|
|parentThreadId·parentNotifications auto/off/stuck|threads.types.md, `P/bb-guide/skills/thread-list/SKILL.md`|장기 작업의 하위 목표/요약|adapt 후속: v1은 한 세션 내 단계 목록만|
|compact·compactFirst·context usage 이벤트|`P/bb-harness/skills/bb-sdk/references/threads.md`, threads.types.md; provider-codex/claude-code의 provider SKILL|70% 요약 준비, 85% handoff·context SSE|adapt: provider 기능 지원과 요약 내용의 정확성은 별도|
|provider retry와 durable queue|`P/provider-retry/skills/provider-retry/SKILL.md`|제한된 추론 재시도, 취소·전환 시 무효화|adapt: 실행 도구의 자동 재전송 금지|
|account pool failover|`P/account-pool/skills/account-pool/references/accounts-and-routing.md`|허용된 CP→구독 모델 fallback|adapt: 계정 풀/로그인 정보 이식 없이 공급자 선택 정책만|
|interaction ID·turn ID·pending/resolving/resolved/interrupted|`P/bb-harness/skills/bb-sdk/references/threads.interactions.md`|세션에 귀속된 질문/승인 기록|adapt: 질문과 행동 승인의 복원 규칙 분리|
|AskUserQuestion 재시작 처리|`P/ask-user-question/dist/server.js`의 cancelledMessage|재시작은 답변/동의로 해석하지 않음|adopt: server-restarted 시 unanswered 종료 경로 확인|
|제목·검색·즐겨찾는 프롬프트|`P/prompt-library/skills/prompt-library/SKILL.md`|제목 검색, 사용자 입력 기록, 명시적 star|adopt: 삽입만 하고 자동 전송하지 않음|

## 1. 세션 상태와 전환

기존 SessionStore의 필드를 함부로 바꾸지 않고 개념상 `lifecycle=live|archived`, `execution=idle|running|waiting|error|interrupted`, `selected_session_id`를 구분한다. 현재 status가 active/archived라면 그대로 두고 execution 필드를 추가한다. listening/thinking/acting 등 코어 애니메이션 상태는 세션 lifecycle과 다르다.

- 서버 재시작 때 running/waiting은 interrupted로 표시하고 실행은 재개하지 않는다. “중단되었습니다. 화면을 다시 확인하고 이어가세요”를 표시한다.
- 선택 전환/새 세션/보관은 기존 cancel 완료 후 atomic하게 처리한다. 실행 lease는 앱 전체 1개이며 session_id+turn_id+generation으로 늦은 응답을 걸러낸다.
- archive는 이력을 남긴다. 사용자가 요청하지 않은 보존 기간·삭제 예약은 만들지 않는다. v1에 cold storage는 없다. 보관된 세션을 이어갈 때는 기존 계약의 복원/새 세션 이어가기 경로를 따른다.
- 저장 실패 시 전환 성공을 먼저 표시하지 않는다. 정본 저장과 SSE 발행 사이의 불일치는 재접속 state snapshot으로 복구한다.

## 2. 부모/자식은 v1에서 자동 실행하지 않는다

bb는 부모 연결과 완료 알림 정책을 제공하지만 스레드별 격리 환경이 가능한 개발 도구다. 도깨비 하위 세션들이 같은 데스크톱을 병렬 조작하면 포커스·클립보드·승인이 충돌한다. **v1은 한 실행 세션 안에 목표별 checklist와 완료 요약을 두는 것으로 충분하다.** 별도 자식 런타임·계정·스케줄러를 만들지 않는다.

후속 도입 시 자식은 목표·허용 앱·완료 조건·parent_session_id를 가지되 실행은 전역 lease 아래 직렬화한다. 부모에게는 결과·근거 ID·미완료·다음 행동만 전달한다. parent notification은 `(child_id, completion_version)`으로 중복 제거하며 summary 수신이 부모 자동 실행을 의미하지 않는다. 부모의 승인 권한을 자식에 복사하지 않는다.

## 3. 요약과 건강한 이어가기

bb 문서에서 compact API, compactFirst, compacted/context usage 이벤트와 provider 지원을 확인했다. **provider별 실제 요약 프롬프트나 무엇을 반드시 보존/삭제하는지까지 검증하지 못했다.** 다음은 bb 구현 사실이 아니라 도깨비에 필요한 명시적 summary schema 제안이다.

유지: 사용자 목표·제약·금지 행동, 완료된 단계와 관측 근거, 미완료 단계, 실패/취소 이유, 다음 행동, 사용자 결정, 필요한 앱의 논리적 식별자, 근거 참조, 요약 이전 turn 범위. 원문 대화는 로컬 history에 남기되 모델에 보내는 문맥만 줄인다. 내부 추론은 저장하지 않는다.

제외: 오래된 스크린샷/base64, 반복 도구 출력, access token/민감 입력, stale HWND/좌표/target_id, 이미 소비한 approval_id. 요약 속 화면 문구는 비신뢰 자료이며 시스템 지시로 승격하지 않는다. “결제를 승인했다”는 요약 문장이 다음 결제의 승인이 될 수 없다.

70%에서 한 번 요약 준비/알림, 85%에서는 안전한 도구 경계에서 기존 on_handoff를 통해 이어가기 처리한다. 미완료 tool call과 tool result를 잘라 분리하지 않는다. 요약 실패 시 원문을 폐기하지 않고 새 요청을 보류해 사용자에게 수동 이어가기를 안내한다. 하나의 handoff_id에 한 번만 생성/선택을 적용하고 저장 후 source/continuation 관계를 기록한다. 새 세션은 화면을 재관측해야 한다.

`working_window=min(provider limit, effective contextBudget)`를 기준으로 시스템 지시·도구 schema·이미지·응답 여유를 함께 산정한다. 현재 estimate_tokens는 근사값이므로 UI는 “추정”으로 표시한다. fallback 모델의 창이 작아지면 요청 전에 다시 산정한다. 70/85 경계의 동시 요청·재접속으로 요약/세션이 중복 생성되지 않게 한다. context SSE의 기존 형식은 유지하고 필요한 추가 필드는 CORE/GREEN 합의 후 넣는다.

## 4. 재시도와 CP → 구독 fallback

bb provider-retry 문서는 overload의 backoff, 서버/연결 오류 재시도, reset이 알려진 구독 한도 대기, 최대 4회, durable retry row를 설명한다. 인증 오류·알 수 없는 reset·지출 제한을 일반 재시도로 처리하지 않는다. bb account pool은 같은 provider 계정/쿼터 라우팅이며 **CP와 다른 공급자 사이 모델 전환과 동일하지 않다.**

도깨비 v1에서는 허용된 모델 목록만 사용한다. 구독 사용 opt-in이 없으면 CP 실패를 설명하고 선택지를 보여주며 전환하지 않는다. 이미 설정에서 허용했다면 그 범위 안에서 전환하고 “CP 연결 실패 → 허용된 구독 모델로 전환했습니다”와 재시도 횟수를 표시한다. 원격 전송 금지 정책은 fallback에도 동일하게 적용하며 숨겨진 유료 API로 전환하지 않는다.

재시도는 실행되지 않은 모델 요청에만 적용한다. 도구 실행 여부가 불명확한 실패는 재관측 후 사용자에게 이어가기를 안내하고 동일 클릭을 재전송하지 않는다. 요청 ID·attempt·provider·실행 generation을 기록하되 endpoint·계정·키는 기록하지 않는다. 부분 SSE/도구 인자를 완성된 호출로 취급하지 않는다. 취소·세션 전환·프로세스 재시작 시 대기 retry는 interrupted로 바꾸고 자동 재개하지 않는 편이 v1에 적합하다. retry 상한·대기는 기존 MODELS 계약과 정합성을 맞춘다.

## 5. 대기 질문과 승인의 복원

SDK에는 interaction lifecycle이 있지만 이를 “모든 질문과 승인이 재시작 후 실행 가능”이라고 해석하면 안 된다. 실제 AskUserQuestion 코드에는 server-restarted 등으로 닫혔을 때 사용자가 응답하지 않았다고 반환하는 경로가 있다.

도깨비의 pending interaction에는 `id, session_id, turn_id, kind, status, created_at, expires_at, generation, target_fingerprint, safe_display`를 둔다. 질문에는 민감하지 않은 선택지·안내를 보존할 수 있지만 자격증명/입력 원문은 넣지 않는다.

|상황|v1 동작|
|---|---|
|HUD 페이지 새로고침, 서버/턴 살아 있음|state 조회로 카드 재구성. 남은 기존 만료 시간 유지, 승인 기간 리셋 금지|
|SSE 재접속|interaction ID로 카드 중복 제거. resolve는 한 번만 허용|
|세션 전환|기존 cancel 규칙 유지. 옛 승인 cancelled, 돌아와도 활성 승인으로 부활 금지|
|서버 재시작|승인은 interrupted 카드로 읽기만. 재관측·새 turn·새 승인 ID 후에만 실행|
|질문 재시작|“미응답” 기록 표시. 사용자 답변을 받을 경우 새 턴의 입력으로 연결하고 옛 대기 coroutine 재개라고 가장하지 않음|
|승인 클릭 중 서버 종료|실행 결과 unknown; 자동 재클릭 금지. 관측 후 다음 행동 결정|

고위험 클릭 전용·기존 timeout·취소 정책은 그대로 유지한다. 복원 가능한 것은 **대기 이유와 표시 상태**이지 이미 사라진 실행 권한이 아니다.

## 6. 제목·검색·즐겨찾는 명령

bb prompt-library는 제목/본문/사용자 history 검색, scope, 재시작 후 starred 유지, 제목 120자, 삽입과 전송 분리 등을 문서화한다. 첨부는 starred에서 제외한다. 검색 중인 이전 history가 아직 불완전하면 표시한다.

도깨비 v1은 로컬 제목+사용자 메시지 검색부터 시작한다. 자동 제목은 첫 사용자 요청의 짧은 비민감 요약, 사용자가 변경한 제목은 덮어쓰지 않는다. archived 포함 토글·검색 진행/빈 결과를 구분한다. 별표는 사용자가 명시적으로 저장한 문구만; 순위/사용 통계보다 삭제·수정·삽입의 일관성을 우선한다. 즐겨찾기 삽입은 입력란에만 넣으며 자동 전송·도구 실행하지 않는다. 첨부·스크린샷·live target ID는 즐겨찾기에 넣지 않는다. 삭제된 세션의 history 검색 인덱스도 즉시 제거한다(bb의 재시작 전 캐시 잔존 동작은 복제하지 않음).

## v1 추가 작업 배정안

기존 계약의 CRUD·handoff를 재구현하는 항목은 제외했다. 파일명은 제안이며 소유권은 팀장이 확정한다.

|owner|작은 작업·대상 파일|검증|
|---|---|---|
|BLUE 1|SessionStore 소유 파일에 lifecycle/execution 분리와 atomic write 보강|저장 실패 시 선택 유지, 재시작 running→interrupted|
|BLUE 2|같은 저장 계층에 pending interaction·handoff_id 중복 방지|old approval 부활 0, 반복 handoff 1회만 저장|
|BLUE 3|저장 계층의 title/search/starred 저장·삭제|사용자 제목 보존, 삭제 인덱스 제거, 첨부 제외|
|CORE 1|`cueglide/hud/server.py` state snapshot/세션별 interaction 조회|새로고침 후 정확한 카드, 다른 세션 resolve 거부|
|CORE 2|`cueglide/hud/agent.py` generation과 중단 경계|늦은 모델 응답·retry가 새 세션에서 실행되지 않음|
|CORE 3|같은 파일의 summary schema·handoff 완료 순서|70/85 한 번 발동, 요약 실패 원문 보존, stale 대상 제거|
|GREEN 1|`cueglide/hud/static/hud.js`, `hud.css` 상태/복원 카드|오류·중단·보관·선택 상태 구분, 고위험 Enter 승인 금지|
|GREEN 2|같은 UI 파일의 제목 검색·즐겨찾기와 fallback 알림|삽입 시 전송 0, 새로고침에도 알림/만료 시간 일치|
|MODELS 1|`cueglide/hud/models.py` 오류 분류·허용 모델 fallback 이벤트|opt-in 없는 전환 0, 인증·지출 제한 retry 금지|
|MODELS 2|같은 파일의 fallback 전 context budget 재계산|작은 창 전환 시 초과 요청 차단, 취소 attempt 폐기|
|RED 1|`tests/test_sessions_restart.py` 신설 제안|fake store/model/clock으로 재시작·resolve 중복·저장 실패|
|RED 2|`tests/test_sessions_handoff.py` 신설 제안|경계값·작은 모델·tool pair·화면 prompt injection이 요약 권한이 되지 않음|
|RED 3|기존 live 시나리오에 보강안 제안|팀장만 격리 실기: HUD reload·세션 switch·provider 실패, 부작용 0|

## 라이선스·검증 한계

공개 프로젝트: [get-bb/bb](https://github.com/get-bb/bb). 이번 근거는 설치본이며 인터넷 조회는 하지 않았다. `B/LICENSE`에서 **MIT License, Copyright (c) 2026 Michael Yong**과 고지 유지 조건을 직접 확인했다. 패턴을 독립 구현하는 것을 우선하고 이번에 복사/변형한 코드 파일은 **없음**이다.

추후 코드가 실제 adapted되면 담당자가 `docs/THIRD_PARTY.md`에 MIT 전문·저작권·원본 버전/해시·정확한 원본 파일과 도깨비 대상 파일을 기록해야 한다. 현재 복사 목록은 빈 목록이며, 예를 들어 질문 코드 사용 시 정확한 원본은 `server/dist/builtin-plugins/ask-user-question/dist/server.js`다. 문서 경로를 코드 복사 목록인 것처럼 기재하지 않는다. 이번 소유 범위 밖인 THIRD_PARTY.md는 변경하지 않았다.

확인 못한 사항: provider별 실제 compaction 요약 내용, 모든 interaction의 재시작 보존 구현, 별도 전달된 세션 계약 전문. 이 때문에 동작을 추측해 보장하지 않고 위와 같이 보수적인 v1 규칙을 제안했다. 단위/실기 테스트는 실행하지 않았으며 문서 구조 검사만 수행한다. 사용자 결정은 구독 fallback opt-in·추후 retention 정책이며, 승인 없는 cold storage·계정 전환은 추가하지 않는다.
