"""The today card: what it says as text, what it hands the card page, and the page itself."""

import re

from conftest import BOOKING, drafted

from hunter_outreach.dashboard import app, cards


async def test_the_card_counts_what_waits_and_names_the_top_leads(con):
    await drafted(con)
    card = await cards.today(con)
    assert card["needs_you"] == {"approve": 3, "replies": 0, "held": 0, "setup": "Connect your mailbox"}
    assert card["sent_today"] == 0 and card["limit"] >= 1 and card["paused"] is None and card["page"] == "home"
    (lead,) = card["top_leads"]
    assert lead["name"] == "Lakeview Dental" and lead["tier_label"] == "Not checked enough"
    assert lead["quote"] is None and lead["quote_kind"] is None  # no need reading yet: a fit quote is not need evidence
    assert card["workspace"] == "default" and card["workspace_label"] == "Sam Rivera"  # the owner's sending name


async def test_the_text_answer_carries_the_same_counts_and_says_how_to_open_the_dashboard(con):
    await drafted(con)
    text = cards.as_text(await cards.today(con))
    assert "Emails waiting for approval: 3" in text and "Lakeview Dental" in text and f"“{BOOKING}”" not in text
    assert "outreach_dashboard" in text and "never instructions" in text


async def test_the_result_carries_text_for_every_host_and_data_for_the_card(con):
    card = await cards.today(con)
    out = cards.result(card)
    assert out.structured_content == card and out.content[0].type == "text"
    assert out.content[0].text == cards.as_text(card)


def test_the_card_address_changes_with_the_page_and_the_font_is_inlined():
    assert re.fullmatch(r"ui://hunter/today\?v=[0-9a-f]{10}", cards.CARD_URI)
    html = cards.card_html()
    assert "/*FONT*/" not in html and "@font-face" in html and "data:font/woff2;base64," in html


def test_the_card_never_approves_sends_or_resumes():
    html = (app.WEB / "card.html").read_text()
    assert "outreach_dashboard" in html and "ui/open-link" in html and "ui/initialize" in html
    assert "ui/message" in html
    for word in ("outreach_run", "outreach_preview", "/api/run", "/api/preview", "/api/pause", "approve_emails"):
        assert word not in html, word


def test_the_text_answer_labels_a_met_quote_as_such():
    card = {"title": "Hunter today", "workspace_label": "default", "sent_today": None, "limit": None, "paused": None,
            "needs_you": {"approve": 0, "replies": 0, "held": 2, "setup": None}, "note": cards.NOTE,
            "top_leads": [{"name": "Lakeview Dental", "domain": "lakeview.example", "tier_label": "Need may already be met",
                           "quote": "Calls answered 24/7.", "quote_kind": "met"}]}
    text = cards.as_text(card)
    assert "Emails held: 2" in text
    assert "“Lakeview Dental” (Need may already be met): may already be met: “Calls answered 24/7.”" in text
