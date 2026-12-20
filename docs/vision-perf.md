# 도깨비 비전 지연 최적화 제안

2026-12-20 · RESEARCH · 문헌/공개 소스 조사만 수행. 코드·고정 HUD 계약 변경 없음, 화면 캡처나 실기 실행 없음. 아래 예상 효과는 도깨비 실측값이 아니다.

**우선순위: UIA로 해결 → 대상 창만 촬영 → 이미지 토큰 제한 → 짧은 구조화 응답 → 필요할 때 GPU 캡처.** 매 요청마다 고해상도 전체 화면과 긴 이력을 보내면서 캡처만 고속화하면 효과가 작다. 상시 준비는 로컬 최신 프레임 1개로 시작하고, 매 프레임을 모델로 전송하지 않는다.

## 1. 지연 분해와 판정 기준

직렬 경로의 총 지연 = UIA 탐색 + 캡처 + 전처리/인코딩 + 업로드 + 서버 대기 + 비전 인코더/프리필 + 디코드 + 실행/재관측. 병렬 캡처에서는 합계 대신 실제 critical path를 측정한다.

|단계|측정 경계·단위|주된 영향 요인|우선 조치|
|---|---|---|---|
|캡처|요청→CPU에서 읽을 수 있는 BGRA, ms|창 크기, GPU readback, PrintWindow 대상 응답|ROI, 버퍼 재사용, 최신 프레임 준비|
|전처리·인코딩|BGRA→리사이즈/마스킹/PNG 또는 JPEG→base64, ms/bytes|면적, 압축, 복사 횟수|한 번만 변환, 불변 프레임 인코딩 재사용|
|업로드|요청 송신 시작→서버 수신 완료, ms/bytes|RTT, 대역폭, base64 약 4/3 팽창|작은 창/크롭, 연결 재사용|
|비전 인코더·프리필|서버 처리 시작→첫 출력 토큰, ms·이미지/텍스트 토큰|이미지 크기/수, 모델, GPU, KV cache|픽셀 예산, 고정 prefix, 최신 이미지 중심|
|디코드|첫→마지막 출력 토큰, ms·tokens/s|출력 길이, 모델 크기|좌표/ID/상태만 반환, 짧은 출력 상한|
|별도 기록|큐 대기, 실행 후 안정화, 재시도, ms|서버 부하, 앱 애니메이션, 재계획|누락하지 말고 단계별 p95 확인|

클라이언트 TTFT에는 업로드·큐·이미지 전처리·프리필이 섞인다. 서버 계측이 없으면 이를 '프리필 실측'이라고 부르지 않는다. 캡처 40→5ms, 나머지 2,000ms라는 **가상 예시**라면 총 지연 개선은 약 1.7%다. 캡처 FPS를 종단 속도로 환산하지 않는다.

## 2. 근거 지도: 무엇을 가져올 것인가

|논문/공개 소스|적용 아이디어·한계|코드/모델 라이선스 확인점|
|---|---|---|
|[OmniParser V2](https://labs.ai.azure.com/innovations/omniparserv2/) · [저장소](https://github.com/microsoft/OmniParser)|아이콘 탐지+기능 설명으로 화면을 ID 목록화. 공식 A100 평균 0.6초/프레임은 파싱 비용이며 LLM 포함 지연이 아님. UIA 성공에도 매번 돌리면 오히려 느림|저장소 CC-BY-4.0 표시. V2의 기존 Ultralytics 탐지 가중치는 AGPL 계열, caption은 MIT. 현재 main의 v3 MIT 탐지기 설명을 V2에 소급 금지|
|[UFO2 논문](https://arxiv.org/abs/2504.14603) · [코드](https://github.com/microsoft/UFO)|Windows UIA+vision 탐지, GUI/API 혼합. 도깨비의 UIA 우선 경로에 가장 직접적. speculative multi-action은 승인/상태 검증을 건너뛰는 근거가 아님|MIT 코드, 호출 모델 별도|
|[UI-TARS 모델](https://github.com/bytedance/UI-TARS/blob/main/README_v1.md) · [Desktop](https://github.com/bytedance/UI-TARS-desktop)|통합 VLM grounding과 앱 분리. v1의 0–1000 좌표를 이미지 좌표로 환산; 모델/버전별 좌표 규약 확인|Desktop Apache-2.0; 모델은 선택한 카드 별도 확인|
|[ShowUI 논문](https://arxiv.org/abs/2411.17465) · [코드](https://github.com/showlab/ShowUI)|UI 그래프 기반 중복 visual token 선택. 논문은 학습 중 33% 토큰 감소·1.4배 속도 보고. 범용 HTTP API에 옵션 하나로 적용되는 기능이 아님. 논문의 interleaved streaming은 화면 전송 프로토콜과 다름|Apache-2.0 코드; 가중치/기반 모델 별도|
|[SeeClick](https://github.com/njucckevin/SeeClick)|자연어→화면 위치의 전용 grounding. ScreenSpot의 텍스트/아이콘별 정답 평가 방식 채택; 과거 모델 점수로 현재 한국어 성능 추정 금지|Apache-2.0 코드; Qwen-VL 기반 가중치/데이터 별도|
|[CogAgent](https://github.com/zai-org/CogAgent)|GUI 특화 VLM 후보. 작은 글자와 고해상도 처리의 정확도/비용 균형을 비교할 대상이지 무조건 빠른 대체재 아님|코드 Apache-2.0, MODEL_LICENSE 별도|
|[Ferret-UI](https://arxiv.org/abs/2404.05719) · [공식 구현](https://github.com/apple-aiml-research/ml-ferret/blob/main/ferretui/README.md)|세부 영역과 다양한 화면 비율의 grounding에서 착안. 모바일 중심 결과를 Windows 보장으로 일반화하지 않음|[LICENSE](https://github.com/apple/ml-ferret/blob/main/LICENSE) 및 기반 모델 조건 확인 필요; 본 조사에서 배포 적합성 확정하지 않음|
|[Set-of-Mark](https://github.com/microsoft/SoM)|후보에 번호를 붙여 모델이 자유 좌표 대신 ID 선택. UIA bbox로 마크를 만들면 segmentation 모델 없이 가능|MIT 코드; 이번에는 아이디어만 사용|
|[OS-Atlas](https://github.com/OS-Copilot/OS-Atlas)|전용 grounding 후보와 0–1000 상대 좌표. ROI 원점/배율을 역변환해 클릭 오차 방지|Apache-2.0 코드; InternVL/Qwen 기반 모델 별도|
|[Agent S2 논문](https://arxiv.org/abs/2504.00906) · [코드](https://github.com/simular-ai/Agent-S)|계획자와 grounding 전문가 분리. 어려운 화면에만 전문가 호출; 분리 자체는 왕복을 추가할 수 있음|Apache-2.0 저장소, 선택 모델 별도|

### Qwen 이미지 크기는 모델별로 다르다

[Qwen2.5-VL 공식 카드](https://huggingface.co/Qwen/Qwen2.5-VL-32B-Instruct/blob/main/README.md)는 `min_pixels=256*28*28`, `max_pixels=1280*28*28` 예제를 제공한다. 28은 원시 패치 14와 2×2 공간 병합의 유효 단위다. [Qwen3-VL 공식 README](https://github.com/QwenLM/Qwen3-VL)는 32 단위(패치 16, 공간 병합 2), 256–1280 토큰의 이미지 예산 예제를 제시한다. 이 값은 모든 grounding에 최적인 보장 해상도가 아니다.

도깨비 실험 시작점: 256/512/1024/1280 이미지 토큰 예산을 비교하고 작은 글자 실패 시 ROI를 확대한다. Qwen2.5는 대략 `H'×W'/784`, Qwen3는 `H'×W'/1024`로 이미지 토큰을 추산하되 실제 processor grid와 서버 usage로 확인한다. 종횡비·반올림·영상 temporal 처리는 별도다. 1920×1080을 절반 폭/높이로 줄이면 픽셀은 1/4이지만 인식률 저하가 있으므로 정확도도 함께 측정한다. 서버가 min/max_pixels 옵션을 받는지 확인해야 하며, 지원하지 않으면 클라이언트에서 이미지 크기를 조절한다.

## 3. 캡처·스트리밍 선택

|경로|장점과 주의점|무외부의존성 가능성|
|---|---|---|
|GDI BitBlt + DIB|보이는 대상 창 ROI를 단순하게 캡처. 가려진/최소화 창, GPU 앱 검은 프레임은 별도 처리|ctypes 가능. DC/bitmap 재사용·정리 필요|
|[PrintWindow](https://learn.microsoft.com/en-us/windows/desktop/api/winuser/nf-winuser-printwindow), PW_RENDERFULLCONTENT(2)|대상 앱에 렌더링을 요청하는 동기/블로킹 API. 플래그 2의 비용·성공은 앱/OS 의존, 공식 일정 ms 보장 없음. 고빈도 기본 경로로 쓰지 않음|ctypes 가능. UI 스레드 금지. 스레드 timeout만으로 막힌 호출이 취소되지는 않음; 격리 프로세스는 후속 설계|
|[Windows Graphics Capture](https://learn.microsoft.com/en-us/windows/uwp/audio-video-camera/screen-capture)|창/디스플레이 프레임 이벤트, GPU surface. OS 지원·프레임 풀·창 resize·장치 손실 처리 필요|WinRT/COM/D3D ABI를 ctypes로 구현 가능하나 고난도, 표준 라이브러리의 간단 API는 아님|
|[DXGI Desktop Duplication](https://learn.microsoft.com/en-us/windows/win32/direct3ddxgi/desktop-dup-api)|디스플레이 surface와 dirty/move rect 제공. GPU→CPU map 비용 잔존. move 후 dirty 적용, 회전/마우스 포인터/장치 재생성 처리|COM/D3D ctypes 가능하나 고난도. 화면 전환·잠금·RDP도 평가|
|[python-mss](https://github.com/BoboTiG/python-mss)|ctypes 기반 캡처의 참고 구현. Python만이라고 표준 라이브러리인 것은 아님|MIT, 패키지 추가는 현 계약 밖. 아이디어만 자체 구현 가능|
|[DXcam](https://github.com/ra1nty/DXcam) / [BetterCam](https://github.com/RootKit-Org/BetterCam)|Desktop Duplication 기반 고속 캡처·버퍼링 참고. README 최대 FPS는 동일 PC 종단 보장 아님|둘 다 MIT([BetterCam LICENSE](https://github.com/RootKit-Org/BetterCam/blob/main/LICENSE)); 패키지 및 전이 의존성 추가는 현 계약 밖|

**권장 스트림:** 활성 비전 작업 동안 로컬 2–5fps 시험 → 최신 프레임 1개 교체 저장 → 저해상도 tile 변화 감지 → 필요 ROI만 인코딩 → 필요 시에만 모델 호출. 2fps에서는 준비된 프레임도 최대 약 500ms 오래될 수 있다. 행동 직전에는 timestamp, HWND, 창 위치, DPI, 변화 여부를 확인하고 오래됐으면 다시 촬영한다. idle에서는 중지/빈도를 낮추고 대기열을 쌓지 않는다. HUD 오브·커서 깜빡임 때문에 전체 화면이 계속 변하는 문제를 ROI 제한으로 줄인다.

**증분 전송의 경계:** dirty rect는 로컬 변경 탐지/복사 최적화 정보다. 일반 OpenAI 호환 image_url 요청에 delta만 넣으면 이전 프레임으로 자동 합성되지 않는다. 현재는 완전한 ROI 이미지+위치 메타데이터를 보내는 방식이 안전하다. 진짜 delta 전송은 양 끝의 frame_id/base_id·재구성 캐시·키프레임·누락 복구 프로토콜이 필요해 별도 서버 변경이다. 로컬 합성은 전송량을 줄일 수 있어도 서버가 전체 이미지를 다시 인코딩하면 이미지 토큰은 줄지 않는다. 텍스트 SSE 스트리밍은 응답 표시를 앞당기지만 캡처·업로드·프리필을 생략하지 않는다.

## 4. 도깨비 최적화 Top 10

효과는 방향/조건부 예상, 난이도는 S/M/L. ctypes 가능은 Windows 시스템 DLL 사용을 포함하며 GPU 추론 라이브러리가 없어도 된다는 뜻은 아니다.

|순위|최적화|예상 효과·조건|난이도·의존성|
|---|---|---|---|
|1|UIA 우선, 이름·role·bbox 후보 필터|성공하는 작업은 이미지 경로 비용 전부 제거|S, 기존 uiautomation 재사용|
|2|대상 창/ROI 제한, 크롭 좌표 역변환|픽셀·업로드·토큰 감소; 문맥 손실 시 창 전체로 확대|M, ctypes GDI 가능|
|3|이미지 토큰 예산 적응 조절|프리필/비전 처리 감소, 작은 글자는 ROI 확대|M, 클라이언트 ctypes resize 또는 서버 processor 지원|
|4|최신 프레임·인코딩 결과 1개 캐시|요청 시 캡처/인코딩 대기 일부 겹침, 메모리 상한 고정|M, threading/queue/hashlib; stale frame 검증 필수|
|5|변화 없는 프레임 호출 억제|정적 화면의 중복 업로드·모델 호출 제거|M, ctypes 버퍼+tile 비교; 단순 sampling은 작은 변경 놓칠 수 있음|
|6|PNG/JPEG·해상도 동시 비교|JPEG는 사진 영역 전송 감소, PNG는 글자 보존에 유리할 수 있음|M, PNG는 zlib/struct 가능; JPEG는 WIC/GDI+ ctypes로 가능하지만 구현 복잡|
|7|UIA bbox 기반 Set-of-Mark, ID 출력|좌표 생성 오류/긴 응답 감소; 마크가 글자를 가리지 않도록|M, GDI ctypes 표시 가능; 임의 UI 파싱 모델 불필요|
|8|짧은 구조화 응답·이력 축약|디코드·텍스트 프리필 감소; 계획/재시도 정보는 보존|S, 표준 라이브러리; 완성·검증된 도구 호출만 실행|
|9|고정 prefix와 이미지 캐시 지원 확인|반복 prefix 프리필 절약; 새 이미지 토큰 전체 재사용 보장 없음|M, 클라이언트는 표준; 서버 vLLM 설정/계측 필요|
|10|측정 후 WGC/DXGI backend 채택|캡처가 병목일 때 CPU copy/대기 개선 가능|L, ctypes COM 가능; 라이브러리 도입은 팀장 계약 결정|

[vLLM APC](https://docs.vllm.ai/en/v0.32.0/features/automatic_prefix_caching/)는 공통 prefix의 KV를 재사용하며 새 토큰 디코드는 빨라지지 않는다. [멀티모달 캐시](https://github.com/vllm-project/vllm/blob/main/docs/features/multimodal_inputs.md)는 processor 캐시와 KV 캐시를 구분한다. 동일 이미지의 안정된 식별자는 반복 처리에 유리하나 내용이 바뀌면 식별자도 바꿔야 한다. 고정 시스템/도구 정의 뒤에 변화하는 맥락·이미지를 놓고, 계약의 매 턴 맥락 주입은 유지한다. vLLM은 서버 의존성(Apache-2.0)이며 도깨비 클라이언트에 설치하는 제안이 아니다.

## 5. UIA → 비전 → SoM 설계

1. 현재 창을 고정하고 UIA에서 query/role/visible/enabled 기준 후보를 제한한다. 유일하고 검증 가능한 대상은 기존 target_id로 처리한다.
2. UIA 후보 없음/모호함/캔버스 UI일 때만 비전 폴백. HWND·capture_id·시각·원점·DPI·resize 배율과 대상 창 ROI를 묶는다. 마스킹할 민감 영역을 확신할 수 없으면 외부 전송을 중단하고 수동 선택을 안내한다.
3. UIA 후보가 있으면 이미지에 번호를 부여해 VLM이 번호 선택. 없으면 VLM grounding 또는 선택적 OmniParser로 후보를 만들고 같은 번호 체계로 표현한다. 모든 단계에서 두 모델을 연달아 호출하지 않는다.
4. 반환 ID/좌표의 범위와 창 귀속을 확인하고 역변환한다. 캡처 이후 창 이동·resize·화면 변경이면 재관측한다. 하이라이트와 기존 Ask/Auto 위험 승인을 거쳐 실행하고 결과를 다시 관측한다. 비전이 승인 정책을 우회하지 않는다.

계약 제안: 현 tools/schema에 screenshot 도구나 비전 대상 ID 수명 규약이 없다. `find` 내부 폴백으로 감출지, 새 도구/상태를 정의할지는 팀장 결정 사항이다. 비밀번호 입력 거부, 취소 뒤 실행 차단, 최대 도구 반복 제한은 유지한다. 문헌의 학습/실험 성능을 이 계약의 구현 완료로 간주하지 않는다.

## 6. 측정 계획과 완료 판정

- 팀장이 격리 프로필/연습 창에서 직렬 실행한다. 이 작업자는 실기하지 않았다. 가짜 desktop/model로 좌표 역변환, frame_id 무효화, 취소, stale frame 거부를 단위 검증한다.
- 동일 PC/GPU/드라이버/Windows 버전, DPI 100/150/200%, 1280×800·1920×1080, 단일/다중 모니터를 기록한다. UIA 텍스트, 아이콘, 캔버스, 작은 한국어 글자, 움직이는 화면을 별도 집계한다.
- 단계별 `perf_counter_ns` 시각·bytes·image tokens·출력 tokens·cache hit·capture age·CPU/GPU 사용량을 수집한다. 캡처 실패/검은 프레임/재시도도 분모에 포함한다. 민감 화면 원본은 기본 저장하지 않는다.
- baseline=요청 시 전체 창 캡처/매번 이미지 전송. UIA 우선, ROI, 토큰 예산, 프레임 준비, cache, GPU backend를 하나씩 추가해 효과를 분리한다. 각 조건 warmup 5회 후 30회 이상, cold/warm 각각 p50/p95와 성공률·정확한 대상 선택률을 보고한다. 이는 최소 탐색 설계이며 통계적 확정 보장은 아니다.
- 모델 검증은 공개 grounding 데이터의 라이선스를 확인한 뒤 별도 한국어 합성 화면 세트와 함께 수행한다. 개발에 사용한 사례를 공개하고 평가 사례를 구분한다. 재현 입력/모델 버전/해상도/예산을 기록한다.
- 채택 기준 제안: baseline보다 p95 종단 지연 개선, 사전 합의한 정확도 비열등성, 오클릭/취소 후 실행 증가 없음. 숫자 목표는 baseline 후 확정한다. 속도가 빨라도 안전 결함이 있으면 보류한다.

실행 검증: PowerShell `Get-Content -Raw -Encoding utf8 docs/vision-perf.md`로 내용을 읽고 Top 10·32·증분 전송·p95 항목 존재 검사. 결과: `PASS: vision report includes latency, Top 10, hybrid design, measurement, and sources` (exit 0). 의존성 설치·코드 복사·서버 변경·모델 다운로드 없음. 라이선스 표는 소스와 모델을 구분한 도입 전 점검 목록이며 법적 적합성 확정이 아니다.

## VISION 실제 CP grounding 실측 — 2026-12-20

기존 문헌 제안에 더해, headless Edge(channel=msedge)로 기존 benchmark/fixtures HTML에서 **40개 개발 대상**을 렌더링했다. 각 fixture의 최대 6개 button/input(비밀번호 제외)/select/a/canvas를 순서대로 추출하고 DOM boundingClientRect를 정답으로 사용했다. canvas는 DOM canvas 원점에 fixture 소스의 실제 그린 버튼 [80,60,280,130]을 합산했다. viewport 1280×800, DPR 1. DOM scrollIntoView만 사용했고 데스크톱 마우스/키보드 입력은 전혀 하지 않았다. 스크린샷은 메모리에만 보관했다.

정답: 반환 박스 중심이 실제 대상 박스 내부이면 hit. 빈 응답, 파싱 불가, HTTP 오류는 실패에 포함. p50/p95는 이미지 인코딩 이후 실제 CP 요청부터 응답까지(네트워크+추론+파싱)의 시간이며 렌더링/리사이즈 시간은 제외했다. 앞 절 GDI 벤치와 합쳐 종단 실측이라고 주장하지 않는다. CP 모델은 승인된 local-l40s 설정의 qwen3.8-27b. enable_thinking=false, temperature=0, max_tokens=64. 총 360회 실호출(기준 200 + 프롬프트 실험 80 + 구조화 40 + 최종 미발견 허용 40).

| 조건 | hit / 40 | 적중률 | p50 ms | p95 ms | 이미지 px | 평균 bytes |
|---|---:|---:|---:|---:|---|---:|
| 기준 1024 PNG | 34 | 85% | 275.615 | 562.470 | 1024×640 | 24014 |
| 기준 768 PNG | 28 | 70% | 265.025 | 604.820 | 768×480 | 14461 |
| 기준 512 PNG | 23 | 57.5% | 411.255 | 632.810 | 512×320 | 7234 |
| 기준 768 JPEG quality85 | 30 | 75% | 419.700 | 645.230 | 768×480 | 9668 |
| 기준 oracle ROI PNG | 29 | 72.5% | 479.300 | 768.750 | 대상+100px, 가변 | 3785 |
| 최종 1024 PNG + keep-alive + 좌표 schema | 37 | **92.5%** | **536.985** | **596.500** | 1024×640 | 24014 |

ROI는 **정답 위치를 이미 아는 oracle crop**이므로 자동 ROI 탐색 성능이 아니다. 1024를 fast 기본으로 유지하며 768/512/JPEG를 자동 채택하지 않았다. JPEG 크기는 작았지만 이번 표본에서 정확도 우위가 없었다. 두 단계 추가 호출 없이 최종 기준에 도달했으므로 미검증 두 단계 정책은 생산 경로에 넣지 않았다.

개선: OpenAICompatVision은 연결을 재사용하고 실패 시 닫는다(자동 재시도 없음, 리다이렉트 거부). grounding 요청만 response_format JSON schema를 적용한다. 0~1000 정수 배열 길이 0~4를 허용하고, 생산 locate 파서는 정확히 4개 좌표 및 정방향 박스만 수용하므로 1~3개는 거부한다. 미발견 []를 허용하여 억지 박스 반환을 강제하지 않는다. describe/verify는 schema 강제를 받지 않는다. 모델이 반환한 bbox_2d도 파싱한다. 한국어 경계 상자 프롬프트는 원응답 재채점 결과 28/40에 그쳐 폐기했다. 길이4 강제 스키마 예비 실험은 38/40, p50 323.14ms였으나 미발견을 표현할 수 없어 채택하지 않았다.

### 실패 분석

기준 6개 실패: bidi.html #0(방향제어문자), canvas.html #0(캔버스 버튼), clip.html #0(이메일), dialogs.html #1(알림 열기), form.html #5(가입하기), login.html #0(내 정보). 기준 실행은 응답 원문을 저장하지 않아 이 6개의 원인을 확정할 수 없다. 괄호는 대상 특성이다.

최종 실패 3개(0-based selector index):

| 대상 | 실제 화면 박스 x/y/w/h | 응답 정규박스 | 분류 |
|---|---|---|---|
| dialogs.html #1 알림 열기 | 225/119/73.03125/24 | [349,152,382,178] | 인접한 다른 버튼 위치 선택 |
| form.html #3 약관 | 1008.125/124/13/13 | [867,150,902,180] | 작은 체크박스와 인접 컨트롤 혼동 |
| login.html #0 내 정보 | 8/8/53.625/21 | [371,36,412,61] | 링크 대신 로그인 영역 선택 |

UIA 기하와 라벨이 있는 위 사례는 UIA 확정 결과 우선이 적절하다. 승인 정책을 낮추거나 정답 박스로 모델 결과를 교정하지 않았다. 같은 40개를 개발과 평가에 사용했으므로 **개발 세트 목표 달성**이며 독립 held-out 정확도 보장은 아니다. 세 순차 실험 동안 CP 부하/캐시가 통제되지 않았으므로 keep-alive 단독 속도 효과나 261ms 차이의 원인을 단정하지 않는다. 캐시 연결은 절약 가능성이 있지만 최종 p50 자체는 기준보다 느리다.

### 재현 및 원시 결과

기준 명령:
`python -m benchmark.vision_bench --mode grounding --endpoints <local-endpoints.json> --endpoint-name <name>`

최종 명령:
`python -m benchmark.vision_bench --mode grounding --structured --grounding-modes 1024_png --endpoints <local-endpoints.json> --endpoint-name <name>`

원시 파일: `.lab/vision_grounding_round.jsonl`, `.lab/vision_grounding_after.jsonl`, `.lab/vision_grounding_structured.jsonl`, `.lab/vision_grounding_final.jsonl`. 첫 줄은 40개 query/DOM 정답 manifest, 뒤는 개별 hit/ms/px/bytes 기록이다. 최종 파일에는 응답도 포함한다. 내부 개발 산출물이며 공개 배포에서 .lab 제외 규칙을 유지한다. 미래 재현 시 fixture 변경에 따라 대상 순서가 달라질 수 있으므로 manifest를 대조해야 한다.

원시 최종 결과 그대로:
`FINAL {"1024_png": {"n": 40, "hit_rate": 0.925, "p50_ms": 536.985, "p95_ms": 596.5, "mean_bytes": 24014}}`

단위 테스트 명령:
`python -m pytest tests/test_hud_vision.py -q -p no:asyncio`
결과 그대로: `20 passed in 0.73s`.

변경 파일: cueglide/hud/vision.py, benchmark/vision_bench.py, tests/test_hud_vision.py, docs/vision-perf.md. 외부 의존성 설치 없이 이미 설치된 Playwright/Pillow를 벤치에서만 사용했다. 생산 모듈은 표준 라이브러리이며 클릭 승인 코드와 다른 소유 파일은 수정하지 않았다.

## HELD-OUT 검증 및 지연 원인 교차실험

사용자 요청에 따라 기존 40개로 튜닝한 설정을 고정하고 **새 inline HTML 8개 × 대상 5개 = 40개**를 별도로 만들었다. 생성 코드는 benchmark/vision_bench.py의 heldout_bench에 고정되어 있고 첫 추론 이전 전체 정답 manifest가 확정된다. 기존 fixture 페이지·query를 재사용하지 않았다. 밝은/어두운 테마, serif/sans-serif, 역순 배치, 서로 다른 여백, 한국어/영어 혼합 라벨, button/input/checkbox/link를 포함한다. browser DPR 1/1.25/1.5 및 CSS zoom 1/1.25/1.5를 조합했다. 이는 **Windows 시스템 DPI 전환 시험이 아니라 브라우저 수준 확대/해상도 시험**이다. 캔버스는 이전 개발 세트에만 있고 이번 held-out에는 없다.

공통 viewport 1280×900 CSS px, 이미지 1024×704 PNG, 정답은 CSS DOM bounds이고 모델 정규좌표는 해당 viewport로 역변환한다. 40개 query를 고정한 후 추가 프롬프트·크롭·파서 튜닝 없이 frozen / short_schema / no_schema를 동일 대상마다 순환 순서로 호출했다(총 120회). 세 조건 모두 keep-alive, 동일 max_tokens=64, temperature=0, enable_thinking=false이다. 입력 조작·이미지 파일 저장·클릭 승인 변경 없음.

| held-out 조건 | hit | 정확도 | p50 ms | p95 ms | 평균 출력 tokens | 출력 tokens 범위 |
|---|---:|---:|---:|---:|---:|---|
| 고정 생산 스키마 frozen | 40/40 | **100%** | **323.3445** | **350.593** | 17.425 | 16–21 |
| 짧은 스키마(좌표 범위/minItems 제약 생략) | 39/40 | 97.5% | 316.5335 | 336.748 | 17.350 | 16–18 |
| 스키마 없음 | 38/40 | 95% | 318.507 | 367.357 | 18.475 | 16–47 |

고정 설정은 새 세트에서도 목표 90%/1.2초를 충족했다. **이 결과를 일반 앱 전체의 100% 정확도로 해석하지 않는다.** 새 세트는 통제된 합성 페이지이며 중첩 팝업·가림·동적 상태·실제 Windows DPI 전환·미발견 negative target을 충분히 다루지 않는다. 고정된 held-out 결과를 얻은 뒤 그 오답을 사용한 추가 튜닝은 하지 않았다.

짧은 스키마는 p50 약 6.811ms(2.1%)만 줄면서 작은 체크박스 1개가 실패했으므로 기본 스키마를 유지한다. short_schema는 variant2 target3 '소리 끄기 Mute'에서 [336,248,475,272]를 반환해 체크박스 대신 라벨/다른 영역을 잡았다. no_schema의 실패 2개는 variant0 target1 '배송 추적 Track'(x1/y1/x2/y2 객체), target2 '담당 부서 Department'(중첩 배열) 형식 불일치다. 이번 평가에서는 파서를 추가로 고쳐 맞힌 것으로 처리하지 않았다. 모든 조건 HTTP 오류는 0건이다.

### 왜 이전 p50이 276→537ms로 늘었는가

기존 두 수치는 서로 다른 시간대에 순차 실행한 것이며 기준선에는 completion_tokens/TTFT/서버 큐 계측이 없다. 따라서 261ms 증가 원인을 **스키마 또는 출력 길이라고 확정할 수 없다**. 이번 순환 실험에서는 스키마 유무 p50 차이가 약 4.84ms이고, 스키마는 평균 출력 토큰을 오히려 18.475→17.425로 줄였다. 짧은 스키마도 토큰 감소가 0.075개에 불과했다. 이는 스키마 길이나 디코드 길이가 앞선 261ms 차이의 단독 원인이라는 설명을 지지하지 않는다. 서버 부하/큐·캐시 준비·요청 순서·서버 구조화 디코더 준비가 가능한 교란 요인이지만 어느 것이 원인인지 확인하지 않았다. 원인 분리를 위해서는 동일 페이지 paired 반복과 서버 queue/TTFT/prefill 계측이 필요하다. 현재 결과는 네트워크+추론+클라이언트 파싱 시간이며 렌더링/PNG 시간은 제외한다.

### 재현

`python -m benchmark.vision_bench --mode heldout --endpoints <local-endpoints.json> --endpoint-name <name>`

원시 데이터 `.lab/vision_heldout.jsonl`: MANIFEST 줄에 40개 라벨·DOM truth·DPR·zoom·pixels·bytes, 이어서 120개 요청의 응답·hit·ms·completion_tokens가 있다. 이미지는 저장하지 않는다.

원시 결과 그대로:
`HELDOUT_FINAL {"frozen": {"n": 40, "hit_rate": 1.0, "p50_ms": 323.3445, "p95_ms": 350.593, "mean_completion_tokens": 17.425}, "short_schema": {"n": 40, "hit_rate": 0.975, "p50_ms": 316.5335, "p95_ms": 336.748, "mean_completion_tokens": 17.35}, "no_schema": {"n": 40, "hit_rate": 0.95, "p50_ms": 318.507, "p95_ms": 367.357, "mean_completion_tokens": 18.475}}`

생산 변경은 계측 last_usage 및 명시적 structured_grounding 옵션뿐이며 기본은 기존 frozen 설정 그대로다. bench의 기준선 실행은 structured_grounding=False를 명시하므로 최적화 전 schema 없는 조건이 재현된다. extra_body의 명시적 response_format은 실험에서만 사용하고 기본값을 바꾸지 않는다.

최종 단위 테스트: `python -m pytest tests/test_hud_vision.py -q -p no:asyncio` → `20 passed in 0.72s`.


## 공개 저장소용 명시적 endpoint 입력

vision_bench는 사용자 홈의 모델 설정을 자동 탐색하지 않는다. 모든 모델 실행은 `--endpoints <json>`이 필수이며 누락 시 캡처/브라우저 시작 전에 명확한 CLI 오류로 종료한다. 파일은 hud_live --endpoints와 같은 JSON 배열이며 최소 예시는 `[{"name":"local-vision","base_url":"http://localhost:8000/v1","model":"your-model"}]`이다. 여러 항목은 `--endpoint-name`으로 선택한다. 키는 기본 CUEGLIDE_API_KEY 또는 `--key-env ENV_NAME` 환경변수에서 읽는다. DPAPI를 쓸 때는 등록된 endpoint id를 JSON에 포함하고 `--secrets-dir <credentials-directory>`를 명시한다. 기존 models._config 및 SecretsStore.get 경로로 해석하고 저장/출력하지 않는다. inline api_key는 거부한다. key가 없는 익명 endpoint도 지원한다.

CLI 예시의 꺾쇠 placeholder는 실제 로컬 파일/이름으로 바꾼다. endpoint JSON/비밀키를 공개 저장소에 추가하지 않는다. 순수 캡처 벤치는 endpoint 없이 실행할 수 있다. 이전 실측 수치는 과거 실행 기록이며 이번 공개 입력 방식 변경으로 실측을 재실행한 것은 아니다.

검증: `python -m pytest tests/test_hud_vision.py -q -p no:asyncio` → `23 passed in 0.97s`. benchmark endpoint 테스트 3개 포함: 누락 오류, 환경변수/DPAPI 조회, inline 키 거부, CLI 선행 실패. source의 사용자 홈 모델설정 참조 제거 확인 완료.

## S06 가림 창 캡처 수정

HWND가 지정된 capture는 이제 method='bitblt'를 요청하더라도 PrintWindow(PW_RENDERFULLCONTENT=2)로 대상 창 자체만 렌더링한다. 실패 시 WindowCaptureUnavailable 예외로 종료하며 화면 DC의 BitBlt/StretchBlt로 대체하지 않는다. ROI도 창 전체를 격리 캡처한 메모리 버퍼에서 잘라 모델에 전달한다. FrameCache 워머 역시 printwindow를 요청한다. 따라서 별도 HUD 창이 대상 창을 덮는 경우 화면 사각형을 복사해 HUD를 섞는 경로가 제거됐다. HWND=None의 명시적 전체 화면 캡처는 기존 화면 동작을 유지한다.

실패 정책은 HUD PID 마스킹 대신 캡처 중단이다. BLUE/UI는 WindowCaptureUnavailable을 대상 창 캡처 실패/가림 안내로 표시할 수 있다. PrintWindow가 성공을 보고하면서 검정/오래된 렌더를 반환하는 앱별 문제는 별도 검증 대상이며 WGC는 이번에 구현하지 않았다. 과거 표의 HWND BitBlt/ROI 지연 수치는 현재 구현의 성능 수치로 재사용하지 않는다. ROI는 이제 창 전체 PrintWindow 비용을 먼저 지불한다.

가짜 Win32 테스트: HUD rect가 target rect 전체를 덮고 screen BitBlt가 HUD 오염을 유발하는 조건에서 창/ROI는 target pixels만 반환한다. PrintWindow 실패 시 ROI 유무 모두 모델을 호출하지 않고 GDI 리소스를 정리한다.

검증 명령 `python -m pytest tests/test_hud_vision.py -q -p no:asyncio` 결과: `25 passed in 3.40s`. 실제 데스크톱 입력 또는 live S06 재실행은 수행하지 않았다.

## S09 canvas 과대 박스 방어 및 회귀 실측

locate는 이미지/창 bounds 폭의 40%를 넘는 후보를 거부한다. 호출자가 median_control_height(물리 px)를 제공하면 그 3배보다 높은 후보도 거부한다. 실제 UIA 컨트롤 높이가 없으면 중앙값을 임의로 만들어 사용하지 않는다. 과대 후보에는 버튼 자체만 포함하고 canvas/panel/toolbar/주변 텍스트를 제외하라는 프롬프트로 1회만 재시도한다. 계속 실패하면 list-compatible LocateResult([], reason='vision_box_implausible')를 반환한다. 결과를 임의 축소하지 않는다. 여러 후보는 name 또는 label이 질의와 정확히 일치하는 유일한 후보만 허용하며 모호하면 vision_label_ambiguous이다. tight=True는 이 기하 검사 통과 표시이며 시각적 정답 보장이 아니다. 기존 클릭 승인/클릭 실행 코드는 변경하지 않았다.

BLUE 통합 필요: 빈 결과의 reason을 사용자 not_found 사유로 전달하고, 확보한 UIA 컨트롤 높이 중앙값을 median_control_height로 주입한다. 안전 필터를 통과하지 못한 박스의 중심을 임의로 사용하지 않는다. ROI가 좁으면 40% 제한이 정상 대상을 거부할 수 있으며 이는 보수적 미발견 처리다.

기존 40개 held-out 페이지를 회귀용으로 재사용하고, 별도 400×200 canvas에 200×70 파란 버튼 하나를 그린 Canvas action 사례 1개를 추가했다. 현재 bench는 생산 locate를 직접 호출하며 필터/라벨 선택/재시도 시간 전체를 모델 지연에 포함한다. 기존 40개는 이미 관측된 사례이므로 이번 41개를 완전히 새로운 held-out 세트라고 주장하지 않는다. 데스크톱 입력 없이 headless Edge만 사용했다.

| 41개 회귀 조건 | 적중 | 정확도 | p50 ms | p95 ms |
|---|---:|---:|---:|---:|
| frozen | 40/41 | 97.56% | 322.170 | 524.718 |
| short_schema | 39/41 | 95.12% | 322.703 | 378.073 |
| no_schema | 39/41 | 95.12% | 318.629 | 524.091 |

Canvas action은 세 조건 모두 적중했다. frozen 응답 [130,164,287,242], 362.923ms. 모델이 반환한 정상 버튼 폭은 약 201px로 실제 그린 버튼 200px와 대응한다. 남은 frozen 실패는 variant2 target3 '소리 끄기 Mute' 체크박스 대신 라벨 영역을 선택한 경우([336,248,475,272])다. 크기 검사는 잘못된 작은 박스까지 탐지하지 못한다. 실제 S09 화면 재실행/클릭 결과 확인은 팀장 직렬 시험이 필요하다.

재현 명령: `python -m benchmark.vision_bench --mode heldout --endpoints <local-endpoints.json> --endpoint-name <name> --key-env VISION_BENCH_KEY`. 이번 실행은 기존 승인 endpoint 파일의 키를 프로세스 환경에만 옮기고 키 없는 endpoint JSON으로 endpoint_config를 호출했다. 저장된 이미지 없음. 원시 데이터: `.lab/vision_heldout_canvas.jsonl`.

원시 최종 줄:
`HELDOUT_FINAL {"frozen": {"n": 41, "hit_rate": 0.975609756097561, "p50_ms": 322.17, "p95_ms": 524.718, "mean_completion_tokens": 17.51219512195122}, "short_schema": {"n": 41, "hit_rate": 0.9512195121951219, "p50_ms": 322.703, "p95_ms": 378.073, "mean_completion_tokens": 17.51219512195122}, "no_schema": {"n": 41, "hit_rate": 0.9512195121951219, "p50_ms": 318.629, "p95_ms": 524.091, "mean_completion_tokens": 18.170731707317074}}`

pytest `python -m pytest tests/test_hud_vision.py -q -p no:asyncio` → `27 passed in 1.21s`. 과대 canvas-like 박스 2회 후 거부/사유, 정상 tight 재시도, 복수 후보 라벨 선택, 중앙 높이 제한을 단위 검증했다. 변경: vision.py, vision_bench.py, test_hud_vision.py, vision-perf.md.

## S09 후속: 작은 컨트롤 회귀 원인 분리와 전체 재실행

원시 응답을 비교한 결과 새 크기/이름 필터가 작은 체크박스를 거부한 것이 아니었다. 문제 응답 [336,248,475,272]는 물리 박스 [430,223,608,245](178×22)이며 plausible_box=True다. 단일 후보이므로 복수 라벨 유일성 검사도 적용되지 않았다. 이전 40개 실험 short_schema에서도 동일한 넓은 응답이 이미 있었고, 당시 frozen은 [337,248,352,269]를 반환했다. 이는 관측상 모델이 조작부와 인접 텍스트의 경계를 다르게 선택한 문제이며, 새 필터가 원래 맞던 후보를 제거했다는 증거는 없다.

일반 수정: 모든 대상에 공통으로 interactive control 자체를 반환하고 checkbox/radio는 square/circle만 포함하며 주변 라벨을 제외하라고 시스템 지침을 명확히 했다. 특정 예제 문구/좌표/정답은 생산 코드에 넣지 않았다. 복수 이름 비교는 Unicode NFKC+casefold+문자/숫자만 남기는 방식으로 공백/문장부호 차이를 허용한다. 정규화 후에도 여러 후보가 같으면 모호성 거부를 유지한다. 접근성 이름의 임의 의미 추정/동의어 확장은 하지 않는다. 작은 13×13 컨트롤이 크기 필터를 통과하는 단위 테스트를 추가했다.

41개 전체 세트와 3조건을 다시 실행했다(기존과 동일한 headless pages, 생산 locate/재시도 포함; 새 held-out이라고 부르지 않는 회귀 평가). frozen은 기존 스키마 이름이며 이번에는 일반 지침이 바뀌었음을 구분한다.

| 조건 | 적중 | 정확도 | p50 ms | p95 ms |
|---|---:|---:|---:|---:|
| 일반 지침 + 기존 스키마 | 40/41 | 97.56% | 325.272 | 368.444 |
| 일반 지침 + 짧은 스키마 | 40/41 | 97.56% | 325.406 | 357.829 |
| 일반 지침 + 스키마 없음 | 38/41 | 92.68% | 317.741 | 546.464 |

문제 checkbox(variant2 target3)는 [336,248,352,268]로 적중했고 canvas는 [131,164,287,241]로 적중했다. 남은 frozen 실패는 variant7 target4 링크가 [281,119,294,136]으로 잘못 위치한 경우다. 이를 맞히기 위한 예제별 추가 튜닝은 하지 않았다. 따라서 최초40/40 정확도를 완전히 회복했다고 주장하지 않으며, 이번에도 정확도/속도 목표는 충족하지만 단일 실행의 오답 대상 변동이 있다.

원시 `.lab/vision_heldout_controls.jsonl`; 재현 CLI는 직전 S09 절과 동일하다. pytest `python -m pytest tests/test_hud_vision.py -q -p no:asyncio` 결과 `28 passed in 0.90s`.

`HELDOUT_FINAL {"frozen": {"n": 41, "hit_rate": 0.975609756097561, "p50_ms": 325.272, "p95_ms": 368.444, "mean_completion_tokens": 17.536585365853657}, "short_schema": {"n": 41, "hit_rate": 0.975609756097561, "p50_ms": 325.406, "p95_ms": 357.829, "mean_completion_tokens": 17.75609756097561}, "no_schema": {"n": 41, "hit_rate": 0.926829268292683, "p50_ms": 317.741, "p95_ms": 546.464, "mean_completion_tokens": 19.951219512195124}}`
