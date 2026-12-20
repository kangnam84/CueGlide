# 도깨비 HUD 설치

Windows x64: Dokkaebi-Setup.exe 하나로 현재 사용자에게 설치합니다. Microsoft Edge가 필요하며 설치 위치는 `%LOCALAPPDATA%\Programs\Dokkaebi`입니다. 시작 메뉴의 **도깨비**로 실행하고 Windows 앱 설정에서 제거합니다. Python을 별도로 설치할 필요가 없습니다. 회사 관리자 정책 폴더와 실행 제한은 IT 관리자에게 문의하세요. 설치 프로그램은 관리자 정책을 변경하지 않습니다.

실행 명령은 내장 `pythonw.exe -m cueglide.hud`입니다. 모델은 기존 CUEGLIDE_BASE_URL, CUEGLIDE_MODEL, CUEGLIDE_API_KEY 설정을 사용합니다. 개인 키는 배포물에 넣지 마세요. 서명은 TODO이며 공개 릴리스 전 Authenticode 서명과 검증이 필요합니다.

## 빌드 담당자

Windows 빌드에는 Python 3.13.14 x64(Tk 포함), setuptools>=77, wheel이 필요합니다. `packaging/windows/build.ps1 -Python <python.exe> -Output <새 임시 폴더>`를 실행한 뒤 `ISCC /DPayload=<출력>/app packaging/windows/dokkaebi.iss`를 실행합니다. 런타임 의존성은 PyPI에서 uiautomation==2.0.29와 comtypes==1.5.0만 pip --target으로 설치합니다. OpenUltron venv는 복사하지 않습니다. Python embeddable zip은 python.org에서 다운로드하고 고정 SHA256으로 검사합니다. 고정 해시는 이번 공식 HTTPS 다운로드에서 채취한 값이며 별도 서명 검증을 대체하지 않습니다. 이미 받은 zip은 -EmbedZip으로 전달합니다.

내장 Python에 없는 Tk를 같은 버전의 로컬 Python에서 복사합니다. Python 및 의존성 라이선스/dist-info를 보존합니다. 공개 전 전체 라이선스, 비밀정보, .lab 및 *.local.* 미포함 여부를 별도로 감사해야 합니다. manifest.json에는 payload 파일 해시가 기록됩니다. 압축 전 app 폴더가 40,000,000바이트 이상이면 빌드가 실패합니다. 임시 source/wheels와 다운로드 ZIP은 설치 파일에 포함하지 않습니다.

macOS는 **검증되지 않은 초안**입니다. 기존 Python/Tk 앱 구조를 유지할 수 있는 py2app을 선택했으며 빌드 환경에만 필요합니다. macOS 빌드 환경에 py2app이 필요합니다. macOS에서 `bash packaging/macos/build.sh`로 앱 ZIP을 만듭니다. PLATFORM 팀의 macOS 백엔드가 전제이며 이 Windows PC에서는 검증할 수 없습니다. ZIP에서 앱을 꺼내 응용 프로그램으로 이동하는 방식이며 설치 마법사는 아닙니다. 시스템 설정 → 개인정보 보호 및 보안에서 손쉬운 사용과 필요시 화면 기록을 허용하고 앱을 재시작하세요. Apple Events 문구만으로 이 권한들이 부여되지는 않습니다. 코드 서명·공증·Gatekeeper 및 브라우저 실행 검증은 TODO입니다.

CI는 push/tag에서만 빌드를 시도하며 이번 작업에서는 실행하지 않습니다. Windows CI는 pip로 빌드 도구와 런타임 의존성을 준비하고 Chocolatey로 Inno Setup을 설치하여 EXE를 생성합니다. macOS CI는 py2app을 준비합니다. 로컬 PC에는 Inno Setup을 설치하지 않습니다. CI 자체는 아직 실행·검증하지 않았습니다.

