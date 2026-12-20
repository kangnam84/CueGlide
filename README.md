[English](README.md) · [한국어](README.ko.md) · [日本語](README.ja.md) · [简体中文](README.zh.md)

# 도깨비 · DOKKAEBI


### Your words. Your Windows. Your control.

[![Build installers](https://github.com/kangnam84/CueGlide/actions/workflows/release.yml/badge.svg)](https://github.com/kangnam84/CueGlide/actions/workflows/release.yml) [![Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue)](LICENSE) ![Windows 10/11](https://img.shields.io/badge/platform-Windows_10%2F11-0078D4) ![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB) ![Local first](https://img.shields.io/badge/local--first-38D6FF)

![Dokkaebi HUD demo](docs/assets/hud-hero.png)

> Korean-first Windows assistance in a blue HUD. HUD 2.0 is an integration preview. Images show synthetic demo approvals, activity and telemetry, not measured performance or real desktop actions.

## Why Dokkaebi?

- **Speak, then keep going.** Context-aware Windows actions with UIA and vision grounding.
- **Approval tiers.** Ask/Auto, narrowly scoped remembered approvals and frequency-based auto-allow for eligible actions; sensitive actions keep their gates.
- **Long-running tasks.** Unlimited steps by default, explicit stop reasons, administrator caps and no-progress safeguards.
- **Sessions that roll forward.** Automatic context-threshold handoffs, summaries and restored history; restored records never grant approval.
- **Stay out of the way.** Mini mode expands for approvals, errors and handoffs.
- **Bring your provider.** Register endpoints or local ACP agents; no built-in deployment host required. ACP currently returns text and does not execute delegated tools.
- **Account pool.** Manage registered subscription accounts and selection strategy; provider authentication and terms still apply.
- **Verify while typing.** Continuous screen-state checks during input, plus post-action checks.
- **Multi-Dokkaebi Council.** Optional guardian, executor and coordinator review; roles may share one model and are not independent safety guarantees.
- **Four UI languages.** Korean, English, Japanese and Simplified Chinese. Voice support depends on the browser.


## Three moments, one conversation

“크롬 열어줘” (open Chrome) → review approval → “거기서 주소창 찾아줘” (find its address bar) → “거기 눌러” (click it). Screenshots replay synthetic events illustrating the intended workflow.

1. **HUD**

![HUD demo](docs/assets/hud-hero.png)

2. **Ask**

![Approval demo](docs/assets/hud-approval.png)

3. **Context / activity / telemetry**

![Activity demo](docs/assets/hud-telemetry.png)

## Quick start

Source checkout: Windows 10/11, Edge, Python 3.11+. Install in your own environment. The optional Dokkaebi.cmd launcher reuses an existing OpenUltron environment.

```powershell
python -m pip install -e .
python -m cueglide.hud
```

```powershell
.\Dokkaebi.cmd "C:\path\to\OpenUltron"
```

[Guide →](docs/guide/en.md)

## Models

Register an OpenAI-compatible endpoint (including local vLLM) or a local ACP command in settings. Apply administrator host policy as needed. Model and vision availability depend on the registered provider. [Model integration](docs/models.md).

## Architecture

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

## Security & privacy

Local-first is not offline-only. Remote models can receive conversation and screen data. Cloud vision defaults off. Edge voice requires consent and may send audio to Microsoft. The loopback HTTP service checks tokens and request origin; keep its token private. Approval cannot guarantee prevention of every semantic mistake. Cancellation discards late results but does not guarantee provider computation or billing stops.

## Enterprise policy

Example: `%PROGRAMDATA%/Dokkaebi/policy.json`. Administrator fields take precedence. Empty allowlists deny all. Replace the example model host with your approved endpoint.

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

## Roadmap

The optional [Council](docs/multi-dokkaebi.md) implements review roles. Broader real-app validation and independently configured reviewers remain ongoing work.

## Legacy panel

The earlier Tk panel remains available with `python -m cueglide.hud --legacy`.

## Contributing & license

Contribute reproducible reports and fake-desktop/model tests. Exclude secrets, `.lab` and `*.local.*` from public artifacts. [Apache-2.0](LICENSE) · [NOTICE](NOTICE). OpenUltron is a separately installed host; its source, weights and graphical assets are not bundled. See [attribution and independently implemented references](docs/licensing.md).

## Benchmarks

Held-out synthetic vision: **40/40 hits, p50 323 ms** (323.3445 ms), frozen production schema. Controlled browser pages, not universal desktop accuracy. [Method and limitations](docs/vision-perf.md). The team reported **1,231 passing tests** in its integration run; this is a historical snapshot, not a CI guarantee or a fresh run by this documentation task.

```powershell
python -m pytest tests -q -p no:asyncio
# Configured vision endpoint + benchmark Playwright/Pillow environment
python -c "from benchmark.vision_bench import heldout_bench; heldout_bench()"
```

## Compare execution modes

| Mode | Approval | Constraints |
|---|---|---|
| Ask | Per action / scoped remembered rules | Policy + sensitive-action gates |
| Auto | Eligible actions proceed | Policy + sensitive-action gates |
| Council (optional) | Adds role review | Cannot remove required approval |

[Contributing](CONTRIBUTING.md) · [Security](SECURITY.md)
