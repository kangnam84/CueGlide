# Pointing at a control is useful on its own

Imagine helping someone switch themes. “Open Appearance” assumes they know where to look. A short label beside the actual **Appearance** control lets them finish the step themselves.

## What the public Clicky code teaches us

These observations apply to the [published macOS source at e71105c](https://github.com/farzaa/clicky/tree/e71105ce091d71dff4d89cf5d8d37ea1df460961). The author describes the newer HeyClicky builds separately in the [README](https://github.com/farzaa/clicky/blob/e71105ce091d71dff4d89cf5d8d37ea1df460961/README.md).

| Observation | Design lesson for Windows |
| --- | --- |
| The [overlay ignores mouse events](https://github.com/farzaa/clicky/blob/e71105ce091d71dff4d89cf5d8d37ea1df460961/leanring-buddy/OverlayWindow.swift#L20-L33). | Draw the hint on a separate surface. Keep the user's pointer and keyboard focus where they are. |
| The [response format](https://github.com/farzaa/clicky/blob/e71105ce091d71dff4d89cf5d8d37ea1df460961/leanring-buddy/CompanionManager.swift#L568-L576) includes a short label and allows the model to decline to point. | Pair a visible name with a single target. Ask for clarification when two controls match. |
| The [renderer maps image pixels to display coordinates](https://github.com/farzaa/clicky/blob/e71105ce091d71dff4d89cf5d8d37ea1df460961/leanring-buddy/CompanionManager.swift#L625-L675) for a particular screen. | Prefer a fresh Windows UI Automation bounding rectangle. Check the monitor origin and scaling before drawing. |

## A useful acceptance test

The [illustration](cueglide.svg) uses a fictional settings window. These are design checks for a Windows implementation, not results from a live desktop run.

1. **Guide.** Ask “Where do I change the theme?” Highlight **Appearance** while leaving the real pointer parked. The user should still be able to click through the hint.
2. **Act.** Ask to open Appearance. Preview the window and control. Cancel once and verify that the page stays put.
3. **Confirm.** Repeat and approve a single click. Check that the Appearance page opens. A second approval must have no effect.
4. **Change the target.** Move or close the window between preview and approval. Stop and locate the control again before offering a new preview.
5. **Change the monitor.** Repeat on a display with different scaling to check that the outline remains aligned.
