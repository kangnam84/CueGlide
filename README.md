# 도깨비 · DOKKAEBI (CueGlide)

**[한국어 사용법과 OpenUltron 실행](README.ko.md)** · [Licenses](docs/licensing.md) · [Korean benchmark](docs/korean-results.md)

**Find a control in a Windows app. See where it is. Decide whether to click.**

[한국어 안내](README.ko.md) · [Try the practice window](#try-it) · [Pointer comparison](docs/comparison.md) · [Design notes](docs/guide.md)

![Illustration of Guide and Act on a fictional settings window](docs/cueglide.svg)

CueGlide draws a mint outline around a named button, tab or link in an existing window. Your mouse stays put. Want help clicking it? Choose **실행 준비**, inspect the violet outline, then confirm one left click within 15 seconds.

**Windows desktop preview · English and Korean · No account or model needed for Find**

## OpenUltron guide mode

Run `Dokkaebi.cmd "D:\Apps\OpenUltron"` with a trusted installation containing its own .venv, Tk and uiautomation. The launcher imports the installed brain and routes its reply events to the native guide panel in this process only. The original HUD, Pilot, voice and automatic tool execution stay outside this mode. The standalone demo below uses the same panel without the host.

## Try it

On Windows 10/11 with Python 3.11–3.13 and Tk, [download the source](https://github.com/kangnam84/CueGlide/archive/refs/heads/main.zip), extract it, and double-click **Start.cmd**. The launcher creates a project-local environment on first run and installs the Windows UI Automation dependency from PyPI. Or use PowerShell in the extracted folder.

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install .
.\.venv\Scripts\python.exe -m cueglide
```

1. Click **연습 시작**. A separate window opens with a disposable **Appearance / 모양** checkbox.
2. Check the mint outline. The checkbox should still be empty. Move the two windows apart if they overlap.
3. Choose **실행 준비** and press **Esc** in CueGlide. Nothing should change.
4. Choose **위치 찾기** again to refresh the cancelled selection, then **실행 준비** and **1회 클릭**. Watch the checkbox change.

To try your own app, leave it visible, choose **창 목록 새로고침**, pick its window, and enter a whole button name or supported alias. **위치 찾기** with an empty field lists accessible controls. Select a row to highlight it. Duplicate labels stay separate.

Press **Enter** to send your message and up to eight prior messages to the configured endpoint without a modal prompt. Shift+Enter inserts a newline. Open **마우스 안내** for on-screen guidance. Type **크롬 열어줘** or **엣지 열어줘** and approve the browser action separately within 15 seconds. Only a verified foreground browser counts as success.

With the optional voice dependencies and DOKKAEBI_VOICE_MODEL set to a local multilingual faster-whisper directory, **음성 입력** captures six seconds into an editable draft. Otherwise it requests Windows dictation (Win+H) after consent. Speech may be sent to Microsoft. Stop dictation and review the text before sending. **마우스 이동** moves the pointer to the previewed control without clicking. Hover may open menus. Search again to prepare a separate click.

## Task desk

Open **연습 시작** (Practice), then **작업과 대화** (Tasks and chat). Select **예시** and **계획 확인** to preview two checkbox goals. Each click requires a new 15-second approval. The desk checks the result before showing the next target. If evidence is missing, use **화면 재확인** to observe again without repeating input. The desk also supports text chat, validated plan drafts and explicitly saved notes protected by Windows DPAPI. [Korean walkthrough](README.ko.md#작업과-대화)

## Ask a local model

For a question like “Where do I change the theme?”, configure an OpenAI-compatible chat endpoint such as vLLM. Replace these examples with your base URL and served model name.

```powershell
$env:CUEGLIDE_BASE_URL = "http://127.0.0.1:8000/v1"
$env:CUEGLIDE_MODEL = "your-served-model"
.\.venv\Scripts\python.exe -m cueglide
```

Use **모델로 찾기** and review the destination. If required, supply `CUEGLIDE_API_KEY` via your environment. **위치 찾기** runs locally. **모델로 찾기** sends your question and up to 100 control names and roles from the selected window after confirmation. Labels may include private text. Use a trusted endpoint and HTTPS for remote servers. The model can nominate one existing index. It cannot supply coordinates, scripts, or click permissions.

## Limits worth knowing

- A task can contain up to six steps in one window. Typing, dictation and unattended clicks are outside this release.
- Windows UI Automation must expose a named, enabled control. Custom canvases, elevated apps, hidden tabs and some browser controls may be unavailable. The scan skips password nodes and edit fields except recognized browser toolbar address bars and is bounded to 200 targets.
- Guide outlines a snapshot. Run Find again after scrolling. Act checks the foreground window, control identity, bounding box and hit point before sending input. A page can still change during a click. Avoid sensitive actions. Checkbox transitions and newly visible expected labels provide limited evidence of progress.
- Press Esc while CueGlide has focus to clear a preview. Moving the pointer during the final check can also cancel the click.

## Evidence and origins

The [replay](docs/comparison.md) compares specific Windows-MCP and Microsoft UFO input methods on synthetic targets. [Clicky](docs/guide.md) inspired the separate visual guide. [OpenUltron](https://github.com/codeWithNitish01/OpenUltron) inspired the experiment after a Korean browser command got stuck in a confirmation loop. CueGlide uses its own Windows UI Automation adapter. The standalone demo does not require those projects or a browser extension.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe benchmark/replay.py
```

The replay fetches two pinned source files. To exercise a real mouse click on the disposable checkbox, set `CUEGLIDE_LIVE_TEST=1` before running the tests on an unlocked Windows desktop.

**Found a control that is hard to point at?** Share the app version, display scaling, control type and expected result in an issue. Please omit window titles, private screenshots and credentials.
