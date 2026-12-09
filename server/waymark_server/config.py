"""Settings come from environment variables (see deploy/.env.example)."""
import os
from dataclasses import dataclass, field


def _bool(name, default=False):
    v = os.environ.get(name)
    return default if v is None else v.strip().lower() in ("1", "true", "yes", "on")


@dataclass
class Settings:
    public_url: str = "http://localhost:8800"          # where players reach this server
    bnet_client_id: str = ""
    bnet_client_secret: str = ""
    default_region: str = "eu"                          # EU first
    data_dir: str = "./data"
    secret_key: str = ""                                # Fernet key; encrypts Blizzard tokens at rest
    app_redirects: list = field(default_factory=lambda: ["waymark://auth"])
    fake_blizzard: bool = False                         # local testing without Blizzard keys
    trust_proxy: bool = False                           # read client IP from X-Forwarded-For (behind Caddy)
    session_days: int = 30
    link_code_minutes: int = 30
    pair_minutes: int = 10
    battlenet_ttl_days: int = 30                        # Blizzard API terms 2.18: max 30 days
    inactive_days: int = 365                            # delete accounts unused this long
    account_cache_seconds: int = 600
    max_sync_bytes: int = 1_000_000
    background_jobs: bool = True

    @classmethod
    def from_env(cls):
        s = cls()
        s.public_url = os.environ.get("WAYMARK_PUBLIC_URL", s.public_url).rstrip("/")
        s.bnet_client_id = os.environ.get("BNET_CLIENT_ID", "")
        s.bnet_client_secret = os.environ.get("BNET_CLIENT_SECRET", "")
        s.default_region = os.environ.get("WAYMARK_DEFAULT_REGION", s.default_region).lower()
        s.data_dir = os.environ.get("WAYMARK_DATA_DIR", s.data_dir)
        s.secret_key = os.environ.get("WAYMARK_SECRET_KEY", "")
        extra = [u.strip() for u in os.environ.get("WAYMARK_APP_REDIRECTS", "").split(",") if u.strip()]
        if extra:
            s.app_redirects = extra
        s.fake_blizzard = _bool("WAYMARK_FAKE_BLIZZARD")
        s.trust_proxy = _bool("WAYMARK_TRUST_PROXY")
        s.inactive_days = int(os.environ.get("WAYMARK_INACTIVE_DAYS", s.inactive_days))
        return s
