# 도깨비의 소스와 배포 범위

도깨비 자체 코드는 [Apache License 2.0](../LICENSE)으로 공개합니다. 배포 시 [NOTICE](../NOTICE)와 아래의 원문 고지를 함께 보관합니다. 패키지 이름은 `cueglide`입니다.

| 프로젝트 | 도깨비에서의 쓰임 | 포함하는 파일 |
| --- | --- | --- |
| [OpenUltron](https://github.com/codeWithNitish01/OpenUltron) | 별도로 설치한 본체를 런처가 불러옵니다. 응답 경로 변경은 실행 중인 프로세스에만 적용됩니다. | [LICENSE](../third_party/OpenUltron/LICENSE)와 [NOTICE](../third_party/OpenUltron/NOTICE) 원문을 보존합니다. OpenJarvis 관련 고지도 여기에 있습니다. 본체 소스, 사용자 설치본의 변경 파일, 음성 모델과 그래픽 자산은 배포하지 않습니다. |
| [Microsoft UFO](https://github.com/microsoft/UFO/blob/eae3c0a8d168c47cb10df0652e293e092eda1078/ufo/automator/ui_control/control_filter.py#L164-L185) | `TextControlFilter`가 계획의 키워드와 컨트롤 이름을 양방향 부분 일치로 비교하는 방식을 검토했습니다. 도깨비는 한국어 조사와 별칭을 처리하고 정규화한 이름을 대조하는 로직을 직접 작성했습니다. 후보 선택만으로 클릭할 수 없습니다. | [MIT 원문](../third_party/UFO/LICENSE)을 보존합니다. UFO 원본이나 수정한 Python 파일은 배포하지 않습니다. |
| [Clicky](guide.md) | 포인터를 움직이지 않고 대상 위에 안내를 그리는 설계를 참고했습니다. | Windows용 코드를 직접 작성했고 Clicky 코드와 자산은 포함하지 않습니다. |
| [Windows-MCP와 UFO 입력 비교](comparison.md) | 소스 저장소에서 별도로 실행하는 재현 실험입니다. 두 프로젝트의 지정된 파일을 실행 시 내려받거나 로컬에서 읽습니다. | 실험용 외부 소스와 기록은 휠에 넣지 않습니다. |

Windows UI Automation용 Python 패키지는 [프로젝트 설정](../pyproject.toml)에 별도 설치 의존성으로 선언합니다. 외부 사전, 말뭉치, 모델 가중치 및 개인 설정 파일은 도깨비 배포 대상에서 제외합니다.

## 휠 검증

깨끗한 소스 체크아웃에서 다음 명령으로 빌드한 후 파일 목록을 확인합니다.

```powershell
python -m pip wheel --no-deps . -w dist
python -m zipfile -l (Get-Item dist/cueglide-*.whl).FullName
```

`.dist-info/licenses/` 아래에 프로젝트의 LICENSE와 NOTICE, OpenUltron의 LICENSE와 NOTICE, UFO의 LICENSE가 원본 경로 구조대로 있어야 합니다. 빌드에는 공개할 소스만 사용하고 개인 파일이 들어간 휠은 배포하지 않습니다.
