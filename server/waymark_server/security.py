"""Tokens, codes, PKCE, encryption and a small rate limiter."""
import base64
import hashlib
import os
import secrets
import threading
import time
from collections import defaultdict, deque

from cryptography.fernet import Fernet, InvalidToken

# No 0/O, 1/I/L: easy to read on a phone and type in game.
CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
CODE_PREFIX = "WMF"


def new_token(prefix):
    return f"{prefix}_{secrets.token_urlsafe(32)}"


def sha256(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def new_id(n=16):
    return secrets.token_urlsafe(n)


def new_link_code():
    body = "".join(secrets.choice(CODE_ALPHABET) for _ in range(6))
    return f"{CODE_PREFIX}-{body}"


def normalize_code(raw):
    """'wmf-7k3q9p', 'WMF7K3Q9P' and '7K3Q9P' all become 'WMF7K3Q9P'."""
    s = "".join(ch for ch in (raw or "").upper() if ch.isalnum())
    if len(s) == 6:
        s = CODE_PREFIX + s
    return s


def pkce_matches(verifier, challenge):
    if not verifier or not challenge or not (43 <= len(verifier) <= 128):
        return False
    digest = hashlib.sha256(verifier.encode("ascii", "ignore")).digest()
    calc = base64.urlsafe_b64encode(digest).rstrip(b"=").decode()
    return secrets.compare_digest(calc, challenge)


class Box:
    """Encrypts secrets at rest (Blizzard access tokens)."""

    def __init__(self, key):
        self.f = Fernet(key.encode() if isinstance(key, str) else key)

    def seal(self, text):
        return self.f.encrypt(text.encode()).decode()

    def open(self, blob):
        try:
            return self.f.decrypt(blob.encode()).decode()
        except (InvalidToken, ValueError):
            return None


def load_or_create_key(configured, data_dir):
    if configured:
        return configured
    path = os.path.join(data_dir, "secret.key")
    if os.path.exists(path):
        with open(path) as f:
            return f.read().strip()
    key = Fernet.generate_key().decode()
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(key)
    return key


class RateLimiter:
    """In-memory sliding window per (bucket, client). Enough for one server."""

    def __init__(self):
        self.hits = defaultdict(deque)
        self.lock = threading.Lock()

    def allow(self, bucket, client, limit, per_seconds, now=None):
        now = now or time.monotonic()
        key = (bucket, client)
        with self.lock:
            q = self.hits[key]
            while q and q[0] <= now - per_seconds:
                q.popleft()
            if len(q) >= limit:
                return False
            q.append(now)
            if len(self.hits) > 50_000:  # keep memory bounded
                for k in [k for k, v in self.hits.items() if not v][:10_000]:
                    del self.hits[k]
            return True
