import pytest
from conftest import Sleeps, Web, dental

from hunter_sellbird import pages


async def test_reads_the_home_page_and_the_pages_likely_to_answer_the_checks():
    web = Web({"lakeview.example": dental()})
    async with web.client() as client:
        found = await pages.read_site("lakeview.example", client, sleep=Sleeps())
    assert [p["url"] for p in found] == ["https://lakeview.example/", "https://lakeview.example/booking", "https://lakeview.example/team"]
    assert "We take appointments by phone only." in found[1]["text"]
    assert web.agents == {pages.USER_AGENT} and "github.com/hunterai-inc/hunter" in pages.USER_AGENT


async def test_waits_a_second_between_requests_to_one_site():
    web, sleeps = Web({"lakeview.example": dental()}), Sleeps()
    async with web.client() as client:
        await pages.read_site("lakeview.example", client, sleep=sleeps)
    assert len(sleeps.calls) >= len(web.requests) - 1 and set(sleeps.calls) == {pages.PER_DOMAIN_GAP}


async def test_obeys_robots_txt():
    web = Web({"lakeview.example": dental(robots="User-agent: *\nDisallow: /")})
    async with web.client() as client:
        with pytest.raises(pages.Unreadable, match="robots.txt"):
            await pages.read_site("lakeview.example", client, sleep=Sleeps())
    assert web.requests == ["https://lakeview.example/robots.txt"]


async def test_follows_a_redirect_to_another_host_and_reads_links_there():
    site = dental()
    web = Web({"lakeview.example": {"robots": None, "redirects": {"/": "https://www.lakeview.example/"}},
               "www.lakeview.example": site})
    async with web.client() as client:
        found = await pages.read_site("lakeview.example", client, sleep=Sleeps())
    assert [p["url"] for p in found][1:] == ["https://www.lakeview.example/booking", "https://www.lakeview.example/team"]


@pytest.mark.parametrize("site, why", [
    ({"robots": "", "type": "application/pdf", "pages": {"/": b"%PDF-1.7"}}, "did not answer with a web page"),
    ({"robots": "", "pages": {"/": "<html>" + "x" * (pages.MAX_BYTES + 10) + "</html>"}}, "did not answer with a web page"),
    ({"robots": "", "pages": {"/": "<html><body><div id='root'></div><script>app()</script></body></html>"}}, "almost no text"),
    ({"robots": "", "pages": {}}, "did not answer with a web page"),
])
async def test_a_site_that_cannot_be_read_says_why(site, why):
    web = Web({"lakeview.example": site})
    async with web.client() as client:
        with pytest.raises(pages.Unreadable, match=why):
            await pages.read_site("lakeview.example", client, sleep=Sleeps())


def test_reads_at_most_six_pages():
    links = "".join(f'<a href="/services-{i}">Services {i}</a>' for i in range(10))
    assert len(pages.likely_links(f"<html><body>{links}</body></html>", "https://lakeview.example/")) == pages.MAX_PAGES - 1


def test_text_leaves_out_scripts_and_styles():
    html = "<html><head><style>p{color:red}</style></head><body><p>Open   late</p><script>track()</script></body></html>"
    assert pages.text_of(html) == "Open late"
