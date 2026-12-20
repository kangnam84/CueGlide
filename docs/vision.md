# VISION API

`cueglide.hud.vision`은 표준 라이브러리만 사용한다. 외부 설정은 읽지 않으며 호출자가 명시적으로 모델을 주입한다.

- `capture(hwnd=None) -> (png_bytes, (left, top, right, bottom))`: Windows GDI PrintWindow(2), 실패 시 화면 BitBlt. None은 가상 데스크톱 전체. 호출 프로세스는 먼저 DPI awareness를 설정해야 한다. 최소화 창은 거부한다. PNG는 최대 변 1280, 최근접 축소. bounds는 축소 전 물리 화면 좌표이다.
- `locate(query, hwnd, model) -> list[dict]`: name, rect=[left,top,right,bottom], confidence, source='vision'. 코드펜스, 배열, 여러 JSON 객체, rect/bbox/box 키를 처리한다. 비정상 좌표는 버리고 미발견은 []이다. confidence 기본값 0.5는 모델 확률의 검증값이 아니다.
- `describe(hwnd, question, model) -> str`: 한국어 3문장 이하를 모델에 요청한다. 문장 수는 강제 절단하지 않는다.
- `verify(hwnd, expectation, model) -> (bool, reason)`: 엄격한 JSON boolean만 승인한다. 해석 실패는 false. 시각적 추론이므로 실제 작업 성공의 단독 증거로 사용하지 않는다.
- `OpenAICompatVision(base, model, key='', extra_body=None)`: callable(messages)->str. base는 /v1까지 포함. chat_template_kwargs.enable_thinking=false 강제. 요청 timeout 30초, 리다이렉트 거부. 키나 응답 본문을 로그에 출력하지 않는다.

BLUE 통합: 기존 planner.endpoint() 결과로 OpenAICompatVision(e.base,e.model,e.key)를 구성하고, UIA 실패 시 locate(query, hwnd, model)을 호출한다. 결과 rect는 이미 화면 좌표이며 재확대하지 않는다. 캡처/네트워크 오류는 예외로 전달되므로 Tools가 한국어 실패 안내로 변환해야 한다. 비전 결과만으로 클릭 승인 정책을 우회하지 않는다.

이미지는 메모리에서만 처리하고 디스크에는 저장하지 않는다. 디버그 환경변수가 있어도 현재 구현은 저장하지 않는다. 모델 엔드포인트로 이미지가 전송되므로 승인된 모델만 주입한다. BitBlt fallback은 가려진 창 대신 실제 화면의 덮인 영역을 캡처할 수 있다. PrintWindow가 성공했지만 빈 화면을 반환하는 경우 자동 감지는 없다. 취소는 호출자의 반환 결과 무시 방식이며 진행 중 HTTP 중단은 지원하지 않는다.

## 검증 기록

개발 사례: 음수 화면 원점, 정규 좌표 변환, 코드펜스 및 복수 후보, 범위 이탈/역전/NaN/bool 좌표 거부, 엄격한 verify boolean, PNG 축소 크기, 이미지 메시지 구성.

`.venv\Scripts\python.exe -m unittest discover -s tests -p test_hud_vision.py -v`: Ran 6 tests in 0.002s / OK.

요구 명령 `.venv\Scripts\python.exe -m pytest tests/test_hud_vision.py -q`: No module named pytest. 지정 OpenUltron Python에도 pytest가 없다. 외부 의존성 추가 금지에 따라 설치하지 않았다. 테스트는 unittest 형식이며 pytest로도 수집 가능하다.

실측: 제목 부분 검색이 Telemetry lab Chrome 창(hwnd 593156)을 선택했다. 두 질의 결과는 []였고 각각 1.037초, 1.264초였다. PowerShell stdin의 한국어 인코딩 문제가 있어 이 결과는 정확도 검증으로 인정하지 않는다. DOKKAEBI/Ultron 영문 제목을 엄격하게 재검색한 결과 windows []이므로 의도한 실제 HUD 창의 두 양성 rect 스모크는 미완료다. 클릭/키 입력 및 캡처 파일 저장은 수행하지 않았다. 팀장이 HUD를 띄운 뒤 동일 API로 두 대상의 rect와 실제 위치를 확인해야 한다.

## 2차 재검증 API

`region_matches(before, after, rect, threshold=0.06) -> bool`: before/after는 capture 반환 튜플 전체다. 대상 물리 rect 주변 8px를 포함해 32×32 RGB로 축소 표본 비교, 평균 절대차/255가 6% 미만이면 true. 창 bounds 변화 또는 잘못된 PNG는 false. 자체 capture의 RGB/filter-0 PNG만 지원한다.

`revalidate(query, hwnd, model, rect, before, after=None) -> bool`: after 생략 시 캡처. 작은 영역 차이는 즉시 통과하고, 그 외에는 locate를 정확히 한 번 호출하여 원 rect와 IoU > 0.6인 후보가 있으면 true. 예외 및 미발견은 false. `box_iou(a,b)`도 제공한다. 전체 PNG 해시 비교는 대체해야 한다.

BLUE 통합 필요: tools.py find의 before/after 캡처는 PNG뿐 아니라 bounds 포함 튜플로 보존하고 각 후보별 revalidate를 호출한다. vision_targets에는 query 및 baseline capture 튜플을 메모리로 보관한다. click_vision의 두 sha256 비교도 이 API로 바꾼다. 클릭 전 창 identity, pointer, surface, timeout 검사 및 정책 체크는 유지한다. 클릭 직전 재탐색 모델은 정책 검사 래퍼를 사용한다. 한 클릭 검증 과정에서 재탐색 재시도는 총 1회로 제한하도록 호출부에서 예산을 관리한다. 이 모듈은 한 revalidate 호출당 1회만 보장한다. 모델 재탐색 후에도 클릭 직전 identity/surface 재확인은 필요하다.

검증 명령: `python -m pytest tests/test_hud_vision.py -q -p no:asyncio`
결과: `11 passed in 0.19s`. 커서 깜박임, 영역 밖 변경, 미세 변화, 큰 변화의 재탐색 1회, IoU 불일치/미발견 및 잘못된 캡처를 포함한다. 실제 입력 시험은 수행하지 않았다.

## 3차 성능 API와 실측 (2026-12-20)

- `capture(hwnd, *, roi=None, maximum=1024, method='printwindow', timings=None)`: ROI는 화면 물리 좌표이며 창 경계와 교차해 캡처한다. ROI는 BitBlt로 원본 해상도를 유지한다. 전체창은 기본 긴 변 예산 1024(768/1280 지정 가능)에서 양 변을 28 배수로 내림한다. 따라서 기본 긴 변은 보통 1008이다. 작은 전체창은 최소 28px까지 확대될 수 있다. ROI는 패치 배수 규칙의 예외다.
- PNG zlib level 1, 채널 변환은 bytes slice로 처리한다. 최근 4개 원본 픽셀 SHA-256 키가 같으면 리사이즈/인코딩 결과를 메모리에서 재사용한다. GDI 캡처와 해시 비용 자체는 남는다.
- `FrameCache(hwnd, roi=None, maximum=1024, fps=2).start()`: 명시적으로 시작하는 백그라운드 워머. 활성 전경 창에서만 2~4fps 동작하며 60초 무질의면 종료한다. `get()`은 최신 capture 튜플을 반환하고 질의 시각을 갱신한다. `close()`로 해제한다. 16x16 썸네일 평균차는 `change`에 기록한다. 포커스를 잃으면 프레임을 지우고 get은 실패한다. 최신성은 최대 두 프레임 간격이며 클릭 검증용 현재 화면 캡처를 대체하지 않는다. 변화가 없는 원본은 PNG 인코딩 캐시를 재사용하지만 변화가 큰 전체 화면은 CPU 비용이 커진다.
- `locate(query, hwnd, model, *, cancel=None, frame_cache=None, roi=None, maximum=1024)`: Event 취소와 캐시 주입 지원. 캐시 hwnd/ROI는 요청과 일치해야 한다. ROI 좌표는 실제 화면 좌표로 환산된다. 좌표 JSON 한 줄만 요청하며 adapter는 max_tokens=64, temperature=0, enable_thinking=false.
- BLUE 하이브리드 연결: UIA 검색과 locate를 별도 future로 시작하고 UIA가 확정되면 비전 Event.set(). 전송 전 캡처/요청은 중단하고 전송 후 결과는 버린다. 이미 서버에 도착한 추론/HTTP 요청의 강제 중단은 지원하지 않는다. executor 컨텍스트 종료가 미완료 비전 future를 기다리지 않도록 수명은 Tools가 관리해야 한다. 기존 모델 정책 검사 래퍼를 반드시 유지한다.

벤치 명령: `python -m benchmark.vision_bench --count 5 --seconds 3`
활성창 1369x1397, ROI 400x300, 각 5회 중앙값. 각 표본의 인코딩 캐시는 비워 cold 경로를 측정했다. Repeat ROI는 직전 캐시를 유지했다. 이미지 저장/입력 조작 없음.

| 경로 | GDI ms | 해시 ms | 리사이즈 ms | PNG ms | 전체 ms |
|---|---:|---:|---:|---:|---:|
| PrintWindow 전체 | 29.972 | 3.476 | 195.033 | 12.540 | 247.446 |
| BitBlt 전체 | 28.332 | 3.485 | 222.463 | 13.381 | 275.740 |
| BitBlt ROI | 11.007 | 0.240 | 0.943 | 1.354 | 13.929 |
| 동일 ROI 캐시 | 9.575 | 0.236 | 0.000 | 0.001 | 9.812 |

워머 get 중앙값 **0.034ms**, 프로세스 CPU 시간/벽시계 기준 **단일 코어 1.04%**(3초 표본, 측정 종료 시 전경 확인). 짧고 거의 정적인 화면 표본이므로 일반 CPU 사용률로 확대 해석하지 않는다. 실제 질의 시 0ms를 보장하지 않으며 cache miss에는 캡처 비용이 든다. 전체 화면 리사이즈는 아직 195~222ms 병목이다. ROI가 현재 가장 효과적이다.

모델 단계는 이 실행에서 명시적으로 생략했다(CP 서버 장애로 판정한 것이 아님). `--model`을 주면 CUEGLIDE 환경변수로 지정한 모델만 호출하며 미설정/연결 실패는 SKIPPED로 표기한다. 비밀 키/응답/스크린샷은 출력하지 않는다.

지정 테스트 명령 결과: `15 passed in 0.73s`. 기존 11개에 패치 배수/ROI 원본 유지, 인코딩 캐시, Event 전후 취소, 포커스 및 idle 정지 사례를 추가했다. docs/vision-perf.md는 확인 시 아직 생성되지 않아 연구 자료 반영은 대기 상태다.

## 4차 최종 설정 및 재측정 (위 3차 설정을 대체)

RESEARCH의 docs/vision-perf.md를 읽고 모델별 유효 패치 단위 및 캡처/종단 지연 구분을 반영했다. `capture(...,model_id='qwen3')`와 `FrameCache(...,model_id='qwen3')`는 Qwen3/기본 32px, 이름에 qwen2가 있는 모델은 28px를 사용한다. locate/describe/verify는 주입 adapter의 model 속성을 확인하며 속성이 없는 래퍼는 Qwen3 기본값이다. BLUE가 Qwen2 래퍼를 쓰면 model 속성을 보존해야 한다.

전체창은 GDI StretchBlt HALFTONE으로 축소한 다음 축소된 DIB만 bytes로 읽는다. BitBlt 방식은 화면 DC에서 목적 크기로 바로 StretchBlt한다. ROI는 원본 해상도를 유지하고 select_region의 물리 rect를 `roi=rect`로 그대로 받는다. PNG 포맷/화면 원점 변환은 동일하다. HALFTONE이 글자 grounding 정확도에 미치는 영향은 아직 실기 검증하지 않았다.

`describe(hwnd,question,model,*,roi=None,cancel=None)`, `verify(hwnd,expectation,model,*,roi=None,cancel=None)`, `revalidate(query,hwnd,model,rect,before,after=None,*,roi=None,cancel=None)`를 추가 지원한다. 모델 전송은 `_ask`의 ROI 캡처만 사용한다. revalidate의 before/after는 로컬 비교에만 쓰이고 재탐색에도 동일 ROI가 전달된다. ROI 모델 전송 경로, 재탐색 ROI 전달, 모델별 패치 선택을 단위 테스트로 고정했다. 외부에서 주입한 capture 함수의 진실성까지 검증하는 테스트는 아니다.

동일 활성창 1369x1397, 각 5회 cold 중앙값. 단위 ms. GDI 열에는 네이티브 HALFTONE 축소 시간이 포함되고, 변환 열은 축소된 BGRA→RGB 및 PNG 행 준비 시간이다.

| 예산/경로 | GDI+축소 | 해시 | RGB 변환 | PNG | 전체 |
|---|---:|---:|---:|---:|---:|
| 1024 PrintWindow | 38.699 | 1.904 | 8.819 | 16.950 | 66.419 |
| 1024 BitBlt/StretchBlt | 37.575 | 1.872 | 8.639 | 19.539 | 65.930 |
| ROI 400x300 | 10.486 | 0.241 | 1.156 | 1.324 | 13.292 |
| 768 PrintWindow | 37.583 | 1.151 | 3.896 | 10.319 | 51.187 |
| 768 BitBlt/StretchBlt | 36.051 | 1.053 | 4.585 | 10.222 | 52.094 |

1024 기본 설정은 <60ms 목표 미달이며, 선택적 768 설정은 이 표본에서 달성했다. 768의 작은 글자 인식률은 미검증이므로 기본값은 1024를 유지한다. 1024 워머 hit 중앙값 0.018ms, CPU 단일 코어 3.64%; 768은 0.029ms, 4.17%. 각 3초 표본으로 CPU 차이는 일반화하지 않는다. 모델 단계는 양쪽 모두 SKIPPED(캡처 전용 실행)이며 서버 장애를 확인한 것은 아니다.

재현: 기존 벤치 명령 및 `--maximum 768`. `--model-id Qwen2.5-VL`로 28배수 경로 선택 가능. 최종 지정 pytest 결과 `17 passed in 0.73s`. 입력 조작/이미지 저장/외부 의존성 추가 없음.
