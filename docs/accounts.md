# 도깨비 구독 계정 풀

Claude Code와 Codex CLI에 같은 제공자의 구독 계정을 여러 개 등록하고 대화별로 선택한다. bb Account Pooler(MIT)의 동작을 참고해 Python으로 구현했다. [출처와 범위](THIRD_PARTY.md).

## 로그인과 복구

1. 계정마다 별도 로컬 설정 폴더의 절대 경로를 준비한다. 기본 로그인 폴더와 다른 계정의 폴더를 공유하지 않는다. 별칭과 요금제에는 비밀값을 넣지 않는다.
2. `login_command`가 반환한 명령에서 경로를 확인한 뒤 직접 터미널에서 실행한다. Windows에서는 PowerShell을 사용한다. Claude는 `CLAUDE_CONFIG_DIR`을 지정한 `claude auth login`, Codex는 `CODEX_HOME`을 지정한 `codex login`이다. 인증은 CLI에서 완료한다.
3. 인증 오류가 나면 계정이 비활성화되고 `needs_login`이 표시된다. 다시 로그인한 뒤 직접 활성화한다. 풀은 실제 로그인 성공이나 계정 소유자를 조회하지 않는다.
4. 계정을 삭제해도 설정 폴더와 CLI 로그인은 유지된다. 별도 로그아웃이 필요하면 해당 폴더를 지정한 CLI에서 처리한다.

HUD 설정 폴더의 `accounts.json`에 계정 정보, 활성화·재로그인 상태, 선택 전략과 전환 기준을 저장한다. 임시 파일을 쓴 뒤 교체하며 손상된 파일은 `accounts.json.corrupt-<무작위 값>`으로 격리하고 빈 풀로 시작한다. 계정 목록이 갑자기 비었다면 격리 파일을 확인한다. CLI 인증 파일은 열거나 복사하지 않는다. 폴더 경로와 별칭도 개인 정보일 수 있어 공개하지 않는다.

## 어떤 계정이 선택되는가

제공자별 우선순위 숫자가 작을수록 앞선다. 같은 제공자와 세션 ID의 요청은 실패, 비활성화, 삭제 전까지 같은 계정을 사용한다. 순서를 바꾸거나 기준을 넘어도 유지한다. 새 대화와 전환에는 다음 전략을 적용한다.

| 전략 | 선택 방법 |
| --- | --- |
| stay (기본) | 현재 계정부터 순서대로 순환한다. 앞선 계정이 회복돼도 자동 복귀하지 않는다. |
| first | 매번 목록 첫 번째부터 찾는다. |
| spread | 지난 1시간에 새로 배정된 대화 수가 가장 적은 계정부터 고른다. 동률이면 주간 잔여 비율을 초기화까지 남은 시간으로 나눈 값이 큰 계정을 선호한다. |
| expiring-first | 가장 긴 관측 구간(7일 우선, 없으면 5시간)의 초기화가 가장 가까운 계정부터 고른다. 시각 미상은 뒤로 보낸다. |

최종 동률은 목록 순서를 따른다. 서버·연결 오류는 `server_error`로 기록한다. stay에서는 다음 순서로 이동하고 다른 전략에서는 60초간 마지막 후보로 둔다. 다른 후보가 없으면 다시 사용할 수 있다.

전환 기준 `switch_threshold`는 0 초과 1 이하이며 도깨비 기본값은 0.9다. 5시간·7일 중 하나라도 90% 이상이면 새 대화는 다른 계정을 우선한다. 사용량 미상은 기준 초과로 간주하지 않는다. 모두 기준 이상이어도 사용할 수 있다. 100% 표시만으로 소진 처리하지 않는다.

제공자가 요청을 거절해 `rate_limited` 또는 `exhausted`가 기록되면 초기화까지 제외한다. 오류 JSON의 `resets_at`, `reset_at`, UTC 오프셋이 있는 ISO 시각, Unix 초·밀리초, `Retry-After: 120`, `try again in 2 minutes` 등 일부 표현을 인식한다. 판단할 수 없으면 60초 뒤 재시도한다. CLI 버전·언어에 따라 인식이 제한되며 사용량을 제공하지 않으면 미상으로 표시한다. CLI 원문을 저장하지 않는다.

## 호출 규약과 한계

HUD 하나에서 `AccountPool(settings_path.parent)` 한 인스턴스를 공유한다. 동일 제공자·세션 요청은 직렬화하고 안정적인 세션 ID를 전달한다. 빈 ID는 고정하지 않는다. 여러 프로세스의 동시 설정 변경은 지원하지 않는다. 재시작하면 고정, 최근 배정 수, 사용량과 일시적인 대기 상태는 초기화된다.

- 요청 시작 시 `select(provider, session_id)`를 한 번 호출한다. 반환된 사전의 `config_dir`을 해당 CLI 자식 프로세스 환경에만 적용한다. 미등록이면 기존 설정을 사용한다. `has_accounts(provider)`가 참인데 결과가 없으면 기본 계정으로 우회하지 않고 기존 모델 대체 규칙을 따른다.
- CLI 호출마다 `record(account_id, outcome, windows=None)`로 결과를 기록한다. 성공은 `ok`, 인증 실패는 `auth_error`다. 사용량 예시는 `{"5h":{"used_percent":35,"reset_at":1800000000}}`이다.
- 제한·소진 시에만 `failover(provider, session_id, failed_account)`로 다른 계정 한 개를 시도한다. 재시도 결과도 기록한다. 후보가 없거나 재시도가 실패하면 기존 모델 대체 규칙을 따른다.

## CORE·GREEN 연동 제안

아래는 로컬 HUD 연동 제안이다. 실제 제공 경로는 서버 구현을 확인한다. 기존 인증·요청 출처 검사를 적용하고 경로와 CLI 원문은 이벤트와 로그에 싣지 않는다.

| 요청 | 동작 |
| --- | --- |
| GET /api/accounts | 전략, 전환 기준, 정렬된 계정과 관측 상태 조회 |
| POST /api/accounts | provider, label, config_dir, 선택적 plan·enabled·priority 등록 |
| PATCH /api/accounts/{id} | label, plan, enabled, priority 변경 |
| DELETE /api/accounts/{id} | 등록 해제 |
| POST /api/accounts/{id}/login | 사용자가 실행할 명령만 반환 |
| POST /api/accounts/reorder | provider 및 해당 제공자의 모든 ID를 순서대로 전달 |
| PATCH /api/accounts | strategy, switch_threshold 변경 |

SSE `accounts`는 변경 시 계정 ID, 별칭, 제공자, 순서, 활성·재로그인 여부, 결과, 재시도 시각과 5h·7d 사용량을 전달한다. 시각은 Unix 초이며 누락된 구간과 null은 미상이다.
