"""Deterministic rules, chip accounting, and reproducible legal-action fuzzing."""

import random
from copy import deepcopy

import pytest

from poker.engine import Engine, calculate_pots
from poker.models import Phase, Player, RuleError


def game(stacks=(1000, 1000, 1000), *, start=True) -> Engine:
    engine = Engine()
    for i, stack in enumerate(stacks):
        engine.execute("join", name=f"Player {i}", stack=stack, player_id=f"p{i}")
    if start:
        engine.execute("start_hand")
        engine.execute("confirm_deal")
    return engine


def act(engine: Engine, action: str, amount=None, **extra):
    return engine.execute(
        "act", player_id=engine.state.actor, action=action, amount=amount, **extra
    )


def confirm_cards(engine):
    while engine.state.cards_pending:
        engine.execute("confirm_deal")


def call_round(engine: Engine):
    confirm_cards(engine)
    phase = engine.state.phase
    for _ in range(100):
        if not engine.state.actor or engine.state.phase != phase:
            confirm_cards(engine)
            return
        legal = engine.legal_actions(engine.state.actor)
        act(engine, "check" if legal["check"] else "call", confirmed=True)
    pytest.fail("Betting round did not terminate")


def finish_checked_hand(engine: Engine):
    for _ in range(20):
        call_round(engine)
        if engine.state.phase == Phase.SHOWDOWN:
            winners = {str(i): pot.eligible[:1] for i, pot in enumerate(engine.pots())}
            engine.execute("payout", winners=winners, confirmed=True)
            return
        if engine.state.phase == Phase.COMPLETE:
            return
    pytest.fail("Hand did not terminate")


@pytest.mark.parametrize("count", [2, 3, 6, 10])
def test_complete_check_call_games(count):
    engine = game([1000] * count)
    initial = engine.state.chip_supply
    finish_checked_hand(engine)
    assert engine.state.phase == Phase.COMPLETE
    assert sum(p.stack for p in engine.state.players) == initial
    assert all(p.bet == p.contribution == 0 for p in engine.state.players)
    engine.check_invariants()


def test_heads_up_order_and_badges():
    engine = game([1000, 1000])
    assert engine.state.dealer == engine.state.small_blind == engine.state.actor == "p0"
    assert engine.player_view("p0")["badges"] == ["D", "SB"]
    act(engine, "call")
    assert engine.state.actor == "p1"
    act(engine, "check")
    assert not engine.state.awaiting_deal
    assert engine.state.phase == Phase.FLOP
    assert engine.state.actor is None
    assert engine.state.cards_pending == "flop"
    engine.execute("confirm_deal")
    assert engine.state.actor == "p1"
    assert all(p.bet == 0 for p in engine.state.players)
    assert sum(p.contribution for p in engine.state.players) == 20


@pytest.mark.parametrize("count", [2, 3, 6, 10])
def test_blind_rotation(count):
    engine = game([1000] * count)
    first = engine.state.dealer
    finish_checked_hand(engine)
    engine.execute("start_hand")
    assert engine.state.dealer == "p1"
    assert engine.state.dealer != first
    assert engine.state.big_blind == ("p0" if count == 2 else f"p{3 % count}")


def test_multiway_to_heads_up_does_not_repeat_big_blind():
    engine = game()
    previous_bb = engine.state.big_blind
    finish_checked_hand(engine)
    engine.execute("remove", player_id="p0")
    engine.execute("start_hand")
    assert engine.state.big_blind != previous_bb
    assert engine.state.dealer == engine.state.small_blind


def test_big_blind_keeps_option():
    engine = game()
    act(engine, "call")
    act(engine, "call")
    assert engine.state.actor == engine.state.big_blind
    assert engine.legal_actions("p2")["wager"] == "raise"
    assert engine.legal_actions("p2")["check"]
    act(engine, "raise", 30)
    assert engine.state.actor == "p0"
    assert not engine.state.awaiting_deal


def test_consecutive_raises_and_total_not_additional():
    engine = game()
    act(engine, "raise", 20)
    act(engine, "raise", 60)
    act(engine, "call")
    assert engine.player("p0").bet == 20
    old_stack = engine.player("p0").stack
    act(engine, "raise", 100)
    assert engine.player("p0").stack == old_stack - 80
    assert engine.player("p0").bet == 100


def test_minimum_raise_after_30():
    engine = game()
    act(engine, "raise", 30)
    assert engine.legal_actions(engine.state.actor)["minimum"] == 50


def test_minimum_raise_after_40_to_100():
    engine = game()
    act(engine, "raise", 40)
    act(engine, "raise", 100)
    assert engine.legal_actions(engine.state.actor)["minimum"] == 160


@pytest.mark.parametrize(
    "action,amount",
    [
        ("check", None),
        ("bet", 20),
        ("raise", 19),
        ("raise", 0),
        ("raise", -1),
        ("raise", 3.5),
        ("raise", True),
        ("raise", "30"),
        ("raise", 1001),
        ("wat", None),
    ],
)
def test_invalid_action_is_atomic(action, amount):
    engine = game()
    previous = deepcopy(engine.export())
    with pytest.raises(RuleError):
        act(engine, action, amount)
    assert engine.export() == previous


def test_out_of_turn_is_atomic():
    engine = game()
    previous = deepcopy(engine.export())
    with pytest.raises(RuleError):
        engine.execute("act", player_id="p1", action="call")
    assert engine.export() == previous


def test_folds_automatically_award_and_boundary_blocks_undo():
    engine = game()
    act(engine, "fold")
    act(engine, "fold")
    assert engine.state.phase == Phase.COMPLETE
    assert engine.player("p2").stack == 1005
    assert sum(p.stack for p in engine.state.players) == 3000
    assert not engine.undo
    with pytest.raises(RuleError):
        engine.execute("undo_action", confirmed=True)


def test_short_big_blind_nominal_bet_and_no_dry_betting():
    engine = game([1000, 1000, 3])
    assert engine.state.highest_bet == 10
    assert engine.legal_actions("p0")["call"] == 10
    call_round(engine)
    assert sum(p.contribution for p in engine.state.players) == 23
    assert engine.state.actor == "p1"
    finish_checked_hand(engine)
    engine.check_invariants()


def test_two_short_blinds_and_refund():
    engine = game([3, 4])
    assert not engine.state.awaiting_deal
    assert engine.player("p1").stack == 1
    assert sum(p.contribution for p in engine.state.players) == 6
    assert engine.state.phase == Phase.SHOWDOWN


def test_short_all_in_call_requires_confirmation():
    engine = game([1000, 18, 1000])
    act(engine, "raise", 100)
    assert engine.legal_actions("p1")["call"] == 13
    with pytest.raises(RuleError, match="Confirm"):
        act(engine, "call")
    act(engine, "call", confirmed=True)
    assert engine.player("p1").all_in
    assert engine.player("p1").contribution == 18
    assert engine.legal_actions("p1") == {}


def test_incomplete_all_in_does_not_reopen():
    engine = game([1000, 140, 1000])
    act(engine, "raise", 100)
    act(engine, "all_in", confirmed=True)
    assert engine.state.last_raise == 90
    act(engine, "call")
    assert engine.state.actor == "p0"
    legal = engine.legal_actions("p0")
    assert not legal["can_raise"] and not legal["all_in"]
    assert legal["call"] == 40
    with pytest.raises(RuleError):
        act(engine, "all_in", confirmed=True)
    act(engine, "call")
    assert engine.state.phase == Phase.FLOP


def test_full_raise_reopens_betting():
    engine = game()
    act(engine, "raise", 30)
    act(engine, "raise", 50)
    act(engine, "call")
    assert engine.state.actor == "p0"
    assert engine.legal_actions("p0")["can_raise"]
    act(engine, "raise", 70)


def test_cumulative_short_all_ins_reopen():
    engine = game([140, 190, 1000, 1000])
    assert engine.state.actor == "p3"
    act(engine, "raise", 100)
    act(engine, "all_in", confirmed=True)
    act(engine, "all_in", confirmed=True)
    act(engine, "call")
    assert engine.state.actor == "p3"
    legal = engine.legal_actions("p3")
    assert legal["can_raise"]
    assert legal["minimum"] == 280
    act(engine, "raise", 280)


def test_intermediate_call_resets_individual_reopening_threshold():
    engine = game([140, 190, 1000, 1000, 1000])
    # p3 raises; p4 calls; p0/p1 short all-in; p2 calls; p3 calls.
    act(engine, "raise", 100)
    act(engine, "call")
    act(engine, "all_in", confirmed=True)
    act(engine, "all_in", confirmed=True)
    act(engine, "call")
    act(engine, "call")
    assert engine.state.actor == "p4"
    assert engine.legal_actions("p4")["can_raise"]
    act(engine, "raise", 280)
    assert engine.legal_actions("p2")["can_raise"]


def test_short_opening_all_in_requires_full_increment_on_top():
    engine = game([1000, 1000, 16])
    call_round(engine)
    act(engine, "check")  # p1
    act(engine, "all_in", confirmed=True)  # p2 opens 6
    assert engine.state.highest_bet == 6
    assert engine.legal_actions("p0")["minimum"] == 16
    act(engine, "call")
    assert not engine.legal_actions("p1")["can_raise"]


def test_sole_stack_must_call_but_cannot_raise():
    engine = game([1000, 40])
    act(engine, "raise", 30)
    act(engine, "all_in", confirmed=True)
    legal = engine.legal_actions("p0")
    assert legal["call"] == 10
    assert not legal["can_raise"] and not legal["all_in"]
    with pytest.raises(RuleError):
        act(engine, "raise", 100)
    act(engine, "call")
    assert engine.state.phase == Phase.SHOWDOWN
    assert sum(p.amount for p in engine.pots()) == 80


def test_sole_stack_call_is_capped_at_actual_short_blind():
    engine = game([100, 2, 3])
    assert engine.state.actor == "p0"
    assert engine.legal_actions("p0")["call"] == 3
    assert not engine.legal_actions("p0")["all_in"]
    act(engine, "call")
    assert engine.player("p0").stack == 97
    assert sum(p.contribution for p in engine.state.players) == 8


@pytest.mark.parametrize(
    "contributions,folded,amounts,returns",
    [
        ([100, 200, 300], [], [300, 200], {"p2": 100}),
        ([50, 100, 200, 200], [], [200, 150, 200], {}),
        ([100, 100, 100], [0], [300], {}),
        ([50, 100, 200, 200], [2], [200, 150, 200], {}),
        ([0, 50, 100], [0], [100], {"p2": 50}),
    ],
)
def test_specific_side_pot_accounting(contributions, folded, amounts, returns):
    players = [
        Player(f"p{i}", f"P{i}", 0, contribution=c, in_hand=True, folded=i in folded)
        for i, c in enumerate(contributions)
    ]
    pots, actual_returns = calculate_pots(players)
    assert [p.amount for p in pots] == amounts
    assert actual_returns == returns
    assert all(f"p{i}" not in pot.eligible for i in folded for pot in pots)


def showdown_fixture(contributions, folded=()):
    engine = game([1000] * len(contributions), start=False)
    engine.state.phase = Phase.SHOWDOWN
    engine.state.dealer = "p0"
    for i, amount in enumerate(contributions):
        player = engine.player(f"p{i}")
        player.stack -= amount
        player.contribution = amount
        player.in_hand = True
        player.folded = i in folded
    engine.refund_excess()
    return engine


def test_uncalled_excess_return_during_real_all_in_hand():
    engine = game([100, 200, 300])
    act(engine, "all_in", confirmed=True)
    act(engine, "all_in", confirmed=True)
    act(engine, "call", confirmed=True)
    assert [p.amount for p in engine.pots()] == [300, 200]
    assert engine.player("p2").stack == 100
    assert engine.player("p2").contribution == 200
    engine.check_invariants()


def test_uncalled_raise_updates_displayed_highest_bet():
    engine = game([300, 200, 100])
    act(engine, "all_in", confirmed=True)
    act(engine, "call", confirmed=True)
    act(engine, "call", confirmed=True)
    assert engine.player("p0").stack == 100
    assert engine.state.highest_bet == 200
    assert engine.player("p0").bet == 200


def test_calling_an_intermediate_short_raise_does_not_accumulate_old_rights():
    engine = game([190, 1000, 1000, 1000, 140, 1000])
    assert engine.state.actor == "p3"
    act(engine, "raise", 100)
    act(engine, "all_in", confirmed=True)  # p4 to 140
    act(engine, "call")  # p5 calls the intermediate 140
    act(engine, "all_in", confirmed=True)  # p0 to 190
    act(engine, "call")  # p1
    act(engine, "call")  # p2
    assert engine.legal_actions("p3")["can_raise"]  # 190 - 100 >= 90
    act(engine, "call")
    assert engine.state.actor == "p5"
    assert not engine.legal_actions("p5")["can_raise"]  # 190 - 140 < 90
    assert engine.legal_actions("p5")["call"] == 50


def test_large_winnings_can_be_wagered_and_rebought():
    engine = game([9_999_999_999, 9_999_999_999], start=False)
    engine.state.phase = Phase.SHOWDOWN
    engine.state.dealer = "p0"
    for player in engine.state.players:
        player.in_hand = True
        player.contribution = player.stack
        player.stack = 0
        player.all_in = True
    engine.execute("payout", winners={"0": ["p0"]}, confirmed=True)
    engine.execute("stack", player_id="p0", amount=1, rebuy=True)
    engine.execute("stack", player_id="p1", amount=9_999_999_999, rebuy=True)
    engine.execute("start_hand")
    engine.execute("confirm_deal")
    act(engine, "raise", 10_000_000_000)
    assert engine.player("p0").bet == 10_000_000_000
    engine.check_invariants()


def test_per_pot_preview_distributes_each_pot_exactly():
    engine = showdown_fixture([50, 100, 200, 200])
    breakdown = engine.payout_breakdown({"0": ["p0", "p1"], "1": ["p1"], "2": ["p2", "p3"]})
    assert breakdown == [
        {"amount": 200, "awards": {"p1": 100, "p0": 100}},
        {"amount": 150, "awards": {"p1": 150}},
        {"amount": 200, "awards": {"p2": 100, "p3": 100}},
    ]


def test_split_pot_and_odd_chip_clockwise_left_of_dealer():
    engine = showdown_fixture([101, 101, 101])
    awards = engine.preview_payout({"0": ["p0", "p2"]})
    assert awards == {"p2": 152, "p0": 151}
    assert engine.state.phase == Phase.SHOWDOWN
    engine.execute("payout", winners={"0": ["p0", "p2"]}, confirmed=True)
    assert engine.player("p0").stack == 1050
    assert engine.player("p2").stack == 1051
    engine.check_invariants()


def test_side_pot_eligibility_and_auto_award():
    engine = showdown_fixture([50, 100, 200, 200], folded=[2])
    pots = engine.pots()
    assert pots[0].eligible == ["p0", "p1", "p3"]
    assert pots[1].eligible == ["p1", "p3"]
    assert pots[2].eligible == ["p3"]
    awards = engine.execute("payout", winners={"0": ["p0", "p1"], "1": ["p1"]}, confirmed=True)
    assert awards == {"p1": 250, "p0": 100, "p3": 200}
    engine.check_invariants()


@pytest.mark.parametrize(
    "winners",
    [{}, {"0": ["p0"]}, {"0": ["p1", "p1"]}, {"0": ["missing"]}, {"0": ["p1"], "99": ["p2"]}],
)
def test_invalid_showdown_cannot_mutate(winners):
    engine = showdown_fixture([100, 100, 100], folded=[0])
    before = deepcopy(engine.export())
    with pytest.raises(RuleError):
        engine.execute("payout", winners=winners, confirmed=True)
    assert engine.export() == before


def test_multiple_undo_restores_exact_betting_rights_and_dealing():
    engine = game()
    snapshots = []
    for action, amount in [("raise", 30), ("raise", 50), ("call", None), ("call", None)]:
        snapshots.append(engine.state.to_dict())
        act(engine, action, amount)
    assert engine.state.phase == Phase.FLOP
    for expected in reversed(snapshots):
        engine.execute("undo_action", confirmed=True)
        actual = engine.state.to_dict()
        actual.pop("history")
        expected.pop("history")
        assert actual == expected
        engine.check_invariants()


def test_undo_preserves_midhand_join_and_chip_supply():
    engine = game()
    act(engine, "raise", 30)
    engine.execute("join", name="Late", stack=777, player_id="late")
    engine.execute("undo_action", confirmed=True)
    assert engine.player("late").stack == 777
    assert not engine.player("late").in_hand
    assert engine.state.chip_supply == 3777
    engine.check_invariants()


def test_persistence_round_trip_keeps_undo():
    engine = game()
    act(engine, "raise", 30)
    restored = Engine.restore(deepcopy(engine.export()))
    assert restored.export() == engine.export()
    restored.execute("undo_action", confirmed=True)
    assert restored.state.actor == "p0"
    assert restored.state.last_raise == 10


def test_sitting_out_joining_leaving_and_rebuy():
    engine = game(start=False)
    engine.execute("sit_out", player_id="p1", value=True)
    engine.execute("start_hand")
    assert not engine.player("p1").in_hand
    engine.execute("join", name="Late", stack=500, player_id="late")
    assert not engine.player("late").in_hand
    finish_checked_hand(engine)
    engine.execute("stack", player_id="p1", amount=200, rebuy=True)
    assert engine.player("p1").stack == 1200
    engine.execute("sit_out", player_id="p1", value=False)
    engine.execute("remove", player_id="p2")
    engine.execute("stack", player_id="late", amount=800)
    engine.execute("start_hand")
    assert engine.player("late").in_hand and engine.player("p1").in_hand
    engine.check_invariants()


def test_rebuy_disabled_and_midhand_admin_changes_rejected():
    engine = game(start=False)
    engine.execute("configure", config={"rebuys": False})
    with pytest.raises(RuleError):
        engine.execute("stack", player_id="p0", amount=100, rebuy=True)
    engine.execute("start_hand")
    for command, args in [
        ("remove", {"player_id": "p0"}),
        ("stack", {"player_id": "p0", "amount": 20}),
        ("sit_out", {"player_id": "p0", "value": True}),
    ]:
        with pytest.raises(RuleError):
            engine.execute(command, **args)


def test_seating_and_initial_dealer():
    engine = game(start=False)
    engine.execute("seat", order=["p2", "p0", "p1"])
    engine.execute("select_dealer", player_id="p1")
    engine.execute("start_hand")
    assert engine.state.small_blind == "p2"
    assert engine.state.big_blind == "p0"
    assert engine.state.actor is None
    engine.execute("confirm_deal")
    assert engine.state.actor == "p1"


def test_scheduled_seating_keeps_live_turns_and_selects_next_dealer():
    engine = game()
    before = deepcopy(engine.state.to_dict())
    order = ["p0", "p2", "p1"]
    engine.execute("seat", order=order)
    assert engine.state.pending_seating == order
    assert engine.state.to_dict() | {"history": [], "pending_seating": None} == before | {
        "history": [],
        "pending_seating": None,
    }
    act(engine, "call")
    assert engine.state.actor == "p1"
    act(engine, "call")
    assert engine.state.actor == "p2"
    act(engine, "check")
    confirm_cards(engine)
    assert engine.state.actor == "p1"
    finish_checked_hand(engine)
    assert [p.id for p in engine.state.players] == ["p0", "p1", "p2"]
    assert engine.dealer_id() == "p2"
    assert engine.player_view("p2")["dealer_task"]["kind"] == "start"
    assert engine.player_view("p1")["dealer_task"] is None
    engine.execute("start_hand")
    assert [p.id for p in engine.state.players] == order
    assert engine.state.pending_seating is None
    assert (engine.state.dealer, engine.state.small_blind, engine.state.big_blind) == (
        "p2",
        "p1",
        "p0",
    )
    confirm_cards(engine)
    assert engine.state.actor == "p2"


def test_scheduled_seating_preserves_current_odd_chip_payout():
    engine = showdown_fixture([101, 101, 101])
    engine.execute("seat", order=["p0", "p2", "p1"])
    assert engine.preview_payout({"0": ["p1", "p2"]}) == {"p1": 152, "p2": 151}


def test_scheduled_seating_survives_undo_join_restart_and_cancellation():
    engine = game()
    act(engine, "call")
    engine.execute("seat", order=["p0", "p2", "p1"])
    engine.execute("join", name="Late player", player_id="late")
    engine = Engine.restore(deepcopy(engine.export()))
    engine.execute("undo_action", confirmed=True)
    assert engine.state.pending_seating == ["p0", "p2", "p1", "late"]
    assert [p.id for p in engine.state.players] == ["p0", "p1", "p2", "late"]
    act(engine, "call")
    engine.execute("seat", order=["p0", "p1", "p2", "late"])
    engine.execute("undo_action", confirmed=True)
    assert engine.state.pending_seating is None
    engine.check_invariants()


@pytest.mark.parametrize("complete", [False, True])
def test_seating_between_hands_applies_immediately(complete):
    engine = game(start=complete)
    if complete:
        engine.execute("seat", order=["p0", "p2", "p1"])
        finish_checked_hand(engine)
        engine.execute("remove", player_id="p2")
        assert engine.state.pending_seating == ["p0", "p1"]
    order = [p.id for p in reversed(engine.state.players)]
    engine.execute("seat", order=order)
    assert [p.id for p in engine.state.players] == order
    assert engine.state.pending_seating is None


@pytest.mark.parametrize(
    "order",
    [None, "p0,p1,p2", ["p0", "p1"], ["p0", "p1", "p1"], ["p0", "p1", "missing"], ["p0", "p1", {}]],
)
def test_invalid_seating_never_mutates_hand(order):
    engine = game()
    engine.execute("seat", order=["p0", "p2", "p1"])
    before = deepcopy(engine.export())
    with pytest.raises(RuleError):
        engine.execute("seat", order=order)
    assert engine.export() == before


def test_seating_allowed_while_paused_and_dealing_but_rejected_after_end():
    engine = game(start=False)
    engine.execute("start_hand")
    engine.execute("pause", value=True)
    engine.execute("seat", order=["p0", "p2", "p1"])
    assert engine.state.actor is None
    assert engine.state.cards_pending == "hole"
    assert engine.state.paused
    engine.execute("end", confirmed=True)
    before = deepcopy(engine.export())
    with pytest.raises(RuleError):
        engine.execute("seat", order=["p0", "p1", "p2"])
    assert engine.export() == before


def test_pausing_blocks_actions_across_dealer_confirmed_streets():
    engine = game()
    engine.execute("pause", value=True)
    with pytest.raises(RuleError):
        act(engine, "call")
    engine.execute("pause", value=False)
    call_round(engine)
    engine.execute("pause", value=True)
    with pytest.raises(RuleError):
        act(engine, "check")


def test_cannot_manually_skip_a_betting_round():
    engine = game()
    call_round(engine)
    with pytest.raises(RuleError):
        engine.execute("advance", direct_showdown=True)


def test_blind_change_during_hand_keeps_all_streets_on_original_blinds():
    engine = game()
    engine.execute("set_blinds", small_blind=25, big_blind=50)
    assert engine.state.config.big_blind == 10
    assert engine.legal_actions("p0")["minimum"] == 20
    act(engine, "raise", 30)
    assert engine.legal_actions("p1")["minimum"] == 50
    call_round(engine)
    assert engine.state.phase == Phase.FLOP
    assert engine.legal_actions(engine.state.actor)["minimum"] == 10
    finish_checked_hand(engine)
    assert engine.state.pending_blinds == {"small_blind": 25, "big_blind": 50}
    engine.execute("start_hand")
    assert engine.state.pending_blinds is None
    assert engine.state.config.small_blind == 25
    assert (
        engine.state.config.big_blind == engine.state.highest_bet == engine.state.last_raise == 50
    )
    assert engine.player(engine.state.small_blind).bet == 25
    assert engine.player(engine.state.big_blind).bet == 50


@pytest.mark.parametrize("complete", [False, True])
def test_blind_changes_between_hands_apply_immediately(complete):
    engine = game(start=complete)
    if complete:
        finish_checked_hand(engine)
    supply = engine.state.chip_supply
    engine.execute("set_blinds", small_blind=10, big_blind=20)
    assert engine.state.config.big_blind == 20
    assert engine.state.pending_blinds is None
    assert engine.state.chip_supply == supply


def test_undo_preserves_scheduled_blinds_and_cancellation():
    engine = game()
    act(engine, "raise", 30)
    engine.execute("set_blinds", small_blind=10, big_blind=20)
    engine.execute("undo_action", confirmed=True)
    assert engine.state.pending_blinds == {"small_blind": 10, "big_blind": 20}
    assert engine.state.config.big_blind == 10
    act(engine, "raise", 30)
    engine.execute("set_blinds", small_blind=5, big_blind=10)
    engine.execute("undo_action", confirmed=True)
    assert engine.state.pending_blinds is None


@pytest.mark.parametrize("small,big", [(0, 10), (5, 0), (20, 10), (True, 10), (5, 1.5)])
def test_invalid_blind_update_never_mutates_hand(small, big):
    engine = game()
    before = deepcopy(engine.export())
    with pytest.raises(RuleError):
        engine.execute("set_blinds", small_blind=small, big_blind=big)
    assert engine.export() == before


def test_scheduled_blinds_persist_and_cannot_change_after_ending():
    engine = game()
    engine.execute("set_blinds", small_blind=10, big_blind=20)
    restored = Engine.restore(deepcopy(engine.export()))
    assert restored.state.pending_blinds == {"small_blind": 10, "big_blind": 20}
    restored.execute("end", confirmed=True)
    with pytest.raises(RuleError):
        restored.execute("set_blinds", small_blind=20, big_blind=40)


def test_undo_legacy_dealing_snapshot_requires_card_confirmation():
    engine = game([1000, 1000])
    call_round(engine)
    legacy = deepcopy(engine.state.to_dict())
    legacy.update(phase="preflop", awaiting_deal=True, actor=None, pending=[], highest_bet=10)
    for player in legacy["players"]:
        player["bet"] = 10
    legacy.pop("pending_blinds")
    engine.undo.append(legacy)
    engine.execute("undo_action", confirmed=True)
    assert engine.state.phase == Phase.FLOP
    assert engine.state.cards_pending == "flop"
    assert engine.state.actor is None
    engine.execute("confirm_deal")
    assert engine.state.actor == "p1"
    assert not engine.state.awaiting_deal
    assert sum(p.contribution for p in engine.state.players) == 20


@pytest.mark.parametrize("paused", [False, True])
def test_end_returns_all_unsettled_wagers_and_conserves_chips(paused):
    engine = game()
    act(engine, "raise", 100)
    engine.execute("pause", value=paused)
    with pytest.raises(RuleError):
        engine.execute("end")
    engine.execute("end", confirmed=True)
    assert engine.state.phase == Phase.ENDED
    assert not engine.state.paused
    assert [p.stack for p in engine.state.players] == [1000, 1000, 1000]
    engine.check_invariants()


@pytest.mark.parametrize(
    "name,stack",
    [
        ("", 10),
        ("x" * 25, 10),
        ("A\nB", 10),
        ("Valid", 0),
        ("Valid", -1),
        ("Valid", 3.5),
        ("Valid", True),
    ],
)
def test_invalid_joins(name, stack):
    with pytest.raises(RuleError):
        Engine().execute("join", name=name, stack=stack)


def test_unique_names_maximum_seats_and_default_buyin():
    engine = game([100] * 10, start=False)
    with pytest.raises(RuleError):
        engine.execute("join", name="Eleven")
    small = game(start=False)
    with pytest.raises(RuleError):
        small.execute("join", name="PLAYER 0")
    small.execute("configure", config={"individual_stacks": False, "starting_stack": 700})
    pid = small.execute("join", name="New", stack=1)
    assert small.player(pid).stack == 700


@pytest.mark.parametrize(
    "config",
    [
        {"small_blind": 0},
        {"big_blind": True},
        {"small_blind": 20, "big_blind": 10},
        {"starting_stack": 0},
        {"rebuys": "yes"},
        {"unknown": 10},
    ],
)
def test_invalid_config(config):
    with pytest.raises(RuleError):
        Engine().execute("configure", config=config)


@pytest.mark.parametrize("seed", range(80))
def test_random_legal_complete_hands(seed):
    rng = random.Random(seed)
    engine = game([rng.randint(5, 600) for _ in range(rng.randint(2, 10))])
    try:
        for hand in range(5):
            for step in range(500):
                engine.check_invariants()
                state = engine.state
                if state.phase == Phase.COMPLETE:
                    break
                if state.cards_pending:
                    engine.execute("confirm_deal")
                elif state.phase == Phase.SHOWDOWN:
                    winners = {
                        str(i): rng.sample(pot.eligible, rng.randint(1, len(pot.eligible)))
                        for i, pot in enumerate(engine.pots())
                    }
                    engine.execute("payout", winners=winners, confirmed=True)
                else:
                    assert not state.awaiting_deal
                    legal = engine.legal_actions(state.actor)
                    choices = ["fold", "check" if legal["check"] else "call"]
                    if legal["wager"]:
                        choices.append(legal["wager"])
                    if legal["all_in"]:
                        choices.append("all_in")
                    action = rng.choice(choices)
                    amount = (
                        rng.randint(legal["minimum"], legal["maximum"])
                        if action in ("bet", "raise")
                        else None
                    )
                    act(engine, action, amount, confirmed=True)
            else:
                pytest.fail(f"seed {seed}, hand {hand}: exceeded transition budget")
            engine.check_invariants()
            assert engine.state.phase == Phase.COMPLETE
            if hand < 4:
                # Rebuy bust players so each seed covers several rotations.
                for player in engine.state.players:
                    if player.stack == 0:
                        engine.execute("stack", player_id=player.id, amount=300, rebuy=True)
                engine.execute("start_hand")
    except Exception as exc:
        raise AssertionError(f"Reproduce with seed={seed}; state={engine.state.to_dict()}") from exc


def test_cards_gate_betting_on_every_street_and_survives_restore():
    engine = game(start=False)
    engine.execute("start_hand")
    for stage, phase in [
        ("hole", Phase.PREFLOP),
        ("flop", Phase.FLOP),
        ("turn", Phase.TURN),
        ("river", Phase.RIVER),
    ]:
        assert engine.state.phase == phase
        assert engine.state.cards_pending == stage
        assert engine.state.actor is None
        before = engine.export()
        for player in engine.state.players:
            assert engine.legal_actions(player.id) == {}
            with pytest.raises(RuleError):
                engine.execute("act", player_id=player.id, action="check")
        assert engine.export() == before
        engine = Engine.restore(deepcopy(before))
        engine.execute("confirm_deal")
        assert engine.state.actor is not None
        while engine.state.phase == phase:
            legal = engine.legal_actions(engine.state.actor)
            act(engine, "check" if legal["check"] else "call")
    assert engine.state.phase == Phase.SHOWDOWN
    assert engine.state.cards_pending is None
    assert engine.state.board_cards == 5


def test_all_in_runout_deals_each_remaining_street_before_payout():
    engine = game([100, 100])
    act(engine, "all_in", confirmed=True)
    act(engine, "call", confirmed=True)
    assert engine.state.phase == Phase.SHOWDOWN
    for stage in ["flop", "turn", "river"]:
        assert engine.state.cards_pending == stage
        assert engine.player_view("p0")["dealer_task"]["kind"] == "deal"
        assert engine.player_view("p1")["dealer_task"] is None
        with pytest.raises(RuleError):
            engine.execute("payout", winners={"0": ["p0"]}, confirmed=True)
        engine.execute("confirm_deal")
    assert engine.player_view("p0")["dealer_task"]["kind"] == "showdown"
    engine.execute("payout", winners={"0": ["p0"]}, confirmed=True)
    assert engine.state.phase == Phase.COMPLETE
    # With a busted opponent there is no next dealer until a rebuy.
    assert engine.dealer_id() is None
    engine.execute("stack", player_id="p1", amount=100, rebuy=True)
    assert engine.dealer_id() == "p1"
    assert engine.player_view("p1")["dealer_task"]["kind"] == "start"


def test_folded_dealer_keeps_dealing_and_winner_controls():
    engine = game()
    act(engine, "fold")
    assert engine.player("p0").folded
    act(engine, "call")
    act(engine, "check")
    assert engine.player_view("p0")["dealer_task"]["stage"] == "flop"
    finish_checked_hand(engine)
    assert engine.dealer_id() == "p1"
    assert engine.player_view("p0")["dealer_task"] is None


def test_undo_restores_card_gate_without_double_advancing():
    engine = game([1000, 1000])
    act(engine, "call")
    act(engine, "check")
    snapshot = deepcopy(engine.state.to_dict())
    engine.execute("confirm_deal")
    assert engine.state.actor == "p1"
    engine.execute("undo_action", confirmed=True)
    restored = engine.state.to_dict()
    assert restored["history"][:-1] == snapshot["history"]
    restored["history"] = snapshot["history"]
    assert restored == snapshot
    assert engine.legal_actions("p1") == {}
    engine.execute("pause", value=True)
    with pytest.raises(RuleError):
        engine.execute("confirm_deal")
    engine.execute("pause", value=False)
    assert engine.state.cards_pending == "flop"
    engine.execute("confirm_deal")
    engine.execute("undo_action", confirmed=True)
    engine.execute("undo_action", confirmed=True)
    assert engine.state.phase == Phase.PREFLOP
    assert engine.state.actor == "p1"
    assert engine.state.cards_pending is None


@pytest.mark.parametrize("count", [2, 3, 6, 10])
def test_next_dealer_prompt_matches_actual_rotation_with_sitting_out(count):
    engine = game([1000] * count)
    finish_checked_hand(engine)
    if count > 2:
        engine.execute("sit_out", player_id="p1", value=True)
    expected = engine.dealer_id()
    assert expected is not None
    assert engine.player_view(expected)["dealer_task"]["kind"] == "start"
    engine.execute("start_hand")
    assert engine.state.dealer == expected
    assert engine.player_view(expected)["dealer_task"]["stage"] == "hole"
