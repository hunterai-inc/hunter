"""Secrets in the operating system's keychain: the Gmail sign-in and any paid-provider keys.

Nothing here is ever written to a file in Hunter's folder or the repository.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import keyring
import keyring.errors

from . import sb

SERVICE = "hunter-outreach"
KEY_NAMES = (
    "SERPER_API_KEY", "TINYFISH_API_KEY", "DATAFORSEO_LOGIN", "DATAFORSEO_PASSWORD", "SCAVIO_API_KEY",
    "REOON_API_KEY", "ZEROBOUNCE_API_KEY", "HUNTER_API_KEY",
)
MAX_KEY = 300


def get(name: str) -> str | None:
    return keyring.get_password(SERVICE, name)


def put(name: str, value: str) -> None:
    keyring.set_password(SERVICE, name, value)


def forget(name: str) -> None:
    try:
        keyring.delete_password(SERVICE, name)
    except keyring.errors.PasswordDeleteError:
        pass


class Tokens:
    """Sellbird's token source for one Gmail address, kept in the keychain."""

    def __init__(self, address: str):
        self.name = f"gmail-token:{address.strip().lower()}"

    def load(self) -> dict | None:
        raw = get(self.name)
        return json.loads(raw) if raw else None

    def save(self, data: dict) -> None:
        put(self.name, json.dumps(data))


def gmail_client() -> dict | None:
    raw = get("gmail-client")
    return json.loads(raw) if raw else None


def save_key(name: str, key_file: str) -> dict:
    """Read a paid-provider key from a file the owner made, into the keychain. The key is never echoed."""
    name = name.strip().upper()
    if name not in KEY_NAMES:
        raise ValueError(f"'{name}' is not a key Hunter uses. Use one of: {', '.join(KEY_NAMES)}.")
    path = Path(key_file).expanduser()
    if not path.is_file():
        raise ValueError(f"There is no file at {path}.")
    value = path.read_text(encoding="utf-8", errors="replace").strip()
    if not value or "\n" in value or len(value) > MAX_KEY:
        raise ValueError("The file should hold the key alone, on one line.")
    put(f"key:{name}", value)
    return {"saved": name, "note": "The key is in this computer's keychain, not in Hunter's folder. You can delete the file now."}


def keys() -> dict[str, str]:
    return {name: value for name in KEY_NAMES if (value := get(f"key:{name}"))}


def env() -> sb.EnvConfig:
    """Sellbird's settings object for keys, built from the keychain, never from a .env file."""
    client = gmail_client() or {}
    return sb.EnvConfig(**{name.lower(): value for name, value in keys().items()},
                        gmail_client_id=client.get("client_id", ""), gmail_client_secret=client.get("client_secret", ""))


def export_keys() -> None:
    """Sellbird's discovery and email finder read some keys from the environment, so this process gets them."""
    os.environ.update(keys())
