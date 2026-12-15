import json

import pytest
from conftest import (WIKIDATA_FILTERS, WikidataStandIn, approved_plan, haulier, owner_material, plan_checks,
                      plan_inputs, run_plan, save_settings)

from hunter import actions, checks
from hunter_outreach import find, plan, sb


def events(con, type_):
    return [json.loads(r[0]) for r in con.execute("SELECT payload FROM event WHERE type=? ORDER BY id", (type_,))]


async def test_the_options_hold_what_a_plan_is_made_from(con):
    sources = await owner_material(con)
    wd = WikidataStandIn(labels=[("Q7058", "road freight transport", "transport of goods by road")])
    out = await find.options(con, "road freight", http=wd.client())
    assert out["wikidata"]["items"][0]["qid"] == "Q7058" and out["plan"] is None
    assert {s["source_id"] for s in out["owner_sources"]} >= set(sources.values())
    assert out["plan_rules"] == plan.RULES and out["buyer_quotes"] == [] and set(out["patterns"]) == {"won", "meeting", "replied"}
    nothing = await find.options(con, "zzz", http=WikidataStandIn().client())
    assert nothing["wikidata"]["items"] == [] and "no id is guessed" in nothing["wikidata"]["note"]
    with pytest.raises(ValueError, match="letters, digits, spaces and hyphens"):
        await find.options(con, "freight\" }", http=WikidataStandIn().client())


async def test_a_wikidata_segment_preview_shows_filters_estimate_cost_skew_and_the_split(con):
    _, v = await approved_plan(con)
    shown = await find.preview_segment(con, {"segment": "UK haulage", "count": 30, "max_spend": 0},
                                       http=WikidataStandIn(count=140).client())
    said = shown["will_happen"]
    assert "road freight transport (Q7058)" in said and "GB" in said and "50 to 500 employees" in said
    assert "estimates 140 matching companies" in said and "cost of $0" in said
    assert "Wikidata lists mostly larger, well-known companies" in said and "This batch's split" in said
    assert [a["slots"] for a in shown["split"]] == [10, 10]
    stored = json.loads(con.execute("SELECT payload FROM proposal ORDER BY id DESC LIMIT 1").fetchone()[0])
    assert stored["inputs"]["estimate_companies"] == 140 and stored["inputs"]["provider"] == "wikidata"
    assert len(events(con, "gtm_allocation")) == 1


async def test_a_failed_count_estimate_still_shows_the_preview(con):
    await approved_plan(con)
    shown = await find.preview_segment(con, {"segment": "UK haulage", "count": 30, "max_spend": 0},
                                       http=WikidataStandIn(refusals=[(503, 600)]).client())
    assert "Wikidata did not give a count in time" in shown["will_happen"]


async def test_an_approved_wikidata_search_adds_companies_and_ties_them_to_the_segment(con):
    _, v = await approved_plan(con)
    wd = WikidataStandIn(items=[haulier(1), haulier(2, websites=["https://facebook.com/h2"]), haulier(3)])
    shown = await find.preview_segment(con, {"segment": "UK haulage", "count": 30, "max_spend": 0}, http=wd.client())
    done = actions.run(con, shown["preview_id"], "test")
    out = await find.after_run(con, done, http=wd.client())
    assert (out["found"], out["new_companies"], out["skipped_without_own_site"]) == (2, 2, 1)
    assert sorted(lead["domain"] for lead in checks.leads(con)) == ["haulier1.example", "haulier3.example"]
    assert {r["source"] for r in sb.rows("SELECT source FROM companies")} == {"wikidata"}
    (found,) = events(con, "gtm_found")
    assert found["segment"] == v["segments"][0]["id"] and len(found["companies"]) == 2 and found["provider"] == "wikidata"
    assert events(con, "companies_found")[0]["segment"] == v["segments"][0]["id"]


async def test_a_wikidata_search_that_is_refused_says_why_and_logs_the_error(con):
    await approved_plan(con)
    shown = await find.preview_segment(con, {"segment": "UK haulage", "count": 30, "max_spend": 0},
                                       http=WikidataStandIn().client())
    done = actions.run(con, shown["preview_id"], "test")
    out = await find.after_run(con, done, http=WikidataStandIn(items=[haulier(1)], refuse_from=0).client())
    assert out["found"] == 0 and "wait 600 seconds" in out["note"] and "OpenStreetMap" in out["note"]
    assert "wait 600 seconds" in events(con, "companies_found")[0]["error"]
    assert checks.leads(con) == []


async def test_a_segment_search_keeps_to_the_plan_s_spend_cap_and_its_segments(con):
    await approved_plan(con)
    wd = WikidataStandIn()
    with pytest.raises(ValueError, match="spend cap"):
        await find.preview_segment(con, {"segment": "UK haulage", "count": 30, "max_spend": 5}, http=wd.client())
    with pytest.raises(ValueError, match="no segment 'Scotland'"):
        await find.preview_segment(con, {"segment": "Scotland", "count": 30, "max_spend": 0}, http=wd.client())


async def test_an_owner_list_segment_is_brought_in_as_a_list_with_its_segment(con, tmp_path):
    owner_list = {"name": "Owner's list", "source": "owner_list", "size_band": "", "titles": ["Finance manager"]}
    _, v = await approved_plan(con)
    sources = await owner_material(con)
    v2 = run_plan(con, plan_inputs(sources, v["check_set"], segments=[owner_list],
                                   arms=[{"segment": "Owner's list", "angle": a["angle"], "status": "live"}
                                         for a in plan_inputs(sources, 0)["arms"]]))
    with pytest.raises(ValueError, match="outreach_import_list"):
        await find.preview_segment(con, {"segment": "Owner's list", "count": 5, "max_spend": 0})
    path = tmp_path / "list.csv"
    path.write_text("Company Name,Website\nHaulier One,https://haulier1.example/\n")
    out = await find.import_list(con, str(path), segment="Owner's list")
    assert out["added"] == 1 and "note" not in out
    assert events(con, "gtm_found")[0]["segment"] == v2["segments"][0]["id"]
    bare = await find.import_list(con, str(path))
    assert "no segment" in bare["note"]


async def test_the_plan_changing_after_a_search_was_shown_stops_it(con):
    sources, v = await approved_plan(con)
    shown = await find.preview_segment(con, {"segment": "UK haulage", "count": 30, "max_spend": 0},
                                       http=WikidataStandIn().client())
    run_plan(con, plan_inputs(sources, v["check_set"], batch_size=30))
    with pytest.raises(ValueError, match="The plan changed after this search was shown"):
        actions.run(con, shown["preview_id"], "test")


async def test_wikidata_needs_a_plan_and_a_plan_needs_a_segment_search(con):
    from conftest import save_target

    save_settings(con)
    save_target(con)
    with pytest.raises(ValueError, match="needs a plan segment"):
        find.preview(con, {"provider": "wikidata", "count": 10, "max_spend": 0})
    shown = find.preview(con, {"provider": "osm", "count": 10, "max_spend": 0})
    await approved_plan(con)
    with pytest.raises(ValueError, match="search one of its segments"):
        actions.run(con, shown["preview_id"], "test")
