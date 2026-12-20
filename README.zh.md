[English](README.md) · [한국어](README.ko.md) · [日本語](README.ja.md) · [简体中文](README.zh.md)

# 도깨비 · DOKKAEBI


### 用对话操作 Windows，把控制权留给你。

[![Build installers](https://github.com/kangnam84/CueGlide/actions/workflows/release.yml/badge.svg)](https://github.com/kangnam84/CueGlide/actions/workflows/release.yml) [![Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue)](LICENSE) ![Windows 10/11](https://img.shields.io/badge/platform-Windows_10%2F11-0078D4) ![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB) ![Local first](https://img.shields.io/badge/local--first-38D6FF)

![Dokkaebi HUD demo](docs/assets/hud-hero.png)

> 蓝色 HUD 中的韩语优先 Windows 助手。HUD 2.0 是集成预览。截图中的审批、活动和遥测均为合成演示，不是实测性能或实际桌面操作的证据。

## 为什么选择 Dokkaebi

- **对话与上下文：** 通过 UIA 和屏幕视觉定位 Windows 目标。
- **审批分级：** Ask/Auto、限定范围的记忆审批、符合条件操作的频率自动允许；敏感操作仍需审批。
- **长任务：** 默认不限步骤，明确停止原因，保留管理员上限和无进展保护。
- **自动会话轮换：** 上下文达到阈值时摘要并交接；恢复的记录不授予批准。
- **迷你模式：** 审批、错误和交接时展开。
- **端点与 ACP 注册：** 无需固定部署主机。ACP 目前仅支持文本回复，不委派工具执行。
- **账户池：** 管理已注册的订阅账户和选择策略；仍需供应商认证并遵守条款。
- **输入中持续验证：** 检查打字时的屏幕状态及操作后的结果。
- **Council：** 可选审查、执行和协调角色。可能共用模型，不构成独立安全保证。
- **4种 UI 语言：** 韩语、英语、日语、简体中文。语音支持取决于浏览器。


## 三个对话场景

“크롬 열어줘”（打开 Chrome）→ 检查审批卡 →“거기서 주소창 찾아줘”（找到地址栏）→“거기 눌러”（点击）。截图用合成事件展示预期流程。

1. **HUD**

![HUD demo](docs/assets/hud-hero.png)

2. **Ask**

![Approval demo](docs/assets/hud-approval.png)

3. **Context / activity / telemetry**

![Activity demo](docs/assets/hud-telemetry.png)

## 快速开始

在 Windows 10/11、Edge、Python 3.11+ 的源码目录安装到自己的环境。可选 Dokkaebi.cmd 复用已有 OpenUltron 环境。

```powershell
python -m pip install -e .
python -m cueglide.hud
```

```powershell
.\Dokkaebi.cmd "C:\path\to\OpenUltron"
```

[Guide →](docs/guide/zh.md)

## 模型

在设置中注册本地 vLLM 等 OpenAI 兼容端点或本地 ACP 命令，可应用管理员主机策略。模型与视觉可用性取决于供应商。[模型集成](docs/models.md)。

## 架构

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

## 安全与隐私

本地优先不等于完全离线。远程模型可能接收对话和屏幕数据。云视觉默认关闭。Edge 语音经同意后可能向 Microsoft 发送音频。回环 HTTP 服务检查令牌和 Origin，请勿分享令牌。审批不能保证阻止所有语义错误。取消会丢弃迟到结果，但不保证停止供应商的计算或计费。

## 企业策略

示例：`%PROGRAMDATA%/Dokkaebi/policy.json`。管理员字段优先。空允许列表拒绝全部。请将示例模型主机替换为批准的端点。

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

## 路线图

可选 [Council](docs/multi-dokkaebi.md) 已实现审查角色。真实应用覆盖和独立模型配置验证仍在推进。

## 旧版面板

原 Tk 面板可通过 `python -m cueglide.hud --legacy` 启动。

## 贡献与许可

欢迎可复现的问题和假 desktop/model 测试。公开材料排除秘密信息、`.lab` 和 `*.local.*`。[Apache-2.0](LICENSE) · [NOTICE](NOTICE)。OpenUltron 是单独安装的宿主，不捆绑其源码、权重或图形资产。[来源与独立实现](docs/licensing.md)。

## 基准测试

合成 held-out 视觉：**40/40 命中，p50 323 ms**（323.3445 ms），固定生产模式。仅针对受控浏览器页面，不代表所有应用准确率。[方法和限制](docs/vision-perf.md)。**1,231 项测试通过**是团队先前集成运行报告，不是本次文档任务重跑结果或 CI 保证。

```powershell
python -m pytest tests -q -p no:asyncio
# Configured vision endpoint + benchmark Playwright/Pillow environment
python -c "from benchmark.vision_bench import heldout_bench; heldout_bench()"
```

## 执行模式比较

| Mode | Approval | Constraints |
|---|---|---|
| Ask | Per action / scoped remembered rules | Policy + sensitive-action gates |
| Auto | Eligible actions proceed | Policy + sensitive-action gates |
| Council (optional) | Adds role review | Cannot remove required approval |

[Contributing](CONTRIBUTING.md) · [Security](SECURITY.md)
