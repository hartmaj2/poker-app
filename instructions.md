# Task: Build a local multiplayer poker betting application

Implement a complete, functional, tested web application for managing
poker bets during an in-person poker game.

Work autonomously until the application is complete. Do not stop after
planning, scaffolding or implementing individual milestones. Make
reasonable decisions whenever details are unspecified.

Do not ask me questions unless there is a genuine blocker that you
cannot resolve independently.

## 1. Purpose

The application replaces physical poker chips during an in-person
game of No-Limit Texas Hold'em.

Players sit around a physical table. Each player places their phone
face up on the table. The phone displays their remaining stack and
current bet, making both visible to everyone around the table.

A laptop hosts the application on the local Wi-Fi network.

Players connect using their phone browsers.

Physical playing cards are dealt and evaluated manually.

The application handles exclusively betting, chip management, turn
order and pot distribution.

Do not implement:
- Virtual playing cards
- Card dealing
- Poker hand evaluation
- AI opponents
- Online matchmaking
- Real-money transactions
- User registration
- External services
- Unnecessary features unrelated to betting

All monetary amounts are abstract integer poker chips.

## 2. Technology stack

Use:

- Python 3.11 or newer
- FastAPI
- Uvicorn
- WebSockets for real-time communication
- SQLite for persistence
- Vanilla HTML, CSS and JavaScript
- pytest for automated testing
- Playwright for browser integration testing

Avoid unnecessary dependencies and frameworks.

The application must work without internet access after installation.

All frontend assets must be served locally. Do not use CDNs, external
fonts or external APIs.

The primary development and hosting environment is macOS on Apple
Silicon, but maintain compatibility with Linux where practical.

Use a Python virtual environment.

## 3. Architecture

Separate the following responsibilities:

- Poker betting engine
- Game state representation
- Persistence
- WebSocket communication
- HTTP endpoints
- Player interface
- Host interface
- Automated tests

The poker engine must be independent of FastAPI, WebSockets,
SQLite and frontend code.

It must be possible to test the entire poker engine using ordinary
Python unit tests.

The server is authoritative.

Clients only submit requested actions. The server validates actions,
updates the game state and broadcasts the relevant updated state
to connected clients.

Prevent race conditions, duplicate actions, stale requests and
out-of-turn actions.

Use a game state revision number or equivalent mechanism.

Support one active poker table per server instance.

## 4. Starting the application

Provide a simple command to start the application, preferably:

    python main.py

Also provide a convenient startup script:

    ./start.sh

On startup:

1. Start the server on the local network.
2. Determine the appropriate local network IPv4 address.
3. Print the player URL and host URL in the terminal.
4. Open the host dashboard in the laptop's default browser,
   unless disabled by a command-line option.
5. Display a QR code on the host dashboard that players can scan
   to join the game.

Use port 8000 by default and allow configuration.

Support specifying the advertised IP address manually if automatic
network detection fails.

Do not require installation of any application on players' phones.

## 5. Game setup

The host creates a new game with configurable:

- Small blind
- Big blind
- Default starting stack
- Whether individual starting stacks are permitted
- Whether rebuys are permitted

Default values:

- Small blind: 5
- Big blind: 10
- Starting stack: 1000
- Individual starting stacks: enabled
- Rebuys: enabled

Players join by scanning the QR code or opening the local URL.

Each player enters:

- Nickname
- Starting stack, if permitted

Require unique nicknames and positive integer starting stacks.

The host can:

- View connected players
- Remove players
- Modify starting stacks before the game begins
- Arrange players in clockwise seating order
- Select the initial dealer
- Start the game

Support between 2 and 10 active players.

Players joining during a hand must wait until the next hand.

## 6. Player interface — highest design priority

The player interface must be extremely minimalist, intuitive and
readable from across a physical poker table.

Each phone represents one physical stack of poker chips.

The interface must display ONLY information relevant to this
particular player.

Do not display:

- A graphical poker table
- Other players' balances
- Other players' bets
- Other players' names outside dealer showdown winner selection and the next-hand payout summary
- Global action history
- Playing cards
- Decorative poker graphics
- Unnecessary navigation
- Unnecessary explanatory text

The central information is:

1. Remaining stack
2. Current bet in the current betting round

These two numbers must dominate the screen.

Example visual hierarchy:

- Player name and position badge at the top
- Small uppercase label "STACK"
- Extremely large white stack amount
- Small uppercase label "BET"
- Extremely large amber bet amount
- Current status
- Action controls at the bottom

Use the following visual direction:

- Almost black background
- White primary text
- Amber for current bet
- Green for positive actions and active turn
- Red for folding
- Muted gray for inactive states
- Clean system sans-serif font
- Tabular numerals
- Generous spacing
- Minimal borders
- No gradients
- No decorative imagery
- No unnecessary animations
- No excessive card-like containers

The design should feel like a minimalist digital scoreboard.

Use responsive typography so that large chip amounts fit without
overflowing.

Use thousands separators for readability.

Support both portrait and landscape orientations.

The complete normal playing interface must fit on one phone screen
without scrolling.

Respect mobile browser safe areas and dynamic viewport heights.

Optimize for touch interaction.

Use large touch targets.

Support modern mobile Safari and Chrome.

Use the Screen Wake Lock API when available. Handle unsupported
browsers and insecure local HTTP contexts gracefully. Document
any limitations and provide practical instructions for preventing
automatic screen locking.

## 7. Player states

Clearly distinguish the following states visually:

### Waiting

- Normal stack and bet display
- No actionable betting buttons
- Subtle waiting indication

### Active turn

- Clearly visible green border around the screen
- Visible legal betting actions
- Optional short vibration when supported and enabled

### Folded

- Dimmed interface
- Clearly visible "FOLDED" status
- Remaining stack still readable

### All-in

- Clearly visible "ALL-IN" status
- Current bet remains visible
- No betting actions

### Sitting out

- Clearly visible "SITTING OUT" status

### Disconnected

- Visible connection warning
- Disable actions until synchronization is restored
- Automatically attempt reconnection

Position badges:

- D for dealer
- SB for small blind
- BB for big blind

Support combined dealer and small blind badges in heads-up play.

## 8. Betting controls

Display only currently legal actions.

Available actions:

- Fold
- Check
- Call
- Bet
- Raise
- All-in

Use context-sensitive buttons.

Examples:

- CHECK
- CALL 40
- BET
- RAISE
- FOLD
- ALL-IN

The Call button must display the actual number of additional chips
the player will contribute, accounting for short stacks.

Bet and Raise open a minimalist numeric input overlay.

Include:

- Large numeric keypad
- Backspace
- Clear
- Cancel
- Confirm
- Minimum legal amount
- Maximum legal amount
- Shortcut for minimum bet or raise
- Shortcut for all-in

The player enters the TOTAL desired bet for the current betting
round, not the additional amount.

For example, if the player already has 20 committed and enters 100,
the application deducts another 80 from their stack.

Clearly show:

- Desired total bet
- Additional chips required
- Remaining stack after confirmation

Use labels such as "RAISE TO 100" to avoid ambiguity.

Prevent illegal amounts from being submitted.

Require explicit confirmation for all-in actions, including calls
that commit the entire remaining stack.

Prevent accidental double submissions.

Allow cancellation before submitting a bet.

## 9. Poker rules

Implement standard No-Limit Texas Hold'em betting rules.

Support the following hand phases:

- Pre-flop
- Flop
- Turn
- River
- Showdown
- Hand complete

Maintain separate values for every player:

- Remaining stack
- Current betting round contribution
- Total contribution to the current hand
- Folded status
- All-in status
- Sitting-out status
- Connection status

Track:

- Dealer position
- Small blind position
- Big blind position
- Current acting player
- Current highest bet
- Last full raise size
- Pot amounts
- Players eligible for each pot
- Which players still need to act
- Whether raising is permitted for each player

### Blinds and turn order

Automatically post blinds at the beginning of each hand.

Handle players with insufficient chips to post a full blind.

For three or more players:

- Small blind is immediately clockwise from the dealer.
- Big blind is immediately clockwise from the small blind.
- Pre-flop action starts clockwise after the big blind.
- Subsequent betting rounds start with the first eligible player
  clockwise after the dealer.

For heads-up play:

- Dealer posts the small blind.
- Other player posts the big blind.
- Dealer acts first pre-flop.
- Big blind acts first post-flop.

Correctly handle transitions from multi-player to heads-up play.

Rotate the dealer appropriately between hands.

Skip players who are sitting out or have no chips.

### Betting rules

Implement:

- Checking
- Calling
- Folding
- Opening bets
- Raising
- All-in bets
- All-in calls
- Full raises
- Incomplete all-in raises
- Reopening of betting
- Cumulative short all-in raises
- Minimum legal bets and raises

The minimum opening bet is normally the big blind.

A full raise must increase the current highest bet by at least the
size of the last full bet or raise increment.

An incomplete all-in raise does not automatically reopen betting
for players who have already acted.

Correctly track when cumulative incomplete raises reopen betting.

The big blind must retain the option to check or raise pre-flop
if all other players have merely called.

Do not assume that equal contributions alone mean a betting
round is finished.

Do not allow betting into a situation where no opponent can
contest additional chips.

### Betting round completion

A betting round ends when every eligible player has completed
their required action and all non-folded, non-all-in players
have matched the required bet.

Correctly handle situations where:

- Only one player remains.
- All remaining players are all-in.
- Only one player has chips remaining and owes no further call.
- A player still needs to call an all-in wager.

At the end of each betting round:

- Reset current-round bet displays at the appropriate transition.
- Preserve total contributions to the hand.
- Enter the next street with a dealer-only physical-card popup.
- Require the dealer to confirm Cards dealt before enabling betting or selecting an actor.
- Prompt for hole cards at hand start and burn plus flop/turn/river cards at each transition.
- Keep ordinary player phones as minimalist stack-and-bet scoreboards.
- The host retains fallback deal confirmation and Pause controls.

For example, the host dashboard should display:

    Deal the flop — 3 cards
    Dealer: Alice — confirm on your phone

After confirmation, show the next acting player.

If further betting is impossible, automatically enter showdown.
Guide the dealer through confirming every remaining board street before enabling winner selection or settlement.

If everyone except one player folds, automatically award the pot
without requiring a showdown.

### Side pots

Implement correct main pot and side pot calculations for arbitrary
combinations of unequal all-in contributions.

Folded players' contributions remain in the pot, but folded
players cannot win any pot.

Return uncalled excess bets to the appropriate player.

Calculate eligibility independently for every pot.

Support multiple side pots and tied winners.

Avoid floating-point arithmetic entirely.

## 10. Showdown

Playing cards are evaluated manually by the people at the table.

The current dealer selects the winner or winners of each contested pot on their phone. Host settlement remains available as a fallback. Only this dealer workflow may display eligible opponents’ names and individual pots on a phone.

The interface must show:

- Pot amount
- Eligible players
- Winner selection
- Amount awarded to each winner

Allow multiple winners for a split pot.

Automatically award pots with only one eligible player.

Distribute indivisible remainder chips to tied winners in clockwise
order beginning with the first eligible winner left of the dealer.

Show a payout preview before final confirmation.

After confirmation:

- Update all stacks.
- Clear hand contributions.
- Display a short hand summary.
- Show the incoming dealer a Start hand prompt using the actual next dealer rotation.
- Allow that dealer or the host to start the next hand explicitly.

Never start a new hand automatically. The incoming dealer may start it from their own authenticated phone. Folded and all-in dealers retain dealing and showdown duties. Skip busted or sitting-out seats for next-hand duties, and wait for host administration if fewer than two players have chips.

## 11. Host dashboard

The host dashboard runs primarily on the laptop.

Prioritize easily readable game state. Keep the existing total-pot
display, enlarge the seats with prominent names, stacks and bets,
and make history available only through its top-bar button. Do not show
housekeeping content or a separate pot-breakdown widget. Joining QR,
history and settings must be in collapsible,
closed-by-default sidebars that do not reserve main-screen space.

Display prominently:

- Total pot, including current commitments
- Current betting round
- Current highest bet
- Current acting player
- Hand number

Also display:

- Player names in seating order
- Remaining stacks
- Current bets
- Total hand contributions
- Dealer and blind positions
- Folded and all-in states
- Connection status
- Individual pots and eligibility only during showdown settlement
- Recent action history through the top-bar History sidebar only
  (latest 30 non-administrative events, newest first, scrollable)

Examples of action history:

    Alice posts small blind 5
    Bob posts big blind 10
    Charlie raises to 40
    Alice folds
    Bob calls 30

Provide host controls for:

- Creating a game
- Starting a hand
- Automatic street selection with dealer-confirmed physical dealing gates and host fallback
- Adjusting blinds after the game starts through the settings sidebar;
  changes during a hand apply from the next hand and preserve the
  current hand's betting rules
- Selecting winners
- Confirming payouts
- Pausing and resuming
- Undoing the last action
- Managing players
- Allowing rebuys between hands
- Correcting stacks between hands
- Ending a game
- Starting a new game
- Displaying the joining QR code in a collapsible sidebar
- Inspecting recent actions in a matching History sidebar, opened only
  through the top bar and closed with ×, Escape or an outside click;
  hide host administrative actions and show the latest 30 remaining events
  with scrolling when needed

Allow the host to play from a separate phone as an ordinary player.

Protect host-only actions.

By default, the host dashboard should only be accessible from
the hosting computer, with authenticated host controls and
appropriate server-side authorization.

Do not expose host credentials in the player QR code.

## 12. Undo and recovery

Implement reliable undo functionality.

Store sufficient previous game state to restore the complete state
before the most recent action.

Undo also covers Cards dealt confirmations and restores a pending dealer instruction without skipping a street. Undo cannot reverse physical card exposure.

Undo must correctly restore:

- Stacks
- Bets
- Pot contributions
- Current player
- Betting rights
- Raise sizes
- Betting round
- Folded and all-in statuses
- Other relevant game engine state

Support multiple consecutive undo operations within the current
hand.

Do not silently cross completed-hand boundaries.

Require host confirmation for destructive actions.

Record administrative corrections internally, but hide host administrative
actions from the displayed History sidebar. Gameplay through host fallback
controls remains visible.

## 13. Persistence and reconnection

Persist the game in SQLite after every accepted state-changing
action using transactions.

The application must survive:

- Browser refresh
- Phone screen locking
- Temporary Wi-Fi disconnection
- WebSocket disconnection
- Server restart
- Unexpected application termination

Give each player a cryptographically random session credential.

Store it appropriately in the browser so that refreshing the page
does not create another player.

On reconnection, restore the player's current state.

Do not allow a player to impersonate another player simply by
entering their nickname.

Provide a host-mediated recovery mechanism if a player loses their
browser session.

A disconnected player must not be automatically folded.

The host should be able to resolve the situation manually.

After a server restart, offer the host the option to resume the
persisted game.

## 14. Correctness requirements

The application must maintain the following invariants:

- No player has a negative stack.
- No contribution is negative.
- All chip amounts are integers.
- Only the current acting player can perform betting actions.
- Folded players cannot win pots.
- All-in players cannot perform further betting actions.
- A player cannot contribute more chips than they possess.
- Each chip is accounted for exactly once.
- Total chips are conserved except for explicitly recorded
  buy-ins, rebuys, cash-outs and administrative corrections.
- Pot distribution never creates or destroys chips.
- An invalid request never changes the game state.
- A duplicate request never applies an action twice.

Use a single consistent representation for chip accounting.
Avoid double-counting current bets when calculating the total pot.

Implement explicit invariant checks that can be used during testing.

## 15. Testing

Write comprehensive automated tests.

Do not consider the project complete merely because the server
starts successfully.

### Poker engine tests

Cover at least:

- Two-player games
- Three-player games
- Six-player games
- Ten-player games
- Blind rotation
- Heads-up turn order
- Pre-flop big blind option
- Everyone checking
- Everyone calling
- Multiple consecutive raises
- Invalid minimum raises
- Folding until one player remains
- Short-stack blind posting
- Short all-in calls
- Incomplete all-in raises
- Reopening betting
- Cumulative short raises
- Multiple side pots
- Folded players contributing to side pots
- Returning uncalled excess
- Split pots
- Odd-chip distribution
- Rebuys
- Players sitting out
- Players leaving between hands
- Undo operations
- Chip conservation
- Transitions between betting rounds

Include these specific accounting tests:

1. Three players contribute 100, 200 and 300 respectively,
   with no folds.
   Expected main pot: 300.
   Expected side pot: 200.
   Expected uncalled return: 100.

2. Four players contribute 50, 100, 200 and 200 respectively,
   with no folds.
   Expected pots: 200, 150 and 200.

3. Three players contribute 100, 100 and 100.
   One player folds.
   Expected pot: 300.
   Only the remaining two players are eligible.

4. A player has already contributed 20 and raises to 100.
   Exactly 80 additional chips must be deducted.

5. With blinds 5/10, a player raises to 30.
   The next minimum full raise is to 50.

6. A player raises to 100 from an existing bet of 40.
   The next minimum full raise is to 160.

Also implement randomized legal-action simulations for many
complete hands.

Check invariants after every simulated state transition.

Ensure simulations terminate and report reproducible random seeds
when failures occur.

### Backend tests

Verify:

- WebSocket synchronization
- Invalid actions
- Out-of-turn actions
- Duplicate actions
- Concurrent requests
- Stale revisions
- Player authentication
- Host authorization
- Reconnection
- Persistence after restart

### Browser tests

Use Playwright to simulate a host and multiple independent players
using separate browser contexts.

Test complete hands from joining through payout.

Test at least these viewport sizes:

- 320 × 568
- 375 × 667
- 390 × 844
- 430 × 932
- 844 × 390
- 1440 × 900

Verify that:

- Main information is readable.
- Buttons are accessible.
- Numbers do not overflow.
- Normal playing screens do not require scrolling.
- Betting overlays work.
- Players cannot act out of turn.
- Interface state updates without refreshing.
- Reconnection works.
- Host controls work.

Capture and inspect screenshots of the important interface states.

Use Chromium and WebKit where available.

Fix any visual or functional problems discovered during testing.

Do not claim to have tested on physical devices unless you
actually have.

## 16. Code quality

Use:

- Python type annotations
- Enums for game phases and action types
- Dataclasses or similarly clear state models
- Descriptive identifiers
- Small focused functions
- Clear separation of responsibilities
- Documentation for nontrivial poker rules
- Consistent formatting

Avoid overengineering.

Use Ruff for linting and formatting.

Provide a suitable .gitignore.

Do not commit virtual environments, databases, generated caches,
session credentials or other runtime artifacts.

## 17. Deliverables

Create all files necessary for a complete application.

Include:

- Application source code
- Frontend source code
- Poker engine
- Database initialization
- Automated tests
- Dependency specification
- Startup script
- README.md
- RULES.md explaining implemented poker rules and conventions
- .gitignore

The README must include:

- Project overview
- Requirements
- Exact installation commands
- Exact startup commands
- Connecting phones
- Local network configuration
- macOS firewall troubleshooting
- Wi-Fi client isolation troubleshooting
- Preventing phone screens from locking
- Resuming a previous game
- Resetting the game
- Running automated tests
- Project structure
- Known limitations

## 18. Execution instructions

Begin by inspecting the existing workspace.

If the workspace is empty, initialize the entire project yourself.

Create an internal implementation plan and execute it without
waiting for approval between milestones.

Recommended implementation order:

1. Project structure and dependencies
2. Poker engine and state representation
3. Poker engine unit tests
4. Side pots and exceptional betting situations
5. Persistence and undo
6. FastAPI and WebSocket communication
7. Host dashboard
8. Mobile player interface
9. QR code and startup workflow
10. Integration tests
11. Browser and responsive layout tests
12. Visual refinement
13. Documentation
14. Final verification

Install dependencies in the project virtual environment.

Run the application locally.

Run the tests yourself.

Debug and fix failures.

Inspect the rendered interfaces using available browser tools.

Do not leave placeholder implementations, mock functionality,
unfinished TODOs or nonfunctional controls.

Do not replace difficult functionality with simplified behavior
without explicitly documenting the limitation.

Do not stop at an MVP if requested functionality remains unfinished.

If a particular tool or dependency is unavailable, attempt a
reasonable alternative and continue all independent work.

Do not modify unrelated files or system-wide settings.

## 19. Definition of done

The task is complete when:

- The application can be started using one command after setup.
- A host can create a game.
- Multiple phones can join using a QR code.
- Players can configure their starting stacks.
- The host can configure seating order and blinds.
- Betting actions work in the correct order.
- Betting rules are enforced server-side.
- Side pots and all-ins are correctly handled.
- Dealer-only physical dealing popups gate betting at hand start and every street.
- The dealer can settle showdown pots and the incoming dealer can start the next hand from a phone.
- All-in runouts require confirmation of each remaining board street.
- Dealer permissions are server-validated and never grant administrative controls.
- QR, history and blind settings are in closed-by-default sidebars opened
  from the top bar; history does not appear on the main screen.
- Blinds can be adjusted during play, effective from the next hand.
- Winners can be selected manually.
- Chips are distributed correctly.
- Multiple consecutive hands can be played.
- Players can reconnect.
- Game state survives a server restart.
- Undo works.
- The mobile interface is minimalist and readable.
- Automated tests pass.
- Documentation is complete.

At completion, provide a concise report containing:

1. What was implemented.
2. How to install and launch the application.
3. How to connect the phones.
4. Test results, including the number of passing tests.
5. Any remaining limitations or unverified behavior.

Only report tests as passing if you actually executed them.
