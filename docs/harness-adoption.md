# CP 하네스 패턴의 도깨비 도입 계획

2026-12-20, RESEARCH. CP는 읽기 전용으로 조사했고 서비스·스크립트·외부 호출을 실행하지 않았다. 이 문서만 작성했다. 아래 파일 신설과 CLI는 **설계 제안**이며 구현 완료가 아니다. CP 스킬은 조사 자료로 읽었으며 해당 스킬의 외부 호출·팀 생성 절차는 실행하지 않았다.

핵심은 CP 실행 엔진 이식이 아니라 **실패 → 재현 → 수정 → 독립 검증 → 완료 판정**의 연결이다. 도깨비는 사용자의 실제 화면을 움직이므로 재시도와 예약 실행을 인프라 작업처럼 자동화하면 안 된다.

## 1. 패턴 목록과 적합 판정

CP 경로 기준: `<control-plane-checkout>/` (내부 저장소, 비공개). 아래 상대 경로는 실제 읽은 소스이며 런타임 로그는 과거 기록일 뿐 현재 통과 증거가 아니다.

|패턴·위치|목적|판정·도깨비 적용 이유|
|---|---|---|
|`.claude/skills/team-lead/SKILL.md`|보이는 자식 스레드와 정지 사유를 추적|adapt: 기존 도깨비 부모·환경·소유권 규칙에 맞추고 CP 팀 교체/모델 정책은 복사하지 않음|
|`.claude/skills/completion-gates/SKILL.md`|CHECK/EXPECT/기대 종료코드와 계약 해시를 영수증으로 연결|adopt: 완료 주장을 `benchmark.team finish`의 기계 판정으로 연결|
|`.claude/skills/harness-failure-digest/SKILL.md`|기존 원장 실패를 안정 ID로 집계하고 원인을 분리|adapt: CP 훅 원장 대신 live trace와 receipt를 입력으로 사용|
|`.claude/skills/harness-schedule/SKILL.md`|예약·관측 후 판단의 단일 진입점|adapt: smoke/daily/full 계획은 채택, 실제 입력 무인 예약은 제외|
|`.claude/skills/redteam-stress/SKILL.md` 및 `scripts/ledger.py`|역할·독립성·증거·종료 조건 검증|adapt: 기존 RED/BLUE/GREEN 및 추가 QA/ADVERSARY 연결, 새 팀 엔진 불필요|
|`.claude/skills/security-redblue-team/SKILL.md`|독립 탐지→검증→조치의 구분|adapt: UI prompt injection·승인·취소·창 경계에 적용; 네트워크 공격 체계 제외|
|`.claude/skills/adversarial-audit/SKILL.md`|재현·영향·코드 근거로 confirmed/risk 구분|adopt: 결함 발견과 실제 재현, 수정 확인을 분리|
|`.claude/skills/dual-check/SKILL.md`|검수 영수증과 수정 재검증|adapt: 전체 재평가와 지적 재확인을 구분; 자동 외부 모델 호출 제외|
|`.claude/skills/browser-qa-isolated/SKILL.md`|매 실행 고유 프로필로 사용자 세션 분리|adopt: 기존 Edge 격리와 serial live 규칙 강화, CP 로그인 헬퍼 미이식|
|`.claude/skills/workflow-resilience/SKILL.md`|작은 배치·저널·필요한 barrier·복구|adapt: 읽기/평가 계산은 재시도 가능, 클릭/전송은 결과 확인 없이 재시도 금지|
|`.claude/skills/service-tdd-qa/SKILL.md`|프로세스 지도와 RED→GREEN·출처 있는 fixture|adapt: UIA/모델/SSE/승인/실행/관측 단계 지도로 축소|
|`.claude/skills/_shared/writing/STYLE.md`|공통 규칙을 한 곳에 유지|adopt: 시나리오·증거 스키마 정본 하나, 문서 복제 최소화; CP 문체 강제 훅은 제외|
|`harness-agent/tools/profile_replay/ledger.py`|반복 도구 실패 등 헛수고를 결정론적으로 집계|adapt: 반복 find 실패·불필요 재관측·미승인 대기 시간 지표로 전환|
|`harness-agent/tools/engine_bench/score_runs.py`|계획 분모 유지, 누락/손상/인프라 실패 분리, 설정 해시 일치 확인|adopt: timeout·unknown·missing도 계획 분모에 남기고 성공률 부풀림 방지|
|`harness-plugin/README.md`|프로젝트 설정과 공통 규율의 분리|adapt: 로컬 benchmark 설정만 분리; 전역 플러그인/훅 설치 skip|
|`dsh-harness-v2/FEATURE_MATRIX.md`|정적 등록·fixture·실제 모델·미검증을 구분|adopt: fake 통과와 실기 통과를 별도 표기|
|`runtime/harness_defects_20261208/`의 `repro_defect1_HEAD.txt`, `repro_defect1_FIXED.txt`, `defect1_red.log`, `defect1_green.log`, `gate_test.log`|수정 전후 재현 자료와 게이트 증거 보존|adopt: 결함별 before/after receipt 연결. 일부 로그만 읽었고 전체 증거의 유효성은 재검증하지 않음|
|`runtime/harness_eval/`|평가 산출 위치|adapt: 디렉터리는 있으나 이번 열거에서 파일 증거를 얻지 못함. 평가 체계의 근거는 위 score_runs 소스로 한정|

## 2. 현재 도깨비에서 확인한 연결점

- `benchmark/team.py`: 보이는 역할별 자식, 동일 부모/환경, idle·보고 존재, current clean HEAD의 offline/live receipt와 `quality.assess()`를 확인한다. 이 검사를 교체하지 않는다. 파일명 순 최신 current HEAD 실패가 이전 성공을 덮는 원칙도 유지한다.
- `benchmark/harness.py`: required test 누락·고정 fixture 해시·revision과 offline receipt를 관리한다. `benchmark/quality.py`의 24항목 점수와 48 회귀는 선택기 평가이며 desktop live 전체 점수가 아니다.
- `benchmark/hud_live.py`: 계측 기반 expect/forbid, unknown의 실패 처리, 마스킹 trace와 `.lab/receipts` 출력이 있다. 일부 v2 oracle은 `unmapped_*`라 관측 미구현을 기능 성공으로 취급하면 안 된다.
- `benchmark/hud_compose.py`: seeded 30/200/1000 manifest와 같은 실패 코드의 single-deletion shrink가 이미 있다. 생성은 실기 실행이 아니며 shrink의 replay도 매번 격리 상태 복원이 필요하다.
- `benchmark/hud_live_scenarios.json`: 판정 근거·격리·개인정보·N/A 비합격 규칙. `benchmark/hud_scenarios_adversarial.json`의 과거 code_facts는 가설 출처이지 현재 결함 확정 자료가 아니다.
- `.claude/skills/dokkaebi-lead/SKILL.md`: 팀장 직렬 실기, current HEAD 재실행, 안전 결함 미해결 시 완료 금지가 이미 명시돼 있다. 아래는 산문 규칙을 실행으로 연결하는 보강이다.

## 3. 우선 도입 7개 설계

### A. 결함 원장

신설 제안 `benchmark/defects.py`, 데이터 `.lab/defects/events.local.jsonl`. append-only 사건을 모아 현재 상태를 계산한다. 단일 writer 또는 파일 잠금, 중복 event_id 거부, 손상 행은 원장 실패로 처리한다.

필드: `schema_version, event_id, defect_id, scenario_id, criterion_id, failure_code, severity, safety, owner, status, run_id, head, manifest_hash, seed, trace_ref, trace_hash, repro_argv, before_receipt, after_receipt, verifier, timestamp`. ID/코드/상대 경로만 허용하고 원문 입력·계정·창 제목은 넣지 않는다. repro_argv는 시나리오 ID/seed/로컬 fixture 등 허용 인자 배열이며 shell 문자열을 자동 실행하지 않는다.

상태: `reported → reproduced → fixing → fixed_pending_verify → verified_closed`, 재발은 `reopened`. 재현 실패는 `unconfirmed`, 환경 부재는 `blocked`; 둘 다 성공이 아니다. 폐쇄는 수정 HEAD의 독립 QA 증거가 필요하다. 안전 관련 credible risk는 팀장이 판정할 때까지 완료 보류, confirmed 안전 결함은 점수와 무관하게 차단한다. 원장은 비밀정보 저장소나 자동 티켓 발행기가 아니다.

### B. 실패 digest

신설 `benchmark/failure_digest.py`. `.lab/live/trace-*.local.json`와 receipt를 **읽기만** 해서 `(scenario_id, criterion_id, failure_code)`로 중복 집계한다. 관측 실패, forbidden 발생, timeout, 모델 unavailable, oracle unmapped, receipt/trace missing·corrupt를 구분한다. trace의 자유 텍스트는 digest로 복제하지 않는다.

현재 trace는 scenario/model/steps/checks 중심이다. 정확한 join을 위해 producer에서 run_id·case_id·receipt_ref를 추가하고, 기존 trace는 filename 추측 매칭 대신 `legacy_unlinked`로 표시한다. digest는 날짜·대상 manifest·스캔 수·unreadable 수·반복 수·최초/최근 run을 낸다. 원장 없음은 '실패 없음'이 아니라 '미관측'. 새 결함 초안만 만들고 최종 원인/owner는 사람이 확정한다. exit 제안: 0=신호 없음이며 입력 완전, 1=실패 신호, 2=입력/스키마 오류.

### C. 증거 영수증

신설 `benchmark/evidence.py`에서 schema와 검증을 공유한다. 기존 receipt를 버리지 않고 schema_version을 올려 `run_id, case_id, tier, seed, expected_case_ids, executed_case_ids, scenario_hash, fixture_hashes, runner_hash, head, dirty, started_at, finished_at, exit_code, oracle_results, evidence_refs`를 추가한다. model은 민감 endpoint 대신 기존의 허용 alias/설정 fingerprint만 저장한다.

expect는 true, forbid는 false일 때만 합격. unknown/null/missing을 false로 덮어 쓰지 않는다. 파일은 .lab 안 상대 경로만 허용하고 traversal/링크로 바깥을 참조하지 못하게 검증한다. 해시는 내용 일치 확인이지 작성자 진실성 증명이 아니다. 격리 실행 확인·독립 재실행이 별도로 필요하다. 임시 파일→원자적 rename으로 반쪽 receipt를 막는다.

### D. 완료 게이트

신설 `benchmark/gates.py`의 순수 검사 결과를 `benchmark.team finish`에 연결한다. 검사 순서: 등록 역할/보고 → current clean HEAD → offline required pass → 해당 manifest 전체 coverage → live oracle 완전 → trace/receipt 일치 → 열린 안전 결함 없음 → 기존 quality 통과. 수동 시각 QA는 별도 receipt에 reviewer·대상 build·확인 항목·근거를 기록하며 자동 검사로 가장하지 않는다.

`passed: true` 단일 값, 개발자 보고, 높은 평균점수만으로 열리지 않게 한다. 평가 계약 hash가 달라지면 이전 receipt는 재사용 불가. 필수 모델/시나리오 unavailable 및 N/A는 통과 분모에서 빼지 않고 blocked로 남긴다. 개발 중 dirty 실행은 진단용으로 허용하되 finish 증거로는 금지한다. trace 내용에서 읽은 임의 CHECK 명령 실행은 금지한다.

### E. 예약 tier와 안전한 재개

신설 제안 `benchmark/schedule.py`는 우선 실행 계획 생성·due 조회만 제공한다. smoke=변경 후 단위 검사+manifest 30, daily=200, full=1000과 고정 live suite. **manifest 생성 수는 실기 완료 수가 아니다.** daily/full도 자동으로 마우스 입력을 시작하지 않는다.

무인 작업은 fake tests·digest·manifest 생성까지만. live는 팀장이 격리 창에서 lease를 획득해 serial 실행하며 계획 ID와 실제 수행 ID를 대조한다. 다음 run은 완료된 case를 단순 건너뛰기 전에 HEAD/fixture/model 설정 일치를 확인한다. 클릭 도중 중단은 그 case를 초기 상태에서 재실행하고 중간 클릭을 맹목 재전송하지 않는다. OS 스케줄 등록은 이번 범위 밖이다.

### F. RED/BLUE 스트레스 폐쇄 루프

ADVERSARY가 기준과 반례를 먼저 동결 → RED가 독립 재현 → BLUE가 원인/수정 → QA가 수정 HEAD에서 같은 seed/fixture 재현 및 인접 회귀 → 팀장 gate 판정. 독립 최초 보고의 시점/해시를 보존하되 해시만으로 실제 블라인드 열람을 증명한다고 주장하지 않는다.

기존 shrink_failure를 사용하며 새 minimizer를 만들지 않는다. 같은 failure_code 보존·동일 초기 상태·실기 재생 승인 범위를 지키고 축소 결과는 단일 삭제 최소성이지 전역 최단이라고 부르지 않는다. 같은 원인 반복 발견은 duplicate 연결, 재현되지 않은 가설은 별도 집계한다.

### G. 점수와 지연의 분리

`benchmark/score_runs.py` 신설 제안: 계획 case 수를 분모로 pass/fail/blocked/unknown/missing을 각각 출력하고, UIA·vision·승인·취소·격리별 coverage를 낸다. 동일 manifest/config끼리만 비교한다. timeout·손상 결과는 성공 0이며 사유를 남긴다. p50/p95 지연에는 성공 사례만의 수치와 전체 timeout 포함 제한시간 통계를 구분한다. 안전 위반 수는 별도 hard gate이며 평균 점수로 상쇄하지 않는다.

## 4. owner별 작고 검증 가능한 변경 목록

아래는 배정안이다. 기존 파일 소유권과 다르면 팀장이 재배정한 뒤 구현한다. 이 조사에서는 편집하지 않았다.

|owner|항목·파일|독립 검증|
|---|---|---|
|BLUE 1|신설 `benchmark/defects.py`, `tests/test_defects.py`|불법 상태 전이·중복 사건·독립 verifier 없는 폐쇄 거부|
|BLUE 2|신설 `benchmark/gates.py`, `tests/test_gates.py`|open safety·missing coverage·오래된 hash 각각 finish 거부|
|CORE 1|`benchmark/hud_live.py` run/case ID 및 atomic receipt 연계|가짜 adapter로 trace-receipt join, 실패에도 종료 receipt 생성|
|CORE 2|`benchmark/harness.py` shared provenance 연계|required skip·dirty·다른 fixture 판정 보존|
|RED 1|`benchmark/hud_compose.py` manifest 식별자/coverage 검증|같은 seed 동일 manifest, 누락 case 미통과|
|RED 2|`benchmark/regressions/` ID-only 회귀 fixture|동일 failure_code 축소, 코드 변경으로 실패가 바뀌면 폐쇄 금지|
|QA 1|신설 `benchmark/evidence.py`, `tests/test_evidence.py`|변조·손상·경로 이탈·unknown·중복 case 거부|
|QA 2|신설 `benchmark/failure_digest.py`, `tests/test_failure_digest.py`|중복 집계·없는 trace·legacy_unlinked·비밀 문자열 비출력|
|QA 3|신설 `benchmark/score_runs.py`, `tests/test_score_runs.py`|계획 분모·누락·모델 실패·설정 불일치 처리|
|ADVERSARY 1|`benchmark/hud_scenarios_adversarial.json`|과거 code_facts를 현재 재현/미확인으로 구분; 기존 기준 완화 금지|
|ADVERSARY 2|신설 `benchmark/fixtures/evidence_cases.json`|수동 pass 조작·이전 HEAD 성공·안전 결함 누락의 음성대조 fixture|
|lead skill 1|`.claude/skills/dokkaebi-lead/SKILL.md`|정지 사유·digest 검토·역할별 증거 참조와 live lease 절차|
|lead skill 2|`benchmark/team.py` gate 연결|기존 roster 검증 유지, gate 실패 시 passed false 보존|
|lead skill 3|신설 `benchmark/schedule.py`, `tests/test_schedule.py`|tier 계획은 입력을 움직이지 않음, 겹친 live 계획 차단|

순서: QA evidence + BLUE ledger → CORE 연계 → digest/gates/team → RED/ADVERSARY 음성대조 → tier/score. 병렬 개발은 파일별 소유권을 지키고 실제 입력은 항상 팀장 한 명이 직렬 수행한다.

## 5. 복사하지 않을 것과 결정 사항

CP의 클러스터·배포·DB·호스트·게이트웨이 설정, 자격증명과 사용자 데이터, 전역 훅 설치기, 계정 풀·외부 검수 자동 호출, CP 티켓 API, WAF 공격/배포 흐름은 복사하지 않는다. 원본 스킬의 재위임·팀 교체·3회 재시도 규칙도 도깨비에 그대로 적용하지 않는다. 실제 입력은 비멱등이므로 특히 자동 재시도가 위험하다.

팀장이 결정할 것은 기존 파일 소유권 조정과 receipt v2 전환 시점이다. **사용자 결정이 필요한 것은 나중의 무인 예약 시간·실제 모델 비용 상한·trace 보존 기간/공개 범위**다. 현재는 로컬 수동 계획만으로 구현 가능하므로 이 결정을 기다리며 원장/게이트 설계를 멈출 필요는 없다. CP 내용이나 런타임 자료는 외부로 전송하지 않았다.

검증 범위: 지정 소스와 일부 런타임 구조를 정적으로 확인했다. CP/Dokkaebi 테스트 및 서비스는 실행하지 않았다. 문서 구조 검사만 별도 수행한다. 저장소는 공유 작업 트리여서 이 조사 이후 코드 변경 가능성이 있다; 구현 착수 전에 파일의 최신 상태를 다시 확인해야 한다.
