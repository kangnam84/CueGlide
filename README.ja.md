[English](README.md) · [한국어](README.ko.md) · [日本語](README.ja.md) · [简体中文](README.zh.md)

# 도깨비 · DOKKAEBI


### 言葉を操作へ。主導権はあなたに。

[![Build installers](https://github.com/kangnam84/CueGlide/actions/workflows/release.yml/badge.svg)](https://github.com/kangnam84/CueGlide/actions/workflows/release.yml) [![Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue)](LICENSE) ![Windows 10/11](https://img.shields.io/badge/platform-Windows_10%2F11-0078D4) ![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB) ![Local first](https://img.shields.io/badge/local--first-38D6FF)

![Dokkaebi HUD demo](docs/assets/hud-hero.png)

> 青い HUD の韓国語中心 Windows アシスタント。HUD 2.0 は統合プレビューです。画像の承認・活動・計測値は合成デモであり、実測性能や実際の操作の証拠ではありません。

## Dokkaebi を選ぶ理由

- **会話と文脈：** UIA と画面ビジョンで Windows の対象を見つけます。
- **承認階層：** Ask/Auto、限定範囲の記憶済み承認、適格操作の頻度ベース自動許可。機密操作の承認は維持します。
- **長いタスク：** 既定で無制限のステップ、停止理由、管理者上限、進展停止の検知。
- **自動セッション交代：** 文脈の閾値で要約・引き継ぎ。復元記録は承認を付与しません。
- **ミニモード：** 承認・エラー・引き継ぎ時に展開。
- **接続先と ACP 登録：** 固定配備ホスト不要。ACP は現在テキスト応答のみで、ツール実行は委任しません。
- **アカウントプール：** 登録した契約アカウントと選択戦略を管理。認証と提供者の規約は引き続き適用。
- **入力中の連続検証：** タイピング中の画面状態と操作後の結果を確認。
- **Council：** 審査・実行・調整の任意レビュー。同じモデルを使う場合があり、独立した安全保証ではありません。
- **4言語 UI：** 韓国語・英語・日本語・簡体字中国語。音声はブラウザー依存。


## 会話の3シーン

「크롬 열어줘」（Chrome を開く）→ 承認 →「거기서 주소창 찾아줘」（アドレスバーを探す）→「거기 눌러」（クリック）。想定フローを合成イベントで再生します。

1. **HUD**

![HUD demo](docs/assets/hud-hero.png)

2. **Ask**

![Approval demo](docs/assets/hud-approval.png)

3. **Context / activity / telemetry**

![Activity demo](docs/assets/hud-telemetry.png)

## クイックスタート

Windows 10/11、Edge、Python 3.11+ のソースを自分の環境にインストール。任意の Dokkaebi.cmd は既存の OpenUltron 環境を再利用します。

```powershell
python -m pip install -e .
python -m cueglide.hud
```

```powershell
.\Dokkaebi.cmd "C:\path\to\OpenUltron"
```

[Guide →](docs/guide/ja.md)

## モデル

設定でローカル vLLM などの OpenAI 互換接続先、またはローカル ACP コマンドを登録。管理者ホスト規則を適用できます。モデルとビジョンの可用性は提供者次第です。[モデル統合](docs/models.md)。

## アーキテクチャ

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

## セキュリティとプライバシー

ローカル優先は完全オフラインではありません。遠隔モデルへ会話・画面を送る場合があります。クラウドビジョンは既定で無効。Edge 音声は同意後 Microsoft へ送信される可能性があります。ループバック HTTP はトークンと Origin を確認。トークンは秘密にしてください。承認は全ての意味的誤りを防ぐ保証ではありません。取消後の結果は破棄しますが、プロバイダーの計算・課金停止は保証しません。

## 企業向けポリシー

例：`%PROGRAMDATA%/Dokkaebi/policy.json`。管理者フィールドが優先。空の許可リストは全拒否です。例のモデルホストを承認済みエンドポイントへ置き換えてください。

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

## ロードマップ

任意の [Council](docs/multi-dokkaebi.md) にレビュー役割を実装。実アプリ検証の拡大と独立モデル構成の検証は継続中です。

## 旧パネル

従来の Tk パネルは `python -m cueglide.hud --legacy` で起動できます。

## 貢献とライセンス

再現可能な報告と偽 desktop/model テストを歓迎します。秘密情報・`.lab`・`*.local.*` は公開物から除外。[Apache-2.0](LICENSE) · [NOTICE](NOTICE)。OpenUltron は別途インストールするホストで、ソース・重み・画像資産は同梱しません。[出典と独立実装](docs/licensing.md)。

## ベンチマーク

合成 held-out ビジョン：**40/40、p50 323 ms**（323.3445 ms）、固定本番スキーマ。制御されたブラウザーページであり、全アプリの精度ではありません。[方法と限界](docs/vision-perf.md)。**1,231 テスト成功**はチームの過去の統合実行報告で、この文書作業での再実行や CI 保証ではありません。

```powershell
python -m pytest tests -q -p no:asyncio
# Configured vision endpoint + benchmark Playwright/Pillow environment
python -c "from benchmark.vision_bench import heldout_bench; heldout_bench()"
```

## 実行モード比較

| Mode | Approval | Constraints |
|---|---|---|
| Ask | Per action / scoped remembered rules | Policy + sensitive-action gates |
| Auto | Eligible actions proceed | Policy + sensitive-action gates |
| Council (optional) | Adds role review | Cannot remove required approval |

[Contributing](CONTRIBUTING.md) · [Security](SECURITY.md)
