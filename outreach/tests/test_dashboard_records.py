"""Wording rules for the records pages, checked in the script text (no browser runs here)."""

from pathlib import Path

SRC = (Path(__file__).resolve().parent.parent / "hunter_outreach" / "dashboard" / "web" / "records.js").read_text()


def test_counts_carry_denominators_and_states_use_spec_wording():
    assert "' of ' + fmt.num(total) + ' seen'" in SRC and "' · may already be met'" in SRC
    assert "No need signals saved" in SRC and "return 'Not checked'" in SRC   # never "0 seen" for a company nobody read
    for words in ("not_found: 'Not seen'", "met: 'May already be met'", "evidenced: 'Seen'"):
        assert words in SRC
    assert "'Not seen on '" in SRC


def test_the_accounts_page_reads_the_signal_count_from_its_own_answer():
    assert "/api/setup" not in SRC  # one request per page: the count comes with /api/accounts
    assert "d.need_signals" in SRC
