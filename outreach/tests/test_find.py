from types import SimpleNamespace

import pytest
from conftest import TARGET, save_settings, save_target

from hunter import actions, checks
from hunter_outreach import find, keychain, sb, target


def test_a_target_is_saved_only_through_a_preview_and_needs_an_offer(con):
    shown = actions.preview(con, "save_target", 0, TARGET)
    assert "dentist" in shown["will_happen"] and "Nothing is searched or sent" in shown["will_happen"]
    assert target.current(con) is None
    actions.run(con, shown["preview_id"], "test")
    assert target.current(con)["titles"] == ["Owner", "Practice manager"]
    with pytest.raises(ValueError, match="offer"):
        actions.preview(con, "save_target", 0, {**TARGET, "offer": "x"})
    with pytest.raises(ValueError, match="places"):
        actions.preview(con, "save_target", 0, {**TARGET, "cities": []})


async def test_the_options_list_free_and_ready_sources_first(con):
    out = await find.options(con)
    assert out["providers"][0]["key"] == "osm" and out["providers"][0]["configured"]
    assert out["providers"][1]["key"] == "wikidata" and out["providers"][1]["caveat"].startswith("Wikidata lists")
    assert all(set(p) >= {"key", "label", "configured", "env_keys"} for p in out["providers"])


def test_a_search_preview_shows_the_provider_and_sellbird_s_cost_estimate(con):
    save_settings(con)
    save_target(con)
    shown = find.preview(con, {"provider": "osm", "count": 30, "max_spend": 0})
    assert "OpenStreetMap" in shown["will_happen"] and "$0.00" in shown["will_happen"]
    assert "Nothing is sent" in shown["will_happen"]
    assert "dentist" in shown["will_happen"] and "Denver, CO" in shown["will_happen"]


async def test_an_openstreetmap_search_credits_its_map_data_under_the_odbl(con):
    save_settings(con)
    save_target(con)
    shown = find.preview(con, {"provider": "osm", "count": 30, "max_spend": 0})
    assert "Map data \u00a9 OpenStreetMap contributors (ODbL)." in shown["will_happen"]
    by_key = {p["key"]: p for p in (await find.options(con))["providers"]}
    assert by_key["osm"]["credit"] == find.OSM_CREDIT and by_key["serper"].get("credit") is None


def test_a_paid_source_without_its_key_or_over_the_allowed_spend_is_refused(con, tmp_path):
    save_settings(con)
    save_target(con)
    with pytest.raises(ValueError, match="SERPER_API_KEY"):
        find.preview(con, {"provider": "serper", "count": 30, "max_spend": 5})
    key = tmp_path / "k.txt"
    key.write_text("abc")
    keychain.save_key("SERPER_API_KEY", str(key))
    with pytest.raises(ValueError, match="more than the \\$0.00 allowed"):
        find.preview(con, {"provider": "serper", "count": 30, "max_spend": 0})
    with pytest.raises(ValueError, match="1 to 50"):
        find.preview(con, {"provider": "osm", "count": 500, "max_spend": 0})


def test_searching_needs_a_target(con):
    save_settings(con)
    with pytest.raises(ValueError, match="Save a target first"):
        find.preview(con, {"provider": "osm", "count": 10, "max_spend": 0})


async def test_an_approved_search_runs_sellbird_s_discovery_and_its_companies_become_leads(con, monkeypatch):
    save_settings(con)
    save_target(con)
    calls = []

    async def fake_discovery(state, config, provider_key="osm", queries=None, max_spend=1.0, dry_run=False):
        calls.append({"provider": provider_key, "spend": max_spend, "industries": config.icp.industries,
                      "signals": await state.confirmed_signal_codes()})
        await state.add_company(sb.Company(name="Lakeview Dental", domain="lakeview.example",
                                           website="https://lakeview.example", location="Denver, CO", source="discover:osm"))
        return SimpleNamespace(found=1, new_companies=1, known_companies=0, excluded=0, junk=0, actual_cost=0.0,
                               stopped="", errors=[])

    monkeypatch.setattr(sb, "run_discovery", fake_discovery)
    shown = find.preview(con, {"provider": "osm", "count": 10, "max_spend": 0})
    done = actions.run(con, shown["preview_id"], "test")
    out = await find.after_run(con, done)
    assert out["new_companies"] == 1 and calls[0]["provider"] == "osm" and calls[0]["spend"] == 0
    assert calls[0]["industries"] == ["dentist"] and "FOUND_IN_SERP" in calls[0]["signals"]
    assert [lead["name"] for lead in checks.leads(con)] == ["Lakeview Dental"]
    assert con.execute("SELECT COUNT(*) FROM event WHERE type='companies_found'").fetchone()[0] == 1
    assert out["credit"] == find.OSM_CREDIT  # OpenStreetMap's data comes with its credit


async def test_a_failed_search_is_logged_and_changes_nothing_else(con, monkeypatch):
    save_settings(con)
    save_target(con)

    async def broken(*args, **kwargs):
        raise RuntimeError("overpass down")

    monkeypatch.setattr(sb, "run_discovery", broken)
    shown = find.preview(con, {"provider": "osm", "count": 10, "max_spend": 0})
    out = await find.after_run(con, actions.run(con, shown["preview_id"], "test"))
    assert "overpass down" in out["error"] and checks.leads(con) == []


async def test_a_list_the_owner_hands_over_becomes_leads_and_skips_rows_without_a_site_of_their_own(con, tmp_path):
    path = tmp_path / "list.csv"
    path.write_text("Company Name,Website,City\nLakeview Dental,https://www.lakeview.example/,\"Denver, CO\"\n"
                    "Page Only,https://facebook.com/pageonly,Denver\nNo Site,,Denver\n")
    out = await find.import_list(con, str(path))
    assert out["added"] == 1 and len(out["skipped"]) == 2
    assert [lead["domain"] for lead in checks.leads(con)] == ["lakeview.example"]
    again = await find.import_list(con, str(path))
    assert again["added"] == 0 and again["known"] == 1


def test_a_target_saved_again_after_the_preview_stops_the_search(con):
    save_settings(con)
    save_target(con)
    shown = find.preview(con, {"provider": "osm", "count": 10, "max_spend": 0})
    save_target(con, cities=["Boulder, CO"])
    with pytest.raises(ValueError, match="target changed"):
        actions.run(con, shown["preview_id"], "test")


def test_a_search_must_be_previewed_with_find_preview(con):
    save_settings(con)
    save_target(con)
    with pytest.raises(ValueError, match="Preview the search with outreach_preview"):
        actions.preview(con, "find_companies", 0, {"provider": "osm", "count": 10, "max_spend": 0})


async def test_a_paid_search_runs_with_the_approved_spend(con, monkeypatch, tmp_path):
    save_settings(con)
    save_target(con)
    key = tmp_path / "k.txt"
    key.write_text("abc")
    keychain.save_key("SERPER_API_KEY", str(key))
    calls = []

    async def fake_discovery(state, config, provider_key="osm", queries=None, max_spend=1.0, dry_run=False):
        calls.append({"spend": max_spend, "queries": queries})
        return SimpleNamespace(found=0, new_companies=0, known_companies=0, excluded=0, junk=0, actual_cost=0.0,
                               stopped="", errors=[])

    monkeypatch.setattr(sb, "run_discovery", fake_discovery)
    shown = find.preview(con, {"provider": "serper", "count": 10, "max_spend": 5})
    out = await find.after_run(con, actions.run(con, shown["preview_id"], "test"))
    assert calls[0]["spend"] == 5 and "error" not in out
