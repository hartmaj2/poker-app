# Testing

After [app setup](README.md#setup), install development dependencies:

```sh
.venv/bin/python -m pip install -r requirements-dev.txt
PLAYWRIGHT_BROWSERS_PATH="$PWD/.playwright" .venv/bin/python -m playwright install chromium webkit
```

## Checks

```sh
# Engine and backend
.venv/bin/python -m pytest -m 'not browser' -q

# Browser integration (use the same browser path as installation)
PLAYWRIGHT_BROWSERS_PATH="$PWD/.playwright" .venv/bin/python -m pytest -m browser -q

# All suites
PLAYWRIGHT_BROWSERS_PATH="$PWD/.playwright" .venv/bin/python -m pytest -q

.venv/bin/ruff check .
.venv/bin/ruff format --check .
git diff --check
```

Browser installation is optional for hosting. On Linux, Playwright may also need OS libraries installed with `playwright install --with-deps chromium webkit` through the virtual environment.

## Choose coverage

| Change | Verification |
| --- | --- |
| Engine, models, accounting | `tests/test_engine.py`; backend checks if serialized state or commands change |
| Server, persistence, authorization | `tests/test_backend.py`; affected browser flows |
| UI | Relevant `tests/test_browser.py` cases plus screenshot inspection |
| Shared transport or hand flow | Engine, backend, and browser suites |
| Documentation only | Local links and diff review |

Use pytest `-k` to target affected cases. Run Ruff for Python changes; broaden checks when failures or shared behavior warrant it.

Tests use disposable databases; never run game scenarios against `data/`. Browser screenshots go to ignored `artifacts/`. Missing browser executables cause skips, which do not establish browser compatibility. Report blocked checks explicitly.

Browser coverage uses Chromium and WebKit at 320×568, 375×667, 390×844, 430×932, 844×390, and 1440×900. Check long amounts, visible controls, portrait/landscape, reconnection, and any affected dialogs.

## Verification limits

- Physical iPhone/Android behavior, camera QR scanning, and multi-device Wi-Fi remain unverified on hardware.
- Desktop WebKit and viewport emulation do not establish physical-device compatibility.
- Firewall behavior, router isolation, and persistent screen wake lock require device/network checks.

Keep test results in the task response or PR; this file documents the workflow.
