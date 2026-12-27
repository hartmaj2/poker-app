"""No-limit betting, without any dependency on networking or storage.

Every command executes on a copy: failures leave both state and undo intact.
Reopening is measured individually against the wager each player last faced.
"""

from copy import deepcopy
from dataclasses import asdict, replace
from typing import Any
from uuid import uuid4

from poker.models import MAX_SAFE_CHIPS, Action, Config, Phase, Player, Pot, RuleError, State, chips

BETTING_PHASES = (Phase.PREFLOP, Phase.FLOP, Phase.TURN, Phase.RIVER)
BETWEEN_HANDS = (Phase.LOBBY, Phase.COMPLETE)


def calculate_pots(players: list[Player]) -> tuple[list[Pot], dict[str, int]]:
    """Layer contributions. A unique top layer is an uncalled return.

    Layers with identical eligibility are merged (including folded dead money).
    Contributions are the sole source of pot accounting; bets are a subset.
    """
    levels = sorted({p.contribution for p in players if p.contribution})
    pots: list[Pot] = []
    returns: dict[str, int] = {}
    previous = 0
    for level in levels:
        contributors = [p for p in players if p.contribution >= level]
        amount = (level - previous) * len(contributors)
        previous = level
        if len(contributors) == 1:
            returns[contributors[0].id] = amount
            continue
        eligible = [p.id for p in contributors if p.in_hand and not p.folded]
        # Folded-only upper layers are dead money for the remaining live pot.
        if not eligible:
            eligible = [p.id for p in players if p.in_hand and not p.folded]
        if pots and pots[-1].eligible == eligible:
            pots[-1].amount += amount
        else:
            pots.append(Pot(amount, eligible))
    return pots, returns


class Engine:
    def __init__(self, state: State | None = None, undo: list[dict] | None = None):
        self.state = state or State()
        self.undo = undo or []

    def export(self) -> dict:
        return {"state": self.state.to_dict(), "undo": self.undo}

    @classmethod
    def restore(cls, data: dict) -> "Engine":
        return cls(State.from_dict(data["state"]), data.get("undo", []))

    def execute(self, command: str, **args: Any) -> Any:
        trial = Engine(deepcopy(self.state), deepcopy(self.undo))
        if command.startswith("_") or command not in {
            "configure",
            "set_blinds",
            "join",
            "remove",
            "seat",
            "select_dealer",
            "stack",
            "sit_out",
            "start_hand",
            "confirm_deal",
            "act",
            "payout",
            "pause",
            "undo_action",
            "end",
        }:
            raise RuleError("Unknown command.")
        if command in {"act", "payout", "confirm_deal"}:
            trial.undo.append(self.state.to_dict())
        result = getattr(trial, command)(**args)
        trial.check_invariants()
        self.state, self.undo = trial.state, trial.undo
        return result

    def player(self, player_id: str) -> Player:
        for player in self.state.players:
            if player.id == player_id:
                return player
        raise RuleError("Player no longer belongs to this game.")

    def log(self, message: str) -> None:
        self.state.history.append(message)
        self.state.history = self.state.history[-250:]

    def between_hands(self) -> None:
        if self.state.phase not in BETWEEN_HANDS:
            raise RuleError("This change is only allowed between hands.")

    def configure(self, config: dict) -> None:
        if self.state.phase != Phase.LOBBY:
            raise RuleError("Configure blinds and buy-ins before starting the game.")
        try:
            settings = Config(**config)
        except TypeError as exc:
            raise RuleError("Invalid game settings.") from exc
        settings.validate()
        self.state.config = settings
        self.state.pending_blinds = None
        self.log("Host updated game settings")

    def set_blinds(self, small_blind: int, big_blind: int) -> None:
        """Change the next hand's blinds without changing an active street's rules."""
        if self.state.phase == Phase.ENDED:
            raise RuleError("Create a new game before changing blinds.")
        settings = replace(self.state.config, small_blind=small_blind, big_blind=big_blind)
        settings.validate()
        if self.state.phase in BETWEEN_HANDS:
            self.state.config = settings
            self.state.pending_blinds = None
            self.log(f"Host sets blinds to {small_blind:,} / {big_blind:,}")
        else:
            current = self.state.config
            self.state.pending_blinds = (
                None
                if (small_blind, big_blind) == (current.small_blind, current.big_blind)
                else {"small_blind": small_blind, "big_blind": big_blind}
            )
            self.log(f"Host sets next-hand blinds to {small_blind:,} / {big_blind:,}")

    def join(self, name: str, stack: int | None = None, player_id: str | None = None) -> str:
        if self.state.phase == Phase.ENDED:
            raise RuleError("This game has ended. Wait for the host to create a new game.")
        if len(self.state.players) >= 10:
            raise RuleError("The table is full (10 seats).")
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 24:
            raise RuleError("Use a nickname between 1 and 24 characters.")
        name = name.strip()
        if any(ord(c) < 32 for c in name):
            raise RuleError("Nickname contains unsupported characters.")
        if any(p.name.casefold() == name.casefold() for p in self.state.players):
            raise RuleError("That nickname is already seated. Ask the host for session recovery.")
        amount = self.state.config.starting_stack
        if self.state.config.individual_stacks and stack is not None:
            amount = chips(stack, positive=True)
        player_id = player_id or uuid4().hex
        if any(p.id == player_id for p in self.state.players):
            raise RuleError("Player is already seated.")
        if self.state.chip_supply + amount > MAX_SAFE_CHIPS:
            raise RuleError("The table has reached its chip accounting limit.")
        self.state.players.append(Player(player_id, name, amount))
        if self.state.pending_seating is not None:
            self.state.pending_seating.append(player_id)
        self.state.chip_supply += amount
        self.log(f"{name} joins with {amount:,}")
        return player_id

    def remove(self, player_id: str) -> None:
        self.between_hands()
        player = self.player(player_id)
        # Preserve a missing button's clockwise anchor when a seat leaves.
        if self.state.dealer == player_id:
            order = self.clockwise(player_id, self.state.players)
            self.state.dealer = order[-1].id if order else None
        self.state.chip_supply -= player.stack
        self.state.players.remove(player)
        if self.state.pending_seating is not None:
            self.state.pending_seating.remove(player_id)
        self.log(f"Host removes {player.name}; cash-out {player.stack:,}")

    def seat(self, order: list[str]) -> None:
        if self.state.phase == Phase.ENDED:
            raise RuleError("Create a new game before changing seating.")
        if (
            not isinstance(order, list)
            or len(order) != len(self.state.players)
            or any(not isinstance(pid, str) for pid in order)
        ):
            raise RuleError("Seating must include every player exactly once.")
        if set(order) != {p.id for p in self.state.players} or len(set(order)) != len(order):
            raise RuleError("Seating must include every player exactly once.")
        if self.state.phase in BETWEEN_HANDS:
            self.state.players = [self.player(pid) for pid in order]
            self.state.pending_seating = None
            self.log("Host updates clockwise seating order")
        else:
            self.state.pending_seating = (
                None if order == [p.id for p in self.state.players] else list(order)
            )
            self.log(
                "Host schedules clockwise seating order for next hand"
                if self.state.pending_seating is not None
                else "Host cancels next-hand seating change"
            )

    def select_dealer(self, player_id: str) -> None:
        if self.state.phase != Phase.LOBBY:
            raise RuleError("Select the initial dealer before starting the game.")
        self.state.dealer = self.player(player_id).id
        self.log(f"Host selects {self.player(player_id).name} as initial dealer")

    def stack(self, player_id: str, amount: int, rebuy: bool = False) -> None:
        self.between_hands()
        if type(rebuy) is not bool:
            raise RuleError("Rebuy must be true or false.")
        player = self.player(player_id)
        chips(amount, positive=rebuy)
        if rebuy and not self.state.config.rebuys:
            raise RuleError("Rebuys are disabled.")
        new_stack = player.stack + amount if rebuy else amount
        delta = new_stack - player.stack
        if self.state.chip_supply + delta > MAX_SAFE_CHIPS:
            raise RuleError("The table has reached its chip accounting limit.")
        self.state.chip_supply += delta
        player.stack = new_stack
        player.all_in = False
        self.log(
            f"Host {'rebuy' if rebuy else 'stack correction'}: {player.name} {delta:+,} → {new_stack:,}"
        )

    def sit_out(self, player_id: str, value: bool) -> None:
        self.between_hands()
        if type(value) is not bool:
            raise RuleError("Sitting out must be true or false.")
        player = self.player(player_id)
        player.sitting_out = value
        self.log(f"Host: {player.name} {'sits out' if value else 'returns'}")

    def clockwise(
        self, after: str | None, candidates: list[Player], *, seats: list[Player] | None = None
    ) -> list[Player]:
        seats = self.state.players if seats is None else seats
        if not seats:
            return []
        index = next((i for i, p in enumerate(seats) if p.id == after), -1)
        rotated = seats[index + 1 :] + seats[: index + 1]
        ids = {p.id for p in candidates}
        return [p for p in rotated if p.id in ids]

    def live(self) -> list[Player]:
        return [p for p in self.state.players if p.in_hand and not p.folded]

    def able(self) -> list[Player]:
        return [p for p in self.live() if not p.all_in]

    def start_hand(self) -> None:
        self.between_hands()
        state = self.state
        active = [p for p in state.players if not p.sitting_out and p.stack > 0]
        if len(active) < 2:
            raise RuleError("At least two players with chips must be sitting in.")
        if state.pending_seating is not None:
            state.players = [self.player(pid) for pid in state.pending_seating]
            state.pending_seating = None
            self.log("Clockwise seating order changes for next hand")
        if state.pending_blinds:
            state.config = replace(state.config, **state.pending_blinds)
            state.pending_blinds = None
            self.log(f"Blinds change to {state.config.small_blind:,} / {state.config.big_blind:,}")
        state.dealer = self.next_dealer()
        for player in state.players:
            player.bet = player.contribution = 0
            player.in_hand = player in active
            player.folded = player.all_in = False
            player.acted_at = None
            player.reopen_size = state.config.big_blind
        state.hand_number += 1
        state.phase = Phase.PREFLOP
        state.summary = []
        state.paused = False
        state.awaiting_deal = False
        state.cards_pending = "hole"
        state.board_cards = 0
        state.highest_bet = state.last_raise = state.config.big_blind
        state.small_blind = (
            state.dealer if len(active) == 2 else self.clockwise(state.dealer, active)[0].id
        )
        state.big_blind = self.clockwise(state.small_blind, active)[0].id
        self.log(f"Hand {state.hand_number} — pre-flop")
        for pid, amount, label in (
            (state.small_blind, state.config.small_blind, "small blind"),
            (state.big_blind, state.config.big_blind, "big blind"),
        ):
            player = self.player(pid)
            posted = min(player.stack, amount)
            self.commit(player, posted)
            self.log(f"{player.name} posts {label} {posted:,}")
        state.pending = [p.id for p in self.able()]
        state.actor = None
        self.undo.clear()

    def next_dealer(self) -> str | None:
        state = self.state
        seats = (
            state.players
            if state.pending_seating is None
            else [self.player(pid) for pid in state.pending_seating]
        )
        active = [p for p in seats if not p.sitting_out and p.stack > 0]
        if len(active) < 2:
            return None
        if not state.hand_number:
            return state.dealer if state.dealer in {p.id for p in active} else active[0].id
        if len(active) == 2 and state.big_blind:
            bb = self.clockwise(state.big_blind, active, seats=seats)[0]
            return next(p.id for p in active if p.id != bb.id)
        return self.clockwise(state.dealer, active, seats=seats)[0].id

    def dealer_id(self) -> str | None:
        return self.next_dealer() if self.state.phase in BETWEEN_HANDS else self.state.dealer

    def require_dealer(self, player_id: str) -> None:
        if self.state.phase == Phase.ENDED or player_id != self.dealer_id():
            raise RuleError("Only the designated dealer can do this.")
        if self.state.paused:
            raise RuleError("Wait for the host to resume the game.")

    def confirm_deal(self) -> None:
        state = self.state
        if state.paused or not state.cards_pending:
            raise RuleError("There is no deal to confirm, or the game is paused.")
        stage = state.cards_pending
        state.cards_pending = None
        if stage != "hole":
            state.board_cards = {"flop": 3, "turn": 4, "river": 5}[stage]
        self.log(f"Dealer confirms {stage} cards dealt")
        if state.phase == Phase.SHOWDOWN:
            state.cards_pending = {0: "flop", 3: "turn", 4: "river"}.get(state.board_cards)
        else:
            self.set_next(state.big_blind if stage == "hole" else state.dealer)

    def dealer_view(self, player_id: str) -> dict | None:
        state = self.state
        if (
            not player_id
            or state.phase == Phase.ENDED
            or player_id != self.dealer_id()
            or state.paused
        ):
            return None
        if state.phase in BETWEEN_HANDS:
            return {
                "kind": "start",
                "title": "Ready to deal?",
                "detail": "Start the next hand when everyone is ready."
                if state.hand_number
                else "Start when seating is set and everyone is ready.",
                "summary": state.summary,
            }
        if state.cards_pending:
            stage = state.cards_pending
            return {
                "kind": "deal",
                "title": {
                    "hole": "Deal 2 cards each",
                    "flop": "Deal 3 cards",
                    "turn": "Deal 1 card",
                    "river": "Deal 1 card",
                }[stage],
                "detail": "Deal face down, one at a time, starting left of you."
                if stage == "hole"
                else f"Burn 1 card, then deal the {stage} face up.",
                "stage": stage,
            }
        if state.phase == Phase.SHOWDOWN:
            eligible = {pid for pot in self.pots() for pid in pot.eligible}
            return {
                "kind": "showdown",
                "title": "Who won?",
                "detail": "Compare the physical cards. Select every winner for a tie.",
                "pots": [asdict(pot) for pot in self.pots()],
                "players": [
                    {"id": p.id, "name": p.name} for p in state.players if p.id in eligible
                ],
            }
        return None

    def commit(self, player: Player, additional: int) -> None:
        if additional < 0 or additional > player.stack:
            raise RuleError("Insufficient chips.")
        player.stack -= additional
        player.bet += additional
        player.contribution += additional
        player.all_in = player.stack == 0

    def can_raise(self, player: Player) -> bool:
        rights = (
            player.acted_at is None
            or self.state.highest_bet - player.acted_at >= player.reopen_size
        )
        # No dry side-pot bets. An opponent must be able to match some increase.
        contested = any(
            other.id != player.id and other.bet + other.stack > self.state.highest_bet
            for other in self.able()
        )
        return rights and contested and player.bet + player.stack > self.state.highest_bet

    def legal_actions(self, player_id: str) -> dict:
        player = self.player(player_id)
        state = self.state
        if (
            state.paused
            or state.actor != player_id
            or state.awaiting_deal
            or state.cards_pending
            or state.phase not in BETTING_PHASES
        ):
            return {}
        required = state.highest_bet
        if len(self.able()) <= 1:
            required = min(
                required, max((p.bet for p in self.live() if p.id != player.id), default=0)
            )
        call = min(player.stack, max(0, required - player.bet))
        can_raise = self.can_raise(player)
        maximum = player.stack + player.bet
        minimum = (
            state.highest_bet + state.last_raise if state.highest_bet else state.config.big_blind
        )
        result = {
            "fold": True,
            "call": call,
            "check": call == 0,
            "minimum": minimum,
            "maximum": maximum,
            "can_raise": can_raise,
            "wager": ("raise" if state.highest_bet else "bet")
            if can_raise and maximum >= minimum
            else None,
            "all_in": maximum <= required or can_raise,
        }
        return result

    def act(
        self, player_id: str, action: str, amount: int | None = None, confirmed: bool = False
    ) -> None:
        player = self.player(player_id)
        legal = self.legal_actions(player_id)
        if not legal:
            raise RuleError("It is not your turn, or the game is paused.")
        try:
            action_type = Action(action)
        except ValueError as exc:
            raise RuleError("Unknown betting action.") from exc
        state = self.state
        if action_type == Action.FOLD:
            player.folded = True
            self.log(f"{player.name} folds")
        elif action_type == Action.CHECK:
            if not legal["check"]:
                raise RuleError("You must call or fold.")
            self.log(f"{player.name} checks")
        elif action_type == Action.CALL:
            if legal["call"] == 0:
                raise RuleError("There is no bet to call. Check instead.")
            if legal["call"] == player.stack and confirmed is not True:
                raise RuleError("Confirm that this call puts you all-in.")
            self.commit(player, legal["call"])
            self.log(
                f"{player.name} calls {legal['call']:,}" + (" (all-in)" if player.all_in else "")
            )
        else:
            if action_type == Action.ALL_IN:
                if not legal["all_in"]:
                    raise RuleError("Betting has not reopened, or no opponent can contest a raise.")
                target = legal["maximum"]
            else:
                if action_type.value != legal["wager"]:
                    raise RuleError("That bet or raise is not currently legal.")
                target = chips(amount, positive=True, maximum=legal["maximum"])
            if target == legal["maximum"] and confirmed is not True:
                raise RuleError("Confirm your all-in.")
            if target > legal["maximum"] or target <= player.bet:
                raise RuleError("Bet exceeds your stack or does not add chips.")
            if target <= state.highest_bet:
                if action_type != Action.ALL_IN:
                    raise RuleError("Use Call to match the current wager.")
                self.commit(player, target - player.bet)
                self.log(f"{player.name} calls all-in to {target:,}")
            else:
                if not legal["can_raise"]:
                    raise RuleError("Betting has not reopened, or no opponent can contest a raise.")
                increment = target - state.highest_bet
                if target < legal["minimum"] and target != legal["maximum"]:
                    raise RuleError(f"Minimum total bet is {legal['minimum']:,}.")
                if increment >= state.last_raise:
                    state.last_raise = increment
                self.commit(player, target - player.bet)
                verb = "raises to" if state.highest_bet else "bets"
                state.highest_bet = target
                state.pending = list(
                    dict.fromkeys(
                        state.pending
                        + [p.id for p in self.able() if p.id != player.id and p.bet < target]
                    )
                )
                self.log(
                    f"{player.name} {verb} {target:,}" + (" (all-in)" if player.all_in else "")
                )
        player.acted_at = state.highest_bet
        player.reopen_size = state.last_raise
        state.pending = [pid for pid in state.pending if pid != player.id]
        self.set_next(player.id)

    def set_next(self, after: str | None) -> None:
        state = self.state
        live, able = self.live(), self.able()
        state.pending = [p.id for p in able if p.id in state.pending or p.bet < state.highest_bet]
        if len(live) == 1:
            self.finish_uncontested(live[0])
            return
        if len(able) <= 1:
            # A sole stack may still owe a call, but may never bet into a dry pot.
            state.pending = [
                p.id
                for p in able
                if p.bet
                < min(state.highest_bet, max((o.bet for o in live if o.id != p.id), default=0))
            ]
        if not state.pending:
            self.finish_round()
            return
        state.actor = self.clockwise(after, [self.player(pid) for pid in state.pending])[0].id

    def refund_excess(self) -> None:
        _, returns = calculate_pots(self.state.players)
        for pid, amount in returns.items():
            player = self.player(pid)
            player.contribution -= amount
            player.bet -= min(player.bet, amount)
            player.stack += amount
            player.all_in = player.stack == 0
            self.log(f"{player.name} receives uncalled return {amount:,}")
        if returns:
            self.state.highest_bet = max((p.bet for p in self.state.players), default=0)

    def finish_round(self) -> None:
        self.refund_excess()
        self.state.actor = None
        self.state.pending = []
        self.state.awaiting_deal = False
        if self.state.phase == Phase.RIVER or len(self.able()) <= 1:
            self.state.phase = Phase.SHOWDOWN
            self.state.cards_pending = {0: "flop", 3: "turn", 4: "river"}.get(
                self.state.board_cards
            )
            self.log("Showdown — confirm remaining cards, then select winners")
        else:
            self._next_round()

    def _next_round(self) -> None:
        """The closing action and next street are one atomic, undoable transition."""
        state = self.state
        phases = list(BETTING_PHASES) + [Phase.SHOWDOWN]
        state.phase = phases[phases.index(state.phase) + 1]
        state.awaiting_deal = False
        state.cards_pending = state.phase.value
        state.highest_bet = 0
        state.last_raise = state.config.big_blind
        for player in state.players:
            player.bet = 0
            player.acted_at = None
            player.reopen_size = state.last_raise
        prompts = {
            Phase.FLOP: "Deal the flop — 3 cards",
            Phase.TURN: "Deal the turn — 1 card",
            Phase.RIVER: "Deal the river — 1 card",
        }
        self.log(prompts[state.phase])
        state.pending = [p.id for p in self.able()]
        state.actor = None

    def pots(self) -> list[Pot]:
        pots, _ = calculate_pots(self.state.players)
        return pots

    def payout_breakdown(self, winners: dict[str, list[str]]) -> list[dict]:
        if self.state.phase != Phase.SHOWDOWN or self.state.cards_pending:
            raise RuleError("Confirm all cards are dealt before selecting showdown winners.")
        if not isinstance(winners, dict):
            raise RuleError("Select winners for each pot.")
        pots = self.pots()
        if set(winners) - {str(i) for i in range(len(pots))}:
            raise RuleError("Unknown pot.")
        breakdown = []
        for index, pot in enumerate(pots):
            selected = pot.eligible if len(pot.eligible) == 1 else winners.get(str(index), [])
            if (
                not isinstance(selected, list)
                or not selected
                or len(set(selected)) != len(selected)
                or not set(selected) <= set(pot.eligible)
            ):
                raise RuleError(f"Select eligible winner(s) for pot {index + 1}.")
            order = self.clockwise(self.state.dealer, [self.player(pid) for pid in selected])
            share, remainder = divmod(pot.amount, len(order))
            awards = {}
            for i, player in enumerate(order):
                awards[player.id] = share + int(i < remainder)
            breakdown.append({"amount": pot.amount, "awards": awards})
        return breakdown

    def preview_payout(self, winners: dict[str, list[str]]) -> dict[str, int]:
        awards: dict[str, int] = {}
        for pot in self.payout_breakdown(winners):
            for pid, amount in pot["awards"].items():
                awards[pid] = awards.get(pid, 0) + amount
        return awards

    def payout(self, winners: dict[str, list[str]], confirmed: bool = False) -> dict[str, int]:
        if self.state.paused:
            raise RuleError("Resume the game before confirming payouts.")
        if confirmed is not True:
            raise RuleError("Confirm the payout preview first.")
        awards = self.preview_payout(winners)
        self.refund_excess()
        self.complete(awards)
        return awards

    def finish_uncontested(self, winner: Player) -> None:
        self.refund_excess()
        total = sum(p.contribution for p in self.state.players)
        self.complete({winner.id: total})

    def complete(self, awards: dict[str, int]) -> None:
        state = self.state
        if sum(awards.values()) != sum(p.contribution for p in state.players):
            raise RuleError("Payout does not match the pot.")
        state.summary = []
        for pid, amount in awards.items():
            player = self.player(pid)
            player.stack += amount
            line = f"{player.name} receives {amount:,}"
            state.summary.append(line)
            self.log(line)
        for player in state.players:
            player.bet = player.contribution = 0
            player.all_in = False
        state.phase = Phase.COMPLETE
        state.highest_bet = 0
        state.actor = None
        state.pending = []
        state.awaiting_deal = False
        state.cards_pending = None
        self.undo.clear()
        self.log(f"Hand {state.hand_number} complete")

    def pause(self, value: bool) -> None:
        if type(value) is not bool or self.state.phase in (Phase.LOBBY, Phase.ENDED):
            raise RuleError("Only an active game can be paused or resumed.")
        self.state.paused = value
        self.log("Host pauses game" if value else "Host resumes game")
        if not value and self.state.awaiting_deal:
            self.finish_round()

    def undo_action(self, confirmed: bool = False) -> None:
        if confirmed is not True:
            raise RuleError("Confirm undo first.")
        if not self.undo or self.state.phase in (Phase.COMPLETE, Phase.ENDED):
            raise RuleError("No action to undo in the current hand.")
        paused = self.state.paused
        pending_blinds = deepcopy(self.state.pending_blinds)
        pending_seating = deepcopy(self.state.pending_seating)
        # Joining mid-hand is a buy-in, not an undoable betting action.
        current_players = {p.id: p for p in self.state.players}
        self.state = State.from_dict(self.undo.pop())
        missing = [
            p for pid, p in current_players.items() if pid not in {p.id for p in self.state.players}
        ]
        self.state.players.extend(deepcopy(missing))
        self.state.chip_supply += sum(p.stack for p in missing)
        self.state.paused = paused
        if self.state.pending_blinds != pending_blinds:
            self.log("Host's next-hand blind settings preserved through undo")
        self.state.pending_blinds = pending_blinds
        if self.state.pending_seating != pending_seating:
            self.log("Host's next-hand seating order preserved through undo")
        self.state.pending_seating = pending_seating
        for player in missing:
            self.log(f"{player.name} joins with {player.stack:,} (buy-in preserved through undo)")
        self.log("Host undoes last action")
        if self.state.awaiting_deal and not paused:
            self.finish_round()

    def end(self, confirmed: bool = False) -> None:
        if confirmed is not True:
            raise RuleError("Confirm ending this game.")
        for player in self.state.players:
            player.stack += player.contribution
            player.bet = player.contribution = 0
            player.all_in = False
        self.state.actor = None
        self.state.pending = []
        self.state.highest_bet = 0
        self.state.awaiting_deal = False
        self.state.cards_pending = None
        self.state.paused = False
        self.state.phase = Phase.ENDED
        self.undo.clear()
        self.log(
            "Host ends game; unfinished wagers returned to contributors; stacks are final cash-outs"
        )

    def check_invariants(self) -> None:
        state = self.state
        state.config.validate()
        if state.pending_blinds:
            replace(state.config, **state.pending_blinds).validate()
        assert len(state.players) <= 10
        assert len({p.id for p in state.players}) == len(state.players)
        if state.pending_seating is not None:
            assert len(state.pending_seating) == len(state.players)
            assert set(state.pending_seating) == {p.id for p in state.players}
        assert len({p.name.casefold() for p in state.players}) == len(state.players)
        for player in state.players:
            for amount in (player.stack, player.bet, player.contribution):
                assert type(amount) is int and amount >= 0
            assert player.bet <= player.contribution
            assert not (player.in_hand and player.all_in and player.stack > 0)
        assert sum(p.stack + p.contribution for p in state.players) == state.chip_supply
        assert 0 <= state.chip_supply <= MAX_SAFE_CHIPS
        assert type(state.highest_bet) is int and state.highest_bet >= 0
        assert state.last_raise > 0
        assert len(set(state.pending)) == len(state.pending)
        if state.actor:
            player = self.player(state.actor)
            assert player.in_hand and not player.folded and not player.all_in
            assert player.id in state.pending
            assert state.phase in BETTING_PHASES and not state.awaiting_deal
            assert not state.cards_pending
        assert state.board_cards in (0, 3, 4, 5)
        assert state.cards_pending in (None, "hole", "flop", "turn", "river")
        if state.cards_pending:
            assert state.actor is None
            assert state.phase in (*BETTING_PHASES, Phase.SHOWDOWN)
        pots, returns = calculate_pots(state.players)
        assert sum(p.amount for p in pots) + sum(returns.values()) == sum(
            p.contribution for p in state.players
        )
        for pot in pots:
            assert pot.amount > 0 and pot.eligible
            assert all(not self.player(pid).folded for pid in pot.eligible)

    def host_view(self) -> dict:
        return {
            **self.state.to_dict(),
            "pots": [asdict(p) for p in self.pots()],
            "dealer_task": self.dealer_view(self.dealer_id()),
            "actor_actions": self.legal_actions(self.state.actor) if self.state.actor else {},
            "total_pot": sum(p.contribution for p in self.state.players),
            "can_undo": bool(self.undo) and self.state.phase not in (Phase.COMPLETE, Phase.ENDED),
        }

    def player_view(self, player_id: str) -> dict:
        player = self.player(player_id)
        state = self.state
        badges = [
            label
            for pid, label in (
                (state.dealer, "D"),
                (state.small_blind, "SB"),
                (state.big_blind, "BB"),
            )
            if pid == player_id
        ]
        if state.phase == Phase.LOBBY:
            status = "Ready to play"
        elif state.phase == Phase.ENDED:
            status = "Game ended"
        elif state.phase == Phase.COMPLETE:
            status = "Hand complete"
        elif not player.in_hand:
            status = "Joining next hand"
        elif player.folded:
            status = "Folded"
        elif player.all_in:
            status = "All-in"
        elif state.paused:
            status = "Game paused"
        elif state.actor == player_id:
            status = "Your turn"
        elif state.awaiting_deal or state.cards_pending:
            status = "Waiting for the deal"
        elif state.phase == Phase.SHOWDOWN:
            status = "Showdown"
        else:
            status = "Waiting"
        if player.sitting_out:
            status = "Sitting out"
        elif player.stack == 0 and state.phase in BETWEEN_HANDS:
            status = "Waiting for rebuy"
        return {
            "id": player.id,
            "name": player.name,
            "hand_number": state.hand_number,
            "stack": player.stack,
            "bet": player.bet,
            "contribution": player.contribution,
            "badges": badges,
            "status": status,
            "phase": state.phase.value,
            "folded": player.folded,
            "all_in": player.all_in,
            "actions": self.legal_actions(player_id),
            "dealer_task": self.dealer_view(player_id),
        }
