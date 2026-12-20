# 도깨비 HUD 설치

Windows x64: Dokkaebi-Setup.exe 하나로 현재 사용자에게 설치합니다. Microsoft Edge가 필요하며 설치 위치는 `%LOCALAPPDATA%\Programs\Dokkaebi`입니다. 시작 메뉴의 **도깨비**로 실행하고 Windows 앱 설정에서 제거합니다. Python을 별도로 설치할 필요가 없습니다. 회사 관리자 정책 폴더와 실행 제한은 IT 관리자에게 문의하세요. 설치 프로그램은 관리자 정책을 변경하지 않습니다.

실행 명령은 내장 `pythonw.exe -m cueglide.hud`입니다. 설정 > 모델 서버에서 OpenAI 호환 또는 ACP 서버를 등록하거나 관리자가 배포한 정책을 사용하세요. 서버 키는 Windows DPAPI로 보호되는 쓰기 전용 방식으로 저장되며 저장된 원문 키를 다시 표시하지 않습니다. Claude/Codex 구독 연결과 Gemini 키는 모델 서버 등록과 별도 항목입니다. 등록 후 상단 모델 메뉴에서 사용 가능한 모델을 선택하세요. 진행 중인 작업은 먼저 정지합니다. 서버의 위치와 데이터 처리 정책을 확인하세요. “로컬” 표시는 이 PC 안에서만 처리한다는 보장이 아닙니다. 클라우드 모델에는 대화와 허용된 화면 이미지가 외부로 전송될 수 있습니다. 비활성 모델의 사유와 관리자 제한을 확인하세요. 개인 키는 배포물에 넣지 마세요. 서명은 TODO이며 공개 릴리스 전 Authenticode 서명과 검증이 필요합니다.


## Model setup · English

Register an OpenAI-compatible or ACP server in Settings > Model servers, or use servers provided by administrator policy. Server keys are stored write-only with Windows DPAPI protection; saved plaintext keys are not displayed again. Claude/Codex subscriptions and the Gemini key are separate settings, not model-server registration. Then choose an available model from the top model menu; stop any current task first. Check where the server runs and how it handles data. A “local” label does not guarantee processing only on this PC. Cloud models may receive conversations and permitted screen images externally. Read unavailable-model reasons and administrator restrictions.

## モデル設定 · 日本語

設定 > モデルサーバーでOpenAI互換またはACPサーバーを登録するか、管理者ポリシーで配布されたサーバーを使用します。サーバーキーはWindows DPAPIで保護された書き込み専用方式で保存され、保存済みキーの平文は再表示しません。Claude/Codexのサブスクリプション接続とGeminiキーは、モデルサーバー登録とは別の設定です。登録後、上部メニューで利用可能なモデルを選びます。実行中の作業は先に停止してください。サーバーの場所とデータ処理方針を確認します。「ローカル」という表示は、このPC内だけでの処理を保証しません。クラウドモデルには会話と許可された画面画像が外部送信される場合があります。利用不可の理由と管理者の制限を確認してください。

## 模型设置 · 简体中文

在设置 > 模型服务器中注册OpenAI兼容或ACP服务器，或使用管理员策略下发的服务器。服务器密钥以只写方式保存，并由Windows DPAPI保护；保存后不会再次显示明文密钥。Claude/Codex订阅连接和Gemini密钥属于独立设置，不是模型服务器注册项。注册后从顶部模型菜单选择可用模型；请先停止当前任务。确认服务器位置和数据处理政策。“本地”标签不保证仅在此电脑处理。云端模型可能接收对话和获准的屏幕图像。请查看模型不可用原因和管理员限制。

## 빌드 담당자

Windows 빌드에는 Python 3.13.14 x64(Tk 포함), setuptools>=77, wheel이 필요합니다. `packaging/windows/build.ps1 -Python <python.exe> -Output <새 임시 폴더>`를 실행한 뒤 `ISCC /DPayload=<출력>/app packaging/windows/dokkaebi.iss`를 실행합니다. 런타임 의존성은 PyPI에서 uiautomation==2.0.29와 comtypes==1.5.0만 pip --target으로 설치합니다. OpenUltron venv는 복사하지 않습니다. Python embeddable zip은 python.org에서 다운로드하고 고정 SHA256으로 검사합니다. 고정 해시는 이번 공식 HTTPS 다운로드에서 채취한 값이며 별도 서명 검증을 대체하지 않습니다. 이미 받은 zip은 -EmbedZip으로 전달합니다.

내장 Python에 없는 Tk를 같은 버전의 로컬 Python에서 복사합니다. Python 및 의존성 라이선스/dist-info를 보존합니다. 공개 전 전체 라이선스, 비밀정보, .lab 및 *.local.* 미포함 여부를 별도로 감사해야 합니다. manifest.json에는 payload 파일 해시가 기록됩니다. 압축 전 app 폴더가 40,000,000바이트 이상이면 빌드가 실패합니다. 임시 source/wheels와 다운로드 ZIP은 설치 파일에 포함하지 않습니다.

macOS는 **검증되지 않은 초안**입니다. 기존 Python/Tk 앱 구조를 유지할 수 있는 py2app을 선택했으며 빌드 환경에만 필요합니다. macOS 빌드 환경에 py2app이 필요합니다. macOS에서 `bash packaging/macos/build.sh`로 앱 ZIP을 만듭니다. PLATFORM 팀의 macOS 백엔드가 전제이며 이 Windows PC에서는 검증할 수 없습니다. ZIP에서 앱을 꺼내 응용 프로그램으로 이동하는 방식이며 설치 마법사는 아닙니다. 시스템 설정 → 개인정보 보호 및 보안에서 손쉬운 사용과 필요시 화면 기록을 허용하고 앱을 재시작하세요. Apple Events 문구만으로 이 권한들이 부여되지는 않습니다. 코드 서명·공증·Gatekeeper 및 브라우저 실행 검증은 TODO입니다.

CI는 push/tag에서만 빌드를 시도하며 이번 작업에서는 실행하지 않습니다. Windows CI는 pip로 빌드 도구와 런타임 의존성을 준비하고 Chocolatey로 Inno Setup을 설치하여 EXE를 생성합니다. macOS CI는 py2app을 준비합니다. 로컬 PC에는 Inno Setup을 설치하지 않습니다. CI 자체는 아직 실행·검증하지 않았습니다.


