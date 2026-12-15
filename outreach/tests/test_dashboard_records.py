"""Wording rules for the records pages, checked in the script text (no browser runs here)."""

from pathlib import Path

SRC = (Path(__file__).resolve().parent.parent / "hunter_outreach" / "dashboard" / "web" / "records.js").read_text()


def test_counts_carry_denominators_and_states_use_spec_wording():
    assert "' of ' + fmt.num(total) + ' signals'" in SRC
    assert "No need signals saved" in SRC
    assert "' match'" in SRC and "' of ' + fmt.num(everyone)" in SRC
    for words in ("not_found: 'not seen'", "met: 'may already be met'", "evidenced: 'seen'"):
        assert words in SRC
    assert "'Not seen on '" in SRC
