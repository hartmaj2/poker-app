"""Serializable state; chip amounts are always integers."""

from dataclasses import asdict, dataclass, field
from enum import StrEnum
from typing import Any

MAX_CHIPS = 9_999_999_999
MAX_SAFE_CHIPS = 9_007_199_254_740_991


class RuleError(ValueError):
    pass


class Phase(StrEnum):
    LOBBY = "lobby"
    PREFLOP = "preflop"
    FLOP = "flop"
    TURN = "turn"
    RIVER = "river"
    SHOWDOWN = "showdown"
    COMPLETE = "complete"
    ENDED = "ended"


class Action(StrEnum):
    FOLD = "fold"
    CHECK = "check"
    CALL = "call"
    BET = "bet"
    RAISE = "raise"
    ALL_IN = "all_in"


def chips(value: Any, *, positive: bool = False, maximum: int = MAX_CHIPS) -> int:
    if type(value) is not int or not (int(positive) <= value <= maximum):
        raise RuleError(f"Enter an integer from {int(positive):,} to {maximum:,}.")
    return value


@dataclass
class Config:
    small_blind: int = 5
    big_blind: int = 10
    starting_stack: int = 1000
    individual_stacks: bool = True
    rebuys: bool = True

    def validate(self) -> None:
        chips(self.small_blind, positive=True)
        chips(self.big_blind, positive=True)
        chips(self.starting_stack, positive=True)
        if self.small_blind > self.big_blind:
            raise RuleError("Small blind cannot exceed big blind.")
        if type(self.individual_stacks) is not bool or type(self.rebuys) is not bool:
            raise RuleError("Settings must be true or false.")


@dataclass
class Player:
    id: str
    name: str
    stack: int
    bet: int = 0
    contribution: int = 0
    folded: bool = False
    all_in: bool = False
    sitting_out: bool = False
    in_hand: bool = False
    acted_at: int | None = None
    reopen_size: int = 0


@dataclass
class Pot:
    amount: int
    eligible: list[str]


@dataclass
class State:
    config: Config = field(default_factory=Config)
    pending_blinds: dict[str, int] | None = None
    pending_seating: list[str] | None = None
    players: list[Player] = field(default_factory=list)
    phase: Phase = Phase.LOBBY
    hand_number: int = 0
    dealer: str | None = None
    small_blind: str | None = None
    big_blind: str | None = None
    actor: str | None = None
    highest_bet: int = 0
    last_raise: int = 10
    pending: list[str] = field(default_factory=list)
    awaiting_deal: bool = False  # Read older saved games that used manual dealing pauses.
    cards_pending: str | None = None
    board_cards: int = 0
    paused: bool = False
    chip_supply: int = 0
    history: list[str] = field(default_factory=list)
    summary: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "State":
        data = dict(data)
        data["config"] = Config(**data["config"])
        data["players"] = [Player(**p) for p in data["players"]]
        data["phase"] = Phase(data["phase"])
        # Older automatic-flow saves already exposed betting on their current board.
        data.setdefault(
            "board_cards",
            {Phase.FLOP: 3, Phase.TURN: 4, Phase.RIVER: 5, Phase.SHOWDOWN: 5}.get(data["phase"], 0),
        )
        return cls(**data)
