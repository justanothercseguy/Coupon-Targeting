"""Shop owner accounts: sign up, sign in, and who owns which shop.

Kept deliberately small and standard-library only:
- Passwords are never stored. We keep a salted PBKDF2-SHA256 hash (200,000 rounds),
  and compare hashes in constant time.
- Signing in gives a random token (secrets.token_urlsafe). Only its SHA-256 is saved,
  so a copy of the accounts file can't be used to sign in. Tokens expire after 7 days.
- Everything lives in one JSON file under models/private/ (git-ignored). There are no
  default accounts or passwords: the first person to use the site creates one.

The scoring service checks the token on every shop request and only ever shows a
person their own shops plus the built-in example shops (see api/main.py).
"""
from __future__ import annotations

import hashlib
import hmac
import json
import re
import secrets
import threading
import time
from pathlib import Path

ROUNDS = 200_000
TOKEN_DAYS = 7
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{2,31}$")
MIN_PASSWORD = 8
MAX_FAILS, FAIL_WINDOW = 5, 15 * 60        # 5 wrong passwords -> that name is locked for 15 minutes
MAX_SIGNUPS_PER_HOUR = 30                  # slows down scripted sign-ups on a public address
_lock = threading.Lock()
_fails: dict[str, list[float]] = {}
_signups: list[float] = []


class AuthError(Exception):
    """Wrong name or password, a taken name, or a weak password (message is safe to show)."""


def _hash(password: str, salt: bytes) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ROUNDS).hex()


def _token_key(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class Accounts:
    def __init__(self, path: Path | str):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    # -- storage ------------------------------------------------------------------
    def _load(self) -> dict:
        if self.path.exists():
            return json.loads(self.path.read_text())
        return {"users": {}, "sessions": {}}

    def _save(self, data: dict) -> None:
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=1))
        tmp.replace(self.path)

    # -- accounts -----------------------------------------------------------------
    def sign_up(self, name: str, password: str) -> str:
        name = (name or "").strip().lower()
        if not NAME_RE.match(name):
            raise AuthError("Pick a user name of 3 to 32 letters, digits, dots, dashes or underscores.")
        if len(password or "") < MIN_PASSWORD:
            raise AuthError(f"Use a password of at least {MIN_PASSWORD} characters.")
        with _lock:
            now = time.time()
            _signups[:] = [t for t in _signups if now - t < 3600]
            if len(_signups) >= MAX_SIGNUPS_PER_HOUR:
                raise AuthError("Too many new accounts right now; try again in an hour.")
            data = self._load()
            if name in data["users"]:
                raise AuthError("That user name is taken.")
            salt = secrets.token_bytes(16)
            data["users"][name] = {"salt": salt.hex(), "hash": _hash(password, salt),
                                   "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
            self._save(data)
            _signups.append(now)
        return self.sign_in(name, password)

    def sign_in(self, name: str, password: str) -> str:
        name = (name or "").strip().lower()
        with _lock:
            now = time.time()
            recent = [t for t in _fails.get(name, []) if now - t < FAIL_WINDOW]
            _fails[name] = recent
            if len(recent) >= MAX_FAILS:
                raise AuthError("Too many wrong passwords; wait 15 minutes and try again.")
            data = self._load()
            user = data["users"].get(name)
            # Hash even for unknown names so timing doesn't reveal which names exist.
            salt = bytes.fromhex(user["salt"]) if user else b"\0" * 16
            ok = hmac.compare_digest(_hash(password or "", salt), user["hash"] if user else "0" * 64)
            if not (user and ok):
                _fails[name].append(now)
                raise AuthError("Wrong user name or password.")
            _fails.pop(name, None)
            token = secrets.token_urlsafe(32)
            now = time.time()
            data["sessions"] = {k: s for k, s in data["sessions"].items() if s["expires"] > now}
            data["sessions"][_token_key(token)] = {"user": name, "expires": now + TOKEN_DAYS * 86400}
            self._save(data)
        return token

    def user_for(self, token: str | None) -> str | None:
        if not token:
            return None
        s = self._load()["sessions"].get(_token_key(token))
        return s["user"] if s and s["expires"] > time.time() else None

    def sign_out(self, token: str) -> None:
        with _lock:
            data = self._load()
            data["sessions"].pop(_token_key(token), None)
            self._save(data)

    def count(self) -> int:
        return len(self._load()["users"])
