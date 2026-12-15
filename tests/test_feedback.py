import json
from pathlib import Path

import pytest

from hunter import analyze, facts, ingest, store

FEEDBACK = Path(__file__).parent / "fixtures" / "feedback"
NPS_COLUMNS = {"score": "How likely are you to recommend Lanternfly?", "text": "Why?"}


@pytest.fixture
def known(crm):
    """The CRM, plus an account known only by name and the product the docs and deals name."""
    ingest.import_rows(crm, "account", [{"_id": "a4", "name": "Orbit Freight"}], "hubspot")
    ingest.import_rows(crm, "deal", [{"_id": "d1", "name": "Northwind rollout", "stage": "Closed Won",
                                      "account_domain": "northwind.example", "product": "Route Planner"}], "hubspot")
    return crm


def feedback(con):
    return con.execute("SELECT o.id, o.name, o.props, s.text, s.payload, s.source_id FROM object o"
                       " JOIN source_record s ON s.id=json_extract(o.prop_source, '$.file')"
                       " WHERE o.type='interaction' AND s.kind='feedback' ORDER BY s.source_id").fetchall()


def linked_to(con, interaction):
    rows = con.execute("SELECT l.type, o.name FROM link l JOIN object o ON o.id=l.to_id WHERE l.from_id=? ORDER BY l.type",
                       (interaction,))
    return [tuple(r) for r in rows]


def test_a_ticket_export_with_status_and_email_columns_is_feedback(known):
    out = ingest.import_path(known, FEEDBACK / "tickets.csv")
    [result] = out["imported"]
    assert (result["kind"], result["rows"], result["new_or_changed"], result["linked"], result["unlinked"]) == ("feedback", 4, 4, 3, 1)
    assert result["columns_not_kept"] == ["Status", "Priority", "Agent Notes", "Phone"]
    first = feedback(known)[0]
    assert first["text"] == "Driver texts\n\nCould the planner send each driver a text when the route changes?"
    assert json.loads(first["payload"]) == {"score": None, "feedback_type": "question", "date": "2026-02-03"}


def test_feedback_links_by_contact_domain_and_name_and_never_creates_objects(known):
    before = known.execute("SELECT type, COUNT(*) FROM object WHERE type != 'interaction' GROUP BY type").fetchall()
    ingest.import_path(known, FEEDBACK / "tickets.csv")
    after = known.execute("SELECT type, COUNT(*) FROM object WHERE type != 'interaction' GROUP BY type").fetchall()
    assert [tuple(r) for r in before] == [tuple(r) for r in after]
    by_title = {r["name"]: r["id"] for r in feedback(known)}
    assert linked_to(known, by_title["Driver texts"]) == [
        ("interaction_account", "Northwind"), ("interaction_contact", "Dana Reyes"), ("interaction_product", "Route Planner")]
    assert linked_to(known, by_title["Slow export"]) == [("interaction_account", "Blue Harbor")]
    assert linked_to(known, by_title["Invoice"]) == [("interaction_account", "Orbit Freight")]
    assert linked_to(known, by_title["Hello"]) == []


def test_columns_that_do_not_map_and_email_addresses_are_not_stored(known):
    ingest.import_path(known, FEEDBACK / "tickets.csv")
    ingest.import_path(known, FEEDBACK / "nps.csv", kind="feedback", columns=NPS_COLUMNS)
    data = b"".join(p.read_bytes() for p in (store.db_path(), store.db_path().with_name("hunter.db-wal")) if p.exists())
    for gone in (b"AGENT-SENTINEL-6a6a", b"PHONE-SENTINEL-555", b"RESPONDENT-SENTINEL", b"kim@blueharbor.example", b"lee@northwind.example"):
        assert gone not in data


def test_survey_headers_are_listed_then_imported_with_columns(known):
    out = ingest.import_path(known, FEEDBACK / "nps.csv")
    assert out["imported"] == [] and out["not_imported"][0]["headers"] == [
        "Respondent", "Email", "How likely are you to recommend Lanternfly?", "Why?", "Submitted At"]
    result = ingest.import_path(known, FEEDBACK / "nps.csv", columns=NPS_COLUMNS)["imported"][0]
    assert (result["kind"], result["rows"], result["no_text"], result["columns_not_kept"]) == ("feedback", 2, 1, ["Respondent"])
    scores = sorted(json.loads(r["props"])["score"] for r in feedback(known))
    assert scores == [4.0, 9.0]


def test_a_row_with_no_text_is_kept_for_its_score_but_never_read(known):
    ingest.import_path(known, FEEDBACK / "nps.csv", columns=NPS_COLUMNS)
    unread = {r["id"] for r in facts.unread(known)}
    with_text, score_only = sorted(feedback(known), key=lambda r: not r["text"])
    assert json.loads(score_only["props"])["score"] == 4.0 and json.loads(score_only["props"])["score_only"] is True
    assert with_text["id"] in unread and score_only["id"] not in unread


def test_columns_naming_a_missing_header_or_an_unknown_name_are_refused(known):
    with pytest.raises(ValueError, match="nps.csv has no column called 'Score'. Its columns are: Respondent, Email"):
        ingest.import_path(known, FEEDBACK / "nps.csv", kind="feedback", columns={"score": "Score"})
    with pytest.raises(ValueError, match="'mood' is not a column name Hunter uses for feedback"):
        ingest.import_path(known, FEEDBACK / "nps.csv", kind="feedback", columns={"mood": "Why?"})
    with pytest.raises(ValueError, match="one CSV file, not a folder"):
        ingest.import_path(known, FEEDBACK, columns=NPS_COLUMNS)


def test_a_feedback_file_with_no_text_or_score_is_refused_with_its_headers(known):
    with pytest.raises(ValueError, match="Its columns are: Respondent, Question 1, Question 2"):
        ingest.import_path(known, FEEDBACK / "unknown.csv", kind="feedback")
    assert feedback(known) == []


def test_rows_without_ids_are_known_by_their_content_and_a_second_import_changes_nothing(known, tmp_path):
    first = ingest.import_path(known, FEEDBACK / "reviews.csv")["imported"][0]
    assert (first["kind"], first["new_or_changed"]) == ("feedback", 2)
    assert ingest.import_path(known, FEEDBACK / "reviews.csv")["imported"][0]["new_or_changed"] == 0
    ingest.import_path(known, FEEDBACK / "nps.csv", columns=NPS_COLUMNS)
    assert ingest.import_path(known, FEEDBACK / "nps.csv", columns=NPS_COLUMNS)["imported"][0]["new_or_changed"] == 0
    changed = tmp_path / "reviews.csv"
    changed.write_text((FEEDBACK / "reviews.csv").read_text().replace("Rating,Review,Date,Company", "Stars,Review,Date,Company"))
    assert ingest.import_path(known, changed)["imported"][0]["new_or_changed"] == 2  # new headers: the rows come in again


def test_a_folder_imports_feedback_after_the_crm_rows(con, tmp_path):
    from conftest import write_csv

    folder = tmp_path / "exports"
    folder.mkdir()
    write_csv(folder / "accounts.csv", [{"Company name": "Blue Harbor", "Company Domain Name": "blueharbor.example"}])
    (folder / "reviews.csv").write_text((FEEDBACK / "reviews.csv").read_text())
    out = ingest.import_path(con, folder)
    assert [r["kind"] for r in out["imported"]] == ["account", "feedback"] and out["imported"][1]["linked"] == 1


def test_feedback_records_from_a_connector_need_their_own_id(known):
    records = [{"id": "z-1", "Comment": "Please add a dark mode to the driver app.", "CSAT": "3", "Customer Email": "dana@northwind.example",
                "Agent": "AGENT-SENTINEL-6a6a"},
               {"Comment": "No id on this one, so it is skipped."}]
    out = ingest.import_records(known, "feedback", records, "zendesk")
    assert (out["rows"], out["new_or_changed"], out["skipped_no_identity"], out["linked"], out["total_from_this_source"]) == (2, 1, 1, 1, 1)
    payload = known.execute("SELECT payload FROM source_record WHERE source='zendesk'").fetchone()["payload"]
    assert json.loads(payload)["score"] == 3.0 and "AGENT-SENTINEL" not in payload


def test_feedback_facts_sit_on_the_account_and_never_reach_won_vs_lost(known):
    before = json.dumps(analyze.patterns(known), sort_keys=True)
    ingest.import_path(known, FEEDBACK / "tickets.csv")
    ticket = [r for r in feedback(known) if r["name"] == "Driver texts"][0]["id"]
    out = facts.record(known, ticket, [{"type": "feature_request", "value": "driver texts",
                                        "quote": "send each driver a text when the route changes"}])
    assert out["saved"] and json.dumps(analyze.patterns(known), sort_keys=True) == before
    on = known.execute("SELECT o.type, o.name FROM fact f JOIN object o ON o.id=f.object_id").fetchone()
    assert tuple(on) == ("account", "Northwind")
    tally = analyze.fact_tallies(known)["feature_request"][0]
    assert (tally["won"], tally["not a deal"]) == (0, 1)


def test_a_feedback_fact_forced_onto_a_deal_is_tallied_as_not_a_deal_and_stays_out_of_won_vs_lost(known):
    ingest.import_path(known, FEEDBACK / "tickets.csv")
    ticket = [r for r in feedback(known) if r["name"] == "Driver texts"][0]
    facts.record(known, ticket["id"], [{"type": "feature_request", "value": "driver texts",
                                        "quote": "send each driver a text when the route changes"}])
    deal = known.execute("SELECT id FROM object WHERE type='deal' LIMIT 1").fetchone()["id"]
    known.execute("UPDATE fact SET object_id=?", (deal,))
    before = json.dumps(analyze.deals(known), sort_keys=True, default=sorted)
    tally = analyze.fact_tallies(known)["feature_request"][0]
    assert (tally["won"], tally["lost"], tally["open"], tally["not a deal"]) == (0, 0, 0, 1)
    assert tally["quotes"][0]["deal"] is None
    assert "driver texts" not in before


def test_account_and_lead_exports_with_a_rating_and_description_are_not_feedback():
    leads = ["First Name", "Last Name", "Company", "Rating", "Description"]
    accounts = ["Account Name", "Industry", "Rating", "Description"]
    assert ingest.detect_kind(leads) != "feedback" and ingest.detect_kind(accounts) != "feedback"
    assert ingest.detect_kind(["Ticket ID", "First Name", "Rating", "Description"]) == "feedback"
    assert ingest.detect_kind(["Rating", "Review", "Company"]) == "feedback"


def test_a_wrong_quote_on_feedback_is_refused(known):
    ingest.import_path(known, FEEDBACK / "tickets.csv")
    ticket = [r for r in feedback(known) if r["name"] == "Driver texts"][0]["id"]
    out = facts.record(known, ticket, [{"type": "feature_request", "value": "texts", "quote": "please add an invented sentence"}])
    assert not out["saved"] and out["refused"]


def test_survey_exports_with_name_columns_and_a_comment_are_feedback():
    assert ingest.detect_kind(["First Name", "Last Name", "Email", "Score", "Comment"]) == "feedback"
    assert ingest.detect_kind(["Account Name", "NPS", "Comment", "Submitted At"]) == "feedback"
    assert ingest.detect_kind(["First Name", "Last Name", "Company", "Rating", "Description"]) != "feedback"
