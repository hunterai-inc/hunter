import pytest
from conftest import COMPLEX

from hunter import facts


def interaction(con, file):
    return con.execute("SELECT id FROM object WHERE key=?", (f"files:calls/{file}",)).fetchone()["id"]


def test_next_conversation_hands_over_text_and_fact_types(world):
    nxt = facts.next_conversation(world)
    assert nxt["remaining"] == 2 and COMPLEX in nxt["text"]
    assert nxt["about"] == {"type": "deal", "name": "Acme expansion"}
    assert "objection" in nxt["fact_types"]


def test_a_fact_with_an_exact_quote_is_saved_on_the_deal(world):
    result = facts.record(world, interaction(world, "a.md"), [
        {"type": "objection", "value": "Implementation Complexity!", "quote": COMPLEX}])
    assert result["saved"] == [{"type": "objection", "value": "implementation complexity"}]
    row = world.execute("SELECT o.type, o.name, f.status FROM fact f JOIN object o ON o.id=f.object_id").fetchone()
    assert (row["type"], row["name"], row["status"]) == ("deal", "Acme expansion", "extracted")


def test_spacing_case_and_curly_quotes_do_not_matter(world):
    quote = "honestly,   the implementation\nLOOKS complex for a team our size."
    assert facts.record(world, interaction(world, "a.md"), [
        {"type": "objection", "value": "complexity", "quote": quote}])["refused"] == []


def test_a_paraphrase_is_refused_and_the_rest_still_saves(world):
    result = facts.record(world, interaction(world, "a.md"), [
        {"type": "objection", "value": "complexity", "quote": "They said the rollout seemed too hard for them."},
        {"type": "buying_reason", "value": "faster quoting", "quote": "We want quotes out the same day."}])
    assert [r["reason"] for r in result["refused"]] == ["The quote does not appear word for word in the conversation."]
    assert result["saved"] == [{"type": "buying_reason", "value": "faster quoting"}]


def test_unknown_types_short_quotes_and_empty_values_are_refused(world):
    result = facts.record(world, interaction(world, "a.md"), [
        {"type": "mood", "value": "happy", "quote": COMPLEX},
        {"type": "objection", "value": "complexity", "quote": "complex"},
        {"type": "objection", "value": "!!!", "quote": COMPLEX}])
    assert len(result["refused"]) == 3 and result["saved"] == []


def test_recording_marks_the_conversation_read(world):
    facts.record(world, interaction(world, "a.md"), [{"type": "objection", "value": "complexity", "quote": COMPLEX}])
    assert [r["name"] for r in facts.unread(world)] == ["b"]
    facts.record(world, interaction(world, "b.txt"), [])
    assert facts.next_conversation(world) == {"remaining": 0}


def test_a_conversation_whose_facts_were_all_refused_stays_unread(world):
    facts.record(world, interaction(world, "a.md"), [{"type": "objection", "value": "x", "quote": "not in the text at all"}])
    assert len(facts.unread(world)) == 2


def test_the_same_fact_twice_is_stored_once(world):
    item = {"type": "objection", "value": "complexity", "quote": COMPLEX}
    facts.record(world, interaction(world, "a.md"), [item])
    facts.record(world, interaction(world, "a.md"), [item])
    assert world.execute("SELECT COUNT(*) FROM fact").fetchone()[0] == 1


def test_a_rejected_fact_is_kept_but_leaves_the_vocabulary(world):
    facts.record(world, interaction(world, "a.md"), [{"type": "objection", "value": "complexity", "quote": COMPLEX}])
    fact_id = world.execute("SELECT id FROM fact").fetchone()["id"]
    assert facts.vocabulary(world) == {"objection": ["complexity"]}
    facts.review(world, fact_id, "rejected")
    assert facts.vocabulary(world) == {}
    assert world.execute("SELECT status FROM fact").fetchone()["status"] == "rejected"


def test_review_refuses_bad_input(world):
    with pytest.raises(ValueError):
        facts.review(world, 999, "rejected")
    with pytest.raises(ValueError):
        facts.review(world, 1, "maybe")
    with pytest.raises(ValueError):
        facts.record(world, 999, [])
