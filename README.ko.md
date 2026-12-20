[English](README.md) · [한국어](README.ko.md) · [日本語](README.ja.md) · [简体中文](README.zh.md)

# 도깨비 · DOKKAEBI


### 말하면 실행으로. 제어권은 당신에게.

[![Build installers](https://github.com/kangnam84/CueGlide/actions/workflows/release.yml/badge.svg)](https://github.com/kangnam84/CueGlide/actions/workflows/release.yml) [![Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue)](LICENSE) ![Windows 10/11](https://img.shields.io/badge/platform-Windows_10%2F11-0078D4) ![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB) ![Local first](https://img.shields.io/badge/local--first-38D6FF)

![Dokkaebi HUD demo](docs/assets/hud-hero.png)

> 파란 HUD에서 만나는 한국어 Windows 도우미. HUD 2.0은 통합 프리뷰입니다. 이미지는 합성 승인·활동·텔레메트리 데모이며 실측 성능이나 실제 데스크톱 실행 증거가 아닙니다.

## 왜 도깨비인가

- **대화와 맥락:** UIA·화면 비전으로 Windows 대상을 찾고 이어서 요청합니다.
- **승인 등급:** Ask/Auto, 좁은 범위의 기억된 승인과 적격 행동의 빈도 기반 자동 허용. 민감한 행동은 승인 경계를 유지합니다.
- **긴 작업:** 기본 무제한 단계, 명시적 중단 사유, 관리자 상한과 무진행 방지.
- **자동 세션 회전:** 맥락 임계치에서 요약·인계하고 기록을 복원합니다. 복원 기록은 승인을 부여하지 않습니다.
- **미니 모드:** 승인·오류·인계 시 자동 확장합니다.
- **엔드포인트·ACP 등록:** 고정 배포 호스트 없이 연결합니다. ACP는 현재 텍스트 응답만 지원하며 도구 실행을 위임하지 않습니다.
- **계정 풀:** 구독 계정과 선택 전략을 관리합니다. 공급자 인증·약관은 별도 적용됩니다.
- **입력 중 연속 검증:** 타이핑 중 화면 상태와 행동 후 결과를 확인합니다.
- **멀티 도깨비 Council:** 검토·실행·조정 역할의 선택적 심사. 같은 모델을 공유할 수 있어 독립 안전 보장은 아닙니다.
- **4개 UI 언어:** 한국어·영어·일본어·중국어 간체. 음성 지원은 브라우저에 따라 다릅니다.


## 세 장면으로 보는 대화

“크롬 열어줘” → 승인 카드 확인 → “거기서 주소창 찾아줘” → “거기 눌러”. 의도한 흐름을 합성 데모 이벤트로 보여줍니다.

1. **HUD**

![HUD demo](docs/assets/hud-hero.png)

2. **Ask**

![Approval demo](docs/assets/hud-approval.png)

3. **Context / activity / telemetry**

![Activity demo](docs/assets/hud-telemetry.png)

## 빠른 시작

Windows 10/11, Edge, Python 3.11+의 소스 체크아웃에서 자신의 환경에 설치하세요. 선택적 Dokkaebi.cmd는 기존 OpenUltron 환경을 재사용합니다.

```powershell
python -m pip install -e .
python -m cueglide.hud
```

```powershell
.\Dokkaebi.cmd "C:\path\to\OpenUltron"
```

[Guide →](docs/guide/ko.md)

## 모델

설정에서 로컬 vLLM 등 OpenAI 호환 엔드포인트 또는 로컬 ACP 명령을 등록하세요. 관리자 호스트 정책을 적용할 수 있습니다. 모델·비전 가용성은 공급자에 따라 다릅니다. [모델 통합](docs/models.md).

## 아키텍처

```mermaid
flowchart LR
    HUD[HUD / Edge] <--> Server[Loopback server]
    Server <--> Agent[Agent / approval / policy]
    Agent <--> Tools[Tools]
    Agent <--> Vision[Vision grounding]
    Tools <--> Overlay[Highlight overlay]
    Tools <--> UIA[Windows UIA]
    Vision <--> Screen[Windows screen capture]
```

## 보안·개인정보

로컬 우선이 완전 오프라인을 뜻하지 않습니다. 원격 모델에 대화·화면 데이터가 전송될 수 있습니다. 클라우드 비전은 기본 꺼짐입니다. Edge 음성은 동의 후 Microsoft에 오디오를 보낼 수 있습니다. 루프백 HTTP 서버는 토큰과 Origin을 검사합니다. 토큰을 공유하지 마세요. 승인은 모든 의미적 오류를 막는 보장이 아닙니다. 취소는 늦은 결과를 폐기하지만 공급자 연산·과금 중단을 보장하지 않습니다.

## 엔터프라이즈 정책

예시: `%PROGRAMDATA%/Dokkaebi/policy.json`. 관리자 필드가 우선합니다. 빈 허용 목록은 모두 차단합니다. 예시 모델 호스트를 승인된 엔드포인트로 교체하세요.

```json
{
  "allowed_apps": ["chrome", "notepad"],
  "force_ask": true,
  "allow_auto": false,
  "voice": false,
  "cloud_vision": false,
  "allowed_model_hosts": ["models.example.com"],
  "audit": true,
  "max_tool_steps": 6
}
```

## 로드맵

선택적 [Council](docs/multi-dokkaebi.md)에 검토 역할이 구현되어 있습니다. 실제 앱 검증 확대와 독립 모델 구성 검증은 계속됩니다.

## 레거시 패널

기존 Tk 패널은 `python -m cueglide.hud --legacy`로 실행합니다.

## 기여·라이선스

재현 가능한 보고와 가짜 desktop/model 테스트를 환영합니다. 비밀정보·`.lab`·`*.local.*`는 공개 산출물에서 제외하세요. [Apache-2.0](LICENSE) · [NOTICE](NOTICE). OpenUltron은 별도 설치 호스트이며 소스·가중치·그래픽 자산은 포함하지 않습니다. [출처와 독립 구현 범위](docs/licensing.md).

## 벤치마크

합성 held-out 비전: **40/40 적중, p50 323 ms**(323.3445 ms), 고정 생산 스키마. 통제된 브라우저 페이지 결과이며 모든 앱 정확도가 아닙니다. [방법·한계](docs/vision-perf.md). 팀 통합 실행의 **1,231개 테스트 통과**는 과거 보고값이며 이 문서 작업의 재실행 결과나 CI 보장이 아닙니다.

```powershell
python -m pytest tests -q -p no:asyncio
# Configured vision endpoint + benchmark Playwright/Pillow environment
python -c "from benchmark.vision_bench import heldout_bench; heldout_bench()"
```

## 실행 모드 비교

| Mode | Approval | Constraints |
|---|---|---|
| Ask | Per action / scoped remembered rules | Policy + sensitive-action gates |
| Auto | Eligible actions proceed | Policy + sensitive-action gates |
| Council (optional) | Adds role review | Cannot remove required approval |

[Contributing](CONTRIBUTING.md) · [Security](SECURITY.md)
