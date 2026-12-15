import json
from pathlib import Path

import pytest
from conftest import COMPLEX

from hunter import facts, ingest

DOCS = Path(__file__).parent / "fixtures" / "product_docs"


def docs(con):
    return {r["name"]: r for r in con.execute("SELECT * FROM object WHERE type='interaction' AND key LIKE 'product_doc:%'")}


def doc_text(con, name):
    return con.execute(
        "SELECT s.text FROM object o JOIN source_record s ON s.id=json_extract(o.prop_source, '$.file') WHERE o.name=?", (name,)
    ).fetchone()["text"]


def test_a_docs_folder_becomes_product_docs_linked_to_their_products(con, tmp_path):
    out = ingest.import_path(con, DOCS, kind="product_doc", product="Route Planner")
    assert out["product_docs"]["files"] == 3 and out["product_docs"]["new_or_changed"] == 3
    assert out["product_docs"]["by_product"] == {"Fleet Tracker": 1, "Route Planner": 2}
    linked = con.execute(
        "SELECT d.name doc, p.name product, l.type FROM link l JOIN object d ON d.id=l.from_id JOIN object p ON p.id=l.to_id"
        " WHERE d.key LIKE 'product_doc:%' ORDER BY d.name").fetchall()
    assert [tuple(r) for r in linked] == [("Fleet Tracker basics", "Fleet Tracker", "interaction_product"),
                                          ("Route Planner overview", "Route Planner", "interaction_product"),
                                          ("Route Planner pricing", "Route Planner", "interaction_product")]
    assert "Old Product" not in [r["name"] for r in con.execute("SELECT name FROM object WHERE type='product'")]
    kinds = {json.loads(r["props"])["kind"] for r in docs(con).values()}
    assert kinds == {"product_doc"}


def test_html_is_stored_as_text_without_script_style_or_navigation(con):
    ingest.import_path(con, DOCS, kind="product_doc", product="Route Planner")
    text = doc_text(con, "Route Planner pricing")
    assert "One plan per depot." in text and "Unlimited drivers" in text
    for gone in ("SCRIPT-SENTINEL-7f3a", "NAV-SENTINEL-2c9d", "<p>", "color: #222"):
        assert gone not in text
    assert "A draft that is never imported." not in "".join(r["text"] or "" for r in con.execute("SELECT text FROM source_record"))


def test_a_pdf_or_a_file_over_2_mb_is_listed_and_not_imported(con, tmp_path):
    folder = tmp_path / "docs"
    folder.mkdir()
    (folder / "brochure.pdf").write_bytes(b"%PDF-1.4 invented")
    (folder / "huge.md").write_text("x" * (2 * 1024 * 1024 + 1))
    (folder / "ok.md").write_text("Route Planner plans routes.")
    out = ingest.import_path(con, folder, kind="product_doc", product="Route Planner")
    assert out["not_imported"] == [
        {"file": "brochure.pdf", "reason": "Hunter does not read PDFs. Ask Claude to pass this file's text."},
        {"file": "huge.md", "reason": "Over 2 MB. Ask Claude to pass the text that matters."}]
    assert out["product_docs"]["files"] == 1


def test_docs_with_no_product_are_refused_and_nothing_is_stored(con):
    with pytest.raises(ValueError, match="Name the product these docs are about."):
        ingest.import_path(con, DOCS, kind="product_doc")
    assert con.execute("SELECT COUNT(*) FROM source_record").fetchone()[0] == 0


def test_importing_docs_twice_changes_nothing(con):
    ingest.import_path(con, DOCS, kind="product_doc", product="Route Planner")
    count = lambda t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
    before = (count("object"), count("source_record"))
    again = ingest.import_path(con, DOCS, kind="product_doc", product="Route Planner")
    assert again["product_docs"]["new_or_changed"] == 0
    assert (count("object"), count("source_record")) == before


def test_a_product_doc_is_never_read_and_no_fact_is_stored_from_it(world):
    ingest.import_path(world, DOCS, kind="product_doc", product="Route Planner")
    unread = [r["name"] for r in facts.unread(world)]
    assert unread == ["a", "b"]
    doc = docs(world)["Route Planner pricing"]["id"]
    with pytest.raises(ValueError, match="A product doc is your own text, not a buyer's."):
        facts.record(world, doc, [{"type": "objection", "value": "complexity", "quote": COMPLEX}])
    assert world.execute("SELECT COUNT(*) FROM fact").fetchone()[0] == 0


def test_doc_text_from_claude_is_stored_like_a_file(con):
    records = [{"id": "kb-1", "title": "Route Planner FAQ", "text": "Drivers get each change by text.", "product": "Route Planner",
                "date": "2026-11-03", "author": "someone@lanternfly.example"},
               {"id": "", "title": "No id", "text": "Something", "product": "Route Planner"}]
    out = ingest.import_records(con, "product_doc", records, "notion")
    assert (out["rows"], out["new_or_changed"], out["skipped_no_identity"], out["total_from_this_source"]) == (2, 1, 1, 1)
    payload = con.execute("SELECT payload FROM source_record WHERE source='notion'").fetchone()["payload"]
    assert "someone@lanternfly.example" not in payload
    with pytest.raises(ValueError, match="Name the product"):
        ingest.import_records(con, "product_doc", [{"id": "kb-2", "title": "x", "text": "y"}], "notion")


def test_a_folder_import_without_a_kind_still_ignores_html(con):
    ingest.import_path(con, DOCS)  # .md and .txt are read as conversations, as before
    stored = [r["source_id"] for r in con.execute("SELECT source_id FROM source_record")]
    assert "product_docs/route-planner.md" in stored and not any(s.endswith(".html") for s in stored)
    assert not docs(con)


LINK_REASON = "it is a link to a file outside the folder"
SENTINEL = "OUTSIDE-SENTINEL-91b4"


def stored_text(con):
    return "".join(r["text"] or "" for r in con.execute("SELECT text FROM source_record"))


def test_a_link_to_a_file_outside_the_folder_is_refused(con, tmp_path):
    secret = tmp_path / "secret.md"
    secret.write_text(f"product: Route Planner\n{SENTINEL}")
    folder = tmp_path / "docs"
    folder.mkdir()
    (folder / "ok.md").write_text("Route Planner plans routes.")
    (folder / "x.md").symlink_to(secret)
    out = ingest.import_path(con, folder, kind="product_doc", product="Route Planner")
    assert out["not_imported"] == [{"file": "x.md", "reason": LINK_REASON}]
    assert out["product_docs"]["files"] == 1
    assert SENTINEL not in stored_text(con)


def test_a_single_file_that_is_a_link_outside_its_folder_is_refused(con, tmp_path):
    secret = tmp_path / "secret.md"
    secret.write_text(SENTINEL)
    folder = tmp_path / "docs"
    folder.mkdir()
    (folder / "x.md").symlink_to(secret)
    out = ingest.import_path(con, folder / "x.md", kind="product_doc", product="Route Planner")
    assert out["not_imported"] == [{"file": "x.md", "reason": LINK_REASON}]
    assert SENTINEL not in stored_text(con)


def test_a_link_inside_the_folder_is_still_read(con, tmp_path):
    folder = tmp_path / "docs"
    folder.mkdir()
    (folder / "real.md").write_text("Route Planner plans routes.")
    (folder / "alias.md").symlink_to(folder / "real.md")
    out = ingest.import_path(con, folder, kind="product_doc", product="Route Planner")
    assert out["product_docs"]["files"] == 2 and out["not_imported"] == []
