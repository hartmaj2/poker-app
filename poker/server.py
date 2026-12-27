"""HTTP, authenticated WebSockets and serialized, durable commands."""

import asyncio
import contextlib
import io
import json
import logging
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

import qrcode
import qrcode.image.svg
from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from poker.engine import BETWEEN_HANDS, Engine
from poker.models import Phase, RuleError
from poker.storage import Store, digest

STATIC = Path(__file__).resolve().parent.parent / "static"
TEMPLATES = Path(__file__).resolve().parent.parent / "templates"
LOOPBACKS = {"127.0.0.1", "::1", "localhost", "testclient"}


@dataclass(eq=False)
class Peer:
    socket: WebSocket
    role: str
    player_id: str | None
    token: str | None


class Table:
    def __init__(self, database: str | Path, player_url: str):
        self.store = Store(database)
        saved = self.store.load()
        self.revision = saved[0] if saved else 0
        self.created = bool(saved)
        self.engine = Engine.restore(saved[1]) if saved else Engine()
        self.recovery_required = bool(saved) and self.engine.state.phase != Phase.ENDED
        self.player_url = player_url
        self.lock = asyncio.Lock()
        self.peers: set[Peer] = set()

    def view(self, role: str, player_id: str | None = None) -> dict:
        result = {
            "revision": self.revision,
            "created": self.created,
            "recovery_required": self.recovery_required,
        }
        if role == "host":
            state = self.engine.host_view()
            for player in state["players"]:
                player["connected"] = any(
                    p.player_id == player["id"] and self.valid_peer(p) for p in self.peers
                )
            result.update(state=state, player_url=self.player_url)
        elif role == "player" and player_id in {p.id for p in self.engine.state.players}:
            state = self.engine.player_view(player_id)
            if self.recovery_required:
                state.update(actions={}, dealer_task=None, status="Waiting for host to resume")
            result["player"] = state
        else:
            result.update(
                config=self.engine.state.to_dict()["config"],
                ended=self.engine.state.phase == Phase.ENDED,
            )
        return result

    def valid_peer(self, peer: Peer) -> bool:
        return self.store.authenticate(peer.token, peer.role) == (
            "host" if peer.role == "host" else peer.player_id
        )

    async def broadcast(self) -> None:
        async def send(peer: Peer) -> None:
            try:
                if peer.role != "public" and not self.valid_peer(peer):
                    await peer.socket.close(code=4401)
                    self.peers.discard(peer)
                    return
                await asyncio.wait_for(
                    peer.socket.send_json(
                        {"type": "state", **self.view(peer.role, peer.player_id)}
                    ),
                    timeout=2,
                )
            except (RuntimeError, WebSocketDisconnect, OSError, TimeoutError):
                self.peers.discard(peer)

        await asyncio.gather(*(send(peer) for peer in list(self.peers)))

    async def command(self, role: str, player_id: str | None, payload: dict) -> dict:
        if not isinstance(payload, dict):
            raise HTTPException(422, "Expected a command object.")
        request_id = payload.get("request_id")
        if not isinstance(request_id, str) or not 8 <= len(request_id) <= 100:
            raise HTTPException(422, "A unique request_id is required.")
        fingerprint = digest(json.dumps(payload, sort_keys=True))
        principal = "host" if role == "host" else f"player:{player_id}"
        async with self.lock:
            previous = self.store.receipt(principal, request_id)
            if previous:
                if previous != fingerprint:
                    raise HTTPException(409, "Request ID was already used for a different action.")
                return {"duplicate": True, **self.view(role, player_id)}
            if type(payload.get("revision")) is not int or payload["revision"] != self.revision:
                raise HTTPException(409, "The table has changed. Synchronizing; try again.")
            command = payload.get("command")
            if not isinstance(command, str):
                raise HTTPException(422, "A command name is required.")
            args = payload.get("args", {})
            if not isinstance(args, dict):
                raise HTTPException(422, "Invalid command arguments.")
            if role == "player":
                if command == "act":
                    args = {**args, "player_id": player_id}
                elif command in {"start_hand", "confirm_deal", "payout"}:
                    try:
                        self.engine.require_dealer(player_id)
                    except RuleError as exc:
                        raise HTTPException(403, str(exc)) from exc
                else:
                    raise HTTPException(403, "Host authorization is required.")
            elif role != "host":
                raise HTTPException(401, "Join the table first.")
            if self.recovery_required and command not in {"resume_saved", "new_game"}:
                raise HTTPException(409, "The host must resume the saved game first.")
            trial = Engine.restore(self.engine.export())
            created, recovery = self.created, self.recovery_required
            result: dict = {}
            try:
                with self.store.db:
                    if command == "new_game":
                        if self.created and args.get("confirmed") is not True:
                            raise RuleError("Confirm replacing the saved game.")
                        if self.created and self.engine.state.phase not in (
                            *BETWEEN_HANDS,
                            Phase.ENDED,
                        ):
                            raise RuleError("Finish the current hand before starting a new game.")
                        trial = Engine()
                        trial.execute("configure", config=args.get("config", {}))
                        self.store.db.execute("DELETE FROM sessions WHERE role='player'")
                        self.store.db.execute("DELETE FROM recovery")
                        created, recovery = True, False
                    elif command == "resume_saved":
                        if not self.recovery_required:
                            raise RuleError("There is no saved game waiting to resume.")
                        recovery = False
                        trial.log("Host resumes saved game after server restart")
                        if trial.state.awaiting_deal and not trial.state.paused:
                            trial.finish_round()
                    elif not created:
                        raise RuleError("Create a game first.")
                    elif command == "recover_player":
                        if args.get("confirmed") is not True:
                            raise RuleError("Confirm issuing a replacement player session.")
                        player = trial.player(args.get("player_id"))
                        token = self.store.recovery_link(player.id)
                        result["recovery_url"] = f"{self.player_url}#recover={token}"
                        trial.log(f"Host issues session recovery for {player.name}")
                    else:
                        if (
                            command in {"remove", "stack"}
                            and args.pop("confirmed", None) is not True
                        ):
                            raise RuleError("Confirm this administrative chip change.")
                        trial.execute(command, **args)
                    trial.check_invariants()
                    self.store.save(self.revision + 1, trial.export())
                    self.store.record(principal, request_id, fingerprint)
            except (RuleError, TypeError, KeyError) as exc:
                raise HTTPException(422, str(exc)) from exc
            self.engine, self.created, self.recovery_required = trial, created, recovery
            self.revision += 1
            await self.broadcast()
            return {**result, **self.view(role, player_id)}


def is_local(connection: Request | WebSocket) -> bool:
    host = urlsplit(f"http://{connection.headers.get('host', '')}").hostname
    return bool(connection.client and connection.client.host in LOOPBACKS and host in LOOPBACKS)


def check_origin(connection: Request | WebSocket) -> None:
    origin = connection.headers.get("origin")
    expected = (
        f"{connection.url.scheme.replace('ws', 'http')}://{connection.headers.get('host', '')}"
    )
    if origin and origin != expected:
        raise HTTPException(403, "Cross-origin requests are forbidden.")
    if connection.headers.get("sec-fetch-site") == "cross-site":
        raise HTTPException(403, "Cross-site requests are forbidden.")


def create_app(
    database: str | Path = "data/table.sqlite3", player_url: str = "http://127.0.0.1:8000/"
) -> FastAPI:
    table = Table(database, player_url)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        yield
        for peer in list(table.peers):
            with contextlib.suppress(Exception):
                await peer.socket.close(code=1001)
        table.store.close()

    app = FastAPI(title="Table / local poker", docs_url=None, redoc_url=None, lifespan=lifespan)
    app.state.table = table

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers.update(
            {
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
                "Referrer-Policy": "no-referrer",
                "X-Frame-Options": "DENY",
                "Content-Security-Policy": "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
            }
        )
        return response

    def identity(connection: Request | WebSocket, host: bool = False) -> tuple[str, str | None]:
        if host:
            if not is_local(connection) or not table.store.authenticate(
                connection.cookies.get("table_host"), "host"
            ):
                raise HTTPException(
                    403, "Open the host dashboard on this computer using 127.0.0.1."
                )
            return "host", None
        player_id = table.store.authenticate(connection.cookies.get("table_player"), "player")
        if not player_id or player_id not in {p.id for p in table.engine.state.players}:
            return "public", None
        return "player", player_id

    @app.get("/")
    async def player_page():
        return FileResponse(TEMPLATES / "player.html")

    @app.get("/host")
    async def host_page(request: Request):
        check_origin(request)
        if not is_local(request):
            raise HTTPException(
                403, "Host dashboard is available only on the hosting computer at 127.0.0.1."
            )
        response = FileResponse(TEMPLATES / "host.html")
        if not table.store.authenticate(request.cookies.get("table_host"), "host"):
            with table.store.db:
                token = table.store.issue_session("host")
            response.set_cookie(
                "table_host", token, httponly=True, samesite="strict", max_age=30 * 86400
            )
        return response

    @app.get("/api/state")
    async def state(request: Request, host: bool = False):
        role, pid = identity(request, host)
        return table.view(role, pid)

    @app.get("/api/qr.svg")
    async def qr(request: Request):
        identity(request, True)
        output = io.BytesIO()
        qrcode.make(table.player_url, image_factory=qrcode.image.svg.SvgPathImage, border=3).save(
            output
        )
        return Response(output.getvalue(), media_type="image/svg+xml")

    @app.post("/api/join")
    async def join(request: Request):
        check_origin(request)
        data = await read_json(request)
        async with table.lock:
            if not table.created or table.recovery_required:
                raise HTTPException(409, "Wait for the host to create or resume the game.")
            role, pid = identity(request)
            if role == "player":
                return table.view(role, pid)
            trial = Engine.restore(table.engine.export())
            try:
                pid = trial.execute("join", name=data.get("name"), stack=data.get("stack"))
            except (RuleError, TypeError) as exc:
                raise HTTPException(422, str(exc)) from exc
            with table.store.db:
                token = table.store.issue_session("player", pid)
                table.store.save(table.revision + 1, trial.export())
            table.engine = trial
            table.revision += 1
            await table.broadcast()
            response = JSONResponse(table.view("player", pid))
            response.set_cookie(
                "table_player", token, httponly=True, samesite="strict", max_age=365 * 86400
            )
            return response

    @app.post("/api/recover")
    async def recover(request: Request):
        check_origin(request)
        data = await read_json(request)
        token = data.get("token")
        if not isinstance(token, str) or len(token) > 100:
            raise HTTPException(422, "Invalid recovery link.")
        async with table.lock:
            with table.store.db:
                pid = table.store.redeem(token)
                if pid not in {p.id for p in table.engine.state.players}:
                    raise HTTPException(
                        403,
                        "Recovery link has expired or was already used. Ask the host for another.",
                    )
                credential = table.store.issue_session("player", pid)
            await table.broadcast()
            response = JSONResponse(table.view("player", pid))
            response.set_cookie(
                "table_player", credential, httponly=True, samesite="strict", max_age=365 * 86400
            )
            return response

    @app.post("/api/command")
    async def command(request: Request, host: bool = False):
        check_origin(request)
        role, pid = identity(request, host)
        if role == "public":
            raise HTTPException(401, "Join the table first.")
        return await table.command(role, pid, await read_json(request))

    @app.post("/api/preview")
    async def preview(request: Request, host: bool = True):
        check_origin(request)
        role, pid = identity(request, host)
        if role == "public":
            raise HTTPException(401, "Join the table first.")
        data = await read_json(request)
        async with table.lock:
            if table.recovery_required:
                raise HTTPException(409, "Wait for the host to resume the saved game.")
            if role == "player":
                try:
                    table.engine.require_dealer(pid)
                except RuleError as exc:
                    raise HTTPException(403, str(exc)) from exc
            if data.get("revision") != table.revision:
                raise HTTPException(409, "The table has changed. Select winners again.")
            try:
                return {
                    "awards": table.engine.preview_payout(data.get("winners")),
                    "pots": table.engine.payout_breakdown(data.get("winners")),
                    "revision": table.revision,
                }
            except (RuleError, TypeError) as exc:
                raise HTTPException(422, str(exc)) from exc

    @app.websocket("/ws")
    async def websocket(socket: WebSocket):
        try:
            check_origin(socket)
            role, pid = identity(socket, socket.query_params.get("host") == "true")
        except HTTPException:
            await socket.close(code=4403)
            return
        token = socket.cookies.get("table_host" if role == "host" else "table_player")
        peer = Peer(socket, role, pid, token)
        await socket.accept()
        async with table.lock:
            table.peers.add(peer)
            await table.broadcast()
        try:
            while True:
                data = await socket.receive_json()
                if not isinstance(data, dict):
                    await socket.send_json({"type": "error", "detail": "Expected an object."})
                elif data.get("type") == "ping":
                    if role != "public" and not table.valid_peer(peer):
                        break
                    await socket.send_json({"type": "pong"})
                else:
                    try:
                        if not table.valid_peer(peer) or role == "public":
                            raise HTTPException(401, "Session has expired.")
                        result = await table.command(role, pid, data)
                        await socket.send_json(
                            {"type": "ack", "request_id": data.get("request_id"), **result}
                        )
                    except HTTPException as exc:
                        await socket.send_json(
                            {
                                "type": "error",
                                "detail": exc.detail,
                                "request_id": data.get("request_id"),
                            }
                        )
        except (WebSocketDisconnect, RuntimeError, OSError, ValueError):
            pass
        except Exception:
            logging.exception("WebSocket failure")
        finally:
            async with table.lock:
                table.peers.discard(peer)
                await table.broadcast()

    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    return app


async def read_json(request: Request) -> dict:
    if "application/json" not in request.headers.get("content-type", ""):
        raise HTTPException(415, "Use application/json.")
    body = await request.body()
    if len(body) > 16_384:
        raise HTTPException(413, "Request is too large.")
    try:
        data = json.loads(body)
    except (ValueError, UnicodeDecodeError) as exc:
        raise HTTPException(422, "Invalid JSON.") from exc
    if not isinstance(data, dict):
        raise HTTPException(422, "Expected a JSON object.")
    return data
