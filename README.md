# TABLE

**Physical cards. Digital chips.** A complete local betting application for an in-person No-Limit Texas Hold’em game. One laptop hosts the table; each player’s phone shows their stack, street bet and total committed chips. Cards, dealing and hand evaluation stay at the physical table.

The app supports 2–10 seats, configurable blinds and buy-ins, dealer-guided physical dealing and phone-led hand flow, full and short all-ins, reopening, side pots, split payouts, undo, rebuys, session recovery and restart recovery. The host screen prioritizes the total pot and large, full-width seats; joining, history and settings live in closed-by-default side panels. Everything runs locally. No accounts, CDNs, external APIs, virtual cards, real-money payments or internet connection are required during play.

## Requirements

- Python **3.11+** (tested here with Python 3.13 on Apple Silicon macOS).
- A laptop and phones on the same local network.
- A current mobile Safari or Chrome. No installation on phones.
- Internet access once to install Python dependencies; browser test downloads are optional for hosting.

## Install

From the project directory:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

On Linux, use the same commands; install your distribution’s Python venv package if necessary. Do not install dependencies system-wide.

## Launch

```sh
./start.sh
```

Or, after activating the virtual environment:

```sh
python main.py
```

The server listens on all interfaces on port **8000**, prints both URLs, and opens the laptop’s default browser to **http://127.0.0.1:8000/host**. It discovers a local IPv4 address without sending an internet request. The QR code is generated as a local SVG.

Options:

```sh
./start.sh --no-browser
./start.sh --port 8080 --advertise-ip 192.168.1.25
./start.sh --database data/friday.sqlite3
./start.sh --bind 127.0.0.1 --no-browser  # laptop-only testing
python main.py --help
```

Run **one server process / one worker per database**. Do not launch multiple instances against the same database. Stop using Ctrl+C. Keep the laptop awake and connected while playing.

## Connect the phones

1. On the host dashboard, click **Create game** or **Settings** to open the settings sidebar. Configure blinds, default stack, individual stacks and rebuys, then save. The sidebar closes after saving.
2. Connect every phone to the same Wi-Fi as the laptop. Open **Join QR** in the header and scan the code, or open the exact **Players** URL printed in the terminal. Close the joining sidebar with its × button, Escape, or a click outside it.
3. Enter a unique nickname and starting stack. A nickname cannot claim an existing seat.
4. Arrange seats clockwise using the host’s arrows and choose the initial dealer with **D** (otherwise the first active seat deals). The dealer can tap **Start hand** on their phone, or the host can click **Start game**. The host can join from a separate phone as an ordinary player.
5. Deal physical cards. Players act on their phones. Bets and raises specify the **total wager on the current street**; the overlay shows the additional chips and stack after the action.
6. The dealer’s phone opens one clear instruction: **Deal 2 cards each**, then **Deal 3 cards** for the flop and **Deal 1 card** for the turn and river, with burn-card reminders. After physically dealing, tap **Cards dealt**. Betting stays disabled on every phone until confirmation. After an all-in, confirm each remaining board street before choosing winners.
7. At showdown, the dealer’s phone opens **Who won?** Select winners separately for each pot (select multiple players for ties), tap **Review payouts**, then **Confirm payouts**. Single-eligible pots are selected automatically. The next eligible dealer gets **Start hand** on their own phone; a new hand always needs that explicit tap.

Players arriving during a hand wait for the next hand. Rebuys, stack corrections, sitting out and removal are available between hands through the seat’s **···** button. Seating arrows are available between hands, and **Settings → Seating order** can schedule a new order during play. Changes affecting chips require confirmation and are recorded internally; host administrative actions are hidden from the History sidebar. The acting player is highlighted in the seat table with **TO ACT**; there is no separate action banner or Resolve turn button. Disconnected players are never automatically folded.

Each phone shows two large values: **Stack** in white and **Bet** in light blue. A small **Committed: x** line sits right-aligned above the horizontal divider separating the values from the controls. It uses a muted label and a subtle amber amount at 14px. Missing or invalid scoreboard amounts display **0**. Committed includes all chips contributed during the hand, including the current street's bet; it remains visible across streets and after folding, and clears at settlement. The action grid keeps **Fold** at top left, **Check/Call** at top right, **Bet/Raise** at bottom left and **All-in** at bottom right, including in landscape. Unavailable actions leave the remaining buttons in their positions. Green identifies Check/Call; Bet/Raise uses blue, and Fold/All-in use red. All-in still requires confirmation.

## Dealer phone flow

Routine hands can run entirely from phones after setup. The laptop must stay powered on, awake and connected because it still runs the server; its browser can be left alone. There is no timer and no automatic start between hands.

Dealer instructions appear only when a physical action or decision is needed. Close a popup to see your scoreboard, then reopen it with the visible **Dealer** button. Folding or going all-in does not remove the dealer’s responsibilities. At the end of a hand, the start prompt moves to the next dealer using the same rotation as actual blind posting, skipping sitting-out and busted seats. If fewer than two players have chips, arrange a rebuy or seating change on the laptop before another hand.

During showdown only, the dealer sees eligible players’ names and pot amounts to select winners and review awards; other phones retain their private scoreboard. The next dealer sees the preceding payout summary. Dealer sessions can only start a hand, confirm physical dealing, and settle pots, in addition to their own betting actions. They cannot change blinds, stacks, seating, pause, undo, or recover sessions. Host controls retain a **Cards dealt** fallback, winner selection and next-hand start if the dealer’s phone is unavailable. Use host Pause, Undo or session recovery for mistakes or connection trouble.

## Host screen, blinds and seating

The main screen contains the total-pot/round/current-bet/hand display, the current actor, and enlarged seats with readable names, stacks and committed totals. Each seat has one **Committed** column for its whole-hand contribution, using plain black text. There is no separate per-seat Bet column. Pot eligibility and individual pot amounts appear when needed for showdown winner selection and payout review.

Use the top-bar **Join QR**, **History** and **Settings** buttons to open their sidebars. All are closed by default, overlay the screen without shrinking the seats, and support ×, Escape and outside-click closing. Closing returns focus to the sidebar's top-bar button. On narrow screens the panel buttons share a second header row.

History is available only through **History**. It shows the latest 30 non-administrative events, newest first, and updates as play continues while open. Scroll within the sidebar to see older entries. Player joins, betting, hand and street transitions, dealer confirmations, returns and payouts remain visible. Host administration—including settings, blinds, seating, chip adjustments, pause/resume, recovery, undo notices and ending the game—is hidden from this list. Gameplay still appears when the host uses fallback controls to deal, act or settle a hand. Before any visible activity, it shows an empty-state message. Opening or closing it does not change the game; refreshing closes it, and reopening shows the saved recent events.

Blinds can be changed **after play has started**. Open **Settings**, edit the small and big blinds, and choose **Save blinds**. During a live hand (including showdown), the change is scheduled for the **next hand**; every street in the current hand keeps its original blinds and minimum bet/raise rules. The toolbar and settings sidebar show current and scheduled values separately. Applying the current blind values cancels a scheduled change. Between hands, blind changes apply immediately to the next hand's setup. Starting that hand posts the updated blinds automatically.

Blind changes are host-authorized, validated, recorded internally and saved in SQLite. They are hidden from the History sidebar. Betting undo preserves the latest scheduled blind settings. Starting stacks and buy-in options remain setup-only settings.

To change seats after play starts, open **Settings → Seating order**, use the arrows to arrange players clockwise, and choose **Save seating**. During a hand, the saved order applies to the **next hand**; current turn order, dealer, blinds and odd-chip payouts keep the current order. The sidebar shows both current and scheduled seating. Choose **Use current order**, then **Save seating** to cancel a scheduled change. Between hands, saving applies the order immediately for the next hand. Closing Settings discards unsaved edits.

Scheduled seating survives undo and server restart. New arrivals are appended to the scheduled order; removing a player between hands also removes their scheduled seat. The next dealer’s phone prompt and blind rotation use the saved order for the next hand.

## Local network and troubleshooting

The host dashboard must use **127.0.0.1** or **localhost** on the hosting computer. Opening `/host` through the laptop’s LAN address is intentionally denied. Phones use the **LAN address** (for example `http://192.168.1.25:8000/`), never `localhost` or `127.0.0.1`.

If the advertised address is incorrect, find the active Wi-Fi IPv4 address in **System Settings → Wi-Fi → Details → TCP/IP**, then restart with `--advertise-ip ADDRESS`. You can also try `ipconfig getifaddr en0` on macOS, although interface names vary. On Linux, inspect `ip -4 addr`. A VPN, Ethernet adapter or virtual machine can cause route detection to select another interface. Use the override rather than changing system-wide settings. Regenerate the QR by restarting with the right address/port.

**macOS firewall:** open **System Settings → Network → Firewall → Options** and allow incoming connections for the Python executable running this project. If macOS prompts when the server starts, choose Allow. Confirm that TCP port 8000 (or your chosen port) is available on the local network. Do not forward the port from your router to the internet.

**Wi-Fi client isolation:** guest Wi-Fi and many public/hotel networks prevent devices from reaching one another. Put the laptop and phones on a trusted network that permits peer communication, ask the network administrator, or use an appropriate local hotspot. Turning off mobile data temporarily can help identify whether a phone is actually using Wi-Fi. Hotspot peer connectivity varies by device; test before the game.

If the laptop page works but phones do not, check the address, firewall, shared network and client isolation in that order. If phones show **Reconnecting**, leave the page open, restore Wi-Fi, and the app synchronizes automatically. Refreshing preserves the seat. The server never uses forwarded IP headers to grant host access.

## Hand rankings and phone screens

Tap the two-card outline icon in the phone header for a names-only hand rankings list, strongest first. Close it with ×, Escape or a tap outside the popup. Checking the reference does not change your bet or take an action.

The app automatically requests the **Screen Wake Lock API** where available and reacquires it after returning to the foreground. Unsupported browsers, power-saving modes and background tabs can prevent a wake lock.

Ordinary LAN `http://` URLs usually **are not secure contexts**, so mobile browsers generally do not permit automatic wake lock there. This is a browser restriction; the app handles it without blocking play.

- **iPhone:** Settings → Display & Brightness → Auto-Lock → Never, where allowed. Low Power Mode or a managed device can restrict this setting.
- **Android:** Settings → Display → Screen timeout (names vary). Choose the longest suitable duration and keep the page in the foreground.
- Restore your usual lock settings afterward; plug in phones if needed.

## Resume and recover

Every accepted game change is saved in a SQLite transaction, together with the full engine snapshot, current-hand undo stack and duplicate-request receipts. SQLite uses WAL and full synchronization. Player credentials are random secrets stored in HttpOnly, SameSite cookies; only their SHA-256 digests are stored in the database.

- **Phone refresh / Wi-Fi loss / screen lock:** return to the same browser and exactly the same hostname. The saved cookie restores the seat. Actions stay disabled until a WebSocket state is received.
- **Lost browser session:** open the seat’s **··· → Issue recovery link** on the host. Give the private link to that player. It expires in ten minutes, works once, and replaces all earlier credentials for that seat when used. It works during a hand. Do not share recovery links with other players.
- **Server restart:** start with the same `--database` path. Open the host dashboard and choose **Resume saved game**. Player betting stays disabled until that explicit decision. A separately paused game remains paused until resumed. Scheduled blind changes survive. Pending dealer instructions survive restart and still require confirmation after resume. Older manual-Continue saves enter the new card-confirmation flow; older automatic-flow saves keep their current street and already-exposed board.
- **Undo:** confirm **Undo** to restore the complete previous betting or card-confirmation state. Undoing **Cards dealt** returns to the pending instruction; undoing the street-closing bet restores the preceding street and actor. If cards were already exposed, the table must resolve that physical situation manually. Newly joined waiting players retain their buy-ins, and scheduled blind settings are preserved. Undo stops at settlement; completed payouts are not silently undone.

Use the same player URL after a restart. Changing the IP address or switching between `localhost` and an IP changes the browser’s cookie scope; use host-mediated recovery for those seats if necessary.

## End or reset a game

Choose **End game** and confirm. Any unsettled hand contributions are returned to their original contributors; final stacks remain visible. Open **Settings** and choose **Create new game** to replace that game, configure fresh settings and invalidate previous player sessions. These operations are explicit and recorded within their respective games. The app keeps one current game, not a permanent archive of previous games.

For a completely fresh database, stop the server and choose a new `--database` filename. Preserve an old database if you may want to inspect or resume it later. Do not manipulate or copy a live SQLite database without its WAL; use SQLite’s backup facility or stop the app before copying.

## Tests and checks

See [TESTING.md](TESTING.md) for the executed results and remaining physical-device checks.

```sh
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m playwright install chromium webkit

python -m pytest -m 'not browser' -q
python -m pytest -m browser -q
python -m pytest -q                 # all suites
ruff check .
ruff format --check .
```

If you prefer storing browser binaries inside the project, use the same environment variable for installation **and** testing:

```sh
PLAYWRIGHT_BROWSERS_PATH="$PWD/.playwright" python -m playwright install chromium webkit
PLAYWRIGHT_BROWSERS_PATH="$PWD/.playwright" python -m pytest -m browser -q
```

Linux browser tests may need Playwright’s documented OS libraries (`python -m playwright install --with-deps chromium webkit`); this optional command can require administrator privileges. Hosting the app does not require browsers or those libraries.

Engine tests include deterministic rule/accounting examples and **80 reproducible seeds, each running five complete hands**, with invariant checks after each transition. Backend tests cover authorization, revision checks, duplicate receipts, concurrent commands, WebSockets, reconnection, recovery, scheduled blinds and restart persistence. Browser tests use independent host/player contexts in **Chromium and WebKit** at **320×568, 375×667, 390×844, 430×932, 844×390 and 1440×900**. They exercise dealer-confirmed street transitions, phone-led showdown and dealer handoff, all-in runouts, complete hands, side pots, confirmations, overlays, management, undo, offline reconnection, session recovery, collapsible host panels, enlarged seats and next-hand blind changes, and write screenshots to `artifacts/`. If browser executables are missing, browser tests explicitly skip; this is not a passing browser run.

## Structure

```text
main.py                 CLI, LAN address discovery, browser opening
start.sh                project virtual-environment launcher
poker/models.py         enums, dataclasses, serialization, validation
poker/engine.py          standalone betting, dealer tasks, scheduled blinds, pots, undo
poker/storage.py        SQLite initialization, sessions, snapshots, receipts
poker/server.py         FastAPI HTTP/WS endpoints, authorization, command lock
templates/*.html        player and authenticated host entry points
static/player.js        phone scoreboard, dealer popups, keypad, wake lock
static/host.js          readable host state, joining/history/settings sidebars, seating, settlement
static/common.js        shared transport, revision handling, formatting
static/style.css        local responsive layouts
tests/test_engine.py    rules, accounting and seeded simulations
tests/test_backend.py   real endpoint and WebSocket tests
tests/test_browser.py   real-server Chromium/WebKit integration tests
RULES.md                betting and house conventions
data/                   runtime database (ignored)
artifacts/              generated screenshots (ignored)
```

## Limits and trust model

- This is a trusted local table application. It uses local HTTP, without TLS, and must not be exposed on the public internet. People controlling the host computer can control the table. Host controls additionally require a local connection, a loopback Host header, the HttpOnly host cookie, and same-origin requests. No host secret appears in the joining URL or QR.
- One active table, 2–10 seats, one server process. Nicknames are unique without regard to case. Buy-ins and manual chip adjustments accept positive integer amounts (zero is allowed for a corrected stack), with a generous per-entry limit of 9,999,999,999 chips. No fractional chips or monetary transactions.
- Physical dealing, card evaluation and winner selection are always manual. Betting waits for dealer confirmation of the physical cards. Payout confirmation and starting a new hand are explicit dealer or host actions. There are no action timers, automatic folds, timed blind-level schedules, tournament rules engine, remote host access or game archive. The host can manually schedule new blind values for the next hand.
- Automated browser tests emulate the specified viewports; they do not establish physical-device compatibility. Real phones, camera QR scanning, router/firewall configurations and wake-lock persistence need a check on your actual devices and network before a game.
