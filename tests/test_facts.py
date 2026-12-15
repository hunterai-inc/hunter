import pytest
from conftest import BOOKING, COMPLEX, save_page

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


def test_a_check_answer_is_stored_with_its_quote(con, lead):
    page = save_page(con, lead, "https://lakeview.example/booking", BOOKING)
    assert facts.record_check(con, lead, "phone_only_booking", "yes", "We take appointments by phone only.", page) is None
    row = con.execute("SELECT predicate, value, quote, status FROM fact WHERE object_id=?", (lead,)).fetchone()
    assert dict(row) == {
        "predicate": "check:phone_only_booking", "value": "yes",
        "quote": "We take appointments by phone only.", "status": "extracted",
    }


def test_a_check_answer_whose_quote_is_not_on_the_page_is_refused(con, lead):
    page = save_page(con, lead, "https://lakeview.example/booking", BOOKING)
    reason = facts.record_check(con, lead, "phone_only_booking", "yes", "Book online any time you like.", page)
    assert reason == "The quote does not appear word for word in the page."
    assert con.execute("SELECT COUNT(*) FROM fact").fetchone()[0] == 0


def test_a_check_answer_must_be_yes_or_no_and_quote_that_companys_page(con, lead):
    other = save_page(con, lead + 999, "https://other.example/", BOOKING)
    page = save_page(con, lead, "https://lakeview.example/booking", BOOKING)
    assert facts.record_check(con, lead, "phone_only_booking", "maybe", "We take appointments by phone only.", page) == "The answer must be yes or no."
    assert facts.record_check(con, lead, "phone_only_booking", "yes", "We take appointments by phone only.", other) == "That page was not saved for this company."


def test_clearing_checks_forgets_the_models_answers_but_keeps_a_persons(con, lead):
    page = save_page(con, lead, "https://lakeview.example/booking", BOOKING)
    facts.record_check(con, lead, "phone_only_booking", "yes", "We take appointments by phone only.", page)
    facts.record_check(con, lead, "evening_hours", "yes", "Open until 8 pm on weekdays.", page)
    con.execute("UPDATE fact SET status='confirmed' WHERE predicate='check:evening_hours'")
    facts.clear_checks(con, lead, ["phone_only_booking", "evening_hours"])
    left = [r["predicate"] for r in con.execute("SELECT predicate FROM fact")]
    assert left == ["check:evening_hours"]


def test_conversation_facts_keep_their_own_messages():
    # quote_problem must not change record()'s wording
    assert facts.quote_problem("too short", "anything", "conversation") == (
        "The quote must be at least 12 characters, copied from the conversation."
    )


def test_a_conversation_whose_facts_were_all_refused_goes_to_the_back(world):
    first = facts.unread(world)[0]["id"]
    facts.record(world, first, [{"type": "objection", "value": "price", "quote": "words this call never had in it"}])
    order = [row["id"] for row in facts.unread(world)]
    assert order[0] != first and order[-1] == first


def test_a_quote_padded_with_spaces_is_still_too_short():
    assert facts.quote_problem("ab" + " " * 40, "ab cd") is not None


SIGNAL = "We need this live before our peak season starts in March."
REQUEST = "Could the planner send each driver a text when the route changes?"
STRATEGY = "Rep: I can run a two-week pilot on your busiest depot first."


@pytest.fixture
def said(world, tmp_path):
    """A second call on the Acme deal with a buying signal, a feature request and a seller's move."""
    from hunter import ingest

    (tmp_path / "calls" / "c.md").write_text(f"deal: Acme expansion\n\nBuyer: {SIGNAL}\nBuyer: {REQUEST}\n{STRATEGY}\nBuyer: Yes, that works.\n")
    ingest.import_conversations(world, tmp_path / "calls")
    return world


def test_the_ontology_has_nine_fact_types_and_four_interaction_kinds():
    from hunter import store

    onto = store.ontology()
    assert list(onto["facts"]) == ["objection", "buying_reason", "pain", "competitor", "decision_criterion", "buyer_role",
                                   "buying_signal", "feature_request", "strategy"]
    assert set(onto["interaction_kinds"]) == {"conversation", "slack_thread", "feedback", "product_doc"}
    assert "product" in onto["objects"]
    assert {"deal_product", "interaction_product", "interaction_contact"} <= set(onto["links"])


@pytest.mark.parametrize("kind, quote", [("buying_signal", SIGNAL), ("feature_request", REQUEST), ("strategy", STRATEGY)])
def test_each_new_fact_type_is_stored_with_a_true_quote_and_refused_with_a_changed_one(said, kind, quote):
    call = interaction(said, "c.md")
    changed = quote.rstrip(".") + " right away."
    result = facts.record(said, call, [{"type": kind, "value": "some value", "quote": quote},
                                       {"type": kind, "value": "other value", "quote": changed}])
    assert result["saved"] == [{"type": kind, "value": "some value"}]
    assert [r["reason"] for r in result["refused"]] == ["The quote does not appear word for word in the conversation."]


def test_a_conversation_is_stored_with_the_kind_conversation(world):
    import json

    props = json.loads(world.execute("SELECT props FROM object WHERE id=?", (interaction(world, "a.md"),)).fetchone()["props"])
    assert props["kind"] == "conversation" and props["type"] == "call"


@pytest.fixture
def people(world):
    """Three contacts: one at the Acme deal's account, one at an account no conversation is about, one with an imported role."""
    from hunter import ingest

    ingest.import_rows(world, "contact", [{"email": "jo@acme.example", "name": "Jo Acme"},
                                          {"email": "ray@cedar.example", "name": "Ray Cedar"},
                                          {"email": "kai@acme.example", "name": "Kai Acme", "role": "Champion"}], "hubspot")
    return world


def test_a_buyer_role_with_a_linked_contact_sets_that_contact_s_role(people):
    import json

    call = interaction(people, "a.md")
    out = facts.record(people, call, [{"type": "buyer_role", "value": "economic buyer", "quote": COMPLEX, "contact": "Jo@Acme.example"}])
    assert out["role_set"] == ["jo@acme.example"]
    row = people.execute("SELECT props, prop_source FROM object WHERE key='jo@acme.example'").fetchone()
    source = people.execute("SELECT kind, source_id FROM source_record WHERE id=?", (json.loads(row["prop_source"])["role"],)).fetchone()
    assert json.loads(row["props"])["role"] == "economic buyer" and tuple(source) == ("interaction", "calls/a.md")


def test_a_buyer_role_for_an_unlinked_or_imported_contact_is_stored_without_setting_the_role(people):
    import json

    out = facts.record(people, interaction(people, "a.md"), [
        {"type": "buyer_role", "value": "economic buyer", "quote": COMPLEX, "contact": "ray@cedar.example"},
        {"type": "buyer_role", "value": "blocker", "quote": "We want quotes out the same day.", "contact": "kai@acme.example"}])
    assert len(out["saved"]) == 2 and "role_set" not in out
    assert [r["contact"] for r in out["role_not_set"]] == ["ray@cedar.example", "kai@acme.example"]
    assert "not linked" in out["role_not_set"][0]["reason"] and "import" in out["role_not_set"][1]["reason"]
    roles = {r["key"]: json.loads(r["props"]).get("role") for r in people.execute("SELECT key, props FROM object WHERE type='contact'")}
    assert roles == {"jo@acme.example": None, "ray@cedar.example": None, "kai@acme.example": "Champion"}


def test_a_need_finding_is_stored_with_its_quote_and_cleared_unless_a_person_confirmed_it(con, lead):
    page = save_page(con, lead, "https://lakeview.example/booking", BOOKING)
    assert facts.record_need(con, lead, "phone_booking", "evidenced", "We take appointments by phone only.", page) is None
    assert facts.record_need(con, lead, "phone_booking", "maybe", "We take appointments by phone only.", page) == \
        "A need finding must be evidenced or met."
    assert facts.record_need(con, lead, "late_hours", "met", "Open all night long.", page) == \
        "The quote does not appear word for word in the page."
    facts.record_need(con, lead, "late_hours", "evidenced", "Open until 8 pm on weekdays.", page)
    con.execute("UPDATE fact SET status='confirmed' WHERE predicate='need:late_hours'")
    facts.clear_needs(con, lead)
    assert [r["predicate"] for r in con.execute("SELECT predicate FROM fact")] == ["need:late_hours"]
