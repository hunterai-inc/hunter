import json

import pytest

from hunter import actions, ingest


def approve(con, channels, team_domains=("lanternfly.example",)):
    shown = actions.preview(con, "set_slack_channels", inputs={"channels": channels, "team_domains": list(team_domains)})
    return shown, actions.run(con, shown["preview_id"], "chat")


def test_nothing_is_approved_until_the_owner_names_channels(crm):
    assert ingest.approved_slack(crm) is None


def test_the_preview_names_every_channel_and_says_dms_are_never_imported(crm):
    shown, done = approve(crm, [{"name": "ext-northwind", "account": "northwind.example", "since": "2026-01-01"},
                                {"name": "ext-blueharbor", "since": "2026-01-01"}, {"name": "deals", "since": "2026-01-01"}],
                          team_domains=())
    assert shown["will_happen"] == (
        "Hunter will import 3 Slack channels: ext-northwind (northwind.example), ext-blueharbor and deals, from 2026-01-01. "
        "Direct messages and group messages are never imported.")
    assert [c["name"] for c in ingest.approved_slack(crm)["channels"]] == ["ext-northwind", "ext-blueharbor", "deals"]
    assert done["dropped"] == []


@pytest.mark.parametrize("name, words", [
    ("mpdm-dana--sam-1", "group direct message"), ("D024BE91L", "not a plain Slack channel name"),
    ("#general", "not a plain Slack channel name"), ("", "not a plain Slack channel name")])
def test_a_direct_message_or_a_name_that_is_not_a_channel_is_refused(crm, name, words):
    with pytest.raises(ValueError, match=words):
        actions.preview(crm, "set_slack_channels", inputs={"channels": [{"name": name}]})


@pytest.mark.parametrize("entry, words", [
    ({"name": "ext-x", "account": "nowhere.example"}, "no account whose domain or name is exactly"),
    ({"name": "ext-x", "deal": "No such deal"}, "no deal named or numbered"),
    ({"name": "ext-x", "since": "soon"}, "is not a date")])
def test_an_account_deal_or_date_hunter_cannot_find_is_refused(crm, entry, words):
    with pytest.raises(ValueError, match=words):
        actions.preview(crm, "set_slack_channels", inputs={"channels": [entry]})


def test_a_new_list_replaces_the_old_and_a_dropped_channel_is_not_deleted(crm):
    approve(crm, ["ext-northwind", "deals"])
    shown, done = approve(crm, [{"name": "ext-northwind", "deal": "Northwind rollout"}])
    assert "deals is taken off the list; what was imported stays until you forget it." in shown["will_happen"]
    assert "People at lanternfly.example are your team, never the buyer." in shown["will_happen"]
    assert done["dropped"] == ["deals"] and "forget_source" in done["note"]
    assert ingest.approved_slack(crm) == {"channels": [{"name": "ext-northwind", "deal": "Northwind rollout"}],
                                          "team_domains": ["lanternfly.example"]}
