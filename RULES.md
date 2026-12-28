# Betting rules and table conventions

No-Limit Texas Hold'em with physical cards and manual winner selection. Amounts are integer abstract chips.

## Seats, button, and blinds

- Seats run clockwise. Starting a hand requires 2–10 players with chips who are not sitting out. Mid-hand arrivals wait for the next hand. Disconnection never folds or skips a player.
- The host chooses the initial dealer. With three or more players, the next two active seats post small/big blinds. Pre-flop action starts left of the big blind; later streets start left of the dealer.
- Heads-up, the dealer posts the small blind and acts first pre-flop; the big blind acts first afterward.
- Use the moving-button home-game convention: advance the dealer to the next active seat, skipping sitting-out/busted seats. Heads-up, including transition from multiway, the next big blind is the first active seat clockwise after the previous big blind; the other player becomes dealer. If the previous blind's seat was removed, use the remaining stored seating order. This is not a tournament dead-button system.
- Blinds post up to the player's stack. A short big blind preserves the nominal call and full-raise increment while multiple stacks can bet. With only one stack able to bet, its call is capped at the largest live opposing wager; no dry side-pot bet is permitted.
- Blind changes during a hand, including showdown or pause, apply before the next hand's blind posting. Every street of the current hand keeps its original blind rules. Between hands, changes apply immediately. Saving current values cancels a queued change.
- Seating changes follow the same scheduling rule. Current-hand turn order, positions, and odd-chip payouts retain the current seating. The incoming dealer is determined using the scheduled order. Orders must contain every seated player exactly once; later arrivals append and removals are removed from the scheduled order.
- Scheduled blinds and seating survive undo and restart.

## Actions and reopening

- Only the current actor may act; paused games accept no betting. Check requires no outstanding call. Call contributes the smaller of the owed amount and remaining stack.
- Bet/raise amounts are **total current-street wagers**: raising to 100 with 20 already bet adds 80.
- Minimum opening bet and initial pre-flop full-raise increment equal the big blind. A full raise adds at least the last full bet/raise increment: raising from 10 to 30 makes the next minimum 50.
- A smaller increase is allowed only as an all-in. It increases the call without reducing the full-raise increment. After a post-flop opening all-in of 6 with a big blind of 10, the minimum full raise is to 16.
- Reopening is individual: save the highest wager and full-raise increment after each player's action. That player may raise again once the increase faced reaches their saved increment; unacted players retain raising rights. Multiple short all-ins can cumulatively reopen action. Calling an intermediate short raise resets that player's reference point.
- Every action committing the remaining stack requires explicit confirmation, including short calls and numeric wagers. All-in never bypasses lost raising rights.

Raise sizing follows the no-limit principles in [Poker TDA's rules and illustrations](https://www.pokertda.com/view-poker-tda-rules/), subject to the home-game conventions above.

## Hand flow

- Pending action is tracked separately from equal wagers. The big blind retains its pre-flop option after calls. Folded/all-in players do not act; the sole remaining stack must still call a live all-in wager.
- If one non-folded player remains, award the pot automatically. Otherwise a betting round ends after all required actions and calls, returning uncalled excess.
- Starting a hand requires confirmation of physical hole cards. Street transitions reset street bets, preserve hand contributions, and block betting until the dealer or host confirms the physical deal.
- Once at most one live player has chips behind and calls are resolved, enter showdown. Confirm remaining board streets in order before payout preview or settlement. River betting proceeds directly to winner selection. Street bets remain at showdown until settlement.
- Dealer tasks remain available after folding or going all-in. Only the designated dealer or host can confirm deals, settle, or start a hand. Starting the next hand always requires an explicit action from the incoming dealer or host.

## Pots and awards

- Total pot equals all hand contributions. Street bets are already included; never count them twice. Contributions persist across streets and folds, subject to uncalled returns, and clear at settlement or cancellation.
- Layer contributions at distinct amounts. Folded chips contribute but cannot win. Merge adjacent layers with identical eligibility. A unique top layer is an uncalled return.

| Contributions | Contested pots | Uncalled return |
| --- | --- | --- |
| 100, 200, 300 | 300 main + 200 side | 100 to the third player |
| 50, 100, 200, 200 | 200 main + 150 side + 200 side | 0 |
| 100, 100, 100; one folds | 300 for the two live players | 0 |

- Select eligible winners per pot. A single-eligible pot is selected automatically as part of settlement. Multiple winners split equally using integer division; odd chips go clockwise starting left of the dealer. Each pot starts its own ordering, independent of selection order.
- Preview does not change state; settlement requires confirmation. All contributions clear, and stacks plus unsettled contributions always equal recorded chip supply. The table is responsible for identifying winners.

## Administration and recovery

- Buy-ins, rebuys, removals/cash-outs, and stack corrections explicitly change chip supply. Rebuys may be disabled. These changes and sitting out happen between hands, except waiting players may buy in mid-hand. Nicknames cannot claim an existing seat.
- Undo restores the complete pre-action betting/dealing state, including contributions, flags, pending actors, reopening rights, phase, and pending card instruction. It preserves later waiting-player buy-ins, current pause status, and scheduled blinds/seating. It stops at settlement; administrative changes are not betting undo entries. Physical exposure of cards must be resolved at the table.
- Restart requires explicit host resume and preserves pending deals and pause status. Older manual-dealing saves enter the confirmation flow; older automatic-flow saves infer the already-exposed board.
- Ending a game requires confirmation and returns unsettled contributions to their contributors. Replacing the game requires confirmation and invalidates player sessions. Only one current game is kept.

For user recovery steps see [README.md](README.md#recovery-and-reset); for command validation and persistence see [ARCHITECTURE.md](ARCHITECTURE.md).
