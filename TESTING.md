# Executed validation

Tested on Apple Silicon macOS with Python 3.13.16, Playwright 1.66.1, Chromium and WebKit.

## Remove the host action banner — 2026-12-28

Removed the separate **ACTION ON** banner and **Resolve turn** button during betting. The seat table still highlights the current actor with **TO ACT**. Start-hand controls, pause instructions, dealer confirmations and hand-complete prompts remain available.

Targeted Chromium and WebKit checks passed: **10 passed, 30 deselected in 44.73s**. They cover the full hand through split payout, host layout and sidebars, lobby/end/reset, and dealer-popup refresh and reconnection behavior.

```sh
PLAYWRIGHT_BROWSERS_PATH=/private/tmp/poker-playwright .venv/bin/python -m pytest -q tests/test_browser.py -k 'minimal_host or complete_hand_join_to_split_payout or dealer_popup_reopens or lobby_end_reset' --tb=short
```

Additional one-off checks passed in both browsers for banner and button absence across all six existing viewports, the table indicator following a phone action, pause/resume, dealer prompts returning between streets, refresh during betting and the hand-complete prompt. The desktop screenshot was visually inspected. These checks used disposable databases and left the runtime game untouched.

Ruff lint, formatting and whitespace checks passed. Browser checks required an approved run outside the macOS sandbox after the initial sandboxed browser launch was blocked. The full suite was not rerun for this UI removal.

## Minimal history with 30 events — 2026-12-28

History now hides host administrative actions and shows the latest 30 remaining events, newest first. Filtering happens before the display limit. Administrative messages stay in the saved game internally; player joins, gameplay, dealer confirmations, returns and payouts remain visible, including gameplay through host fallback controls. The existing sidebar scrolls vertically when needed.

Targeted Chromium and WebKit checks passed: **4 passed, 36 deselected in 9.81s**. They verify all existing administrative message formats are hidden, an administrative-only history shows the empty state, more than 30 administrative entries cannot crowd out gameplay, exactly the latest 30 visible events appear in order, and a player named **Host** remains visible. Scrolling reaches the oldest displayed event without horizontal overflow, and inspecting the mocked history leaves the saved game unchanged. Existing history checks still cover live phone actions, refresh, six viewports, close controls, focus return and full-width seats.

```sh
PLAYWRIGHT_BROWSERS_PATH=/private/tmp/poker-playwright .venv/bin/python -m pytest -q tests/test_browser.py -k 'host_history'
.venv/bin/ruff check .
.venv/bin/ruff format --check .
git diff --check
```

Ruff lint, formatting and whitespace checks passed. Browser checks used disposable databases and simulated HTTP/WebSocket histories for filtering and scrolling. The full suite was not rerun for this display-only change.

## Previous host history sidebar — 2026-12-28

History now opens only through the top-bar **History** button, using the same closed-by-default sidebar as joining and settings. The main screen retains the pot, hand flow and full-width seats. History keeps the latest 14 actions in newest-first order and updates while open. Narrow headers place the three panel buttons on a second row.

Targeted Chromium and WebKit checks passed: **4 passed, 34 deselected in 13.99s**. They verify the pre-game empty state, closed-by-default history, live updates from phone actions, saved history after refresh, unchanged game revision when inspecting history, and unchanged seat width. All six existing viewports cover header and sidebar bounds, ×/Escape/outside-click closing, `aria-expanded` and focus returning to History. WebKit required explicit focus restoration in the shared sidebar close handler. Desktop, small portrait and landscape screenshots were visually inspected.

```sh
PLAYWRIGHT_BROWSERS_PATH=/private/tmp/poker-playwright .venv/bin/python -m pytest -q tests/test_browser.py -k 'minimal_host or host_history'
```

Existing host management, blind scheduling, seating settings and lobby/end/reset checks also passed in both browsers: **8 passed, 30 deselected in 44.56s**. Together, **12 targeted browser tests passed**. Ruff lint, formatting and `git diff --check` passed.

```sh
PLAYWRIGHT_BROWSERS_PATH=/private/tmp/poker-playwright .venv/bin/python -m pytest -q tests/test_browser.py -k '(host or lobby) and not (minimal_host or host_history)'
.venv/bin/ruff check .
.venv/bin/ruff format --check .
git diff --check
```

The initial sandboxed browser launch was blocked by macOS process permissions; the reported browser results use an approved run outside that sandbox. Tests use disposable databases and leave the runtime game untouched. The full suite was not rerun for this host UI change; earlier results remain below.

## Player status and committed total above the divider — 2026-12-27

The player status (including Your turn) sits on the left and Committed sits on the right, both above the horizontal divider with 10px of spacing below the row. Committed remains 14px with a muted label and amber amount. Buttons stay below the divider.

Small portrait and landscape checks passed in Chromium and WebKit: **4 passed, 32 deselected in 20.21s**. They verify the font size, both status and committed placement above the divider, visible controls and long amounts. The portrait screenshot was visually inspected. Ruff lint and formatting checks passed; the full suite was not rerun for this adjustment.

```sh
PLAYWRIGHT_BROWSERS_PATH=/private/tmp/poker-playwright .venv/bin/python -m pytest -q tests/test_browser.py -k 'responsive_scoreboard_and_overlay and (320x568 or 844x390)'
```

## Previous small committed total beside the status — 2026-12-27

The earlier placement put **Committed: x** beside the player status directly above the buttons at 12px. Stack and Bet remain the two large values, and the original action positions are preserved.

The targeted Chromium and WebKit checks passed: **14 passed, 22 deselected in 59.15s**. Across all six viewports, tests verify the small font, placement above the buttons with spacing, long values without overflow, visible controls, and zero fallback for missing or invalid values. Small portrait and landscape screenshots were visually inspected. Ruff lint and formatting checks passed. The full suite was not rerun for this styling change.

```sh
PLAYWRIGHT_BROWSERS_PATH=/private/tmp/poker-playwright .venv/bin/python -m pytest -q tests/test_browser.py -k 'responsive_scoreboard_and_overlay or missing_or_invalid_score'
```

## Previous corner committed total — 2026-12-27

The earlier layout restored large Stack and Bet values, with **COMMITED: x** at the bottom right using half the Bet font size. The action grid keeps Fold top left, Check/Call top right, Bet/Raise bottom left and All-in bottom right in portrait and landscape.

The targeted Chromium and WebKit checks passed: **20 passed, 16 deselected in 97.74s**. They verify the two main values, button coordinates, corner placement, relative font size, long amounts without overflow, zero fallback, totals across streets and settlement, and dealer-popup close/reopen, refresh and reconnection on small portrait and landscape viewports. Current portrait and landscape screenshots were visually inspected.

```sh
PLAYWRIGHT_BROWSERS_PATH=/private/tmp/poker-playwright .venv/bin/python -m pytest -q tests/test_browser.py -k 'responsive_scoreboard_and_overlay or missing_or_invalid_score or complete_hand_join_to_split_payout or dealer_popup_reopens'
```

Ruff lint and formatting checks passed. The full suite was not rerun for this phone layout update; the previous full-suite result is recorded below.

## Previous compact phone display and zero fallback — 2026-12-27

The previous phone layout combined Bet and Committed as **20 (50)** below Stack. The entire combined amount was fitted to the available width so the pair stayed on one line. Bet stayed blue and Committed stayed amber. The current host Committed column uses plain black text.

The targeted Chromium and WebKit checks passed: **14 passed, 22 deselected in 61.93s**. They verify two groups, the combined label and parentheses, six existing viewports, long amount pairs on a single baseline, no number overflow or overlap with controls, and visible action buttons. HTTP response simulations cover an omitted contribution, null, invalid strings, negative/fractional values, booleans and objects; each displays zero. Valid amounts remain intact, missing Stack and Bet also display zero, and the tests leave the saved game revision unchanged. Small portrait, landscape and long-value screenshots were visually inspected.

```sh
PLAYWRIGHT_BROWSERS_PATH=/private/tmp/poker-playwright .venv/bin/python -m pytest -q tests/test_browser.py -k 'missing_or_invalid_score or responsive_scoreboard_and_overlay'
```

Ruff lint and formatting checks passed. The full suite was not rerun for this compact layout and formatting guard; the previous full-suite result is recorded below.

## Initial committed display update — 2026-12-27

The initial layout showed separate Stack, Bet and Committed groups, before the compact layout above. Committed and the host's Committed column use the same amber RGB color; the phone's Bet value and Bet/Raise action use light blue. The host seat table retains Stack and Committed, with no separate Bet column.

The targeted Chromium and WebKit checks passed: **16 passed, 18 deselected in 89.92s**. They cover six viewports, long stack/bet/committed values, action order and visibility, matching colors, a whole-hand total that differs from the current-street bet, payouts and the simplified host table. Browser checks also cover undo updating Committed and street changes retaining it. WebSocket tests verify that each player's own contribution survives a street transition. Backend and engine validation passed: **216 passed, 34 deselected, 1 warning in 5.71s**.

```sh
PLAYWRIGHT_BROWSERS_PATH=/private/tmp/poker-playwright .venv/bin/python -m pytest -q tests/test_browser.py -k 'responsive_scoreboard_and_overlay or complete_hand_join_to_split_payout or minimal_host'
```

Portrait phone, landscape phone, long committed values and the host's amber amount backgrounds were visually inspected in screenshots. Committed remains fully visible after folding. The final full-suite result is recorded below.

## Hand rankings update — 2026-12-27

The targeted responsive browser suite passed: **12 passed, 223 deselected, 1 warning in 33.15s**.

```sh
PLAYWRIGHT_BROWSERS_PATH=/private/tmp/poker-playwright .venv/bin/python -m pytest -m browser -k responsive_scoreboard_and_overlay -q
```

Additional one-off Playwright checks in Chromium and WebKit verified the ten names in order, all six existing viewports without scrolling, closing with ×/Escape/outside click, focus returning to the trophy, offline access and an unchanged game revision. Wake-lock requests and foreground reacquisition were checked with browser stubs, along with zero vibration calls despite a previously enabled preference. Small portrait and landscape screenshots were visually inspected. These checks used disposable databases.

Ruff lint and formatting checks passed. The full suite was not rerun for that update.

## Previous full-suite result

```text
250 passed, 1 warning in 158.97s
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

The 40 browser tests use independent host/player contexts and real local Uvicorn servers. Scoreboards and numeric overlays cover **320×568, 375×667, 390×844, 430×932, 844×390 and 1440×900**. Additional dealer-popup checks cover small portrait and landscape screens, dismiss/reopen, refresh, offline confirmation blocking and reconnection. Tests verify page scrolling, number overflow, control bounds and JavaScript errors.

Existing coverage includes betting rules, chip accounting, blind scheduling, per-pot eligibility, odd chips, out-of-turn actions, all-in confirmations, host management, pause, undo, recovery, collapsible host panels and session reset. Host tests verify full-width seats, enlarged names/stacks/committed amounts, closed-by-default joining/history/settings sidebars, sidebar closing controls, QR loading and six visible seats at 1440×900. History checks also cover live updates, focus return and responsive header controls.

Screenshots are saved in the ignored `artifacts/` directory. Dealer instructions at 320×568 and 844×390, single-pot payout review, and side-pot payout review were visually inspected. Single-pot previews show each award once; multiple-pot previews include per-pot awards and totals. Normal scoreboards show stack, street bet and whole-hand committed chips, with a separate action area below.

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
