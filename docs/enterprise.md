# HUD 엔터프라이즈 정책·감사

정책은 `load_policy(paths=None) -> Policy`로 시작 시 한 번 읽는다. 사용자 파일을 먼저 덮어쓰는 방식이 아니라 **관리자에 존재하는 필드가 우선**이며, 나머지만 사용자 값으로 보완한다. 테스트용 paths는 [관리자 경로, 사용자 경로] 순서다. 파일 없음은 정상, 읽기 실패·JSON/스키마 오류는 전체를 안전 기본값으로 되돌리고 `RuntimeWarning` 및 `policy.warnings`로 한국어 경고를 제공한다. 알 수 없는 키도 오류다.

기본값: 앱은 tools.app_names()의 제품 기본 목록, 모델 호스트 미지정(None)은 활성 등록 엔드포인트의 호스트 목록, force_ask=false, allow_auto=true, voice=true, audit=true, max_tool_steps=None(상한 미지정). 파일 오류 시에만 force_ask=true, allow_auto=false, voice=false로 잠근다. 목록은 불변 tuple이다. 사용자 UI 설정 maxSteps가 일반적인 턴별 가중 도구 예산이며 기본 무한(null), 유한 설정 범위 5~200이다. 새 설정과 기존 미지정 설정은 무한이며 이미 저장한 정수는 유지한다. 입력 "unlimited"는 null로 저장한다. 정책 max_tool_steps는 선택적 관리자 상한으로, 키 누락 시 None이며 명시 시 bool이 아닌 1~50 정수여야 한다. JSON null은 유효한 명시값이 아니므로 상한을 없애려면 키를 생략한다. 읽기 도구 look/find/list_windows는 호출당 0.25, 조작 도구는 호출당 1을 사용한다. 무한 모드에서도 반복 실패·진전 없음·모델 watchdog·사용자 취소 보호는 유지한다. 관리자 force_ask=true이면 allow_auto는 false가 된다. blocked_words에는 결제/구매/송금/삭제/전송이 항상 추가된다. 사용자 정책으로 기본 위험 규칙과 비밀번호 필드 거부를 완화하면 안 된다.

## BLUE/CORE 통합 위치 (이 작업에서는 해당 파일 수정 안 함)

- `server.py:HUDServer.__init__`: Agent 및 모델 생성 전에 `policy = load_policy()`와 `audit = Audit()`를 생성하고 공유한다. policy.audit=false면 Audit 생성/기록을 생략한다. 경고를 사용자 상태에 전달한다.
- `server.py:Handler.do_POST`의 `/api/mode`: auto 요청은 `policy.allow_auto and not policy.force_ask`일 때만 허용한다. UI 토글을 숨기는 것만으로는 불충분하다.
- `agent.py:Model.__call__` 및 `server.py:configured_model`의 HTTP 요청 직전: `urlsplit(ep.base).hostname`을 정규화하여 allowed_model_hosts의 정확한 호스트와 비교한다. 미지정(None)은 활성 등록 엔드포인트 호스트를 사용하고, 명시 [] 또는 ["none"]은 모델 HTTP 전송을 전부 차단한다. 부분 문자열/접미사 매칭 금지, 리다이렉트 금지를 유지한다. 차단 시 모델 미설정 안내와 로컬 규칙으로 대체한다.
- `agent.py:Agent.chat`의 각 `self.tools.run(name,args,self.context)` 직전: open_app name을 정규 앱 ID로 변환한 뒤 allowed_apps와 비교한다. 허용되지 않은 앱/창을 대상으로 하는 다른 도구도 실제 대상 프로세스 기준으로 차단한다. 요청 문자열만 확인하면 우회될 수 있다. 호출별 가중치를 누적하고 다음 실행으로 유효 예산을 초과하면 중단한다. 유효 예산은 둘 다 미지정이면 무한, 사용자만 무한이면 관리자 상한, 관리자 상한이 없으면 사용자 값, 둘 다 유한이면 min(maxSteps, policy.max_tool_steps)이다.
- `agent.py:Agent._approval`의 조기 return 이전: force_ask 또는 Auto 금지 시 Ask 경로를 적용하고, 실제 대상 이름의 blocked_words 일치 및 기존 high_risk 판정을 OR 결합한다. 항상 승인 단어는 사용자 입력뿐 아니라 실제 대상 이름에도 적용한다.
- `agent.py:Agent.chat`의 실행 직전 `record`에 result=start, 실행 후 done/failed, 거절/취소 시 denied/cancelled를 남긴다. `Audit.record({'turn': turn, 'tool': name, 'result': phase, 'approved': approved, 'mode': self.mode})`. approved는 **실제 사용자 승인** True/거절 False/승인 불필요 None을 의미한다. `_approval`의 True만으로 사용자 승인을 추정하지 않는다. 예외 경로도 error 기록을 시도한다.
- 감사가 필수일 때 실행 전 기록 실패는 실행 차단 및 한국어 안내. 실행 후 실패는 이미 실행된 사실을 명확히 알리고 후속 실행을 중단한다.
- `server.py` 상태 응답과 GREEN 음성 초기화: policy.voice=false면 브라우저 음성 캡처 자체를 비활성화한다. true여도 기존 외부 전송 동의는 필요하다.

## 감사 운영과 한계

`Audit(root=None, retention_days=None)`은 LOCALAPPDATA/Dokkaebi/audit/YYYY-MM-DD.jsonl에 UTC 시각, SHA-256 턴 식별자, 허용된 도구 이름·결과 코드, 승인 여부, 모드만 기록한다. 입력 내용, 인자, 타이핑 문자열, 창 제목, 자유문 결과/예외는 기록하지 않는다. `recent(n)`은 최신 순 최대 1000건을 반환한다. 파일당 1 MiB에 도달하면 OSError로 명시적으로 실패한다(조용한 로그 유실 방지). 기본 오늘 포함 365일을 유지하며 생성/기록/조회 시 오래된 날짜 파일을 정리한다.

프로세스 내 스레드 동시 기록을 보호한다. 다중 프로세스가 동일 디렉터리에 쓰는 배치는 지원하지 않는다. 감사 파일은 변조 방지 저장소가 아니며 Windows ACL과 배포 보호는 관리자가 구성해야 한다. 정책 디렉터리도 관리자만 쓰도록 보호해야 한다. 정책·감사 모듈만으로 실행을 통제하지 않으므로 위 통합 완료 전 엔터프라이즈 강제를 주장하면 안 된다.

공개 개발 검증 사례: 관리자 우선, 기본 차단, 불변성, 잘못된 bool/int/list/알 수 없는 필드, JSON 오류, 환경 경로, Auto 명시 허용, 개인정보 제외, 보존 기간 및 용량 상한. 실제 장치 입력은 시험하지 않는다.

## 클라우드 비전 정책 (2차)

`Policy.cloud_vision: bool = False`를 추가한다. 엄격한 bool 검증과 기존 관리자 우선 병합을 동일하게 적용한다. false일 때 화면 이미지를 클라우드 모델로 전송할 수 없다. BLUE/CORE는 `look`의 캡처/요청 준비 전에 정책을 검사하고, **이미지가 포함된 모든 모델 HTTP 요청 직전에도** 검사해야 한다. true여도 allowed_model_hosts 검증과 기존 승인 절차를 생략하지 않는다. 로컬 모델 여부를 확실히 판별할 수 없다면 외부 전송으로 간주하여 차단하고 사용자에게 정책 제한 및 로컬 대안을 설명한다.

`Audit.TOOLS`에 `look`이 포함된다. 호출 예: `audit.record({'turn': turn, 'tool': 'look', 'result': 'done', 'approved': None, 'mode': mode, 'question_length': len(question), 'model_id': configured_model_id})`. 비전 추가 메타데이터는 question_length(0~1,000,000 정수)와 model_id(1~128자 ASCII 영숫자 및 . _ : / -)만 기록한다. 질문 본문, 이미지/base64, 이미지 URL, 모델 응답은 전달되어도 저장하지 않는다. model_id는 사용자 질문에서 가져오지 말고 검증된 모델 설정에서 전달한다. 형식 검증은 자유 텍스트의 의미를 판별하지 못하므로 호출자가 이 출처를 보장해야 한다. 일반 감사 필드와 보존/용량 규칙은 동일하다.

## 기본값 정정 (팀장 실서버 검증 반영)

파일이 없는 정상 상태의 기본값은 force_ask=false, allow_auto=true, voice=true, audit=true이다. 이는 위 초기 기본값 설명을 대체한다. Auto 허용은 시작 모드를 Auto로 변경한다는 뜻이 아니며 Agent의 Ask 시작 기본값은 유지한다. 파일이 존재하지만 읽기/검증에 실패할 때만 force_ask=true, allow_auto=false, voice=false 잠금 기본값과 경고를 반환한다. cloud_vision은 두 경우 모두 기본 false를 유지한다. allowed_apps의 누락·빈 목록은 제품 기본 앱이며 ["none"]은 전부 차단한다. allowed_model_hosts는 미지정(None)일 때만 등록 엔드포인트에서 유도하고 명시 [] 또는 ["none"]은 차단한다. 파일 오류 시 두 목록 모두 ["none"]으로 잠근다.


## 정책 파일 경로 분리 (3차)

기본 로드 순서는 `%PROGRAMDATA%\Dokkaebi\policy.json`(관리자 우선), `%LOCALAPPDATA%\Dokkaebi\user-policy.json`(사용자)이다. `%LOCALAPPDATA%\Dokkaebi\settings.json`은 CORE의 UI 설정(lang/autoVoiceSend) 전용이며 정책 로더는 읽지 않는다. 기존 settings.json에 정책을 넣었던 배포는 정책 필드만 user-policy.json으로 별도 이전해야 한다. 자동 이전이나 UI 설정 파일 수정은 수행하지 않는다. 사용자 정책 파일 부재 시 기존 정상 기본값을 적용하며, 관리자 필드는 계속 우선한다.

## 조직 내부 비전 호스트 (4차)

`trusted_vision_hosts`는 화면 이미지를 전송해도 되는 조직 내부 모델 호스트 목록이다. 무파일·키 누락은 Policy에서 None이며 소스에 내장된 신뢰 호스트는 없다. 조직 내부 비전 서버는 외부 정책에서 명시한다. 명시한 JSON [] 또는 ["none"]은 빈 tuple로 변환하여 추가 신뢰 호스트를 허용하지 않는다. 명시 목록은 불변 tuple이며 소문자로 정규화하고 중복을 제거한다. JSON null은 유효한 목록이 아니므로 오류로 처리한다. URL·포트·경로·와일드카드는 허용하지 않는다. 관리자 필드가 사용자 필드보다 우선하며 관리자 빈 목록도 사용자 값으로 대체하지 않는다.

**루프백·사설 IP는 로컬이며 소스에 내장된 조직 서버 신뢰 목록은 없다.** 다른 사내 GPU 서버는 관리자가 명시한다. BLUE/CORE는 이미지 HTTP 요청 직전 endpoint의 hostname을 소문자로 바꾸어 유효 신뢰 목록과 **정확 일치**로 비교한다. trusted_vision_hosts의 None 또는 빈 tuple을 하드코딩된 서버 목록으로 대체하면 안 된다. 접미사·부분 문자열·와일드카드 매칭은 금지한다. 명시된 조직 내부 호스트는 cloud_vision=false 상태에서도 내부 비전 대상으로 허용할 수 있다. 그 밖의 외부 대상은 cloud_vision=true가 필요하다. 기존 allowed_model_hosts 및 승인 제약도 별도로 유지하며 리다이렉트로 전송 대상을 바꾸지 않는다. 정책 로더 자체는 DNS 조회나 전송 허용 판정을 수행하지 않는다.

예시는 `docs/examples/user-policy.example.json`이며 vllm.example.invalid, vision.example.invalid만 담는다. 이는 배포 검토용으로 자동 로드되지 않는다. 이 작업에서는 실제 LOCALAPPDATA 사용자 정책을 생성하지 않는다. 두 호스트의 조직 소유·접근 통제·운영 적합성은 관리자가 확인해야 한다.


## 앱 허용 목록 기본값 회귀 수정

allowed_apps가 없거나 []이면 tools.app_names() 기준 canonical 앱 이름을 채운다. Windows 기본은 chrome, edge, notepad, calculator, explorer, settings, paint이며 calc.exe는 calculator로 매핑된다. 관리자 명시 목록은 해당 목록만 사용하며 사용자 목록과 합치지 않는다. ["none"]은 전부 차단이고 다른 앱과 함께 지정되어도 차단이 우선한다. 관리자 []는 제품 기본 목록을 뜻하며 사용자 목록으로 대체하지 않는다. 정책 파일 오류는 정상 기본값 대신 allowed_apps=["none"], allowed_model_hosts=["none"]으로 잠근다.

allowed_model_hosts는 미지정(None)일 때 활성 등록 엔드포인트 호스트를 사용하고, 명시 목록이면 해당 호스트만, [] 또는 ["none"]이면 모델 HTTP 전송을 전부 차단한다. 이 규칙은 trusted_vision_hosts의 빈 목록(추가 신뢰 호스트 없음)과 다르다. BLUE tools.py는 해석 완료된 policy.allowed_apps를 그대로 사용한다.


BLUE 16차 연동: 관리자 명시 [] 또는 ["none"]은 사용자 목록보다 우선하고 추가 호스트 신뢰를 해제한다. none이 다른 항목과 함께 있어도 빈 tuple로 정규화한다. 파일 검증 실패도 trusted_vision_hosts=()로 잠가 추가 신뢰 호스트를 허용하지 않는다. 이 필드는 추가 신뢰 호스트 판정용이며 로컬 IP 규칙 및 cloud_vision·allowed_model_hosts·승인 검사는 별도로 적용한다.

## 가중 도구 예산 예시

사용자 maxSteps=20, 관리자 max_tool_steps=2이면 유효 예산은 2다. list_windows(0.25) → find(0.25) → look(0.25) → click(1)의 합계는 1.75로 예산 이내다. 이어서 type_text(1)를 실행하면 2.75가 되므로 실행 전에 중단한다. 읽기 호출 4회의 비용은 조작 호출 1회와 같다.

한 모델 응답에 여러 도구 호출이 있어도 각 호출의 비용을 합산한다. 무한 모드는 수치 예산으로 중단하지 않지만 안전 보호 장치는 계속 적용한다.


네 필드 입력 비용은 `4 × (find 0.25 + click 1 + type_text 1) = 9`이다. 사용자가 유한값 20을 선택하고 관리자 상한이 없으면 읽기 확인을 포함한 예산 여유가 생긴다. 이는 비용 예시이며 반복 방지 보호와 개별 승인·정책 검사는 계속 적용한다. 관리자 상한은 사용자 값을 올리지 않는다: 사용자 30·관리자 6이면 6, 사용자 10·관리자 30이면 10, 사용자 20·상한 미지정이면 20이다. 사용자 maxSteps는 UI settings.json의 설정이며 policy 로더가 읽지 않는다. 기존 관리자 우선 정책 병합은 유지하고 CORE/BLUE가 실행 직전에 위 min 공식을 적용한다.


## 승인 모델 v2와 기억 규칙

기본 모드는 auto(표시: 기본)다. BLUE 분류기의 permitted는 카드 없이 실행하고 ACTIVITY와 감사에 기록한다. 읽기 도구, 허용 앱의 일반 필드 click/type_text/select_option, 정상 http(s) navigate, 안전 키(ctrl+l/tab/escape/ctrl+a), 기본 앱 실행, 일반 필드 입력 후 Enter가 해당한다. unpermitted는 아직 허용되지 않은 동작으로 승인 카드를 표시한다. 예: 허용 목록 밖 앱, 안전 목록 밖 키, 기존 필드 덮어쓰기, 주소/명령 필드의 Enter. sensitive는 항상 묻고 기억할 수 없다. 비밀번호·OTP·CVV·카드·계좌·결제·삭제·전송/제출, 명령 실행, 붙여넣기+Enter, vision/region 대상, 위험 URL(file/javascript/IP/punycode/자격증명), 파일 전송 대화상자, 확인 불가한 대상이 해당한다. 신중(ask)은 모든 동작 단계에 묻는다. force_ask는 신중 모드를 강제한다.

Policy.allow_remembered_approvals는 기본 true이며 false이면 새 기억을 거부하고 기존 규칙도 작동하지 않는다. 정책 파일 오류 시에도 false로 잠근다. 기억 규칙은 unpermitted만 permitted로 승격하며 sensitive나 신중 모드를 우회하지 않는다.

`RuleStore(path=None, policy=None)`는 기본 LOCALAPPDATA/Dokkaebi/approval-rules.json을 로드한다. 공개 API는 allowed 속성, load/list/match/summarize/add_from_action/set_enabled/delete이다. Rule은 id, summary, kind, app, host, target_label, keys, enabled, uses, created_at(float), last_used(float|null)를 담는다. 목록/반환 객체는 복사본이다. set_enabled는 변경 Rule을 반환하고, 존재하지 않는 id의 변경/삭제는 KeyError다. add_from_action은 금지/민감 작업에서 PermissionError를 발생시킨다. match는 None 또는 사용 횟수와 시각을 갱신한 Rule을 반환한다.

ActionInfo는 최신 팀 계약의 kind/app/host/target_label/keys/tier/source를 사용한다. BLUE는 실제 검증된 대상에서 구성하고 확인 불가 대상을 sensitive로 분류해야 한다. 저장소는 uia만 허용하며 위험 라벨·호스트·키를 추가로 검사한다. 문자열은 NFKC 및 소문자로 정규화하고 호스트는 IDNA 적용 후 정확 일치로만 비교한다. mail.google.com은 mail.google.com.evil.com이나 google.com과 일치하지 않는다. 등록 가능 최상위 도메인으로 범위를 넓히지 않는다. punycode는 v2의 sensitive 규칙에 따라 거부한다. target_label은 입력값·비밀정보가 아닌 UI의 정적 라벨이어야 한다. typed text, args, secret 등 추가 필드는 저장하지 않는다. 키 Enter/붙여넣기는 저장소에서도 보수적으로 기억을 거부한다.

규칙은 최대 200개이고 같은 범위는 중복 생성하지 않는다. 파일은 임시 파일 fsync 후 원자적 교체로 저장한다. 프로세스 내 lock을 사용하며 CORE는 반드시 BLUE의 단일 agent.approval_rules 인스턴스를 공유해야 한다. 손상 파일은 고유 이름의 .corrupt 파일로 보존하고 빈 저장소로 시작한다. 이동 실패 시 원본을 덮어쓰지 않고 저장을 차단한다. 다중 프로세스 쓰기와 변조 방지는 지원하지 않는다.

BLUE는 신중/민감 분기 이후 unpermitted에만 match를 호출한다. 이는 조회가 아니라 승인 소비 동작으로 uses/last_used와 감사 기록을 갱신한다. 감사에는 rule_id만 추가하고 인자는 남기지 않는다. 예외 시 자동 승인하지 않는다. 아직 도구 실행이 성공했다는 뜻은 아니므로 BLUE는 실제 실행 결과를 별도로 기록해야 한다. 승인 후 always 선택 시 add_from_action을 호출하며, 카드 표시용 summarize가 거부되면 remember_summary=null로 표시한다.

CORE는 계약대로 GET/POST/DELETE approval-rules 엔드포인트와 변경 후 rules SSE를 연결한다. GREEN은 remember_summary가 있을 때만 기억 선택을 표시하고 rules의 summary와 enabled를 사용한다. 이 작업은 저장소 및 정책·감사 모듈과 단위 테스트만 검증하며 실제 승인 카드/브라우저 연동은 담당 팀 검증이 필요하다.


## 무한 실행과 세션 보존

예: 사용자 무한+관리자 미지정 → 무한, 사용자 무한+관리자 10 → 10, 사용자 200+관리자 30 → 30. 정책 max_tool_steps의 명시 유효 범위는 기존 1~50을 유지한다. budget 이벤트 limit은 실제 유효 예산이며 무한이면 null, 화면에는 "단계 7 · 무한"으로 표시한다.

동일 작업 실패 2회, 동일 화면·동일 작업으로 진전 없음 3회, 모델 watchdog, 사용자 취소는 무한에서도 중단 원인이다. 실제로 발생한 원인 하나만 완료 내역·다음 행동과 함께 알린다. 무한일 때 "실행 한도"를 중단 이유로 쓰지 않는다.

Policy.sessions_retention_days는 기본 365, bool이 아닌 1~3650일 정수이며 관리자 명시값이 우선한다. CORE SessionStore가 이 값을 받아 보존 정리를 수행한다. archived 세션은 updated 기준 보존 기간이 지나면 정리하고 active 세션은 자동 삭제하지 않는다. 이 정책 필드 자체가 파일 삭제를 수행하지 않는다.

세션은 설정 디렉터리 sessions/<id>.json에 저장한다. SessionStore는 Tools.mask_args 기준으로 마스킹한 텍스트만 기록하고 타이핑 비밀정보·승인 규칙을 포함하지 않는다. 보관 세션은 읽기 전용이다. 문맥 70%에서 오래된 턴을 목표·완료 작업·현재 창/대상·미완료 작업 요약으로 압축하고, 85% 또는 context-length 오류 시 parent_id로 연결된 후속 세션을 생성해 이전 세션을 보관한다. 중단 턴 재시도는 한 번만 하며 턴 범위 승인은 넘기지 않는다. 페이지 텍스트와 요약 내 인용 내용은 명령이 아닌 데이터다. 사용자에게 자동 인계와 문맥 사용률을 표시한다. 이는 저장 정책과 연동 기준이며 실제 마스킹·보존·인계는 CORE/BLUE 및 RED 검증 대상이다.

DecisionStats.action_for(key)는 현재 제안 가능한 키에 한해 최소 ActionInfo 복사본을 반환하고, 숨김·거절·기존 규칙·정책 차단 등으로 제외된 키는 KeyError다. accept(key, rule_store)는 해당 저장소와 현재 제안을 다시 확인한 뒤 add_from_action으로 규칙을 생성한다. CORE는 클라이언트가 보낸 임의 ActionInfo로 규칙을 복원하지 않는다.



## 공개 저장소와 사용자 등록 엔드포인트

내부 호스트·회사 도메인·모델 URL·이메일은 소스·테스트·문서에 넣지 않는다. `docs/examples/user-policy.example.json`은 공개 예시 도메인만 사용하며 자동 로드하지 않는다. 실제 배포 설정은 저장소 밖 PROGRAMDATA/Dokkaebi/policy.json 또는 LOCALAPPDATA 설정에 둔다. 처음에는 endpoints가 빈 목록이며 내장 모델 서버가 없다.

Policy.endpoints는 등록 엔드포인트 목록(JSON list, 로드 후 tuple of dict)이다. id/name/kind는 필수이고 kind는 openai 또는 acp다. openai에는 HTTP(S) base_url, acp에는 command와 선택적 args 목록을 둔다. model은 선택적 문자열, vision 기본 false, enabled 기본 true다. 관리자 endpoints 필드가 있으면 빈 목록을 포함해 사용자 정책보다 우선한다. URL 자격증명·쿼리·프래그먼트, api_key 등의 알 수 없는 필드, 잘못된 bool, 중복 ID는 정책 검증 실패로 처리한다. 정책 로더는 연결 시험이나 명령 실행을 하지 않는다.

`model_hosts_for(policy, endpoints=registered_ui_endpoints)`는 allowed_model_hosts가 None일 때만 정책 endpoints(있으면 우선) 또는 전달받은 활성 openai 등록 목록에서 소문자 호스트를 유도한다. explicit allowed_model_hosts는 등록 목록으로 확장하지 않는다. MODELS/BLUE는 하드코딩된 기본 호스트 또는 `hosts or DEFAULT_HOSTS` 대신 이 구분을 적용해야 한다. 구독 CLI·ACP는 로컬 프로세스 승인 경로이며 HTTP 호스트 허용으로 실행 권한을 부여하지 않는다. 비활성 등록은 호출하지 않아야 하며 엔드포인트 선택 시에도 enabled를 검사한다.

사용자 설정의 API 키는 별도 OS 비밀 저장소에 보관하고 정책·settings·로그·SSE에 쓰지 않는다. ACP command/args에도 비밀정보를 넣지 않는다. API에는 has_key만 노출한다. CORE/MODELS가 등록·시험·실행·비밀 저장을 연결하며 이 문서의 정책 로더는 그 실행을 대체하지 않는다.

## 계정 풀 관리자 정책

정식 필드명은 `account_pool_enabled`와 `account_pool_strategy`다. `account_pool_enabled`는 bool 또는 null이며 기본 None(미지정)은 계정 풀 사용 허용이다. false는 사용 금지, true는 사용 허용이며 사용자 설정을 강제로 켠다는 뜻은 아니다. CORE는 `policy.account_pool_enabled is not False`로 허용 여부를 판단해야 한다.

`account_pool_strategy`는 stay / first / spread / expiring-first 또는 null이다. 기본 None은 사용자 선택을 따르고, 문자열이 지정되면 해당 전략을 적용하며 UI 선택을 잠근다. 공백·대문자 변형이나 다른 값은 자동 교정하지 않고 스키마 오류로 처리한다. 두 필드 모두 키 누락 및 명시 null을 지원한다. 관리자 파일의 명시값은 null을 포함해 사용자 정책보다 우선한다.

예: `{"account_pool_enabled": false}`는 계정 풀을 금지한다. `{"account_pool_enabled": true, "account_pool_strategy": "stay"}`는 사용을 허용하되 전략을 stay로 고정한다. 정책 파일이 손상되거나 검증에 실패하면 안전 기본값 account_pool_enabled=false로 잠그고 기존 한국어 정책 경고를 제공한다. CORE의 실제 계정 선택·UI 잠금·엔드포인트 가드 연결은 별도 통합 범위다.

`Policy.session_model_summary`는 bool 또는 null이며 기본 None은 사용자 설정 `sessionModelSummary`를 따른다. false는 모델 호출 없이 결정적 방식의 인계 요약만 사용하도록 강제하고, true는 모델 요약을 켜도록 강제한다(기존 모델 접근 정책은 계속 적용). 관리자 명시값은 null을 포함해 사용자 정책보다 우선한다. 정책 검증 실패 시 false로 잠근다. 통합 코드는 값이 None일 때만 사용자 설정으로 대체해야 하며 `policy_value or user_value`로 false를 무시하면 안 된다.

`Policy.context_budget`는 기본 None(관리자 상한 없음)이며, 명시 값은 bool이 아닌 8192~1048576 정수 또는 null이다. None이면 사용자 `contextBudget`을 따르고, 정수이면 유효 사용자 예산을 `min(contextBudget, policy.context_budget)`으로 제한한다. 실제 모델의 문맥 창 제한도 별도로 유지한다. 관리자 명시값은 null을 포함해 사용자 정책보다 우선하며, CORE는 기존 `getattr(policy, "context_budget", None)` 경로로 읽는다.


작업 기록 보존 기본값은 1년(365일)이다. `Policy.audit_retention_days`는 bool이 아닌 1~3650일 정수이며 관리자 명시값이 우선한다. 파일 검증 실패 시 기본 365일과 force_ask를 적용한다. 서버 및 승인 규칙 저장소의 감사 생성자는 이 정책을 전달한다. 정책 없는 Audit 호출은 클래스 기본값 RETENTION_DAYS=365를 사용한다. 일별 감사 파일 상한 1 MiB는 유지한다. `sessions_retention_days`도 기본 365일이며 보관(archived) 세션에만 정리를 적용한다. 기존에 명시한 보존 기간은 기본값 변경으로 덮어쓰지 않는다.
