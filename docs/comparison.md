# Which Windows pointer path should a guide use?

For CueGlide, start with a control's current screen rectangle. Draw the guide on a separate overlay and leave the user's mouse alone. Refresh the target before an explicit click. The same target may move while someone reads the guide.

## A narrow replay

We ran selected input methods from two pinned projects against a recording mouse. Each row covers **six synthetic controls in three window positions**. A hit requires exactly one event of the correct kind inside the expected rectangle. A real operating system received zero mouse events.

| Input path | Point inside target | Click inside target |
| --- | ---: | ---: |
| [Windows-MCP Desktop](https://github.com/CursorTouch/Windows-MCP/blob/b4733e65edf49b401cb3dd507e6a8ef1daa4284d/src/windows_mcp/desktop/service.py#L875-L889) | 18/18 | 18/18 |
| [UFO ControlReceiver](https://github.com/microsoft/UFO/blob/eae3c0a8d168c47cb10df0652e293e092eda1078/ufo/automator/ui_control/controller.py#L347-L360) | 0/18 | 18/18 |

**Why the difference?** Windows-MCP resolves a label to a screen center. Its [zero-click path](https://github.com/CursorTouch/Windows-MCP/blob/b4733e65edf49b401cb3dd507e6a8ef1daa4284d/src/windows_mcp/desktop/service.py#L975-L988) moves the pointer. UFO's [MouseMoveCommand](https://github.com/microsoft/UFO/blob/eae3c0a8d168c47cb10df0652e293e092eda1078/ufo/automator/ui_control/controller.py#L990-L1019) divides window-local pixel coordinates by the window dimensions. In this revision, the receiver converts the resulting fractions to integers before scaling. A center at (526, 58) in a 1024 × 768 window becomes (0, 0) relative to the window. The [click method](https://github.com/microsoft/UFO/blob/eae3c0a8d168c47cb10df0652e293e092eda1078/ufo/automator/ui_control/controller.py#L113-L138) keeps floating-point fractions and reaches the target.

These numbers describe only the cited paths at those revisions. An alternative UFO tool or a future version may behave differently. The replay skips real UI discovery, permissions, focus, timing, full agent planning and task completion. No framework-wide ranking follows from these counts.

## Reproduce

From the repository root with Python 3.13, run the [replay](../benchmark/replay.py). It uses the standard library, downloads two source files from GitHub and verifies their SHA-256 digests before compiling only the named methods. It substitutes recorders for native inputs and supplies the same target centers in each project's coordinate convention.

```sh
python benchmark/replay.py
```

For offline replay, use checkouts of the revisions linked above.

```sh
python benchmark/replay.py --mcp path/to/Windows-MCP --ufo path/to/UFO
```

The default uses known target IDs. The fixtures cover the address bar, Back, Refresh, a PDF download, Next and Help. Window origins are (0, 0), (340, 120) and (−1400, 60). The third represents a display to the left.

An optional second run asks **one shared selector** to choose a label for each Korean or English query, then reuses those six decisions for both adapters. We observed 6/6 target selections on one local Qwen 27B run, producing the same table. That small sample does not measure general language quality.

Set `BENCH_BASE_URL` to a trusted OpenAI-compatible API base including `/v1`, `BENCH_MODEL` to the served model ID, and optionally `BENCH_API_KEY` in your environment. Only synthetic task text and labels are included in prompts.

```sh
python benchmark/replay.py --model
```
