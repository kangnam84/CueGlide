# 화면 영역 드래그 선택 (region)

사용자가 마우스로 화면의 일부를 끌어서 고르고, 그 영역을 두고 대화한다("이거 뭐야?", "여기 눌러").
구현은 `cueglide/hud/region.py`, 테스트는 `tests/test_hud_region.py`에 있다. 이 문서는 CORE·BLUE·GREEN이 연동할 때 따를 인터페이스 제안이다. 고정 계약(`docs/hud-contract.md`)에 반영할지는 팀장이 정한다.

## 1. 파이썬 API (구현됨)
```python
from cueglide.hud.region import RegionSelector, select_region, cancel_region

sel = RegionSelector(overlay=overlay)    # overlay: overlay.Overlay (선택)
rect = sel.select(timeout=30)            # 블로킹. (l, t, r, b) | None
sel.last_reason  # "selected" | "click" | "cancel" | "timeout" | "busy" | "error"
sel.cancel()     # 어느 스레드에서든 호출 가능 (/api/cancel, HUD Esc)
sel.busy         # 선택 진행 중이면 True. 동시에 두 번째 select는 즉시 None("busy")
```
- 좌표는 물리 픽셀이고 가상 데스크톱 기준이다. 모니터가 왼쪽이나 위쪽에 있으면 음수 좌표가 나온다. `overlay.show`와 UIA rect가 같은 체계를 쓴다.
- 화면 구성:
  - 모든 모니터를 #030814 35% 막이 덮고, 커서는 십자 모양이다.
  - 드래그하는 동안 파란 글로우 사각형과 `W × H` 라벨(Cascadia Mono)이 따라온다.
  - 주 모니터 상단에 "드래그해서 영역 선택 · 놓으면 확정 · Esc/우클릭 취소" 안내 pill이 뜬다.
- 확정과 취소:
  - 왼쪽 버튼을 놓으면 확정된다.
  - **우클릭**은 언제나 취소다. **Esc**는 막이 키보드 포커스를 얻었을 때만 동작한다(아래 주의).
  - 가로나 세로가 8px 미만이면 클릭으로 보고, 그 점을 중심으로 40×40 영역을 만든다. 화면 경계 안으로 밀어 넣는다. 이때 reason은 `"click"`이다.
- 끝나면 막을 닫고 **선택 전 전경 창을 복원**한다. `overlay`가 주어졌으면 `overlay.show(rect, "도깨비 · 선택 영역", "find")`로 8초간 표시한다.
- 실패하면(Tk 없음 등) None을 돌려주고 `error`에 예외 이름만 남긴다. 내부 메시지는 노출하지 않는다.

## 2. CORE: HTTP와 SSE
| 메서드 | 경로 | 본문 | 응답 |
|---|---|---|---|
| POST | `/api/region` | `{"timeout"?: 30}` | `{"ok": true, "rect": [l,t,r,b], "reason": "selected"\|"click", "window": {...}\|null}` 또는 `{"ok": false, "reason": "cancel"\|"timeout"\|"busy"\|"error"}` |

- 요청 스레드에서 `select()`를 블로킹 호출해도 된다(ThreadingHTTPServer). 이미 진행 중이면 `busy`를 돌려준다. 409는 쓰지 않는다.
- `/api/cancel`은 `selector.cancel()`도 호출해야 한다. 막은 Edge HUD에서 시작되므로, `SetForegroundWindow`가 막히면 Esc가 HUD로 간다. HUD의 Esc 처리기가 `/api/cancel`을 부르므로 그쪽에서 취소된다.
- 진행 상태 SSE:
  - `status` `{"status":"selecting"}`. 이 값은 계약 상태 목록에 **추가를 제안**한다. 코어는 waiting과 비슷하게 시안 링을 보여 주면 된다.
  - 끝나면 `region` `{"rect":[l,t,r,b]|null, "reason", "window":{"hwnd","title","app"}|null}`을 보낸다.
- `window`는 **막이 닫힌 뒤** rect 중심에서 `WindowFromPoint` → `GetAncestor(GA_ROOT)`로 구한다. 막이 열려 있을 때 구하면 막 자신이 잡힌다. HUD 자기 창이면 null로 둔다.

## 3. BLUE: 맥락과 에이전트
- 맥락에 `region` 필드를 추가한다: `{"rect":[l,t,r,b], "hwnd", "title", "app", "at": 단조시각}`. `context` SSE에도 같은 구조를 싣는다.
- 지시어 연결: "이거 / 여기 / 이 부분 / 저기 / 방금 고른 곳"은 **region이 있으면 region을 가리킨다**. region이 없을 때만 기존 target을 쓴다.
- 비전: `vision.describe` / `vision.locate`는 **rect로 자른 화면**만 모델에 보낸다. 전체 화면 대신 자른 영역만 보내면 개인정보 노출과 토큰이 모두 줄어든다. 크롭은 GDI BitBlt로 rect만 캡처한다. 이때 하이라이트 오버레이가 찍히지 않도록 캡처 전에 `overlay.hide(); overlay.flush()`를 부른다.
- 행동 대상: `click` / `type_text`의 대상 후보로 region 중심을 쓸 수 있다. 다만 **항상 승인**(Auto 모드 포함)을 받는다. 승인 카드 문구: "선택 영역 가운데를 클릭합니다 (x, y)".
  - 먼저 region 안을 UIA로 `find`한다. 요소가 있으면 그 요소를 대상으로 삼고, 없을 때만 중심 좌표로 대신한다.
- 수명: 새 대화(`/api/reset`), 맥락 칩 해제, 다른 region 선택 시 교체된다. **선택 후 5분**이 지나면 region은 만료된다. 만료된 region은 맥락에서 빠지고, 지시어는 더 이상 region을 가리키지 않는다. 사용자에게 "선택이 만료되었습니다. 다시 선택해 주세요"라고 안내한다.
- 비전 대상 ID 수명: `vision.locate` 등이 region 크롭에서 돌려준 대상 ID는 **발급 후 30초** 동안만 유효하다. 만료된 ID로 `click`/`type_text`를 요청하면 거부하고 다시 찾게 한다. 화면이 바뀌었을 수 있기 때문이다.
- 시스템 프롬프트에 `선택 영역: 크롬 · (l,t)-(r,b) · 400×200`을 한 줄 넣는다.

## 4. GREEN: 화면
- 명령 바 툴바에 **'영역 선택' 버튼**(아이콘: 점선 사각형 + 십자)을 둔다. 단축키는 **Ctrl+Shift+S**이고, 입력란 안에서도 동작한다. 누르면 `POST /api/region`을 보낸다.
- 선택하는 동안 명령 바 위에 작은 안내를 띄운다: "화면에서 드래그하세요 · Esc 취소". 이 상태에서 HUD에서 누른 Esc는 `/api/cancel`을 보낸다.
- 결과가 오면:
  - 맥락 카드에 **"선택 영역" 칩**을 단다. 표시는 `크롬 · 400×200`이고, 툴팁에 좌표를 보여 준다. 칩을 클릭하면 해제된다.
  - 썸네일이 필요하면 CORE가 `/api/region/thumb?t=` (PNG, 최대 240px)를 제공한다. 이것은 추가 엔드포인트 제안이다. 없으면 좌표 칩만 쓴다.
  - 입력란에 포커스를 돌려주고, 제안 칩을 영역용으로 바꾼다: "이거 뭐야?", "여기 눌러", "이 내용 요약해줘".
- reason별 알림:
  - `click`: "작은 영역(40×40)으로 선택했습니다"
  - `cancel` / `timeout`: "영역 선택을 취소했습니다"
  - `busy`: 무시한다.

## 5. 주의와 한계
- 막은 입력을 받아야 하므로 선택하는 동안 전경을 가져간다. 끝나면 이전 창을 복원한다(실측으로 확인함).
- Windows 전경 잠금 때문에 막이 키보드 포커스를 못 얻으면 첫 클릭 전에는 Esc가 막으로 가지 않는다. 그래서 우클릭 취소와 HUD Esc → `/api/cancel` 경로를 둘 다 둔다.
- HUD 창도 막 아래에 있으므로 함께 선택될 수 있다. HUD 위를 선택하면 `window`를 null로 두는 것이 CORE의 책임이다.
- 모니터마다 배율이 다른 혼합 DPI 환경에서는 막 전체를 하나의 Tk 창으로 그리기 때문에, 라벨 글자 크기에 주 모니터 배율을 쓴다. 좌표 정확도와는 무관하다.
