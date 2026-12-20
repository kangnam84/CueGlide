#ifndef Payload
  #define Payload "..\..\.lab\package-check\output\app"
#endif
[Setup]
AppId=DokkaebiHUD
AppName=도깨비
AppVersion=0.4.0
DefaultDirName={localappdata}\Programs\Dokkaebi
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputBaseFilename=Dokkaebi-Setup
OutputDir=..\..\.lab\installer
UninstallDisplayName=도깨비
Compression=lzma2
SolidCompression=yes
; TODO: Authenticode signing with protected release certificate.
[Files]
Source: "{#Payload}\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion
[Icons]
Name: "{userprograms}\도깨비"; Filename: "{app}\Dokkaebi.cmd"; WorkingDir: "{app}"
[Messages]
WelcomeLabel2=도깨비 HUD를 설치합니다. Microsoft Edge가 필요합니다.%n%n회사 관리자 정책 폴더 및 실행 제한은 IT 관리자에게 문의하세요. 이 설치 프로그램은 정책을 변경하지 않습니다.
