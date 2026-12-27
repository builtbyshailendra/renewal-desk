"""Settings, all from environment variables."""
from __future__ import annotations

import hashlib
import hmac
import os
from dataclasses import dataclass, field
from datetime import date, datetime
from zoneinfo import ZoneInfo


@dataclass(frozen=True)
class Settings:
    database_url: str = "postgresql://renewal:renewal@localhost:5432/renewal"
    secret: str = field(default="", repr=False)
    reader: str = "rules"  # "rules" keeps every contract inside the customer's network; "claude" and "both" call the Anthropic API
    mail_url: str = ""
    web: str = "web/dist"
    timezone: str = "UTC"  # whose midnight ends a deadline day
    # name:role:password, separated by commas. For demos and pilots; production signs people in through the customer's own provider.
    users: str = field(default="", repr=False)

    @classmethod
    def from_env(cls) -> Settings:
        env = os.environ
        settings = cls(env.get("DATABASE_URL", cls.database_url), env.get("SECRET", ""), env.get("READER", "rules"),
                       env.get("MAIL_URL", ""), env.get("WEB", cls.web), env.get("TIMEZONE", "UTC"), env.get("USERS", ""))
        if len(settings.secret) < 32:
            raise SystemExit("SECRET must be at least 32 characters")
        if settings.reader not in ("rules", "claude", "both"):
            raise SystemExit("READER must be rules, claude or both")
        return settings

    def today(self) -> date:
        return datetime.now(ZoneInfo(self.timezone)).date()

    def check_password(self, name: str, password: str) -> str | None:
        """The person's role, or None."""
        role_found = None
        for entry in filter(None, self.users.split(",")):
            known, role, secret = entry.strip().split(":", 2)
            same = hmac.compare_digest(hashlib.sha256(secret.encode()).digest(), hashlib.sha256(password.encode()).digest())
            if hmac.compare_digest(known.encode(), name.encode()) and same:
                role_found = role
        return role_found
