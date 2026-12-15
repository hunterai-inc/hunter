import hashlib
import json
import sqlite3

import pytest
from conftest import COMPLEX

from hunter import analyze, facts, sellbird

SCHEMA = """
CREATE TABLE companies (id TEXT PRIMARY KEY, name TEXT, domain TEXT, website TEXT, industry TEXT, company_size TEXT, location TEXT);
CREATE TABLE prospects (id TEXT PRIMARY KEY, company_id TEXT, first_name TEXT, last_name TEXT, email TEXT, title TEXT,
  seniority TEXT, department TEXT, status TEXT, stage TEXT, lead_source TEXT, deal_value INTEGER);
CREATE TABLE conversations (id TEXT PRIMARY KEY, prospect_id TEXT, channel TEXT, thread_json TEXT, intent TEXT, created_at TEXT);
CREATE TABLE observations (id TEXT PRIMARY KEY, company_id TEXT, signal_code TEXT, value_num REAL, value_text TEXT, observed_at TEXT);
"""
# id, company, first name, status, stage, deal value
SEVEN = [
    ("a", "c1", "Ana", "contacted", "new", 0),
    ("b", "c1", "Ben", "replied", "talking", 0),
    ("c", "c1", "Cy", "meeting", "won", 12000),
    ("d", "c2", "Di", "not_interested", "lost", 0),
    ("e", "c2", "Eve", "bounced", "lost", 0),
    ("f", "c2", "Flo", "new", "new", 0),
    ("g", "c2", "Gus", "opted_out", "lost", 0),
]
# 40 contacted: 18 of 20 at the logistics company replied, 2 of 20 at the retail one.
FORTY = [
    ("b" if i == 0 else "a" if i == 19 else f"p{i}", "c1" if i < 20 else "c2", f"P{i}",
     "replied" if i < 18 or i in (20, 21) else "contacted", "talking" if i < 18 or i in (20, 21) else "new", 0)
    for i in range(40)
]


def make_sellbird(folder, people=SEVEN):
    (folder / "data").mkdir(parents=True)
    db = sqlite3.connect(folder / "data" / "sellbird.db")
    db.executescript(SCHEMA)
    db.executemany("INSERT INTO companies VALUES (?,?,?,?,?,?,?)", [
        ("c1", "Harborline Cargo Co", "harbor.example", "", "logistics", "11-50", "Denver"),
        ("c2", "Cedar Retail", "cedar.example", "", "retail", "51-200", "Austin")])
    db.executemany("INSERT INTO prospects VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", [
        (pid, company, first, "Example", f"{pid}@{'harbor' if company == 'c1' else 'cedar'}.example", "Head of Ops",
         "director", "operations", status, stage, "cold_email", value)
        for pid, company, first, status, stage, value in people])
    thread = [{"sender": "sellbird", "content": "Saw you are hiring dispatchers."}, {"sender": "prospect", "content": COMPLEX}]
    db.execute("INSERT INTO conversations VALUES ('t1', 'b', 'email', ?, 'objection', '2026-11-02 09:00:00')", (json.dumps(thread),))
    db.execute("INSERT INTO conversations VALUES ('t2', 'a', 'email', ?, '', '2026-11-03 09:00:00')", (json.dumps(thread[:1]),))
    db.executemany("INSERT INTO observations VALUES (?,?,?,?,?,?)", [
        ("o1", "c1", "HIRING_ROLE", None, "Dispatcher", "2026-11-01"), ("o2", "c2", "HIRING_ROLE", 0, "", "2026-11-01"),
        ("o3", "c1", "FUNDING_ROUND", 1, "", "2026-11-01"), ("o4", "c2", "FUNDING_ROUND", 0, "nothing announced", "2026-11-01")])
    db.commit()
    db.close()
    return folder


def deal_props(con):
    rows = con.execute("SELECT key, props FROM object WHERE type='deal'")
    return {r["key"].split(":")[1]: json.loads(r["props"]) for r in rows}


def test_people_become_deals_with_honest_outcomes(con, tmp_path):
    result = sellbird.sync(con, make_sellbird(tmp_path / "sb"))
    counted = {k: result[k] for k in ("people", "contacted", "replied", "meetings", "won", "lost", "not_contacted")}
    assert counted == {"people": 7, "contacted": 5, "replied": 3, "meetings": 1, "won": 1, "lost": 1, "not_contacted": 2}
    deals = deal_props(con)
    assert set(deals) == {"a", "b", "c", "d", "g"}  # the bounced address and the person never emailed are not deals
    assert (deals["a"]["replied"], deals["a"]["outcome"]) == ("no", "none")
    assert (deals["g"]["replied"], deals["g"]["outcome"]) == ("no", "none")  # an opt-out is not a lost deal
    assert (deals["b"]["outcome"], deals["b"]["meeting"]) == ("open", "no")
    assert (deals["c"]["outcome"], deals["c"]["meeting"], deals["c"]["amount"]) == ("won", "yes", 12000.0)
    assert deals["d"]["outcome"] == "lost" and "meeting" not in deals["a"]
    sales, replies = analyze.win_loss(con), analyze.win_loss(con, goal="replied")
    assert (sales["won"], sales["lost"], sales["open"]) == (1, 1, 1)
    assert (replies["won"], replies["lost"]) == (3, 2)


def test_signals_become_yes_or_no_on_the_account(con, tmp_path):
    sellbird.sync(con, make_sellbird(tmp_path / "sb"))
    accounts = {r["name"]: json.loads(r["props"]) for r in con.execute("SELECT name, props FROM object WHERE type='account'")}
    assert accounts["Harborline Cargo Co"]["signal_hiring_role"] == "yes"
    assert accounts["Cedar Retail"]["signal_hiring_role"] == "no"
    assert accounts["Harborline Cargo Co"]["signal_funding_round"] == "yes"
    assert accounts["Cedar Retail"]["signal_funding_round"] == "no"  # Sellbird's own "no" is a zero, whatever the note says
    assert accounts["Harborline Cargo Co"]["industry"] == "logistics"


def test_reply_threads_become_conversations_on_the_deal(con, tmp_path):
    result = sellbird.sync(con, make_sellbird(tmp_path / "sb"))
    assert result["conversations"] == {"with_replies": 1, "new_or_changed": 1}  # the thread with no reply is left out
    nxt = facts.next_conversation(con)
    assert nxt["about"] == {"type": "deal", "name": "Ben Example at Harborline Cargo Co"}
    assert nxt["text"] == f"Rep: Saw you are hiring dispatchers.\n\nBuyer: {COMPLEX}"
    saved = facts.record(con, nxt["interaction_id"], [{"type": "objection", "value": "implementation complexity", "quote": COMPLEX}])
    assert saved["refused"] == [] and saved["remaining"] == 0


def test_syncing_twice_changes_nothing_and_never_writes_to_sellbird(con, tmp_path):
    folder = make_sellbird(tmp_path / "sb")
    before = hashlib.sha256((folder / "data" / "sellbird.db").read_bytes()).hexdigest()
    sellbird.sync(con, folder)
    objects = con.execute("SELECT COUNT(*) FROM object").fetchone()[0]
    again = sellbird.sync(con, folder)
    assert again["new_or_changed"] == {"accounts": 0, "contacts": 0, "deals": 0}
    assert again["conversations"]["new_or_changed"] == 0
    assert con.execute("SELECT COUNT(*) FROM object").fetchone()[0] == objects
    assert hashlib.sha256((folder / "data" / "sellbird.db").read_bytes()).hexdigest() == before


def test_a_changed_stage_updates_the_deal(con, tmp_path):
    folder = make_sellbird(tmp_path / "sb")
    sellbird.sync(con, folder)
    db = sqlite3.connect(folder / "data" / "sellbird.db")
    db.execute("UPDATE prospects SET stage='won' WHERE id='b'")
    db.commit()
    db.close()
    assert sellbird.sync(con, folder)["new_or_changed"]["deals"] == 1
    assert deal_props(con)["b"]["outcome"] == "won"


def test_a_different_sellbird_version_imports_nothing(con, tmp_path):
    folder = make_sellbird(tmp_path / "sb")
    db = sqlite3.connect(folder / "data" / "sellbird.db")
    db.execute("ALTER TABLE prospects DROP COLUMN deal_value")
    db.commit()
    db.close()
    with pytest.raises(ValueError, match="stores its data differently"):
        sellbird.sync(con, folder)
    assert con.execute("SELECT COUNT(*) FROM object").fetchone()[0] == 0


def test_sellbird_not_found_asks_for_its_folder(con, tmp_path):
    with pytest.raises(ValueError, match="Could not find Sellbird"):
        sellbird.sync(con, tmp_path / "nowhere")


def test_the_brief_is_empty_when_nothing_is_strong(con, tmp_path):
    sellbird.sync(con, make_sellbird(tmp_path / "sb"))
    preview = sellbird.brief(con)
    assert preview["text"] == "" and "Nothing is strong enough" in preview["reason"]


def test_the_brief_is_written_only_with_the_previewed_id(con, tmp_path):
    folder = make_sellbird(tmp_path / "sb", FORTY)
    knowledge = folder / "skills" / "product_knowledge.md"
    knowledge.parent.mkdir()
    knowledge.write_text("# Product\n\nWe sell routing software.\n")
    sellbird.sync(con, folder)
    nxt = facts.next_conversation(con)
    facts.record(con, nxt["interaction_id"], [{"type": "objection", "value": "implementation complexity", "quote": COMPLEX}])

    preview = sellbird.brief(con)
    assert "### Who replies" in preview["text"]
    assert "logistics (industry): 18 of 20 replied (90%), against 2 of 20 elsewhere (10%)." in preview["text"]
    assert preview["file"] == str(knowledge) and preview["replaces_existing_section"] is False
    with pytest.raises(ValueError, match="Preview it again"):
        sellbird.brief(con, "apply", "wrong-id")
    assert sellbird.START not in knowledge.read_text()

    written = sellbird.brief(con, "apply", preview["preview_id"])
    text = knowledge.read_text()
    assert written["written"] and text.startswith("# Product\n\nWe sell routing software.\n")
    assert text.endswith(preview["text"]) and text.count(sellbird.START) == 1
    assert open(written["backup"]).read() == "# Product\n\nWe sell routing software.\n"
    assert con.execute("SELECT COUNT(*) FROM event WHERE type='sellbird_brief_written'").fetchone()[0] == 1

    second = sellbird.brief(con)
    assert second["replaces_existing_section"] is True
    sellbird.brief(con, "apply", second["preview_id"])
    assert knowledge.read_text().count(sellbird.START) == 1

    assert sellbird.brief(con, "remove")["removed"] is True
    assert knowledge.read_text() == "# Product\n\nWe sell routing software.\n"
    assert sellbird.brief(con, "remove")["removed"] is False


def test_a_person_whose_status_is_closed_was_contacted(con, tmp_path):
    home = make_sellbird(tmp_path / "sellbird", [*SEVEN, ("h", "c1", "Hal", "closed", "new", 0)])
    sellbird.sync(con, home)
    assert con.execute("SELECT 1 FROM object WHERE type='deal' AND name LIKE 'Hal %'").fetchone()


def test_the_brief_preview_binds_the_file_it_will_change(con, tmp_path):
    folder = make_sellbird(tmp_path / "sb", FORTY)
    knowledge = folder / "skills" / "product_knowledge.md"
    knowledge.parent.mkdir()
    knowledge.write_text("# Product\n\nWe sell routing software.\n")
    sellbird.sync(con, folder)
    nxt = facts.next_conversation(con)
    facts.record(con, nxt["interaction_id"], [{"type": "objection", "value": "implementation complexity", "quote": COMPLEX}])
    preview = sellbird.brief(con)
    knowledge.write_text(knowledge.read_text() + "\nSellbird retrained on the website.\n")
    with pytest.raises(ValueError, match="changed since it was previewed"):
        sellbird.brief(con, "apply", preview["preview_id"])


def test_a_sync_that_changes_nothing_adds_no_event(con, tmp_path):
    home = make_sellbird(tmp_path / "sellbird")
    sellbird.sync(con, home)
    sellbird.sync(con, home)
    assert con.execute("SELECT COUNT(*) FROM event WHERE type='sellbird_sync'").fetchone()[0] == 1
