# TABLE

**Physical cards. Digital chips.** Local betting for 2–10 players at a physical Texas Hold'em table. A laptop hosts; phones display chips and submit actions. Cards and winners are handled manually. No internet is needed after installation.

## Setup

Requires Python 3.11+ and phones on the laptop's local network.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
./start.sh
```

The host opens at **http://127.0.0.1:8000/host**. Scan **Join QR** or use the printed **Players** URL on phones. Keep the laptop awake and connected. Stop with Ctrl+C.

Options:

```sh
./start.sh --no-browser
./start.sh --port 8080 --advertise-ip 192.168.1.25
./start.sh --database data/friday.sqlite3
.venv/bin/python main.py --help
```

Run one server process per database on a trusted local network. Public internet deployment is unsupported.

## Play

1. Open **Settings** to create a game with blinds and starting stacks.
2. Join from phones with unique nicknames. Arrange seats clockwise on the host and select the initial dealer with **D**.
3. Start the hand from the dealer's phone or host. Follow physical dealing instructions and confirm **Cards dealt** before betting.
4. Act on phones. Bet/raise amounts mean the **total wager on this street**. All-in requires confirmation.
5. At showdown, the dealer selects winners per pot, reviews payouts, and confirms. The incoming dealer explicitly starts the next hand.

The **Dealer** button reopens dismissed instructions, including after folding or going all-in. Host controls provide fallback dealing and settlement.

Use a seat's **···** menu for management. Rebuys, stack corrections, sitting out, and removal happen between hands. Blinds and seating can be changed in **Settings** during play; changes saved during a hand apply to the next hand. See [RULES.md](RULES.md) for precise conventions.

**History** shows the latest 30 gameplay events, newest first; administrative actions remain recorded internally. The phone's card icon opens hand rankings.

## Recovery and reset

- **Refresh or reconnect:** use the same browser and hostname to retain the seat. Betting stays disabled until connected.
- **Lost session:** host → seat **··· → Issue recovery link**. Share privately; the link expires in ten minutes, works once, and replaces the previous session.
- **Server restart:** use the same database, then choose **Resume saved game** on the host. A separately paused game remains paused.
- **Mistake:** host **Pause** or **Undo**. Undo restores betting/dealing state within the unsettled hand; physical card exposure must be resolved at the table.
- **End:** confirm **End game** to return unsettled contributions. **Settings → Create new game** replaces the table and invalidates player sessions.
- **Fresh database:** stop the server and choose another `--database` path. Use SQLite backup or stop the app before copying an existing database; live WAL files matter.

## Troubleshooting

- Host controls require **localhost** or **127.0.0.1** on the laptop; phones need its **LAN address**.
- Wrong joining address: restart with `--advertise-ip` using the laptop's Wi-Fi IPv4 address.
- Phones cannot connect: check the shared network, Python's incoming firewall permission, and Wi-Fi client isolation. Guest networks may block peer connections.
- Screens lock: LAN HTTP usually prevents browser wake lock. Increase the phone's screen timeout (iPhone: **Display & Brightness → Auto-Lock**; Android: **Display → Screen timeout**) and restore it afterward.

## Development

Start with [AGENTS.md](AGENTS.md). See [ARCHITECTURE.md](ARCHITECTURE.md), [UI_PRINCIPLES.md](UI_PRINCIPLES.md), and [TESTING.md](TESTING.md) for implementation guidance and checks.
