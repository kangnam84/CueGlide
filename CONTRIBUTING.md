# Contributing

Start with a reproducible issue or a small pull request. Describe the user-visible problem, expected behavior and evidence. Discuss new providers and policy changes before implementation.

## Development

Use Windows, Python 3.11+ and an isolated environment. From a source checkout:

```powershell
python -m pip install -e .
python -m pytest tests -q -p no:asyncio
```

Use your existing pytest environment. Mock desktops, models and network calls in unit tests; do not move the real pointer or type into personal windows. Live desktop acceptance belongs in an isolated test profile. Report exact test commands, results and untested behavior.

## Pull requests

Keep all four READMEs and UI translations consistent. Add tests for behavior changes, especially approval, cancellation, account selection and data disclosure. Never weaken approval gates to make a test pass. Explain benchmark fixtures, tuning and held-out splits; do not generalize synthetic results to all apps.

Exclude credentials, tokens, private endpoints, personal screenshots, `.lab` and `*.local.*`. Preserve LICENSE and NOTICE. See SECURITY.md for vulnerability reporting. Normal contributions do not require bb; repository team orchestration rules apply only to explicitly requested team work.
