"""Authorization, synchronization, atomic persistence and request ordering."""

import asyncio
import json
from contextlib import contextmanager
from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from poker.server import create_app


@pytest.fixture
def backend(tmp_path):
    app = create_app(tmp_path / "table.sqlite3", "http://192.168.1.25:8000/")
    with TestClient(app, base_url="http://127.0.0.1") as client:
        response = client.get("/host")
        assert response.status_code == 200
        host_cookie = f"table_host={client.cookies['table_host']}"
        yield app, client, host_cookie


def get_state(backend, cookie=None, host=True):
    _, client, host_cookie = backend
    return client.get(
        "/api/state" + ("?host=true" if host else ""), headers={"Cookie": cookie or host_cookie}
    ).json()


def command(backend, name, args=None, *, cookie=None, host=True, revision=None, request_id=None):
    app, client, host_cookie = backend
    payload = {
        "command": name,
        "args": args or {},
        "revision": app.state.table.revision if revision is None else revision,
        "request_id": request_id or uuid4().hex,
    }
    return client.post(
        "/api/command" + ("?host=true" if host else ""),
        headers={"Cookie": cookie or host_cookie},
        json=payload,
    )


def start_dealt_hand(backend):
    """Existing betting tests begin after a confirmed initial physical deal."""
    started = command(backend, "start_hand")
    assert started.status_code == 200, started.text
    return command(backend, "confirm_deal")


def create(backend, config=None):
    response = command(backend, "new_game", {"config": config or {}})
    assert response.status_code == 200, response.text
    return response.json()


def join(backend, name, stack=1000):
    _, client, _ = backend
    response = client.post("/api/join", json={"name": name, "stack": stack}, headers={"Cookie": ""})
    assert response.status_code == 200, response.text
    cookie = f"table_player={response.cookies['table_player']}"
    return cookie, response.json()["player"]["id"]


@contextmanager
def player_socket(backend, cookie):
    _, client, _ = backend
    with client.websocket_connect("/ws", headers={"Cookie": cookie}) as socket:
        yield socket


def receive_state(socket, *, minimum_revision=0):
    for _ in range(30):
        message = socket.receive_json()
        if message.get("type") == "state" and message["revision"] >= minimum_revision:
            return message
    pytest.fail("No synchronized state received")


def test_host_default_local_authorization_and_cookie(backend):
    _, client, cookie = backend
    assert client.get("/api/state?host=true", headers={"Cookie": ""}).status_code == 403
    assert client.get("/api/state?host=true", headers={"Cookie": cookie}).status_code == 200
    response = client.get("/host", headers={"Host": "evil.example", "Cookie": cookie})
    assert response.status_code == 403
    assert client.get("/host", headers={"Origin": "http://evil.example"}).status_code == 403
    assert client.get("/host", headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403
    assert "httponly" in client.get("/host", headers={"Cookie": ""}).headers["set-cookie"].lower()


def test_remote_host_forbidden_even_with_host_cookie(tmp_path):
    app = create_app(tmp_path / "remote.sqlite3")
    with TestClient(app, base_url="http://127.0.0.1", client=("192.168.1.99", 50000)) as client:
        assert client.get("/host", headers={"X-Forwarded-For": "127.0.0.1"}).status_code == 403
        token = app.state.table.store.issue_session("host")
        app.state.table.store.db.commit()
        assert (
            client.get(
                "/api/state?host=true", headers={"Cookie": f"table_host={token}"}
            ).status_code
            == 403
        )


def test_join_authentication_unique_names_and_refresh(backend):
    create(backend)
    cookie, pid = join(backend, "Alice")
    _, client, _ = backend
    current = client.get("/api/state", headers={"Cookie": cookie}).json()
    assert current["player"]["id"] == pid
    same = client.post("/api/join", json={"name": "New Alice"}, headers={"Cookie": cookie})
    assert same.json()["player"]["id"] == pid
    duplicate = client.post(
        "/api/join", json={"name": "alice", "stack": 100}, headers={"Cookie": ""}
    )
    assert duplicate.status_code == 422
    public = client.get("/api/state", headers={"Cookie": "table_player=forged"}).json()
    assert "player" not in public and "state" not in public
    assert len(get_state(backend)["state"]["players"]) == 1


def test_player_privacy_and_host_only_actions(backend):
    create(backend)
    cookie, _ = join(backend, "Alice")
    join(backend, "Bob")
    start_dealt_hand(backend)
    public_state = get_state(backend, cookie, host=False)
    serialized = json.dumps(public_state)
    assert "Bob" not in serialized
    assert "history" not in serialized and "players" not in serialized
    assert command(backend, "stack", cookie=cookie, host=False).status_code == 403
    assert command(backend, "act", host=False, cookie="table_player=forged").status_code == 401


def test_invalid_and_out_of_turn_requests_leave_state_unchanged(backend):
    create(backend)
    alice, _ = join(backend, "Alice")
    bob, _ = join(backend, "Bob")
    start_dealt_hand(backend)
    before = get_state(backend)
    assert command(backend, "act", {"action": "call"}, cookie=bob, host=False).status_code == 422
    assert (
        command(
            backend, "act", {"action": "raise", "amount": 11}, cookie=alice, host=False
        ).status_code
        == 422
    )
    assert get_state(backend) == before


def test_duplicate_actions_apply_once_and_request_id_cannot_be_reused(backend):
    create(backend)
    alice, _ = join(backend, "Alice")
    join(backend, "Bob")
    start_dealt_hand(backend)
    revision = get_state(backend)["revision"]
    request_id = uuid4().hex
    args = {"action": "raise", "amount": 30}
    first = command(
        backend, "act", args, cookie=alice, host=False, revision=revision, request_id=request_id
    )
    duplicate = command(
        backend, "act", args, cookie=alice, host=False, revision=revision, request_id=request_id
    )
    assert first.status_code == duplicate.status_code == 200
    assert duplicate.json()["duplicate"]
    assert get_state(backend)["revision"] == revision + 1
    changed = command(
        backend,
        "act",
        {"action": "raise", "amount": 50},
        cookie=alice,
        host=False,
        revision=revision,
        request_id=request_id,
    )
    assert changed.status_code == 409


def test_stale_revisions(backend):
    create(backend)
    cookie, _ = join(backend, "Alice")
    join(backend, "Bob")
    old_revision = get_state(backend)["revision"]
    start_dealt_hand(backend)
    response = command(
        backend, "act", {"action": "call"}, cookie=cookie, host=False, revision=old_revision
    )
    assert response.status_code == 409


def test_concurrent_requests_have_one_winner(backend):
    app, _, _ = backend
    create(backend)
    _, pid = join(backend, "Alice")
    join(backend, "Bob")
    start_dealt_hand(backend)
    table = app.state.table
    revision = table.revision

    async def scenario():
        async def submit():
            try:
                return await table.command(
                    "player",
                    pid,
                    {
                        "command": "act",
                        "args": {"action": "call"},
                        "revision": revision,
                        "request_id": uuid4().hex,
                    },
                )
            except HTTPException as exc:
                return exc.status_code

        return await asyncio.gather(submit(), submit())

    results = asyncio.run(scenario())
    assert sum(isinstance(result, dict) for result in results) == 1
    assert 409 in results
    assert table.revision == revision + 1
    table.engine.check_invariants()


def test_websocket_synchronization_and_player_presence(backend):
    create(backend)
    alice, pid = join(backend, "Alice")
    bob, _ = join(backend, "Bob")
    with player_socket(backend, alice) as first, player_socket(backend, bob) as second:
        assert receive_state(first)["player"]["id"] == pid
        receive_state(second)
        started = start_dealt_hand(backend).json()
        assert (
            receive_state(first, minimum_revision=started["revision"])["player"]["status"]
            == "Your turn"
        )
        assert (
            receive_state(second, minimum_revision=started["revision"])["player"]["status"]
            == "Waiting"
        )
        players = get_state(backend)["state"]["players"]
        assert all(p["connected"] for p in players)
        first.send_json(
            {
                "command": "act",
                "args": {"action": "raise", "amount": 30},
                "revision": started["revision"],
                "request_id": uuid4().hex,
            }
        )
        updated = receive_state(second, minimum_revision=started["revision"] + 1)
        assert updated["player"]["actions"]["call"] == 20
        assert "Alice" not in json.dumps(updated)
    assert not any(p["connected"] for p in get_state(backend)["state"]["players"])


def test_websocket_reconnect_restores_state_without_folding(backend):
    create(backend)
    alice, pid = join(backend, "Alice")
    join(backend, "Bob")
    start_dealt_hand(backend)
    with player_socket(backend, alice) as socket:
        original = receive_state(socket)
    assert get_state(backend)["state"]["actor"] == pid
    with player_socket(backend, alice) as socket:
        restored = receive_state(socket)
        assert restored["player"] == original["player"]


def test_websocket_invalid_action_and_ping(backend):
    create(backend)
    alice, _ = join(backend, "Alice")
    join(backend, "Bob")
    start_dealt_hand(backend)
    with player_socket(backend, alice) as socket:
        receive_state(socket)
        socket.send_json({"type": "ping"})
        assert socket.receive_json()["type"] == "pong"
        socket.send_json(
            {
                "command": "act",
                "args": {"action": "check"},
                "revision": get_state(backend)["revision"],
                "request_id": uuid4().hex,
            }
        )
        response = socket.receive_json()
        assert response["type"] == "error"
    assert get_state(backend)["state"]["players"][0]["bet"] == 5


def test_websocket_cross_origin_denied(backend):
    from starlette.websockets import WebSocketDisconnect

    _, client, _ = backend
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/ws", headers={"Origin": "http://evil.example"}):
            pytest.fail("Cross-origin socket was accepted")


def test_persistence_restart_resume_and_durable_duplicate_receipt(tmp_path):
    database = tmp_path / "saved.sqlite3"
    app = create_app(database)
    with TestClient(app, base_url="http://127.0.0.1") as client:
        client.get("/host")
        backend = app, client, f"table_host={client.cookies['table_host']}"
        create(backend)
        alice, pid = join(backend, "Alice")
        join(backend, "Bob")
        start_dealt_hand(backend)
        revision = app.state.table.revision
        request_id = uuid4().hex
        command(
            backend,
            "act",
            {"action": "raise", "amount": 30},
            cookie=alice,
            host=False,
            revision=revision,
            request_id=request_id,
        )
        assert (
            command(backend, "set_blinds", {"small_blind": 10, "big_blind": 20}).status_code == 200
        )
        order = [p["id"] for p in reversed(get_state(backend)["state"]["players"])]
        assert command(backend, "seat", {"order": order}).status_code == 200
        snapshot = app.state.table.engine.export()
        original_revision = app.state.table.revision
    restored_app = create_app(database)
    with TestClient(restored_app, base_url="http://127.0.0.1") as client:
        client.get("/host")
        backend = restored_app, client, f"table_host={client.cookies['table_host']}"
        assert restored_app.state.table.engine.export() == snapshot
        assert restored_app.state.table.revision == original_revision
        player = get_state(backend, alice, host=False)
        assert player["player"]["id"] == pid
        assert player["player"]["actions"] == {}
        assert get_state(backend)["recovery_required"]
        assert command(backend, "pause", {"value": True}).status_code == 409
        assert command(backend, "resume_saved").status_code == 200
        duplicate = command(
            backend,
            "act",
            {"action": "raise", "amount": 30},
            cookie=alice,
            host=False,
            revision=revision,
            request_id=request_id,
        )
        assert duplicate.json()["duplicate"]
        assert restored_app.state.table.engine.player(pid).bet == 30
        assert command(backend, "undo_action", {"confirmed": True}).status_code == 200
        assert restored_app.state.table.engine.player(pid).bet == 5
        assert restored_app.state.table.engine.state.pending_blinds == {
            "small_blind": 10,
            "big_blind": 20,
        }
        assert restored_app.state.table.engine.state.pending_seating == order


def test_host_only_blind_updates_are_atomic_and_revision_checked(backend):
    create(backend)
    alice, _ = join(backend, "Alice")
    join(backend, "Bob")
    start_dealt_hand(backend)
    before = get_state(backend)
    args = {"small_blind": 10, "big_blind": 20}
    assert command(backend, "set_blinds", args, cookie=alice, host=False).status_code == 403
    assert command(backend, "set_blinds", {"small_blind": 30, "big_blind": 20}).status_code == 422
    assert get_state(backend) == before
    assert command(backend, "set_blinds", args).status_code == 200
    current = get_state(backend)
    assert current["state"]["pending_blinds"] == args
    assert current["state"]["config"]["big_blind"] == 10
    assert current["state"]["players"] == before["state"]["players"]
    assert (
        command(
            backend, "set_blinds", {"small_blind": 20, "big_blind": 40}, revision=before["revision"]
        ).status_code
        == 409
    )


def test_host_only_seating_updates_are_atomic_and_revision_checked(backend):
    create(backend)
    alice, alice_id = join(backend, "Alice")
    _, bob_id = join(backend, "Bob")
    _, carol_id = join(backend, "Carol")
    start_dealt_hand(backend)
    before = get_state(backend)
    order = [alice_id, carol_id, bob_id]
    args = {"order": order}
    assert command(backend, "seat", args, cookie=alice, host=False).status_code == 403
    assert command(backend, "seat", {"order": [alice_id, bob_id, bob_id]}).status_code == 422
    assert get_state(backend) == before
    assert command(backend, "seat", args).status_code == 200
    current = get_state(backend)
    assert current["state"]["pending_seating"] == order
    assert current["state"]["players"] == before["state"]["players"]
    assert current["state"]["actor"] == before["state"]["actor"]
    assert (
        command(
            backend, "seat", {"order": list(reversed(order))}, revision=before["revision"]
        ).status_code
        == 409
    )
    assert get_state(backend) == current


def test_closing_action_broadcasts_the_next_street_atomically(backend):
    create(backend)
    alice, _ = join(backend, "Alice")
    bob, _ = join(backend, "Bob")
    start_dealt_hand(backend)
    command(backend, "act", {"action": "call"}, cookie=alice, host=False)
    with player_socket(backend, alice) as first, player_socket(backend, bob) as second:
        receive_state(first)
        receive_state(second)
        result = command(backend, "act", {"action": "check"}, cookie=bob, host=False)
        assert result.status_code == 200
        revision = result.json()["revision"]
        for socket in (first, second):
            state = receive_state(socket, minimum_revision=revision)
            assert state["player"]["phase"] == "flop"
            assert state["player"]["bet"] == 0
            assert state["player"]["contribution"] == 10
            assert state["player"]["stack"] == 990
        assert get_state(backend)["state"]["total_pot"] == 20
        assert command(backend, "advance").status_code == 422


def test_resume_migrates_a_legacy_manual_dealing_pause(tmp_path):
    database = tmp_path / "legacy.sqlite3"
    app = create_app(database)
    with TestClient(app, base_url="http://127.0.0.1") as client:
        client.get("/host")
        backend = app, client, f"table_host={client.cookies['table_host']}"
        create(backend)
        alice, _ = join(backend, "Alice")
        bob, bob_id = join(backend, "Bob")
        start_dealt_hand(backend)
        command(backend, "act", {"action": "call"}, cookie=alice, host=False)
        command(backend, "act", {"action": "check"}, cookie=bob, host=False)
        legacy = app.state.table.engine.export()
        legacy["state"].update(
            phase="preflop", awaiting_deal=True, actor=None, pending=[], highest_bet=10
        )
        legacy["state"].pop("pending_blinds")
        for player in legacy["state"]["players"]:
            player["bet"] = 10
        with app.state.table.store.db:
            app.state.table.store.save(app.state.table.revision, legacy)
    resumed = create_app(database)
    with TestClient(resumed, base_url="http://127.0.0.1") as client:
        client.get("/host")
        backend = resumed, client, f"table_host={client.cookies['table_host']}"
        assert command(backend, "resume_saved").status_code == 200
        state = get_state(backend)["state"]
        assert state["phase"] == "flop"
        assert not state["awaiting_deal"]
        assert state["actor"] is None
        assert state["cards_pending"] == "flop"
        command(backend, "confirm_deal")
        assert get_state(backend)["state"]["actor"] == bob_id
        assert state["total_pot"] == 20


def test_host_mediated_recovery_revokes_previous_session(backend):
    create(backend)
    alice, pid = join(backend, "Alice")
    recovery = command(backend, "recover_player", {"player_id": pid, "confirmed": True})
    assert recovery.status_code == 200
    token = recovery.json()["recovery_url"].split("#recover=")[1]
    _, client, _ = backend
    response = client.post("/api/recover", json={"token": token}, headers={"Cookie": ""})
    assert response.status_code == 200
    replacement = f"table_player={response.cookies['table_player']}"
    assert "player" not in get_state(backend, alice, host=False)
    assert get_state(backend, replacement, host=False)["player"]["id"] == pid
    assert client.post("/api/recover", json={"token": token}).status_code == 403


def test_qr_contains_only_public_join_url(backend):
    _, client, host_cookie = backend
    response = client.get("/api/qr.svg", headers={"Cookie": host_cookie})
    assert response.status_code == 200 and "svg" in response.headers["content-type"]
    assert "<svg" in response.text
    assert "table_host" not in response.text and host_cookie.split("=")[1] not in response.text
    assert client.get("/api/qr.svg", headers={"Cookie": ""}).status_code == 403
    assert get_state(backend)["player_url"] == "http://192.168.1.25:8000/"


def test_destructive_changes_require_confirmation_and_are_recorded(backend):
    create(backend)
    _, pid = join(backend, "Alice")
    assert command(backend, "stack", {"player_id": pid, "amount": 300}).status_code == 422
    assert command(backend, "remove", {"player_id": pid}).status_code == 422
    assert (
        command(backend, "stack", {"player_id": pid, "amount": 300, "confirmed": True}).status_code
        == 200
    )
    assert any("correction" in line for line in get_state(backend)["state"]["history"])


def test_backend_full_hand_through_payout(backend):
    create(backend)
    alice, alice_id = join(backend, "Alice")
    bob, bob_id = join(backend, "Bob")
    cookies = {alice_id: alice, bob_id: bob}
    start_dealt_hand(backend)
    for _ in range(30):
        current = get_state(backend)["state"]
        if current["cards_pending"]:
            assert command(backend, "confirm_deal").status_code == 200
            continue
        if current["phase"] == "showdown":
            break
        assert not current["awaiting_deal"]
        if current["actor"]:
            cookie = cookies[current["actor"]]
            actions = get_state(backend, cookie, host=False)["player"]["actions"]
            assert (
                command(
                    backend,
                    "act",
                    {"action": "check" if actions["check"] else "call"},
                    cookie=cookie,
                    host=False,
                ).status_code
                == 200
            )
    else:
        pytest.fail("Complete backend hand did not reach showdown")
    _, client, host_cookie = backend
    winners = {"0": [alice_id, bob_id]}
    preview = client.post(
        "/api/preview",
        json={"revision": get_state(backend)["revision"], "winners": winners},
        headers={"Cookie": host_cookie},
    )
    assert preview.json()["awards"] == {bob_id: 10, alice_id: 10}
    assert command(backend, "payout", {"winners": winners, "confirmed": True}).status_code == 200
    final = get_state(backend)["state"]
    assert final["phase"] == "complete" and final["total_pot"] == 0
    assert sum(p["stack"] for p in final["players"]) == 2000


def test_csrf_and_malformed_requests(backend):
    _, client, cookie = backend
    response = client.post(
        "/api/command?host=true",
        json={},
        headers={"Cookie": cookie, "Origin": "http://evil.example"},
    )
    assert response.status_code == 403
    assert (
        client.post("/api/join", content="{}", headers={"Content-Type": "text/plain"}).status_code
        == 415
    )
    assert (
        client.post(
            "/api/join", content="{", headers={"Content-Type": "application/json"}
        ).status_code
        == 422
    )
    assert client.post("/api/join", json=[]).status_code == 422
    assert (
        client.post(
            "/api/join", content=" " * 20000, headers={"Content-Type": "application/json"}
        ).status_code
        == 413
    )
    assert command(backend, "new_game", request_id="x").status_code == 422


def test_malformed_command_names_and_static_host_bypass_rejected(backend):
    _, client, cookie = backend
    for name in (None, 42, ["new_game"]):
        response = client.post(
            "/api/command?host=true",
            json={"command": name, "args": {}, "revision": 0, "request_id": uuid4().hex},
            headers={"Cookie": cookie},
        )
        assert response.status_code == 422
    for path in ("/static/host.html", "/static/player.html", "/static//host.html/"):
        assert client.get(path).status_code == 404


def test_offline_static_assets_and_security_headers(backend):
    _, client, _ = backend
    for path in [
        "/",
        "/host",
        "/static/style.css",
        "/static/player.js",
        "/static/host.js",
        "/static/common.js",
    ]:
        response = client.get(path)
        assert response.status_code == 200
        assert "frame-ancestors 'none'" in response.headers["content-security-policy"]
        assert response.headers["cache-control"] == "no-store"
        assert "https://fonts" not in response.text and "cdn." not in response.text


def test_dealer_can_run_complete_hand_and_pass_control_without_host(backend):
    create(backend)
    alice, alice_id = join(backend, "Alice")
    bob, bob_id = join(backend, "Bob")
    cookies = {alice_id: alice, bob_id: bob}
    assert command(backend, "start_hand", cookie=bob, host=False).status_code == 403
    assert command(backend, "start_hand", cookie=alice, host=False).status_code == 200
    for _ in range(30):
        current = get_state(backend)["state"]
        if current["cards_pending"]:
            assert command(backend, "confirm_deal", cookie=bob, host=False).status_code == 403
            assert command(backend, "confirm_deal", cookie=alice, host=False).status_code == 200
        elif current["phase"] == "showdown":
            break
        else:
            actions = current["actor_actions"]
            assert (
                command(
                    backend,
                    "act",
                    {"action": "check" if actions["check"] else "call"},
                    cookie=cookies[current["actor"]],
                    host=False,
                ).status_code
                == 200
            )
    else:
        pytest.fail("Dealer-led hand failed to reach showdown")
    _, client, _ = backend
    winners = {"0": [alice_id, bob_id]}
    payload = {"revision": get_state(backend)["revision"], "winners": winners}
    assert (
        client.post("/api/preview?host=false", headers={"Cookie": bob}, json=payload).status_code
        == 403
    )
    preview = client.post("/api/preview?host=false", headers={"Cookie": alice}, json=payload)
    assert preview.status_code == 200
    assert preview.json()["awards"] == {bob_id: 10, alice_id: 10}
    before = get_state(backend)
    assert (
        command(
            backend, "payout", {"winners": winners, "confirmed": True}, cookie=bob, host=False
        ).status_code
        == 403
    )
    assert get_state(backend) == before
    assert (
        command(backend, "payout", {"winners": winners}, cookie=alice, host=False).status_code
        == 422
    )
    assert (
        command(
            backend, "payout", {"winners": winners, "confirmed": True}, cookie=alice, host=False
        ).status_code
        == 200
    )
    assert get_state(backend, alice, host=False)["player"]["dealer_task"] is None
    assert get_state(backend, bob, host=False)["player"]["dealer_task"]["kind"] == "start"
    assert command(backend, "start_hand", cookie=alice, host=False).status_code == 403
    assert command(backend, "start_hand", cookie=bob, host=False).status_code == 200
    assert get_state(backend)["state"]["dealer"] == bob_id


def test_dealer_card_confirmations_are_revision_checked_and_idempotent(backend):
    create(backend)
    alice, _ = join(backend, "Alice")
    join(backend, "Bob")
    command(backend, "start_hand", cookie=alice, host=False)
    before = get_state(backend)
    assert command(backend, "act", {"action": "call"}, cookie=alice, host=False).status_code == 422
    assert get_state(backend) == before
    revision, request_id = before["revision"], uuid4().hex
    for _ in range(2):
        assert (
            command(
                backend,
                "confirm_deal",
                cookie=alice,
                host=False,
                revision=revision,
                request_id=request_id,
            ).status_code
            == 200
        )
    assert get_state(backend)["revision"] == revision + 1
    assert get_state(backend)["state"]["phase"] == "preflop"
    assert (
        command(backend, "confirm_deal", cookie=alice, host=False, revision=revision).status_code
        == 409
    )
    assert command(backend, "confirm_deal", cookie=alice, host=False).status_code == 422


def test_dealer_pause_privacy_and_admin_permissions(backend):
    create(backend)
    alice, _ = join(backend, "Alice")
    bob, _ = join(backend, "Bob")
    command(backend, "start_hand", cookie=alice, host=False)
    for name in [
        "set_blinds",
        "stack",
        "pause",
        "end",
        "undo_action",
        "seat",
        "select_dealer",
        "recover_player",
        "resume_saved",
        "new_game",
    ]:
        assert command(backend, name, cookie=alice, host=False).status_code == 403
    assert get_state(backend, bob, host=False)["player"]["dealer_task"] is None
    assert "Alice" not in json.dumps(get_state(backend, bob, host=False))
    command(backend, "pause", {"value": True})
    assert get_state(backend, alice, host=False)["player"]["dealer_task"] is None
    assert command(backend, "confirm_deal", cookie=alice, host=False).status_code == 403
    command(backend, "pause", {"value": False})
    assert get_state(backend)["state"]["cards_pending"] == "hole"
    assert command(backend, "confirm_deal", cookie=alice, host=False).status_code == 200


def test_pending_deal_persists_through_restart_and_needs_host_resume(tmp_path):
    database = tmp_path / "dealer-restart.sqlite3"
    app = create_app(database)
    with TestClient(app, base_url="http://127.0.0.1") as client:
        client.get("/host")
        backend = app, client, f"table_host={client.cookies['table_host']}"
        create(backend)
        alice, _ = join(backend, "Alice")
        join(backend, "Bob")
        command(backend, "start_hand", cookie=alice, host=False)
    resumed = create_app(database)
    with TestClient(resumed, base_url="http://127.0.0.1") as client:
        client.get("/host")
        backend = resumed, client, f"table_host={client.cookies['table_host']}"
        assert get_state(backend, alice, host=False)["player"]["dealer_task"] is None
        assert command(backend, "confirm_deal", cookie=alice, host=False).status_code == 409
        assert command(backend, "resume_saved").status_code == 200
        assert get_state(backend)["state"]["cards_pending"] == "hole"
        assert command(backend, "confirm_deal", cookie=alice, host=False).status_code == 200
