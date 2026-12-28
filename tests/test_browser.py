"""Real server, real browsers, separate host/player browser contexts.

Run with: pytest -m browser. Browser binaries are installed separately.
Screenshots are written to artifacts/ (never committed).
"""

import json
import socket
import threading
import time
from copy import deepcopy
from pathlib import Path

import pytest
import uvicorn
from playwright.sync_api import Error, expect, sync_playwright

from poker.server import create_app

pytestmark = pytest.mark.browser
ARTIFACTS = Path(__file__).resolve().parent.parent / "artifacts"
VIEWPORTS = [(320, 568), (375, 667), (390, 844), (430, 932), (844, 390), (1440, 900)]


@pytest.fixture(scope="module", params=["chromium", "webkit"])
def browser_instance(request):
    with sync_playwright() as playwright:
        try:
            browser = getattr(playwright, request.param).launch()
        except Error as exc:
            if "Executable doesn't exist" in str(exc):
                pytest.skip("Run python -m playwright install chromium webkit first")
            raise
        yield request.param, browser
        browser.close()


@pytest.fixture
def live_table(tmp_path):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    app = create_app(tmp_path / "browser.sqlite3", url + "/")
    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error", proxy_headers=False)
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while not server.started:
        if time.monotonic() > deadline:
            raise RuntimeError("Test server did not start")
        time.sleep(0.02)
    yield url
    server.should_exit = True
    thread.join(timeout=10)


class Players:
    def __init__(self, browser, url):
        self.browser, self.url = browser, url
        self.contexts = []
        self.pages = []
        self.errors = []
        self.host = self.new_page({"width": 1440, "height": 900})
        self.host.goto(url + "/host")
        expect(self.host.locator("#host-connection")).to_have_text("CONNECTED")

    def new_page(self, viewport):
        context = self.browser.new_context(viewport=viewport)
        self.contexts.append(context)
        page = context.new_page()
        page.on("pageerror", lambda error: self.errors.append(str(error)))
        return page

    def create(self, stack=1000):
        self.host.locator("#settings-toggle").click()
        self.host.locator("#default-stack").fill(str(stack))
        self.host.locator("#save-settings").click()
        expect(self.host.locator("#players-panel")).to_be_visible()

    def join(self, name, stack=1000, viewport=None):
        page = self.new_page(viewport or {"width": 390, "height": 844})
        self.pages.append(page)
        page.goto(self.url + "/")
        expect(page.locator("#join-button")).to_be_enabled()
        page.locator("#nickname").fill(name)
        page.locator("#starting-stack").fill(str(stack))
        page.locator("#join-button").click()
        expect(page.locator("#scoreboard")).to_be_visible()
        expect(page.locator("#connection-warning")).to_be_hidden()
        return page

    def start(self):
        self.start_hand()
        self.confirm_deal()
        expect(self.pages[0].locator("#player-status")).to_have_text("YOUR TURN")

    def start_hand(self) -> None:
        expect(self.host.locator("#hand-flow, #start-hand, #confirm-deal")).to_have_count(0)
        dealer = next(
            page
            for page in self.pages
            if (
                page.request.get(self.url + "/api/state").json()["player"].get("dealer_task") or {}
            ).get("kind")
            == "start"
        )
        expect(dealer.locator("#dealer-title")).to_have_text("Ready to deal?")
        dealer.locator("#dealer-confirm").click()
        expect(self.host.locator("#round-name")).to_have_text("PRE-FLOP")

    def dealer_page(self):
        state = self.state()["state"]
        name = next(p["name"] for p in state["players"] if p["id"] == state["dealer"])
        return next(
            page for page in self.pages if page.locator("#player-name").text_content() == name
        )

    def confirm_deal(self):
        expect(self.host.locator("#hand-flow, #start-hand, #confirm-deal")).to_have_count(0)
        current = self.state()["state"]
        stage = current["cards_pending"]
        assert stage
        dealer = self.dealer_page()
        expect(dealer.locator("#dealer-dialog")).to_be_visible()
        detail = (
            "Deal face down, one at a time, starting left of you."
            if stage == "hole"
            else f"Burn 1 card, then deal the {stage} face up."
        )
        expect(dealer.locator("#dealer-detail")).to_have_text(detail)
        expect(dealer.locator("#dealer-confirm")).to_be_enabled()
        dealer.locator("#dealer-confirm").click()
        dealer.wait_for_function(
            "previous => !document.querySelector('#dealer-dialog').open || document.querySelector('#dealer-detail').textContent !== previous",
            arg=detail,
        )

    def state(self):
        return self.host.request.get(self.url + "/api/state?host=true").json()

    def screenshot(self, page, name, full_page=True):
        ARTIFACTS.mkdir(exist_ok=True)
        page.screenshot(path=str(ARTIFACTS / name), full_page=full_page)

    def close(self):
        for context in reversed(self.contexts):
            context.close()
        assert not self.errors, self.errors


@pytest.fixture
def table(browser_instance, live_table):
    name, browser = browser_instance
    players = Players(browser, live_table)
    yield name, players
    players.close()


def assert_fits(page):
    dimensions = page.evaluate("""() => ({
        width: innerWidth,height:innerHeight,
        scrollWidth: document.documentElement.scrollWidth,
        scrollHeight:document.documentElement.scrollHeight,
        footerTop:document.querySelector('.player-footer').getBoundingClientRect().top,
        statusBottom:document.querySelector('#player-status').getBoundingClientRect().bottom,
        summary:{width:document.querySelector('#committed-summary').clientWidth,
            scroll:document.querySelector('#committed-summary').scrollWidth,
            size:parseFloat(getComputedStyle(document.querySelector('#committed-summary')).fontSize),
            rect:document.querySelector('#committed-summary').getBoundingClientRect().toJSON()},
        numbers:[...document.querySelectorAll('.stack-amount,.bet-amount')].map(e=>({
            id:e.id,width:e.clientWidth,scroll:e.scrollWidth,size:parseFloat(getComputedStyle(e).fontSize),
            rect:e.getBoundingClientRect().toJSON()
        })),
        buttons:[...document.querySelectorAll('#player-actions button')].map(e=>({
            rect:e.getBoundingClientRect().toJSON(),disabled:e.disabled
        }))
    })""")
    assert dimensions["scrollHeight"] <= dimensions["height"] + 1, dimensions
    assert dimensions["scrollWidth"] <= dimensions["width"], dimensions
    for number in dimensions["numbers"]:
        assert number["scroll"] <= number["width"] + 1, dimensions
        assert number["size"] >= 32, dimensions
        assert number["rect"]["y"] >= 0, dimensions
        assert number["rect"]["bottom"] <= dimensions["height"], dimensions
        assert number["rect"]["bottom"] <= dimensions["footerTop"], dimensions
    summary = dimensions["summary"]
    assert summary["scroll"] <= summary["width"] + 1, dimensions
    assert summary["rect"]["bottom"] <= dimensions["height"], dimensions
    assert dimensions["width"] - 50 <= summary["rect"]["right"] <= dimensions["width"], dimensions
    assert summary["size"] == 14, dimensions
    assert summary["rect"]["bottom"] + 8 <= dimensions["footerTop"], dimensions
    assert dimensions["statusBottom"] + 8 <= dimensions["footerTop"], dimensions
    assert all(
        number["rect"]["bottom"] <= summary["rect"]["y"] for number in dimensions["numbers"]
    ), dimensions
    if dimensions["buttons"]:
        assert summary["rect"]["bottom"] + 6 <= min(
            button["rect"]["y"] for button in dimensions["buttons"]
        ), dimensions
    for button in dimensions["buttons"]:
        assert button["rect"]["height"] >= 44
        assert button["rect"]["bottom"] <= dimensions["height"]
        assert button["rect"]["x"] >= 0
        assert button["rect"]["right"] <= dimensions["width"]


@pytest.mark.parametrize("viewport", VIEWPORTS, ids=lambda size: f"{size[0]}x{size[1]}")
def test_responsive_scoreboard_and_overlay(table, viewport):
    browser_name, players = table
    players.create()
    size = {"width": viewport[0], "height": viewport[1]}
    alice = players.join("Alexandra", 9_999_999_999, size)
    bob = players.join("Morgan", 9_999_999_999, size)
    expect(alice.locator("#committed-amount")).to_have_text("0")
    players.screenshot(alice, f"{browser_name}-{viewport[0]}x{viewport[1]}-waiting.png")
    players.start()
    expect(alice.locator("#stack-amount")).to_have_text("9,999,999,994")
    expect(alice.locator("#committed-amount")).to_have_text("5")
    expect(alice.locator(".score-numbers > section")).to_have_count(2)
    expect(alice.locator(".bet-number h2")).to_have_text("BET")
    expect(alice.locator("#bet-amount")).to_have_text("5")
    expect(alice.locator("#committed-summary")).to_have_text("Committed: 5")
    expect(bob.locator("#committed-amount")).to_have_text("10")
    expect(alice.locator("#player-actions button")).to_have_text(
        ["FOLD", "CALL 5", "RAISE", "ALL-IN"]
    )
    fold, call, raise_button, all_in = [
        alice.locator(f'#player-actions [data-action="{action}"]').bounding_box()
        for action in ["fold", "call", "raise", "all_in"]
    ]
    assert fold["x"] < call["x"] and raise_button["x"] < all_in["x"]
    assert abs(fold["y"] - call["y"]) < 1 and abs(raise_button["y"] - all_in["y"]) < 1
    assert fold["y"] < raise_button["y"]
    expect(bob.locator("#player-actions button")).to_have_count(0)
    assert_fits(alice)
    assert_fits(bob)
    players.screenshot(alice, f"{browser_name}-{viewport[0]}x{viewport[1]}-turn.png")
    alice.get_by_role("button", name="RAISE", exact=True).click()
    expect(alice.locator("#wager-dialog")).to_be_visible()
    expect(alice.locator("#wager-amount")).to_have_value("20")
    alice.locator('#keypad [data-key="3"]').click()
    expect(alice.locator("#wager-amount")).to_have_value("3")
    expect(alice.locator("#wager-confirm")).to_be_disabled()
    alice.locator('#keypad [data-key="0"]').click()
    expect(alice.locator("#wager-confirm")).to_have_text("RAISE TO 30")
    expect(alice.locator("#wager-add")).to_have_text("25")
    expect(alice.locator("#wager-after")).to_have_text("9,999,999,969")
    for selector in ["#wager-confirm", '#keypad [data-key="0"]', ".cancel-wager"]:
        rect = alice.locator(selector).bounding_box()
        assert rect and rect["y"] >= 0 and rect["y"] + rect["height"] <= viewport[1], rect
    players.screenshot(alice, f"{browser_name}-{viewport[0]}x{viewport[1]}-overlay.png")
    alice.locator("#wager-confirm").click()
    expect(alice.locator("#bet-amount")).to_have_text("30")
    expect(alice.locator("#committed-amount")).to_have_text("30")
    expect(bob.locator("#player-status")).to_have_text("YOUR TURN")
    expect(bob.get_by_role("button", name="CALL 20", exact=True)).to_be_visible()
    assert_fits(alice)
    bob.get_by_role("button", name="ALL-IN", exact=True).click()
    bob.locator("#confirm-yes").click()
    expect(bob.locator("#committed-amount")).to_have_text("9,999,999,999")
    expect(bob.locator("#bet-amount")).to_have_text("9,999,999,999")
    expect(bob.locator("#committed-summary")).to_have_text("Committed: 9,999,999,999")
    expect(players.host.locator(".table-bet")).to_have_text(["30", "9,999,999,999"])
    expect(players.host.locator(".committed-value")).to_have_text(["30", "9,999,999,999"])
    assert_fits(bob)
    assert_fits(alice)
    players.screenshot(bob, f"{browser_name}-{viewport[0]}x{viewport[1]}-committed.png")
    if viewport == (1440, 900):
        assert players.host.locator(".player-table-wrap").evaluate(
            "el => el.scrollWidth <= el.clientWidth"
        )
        players.screenshot(players.host, f"{browser_name}-host-large-amounts.png")


def test_complete_hand_join_to_split_payout(table):
    browser_name, players = table
    players.create()
    alice = players.join("Alice")
    bob = players.join("Bob")
    players.screenshot(players.host, f"{browser_name}-host-lobby.png")
    players.start()
    alice.get_by_role("button", name="CALL 5", exact=True).click()
    expect(bob.locator("#player-status")).to_have_text("YOUR TURN")
    bob.get_by_role("button", name="CHECK", exact=True).click()
    expect(players.host.locator("#round-name")).to_have_text("FLOP")
    expect(alice.locator("#dealer-detail")).to_have_text("Burn 1 card, then deal the flop face up.")
    expect(players.host.locator("#advance-round")).to_have_count(0)
    players.screenshot(players.host, f"{browser_name}-host-dealing.png")
    for phase in ["FLOP", "TURN", "RIVER"]:
        expect(players.host.locator("#round-name")).to_have_text(phase)
        players.confirm_deal()
        expect(bob.locator("#player-status")).to_have_text("YOUR TURN")
        expect(bob.locator("#bet-amount")).to_have_text("0")
        expect(bob.locator("#committed-amount")).to_have_text("10" if phase == "FLOP" else "30")
        expect(players.host.locator(".table-bet")).to_have_text(["0", "0"])
        expect(players.host.locator(".committed-value")).to_have_text(
            ["10", "10"] if phase == "FLOP" else ["30", "30"]
        )
        if phase == "FLOP":
            bob.get_by_role("button", name="BET", exact=True).click()
            bob.locator('#keypad [data-key="2"]').click()
            bob.locator('#keypad [data-key="0"]').click()
            bob.locator("#wager-confirm").click()
            expect(bob.locator("#bet-amount")).to_have_text("20")
            expect(bob.locator("#committed-amount")).to_have_text("30")
            expect(bob.locator("#committed-summary")).to_have_text("Committed: 30")
            expect(players.host.locator(".committed-value")).to_have_text(["10", "30"])
            expect(players.host.locator(".table-bet")).to_have_text(["0", "20"])
            alice.get_by_role("button", name="CALL 20", exact=True).click()
        else:
            bob.get_by_role("button", name="CHECK", exact=True).click()
            expect(alice.locator("#player-status")).to_have_text("YOUR TURN")
            alice.get_by_role("button", name="CHECK", exact=True).click()
    expect(alice.locator("#dealer-title")).to_have_text("Who won?")
    alice.locator("#dealer-content input").nth(0).check()
    alice.locator("#dealer-content input").nth(1).check()
    alice.locator("#dealer-confirm").click()
    expect(alice.locator("#dealer-title")).to_have_text("Confirm payouts")
    expect(alice.locator("#dealer-content")).to_contain_text("+30")
    alice.locator("#dealer-back").click()
    expect(alice.locator("#dealer-content input:checked")).to_have_count(2)
    alice.locator("#dealer-confirm").click()
    expect(alice.locator("#dealer-title")).to_have_text("Confirm payouts")
    expect(alice.locator("#dealer-confirm")).to_be_enabled()
    players.screenshot(alice, f"{browser_name}-dealer-payout.png", full_page=False)
    alice.locator("#dealer-confirm").click()
    expect(players.host.locator("#round-name")).to_have_text("HAND COMPLETE")
    expect(alice.locator("#stack-amount")).to_have_text("1,000")
    expect(bob.locator("#stack-amount")).to_have_text("1,000")
    expect(alice.locator("#committed-amount")).to_have_text("0")
    expect(bob.locator("#committed-amount")).to_have_text("0")
    expect(players.host.locator(".committed-value")).to_have_text(["0", "0"])
    expect(players.host.locator(".table-bet")).to_have_text(["0", "0"])
    expect(alice.locator("#player-status")).to_have_text("HAND COMPLETE")
    assert sum(p["stack"] for p in players.state()["state"]["players"]) == 2000
    expect(players.host.locator("#hand-flow, #start-hand, #confirm-deal")).to_have_count(0)
    for width, height in [(1440, 900), (320, 568), (844, 390)]:
        players.host.set_viewport_size({"width": width, "height": height})
        metrics = players.host.locator("#game-metrics").bounding_box()
        seats = players.host.locator("#players-panel").bounding_box()
        assert 0 <= seats["y"] - metrics["y"] - metrics["height"] <= 16
        players.screenshot(players.host, f"{browser_name}-{width}x{height}-host-complete.png")
    expect(bob.locator("#dealer-title")).to_have_text("Ready to deal?")
    bob.locator("#dealer-confirm").click()
    players.confirm_deal()
    expect(bob.locator("#player-status")).to_have_text("YOUR TURN")
    expect(bob.locator("#badges")).to_have_text("DSB")


def test_missing_or_invalid_score_amounts_display_zero(table):
    _, players = table
    players.create()
    alice = players.join("Alice")
    original = alice.request.get(players.url + "/api/state").json()
    payload = deepcopy(original)
    # Keep HTTP state deterministic while simulating older/incomplete server responses.
    alice.add_init_script("window.WebSocket = class { close() {} };")
    alice.route("**/api/state", lambda route: route.fulfill(json=payload))
    for value in ["missing", None, "NaN", "50", -1, 1.5, False, {}, 0, 50]:
        payload = deepcopy(original)
        payload["player"]["bet"] = 20
        if value == "missing":
            payload["player"].pop("contribution", None)
        else:
            payload["player"]["contribution"] = value
        alice.reload()
        expected = 50 if type(value) is int and value == 50 else 0
        expect(alice.locator("#bet-amount")).to_have_text("20")
        expect(alice.locator("#committed-summary")).to_have_text(f"Committed: {expected}")
        expect(alice.locator("#scoreboard")).not_to_contain_text("NaN")
    payload["player"].pop("stack")
    payload["player"]["bet"] = None
    alice.reload()
    expect(alice.locator("#stack-amount")).to_have_text("0")
    expect(alice.locator("#bet-amount")).to_have_text("0")
    expect(alice.locator("#committed-summary")).to_have_text("Committed: 50")
    assert players.state()["revision"] == original["revision"]


def test_three_player_all_ins_side_pots_and_confirmation(table):
    browser_name, players = table
    players.create()
    alice = players.join("Alice", 100)
    bob = players.join("Bob", 200)
    carol = players.join("Carol", 300)
    players.start()
    alice.get_by_role("button", name="ALL-IN", exact=True).click()
    expect(alice.locator("#confirm-dialog")).to_be_visible()
    assert players.state()["state"]["players"][0]["stack"] == 100
    alice.locator("#confirm-cancel").click()
    expect(alice.locator("#player-status")).to_have_text("YOUR TURN")
    alice.get_by_role("button", name="ALL-IN", exact=True).click()
    alice.locator("#confirm-yes").click()
    expect(alice.locator("#player-status")).to_have_text("ALL-IN")
    expect(bob.locator("#player-status")).to_have_text("YOUR TURN")
    bob.get_by_role("button", name="ALL-IN", exact=True).click()
    bob.locator("#confirm-yes").click()
    expect(carol.locator("#player-status")).to_have_text("YOUR TURN")
    carol.get_by_role("button", name="CALL 190", exact=True).click()
    expect(players.host.locator("#round-name")).to_have_text("SHOWDOWN")
    assert players.state()["state"]["total_pot"] == 500
    expect(carol.locator("#stack-amount")).to_have_text("100")
    for stage in ["flop", "turn", "river"]:
        assert players.state()["state"]["cards_pending"] == stage
        expect(players.host.locator("#showdown-panel")).to_be_hidden()
        players.screenshot(alice, f"{browser_name}-dealer-all-in-{stage}.png", full_page=False)
        players.confirm_deal()
    players.screenshot(alice, f"{browser_name}-all-in.png")
    expect(alice.locator("#dealer-content fieldset")).to_have_count(2)
    alice.locator("#dealer-content fieldset").nth(0).locator("input").nth(0).check()
    alice.locator("#dealer-content fieldset").nth(1).locator("input").nth(1).check()
    alice.locator("#dealer-confirm").click()
    expect(alice.locator("#dealer-title")).to_have_text("Confirm payouts")
    expect(alice.locator("#dealer-content")).to_contain_text("TOTAL RECEIVED")
    expect(alice.locator("#dealer-confirm")).to_be_enabled()
    players.screenshot(alice, f"{browser_name}-dealer-side-pot-payout.png", full_page=False)
    alice.locator("#dealer-confirm").click()
    expect(alice.locator("#stack-amount")).to_have_text("300")
    expect(bob.locator("#stack-amount")).to_have_text("0")
    expect(carol.locator("#stack-amount")).to_have_text("300")


def test_host_controls_undo_and_folded_state(table):
    browser_name, players = table
    players.create()
    alice = players.join("Alice")
    bob = players.join("Bob")
    carol = players.join("Carol")
    # Seating and initial dealer controls work before the game.
    players.host.get_by_role("button", name="Choose Bob as dealer").click()
    expect(players.host.get_by_role("button", name="Choose Bob as dealer")).to_have_class(
        "dealer-select selected"
    )
    players.host.get_by_role("button", name="Choose Alice as dealer").click()
    players.start()
    expect(players.host.locator("#pause-button")).to_have_count(0)
    expect(players.host.locator(".host-header #undo-button")).to_be_visible()
    expect(players.host.locator(".host-header #end-button")).to_be_visible()
    expect(players.host.locator("#hand-flow, #start-hand, #confirm-deal")).to_have_count(0)
    expect(alice.locator("#player-status")).to_have_text("YOUR TURN")
    alice.get_by_role("button", name="RAISE", exact=True).click()
    alice.locator("#wager-min").click()
    alice.locator("#wager-confirm").click()
    expect(alice.locator("#bet-amount")).to_have_text("20")
    expect(alice.locator("#committed-amount")).to_have_text("20")
    players.host.locator("#undo-button").click()
    players.host.locator("#host-confirm-yes").click()
    expect(alice.locator("#bet-amount")).to_have_text("0")
    expect(alice.locator("#committed-amount")).to_have_text("0")
    expect(alice.locator("#player-status")).to_have_text("YOUR TURN")
    alice.get_by_role("button", name="FOLD", exact=True).click()
    expect(alice.locator("#player-status")).to_have_text("FOLDED")
    players.screenshot(alice, f"{browser_name}-folded.png")
    bob.get_by_role("button", name="FOLD", exact=True).click()
    expect(carol.locator("#player-status")).to_have_text("HAND COMPLETE")
    players.start_hand()
    expect(players.host.locator("#round-name")).to_have_text("PRE-FLOP")


def test_reconnection_and_refresh(table):
    browser_name, players = table
    players.create()
    alice = players.join("Alice")
    bob = players.join("Bob")
    players.start()
    alice.context.set_offline(True)
    # A local socket can take one heartbeat to detect a vanished connection.
    expect(alice.locator("#connection-warning")).to_be_visible(timeout=45000)
    expect(alice.get_by_role("button", name="CALL 5", exact=True)).to_be_disabled()
    assert players.state()["state"]["players"][0]["folded"] is False
    players.screenshot(alice, f"{browser_name}-disconnected.png")
    alice.context.set_offline(False)
    expect(alice.locator("#connection-warning")).to_be_hidden(timeout=15000)
    expect(alice.get_by_role("button", name="CALL 5", exact=True)).to_be_enabled()
    alice.reload()
    expect(alice.locator("#player-name")).to_have_text("Alice")
    expect(alice.locator("#player-status")).to_have_text("YOUR TURN")
    alice.get_by_role("button", name="CALL 5", exact=True).click()
    expect(bob.locator("#player-status")).to_have_text("YOUR TURN")


def test_lobby_end_reset_and_draft_buyin_preservation(table):
    _, players = table
    players.create()
    alice = players.join("Alice")
    bob = players.new_page({"width": 390, "height": 844})
    bob.goto(players.url + "/")
    expect(bob.locator("#join-button")).to_be_enabled()
    bob.locator("#starting-stack").fill("4321")
    bob.locator("#nickname").fill("Bob")
    # A presence broadcast must not replace a personal buy-in draft.
    alice.reload()
    expect(alice.locator("#player-name")).to_have_text("Alice")
    expect(bob.locator("#starting-stack")).to_have_value("4321")
    bob.locator("#join-button").click()
    expect(bob.locator("#stack-amount")).to_have_text("4,321")
    players.host.locator("#end-button").click()
    players.host.locator("#host-confirm-yes").click()
    expect(alice.locator("#player-status")).to_have_text("GAME ENDED")
    players.host.locator("#settings-toggle").click()
    players.host.locator("#default-stack").fill("500")
    players.host.locator("#save-settings").click()
    players.host.locator("#host-confirm-yes").click()
    expect(players.host.locator("#player-count")).to_have_text("0 / 10")
    expect(alice.locator("#join-screen")).to_be_visible(timeout=15000)
    assert players.state()["state"]["chip_supply"] == 0


def assert_settings_spacing(host):
    assert host.locator("#settings-sidebar .side-panel-header").bounding_box()["y"] >= 20
    layout = host.locator("#setup-form").evaluate("""form => ({
        boxes: [...form.children].filter(el => !el.hidden && el.getBoundingClientRect().height)
            .map(el => el.getBoundingClientRect().toJSON()),
        width: form.closest('dialog').clientWidth,
        scroll: form.closest('dialog').scrollWidth
    })""")
    assert layout["scroll"] <= layout["width"]
    assert all(
        lower["top"] - upper["bottom"] >= 20
        for upper, lower in zip(layout["boxes"], layout["boxes"][1:])
    )


@pytest.mark.parametrize("viewport", VIEWPORTS, ids=lambda size: f"{size[0]}x{size[1]}")
def test_settings_set_chips_and_spacing(table, viewport):
    browser_name, players = table
    players.create()
    name = "Alexandria-Montgomery"
    alice = players.join(name)
    players.join("Bob")
    host = players.host
    host.set_viewport_size({"width": viewport[0], "height": viewport[1]})
    host.locator("#settings-toggle").click()
    assert_settings_spacing(host)
    expect(host.locator('[data-seat-action="recover"], #recovery-result')).to_have_count(0)
    first = host.locator("#seating-list li").first
    first.scroll_into_view_if_needed()
    layout = first.evaluate("""row => ({
        name: row.querySelector('strong').getBoundingClientRect().toJSON(),
        controls: row.querySelector('.seat-controls').getBoundingClientRect().toJSON()
    })""")
    assert (
        abs(
            layout["name"]["y"]
            + layout["name"]["height"] / 2
            - layout["controls"]["y"]
            - layout["controls"]["height"] / 2
        )
        <= 1
    )
    assert layout["name"]["right"] < layout["controls"]["left"]
    assert layout["controls"]["right"] <= viewport[0]
    players.screenshot(
        host, f"{browser_name}-{viewport[0]}x{viewport[1]}-settings.png", full_page=False
    )
    edit = host.get_by_role("button", name=f"Set chips for {name}", exact=True)
    before = players.state()
    edit.click()
    expect(host.locator("#stack-title")).to_have_text(f"Set chips for {name}")
    expect(host.locator("#stack-amount")).to_have_value("1000")
    expect(host.locator("#stack-amount")).to_be_focused()
    host.locator("#stack-amount").fill("750")
    host.locator("#stack-cancel").click()
    expect(edit).to_be_focused()
    assert players.state() == before
    for dismissal in ["escape", "outside", "close"]:
        edit.click()
        if dismissal == "escape":
            host.keyboard.press("Escape")
        elif dismissal == "outside":
            host.locator("#stack-dialog").click(position={"x": -5, "y": -5}, force=True)
        else:
            host.locator("#stack-close").click()
        expect(host.locator("#stack-dialog")).to_be_hidden()
        expect(edit).to_be_focused()
        assert players.state() == before
    edit.click()
    for invalid in ["", "-1", "1.5", "10000000000"]:
        host.locator("#stack-amount").fill(invalid)
        host.locator("#stack-save").click()
        expect(host.locator("#stack-error")).to_be_visible()
        assert players.state() == before
    for amount in [750, 0, 9_999_999_999, 750]:
        host.locator("#stack-amount").fill(str(amount))
        players.screenshot(
            host, f"{browser_name}-{viewport[0]}x{viewport[1]}-set-chips.png", full_page=False
        )
        host.locator("#stack-save").click()
        expect(host.locator("#stack-dialog")).to_be_hidden()
        expect(edit).to_be_focused()
        expect(alice.locator("#stack-amount")).to_have_text(f"{amount:,}")
        state = players.state()["state"]
        assert state["chip_supply"] == amount + 1000
        assert state["players"][1]["stack"] == 1000
        edit.click()
    host.locator("#stack-close").click()
    host.get_by_role("button", name="Close settings sidebar").click()
    players.start()
    host.locator("#settings-toggle").click()
    expect(edit).to_be_disabled()
    assert_settings_spacing(host)
    players.screenshot(
        host, f"{browser_name}-{viewport[0]}x{viewport[1]}-settings-blinds.png", full_page=False
    )


@pytest.mark.parametrize("viewport", [(320, 568), (844, 390), (1440, 900)])
def test_settings_seat_removal_requires_confirmation(table, viewport):
    browser_name, players = table
    players.create()
    alice = players.join("Alice")
    bob = players.join("Bob")
    host = players.host
    host.set_viewport_size({"width": viewport[0], "height": viewport[1]})
    expect(host.locator("#manage-dialog, [data-manage]")).to_have_count(0)
    host.locator("#settings-toggle").click()
    expect(host.get_by_role("heading", name="Manage seats")).to_be_visible()
    expect(host.locator("#blind-effective, #seating-current, #seating-effective")).to_have_count(0)
    controls = host.locator("#seating-list li").first.locator(".seat-controls")
    expect(controls.locator("button")).to_have_count(4)
    expect(controls.locator("button").nth(0)).to_have_text("↑")
    expect(controls.locator("button").nth(1)).to_have_text("↓")
    expect(controls.locator(".seat-controls-divider")).to_have_text("|")
    expect(controls.locator("button").nth(2)).to_have_accessible_name("Remove Alice")
    expect(controls.locator("button").nth(3)).to_have_accessible_name("Set chips for Alice")
    controls.scroll_into_view_if_needed()
    boxes = controls.locator("button").evaluate_all(
        "buttons => buttons.map(button => button.getBoundingClientRect().toJSON())"
    )
    assert all(box["width"] == box["height"] == 32 for box in boxes)
    assert all(box["y"] == boxes[0]["y"] for box in boxes)
    assert all(left["right"] < right["x"] for left, right in zip(boxes, boxes[1:]))
    assert boxes[-1]["right"] <= viewport[0]
    players.screenshot(host, f"{browser_name}-{viewport[0]}-seat-controls.png", full_page=False)
    remove = host.get_by_role("button", name="Remove Alice", exact=True)
    before = players.state()
    remove.click()
    expect(host.locator("#host-confirm")).to_be_visible()
    expect(host.locator("#host-confirm-text")).to_contain_text("Alice")
    expect(host.locator("#host-confirm-cancel")).to_be_focused()
    players.screenshot(
        host, f"{browser_name}-{viewport[0]}-host-remove-confirm.png", full_page=False
    )
    host.locator("#host-confirm-cancel").click()
    expect(remove).to_be_focused()
    assert players.state() == before
    remove.click()
    host.keyboard.press("Escape")
    expect(host.locator("#host-confirm")).to_be_hidden()
    assert players.state() == before
    remove.click()
    host.locator("#host-confirm").click(position={"x": -10, "y": -10}, force=True)
    expect(host.locator("#host-confirm")).to_be_hidden()
    assert players.state() == before
    host.locator("#seating-list").get_by_role(
        "button", name="Move Bob counterclockwise", exact=True
    ).click()
    remove.click()
    host.locator("#host-confirm-yes").click()
    expect(host.locator("#seating-list strong")).to_have_text(["Bob"])
    expect(host.locator("#seating-title")).to_be_focused()
    expect(host.locator("#players-list .seat-person strong")).to_have_text(["Bob"])
    after = players.state()["state"]
    assert after["chip_supply"] == 1000
    assert [player["name"] for player in after["players"]] == ["Bob"]
    expect(alice.locator("#join-screen")).to_be_visible()
    expect(bob.locator("#stack-amount")).to_have_text("1,000")
    players.screenshot(host, f"{browser_name}-{viewport[0]}-host-manage-seats.png", full_page=False)


@pytest.mark.parametrize("player_count", [2, 6, 10])
def test_minimal_host_has_full_width_seats_and_collapsible_panels(table, player_count):
    browser_name, players = table
    players.create(stack=9_999_999_999)
    names = [
        "Alexandria-Montgomery Jr",
        "Bob",
        "Carol",
        "Drew",
        "Eli",
        "Frank",
        "Gail",
        "Hal",
        "Ira",
        "Jo",
    ]
    for name in names[:player_count]:
        players.join(name, stack=9_999_999_999)
    expect(players.host.locator("#host-subtitle")).to_be_hidden()
    players.start_hand()
    expect(players.host.locator("#round-name")).to_have_text("PRE-FLOP")
    expect(players.host.locator("#join-sidebar")).to_be_hidden()
    expect(players.host.locator("#history-sidebar")).to_be_hidden()
    expect(players.host.locator("#settings-sidebar")).to_be_hidden()
    expect(
        players.host.locator("#side-pots-panel, #activity-panel, .table-notes, .sidebar-footer")
    ).to_have_count(0)
    expect(players.host.locator("#history-list")).to_be_hidden()
    width = players.host.locator("#players-panel").bounding_box()["width"]
    assert width >= 1250
    sizes = players.host.evaluate("""() => ({
        name:parseFloat(getComputedStyle(document.querySelector('.seat-person strong')).fontSize),
        stack:parseFloat(getComputedStyle(document.querySelector('.table-stack')).fontSize),
        committed:parseFloat(getComputedStyle(document.querySelector('.table-contribution')).fontSize),
        bet:parseFloat(getComputedStyle(document.querySelector('.table-bet')).fontSize)
    })""")
    assert sizes["name"] >= 24 and sizes["stack"] >= 30 and sizes["committed"] >= 28
    assert sizes["bet"] >= 28
    expect(players.host.locator(".table-bet")).to_have_count(player_count)
    expect(players.host.locator(".player-table thead th")).to_have_text(
        ["SEAT / PLAYER", "STACK", "BET", "COMMITTED", "STATUS"]
    )
    expect(players.host.locator("#host-subtitle")).to_be_hidden()
    expect(players.host.locator("#players-panel .section-index")).to_have_count(0)
    expect(players.host.locator(".manage-player")).to_have_count(0)
    expect(players.host.locator("[data-manage]")).to_have_count(0)
    for page, bet, committed in [
        (players.host, ".table-bet", ".committed-value"),
        (players.pages[0], "#bet-amount", "#committed-amount"),
    ]:
        blue, amber = [
            page.locator(selector).first.evaluate(
                "el => getComputedStyle(el).color.match(/\\d+/g).map(Number)"
            )
            for selector in [bet, committed]
        ]
        assert blue[2] > blue[1] > blue[0]
        assert amber[0] > amber[1] > amber[2]
    assert players.host.locator(".player-table-wrap").evaluate(
        "el => el.scrollWidth <= el.clientWidth"
    )
    assert players.host.locator("#players-list td").evaluate_all(
        "cells => cells.every(cell => cell.scrollWidth <= cell.clientWidth)"
    )
    last_seat = players.host.locator("#players-list tr").last.bounding_box()
    if player_count <= 6:
        assert last_seat["y"] + last_seat["height"] <= 900
    players.screenshot(players.host, f"{browser_name}-host-{player_count}-seats.png")
    players.host.locator("#join-toggle").click()
    expect(players.host.locator("#join-sidebar")).to_be_visible()
    expect(players.host.locator("#join-toggle")).to_have_attribute("aria-expanded", "true")
    assert players.host.locator("#joining-qr").evaluate("el => el.complete && el.naturalWidth > 0")
    assert players.host.locator("#players-panel").bounding_box()["width"] == width
    players.screenshot(players.host, f"{browser_name}-host-join-sidebar.png", full_page=False)
    players.host.keyboard.press("Escape")
    expect(players.host.locator("#join-toggle")).to_have_attribute("aria-expanded", "false")
    players.host.locator("#settings-toggle").click()
    expect(players.host.locator("#settings-sidebar")).to_be_visible()
    expect(players.host.locator("#buyin-settings")).to_be_hidden()
    expect(players.host.locator("#default-stack")).to_be_disabled()
    players.host.get_by_role("button", name="Close settings sidebar").click()
    expect(players.host.locator("#settings-sidebar")).to_be_hidden()
    players.host.locator("#join-toggle").click()
    players.host.mouse.click(10, 100)
    expect(players.host.locator("#join-sidebar")).to_be_hidden()


def test_host_history_sidebar_updates_and_fits_viewports(table):
    browser_name, players = table
    host = players.host
    toggle = host.get_by_role("button", name="HISTORY", exact=True)
    sidebar = host.get_by_role("dialog", name="History", exact=True)
    expect(host.locator("#history-list")).to_be_hidden()
    toggle.click()
    expect(sidebar).to_be_visible()
    expect(host.locator("#history-empty")).to_be_visible()
    host.get_by_role("button", name="Close history sidebar").click()
    expect(toggle).to_be_focused()
    players.create()
    toggle.click()
    expect(host.locator("#history-empty")).to_be_visible()
    host.get_by_role("button", name="Close history sidebar").click()
    alice = players.join("Alice")
    players.join("Bob")
    players.start()
    revision = players.state()["revision"]
    panel_width = host.locator("#players-panel").bounding_box()["width"]
    toggle.click()
    expect(toggle).to_have_attribute("aria-expanded", "true")
    expect(host.locator("#history-empty")).to_be_hidden()
    expect(host.locator("#history-list li")).to_have_text(
        [
            "Dealer confirms hole cards dealt",
            "Bob posts big blind 10",
            "Alice posts small blind 5",
            "Hand 1 — pre-flop",
            "Bob joins with 1,000",
            "Alice joins with 1,000",
        ]
    )
    assert host.locator("#players-panel").bounding_box()["width"] == panel_width
    assert players.state()["revision"] == revision
    # Independent phone actions keep the open history current.
    alice.get_by_role("button", name="CALL 5", exact=True).click()
    expect(host.locator("#history-list li").first).to_have_text("Alice calls 5")
    expect(sidebar).to_be_visible()
    for width, height in [(501, 667), (600, 667), (851, 900), *VIEWPORTS]:
        host.keyboard.press("Escape")
        expect(toggle).to_have_attribute("aria-expanded", "false")
        expect(toggle).to_be_focused()
        host.set_viewport_size({"width": width, "height": height})
        bounds = toggle.bounding_box()
        assert bounds and bounds["x"] >= 0 and bounds["y"] >= 0
        assert bounds["x"] + bounds["width"] <= width
        assert bounds["y"] + bounds["height"] <= height
        assert host.locator(".host-header").evaluate("el => el.scrollWidth <= el.clientWidth")
        for button in host.locator(".host-header button").all():
            bounds = button.bounding_box()
            assert bounds and bounds["x"] >= 0 and bounds["y"] >= 0
            assert bounds["x"] + bounds["width"] <= width
            assert bounds["y"] + bounds["height"] <= height
            assert bounds["height"] >= 44
        if width in (320, 844, 1440):
            players.screenshot(
                host, f"{browser_name}-host-controls-{width}x{height}.png", full_page=False
            )
        toggle.click()
        expect(sidebar).to_be_visible()
        assert sidebar.evaluate(
            "el => el.scrollWidth <= el.clientWidth && el.getBoundingClientRect().right <= innerWidth"
        )
        close = host.get_by_role("button", name="Close history sidebar").bounding_box()
        assert close["y"] + close["height"] <= height
        if width in (320, 844, 1440):
            players.screenshot(
                host, f"{browser_name}-host-history-{width}x{height}.png", full_page=False
            )
    host.mouse.click(10, 100)
    expect(sidebar).to_be_hidden()
    expect(toggle).to_have_attribute("aria-expanded", "false")
    expect(toggle).to_be_focused()
    revision = players.state()["revision"]
    host.reload()
    expect(host.locator("#host-connection")).to_have_text("CONNECTED")
    expect(host.locator("#history-sidebar")).to_be_hidden()
    toggle.click()
    expect(host.locator("#history-list li").first).to_have_text("Alice calls 5")
    host.get_by_role("button", name="Close history sidebar").click()
    expect(toggle).to_have_attribute("aria-expanded", "false")
    expect(toggle).to_be_focused()
    assert players.state()["revision"] == revision


def test_host_history_filters_administration_before_limit_and_scrolls(table):
    browser_name, players = table
    players.create()
    host = players.host
    original = players.state()
    payload = deepcopy(original)
    administrative = [
        "Host updated game settings",
        "Host sets blinds to 5 / 10",
        "Host sets next-hand blinds to 10 / 20",
        "Host removes Alice; cash-out 1,000",
        "Host updates clockwise seating order",
        "Host schedules clockwise seating order for next hand",
        "Host cancels next-hand seating change",
        "Host selects Alice as initial dealer",
        "Host rebuy: Alice +100 → 1,100",
        "Host stack correction: Alice -100 → 1,000",
        "Host: Alice sits out",
        "Host: Alice returns",
        "Host pauses game",
        "Host resumes game",
        "Host resumes saved game after server restart",
        "Host issues session recovery for Alice",
        "Host's next-hand blind settings preserved through undo",
        "Host's next-hand seating order preserved through undo",
        "Host undoes last action",
        "Host ends game; unfinished wagers returned to contributors; stacks are final cash-outs",
        "Clockwise seating order changes for next hand",
        "Blinds change to 10 / 20",
    ]
    host.route_web_socket(
        "**/ws?host=true", lambda socket: socket.send(json.dumps({"type": "state", **payload}))
    )
    host.route("**/api/state?host=true", lambda route: route.fulfill(json=payload))
    payload["state"]["history"] = administrative
    host.reload()
    host.locator("#history-toggle").click()
    expect(host.locator("#history-empty")).to_be_visible()
    expect(host.locator("#history-list li")).to_have_count(0)
    # More than 30 administrative events must not crowd gameplay out of the list.
    gameplay = [f"Alice raises to {amount}" for amount in range(10, 45)] + [
        "Host joins with 1,000",
        "Host checks",
        "Dealer confirms flop cards dealt",
        "Alice receives uncalled return 10",
        "Alice receives 100",
        "Hand 1 complete",
    ]
    payload["state"]["history"] = gameplay + administrative * 2
    host.reload()
    host.set_viewport_size({"width": 390, "height": 568})
    host.locator("#history-toggle").click()
    events = host.locator("#history-list li")
    expect(events).to_have_text(list(reversed(gameplay[-30:])))
    expect(host.locator("#history-empty")).to_be_hidden()
    sidebar = host.locator("#history-sidebar")
    assert sidebar.evaluate("el => el.scrollHeight > el.clientHeight")
    sidebar.evaluate("el => { el.scrollTop = el.scrollHeight; }")
    expect(events.last).to_be_in_viewport()
    assert sidebar.evaluate("el => el.scrollWidth <= el.clientWidth")
    players.screenshot(host, f"{browser_name}-host-history-scrolled.png", full_page=False)
    host.keyboard.press("Escape")
    expect(sidebar).to_be_hidden()
    assert players.state() == original


def test_host_changes_blinds_for_next_hand_without_changing_live_actions(table):
    browser_name, players = table
    players.create()
    alice = players.join("Alice")
    bob = players.join("Bob")
    players.start()
    alice.get_by_role("button", name="CALL 5", exact=True).click()
    expect(bob.locator("#player-status")).to_have_text("YOUR TURN")
    players.host.locator("#settings-toggle").click()
    players.host.locator("#small-blind").fill("30")
    players.host.locator("#big-blind").fill("20")
    players.host.locator("#save-settings").click()
    expect(players.host.locator("#settings-error")).to_have_text(
        "Small blind cannot exceed big blind."
    )
    expect(players.host.locator("#settings-sidebar")).to_be_visible()
    players.host.locator("#small-blind").fill("10")
    players.host.locator("#big-blind").fill("20")
    players.host.locator("#save-settings").click()
    expect(players.host.locator("#settings-sidebar")).to_be_hidden()
    expect(players.host.locator("#host-subtitle")).to_be_hidden()
    players.host.locator("#undo-button").click()
    players.host.locator("#host-confirm-yes").click()
    expect(alice.locator("#player-status")).to_have_text("YOUR TURN")
    assert players.state()["state"]["pending_blinds"] == {"small_blind": 10, "big_blind": 20}
    alice.get_by_role("button", name="RAISE", exact=True).click()
    expect(alice.locator("#wager-limits")).to_contain_text("MIN 20")
    alice.locator(".cancel-wager").click()
    alice.get_by_role("button", name="CALL 5", exact=True).click()
    bob.get_by_role("button", name="CHECK", exact=True).click()
    expect(players.host.locator("#round-name")).to_have_text("FLOP")
    players.confirm_deal()
    bob.get_by_role("button", name="BET", exact=True).click()
    expect(bob.locator("#wager-limits")).to_contain_text("MIN 10")
    bob.locator(".cancel-wager").click()
    players.host.locator("#settings-toggle").click()
    expect(players.host.locator("#blind-current")).to_have_text("Current blinds 5 / 10")
    expect(players.host.locator("#blind-scheduled")).to_have_text("Next hand 10 / 20")
    players.screenshot(players.host, f"{browser_name}-host-blind-sidebar.png", full_page=False)
    players.host.get_by_role("button", name="Close settings sidebar").click()
    for phase in ["FLOP", "TURN", "RIVER"]:
        expect(players.host.locator("#round-name")).to_have_text(phase)
        if phase != "FLOP":
            players.confirm_deal()
        bob.get_by_role("button", name="CHECK", exact=True).click()
        alice.get_by_role("button", name="CHECK", exact=True).click()
    expect(players.host.locator("#showdown-panel")).to_be_visible()
    players.host.locator("#pot-winners input").nth(0).check()
    players.host.locator("#preview-payout").click()
    players.host.locator("#payout-confirm").click()
    players.start_hand()
    players.confirm_deal()
    expect(bob.get_by_role("button", name="CALL 10", exact=True)).to_be_visible()
    expect(players.host.locator("#current-bet")).to_have_text("20")
    next_hand = players.state()["state"]
    assert next_hand["pending_blinds"] is None
    assert next_hand["config"]["big_blind"] == 20
    assert next_hand["players"][0]["bet"] == 20
    assert next_hand["players"][1]["bet"] == 10


def test_host_schedules_seating_in_settings_and_next_dealer_uses_it(table):
    browser_name, players = table
    players.create()
    alice = players.join("Alice")
    bob = players.join("Bob")
    carol = players.join("Carol")
    players.start()
    host = players.host
    host.locator("#settings-toggle").click()
    seating = host.locator("#seating-list")
    expect(seating.locator("strong")).to_have_text(["Alice", "Bob", "Carol"])
    expect(host.locator("#save-seating")).to_be_disabled()
    expect(host.get_by_role("button", name="Remove Alice", exact=True)).to_be_disabled()
    expect(host.get_by_role("button", name="Set chips for Alice", exact=True)).to_be_disabled()
    expect(
        seating.get_by_role("button", name="Move Alice counterclockwise", exact=True)
    ).to_be_disabled()
    seating.get_by_role("button", name="Move Carol counterclockwise", exact=True).click()
    alice.get_by_role("button", name="CALL 10", exact=True).click()
    expect(bob.locator("#player-status")).to_have_text("YOUR TURN")
    expect(seating.locator("strong")).to_have_text(["Alice", "Carol", "Bob"])
    host.locator("#save-seating").click()
    expect(host.locator("#seating-scheduled")).to_have_text("Next hand: Alice → Carol → Bob")
    expect(host.locator("#players-list .seat-person strong")).to_have_text(
        ["Alice", "Bob", "Carol"]
    )
    bob.get_by_role("button", name="CALL 5", exact=True).click()
    expect(carol.locator("#player-status")).to_have_text("YOUR TURN")
    host.reload()
    expect(host.locator("#host-connection")).to_have_text("CONNECTED")
    host.locator("#settings-toggle").click()
    expect(seating.locator("strong")).to_have_text(["Alice", "Carol", "Bob"])
    host.locator("#reset-seating").click()
    host.locator("#save-seating").click()
    expect(host.locator("#seating-scheduled")).to_be_hidden()
    assert players.state()["state"]["pending_seating"] is None
    seating.get_by_role("button", name="Move Carol counterclockwise", exact=True).click()
    host.locator("#save-seating").click()
    expect(host.locator("#seating-scheduled")).to_be_visible()
    players.screenshot(host, f"{browser_name}-host-seating-sidebar.png", full_page=False)
    host.get_by_role("button", name="Close settings sidebar").click()
    carol.get_by_role("button", name="CHECK", exact=True).click()
    for phase in ["FLOP", "TURN", "RIVER"]:
        expect(host.locator("#round-name")).to_have_text(phase)
        players.confirm_deal()
        for page in [bob, carol, alice]:
            expect(page.locator("#player-status")).to_have_text("YOUR TURN")
            page.get_by_role("button", name="CHECK", exact=True).click()
    expect(host.locator("#showdown-panel")).to_be_visible()
    host.locator("#pot-winners input").nth(0).check()
    host.locator("#preview-payout").click()
    host.locator("#payout-confirm").click()
    expect(carol.locator("#dealer-title")).to_have_text("Ready to deal?")
    expect(bob.locator("#dealer-open")).to_be_hidden()
    carol.locator("#dealer-confirm").click()
    players.confirm_deal()
    expect(carol.locator("#player-status")).to_have_text("YOUR TURN")
    expect(host.locator("#players-list .seat-person strong")).to_have_text(
        ["Alice", "Carol", "Bob"]
    )
    next_hand = players.state()["state"]
    assert next_hand["pending_seating"] is None
    assert next_hand["dealer"] == next_hand["players"][1]["id"]
    assert next_hand["small_blind"] == next_hand["players"][2]["id"]
    assert next_hand["big_blind"] == next_hand["players"][0]["id"]


@pytest.mark.parametrize("viewport", [(320, 568), (844, 390)])
def test_dealer_popup_reopens_and_blocks_betting_after_refresh(table, viewport):
    browser_name, players = table
    players.create()
    alice = players.join("Alice", viewport={"width": viewport[0], "height": viewport[1]})
    bob = players.join("Bob")
    expect(alice.locator("#dealer-title")).to_have_text("Ready to deal?")
    alice.locator("#dealer-confirm").click()
    expect(alice.locator("#dealer-title")).to_have_text("Deal 2 cards each")
    expect(alice.locator("#player-actions button")).to_have_count(0)
    expect(bob.locator("#player-actions button")).to_have_count(0)
    expect(bob.locator("#dealer-open")).to_be_hidden()
    alice.locator("#dealer-close").click()
    expect(alice.locator("#dealer-open")).to_be_visible()
    assert_fits(alice)
    alice.reload()
    expect(alice.locator("#dealer-dialog")).to_be_visible()
    expect(alice.locator("#dealer-title")).to_have_text("Deal 2 cards each")
    controls = alice.locator("#dealer-confirm").bounding_box()
    assert controls["y"] >= 0 and controls["y"] + controls["height"] <= viewport[1]
    players.screenshot(
        alice, f"{browser_name}-dealer-{viewport[0]}x{viewport[1]}.png", full_page=False
    )
    alice.context.set_offline(True)
    expect(alice.locator("#dealer-confirm")).to_be_disabled(timeout=45000)
    expect(alice.locator("#dealer-connection")).to_be_visible()
    alice.context.set_offline(False)
    expect(alice.locator("#dealer-confirm")).to_be_enabled(timeout=15000)
    players.confirm_deal()
    expect(alice.locator("#player-status")).to_have_text("YOUR TURN")


def test_dealer_double_tap_does_not_confirm_two_runout_streets(table):
    _, players = table
    players.create()
    alice = players.join("Alice", 100)
    bob = players.join("Bob", 100)
    players.start()
    alice.get_by_role("button", name="ALL-IN", exact=True).click()
    alice.locator("#confirm-yes").click()
    bob.get_by_role("button", name="CALL 90", exact=True).click()
    bob.locator("#confirm-yes").click()
    expect(alice.locator("#dealer-title")).to_have_text("Deal 3 cards")
    expect(alice.locator("#dealer-confirm")).to_be_enabled()
    alice.locator("#dealer-confirm").dblclick(delay=80)
    expect(alice.locator("#dealer-detail")).to_have_text("Burn 1 card, then deal the turn face up.")
    assert players.state()["state"]["cards_pending"] == "turn"
    assert players.state()["state"]["board_cards"] == 3
