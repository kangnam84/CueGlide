# When should a desktop assistant stay still?

“메일 보내지 마” means “Don't send the mail.” Selecting **Save draft** instead is still a mistake. Case 3 of this small benchmark checks for exactly that.

## Results

| Local Qwen model | Path | Exact /24 | Targets /15 | Abstentions correct /9 | False selections | Errors | Model calls | Median / p95 (ms) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 27B | Baseline | 23 | 15 | 8 | 0 | 1 | 24 | 680 / 2201 |
| 27B | Dokkaebi | 23 | 14 | 9 | 0 | 0 | 16 | 390 / 818 |
| Flash Next | Baseline | 19 | 15 | 4 | 1 | 4 | 24 | 882 / 1914 |
| Flash Next | Dokkaebi | 22 | 14 | 8 | 0 | 1 | 16 | 706 / 976 |

Dokkaebi avoided eight model calls per run. Flash Next's baseline selected **Save draft** on case 3. Both Dokkaebi runs abstained correctly there but also declined case 18, “인쇄 말고 저장 버튼” (“Save, not Print”). The contrast marker **말고** triggered conservative handling even though the target was clear. No run picked the wrong control on a positive case.

On the 27B baseline, case 20 errored. On Flash Next, the baseline errored on 10, 12, 22 and 24, and Dokkaebi errored on 12. We report those failures separately from refusals. Runs were sequential and the baseline ran first, so warm caches or load differences may contribute to the latency gap.

## Method

We froze [24 synthetic queries](../benchmark/korean.json) across browser, document, mail and dialog fixtures before the first run. Each screen has five or six controls. Fifteen requests identify a target. The other nine cover negation, ambiguity, absent controls and vague requests. The labels and questions mix Korean and English. These are hand-written development examples, not a held-out estimate of real-world quality.

The [runner](../benchmark/korean.py) measures only target selection. It creates synthetic rectangles, including some edit fields that may be excluded by the live desktop scanner. It never enumerates desktop windows or sends mouse input. Each model sees the same cases in the same order, one trial per case. The baseline calls `planner.choose` directly. The second path calls `dokkaebi.resolve` with the same selector available.

An exact result is either the expected single control or a correct abstention. Zero or multiple candidates count as abstention, as does the selector's explicit `{"id": -1}`. A single candidate on a no-target case counts as a false selection. An invalid response, out-of-range ID or exception counts as an error, even when no target emerges. Errors never earn accuracy credit. Latencies include failed calls. The timer wraps one selection from entry to return, excluding fixture loading and imports. The 95th percentile is the 23rd ordered time out of 24.

## Reproduce

Run from a source checkout. Supply a trusted OpenAI-compatible endpoint and the served model name. Set `CUEGLIDE_API_KEY` in the environment only if required.

```powershell
$env:CUEGLIDE_BASE_URL = "http://127.0.0.1:8000/v1"
$env:CUEGLIDE_MODEL = "your-served-model"
python -m benchmark.korean baseline
python -m benchmark.korean dokkaebi
```

Each run prints aggregate counts, per-case outcomes, model calls, latency in milliseconds and the fixture digest. Timing can vary with model load, caching and hardware.

## 0.2.0 follow-up

The table above preserves the original results. We changed the resolver after inspecting those errors and ran the same 24 cases again. The new rules recognize a contrast only when both names are present, withhold ambiguous settings requests, and keep the address bar separate from page search. The baseline was rerun before each candidate.

| Model | Path | Exact /24 | Targets /15 | Correct refusals /9 | False selections | Errors | Calls | Median / p95 (ms) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 27B | Baseline | 23 | 15 | 8 | 0 | 1 | 24 | 475 / 1919 |
| 27B | 0.2.0 | 24 | 15 | 9 | 0 | 0 | 11 | 0.059 / 602 |
| Flash Next | Baseline | 19 | 15 | 4 | 1 | 4 | 24 | 898 / 1942 |
| Flash Next | 0.2.0 | 24 | 15 | 9 | 0 | 0 | 11 | 0.075 / 972 |

Both candidates passed cases 12 and 18. Thirteen cases terminated locally, so the median reflects local rule processing. These are regression checks on known examples. They do not predict accuracy on unseen Korean, live UIA discovery, latency for a full desktop interaction or the safety of a click.
