# 도깨비 HUD 크로스플랫폼 설계 (Windows + macOS)

> 상태: Windows = 기존 구현(실기 검증됨). **macOS = 코드와 가짜 객체 단위 테스트만 있음, Mac 실기 미검증.**

## 왜 "설치형"만으로는 맥에서 안 되는가
설치 프로그램은 파이썬·HUD 화면(Edge/브라우저 HTML)·모델 연결을 묶어 줄 뿐이다. 도깨비의 핵심인
**창 찾기 · 화면 대상 읽기 · 클릭 · 입력 · 캡처 · 하이라이트**는 운영체제 API를 직접 쓴다.

| 계층 | Windows | macOS |
|---|---|---|
| 창 목록 | Win32 EnumWindows | Quartz `CGWindowListCopyWindowInfo` |
| 화면 대상 트리 | UI Automation (`uiautomation`) | Accessibility `AXUIElement` |
| 클릭/포인터 | `SendInput`, `SetCursorPos` | `AXPress` 우선, 없으면 `CGEventPost` |
| 문자 입력 | UIA ValuePattern / `SendInput` UNICODE | `AXValue` 설정 / `CGEventKeyboardSetUnicodeString` |
| 캡처 | `PrintWindow`/BitBlt | `CGWindowListCreateImage` (14+ 는 ScreenCaptureKit 권장) |
| 앱 실행 | `subprocess` 경로·`ms-settings:` | `/usr/bin/open -b <bundle id>` |
| 오버레이 | Tk 투명·클릭 통과 창(별도 스레드) | NSPanel `ignoresMouseEvents` (메인 스레드 필요) |

그래서 HUD·에이전트·서버는 그대로 두고 **화면 제어 계층만 플랫폼별로 갈아끼운다.**

## 구조
```
cueglide/hud/platform/
  base.py     Desktop / Overlay / RegionSelector 프로토콜, 키 매핑, 권한 문구, 기능 매트릭스
  macos.py    MacDesktop(pyobjc, 지연 임포트) + MacOverlay(좌표 변환) + MacApi(실제 바인딩)
  __init__.py get_desktop() / get_overlay() / capabilities(), WindowsDesktop 어댑터
```
사용(제안, 통합은 소유 팀이):
```python
from cueglide.hud.platform import get_desktop, get_overlay
tools = Tools(desktop=get_desktop(), overlay=get_overlay())
```
`get_desktop()`은 `sys.platform`으로 고른다. Windows → `WindowsDesktop`(기존 `tools.Desktop` 위임),
macOS → `MacDesktop`, 그 밖 → `PlatformUnavailable('platform')`(한국어 안내).
pyobjc가 없으면 첫 사용 때 `PlatformUnavailable('pyobjc')` + 설치 안내.

## Desktop 프로토콜 (호출 모양은 현재 `Tools.run`과 동일)
| 메서드 | 의미 | Windows 현재 구현 | 어댑터 |
|---|---|---|---|
| `list_windows()` | `[{hwnd,title,app,...}]` | `tools.Desktop.list_windows` | 그대로 |
| `open_app(name)` | 허용 목록 앱 실행 후 전경, 창 dict | `tools.Desktop.open_app` | 그대로 |
| `focus_window(window)` | 전경화, 실패 시 `DesktopError('foreground')` | `tools.Desktop.focus_window` | 그대로 |
| `snapshot(hwnd)` | `list[core.Target]`, 비밀번호 필드 제외 | `windows.snapshot` | 그대로 |
| `click(hwnd, target)` | 재검증 후 1회 클릭 | `windows.click` | 그대로 |
| `move_pointer(hwnd, target)` | 포인터만 이동 | `windows.move` | 그대로 |
| `type_text(hwnd, text, target=None, replace=False)` | **문자 그대로** 입력, `replace=True`면 전체 교체 | `type_literal` | 그대로 |
| `press_keys(hwnd, keys, target=None)` | `ALLOWED_KEYS`만, target 있으면 그 대상이 포커스일 때만 | `uiautomation.SendKeys` 허용 목록 | 그대로 |
| `capture(hwnd=None, *, roi=None)` | `(png, bounds)` | `vision.capture` | **어댑터가 위임** |
| Overlay `show/hide/flush/close` | 클릭 통과 하이라이트 | `overlay.Overlay` | 프로토콜 그대로 만족 |
| `select_region(timeout)` | 드래그 영역 `(l,t,r,b)`/None | `region.select_region` | **어댑터가 위임** |

`tools.Desktop`은 `capture`/`select_region`이 없어서 Windows 쪽은 `WindowsDesktop` 어댑터가
`vision.capture`, `region.select_region`을 붙인다. 기존 파일은 수정하지 않았다.
`click_vision`, `cancel_event` 등 추가 속성은 어댑터가 그대로 위임한다.

## 기능 매트릭스
| 기능 | Windows | macOS |
|---|---|---|
| list_windows | ✅ | ✅ (창 제목은 화면 기록 권한 필요, 없으면 AX 제목으로 대체) |
| open_app | ✅ | ✅ chrome, edge, calculator / notepad→**TextEdit**, explorer→**Finder**, settings→시스템 설정 / paint ❌ |
| focus_window | ✅ | ✅ `activateWithOptions` + `AXRaise` |
| find(snapshot) | ✅ UIA | ✅ AX (AXSecureTextField 제외, 200개·1200노드·5초 제한) |
| click | ✅ 포인터 클릭 | ✅ `AXPress`(포인터 안 움직임), 없으면 CGEvent 클릭 + 위치 검증 |
| move_pointer | ✅ | ✅ |
| type_text | ✅ | ✅ 기본(`replace=False`) 커서 위치에 UTF-16 단위 CGEvent 삽입, `replace=True`면 AXValue 전체 교체(불가 시 삽입), 매 단위 포커스 재검사 |
| press_keys | ✅ | ✅ 단 `win+r` ❌ |
| capture / look | ✅ | ✅ (화면 기록 권한), Retina 축소 미구현 |
| 오버레이 | ✅ | ⚠ `NullOverlay`(표시 안 함). 좌표 변환만 구현 |
| 영역 선택 | ✅ | ❌ 2단계 |
| 실기 검증 | ✅ | ❌ **미검증** |

## macOS 권한
| 권한 | 필요한 기능 | 없을 때 |
|---|---|---|
| 손쉬운 사용(Accessibility) | snapshot, click, move_pointer, type_text, 창 raise | `PermissionError` → "손쉬운 사용 권한이 필요합니다…" |
| 화면 기록(Screen Recording) | 다른 앱 창 제목, capture, look | 제목은 AX로 대체, capture는 `PermissionError` |

- 권한은 **실행 파일 단위**로 부여된다. 개발 중에는 터미널/Python, 배포 시에는 서명된 `도깨비.app`.
  설치형(.app, 공증)으로 묶어야 사용자가 "도깨비" 하나만 허용하면 된다.
- `MacDesktop.permissions()` 확인(프롬프트 없음), `request_permissions()` 시스템 프롬프트 1회 + 안내 문구,
  `open_settings('accessibility'|'screen_recording')` 해당 설정 화면 열기.

## 알려진 차이
- **키 매핑**: `ctrl+l/a/c/v` → `cmd+…`. `alt+f4` → `cmd+w`(창 닫기; `cmd+q` 앱 종료보다 보수적).
  `win+r`은 대응 없음 → 거부. 위험 키 정책은 이식 이름(`alt+f4`) 기준으로 매핑 **전에** 적용되므로 그대로 유지.
- **좌표**: Windows는 물리 픽셀(DPI 인식), macOS는 Quartz 포인트(좌상단 원점). Retina 캡처 PNG는 2배 픽셀이며
  `bounds`는 포인트 → 비전 좌표는 비율로 환산된다. Cocoa 창은 좌하단 원점이라 `MacOverlay.cocoa_frame`이 변환.
- **hwnd**: macOS에서는 `CGWindowID`. AX 창과의 연결은 프레임(±2pt) → 제목 순으로 맞춘다(비공개 API 미사용).
- **앱 식별자**: `app`은 정규 이름(chrome 등)으로, 모르는 앱은 bundle id. 정책 `allowed_apps`는 정규 이름 기준이라 그대로 동작.
- **클릭 의미**: `AXPress`는 포인터를 옮기지 않고 가려져 있어도 동작한다. 대신 실행 직전 라벨·프레임·전경 앱을 재확인.
- **오버레이/영역 선택**: Cocoa UI는 메인 스레드의 NSApplication 루프가 필요한데 HUD 프로세스 메인 스레드는 서버가 쓴다.
  2단계 안: 별도 오버레이 헬퍼 프로세스(작은 .app) 또는 메인 스레드에서 `AppHelper.runEventLoop` 후 서버를 스레드로.
- **CGWindowListCreateImage**는 macOS 14+에서 deprecated. 15에서 동작은 하지만 ScreenCaptureKit 전환 필요(2단계).
- **음성**: Edge Web Speech는 macOS Edge에서도 동작 가능하나 HUD 창 실행기(`--app=`)와 `ko-KR` 지원은 실기 확인 필요.

## 테스트 계획
### 자동 (이 PC, Windows)
`python -m pytest tests/test_hud_platform.py -q -p no:asyncio` — 가짜 `MacApi`로
프로토콜 충족, 팩토리, pyobjc 없음 안내, 키 매핑, 보안 필드 거부, 포커스 이동 시 입력 중단,
AXPress/포인터 클릭 재검증, 권한 거부 안내, 오버레이 좌표 변환, `Tools.run` 종단 흐름을 확인한다.

### 실기 (Mac 필요, 팀장 직렬 실행, 아직 안 함)
macOS 14와 15, Apple Silicon + Retina 외부 모니터 1대 포함.
1. 권한 없이 실행 → HUD 뜸, `find` 요청 시 "손쉬운 사용" 안내, 설정 열기 동작.
2. 권한 부여 후 "크롬 열어줘" → `open -b com.google.Chrome`, 전경 확인.
3. "주소창 찾아줘" → AX 트리에서 주소창(AXTextField) 발견, 사각형이 실제 위치와 일치(Retina 포함).
4. "거기 눌러" → AXPress, 포인터 미이동 확인. 버튼에 AXPress 없는 앱(예: 캔버스형)에서 포인터 클릭 확인.
5. "메모장 열고 안녕하세요 써줘" → TextEdit, 한글 입력 그대로(IME 조합 간섭 없음), `{Enter}` 같은 문자열 그대로.
6. 로그인 페이지 비밀번호 칸 → snapshot에서 제외, type_text 거부.
7. `ctrl+l` → Chrome에서 Cmd+L 동작, `win+r` 거부 문구.
8. 화면 기록 권한 없이 `look` → 안내 문구, 내부 예외 노출 없음.
9. 다중 모니터(음수 좌표, 다른 배율)에서 find·click 좌표.
10. 입력 중 다른 앱으로 전환 → 즉시 중단.

## 미니 모드 창 제어 (`platform/window.py`)
| API | Windows | macOS |
|---|---|---|
| `set_window_bounds(hwnd, x, y, w, h, *, pids=None)` | 최대화/최소화면 먼저 복원 후 `SetWindowPos(NOZORDER\|NOACTIVATE)` | `PlatformUnavailable('window')` 스텁 |
| `get_window_bounds(hwnd)` → `(x, y, w, h)` | `GetWindowRect` | 스텁 |
| `set_topmost(hwnd, on, *, pids=None)` | `SetWindowPos(HWND_TOPMOST/NOTOPMOST, NOMOVE\|NOSIZE\|NOACTIVATE)` | 스텁 |
| `get_work_area((x, y))` → `(l, t, r, b)` | `MonitorFromPoint(NEAREST)` + `GetMonitorInfoW.rcWork`(작업 표시줄 제외) | 스텁 |
| `window_pid(hwnd)`, `find_windows(title, pids)` | `GetWindowThreadProcessId`, `EnumWindows` | 스텁 |
| `clamp_bounds((x,y,w,h), work_area)` | 순수 함수: 작업 영역 안으로 이동·축소(최소 200×100), 음수 좌표 모니터 지원 | 공통 |

- **자기 창만**: 변경 호출에 `pids`를 주면 창 소유 프로세스가 그 집합에 없을 때 `PermissionError`. 없는 hwnd는 `ValueError`.
  크기는 200×100 ~ 16384, NaN·bool 거부.
- **주의 (CORE)**: Edge `--app` 창의 소유 pid는 `Popen`으로 띄운 pid와 다를 수 있다(이미 실행 중인 Edge 브로커에 위임).
  격리 `--user-data-dir`로 띄워 새 브라우저 프로세스를 보장하고, 그 프로세스 트리 pid만 `pids`로 넘길 것.
- **좌표**: 물리 픽셀. HUD 서버 스레드가 DPI 비인식이면 배율 모니터에서 논리 좌표가 섞인다 → 호출 스레드를 per-monitor DPI aware로.
- macOS 구현안(2단계): AX로 브라우저 창 `AXPosition`/`AXSize` 설정, `NSScreen.visibleFrame`(좌하단 원점 → 변환), 항상 위는 브라우저 창에 대해 불가 → 미지원 표시.

## 직전 전경 창 추적 (`platform/foreground.py`)
- `get_foreground_tracker(exclude_pids) -> ForegroundTracker`; `start()`, `stop()`, `previous_foreground_hwnd() -> int|None`, `last() -> {hwnd,pid,at}|None`.
- Windows: 백그라운드 스레드에서 `SetWinEventHook(EVENT_SYSTEM_FOREGROUND, OUTOFCONTEXT|SKIPOWNPROCESS)` + 메시지 루프, 실패 시 `GetForegroundWindow` 250 ms 폴링. `stop()`은 `WM_QUIT` 전송 후 join.
- 기록 대상: 최상위(`GetAncestor(GA_ROOT)`)·보이는 창만. 제외: 자기 프로세스, `exclude_pids()` 결과, 셸 표면(바탕 화면, 작업 표시줄, Alt+Tab 등).
- `exclude_pids`는 **관측과 조회 때마다** 호출 → 늦게 알게 된 HUD 브라우저 pid도 소급 적용(최근 8개 기록 중 유효한 가장 최근 창 반환). 호출이 예외면 기록·반환 안 함(fail closed). 닫힌 창·pid가 바뀐(재사용) 핸들은 None.
- macOS: `NullForegroundTracker`(항상 None), 미구현.
