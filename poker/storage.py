"""SQLite transactions persist snapshots, undo, sessions and request receipts."""

import hashlib
import json
import secrets
import sqlite3
import time
from pathlib import Path


def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class Store:
    def __init__(self, path: str | Path):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS game (
                id INTEGER PRIMARY KEY CHECK(id=1),
                revision INTEGER NOT NULL, payload TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS sessions (
                token_hash TEXT PRIMARY KEY, role TEXT NOT NULL,
                player_id TEXT, created REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS receipts (
                principal TEXT NOT NULL, request_id TEXT NOT NULL,
                fingerprint TEXT NOT NULL, PRIMARY KEY(principal, request_id)
            );
            CREATE TABLE IF NOT EXISTS recovery (
                token_hash TEXT PRIMARY KEY, player_id TEXT NOT NULL,
                expires REAL NOT NULL
            );
        """)
        self.db.commit()

    def load(self) -> tuple[int, dict] | None:
        row = self.db.execute("SELECT revision,payload FROM game WHERE id=1").fetchone()
        return (row[0], json.loads(row[1])) if row else None

    def save(self, revision: int, payload: dict) -> None:
        self.db.execute(
            "INSERT OR REPLACE INTO game VALUES (1,?,?)", (revision, json.dumps(payload))
        )

    def issue_session(self, role: str, player_id: str | None = None) -> str:
        token = secrets.token_urlsafe(32)
        self.db.execute(
            "INSERT INTO sessions VALUES (?,?,?,?)", (digest(token), role, player_id, time.time())
        )
        return token

    def authenticate(self, token: str | None, role: str) -> str | None:
        if not token:
            return None
        row = self.db.execute(
            "SELECT player_id,created FROM sessions WHERE token_hash=? AND role=?",
            (digest(token), role),
        ).fetchone()
        if row and (role == "player" or time.time() - row[1] < 30 * 86400):
            return row[0] if role == "player" else "host"
        return None

    def receipt(self, principal: str, request_id: str) -> str | None:
        row = self.db.execute(
            "SELECT fingerprint FROM receipts WHERE principal=? AND request_id=?",
            (principal, request_id),
        ).fetchone()
        return row[0] if row else None

    def record(self, principal: str, request_id: str, fingerprint: str) -> None:
        self.db.execute("INSERT INTO receipts VALUES (?,?,?)", (principal, request_id, fingerprint))

    def recovery_link(self, player_id: str) -> str:
        token = secrets.token_urlsafe(32)
        self.db.execute(
            "DELETE FROM recovery WHERE player_id=? OR expires<?", (player_id, time.time())
        )
        self.db.execute(
            "INSERT INTO recovery VALUES (?,?,?)", (digest(token), player_id, time.time() + 600)
        )
        return token

    def redeem(self, token: str) -> str | None:
        row = self.db.execute(
            "SELECT player_id FROM recovery WHERE token_hash=? AND expires>?",
            (digest(token), time.time()),
        ).fetchone()
        if not row:
            return None
        player_id = row[0]
        self.db.execute("DELETE FROM sessions WHERE player_id=?", (player_id,))
        self.db.execute("DELETE FROM recovery WHERE player_id=?", (player_id,))
        return player_id

    def close(self) -> None:
        self.db.close()
