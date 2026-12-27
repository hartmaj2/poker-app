# Executed validation

Tested on Apple Silicon macOS with Python 3.13.16, Playwright 1.66.1, Chromium and WebKit.

## Hand rankings update — 2026-12-27

The targeted responsive browser suite passed: **12 passed, 223 deselected, 1 warning in 33.15s**.

```sh
PLAYWRIGHT_BROWSERS_PATH=/private/tmp/poker-playwright .venv/bin/python -m pytest -m browser -k responsive_scoreboard_and_overlay -q
```

Additional one-off Playwright checks in Chromium and WebKit verified the ten names in order, all six existing viewports without scrolling, closing with ×/Escape/outside click, focus returning to the trophy, offline access and an unchanged game revision. Wake-lock requests and foreground reacquisition were checked with browser stubs, along with zero vibration calls despite a previously enabled preference. Small portrait and landscape screenshots were visually inspected. These checks used disposable databases.

Ruff lint and formatting checks passed. The full suite was not rerun for this UI change; its previous result follows.

## Previous full-suite result

```text
250 passed, 1 warning in 161.65s
```

| Suite | Passing tests |
| --- | ---: |
| Standalone poker engine | 188 |
| HTTP, WebSocket, authorization and persistence | 28 |
| Chromium and WebKit browser integration | 34 |
| **Total** | **250** |

The engine suite includes 80 reproducible seeds running five complete hands each: **400 randomized hands**, with chip accounting and engine invariants checked after every transition. Simulations now confirm physical dealing gates as part of the hand flow. Failures include the seed for reproduction.

## Seating settings coverage

- Settings supports editing and saving clockwise seating during play, showing current and scheduled orders separately. Saving the current order cancels a scheduled change; saving between hands applies immediately for the next hand.
- Current-hand actors, street order and odd-chip payouts retain the original seating. The next dealer prompt, new hand's dealer and blinds use the scheduled order.
- Engine and backend tests cover invalid and duplicate orders, host-only access, stale revisions, pause/dealing gates, undo, cancellation, mid-hand arrivals, removal, serialization and SQLite restart recovery.
- Chromium and WebKit tests edit a draft while betting continues, save, refresh, cancel, reschedule, play through settlement and start the next hand from the new dealer's phone. The Settings screenshot was visually inspected.

## Dealer flow coverage

- Hole cards and every board street block betting until **Cards dealt** is confirmed. Pending instructions survive state serialization, refresh, reconnection, pause/resume and server restart.
- All-in runouts confirm the remaining flop, turn and river in order. Payouts cannot be previewed or settled before the required cards are confirmed.
- Only the authenticated designated dealer can confirm deals, preview payouts, settle pots or start the incoming hand. Other players cannot impersonate the dealer or obtain administrative permissions.
- A complete backend hand runs through settlement and dealer handoff using only player commands. Dealer instructions remain available after folding or going all-in. Rotation tests cover 2, 3, 6 and 10 seats, including sitting-out and busted seats.
- Card confirmations reject stale revisions and duplicate submissions. A browser double-tap test verifies that confirming the flop cannot also confirm the turn.
- Undo restores pending card instructions and the preceding betting state. Legacy saved manual-dealing pauses migrate into the new confirmation flow; older automatic-flow saves infer their already-exposed board.
- Browser tests select tied winners, edit and review payouts, confirm side pots on an all-in dealer's phone, and start the next hand on the incoming dealer's phone. Host settlement remains covered as a fallback.

The 34 browser tests use independent host/player contexts and real local Uvicorn servers. Scoreboards and numeric overlays cover **320×568, 375×667, 390×844, 430×932, 844×390 and 1440×900**. Additional dealer-popup checks cover small portrait and landscape screens, dismiss/reopen, refresh, offline confirmation blocking and reconnection. Tests verify page scrolling, number overflow, control bounds and JavaScript errors.

Existing coverage includes betting rules, chip accounting, blind scheduling, per-pot eligibility, odd chips, out-of-turn actions, all-in confirmations, host management, pause, undo, recovery, collapsible host panels and session reset. Host tests verify full-width seats, enlarged names/stacks/bets, closed-by-default sidebars, sidebar closing controls, QR loading and six visible seats at 1440×900.

Screenshots are saved in the ignored `artifacts/` directory. Dealer instructions at 320×568 and 844×390, single-pot payout review, and side-pot payout review were visually inspected. Single-pot previews show each award once; multiple-pot previews include per-pot awards and totals. Normal scoreboards remain dominated by stack and bet.

## Commands actually run

```sh
.venv/bin/python -m pytest -m 'not browser' -q
PLAYWRIGHT_BROWSERS_PATH=/private/tmp/poker-playwright .venv/bin/python -m pytest -q
.venv/bin/ruff check .
.venv/bin/ruff format --check .
```

Ruff lint and formatting checks passed. The one warning is an upstream Starlette deprecation notice about its `httpx` TestClient adapter. It did not cause test failures.

Tests use disposable databases. The user's runtime game database was not reset, played or settled during this update. Restart the normal application server and refresh the phone pages to load the updated backend and UI. Restart recovery still requires the host's explicit **Resume saved game** decision.

Browser binaries in this development session use temporary storage. For setup on another machine, follow the dependency and browser installation commands in [README.md](README.md).

## Unverified behavior and boundaries

- No physical iPhone or Android device was used. Viewport emulation and desktop WebKit do not establish physical-device compatibility.
- Phone-camera QR scanning, actual multi-device Wi-Fi connectivity, macOS firewall configuration, router client isolation and persistent screen wake lock were not verified on physical hardware.
- LAN HTTP generally cannot use the mobile Screen Wake Lock API. Manual screen-timeout settings are documented.
- The laptop must stay running, awake and connected as the server. Routine gameplay can use phones; setup, corrections, rebuys, blind changes and restart recovery remain host operations.
- Physical cards and winners are evaluated manually. Software undo cannot reverse exposed cards; the table must resolve physical dealing mistakes.
- The app uses the moving-button home-game convention in [RULES.md](RULES.md), rather than a full tournament dead-button system.
- One process and one active table per database. Internet deployment and multi-worker operation are unsupported.
