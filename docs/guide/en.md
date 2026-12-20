# Dokkaebi HUD 2.0 guide

[한국어](ko.md) · [English](en.md) · [日本語](ja.md) · [简体中文](zh.md)

## 1. One-minute start
On Windows, extract the source and prepare a trusted OpenUltron installation with Tk and uiautomation. Run `Dokkaebi.cmd "D:\Apps\OpenUltron"` from the repository, replacing the path. The launcher uses that installation's Python; it does not install dependencies. Type “안녕” in the Edge window. Models and administrator allowlists must be configured for full functionality.

## 2. Screen layout
The central core shows idle, listening, thinking, acting and approval states. Conversation is on the left; context, activity and telemetry are on the right. Telemetry shows CPU, memory and model latency. Use the bottom command bar. Missing readings do not mean zero.

## 3. Conversation and actions
Enter sends; Shift+Enter adds a line. Enter during Korean IME composition does not send. Esc or Stop cancels the request and pending approval. It cannot undo completed actions or external transmissions.

## 4. Auto and Ask
Ask is the default and requests approval for opening apps, clicking and typing. Auto executes ordinary actions directly. Payment, purchase, transfer, deletion, sending and dangerous key combinations still require approval. High-risk approval requires a click, not Enter. Password entry is refused by the tool even after approval. Approval expires after 60 seconds.

## 5. Continue with context
Try “크롬 열어줘”, then “거기서 주소창 찾아줘” and “거기 눌러” (open Chrome, find its address bar, click there). Check the context window, target and blue highlight before clicking. Search again by name if wrong; use New conversation for a different task. Compound requests are limited without a model.

## 6. Screen vision
A connected vision model can find elements absent from the accessibility tree. Images are sent to the model server. Covered or minimized windows and incorrect location estimates can cause failure. Bring the window forward and search again. Vision alone does not prove success or safety. Cloud vision enforcement across all paths still requires integration validation.

## 7. Voice
Hold Space outside text fields and buttons, or click the core or microphone. First use requires consent: audio may be sent to Microsoft. Recognition currently uses Korean (ko-KR). Recognized text is sent automatically by default; disable this in settings if preferred. Use text when voice is unavailable. Browser enforcement of administrator voice restrictions requires deployment validation.

## 8. Model selection
Register an OpenAI-compatible or ACP server in Settings > Model servers, or use servers provided by administrator policy. Server keys are stored write-only with Windows DPAPI protection; saved plaintext keys are not displayed again. Claude/Codex subscriptions and the Gemini key are separate settings, not model-server registration. Then choose an available model from the top model menu; stop any current task first. Check where the server runs and how it handles data. A “local” label does not guarantee processing only on this PC. Cloud models may receive conversations and permitted screen images externally. Read unavailable-model reasons and administrator restrictions.

## 9. Administrator policy and audit
See [enterprise policy](../enterprise.md). Administrator fields take precedence. Empty app and model-host allowlists block access. Invalid policy uses safe defaults that lock Ask and restrict voice. Audit metadata is stored in `%LOCALAPPDATA%/Dokkaebi/audit` for 30 days, excluding conversation text and images. Logs are not tamper-proof. End-to-end enforcement requires deployment integration validation.

## 10. Privacy
Conversation and window/target context may reach the selected model. The vision module processes images in memory and currently does not save them to disk. This does not guarantee provider retention behavior. Close sensitive windows and use authorized material only. Esc cannot recall transmitted data.

## 11. Troubleshooting FAQ
1. No window? Check the OpenUltron path and its Tk/uiautomation environment.
2. No model? Read the model-menu reason and check administrator host allowlists. Local rules are limited.
3. Auto unavailable? Ask may be enforced or policy invalid. Contact your administrator.
4. Wrong target? Make the window visible and search by its exact name again.
5. No voice? Check Edge microphone permission and consent; use text instead.
6. Enter ignored? Finish IME composition. High-risk approval requires a click.
7. Activity after Stop? Already-started computation, billing or actions cannot be undone by cancellation.
8. Vision or model blocked? Check policy, connectivity, key and budget reasons. Do not reset the budget ledger arbitrarily.

## 12. Shortcuts
| Key | Action |
|---|---|
| Enter | Send / allow ordinary approval |
| Shift+Enter | New line |
| Esc | Stop / cancel approval / exit tour |
| Hold Space | Voice outside text fields and buttons |
| Tab / Shift+Tab | Move between controls |

Sources: [contract](../hud-contract.md), [models](../models.md), [vision](../vision.md), [policy](../enterprise.md). Tour replay is available once connected to settings.

