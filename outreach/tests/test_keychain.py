import os

import pytest

from hunter_outreach import keychain


def test_a_gmail_token_round_trips_through_the_keychain_under_its_address(memory_keyring):
    tokens = keychain.Tokens("Sam@Owner.example")
    assert tokens.load() is None
    tokens.save({"refresh_token": "r1"})
    assert keychain.Tokens("sam@owner.example").load() == {"refresh_token": "r1"}
    assert ("hunter-outreach", "gmail-token:sam@owner.example") in memory_keyring.items


def test_a_key_is_read_from_a_file_and_never_echoed(tmp_path):
    key = tmp_path / "serper.txt"
    key.write_text("abc123\n")
    out = keychain.save_key("serper_api_key", str(key))
    assert out["saved"] == "SERPER_API_KEY" and "abc123" not in str(out)
    assert keychain.keys() == {"SERPER_API_KEY": "abc123"}
    assert keychain.env().serper_api_key == "abc123"


@pytest.mark.parametrize("name, text, problem", [
    ("OPENAI_API_KEY", "x", "not a key Hunter uses"),
    ("SERPER_API_KEY", "one\ntwo", "on one line"),
    ("SERPER_API_KEY", "", "on one line"),
])
def test_a_key_that_is_not_one_hunter_uses_or_not_one_line_is_refused(tmp_path, name, text, problem):
    key = tmp_path / "key.txt"
    key.write_text(text)
    with pytest.raises(ValueError, match=problem):
        keychain.save_key(name, str(key))


def test_keys_reach_this_process_environment_only_when_asked(tmp_path, monkeypatch):
    monkeypatch.delenv("REOON_API_KEY", raising=False)
    key = tmp_path / "reoon.txt"
    key.write_text("r-key")
    keychain.save_key("REOON_API_KEY", str(key))
    assert "REOON_API_KEY" not in os.environ
    keychain.export_keys()
    assert os.environ["REOON_API_KEY"] == "r-key"
    monkeypatch.delenv("REOON_API_KEY")


def test_the_gmail_client_reaches_sellbird_s_env_settings():
    keychain.put("gmail-client", '{"client_id": "cid", "client_secret": "cs"}')
    env = keychain.env()
    assert (env.gmail_client_id, env.gmail_client_secret) == ("cid", "cs")
