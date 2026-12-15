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



DAY = 1767600000  # 2026-01-05 08:00 UTC


def msg(text, at, author=None, thread=None, channel="ext-northwind", channel_id="C01", **extra):
    """One message as Claude passes it from the owner's Slack connector."""
    record = {"channel": channel, "channel_id": channel_id, "ts": f"{DAY + at}.000100", "text": text, **extra}
    if author:
        record["author_email"] = author
    if thread is not None:
        record["thread_ts"] = f"{DAY + thread}.000100"
    return record


THREAD = [
    msg("We need this live before our Q3 peak, honestly.", 0, "dana@northwind.example", thread=0),
    msg("Understood. I'll send the rollout plan today.", 60, "sam@lanternfly.example", thread=0),
    msg("Our ops lead wants to see the driver app first.", 120, "lee@northwind.example", thread=0),
    msg("A friend of the team says hello.", 180, "pat@gmail.com", thread=0),
]


def thread_rows(con):
    return con.execute("SELECT o.id, o.name, o.props, s.text, s.payload, s.source_id FROM object o"
                       " JOIN source_record s ON s.id=json_extract(o.prop_source, '$.file')"
                       " WHERE o.type='interaction' AND s.kind='slack_thread' ORDER BY s.source_id").fetchall()


@pytest.fixture
def slack(crm):
    approve(crm, ["ext-northwind", "ext-blueharbor", "deals"])
    return crm


def test_slack_records_need_an_approved_channel_list(crm):
    with pytest.raises(ValueError, match="Name the Slack channels to import first."):
        ingest.import_records(crm, "slack_message", THREAD, "slack")


def test_a_thread_becomes_one_interaction_with_speaker_labels_and_no_names_in_its_title(slack):
    out = ingest.import_records(slack, "slack_message", THREAD, "whatever-claude-says")
    assert (out["source"], out["threads"], out["messages"], out["buyer_messages"]) == ("slack", 1, 4, 2)
    [row] = thread_rows(slack)
    assert row["source_id"] == f"C01/{DAY}.000100" and row["name"] == "#ext-northwind, 2026-01-05"
    assert row["text"] == (
        "[Dana Reyes, northwind.example] We need this live before our Q3 peak, honestly.\n"
        "[person 1] Understood. I'll send the rollout plan today.\n"
        "[someone at northwind.example] Our ops lead wants to see the driver app first.\n"
        "[person 2] A friend of the team says hello.")
    sides = [m["side"] for m in json.loads(row["payload"])["messages"]]
    assert sides == ["buyer", "unknown", "buyer", "unknown"]
    assert json.loads(row["props"])["kind"] == "slack_thread"


def test_emails_and_any_other_field_claude_passes_are_not_stored(slack):
    extra = [msg("Can we get a pilot in March?", 0, "lee@northwind.example", user_name="Lee Park", avatar="https://x.example/a.png",
                 user_id="U0LEE", title="Head of Ops")]
    ingest.import_records(slack, "slack_message", extra, "slack")
    stored = " ".join(str(v) for r in slack.execute("SELECT payload, text FROM source_record WHERE kind='slack_thread'") for v in r)
    for gone in ("lee@northwind.example", "Lee Park", "x.example", "U0LEE", "Head of Ops"):
        assert gone not in stored


def test_a_contact_known_only_by_email_is_labelled_by_domain_and_the_email_is_not_stored(slack):
    ingest.import_rows(slack, "deal", [{"_id": "d2", "name": "Harbor pilot", "contact_email": "ops@blueharbor.example"}], "hubspot")
    ingest.import_records(slack, "slack_message", [msg("Is the pilot still on for March?", 0, "ops@blueharbor.example")], "slack")
    [row] = thread_rows(slack)
    assert row["text"] == "[someone at blueharbor.example] Is the pilot still on for March?"
    assert "ops@blueharbor.example" not in row["payload"]


def test_lone_messages_on_one_day_make_one_interaction(slack):
    ingest.import_records(slack, "slack_message", [msg("First lone message today.", 0), msg("Second one.", 3600),
                                                   msg("Next day.", 86400)], "slack")
    assert [r["source_id"] for r in thread_rows(slack)] == ["C01/day/2026-01-05", "C01/day/2026-01-06"]


@pytest.mark.parametrize("record, where", [
    (msg("hi", 0, channel="dana-sam", channel_id="D024BE91L"), "direct messages"),
    (msg("hi", 0, channel="ext-northwind", channel_type="im"), "direct messages"),
    (msg("hi", 0, channel="mpdm-dana--sam-1", channel_id="G1"), "direct messages"),
    (msg("hi", 0, channel="random", channel_id="C09"), "random")])
def test_direct_messages_and_unapproved_channels_are_refused_and_counted(slack, record, where):
    out = ingest.import_records(slack, "slack_message", [record, THREAD[0]], "slack")
    assert out["refused_channel"] == {where: 1} and out["threads"] == 1
    assert [r["text"] for r in thread_rows(slack)] == ["[Dana Reyes, northwind.example] We need this live before our Q3 peak, honestly."]


def test_the_same_records_twice_change_nothing_and_an_edit_makes_the_thread_unread(slack):
    from hunter import facts

    ingest.import_records(slack, "slack_message", THREAD, "slack")
    assert ingest.import_records(slack, "slack_message", THREAD, "slack")["new_or_changed"] == 0
    thread = thread_rows(slack)[0]["id"]
    facts.record(slack, thread, [])
    assert thread not in [r["id"] for r in facts.unread(slack)]
    edited = [{**THREAD[2], "text": "Our ops lead wants to see the driver app and the pricing first."}]
    assert ingest.import_records(slack, "slack_message", edited, "slack")["new_or_changed"] == 1
    assert "the driver app and the pricing first" in thread_rows(slack)[0]["text"]
    assert thread in [r["id"] for r in facts.unread(slack)]


def test_messages_before_since_are_not_stored(crm):
    approve(crm, [{"name": "ext-northwind", "since": "2026-01-06"}])
    out = ingest.import_records(crm, "slack_message", [msg("Old news.", 0), msg("New news.", 86400)], "slack")
    assert out["before_since"] == 1 and [r["source_id"] for r in thread_rows(crm)] == ["C01/day/2026-01-06"]


def test_a_long_thread_is_cut_at_300_messages_and_one_long_message_at_30000_characters(slack):
    many = [msg(f"Message number {i}.", i, thread=0) for i in range(400)]
    ingest.import_records(slack, "slack_message", many[:200], "slack")
    out = ingest.import_records(slack, "slack_message", many[200:], "slack")
    assert out["threads_cut"] == 1
    row = thread_rows(slack)[0]
    assert len(json.loads(row["payload"])["messages"]) == 300 and json.loads(row["props"])["cut_at"] == 300
    ingest.import_records(slack, "slack_message", [msg("x" * 31000, 0, channel="deals", channel_id="C03")], "slack")
    long = [r for r in thread_rows(slack) if r["source_id"].startswith("C03")][0]
    assert long["text"].endswith("x [cut]") and len(long["text"]) == len("[person 1] ") + 30000 + len(" [cut]")


def links(con, thread_id):
    rows = con.execute("SELECT l.type, o.name FROM link l JOIN object o ON o.id=l.to_id JOIN object i ON i.id=l.from_id"
                       " JOIN source_record s ON s.id=json_extract(i.prop_source, '$.file')"
                       " WHERE s.kind='slack_thread' AND s.source_id=? ORDER BY l.type, o.name", (thread_id,))
    return [tuple(r) for r in rows]


ALONE = "C02/day/2026-01-05"


def test_the_channel_s_named_account_links_its_threads(crm):
    approve(crm, [{"name": "ops-shared", "account": "Northwind"}])
    out = ingest.import_records(crm, "slack_message", [msg("Anyone around?", 0, channel="ops-shared", channel_id="C02")], "slack")
    assert out["linked"] == 1 and links(crm, ALONE) == [("interaction_account", "Northwind")]


def test_the_channel_s_named_deal_links_the_deal_and_its_account(crm):
    approve(crm, [{"name": "ops-shared", "deal": "Northwind rollout"}])
    ingest.import_records(crm, "slack_message", [msg("Anyone around?", 0, channel="ops-shared", channel_id="C02")], "slack")
    assert links(crm, ALONE) == [("interaction_account", "Northwind"), ("interaction_deal", "Northwind rollout")]


def test_buyer_side_authors_of_one_account_link_the_thread(slack):
    out = ingest.import_records(slack, "slack_message", [msg("Pricing question for you.", 0, "kim@blueharbor.example", channel="deals",
                                                             channel_id="C02")], "slack")
    assert out["linked"] == 1 and links(slack, ALONE) == [("interaction_account", "Blue Harbor")]


def test_the_channel_name_links_by_whole_words_only(crm):
    approve(crm, ["ext-northwind", "northwinds"])
    ingest.import_records(crm, "slack_message", [msg("Status update.", 0), msg("Status update.", 0, channel="northwinds",
                                                                                 channel_id="C02")], "slack")
    assert links(crm, "C01/day/2026-01-05") == [("interaction_account", "Northwind")]
    assert links(crm, ALONE) == []


def test_a_full_domain_in_the_text_links_but_a_company_name_does_not(slack):
    ingest.import_records(slack, "slack_message", [
        msg("Sent the quote to ops@blueharbor.example this morning.", 0, channel="deals", channel_id="C02"),
        msg("Blue Harbor asked about pricing.", 0, channel="deals", channel_id="C03")], "slack")
    assert links(slack, ALONE) == [("interaction_account", "Blue Harbor")]
    assert links(slack, "C03/day/2026-01-05") == []


def test_a_channel_named_after_the_owner_s_own_company_never_links_to_it(slack):
    approve(slack, ["lanternfly-ops"])
    out = ingest.import_records(slack, "slack_message", [msg("Standup notes.", 0, "sam@lanternfly.example", channel="lanternfly-ops",
                                                             channel_id="C02")], "slack")
    assert out["unlinked"] == 1 and links(slack, ALONE) == []


def test_two_matches_leave_the_thread_unlinked_and_counted_as_ambiguous(slack):
    out = ingest.import_records(slack, "slack_message", [
        msg("Joint call next week?", 0, "lee@northwind.example", channel="deals", channel_id="C02", thread=0),
        msg("Works for us.", 60, "kim@blueharbor.example", channel="deals", channel_id="C02", thread=0)], "slack")
    assert (out["linked"], out["ambiguous"], out["unlinked"]) == (0, 1, 0)
    assert links(slack, f"C02/{DAY}.000100") == []


def test_slack_never_creates_an_account_contact_or_deal_and_links_known_contacts(slack):
    before = slack.execute("SELECT type, COUNT(*) FROM object WHERE type != 'interaction' GROUP BY type").fetchall()
    ingest.import_records(slack, "slack_message", THREAD + [msg("From a stranger.", 300, "x@unknown-co.example", thread=0)], "slack")
    after = slack.execute("SELECT type, COUNT(*) FROM object WHERE type != 'interaction' GROUP BY type").fetchall()
    assert [tuple(r) for r in before] == [tuple(r) for r in after]
    assert ("interaction_contact", "Dana Reyes") in links(slack, f"C01/{DAY}.000100")


def test_a_thread_imported_before_its_account_links_when_imported_again(con):
    approve(con, ["ext-harbor"], team_domains=())
    record = msg("See you at the depot.", 0, "kim@harbor.example", channel="ext-harbor", channel_id="C02")
    assert ingest.import_records(con, "slack_message", [record], "slack")["unlinked"] == 1
    ingest.import_rows(con, "account", [{"_id": "h", "name": "Harbor", "domain": "harbor.example"}], "hubspot")
    assert ingest.import_records(con, "slack_message", [record], "slack")["linked"] == 1
