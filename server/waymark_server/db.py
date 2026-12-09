"""SQLite storage. One file, WAL mode. Tokens are stored only as SHA-256 hashes;
Blizzard access tokens are encrypted (Fernet)."""
import json
import sqlite3
import threading
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    bnet_id TEXT UNIQUE NOT NULL,
    battletag TEXT,
    region TEXT NOT NULL,
    created_at INTEGER NOT NULL,
    last_seen_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS bnet_tokens (
    user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    enc_token TEXT NOT NULL,
    expires_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at INTEGER NOT NULL,
    expires_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS auth_states (
    state TEXT PRIMARY KEY,
    region TEXT NOT NULL,
    app_redirect TEXT NOT NULL,
    app_state TEXT,
    code_challenge TEXT NOT NULL,
    created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS auth_tickets (
    ticket_hash TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    code_challenge TEXT NOT NULL,
    new_account INTEGER NOT NULL,
    expires_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS link_codes (
    code TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at INTEGER NOT NULL,
    expires_at INTEGER NOT NULL,
    claimed_at INTEGER,
    device_id TEXT
);
CREATE TABLE IF NOT EXISTS devices (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    token_hash TEXT UNIQUE NOT NULL,
    name TEXT,
    method TEXT NOT NULL,
    uploader_version TEXT,
    created_at INTEGER NOT NULL,
    last_sync_at INTEGER
);
CREATE TABLE IF NOT EXISTS pairings (
    id TEXT PRIMARY KEY,
    poll_hash TEXT NOT NULL,
    confirm_code TEXT NOT NULL,
    device_name TEXT,
    uploader_version TEXT,
    status TEXT NOT NULL,
    user_id TEXT REFERENCES users(id) ON DELETE CASCADE,
    created_at INTEGER NOT NULL,
    expires_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS addon_characters (
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    char_key TEXT NOT NULL,
    device_id TEXT,
    name TEXT,
    level INTEGER,
    data TEXT NOT NULL,
    saved_at INTEGER,
    received_at INTEGER NOT NULL,
    PRIMARY KEY (user_id, char_key)
);
CREATE TABLE IF NOT EXISTS bnet_cache (
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    cache_key TEXT NOT NULL,
    body TEXT NOT NULL,
    fetched_at INTEGER NOT NULL,
    PRIMARY KEY (user_id, cache_key)
);
"""


class DB:
    def __init__(self, path):
        self.path = path
        self.lock = threading.RLock()
        self.conn = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        if path != ":memory:":
            self.conn.execute("PRAGMA journal_mode = WAL")
        self.conn.executescript(SCHEMA)

    def q(self, sql, args=()):
        with self.lock:
            return self.conn.execute(sql, args).fetchall()

    def one(self, sql, args=()):
        with self.lock:
            return self.conn.execute(sql, args).fetchone()

    def run(self, sql, args=()):
        with self.lock:
            return self.conn.execute(sql, args).rowcount

    def tx(self):
        """with db.tx(): ... runs the block in one transaction."""
        return _Tx(self)

    # ---- Battle.net cache (max 30 days, see purge) ----
    def cache_get(self, user_id, key):
        r = self.one("SELECT body, fetched_at FROM bnet_cache WHERE user_id=? AND cache_key=?", (user_id, key))
        return (json.loads(r["body"]), r["fetched_at"]) if r else (None, None)

    def cache_put(self, user_id, key, body):
        now = int(time.time())
        self.run("INSERT INTO bnet_cache(user_id, cache_key, body, fetched_at) VALUES (?,?,?,?) "
                 "ON CONFLICT(user_id, cache_key) DO UPDATE SET body=excluded.body, fetched_at=excluded.fetched_at",
                 (user_id, key, json.dumps(body), now))
        return now

    def cache_drop_prefix(self, user_id, prefix):
        self.run("DELETE FROM bnet_cache WHERE user_id=? AND substr(cache_key, 1, ?)=?", (user_id, len(prefix), prefix))

    def purge(self, now, battlenet_ttl_days=30, inactive_days=365):
        """Removes everything that has expired. Returns counts for the log."""
        out = {}
        with self.tx():
            out["auth_states"] = self.run("DELETE FROM auth_states WHERE created_at < ?", (now - 600,))
            out["auth_tickets"] = self.run("DELETE FROM auth_tickets WHERE expires_at < ?", (now,))
            out["sessions"] = self.run("DELETE FROM sessions WHERE expires_at < ?", (now,))
            out["link_codes"] = self.run("DELETE FROM link_codes WHERE expires_at < ? AND claimed_at IS NULL", (now,))
            out["claimed_codes"] = self.run("DELETE FROM link_codes WHERE claimed_at IS NOT NULL AND claimed_at < ?",
                                            (now - 86400,))
            out["pairings"] = self.run("DELETE FROM pairings WHERE expires_at < ?", (now - 3600,))
            out["bnet_tokens"] = self.run("DELETE FROM bnet_tokens WHERE expires_at < ?", (now,))
            out["bnet_cache"] = self.run("DELETE FROM bnet_cache WHERE fetched_at < ?",
                                         (now - battlenet_ttl_days * 86400,))
            out["inactive_users"] = self.run("DELETE FROM users WHERE last_seen_at < ?", (now - inactive_days * 86400,))
        return out


class _Tx:
    def __init__(self, db):
        self.db = db

    def __enter__(self):
        self.db.lock.acquire()
        self.db.conn.execute("BEGIN")
        return self.db

    def __exit__(self, exc_type, exc, tb):
        try:
            self.db.conn.execute("ROLLBACK" if exc_type else "COMMIT")
        finally:
            self.db.lock.release()
