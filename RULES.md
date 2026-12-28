# Betting rules and table conventions

TABLE manages No-Limit Texas Hold’em betting only. Players deal and evaluate physical cards. All values are integer abstract chips. The server validates every action; clients cannot directly edit stacks, turn order or payouts.

## Seats, button and blinds

Seats run clockwise in dashboard order. Two to ten players with positive stacks and not sitting out are needed to start a hand. Joining during a hand does not join that hand. Disconnection does not change eligibility, automatically fold a hand or skip a turn.

The host chooses the initial dealer. With three or more players, the small blind and big blind are the next two active seats clockwise after the dealer. Pre-flop action begins left of the big blind; all later streets begin left of the dealer. A heads-up dealer posts the small blind and acts first pre-flop. The other player posts the big blind and acts first post-flop. D and SB badges combine in heads-up play.

This app uses a **moving button convention** rather than a dead-button tournament system: between multiway hands, the button advances to the next active seat. Sitting-out and zero-stack players are skipped. When heads-up, including the transition from a multiway table, the next big blind is the first active seat clockwise after the previous big blind; the other player becomes dealer/SB. This prevents a repeated big blind on the transition. If the previous blind’s seat has been removed altogether, the remaining stored seating order supplies the clockwise anchor. Moving/reseating players between hands is an explicit host adjustment. This is a friendly home-game convention, not a complete tournament elimination/dead-button implementation.

Blinds post automatically, capped at the player’s stack. A short big blind does not reduce the nominal pre-flop call or full-raise increment while multiple stacks can still bet. If only one player has chips behind, their required call is capped at the actual largest live opposing wager: there can be no dry side-pot bet.

The host can change blinds from **Settings** after the game begins. During a hand, the validated change is queued for the next hand, including when saved during showdown or while paused. The current hand keeps its original blinds for posting, opening-bet minimums and full-raise calculations on every street. The next explicit **Start next hand** applies the queue before posting blinds and resets the initial raise increment to the new big blind. Between hands, changing blinds updates the next hand's configuration immediately. Current and queued values are shown separately; saving the current values cancels a queue. Scheduled values survive undo and server restart. Blind changes never add, remove or move chips in the current hand.

The host can also edit clockwise seating in **Settings → Seating order** during play. Changes saved during a hand, including showdown or a pause, are queued until the next hand. Current turn order, position badges and odd-chip payouts keep the current seating through settlement. The next dealer prompt uses the queued order, and starting the next hand applies it before selecting positions and posting blinds. Saving between hands applies the order immediately for the next hand. Saving the current order cancels a queue. Scheduled seating survives undo and server restart; later arrivals append to it, and removed players are removed from it. Every submitted order must contain all seated players exactly once.

## Action and wager size

- Only the current actor can fold, check, call, bet, raise or go all-in. A paused game accepts no betting actions.
- Checking requires no outstanding call. Calling contributes the smaller of the required difference and the player’s stack; the button shows that exact additional amount.
- Bet/raise amounts are **total current-street wagers**. A player with 20 already committed who raises to 100 contributes exactly 80 more.
- The minimum opening bet is the big blind. The initial minimum full-raise increment pre-flop is also the big blind.
- Each full raise must add at least the last full bet/raise increment to the current highest wager. With 5/10 blinds, raising to 30 is a 20-chip increment, so the next minimum is 50. Raising from 40 to 100 is a 60-chip increment, so the next minimum is 160.
- A smaller increase is legal only when it commits that player’s entire stack. It changes the amount to call, but does not reduce the last full-raise increment.
- After a post-flop opening all-in below a full minimum bet, a new full raise adds the big blind on top of that actual short wager. For example, with a 10 big blind and a 6-chip opening all-in, the minimum full raise is to 16. This is no-limit raising, not a limit-poker “completion.”
- The app requires explicit confirmation whenever the player commits their remaining stack, including short calls, numeric bet/raise amounts equal to their maximum, and the dedicated all-in action. An all-in does not bypass lost raising rights.

Raise sizing and cumulative reopening follow the no-limit principles in [Poker TDA’s rules and illustration addendum](https://www.pokertda.com/view-poker-tda-rules/); this app implements only betting rules and the expressly documented home-game conventions here.

## Reopening and completion

For every actor, the engine remembers the highest wager after their last action and the full-raise increment at that point. A player may raise again if they have not acted on this street, or the new wager they face has increased by at least that saved increment. Multiple short all-ins can cumulatively satisfy that threshold. Calling an intermediate short raise resets that player’s individual reference point. An increase that is insufficient to reopen one player can still leave an unacted player free to raise.

The engine tracks pending action independently of equal chip totals. In particular, the big blind retains its pre-flop check/raise option after all calls. A round ends only when required actions and calls are complete. All-in and folded players do not act. A sole player with chips behind must still call a live all-in wager, but cannot create an uncontested additional bet. When only one non-folded player remains, they receive the pot automatically.

On round completion, uncalled excess is returned and the engine enters the next street’s **physical dealing gate**, resets current-street bet numbers and preserves hand contributions. The dealer’s phone opens one instruction with a burn-card reminder and a **Cards dealt** button. All betting is blocked until that confirmation; only then is the next actor selected. Starting a hand similarly requires confirmation of two hole cards per player. There is no countdown. The host can confirm a deal as a fallback or Pause when needed.

When at most one live player has chips remaining and all calls are resolved, the app enters showdown. The dealer must confirm the remaining board streets in order (flop, turn, river as needed) before payout preview or settlement is permitted. A river round proceeds directly to winner selection after action finishes. Current-street commitments stay visible at showdown until settlement; they reset to zero for a new betting street or completed payout. Payout confirmation and starting the next hand require an explicit dealer or host action. The next-hand prompt belongs to the incoming dealer, using the same moving-button and heads-up rotation rules as blind posting. A new hand never starts automatically.

## Pots and awards

Each player has a remaining stack, street bet and total hand contribution. A street bet is a subset of the hand contribution; it is **never added to the total pot a second time**. The total pot is the sum of all hand contributions.

Phones show large Stack and Bet values, with the whole-hand total in a small **Committed: x** line right-aligned above the divider separating the values and controls. The current-street Bet stays blue. Missing or invalid displayed amounts default to zero. Committed persists across streets and after folding, subject to uncalled returns, and clears when the hand is settled or cancelled. The host seat table shows Stack and Committed, with plain black text for Committed; the table's overall current bet remains a separate metric.

Contributions are layered at their distinct amounts. At each level, every player reaching that level contributes the difference from the previous level. Folded chips remain in those layers, but folded players are excluded from eligibility. Adjacent layers with identical eligibility are merged. A unique top layer is an uncalled return, not a pot to be won.

Examples:

| Contributions | Contested pots | Uncalled return |
| --- | --- | --- |
| 100, 200, 300 | 300 main + 200 side | 100 to the third player |
| 50, 100, 200, 200 | 200 main + 150 side + 200 side | 0 |
| 100, 100, 100; one folds | 300; only the two live players eligible | 0 |

At showdown the current dealer selects eligible winners per contested pot on their phone; the host dashboard retains the same fallback controls. A single-eligible pot is selected and awarded automatically as part of settlement, requiring no winner decision. Selecting several winners splits that pot equally using integer division. Odd chips are assigned to selected winners in clockwise order, beginning left of the dealer. Each pot starts its own odd-chip ordering; list order in the selection does not affect the result.

The main host display shows the total pot and large seats rather than a persistent pot-breakdown widget. Individual pots and eligibility remain visible for winner selection and payout review, where they are required for correct settlement. Joining QR, history and blind settings are available through their top-bar buttons in closed-by-default sidebars. History shows the latest 30 non-administrative events, newest first, updates during play while open, and scrolls when needed. Host administrative actions remain recorded internally but are hidden from the sidebar; gameplay through host fallback controls remains visible.

Payouts are previewed without changing the state and require final dealer or host confirmation. All contributions clear at settlement. Stacks plus unsettled contributions always equal the recorded chip supply. The table is responsible for accurately identifying physical-card winners. Dealer controls stay available after folding or going all-in. Only this settlement workflow exposes eligible opponents’ names and pot amounts on a phone; ordinary scoreboards remain private. Administrative controls remain host-only.

## Administration, undo and recovery

Buy-ins, rebuys, removals/cash-outs and stack corrections explicitly change the recorded chip supply. Rebuys can be disabled. These changes and sitting-out changes are restricted to between hands, except that new waiting players may buy in during a hand. Seating changes during a hand are scheduled for the next hand. Nicknames cannot impersonate an existing player.

Undo stores the entire state before each betting action and physical-deal confirmation. Consecutive undo restores stacks, street/hand contributions, folded/all-in flags, pending actors, individual reopening rights, last raise and phase. Undoing a deal confirmation restores its pending instruction. Undoing a street-closing action reverses its transition and restores the preceding street’s betting state. Actual exposed cards cannot be reversed by software; the table must resolve any physical-card mistake. Waiting players who joined subsequently retain their seats and buy-ins. The host’s current pause setting, latest scheduled blind settings and scheduled seating are preserved. Undo does not cross a settled-hand boundary. Blind changes, rebuys, session recovery and seat changes are administrative actions, not betting undo entries.

Older saved games and undo snapshots with a manual dealing pause enter the next street’s dealer-confirmation gate when resumed or restored. Automatic-flow saves without board tracking infer their already-exposed board from the current street. New saved games retain the exact pending card instruction and board count. Server recovery never confirms a new-flow instruction automatically. If explicitly paused, games stay paused until the host resumes them.

Ending a game is a confirmed administrative cancellation: any unresolved contributions return to their contributors, without guessing winners, and stacks become final. A new game discards the old table only after explicit confirmation. No permanent multi-game accounting ledger is maintained.

Revision checks and a single server command lock serialize all clients. Each command includes a unique request ID. Accepted commands, state, undo and request receipts commit in one SQLite transaction. Repeating the same ID/payload is acknowledged without applying it again; reusing the ID for a different payload is rejected. Invalid or stale actions do not alter engine state. Browser reconnection restores the player from its random credential; lost-session recovery is a private, expiring, single-use host-issued link.
