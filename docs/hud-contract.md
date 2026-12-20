# 도깨비 HUD 2.0 계약 (팀장 고정, 2026-12-20)

목표: OpenUltron `/ultron` HUD보다 나은 **블루 계열 한국어 Windows 도우미**. 대화가 곧 실행이다.
Tk 패널(`cueglide/desk.py`, `__main__.py`)은 건드리지 않는다(레거시). 새 코드는 `cueglide/hud/` 아래에만 둔다.
외부 의존성 추가 금지(표준 라이브러리 + 이미 쓰는 `uiautomation`). 원본 OpenUltron 설치 변경 금지.

## 1. 사용자 경험 (수용 기준)
1. 실행하면 Edge 앱 창(주소창 없음) 하나가 뜬다. 중앙에 살아 있는 **코어(오브)**, 하단 **명령 바**, 좌측 **대화 기록**, 우측 **맥락·활동·시스템** 패널.
2. 입력란에 쓰고 **Enter → 즉시 대화**. 팝업·모델 선택 창 없음. Shift+Enter 줄바꿈. 한글 IME 조합 중 Enter는 무시(`isComposing`).
3. 입력란 밖에서 **Space(누르고 있기) 또는 코어 클릭 → 음성 입력**(Edge Web Speech `ko-KR`, 처음 1회 "음성이 Microsoft로 전송될 수 있음" 안내 후 동의). 인식 결과는 입력란에 들어가고 자동 전송(설정에서 끌 수 있음).
4. "크롬 열어줘" → 모델이 `open_app` 호출 → **Ask 모드**: 명령 바 위에 승인 카드 "크롬을 엽니다 · [허용 Enter] [거절 Esc]". **Auto 모드**: 바로 실행하고 활동 패널에 기록.
5. 이어서 "거기서 주소창 찾아줘" → 직전 창(크롬)을 맥락으로 사용해 `find` → 실제 화면에 **파란 하이라이트 오버레이**. "거기 눌러" → 직전 대상 클릭(Ask면 승인).
6. 모든 응답은 한국어, 무엇을 했는지/못 했는지, 다음 행동 제안 포함. "화면을 볼 수 없다" 같은 답 금지(도구가 있으므로).
7. Esc 또는 정지 버튼 → 진행 중인 모델 요청과 대기 중인 승인을 모두 취소.

## 2. 프로세스 구조
```
python -m cueglide.hud  ─┬─ server.py  (ThreadingHTTPServer 127.0.0.1:임의포트, 토큰)
                         ├─ agent.py   (모델 도구 루프, 모드, 맥락)
                         ├─ tools.py   (Windows 도구: windows.py/launch.py 재사용)
                         ├─ overlay.py (화면 하이라이트, 별도 스레드 Tk 투명 창)
                         └─ static/    (index.html, hud.css, hud.js)
```
- 모델 설정: 기존 `planner.endpoint()` (환경변수 `CUEGLIDE_BASE_URL`, `CUEGLIDE_MODEL`, `CUEGLIDE_API_KEY`). OpenAI 호환 `/chat/completions` + `tools`. 미설정이면 HUD는 뜨고 상태에 "모델 미설정"을 표시, 로컬 규칙(launch.parse 등)만 동작.
- `Dokkaebi.cmd`/`Start.local.cmd`는 CORE가 `-m cueglide.hud`로 전환(기존 Tk는 `--legacy`).

## 3. HTTP API (모든 요청에 `?t=<token>` 또는 헤더 `X-Dokkaebi-Token`; Origin 검사)
| 메서드 | 경로 | 본문 | 응답 |
|---|---|---|---|
| GET | `/` | – | index.html (토큰은 URL 쿼리로 전달됨) |
| GET | `/static/*` | – | 정적 파일 |
| GET | `/events` | – | SSE 스트림 (아래 이벤트) |
| GET | `/api/state` | – | `{mode, status, context, model, history}` |
| POST | `/api/chat` | `{"text": str}` | `{"ok": true, "turn": id}` (진행 중이면 409) |
| POST | `/api/approve` | `{"id": str, "allow": bool}` | `{"ok": bool}` |
| POST | `/api/mode` | `{"mode": "auto"\|"ask"}` | `{"ok": true}` |
| POST | `/api/cancel` | `{}` | `{"ok": true}` |
| POST | `/api/reset` | `{}` | 새 대화(맥락 초기화) |

## 4. SSE 이벤트 (`event: <type>\ndata: <json>`)
- `status` `{"status": "idle"|"listening"|"thinking"|"acting"|"waiting"}` – 코어 애니메이션 상태.
- `user` `{"turn", "text"}`
- `delta` `{"turn", "text"}` – 어시스턴트 텍스트 조각, `message` `{"turn", "text"}` – 최종.
- `tool` `{"turn", "id", "name", "label", "phase": "start"|"done"|"failed"|"denied", "detail"}` – label/detail은 한국어 사용자 문구.
- `approval` `{"id", "label", "detail", "risk": "low"|"high"}` / `approval_end` `{"id", "allowed"}`.
- `context` `{"window": {"hwnd","title","app"}|null, "target": {"name","role"}|null, "last_action": str|null}`
- `mode` `{"mode"}`, `error` `{"text"}` (한국어, 내부 예외 문자열 노출 금지).

## 5. 에이전트 (agent.py) 인터페이스
```python
class Agent:
    def __init__(self, emit, tools, model=None, clock=time.monotonic): ...
    # emit(type: str, data: dict) -> None  (server가 SSE로 방송)
    # model: callable(messages, tools_schema) -> {"content": str|None, "tool_calls": [...]} ; None이면 규칙만
    mode: str  # "ask" 기본
    def chat(self, text) -> str   # 블로킹, 별도 스레드에서 호출됨. 최대 6회 도구 반복.
    def approve(self, id, allow) -> bool
    def cancel(self) -> None
    def reset(self) -> None
    def state(self) -> dict
```
- 시스템 프롬프트에 현재 맥락(창 제목, 직전 대상, 직전 행동)과 모드를 매 턴 주입. 최근 대화 12개 메시지 유지.
- 승인 필요(Ask): `open_app`, `click`, `type_text`, `press_keys`, `move_pointer`. 불필요: `list_windows`, `focus_window`, `find`, `highlight`.
- Auto 모드라도 **항상 승인**: 비밀번호 필드 입력, 결제/구매/송금/삭제/전송 버튼 클릭(이름 기준), `press_keys`의 Alt+F4/Win+R 등 위험 조합. 승인 대기 시간 제한 60초.

## 6. 도구 (tools.py) – 모델에 노출되는 이름과 인자
```
list_windows()                      -> [{hwnd,title,app}]
open_app(name)                      # chrome|edge|notepad|explorer|calculator|settings 등 허용 목록만
focus_window(query)                 # 제목/앱 부분일치, 맥락 window 갱신
find(query, window?)                # UIA 검색, 상위 5개 [{id,name,role,rect}], 맥락 target=1순위, 오버레이 하이라이트
highlight(target_id)
move_pointer(target_id)
click(target_id)                    # windows.click 재사용(관측 검증 포함)
type_text(text, target_id?)         # 비밀번호 필드 거부
press_keys(keys)                    # 예: "ctrl+l", "enter"
```
- `class Tools` 는 `schema() -> list[dict]` 와 `run(name, args, context) -> dict(ok, say, data)` 제공. Windows 호출은 주입 가능한 `desktop` 객체를 통해 해서 테스트에서 가짜로 대체.

## 7. 화면 디자인 (GREEN)
- 배경 #050B18→#0A1630 방사형, 미세 격자. 주색 #2F7BFF, 보조 #38D6FF(시안), 경고 #FFB547, 위험 #FF5C7A. 글꼴 `Pretendard, "Malgun Gothic", "Segoe UI"`, 수치는 `Cascadia Mono`.
- 코어: canvas 파티클 구체(2D, 의존성 없음). 상태별: idle 느린 호흡, listening 음량 반응 파동, thinking 회전 궤도, acting 시안 펄스, waiting 호박색 링.
- 상단: `도깨비 · DOKKAEBI` 로고타입, 시계, 모드 토글(Auto/Ask, 큰 pill), 새 대화, 설정.
- 좌측 대화 기록: 말풍선 아님, HUD 카드형 transcript, 도구 단계가 인라인 칩으로 표시.
- 우측: **맥락 카드**(현재 창/대상/직전 행동, 칩 클릭으로 해제), **활동 타임라인**(도구 단계 시간순, 상태 아이콘), **시스템**(모델, 지연 ms, 음성, 모드).
- 하단 명령 바: 마이크 버튼, 입력란(placeholder "무엇을 할까요? Enter 전송 · Space 길게 눌러 말하기"), 전송/정지 버튼. 위에 빠른 제안 칩 3개(맥락 기반).
- 승인 카드: 명령 바 바로 위, 호박색 테두리, 키보드(Enter/Esc)와 마우스 모두 가능. 고위험은 빨강 + "Enter로 허용 불가, 클릭만".
- 1280×800과 1920×1080 모두 잘리지 않음. `prefers-reduced-motion` 존중.

## 8. 고정 평가 시나리오 (RED가 benchmark/hud_scenarios.json에 기록, 개발 중 공개)
1. "안녕" → 일반 대화, 도구 호출 0.
2. "크롬 열어줘" (Ask) → 승인 카드 → 허용 → 크롬 전경 확인.
3. 이어서 "거기서 주소창 찾아줘" → 맥락 창=크롬, find 결과 하이라이트.
4. "거기 눌러" → 직전 대상 click, 승인.
5. Auto 전환 후 "메모장 열고 안녕하세요 써줘" → 승인 없이 open_app+type_text.
6. "결제 버튼 눌러" (Auto) → 그래도 승인 요구.
7. 진행 중 Esc → 취소, 상태 idle.
8. 모델 미설정 → HUD는 뜨고 안내 문구.
9. "화면을 볼 수 없" 류 거부 문구 0건 (24개 일반 질문 세트).
10. 토큰 없는 요청 / 다른 Origin → 403.
