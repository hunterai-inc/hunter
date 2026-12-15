import inspect
import json
import os
import subprocess
import sys
from importlib.metadata import distribution, version
from operator import attrgetter
from pathlib import Path

import pytest

from hunter import store
from hunter_outreach import sb

# Every Sellbird function Hunter calls, with the parameters Hunter relies on, at the pinned commit.
EXPECTED = {
    "find_email": ["first_name", "last_name", "domain", "verify", "env", "state", "known_emails", "default_pattern", "other_people"],
    "verify_published_address": ["email", "env"],
    "site_email_evidence": ["addresses", "people", "domain"],
    "run_discovery": ["state", "config", "provider_key", "queries", "max_spend", "dry_run"],
    "build_queries": ["config", "cities", "depth", "limit", "preset"],
    "estimate_cost": ["provider_key", "queries"],
    "provider_menu": ["env"],
    "find_people": ["pages", "domain", "site_name"],
    "emails_on_page": ["html"],
    "site_name_from_html": ["html", "domain"],
    "GmailProvider": ["config", "env", "transport", "identity", "tokens"],
    "GmailProvider.send_email": ["self", "to_email", "subject", "body", "thread_ref", "in_reply_to", "headers"],
    "GmailProvider.get_replies": ["self", "limit"],
    "GmailProvider.confirm_read": ["self"],
    "GmailProvider._request": ["self", "method", "path", "sending", "not_found", "kwargs"],
    "run_auth_flow": ["client_id", "client_secret", "save", "expected_address"],
    "in_window": ["at", "zone", "window"],
    "zone_for": ["location", "country", "point"],
    "pre_send_check": ["to_email", "subject", "body", "prospect", "allow_risky", "kind", "postal_address", "do_not_contact"],
    "do_not_contact_match": ["to_email", "entries"],
    "style_problems": ["subject", "body", "kind", "step", "names", "shape", "last"],
    "opt_out_reason": ["their_text", "own_words"],
    "strip_quoted_reply": ["body"],
    "WarmupConfig.daily_cap": ["self", "ceiling", "today"],
    "deliverability.check_mx": ["domain"],
    "deliverability.check_spf": ["domain"],
    "deliverability.check_dmarc": ["domain"],
    "deliverability.check_dkim": ["domain", "selector"],
    "deliverability.check_domain_age": ["domain"],
    "deliverability.check_domain_blocklists": ["domain"],
    "deliverability.how_to_fix": ["check", "domain"],
    "seed_signal_catalog": ["state"],
}

STATE_METHODS = [
    "init_db", "add_company", "get_company", "get_company_by_domain", "add_prospect", "get_prospect",
    "get_prospect_by_email", "update_prospect_status", "update_prospect_email", "add_outbox_item", "get_outbox",
    "claim_outbox_item", "update_outbox_item", "cancel_pending_outbox_for_prospect", "find_outbox_by_message_id",
    "count_outbox_sent", "count_outbox_sent_today", "is_reply_processed", "mark_reply_processed", "add_conversation",
    "get_setting", "set_setting", "delete_setting", "increment_setting", "add_suppression", "is_suppressed",
    "set_signal_status", "confirmed_signal_codes", "log_action",
]


@pytest.mark.parametrize("name, params", EXPECTED.items())
def test_the_pinned_sellbird_still_has_each_function_hunter_calls(name, params):
    assert list(inspect.signature(attrgetter(name)(sb)).parameters) == params


@pytest.mark.parametrize("method", STATE_METHODS)
def test_the_state_manager_still_has_each_method_hunter_calls(method):
    assert inspect.iscoroutinefunction(getattr(sb.StateManager, method))


def test_the_installed_sellbird_is_the_pinned_commit():
    direct = json.loads(distribution("sellbird").read_text("direct_url.json"))
    assert direct["vcs_info"]["commit_id"] == sb.PIN
    assert version("sellbird") == sb.VERSION


def test_sellbird_s_own_folder_is_one_of_hunter_s_never_the_user_default():
    from sellbird import paths

    assert paths.PROJECT_ROOT == Path(os.environ["SELLBIRD_HOME"]).resolve()
    assert "Application Support/sellbird" not in str(paths.PROJECT_ROOT)


async def test_the_outreach_records_live_in_the_workspace_folder(con):
    st = await sb.state()
    await st.set_setting("probe", "1")
    assert sb.db_path() == store.workspace_dir() / "outreach" / "data" / "sellbird.db"
    assert sb.db_path().is_file()
    assert sb.rows("SELECT value FROM settings WHERE key='probe'") == [{"value": "1"}]


def test_a_read_of_records_that_do_not_exist_yet_is_empty_and_creates_nothing(con):
    assert sb.rows("SELECT * FROM outbox") == []
    assert not sb.db_path().exists()


def test_importing_the_adapter_adds_no_logging_handler():
    code = "import logging; n = len(logging.root.handlers); import hunter_outreach.sb; assert len(logging.root.handlers) == n"
    subprocess.run([sys.executable, "-c", code], check=True)


async def test_thread_senders_reads_each_from_address_through_the_provider_s_own_request():
    from types import SimpleNamespace

    import httpx

    seen = []

    def google(request):
        seen.append(request)
        if request.url.host == "oauth2.googleapis.com":
            return httpx.Response(200, json={"access_token": "a1", "expires_in": 3600})
        if request.url.path == "/gmail/v1/users/me/threads/t1":
            return httpx.Response(200, json={"id": "t1", "messages": [
                {"id": "g1", "payload": {"headers": [{"name": "From", "value": "Sam Rivera <Sam@Owner.example>"}]}},
                {"id": "g2", "payload": {"headers": [{"name": "from", "value": "ana@lakeview.example"}]}}]})
        return httpx.Response(404)

    tokens = SimpleNamespace(load=lambda: {"refresh_token": "r1"}, save=lambda data: None)
    gmail = sb.GmailProvider(SimpleNamespace(), SimpleNamespace(gmail_client_id="cid", gmail_client_secret="cs"),
                             httpx.MockTransport(google), identity=sb.MailIdentity(address="sam@owner.example", display_name="Sam Rivera"),
                             tokens=tokens)
    assert await sb.thread_senders(gmail, "t1") == ["sam@owner.example", "ana@lakeview.example"]
    assert seen[-1].url.params["format"] == "metadata" and seen[-1].url.params["metadataHeaders"] == "From"
    with pytest.raises(RuntimeError):
        await sb.thread_senders(gmail, "gone")
