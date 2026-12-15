import pytest
from conftest import COMPLEX, write_csv

from hunter import analyze, facts, ingest


@pytest.fixture
def forty(con):
    """40 closed deals: 'alpha' wins 18 of 20, 'beta' wins 2 of 20. Plus 3 open deals."""
    rows = []
    for i in range(40):
        won = i < 18 or i in (20, 21)
        row = {"_id": f"D{i}", "name": f"D{i}", "stage": "Closed Won" if won else "Closed Lost",
               "industry": "alpha" if i < 20 else "beta", "segment": "even" if i % 2 == 0 else "odd", "ticket": f"T{i}"}
        if not won:
            row["lost_reason"] = "no decision"
        if i in (0, 18, 19):
            row["tier"] = "gold"
        rows.append(row)
    rows += [{"_id": f"O{i}", "name": f"O{i}", "stage": "Proposal", "industry": "alpha"} for i in range(3)]
    ingest.import_rows(con, "deal", rows, "t")
    return con


def test_fisher_matches_known_values():
    assert analyze.fisher_exact(3, 1, 1, 3) == pytest.approx(34 / 70)
    assert analyze.fisher_exact(10, 0, 0, 10) == pytest.approx(2 / 184756)
    assert analyze.fisher_exact(0, 0, 0, 0) == 1.0


def test_benjamini_hochberg_matches_a_worked_example():
    assert analyze.benjamini_hochberg([0.01, 0.04, 0.03, 0.005]) == pytest.approx([0.02, 0.04, 0.04, 0.02])


def test_win_loss_counts_closed_deals_only(forty):
    result = analyze.win_loss(forty)
    assert (result["won"], result["lost"], result["open"], result["win_rate"]) == (20, 20, 3, 0.5)
    assert "industry" in result["dimensions"]


def test_win_loss_by_dimension_withholds_a_rate_from_small_groups(forty):
    groups = {g["value"]: g for g in analyze.win_loss(forty, "industry")["groups"]}
    assert (groups["alpha"]["won"], groups["alpha"]["n"], groups["alpha"]["win_rate"]) == (18, 20, 0.9)
    tier = analyze.win_loss(forty, "tier")["groups"][0]
    assert tier["n"] == 3 and tier["win_rate"] is None and tier["label"] == "insufficient data"


def test_patterns_finds_the_real_difference_and_nothing_else(forty):
    result = analyze.patterns(forty)
    found = {(p["dimension"], p["value"]): p for p in result["patterns"]}
    assert set(found) == {("industry", "alpha"), ("industry", "beta")}
    alpha = found[("industry", "alpha")]
    assert alpha["label"] == "strong" and alpha["direction"] == "wins more"
    assert (alpha["won"], alpha["n"], alpha["rest_won"], alpha["rest_lost"]) == (18, 20, 2, 18)
    assert result["tested"] == 4 and result["no_clear_difference"] == 2


def test_a_field_filled_for_one_outcome_is_a_tally_not_a_pattern(forty):
    one_sided = analyze.patterns(forty)["one_sided"]
    assert one_sided == [{"dimension": "lost_reason", "only_recorded_for": "lost", "counts": {"no decision": 20}}]


def test_a_free_text_field_is_skipped_and_reported(forty):
    skipped = analyze.patterns(forty)["skipped"]
    assert skipped == [{"dimension": "ticket", "reason": "40 distinct values, more than 30"}]


def test_small_groups_are_listed_as_insufficient(forty):
    assert {"dimension": "tier", "value": "gold", "n": 3} in analyze.patterns(forty)["insufficient"]


@pytest.mark.parametrize("asked", [1, 3, 0, -2])
def test_min_deals_is_never_below_five(forty, asked):
    """A three-deal group gets no win rate and no label, whatever min_deals the caller passes (AGENTS rule 7)."""
    result = analyze.patterns(forty, min_n=asked)
    assert ("tier", "gold") not in {(p["dimension"], p["value"]) for p in result["patterns"]}
    assert {"dimension": "tier", "value": "gold", "n": 3} in result["insufficient"]
    gold = analyze.win_loss(forty, "tier", min_n=asked)["groups"][0]
    assert gold["win_rate"] is None and gold["label"] == "insufficient data"


def test_fact_patterns_compare_only_deals_whose_calls_were_read(forty, tmp_path):
    calls = tmp_path / "calls"
    calls.mkdir()
    for i in list(range(6)) + list(range(22, 28)):
        said = f"Buyer: {COMPLEX}" if i >= 22 else "Buyer: this looks like a good fit for us."
        (calls / f"c{i}.md").write_text(f"deal: D{i}\n\n{said}\n")
    ingest.import_conversations(forty, calls)
    for i in list(range(6)) + list(range(22, 28)):
        interaction = forty.execute("SELECT id FROM object WHERE key=?", (f"files:calls/c{i}.md",)).fetchone()["id"]
        items = [{"type": "objection", "value": "implementation complexity", "quote": COMPLEX}] if i >= 22 else []
        facts.record(forty, interaction, items)
    found = {(p["dimension"], p["value"]): p for p in analyze.patterns(forty)["patterns"]}
    objection = found[("objection", "implementation complexity")]
    assert (objection["won"], objection["lost"], objection["rest_won"], objection["rest_lost"]) == (0, 6, 6, 0)
    assert objection["direction"] == "wins less"


def test_account_properties_and_size_bands_become_dimensions(con):
    ingest.import_rows(con, "account", [{"name": "Harbor", "domain": "harbor.example", "industry": "logistics", "employees": "8"}], "t")
    ingest.import_rows(con, "deal", [{"_id": "1", "name": "Harbor one", "stage": "Closed Won", "amount": "42000", "account_domain": "harbor.example"}], "t")
    dims = analyze.deals(con)[0]["dims"]
    assert dims["industry"] == {"logistics"} and dims["company_size"] == {"1-10"} and dims["amount_band"] == {"10k-50k"}


def test_no_closed_deals_gives_a_note_and_no_patterns(con):
    ingest.import_rows(con, "deal", [{"_id": "1", "name": "Open one", "stage": "Proposal"}], "t")
    result = analyze.patterns(con)
    assert result["patterns"] == [] and "No closed deals yet" in result["note"]


def test_fact_tallies_count_deals_once_and_carry_quotes(world):
    interaction = world.execute("SELECT id FROM object WHERE key='files:calls/a.md'").fetchone()["id"]
    facts.record(world, interaction, [{"type": "objection", "value": "complexity", "quote": COMPLEX}])
    tally = analyze.fact_tallies(world)["objection"][0]
    assert (tally["value"], tally["won"], tally["lost"]) == ("complexity", 1, 0)
    assert tally["quotes"] == [{"quote": COMPLEX, "deal": "Acme expansion", "file": "calls/a.md", "outcome": "won"}]


@pytest.fixture
def outreach(con):
    """40 people contacted: 'alpha' gets 18 replies of 20, 'beta' 2 of 20. Nine of the repliers booked a meeting."""
    rows = []
    for i in range(40):
        replied = i < 18 or i in (20, 21)
        row = {"_id": f"P{i}", "name": f"P{i}", "stage": "talking" if replied else "new",
               "outcome": "open" if replied else "none", "replied": "yes" if replied else "no",
               "segment": "alpha" if i < 20 else "beta"}
        if replied:
            row["meeting"] = "yes" if i < 9 else "no"
        rows.append(row)
    ingest.import_rows(con, "deal", rows, "t")
    return con


def test_each_goal_reads_its_own_field(outreach):
    replied = analyze.win_loss(outreach, goal="replied")
    assert (replied["won"], replied["lost"], replied["positive"]) == (20, 20, "replied")
    meeting = analyze.win_loss(outreach, goal="meeting")
    assert (meeting["won"], meeting["lost"]) == (9, 11)
    sales = analyze.win_loss(outreach)
    assert (sales["won"], sales["lost"], sales["open"]) == (0, 0, 20)


def test_patterns_for_another_goal_and_an_unknown_goal(outreach):
    result = analyze.patterns(outreach, goal="replied")
    alpha = next(p for p in result["patterns"] if (p["dimension"], p["value"]) == ("segment", "alpha"))
    assert (alpha["won"], alpha["n"], alpha["label"], alpha["direction"]) == (18, 20, "strong", "more often")
    assert analyze.describe(alpha, result["positive"]) == "alpha (segment): 18 of 20 replied (90%), against 2 of 20 elsewhere (10%)."
    with pytest.raises(ValueError, match="not a goal"):
        analyze.patterns(outreach, goal="happy")


def test_a_column_that_restates_the_outcome_is_not_a_pattern(con, tmp_path):
    rows = [{"Deal Name": f"D{i}", "Deal Stage": "Closed Won" if i % 2 else "Closed Lost",
             "Closed Reason": "Good fit" if i % 2 else "Chose a rival"} for i in range(20)]
    ingest.import_csv(con, write_csv(tmp_path / "deals.csv", rows))
    found = analyze.patterns(con, goal="won")
    assert "closed_reason" not in {p["dimension"] for p in found["patterns"]}


def test_a_column_that_restates_the_outcome_is_named_as_skipped_and_others_stay(con, tmp_path):
    rows = [{"Deal Name": f"D{i}", "Deal Stage": "Closed Won" if i % 2 else "Closed Lost",
             "Closed Reason": "Good fit" if i % 2 else "Chose a rival",
             "Funding Stage": "seed" if i % 4 < 2 else "series a",
             "Reason for evaluating": "cost" if i % 3 else "speed"} for i in range(40)]
    ingest.import_csv(con, write_csv(tmp_path / "deals.csv", rows))
    found = analyze.patterns(con, goal="won")
    assert {"dimension": "closed_reason", "reason": "it restates whether the deal was won or lost"} in found["skipped"]
    assert not {"funding_stage", "reason_for_evaluating"} & {s["dimension"] for s in found["skipped"]}


def test_a_probability_column_is_not_listed_as_a_pattern(con):
    rows = [{"_id": f"D{i}", "name": f"D{i}", "stage": "Closed Won" if i % 2 else "Closed Lost",
             "deal_probability": "100" if i % 2 else "0", "weighted_amount": "w1" if i % 2 else "w0",
             "forecast_category": "commit" if i % 2 else "omitted", "industry": "alpha" if i < 10 else "beta"}
            for i in range(20)]
    ingest.import_rows(con, "deal", rows, "t")
    result = analyze.patterns(con)
    assert not {p["dimension"] for p in result["patterns"]} & {"deal_probability", "weighted_amount", "forecast_category"}
    skipped = {s["dimension"] for s in result["skipped"]}
    assert {"deal_probability", "weighted_amount", "forecast_category"} <= skipped


@pytest.mark.parametrize("name", ["hs_projected_amount", "hs_date_entered_closedwon", "hs_date_exited_closedlost",
                                  "projected_revenue"])
def test_a_hubspot_column_that_restates_the_outcome_is_skipped(name):
    """Audit minor 3: these passed the name rule."""
    assert analyze.OUTCOME_LIKE.search(name)


@pytest.mark.parametrize("name", ["industry", "lead_source", "projector_model", "company_size"])
def test_ordinary_columns_still_pass_the_name_rule(name):
    assert not analyze.OUTCOME_LIKE.search(name)


def test_a_lifecycle_stage_column_is_named_as_skipped(con):
    rows = [{"_id": f"D{i}", "name": f"D{i}", "stage": "Closed Won" if i % 2 else "Closed Lost",
             "lifecycle_stage": "customer" if i % 2 else "lead", "industry": "alpha" if i < 10 else "beta"} for i in range(20)]
    ingest.import_rows(con, "deal", rows, "t")
    skipped = {s["dimension"] for s in analyze.patterns(con)["skipped"]}
    assert "lifecycle_stage" in skipped and "industry" not in skipped
    assert analyze.OUTCOME_LIKE.search("lifecyclestage") and not analyze.OUTCOME_LIKE.search("industry")


def test_seller_text_never_changes_patterns_win_loss_or_tallies(con, tmp_path):
    import json
    from pathlib import Path

    from hunter import query, sample

    sample.generate(tmp_path / "s", deals=120, accounts=30)
    sample.load(con, tmp_path / "s")

    def snapshot():
        dims = analyze.win_loss(con)["dimensions"]
        out = {"patterns": analyze.patterns(con), "tallies": analyze.fact_tallies(con),
               "win_loss": {d: analyze.win_loss(con, d or None) for d in ["", *dims]}}
        return json.dumps(out, sort_keys=True, default=sorted)

    before, unread_before = snapshot(), query.status(con)["gaps"]["conversations_not_read"]
    ingest.import_product_docs(con, Path(__file__).parent / "fixtures" / "product_docs", "Route Planner")
    doc = con.execute("SELECT id, prop_source FROM object WHERE key LIKE 'product_doc:%' ORDER BY id").fetchone()
    with pytest.raises(ValueError, match="your own text"):
        facts.record(con, doc["id"], [{"type": "objection", "value": "complexity", "quote": COMPLEX}])
    won = con.execute("SELECT id FROM object WHERE type='deal' AND json_extract(props, '$.outcome')='won'").fetchone()["id"]
    src = json.loads(doc["prop_source"])["file"]
    for target in (won, doc["id"]):  # facts that reached a product doc by a path that skips facts.record
        con.execute("INSERT INTO fact(object_id, predicate, value, status, source_record_id, quote, created_at, created_by)"
                    " VALUES (?, 'objection', 'complexity', 'extracted', ?, 'Honestly, the implementation looks complex', '', 'sql')",
                    (target, src))
    assert snapshot() == before
    assert query.status(con)["gaps"]["conversations_not_read"] == unread_before
    assert not any(r["key"].startswith("product_doc:") for r in facts.unread(con))


# --- fix round 1: the fence is an allow-list ---------------------------------------------

def _shot(con, tallies=True):
    import json

    dims = analyze.win_loss(con)["dimensions"]
    return json.dumps({"deals": analyze.deals(con), "patterns": analyze.patterns(con), "tallies": analyze.fact_tallies(con) if tallies else None,
                       "win_loss": {d: analyze.win_loss(con, d or None) for d in ["", *dims]}}, sort_keys=True, default=sorted)


def _fact(con, obj, src, quote="Honestly, the implementation looks complex"):
    con.execute("INSERT INTO fact(object_id, predicate, value, status, source_record_id, quote, created_at, created_by)"
                " VALUES (?, 'objection', 'complexity', 'extracted', ?, ?, '', 'sql')", (obj, src, quote))


def _won(con):
    return con.execute("SELECT id FROM object WHERE type='deal' AND json_extract(props, '$.outcome')='won'").fetchone()["id"]


def _extra_interaction(con, kind, key, deal):
    """An interaction of a kind, with its own source record, linked to a deal by hand."""
    src = con.execute("INSERT INTO source_record(source, kind, source_id, payload, text, imported_at, content_hash)"
                      " VALUES ('t', ?, ?, '{}', 'some words', '', ?)", (kind, key, key)).lastrowid
    obj = con.execute("INSERT INTO object(type, key, name, props, prop_source, updated_at)"
                      " VALUES ('interaction', ?, ?, ?, ?, '')",
                      (key, key, '{"kind": "%s"}' % kind, '{"file": %d}' % src)).lastrowid
    con.execute("INSERT INTO link(type, from_id, to_id) VALUES ('interaction_deal', ?, ?)", (obj, deal))
    return obj, src


def test_a_product_doc_read_event_never_marks_a_deal_s_calls_as_read(forty):
    from pathlib import Path

    before = [d["calls_read"] for d in analyze.deals(forty)]
    ingest.import_product_docs(forty, Path(__file__).parent / "fixtures" / "product_docs", "Route Planner")
    doc = forty.execute("SELECT id FROM object WHERE key LIKE 'product_doc:%' ORDER BY id").fetchone()["id"]
    forty.execute("INSERT INTO link(type, from_id, to_id) VALUES ('interaction_deal', ?, ?)", (doc, _won(forty)))
    from hunter import store
    store.log(forty, "interaction_read", "t", interaction_id=doc, saved=0, refused=0)
    assert [d["calls_read"] for d in analyze.deals(forty)] == before
    assert not any(d["calls_read"] for d in analyze.deals(forty))


def test_an_interaction_stored_before_kinds_existed_is_buyer_evidence(world):
    interaction = world.execute("SELECT id, prop_source FROM object WHERE key='files:calls/a.md'").fetchone()
    world.execute("UPDATE object SET props=json_remove(props, '$.kind') WHERE id=?", (interaction["id"],))
    assert "kind" not in world.execute("SELECT props FROM object WHERE id=?", (interaction["id"],)).fetchone()["props"]
    facts.record(world, interaction["id"], [{"type": "objection", "value": "complexity", "quote": COMPLEX}])
    buyer, sources = analyze.evidence(world)
    assert interaction["id"] in buyer
    assert analyze.fact_tallies(world)["objection"][0]["won"] == 1


def test_a_fact_on_an_orphaned_source_record_is_not_counted(world):
    before = _shot(world)
    src = world.execute("INSERT INTO source_record(source, kind, source_id, payload, text, imported_at, content_hash)"
                        " VALUES ('slack', 'slack_thread', 'C9/1', '{}', 'x', '', 'h')").lastrowid
    _fact(world, _won(world), src)
    assert _shot(world) == before


def test_feedback_is_buyer_evidence_but_stays_out_of_won_versus_lost(world):
    before = _shot(world, tallies=False)
    obj, src = _extra_interaction(world, "feedback", "feedback:1", _won(world))
    _fact(world, _won(world), src)
    from hunter import store
    store.log(world, "interaction_read", "t", interaction_id=obj, saved=1, refused=0)
    assert _shot(world, tallies=False) == before  # the tallies do count feedback, under "not a deal"
    assert "feedback" in analyze.BUYER_EVIDENCE and obj not in analyze.evidence(world)[0]


def inbound_file(tmp_path):
    lines = ["Created At,Company,Website,Work Email,First Name,Last Name,Job Title,Lead Source,Status,Employees,UTM Campaign"]
    for i in range(16):
        won = i < 8
        lines.append(f"2026-09-01,Co{i},co{i}.example,p{i}@co{i}.example,P,Q,Owner,{'Demo form' if won else 'Pricing page'},"
                     f"{'Closed won' if won else 'Closed lost'},40,")
    path = tmp_path / "inbound-many.csv"
    path.write_text("\n".join(lines) + "\n")
    return path


def test_excluding_a_source_leaves_its_deals_out_and_excluding_none_discloses_every_source(forty, tmp_path):
    from hunter import platforms

    platforms.import_inbound(forty, inbound_file(tmp_path))
    everything = analyze.patterns(forty)
    assert everything["counted_by_source"]["inbound"] == 16 and "t" in everything["counted_by_source"]
    assert any(p["dimension"] == "channel" for p in everything["patterns"])
    left = analyze.patterns(forty, exclude_origins=("inbound",))
    assert "inbound" not in left["counted_by_source"] and left["counted_by_source"] == {"t": 40}
    assert not any(p["dimension"] == "channel" for p in left["patterns"])
    assert "inbound" not in analyze.win_loss(forty, exclude_origins=("inbound",))["counted_by_source"]
    assert analyze.win_loss(forty)["counted_by_source"]["inbound"] == 16


def test_a_crm_imported_as_hubspot_is_told_apart_from_hubspot_sequences_by_origin(con, tmp_path):
    from hunter import platforms

    rows = [{"_id": f"C{i}", "name": f"C{i}", "stage": "Closed Won" if i < 6 else "Closed Lost", "industry": "alpha" if i < 6 else "beta"}
            for i in range(12)]
    ingest.import_rows(con, "deal", rows, "hubspot")
    lines = ["Email,Campaign,Status,Sent Date"] + [f"p{i}@co{i}.example,Spring,{'replied' if i < 8 else 'sent'},2026-10-01" for i in range(12)]
    path = tmp_path / "hubspot-seq.csv"
    path.write_text("\n".join(lines) + "\n")
    platforms.import_outbound(con, path, "hubspot")
    counted = analyze.win_loss(con, goal="replied")["counted_by_source"]
    assert "hubspot (sequences)" in counted
    both = analyze.win_loss(con)["counted_by_source"]
    assert both == {"hubspot": 12}  # the default goal counts the CRM's deals; sequences count for replied
    crm = analyze.win_loss(con, source="hubspot")["counted_by_source"]
    assert crm == {"hubspot": 12}
    kept = analyze.patterns(con, exclude_origins=analyze.IMPORTED_ORIGINS)
    assert kept["counted_by_source"] == {"hubspot": 12}
    assert any(p["value"] == "alpha" for p in kept["patterns"])
