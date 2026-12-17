"""A computer with no usable keychain (a Linux runner, a server): Hunter says so plainly and nothing sends."""
import asyncio
import json
import os
import sys

import keyring
import keyring.backends.fail
import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from hunter_outreach import keychain, setup

SETTINGS = {"sender_name": "Sam Rivera", "address": "sam@owner.example",
            "postal_address": "12 Harbor Road, Springfield, IL 62701", "timezone": "America/Chicago"}


@pytest.fixture
def no_keychain():
    keyring.set_keyring(keyring.backends.fail.Keyring())


def test_reads_say_nothing_is_stored_instead_of_crashing(no_keychain, con):
    assert not keychain.available()
    assert keychain.get("gmail-client") is None and keychain.gmail_client() is None
    assert keychain.Tokens("sam@owner.example").load() is None
    assert keychain.keys() == {}
    keychain.forget("anything")
    assert not setup.connected(con, {"address": "sam@owner.example"})


def test_writes_refuse_in_plain_words(no_keychain, tmp_path):
    with pytest.raises(ValueError, match="no keychain Hunter can use"):
        keychain.put("x", "y")
    with pytest.raises(keychain.Unavailable):
        keychain.Tokens("sam@owner.example").save({"refresh_token": "r"})
    key = tmp_path / "k.txt"
    key.write_text("abc")
    with pytest.raises(ValueError, match="no keychain Hunter can use"):
        keychain.save_key("SERPER_API_KEY", str(key))


def test_a_keychain_that_errors_on_read_counts_as_unavailable(monkeypatch):
    def boom(*a):
        raise keyring.errors.KeyringError("locked")

    monkeypatch.setattr(keyring, "get_password", boom)
    assert not keychain.available() and keychain.get("x") is None


async def test_connect_gmail_refuses_before_opening_google(con, no_keychain, tmp_path):
    from conftest import save_settings

    save_settings(con)
    client = tmp_path / "client.json"
    client.write_text(json.dumps({"installed": {"client_id": "i", "client_secret": "s"}}))

    def never(*a, **k):
        raise AssertionError("Google's sign-in must not open")

    with pytest.raises(keychain.Unavailable):
        await setup.connect_gmail(con, str(client), auth=never)


async def test_status_says_why_gmail_cannot_connect(con, no_keychain):
    from conftest import save_settings
    from hunter_outreach import report

    save_settings(con)
    out = await report.status(con)
    assert "no keychain Hunter can use" in out["keychain"] and out["next"] == out["keychain"]
    assert out["setup"]["gmail"] is False


def test_the_stdio_server_survives_having_no_keychain(tmp_path):
    env = {k: v for k, v in os.environ.items() if k != "HUNTER_WORKSPACE"}
    env["PYTHON_KEYRING_BACKEND"] = "keyring.backends.fail.Keyring"

    async def scenario():
        params = StdioServerParameters(command=sys.executable, args=["-m", "hunter_outreach", "mcp"],
                                       env={**env, "HUNTER_HOME": str(tmp_path / "home"),
                                            "SELLBIRD_HOME": str(tmp_path / "sellbird")})
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                first = await session.call_tool("outreach_status", {})
                preview = await session.call_tool("outreach_preview",
                                                  {"action": "save_outreach_settings", "inputs": SETTINGS})
                await session.call_tool("outreach_run", {"preview_id": json.loads(preview.content[0].text)["preview_id"]})
                return first, await session.call_tool("outreach_status", {})

    first, after = asyncio.run(scenario())
    assert not first.is_error and "save_outreach_settings" in json.loads(first.content[0].text)["next"]
    body = json.loads(after.content[0].text)
    assert not after.is_error and "no keychain Hunter can use" in body["next"] and body["setup"]["gmail"] is False
