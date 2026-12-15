import asyncio

import pytest
from conftest import ROAD_FREIGHT, WIKIDATA_FILTERS, Sleeps, WikidataStandIn, haulier

from hunter_outreach import pages, wikidata


async def test_the_query_carries_the_ids_codes_and_band_asked_for_and_nothing_else():
    wd = WikidataStandIn(items=[haulier(1)])
    await wikidata.search(WIKIDATA_FILTERS, 10, http=wd.client())
    query = wd.queries[0]
    assert "VALUES ?industry { wd:Q7058 }" in query and 'VALUES ?code { "GB" }' in query
    assert "FILTER(?employees >= 50 && ?employees <= 500)" in query and "OPTIONAL { ?item wdt:P1128" not in query
    assert "wdt:P856 ?website" in query and "FILTER NOT EXISTS { ?item wdt:P576 ?dissolved }" in query
    assert "road freight" not in query  # the label is shown, never queried
    assert query.endswith("ORDER BY ?item LIMIT 100 OFFSET 0")


def test_without_a_band_employees_are_optional():
    query = wikidata.company_query({**WIKIDATA_FILTERS, "employees": None})
    assert "OPTIONAL { ?item wdt:P1128 ?employees }" in query and "FILTER(?employees" not in query


@pytest.mark.parametrize("filters, message", [
    ({**WIKIDATA_FILTERS, "industries": [{"qid": "Q1 } ; DELETE", "label": "x"}]}, "not a Wikidata id"),
    ({**WIKIDATA_FILTERS, "industries": []}, "1 to 5 industries"),
    ({**WIKIDATA_FILTERS, "countries": ["GBR"]}, "two-letter ISO codes"),
    ({**WIKIDATA_FILTERS, "countries": ['G"']}, "two-letter ISO codes"),
    ({**WIKIDATA_FILTERS, "employees": {"min": 500, "max": 50}}, "employee band"),
    ({**WIKIDATA_FILTERS, "employees": {"min": "50", "max": 500}}, "employee band"),
])
def test_filters_that_are_not_ids_codes_or_whole_numbers_are_refused(filters, message):
    with pytest.raises(ValueError, match=message):
        wikidata.validate_filters(filters)


@pytest.mark.parametrize("text", ['freight" } ; ?x ?y ?z', "road_freight", "x" * 61, "", "haulage\\n{"])
async def test_label_search_text_with_anything_but_letters_digits_spaces_and_hyphens_is_refused_before_any_request(text):
    wd = WikidataStandIn()
    with pytest.raises(ValueError, match="letters, digits, spaces and hyphens"):
        await wikidata.search_labels(text, http=wd.client())
    assert wd.queries == []


async def test_label_search_returns_ids_labels_and_descriptions():
    wd = WikidataStandIn(labels=[("Q7058", "road freight transport", "transport of goods by road")])
    out = await wikidata.search_labels("road freight", http=wd.client())
    assert out == [{"qid": "Q7058", "label": "road freight transport", "description": "transport of goods by road"}]
    assert 'mwapi:search "road freight"' in wd.queries[0] and wd.agents == {pages.USER_AGENT}


async def test_the_user_agent_is_hunterbot_with_the_project_url_and_nothing_of_the_owner_s():
    wd = WikidataStandIn(items=[haulier(1)])
    await wikidata.search(WIKIDATA_FILTERS, 5, http=wd.client())
    (agent,) = wd.agents
    assert agent == pages.USER_AGENT and agent.startswith("HunterBot/") and "github.com/hunterai-inc/hunter" in agent
    assert "owner.example" not in agent and "@" not in agent


async def test_rows_without_a_website_of_their_own_are_skipped_and_several_websites_give_one_company():
    wd = WikidataStandIn(items=[
        haulier(1, websites=["https://www.haulier1.example/", "https://haulier1-shop.example/"]),
        haulier(2, websites=["https://www.facebook.com/haulier2"]),
        haulier(3)])
    out = await wikidata.search(WIKIDATA_FILTERS, 10, http=wd.client())
    assert [(c["qid"], c["domain"]) for c in out["companies"]] == [("Q9001", "haulier1-shop.example"),
                                                                   ("Q9003", "haulier3.example")]
    assert out["skipped"] == 1 and out["stopped"] == ""


async def test_a_search_pages_by_100_and_stops_once_the_count_asked_for_is_reached():
    wd = WikidataStandIn(items=[haulier(n) for n in range(1, 251)])
    out = await wikidata.search(WIKIDATA_FILTERS, 150, http=wd.client())
    assert len(out["companies"]) == 150 and out["pages"] == 2
    assert [q.rsplit("OFFSET ", 1)[1] for q in wd.queries] == ["0", "100"]


async def test_only_one_query_is_in_flight_at_once():
    wd = WikidataStandIn(delay=0.05)
    await asyncio.gather(*(wikidata.estimate(WIKIDATA_FILTERS, http=wd.client()) for _ in range(3)))
    assert len(wd.queries) == 3 and wd.most_in_flight == 1


async def test_a_429_with_a_short_retry_after_waits_once_then_succeeds():
    wd, sleeps = WikidataStandIn(items=[haulier(1)], refusals=[(429, 5)]), Sleeps()
    out = await wikidata.search(WIKIDATA_FILTERS, 5, http=wd.client(), sleep=sleeps)
    assert sleeps.calls == [5] and len(out["companies"]) == 1 and out["stopped"] == ""


async def test_a_503_asking_for_a_long_wait_stops_and_says_when_to_try_again():
    wd, sleeps = WikidataStandIn(items=[haulier(1)], refusals=[(503, 600)]), Sleeps()
    out = await wikidata.search(WIKIDATA_FILTERS, 5, http=wd.client(), sleep=sleeps)
    assert sleeps.calls == [] and out["companies"] == []
    assert "wait 600 seconds" in out["stopped"] and "Try again after" in out["stopped"]


async def test_a_refusal_part_way_keeps_the_companies_from_the_pages_already_read():
    wd = WikidataStandIn(items=[haulier(n) for n in range(1, 251)], refuse_from=1)
    out = await wikidata.search(WIKIDATA_FILTERS, 200, http=wd.client(), sleep=Sleeps())
    assert len(out["companies"]) == 100 and out["pages"] == 1 and "wait 600 seconds" in out["stopped"]


async def test_a_second_refusal_stops_the_search():
    wd = WikidataStandIn(items=[haulier(1)], refusals=[(429, 5), (429, 5)])
    out = await wikidata.search(WIKIDATA_FILTERS, 5, http=wd.client(), sleep=Sleeps())
    assert out["companies"] == [] and "wait 5 seconds" in out["stopped"] and len(wd.queries) == 2


async def test_a_timeout_stops_the_search(monkeypatch):
    monkeypatch.setattr(wikidata, "TIMEOUT", 0.05)
    slow = WikidataStandIn(items=[haulier(1)], delay=0.5)
    out = await wikidata.search(WIKIDATA_FILTERS, 5, http=slow.client())
    assert out["companies"] == [] and "within 60 seconds" in out["stopped"]


async def test_an_answer_over_5_mb_is_not_read():
    out = await wikidata.search(WIKIDATA_FILTERS, 5, http=WikidataStandIn(huge=True).client())
    assert out["companies"] == [] and "larger than 5 MB" in out["stopped"]


async def test_the_count_estimate_is_a_whole_number_or_none_when_wikidata_gives_none():
    assert await wikidata.estimate(WIKIDATA_FILTERS, http=WikidataStandIn(count=140).client()) == 140
    refused = WikidataStandIn(refusals=[(503, 600)])
    assert await wikidata.estimate(WIKIDATA_FILTERS, http=refused.client()) is None
    assert "COUNT(DISTINCT ?item)" in refused.queries[0]


def test_the_description_names_labels_codes_and_the_band():
    text = wikidata.describe(wikidata.validate_filters(WIKIDATA_FILTERS))
    assert "“road freight transport” (Q7058)" in text and "GB" in text and "50 to 500 employees" in text
    assert ROAD_FREIGHT["qid"] in text


def _answering(body):
    """A Wikidata stand-in that answers every query with status 200 and this JSON body."""
    import httpx

    return httpx.AsyncClient(transport=httpx.MockTransport(lambda request: httpx.Response(200, json=body)))


@pytest.mark.parametrize("body", [[], [{"results": {"bindings": []}}], {"results": []}, {"results": {"bindings": {}}},
                                  {"results": {"bindings": ["a row that is not a dict"]}}, "text"])
async def test_a_200_answer_that_is_not_the_expected_shape_stops_the_search_and_says_so(body):
    out = await wikidata.search(WIKIDATA_FILTERS, 5, http=_answering(body))
    assert out["companies"] == [] and out["pages"] == 0 and "could not be read" in out["stopped"]
    assert await wikidata.estimate(WIKIDATA_FILTERS, http=_answering(body)) is None
    with pytest.raises(wikidata.WikidataError, match="could not be read"):
        await wikidata.search_labels("road freight", http=_answering(body))


@pytest.mark.parametrize("employees", ["inf", "-inf", "nan", "lots"])
async def test_an_employee_count_that_is_not_a_finite_number_is_skipped_and_the_company_kept(employees):
    wd = WikidataStandIn(items=[haulier(1, employees=employees), haulier(2)])
    out = await wikidata.search(WIKIDATA_FILTERS, 5, http=wd.client())
    assert [(c["qid"], c["employees"]) for c in out["companies"]] == [("Q9001", None), ("Q9002", 120)]
    assert out["stopped"] == ""


async def test_an_unexpected_error_part_way_keeps_the_pages_already_read(monkeypatch):
    wd = WikidataStandIn(items=[haulier(n) for n in range(1, 251)])
    real, calls = wikidata.ask, []

    async def flaky(query, web, sleep):
        calls.append(query)
        if len(calls) == 2:
            raise RuntimeError("something unexpected")
        return await real(query, web, sleep)

    monkeypatch.setattr(wikidata, "ask", flaky)
    out = await wikidata.search(WIKIDATA_FILTERS, 200, http=wd.client())
    assert len(out["companies"]) == 100 and out["pages"] == 1
    assert "RuntimeError: something unexpected" in out["stopped"]


async def test_a_company_with_no_english_label_is_named_in_another_language():
    wd = WikidataStandIn(items=[{"qid": "Q141740028", "labels": {"de": "Schneeglöckchen GmbH"}, "employees": 40,
                                 "websites": ["https://www.snowdrop.example"]}])
    out = await wikidata.search(WIKIDATA_FILTERS, 10, http=wd.client())
    assert out["companies"][0]["name"] == "Schneeglöckchen GmbH"
    assert 'wikibase:language "en,mul,' in wd.queries[0]


async def test_a_company_with_no_label_in_any_language_is_named_by_its_domain_never_its_q_id():
    wd = WikidataStandIn(items=[{"qid": "Q141740028", "labels": {"xx": "unlisted"}, "employees": 40,
                                 "websites": ["https://www.snowdrop.example"]}])
    out = await wikidata.search(WIKIDATA_FILTERS, 10, http=wd.client())
    assert out["companies"][0]["name"] == "snowdrop.example"
