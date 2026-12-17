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


UNAVAILABLE = ("This computer has no keychain Hunter can use, so Gmail can't be connected and no keys can be saved here. "
               "Nothing will send from this computer. Use a Mac, or a computer with a desktop keychain such as "
               "GNOME Keyring or KWallet.")
_ERRORS = (keyring.errors.KeyringError, keyring.errors.InitError, keyring.errors.NoKeyringError)


class Unavailable(ValueError):
    """The computer has no usable keychain. The message is plain words for the owner."""

    def __init__(self):
        super().__init__(UNAVAILABLE)


def available() -> bool:
    """True when the keychain can be read. A computer with no keychain, or a locked one, counts as unavailable."""
    try:
        keyring.get_password(SERVICE, "availability-check")
        return True
    except _ERRORS:
        return False


def get(name: str) -> str | None:
    try:
        return keyring.get_password(SERVICE, name)
    except _ERRORS:
        return None


def put(name: str, value: str) -> None:
    try:
        keyring.set_password(SERVICE, name, value)
    except _ERRORS:
        raise Unavailable() from None


def forget(name: str) -> None:
    try:
        keyring.delete_password(SERVICE, name)
    except _ERRORS:
        pass  # PasswordDeleteError is a KeyringError: nothing stored, or no keychain, so nothing to forget


class Secret:
    """One JSON secret in the keychain under a fixed name: a sign-in token or a mailbox password."""

    def __init__(self, name: str):
        self.name = name

    def load(self) -> dict | None:
        raw = get(self.name)
        try:
            return json.loads(raw) if raw else None
        except ValueError:
            return None

    def save(self, data: dict) -> None:
        put(self.name, json.dumps(data))

    def forget(self) -> None:
        forget(self.name)


class Tokens(Secret):
    """Sellbird's token source for one Gmail address, kept in the keychain."""

    def __init__(self, address: str):
        super().__init__(f"gmail-token:{address.strip().lower()}")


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
