from datetime import date

import pytest
from conftest import SETTINGS, save_settings

from hunter import actions
from hunter_outreach import sb, settings


def test_settings_are_saved_only_through_a_preview_and_say_what_each_email_carries(con):
    shown = actions.preview(con, "save_outreach_settings", 0, SETTINGS)
    assert settings.current(con) is None
    assert "12 Harbor Road" in shown["will_happen"] and "Nothing is sent" in shown["will_happen"]
    actions.run(con, shown["preview_id"], "test")
    saved = settings.current(con)
    assert saved["address"] == "sam@owner.example" and saved["opt_out_line"] == sb.DEFAULT_OPT_OUT_LINE
    assert saved["ramp_start"] == "2026-11-01" and saved["do_not_contact"] == []


@pytest.mark.parametrize("change, problem", [
    ({"sender_name": " "}, "sender's name"),
    ({"address": "not-an-address"}, "address the emails are sent from"),
    ({"postal_address": "PO 1"}, "postal address"),
    ({"daily_limit": 0}, "between 1 and 50"),
    ({"daily_limit": "many"}, "whole number"),
    ({"hours_start": "17:00", "hours_end": "09:00"}, "Sending hours"),
    ({"timezone": "Mars/Base"}, "time zone"),
    ({"opt_out_line": "Click here to unsubscribe"}, "opt-out line"),
    ({"ramp_start": "2999-01-01"}, "ramp"),
])
def test_settings_that_could_mislead_or_break_a_send_are_refused(con, change, problem):
    with pytest.raises(ValueError, match=problem):
        actions.preview(con, "save_outreach_settings", 0, {**SETTINGS, **change})


def test_the_ramp_start_is_kept_when_settings_are_saved_again(con):
    save_settings(con)
    again = save_settings(con, daily_limit=10, ramp_start=None)
    assert again["ramp_start"] == "2026-11-01" and again["daily_limit"] == 10


def test_a_first_save_without_a_ramp_start_starts_the_ramp_today(con):
    assert save_settings(con, ramp_start=None)["ramp_start"] == date.today().isoformat()


@pytest.mark.parametrize("today, cap", [
    (date(2026, 11, 1), 5),     # day 0: 5 emails
    (date(2026, 11, 4), 11),    # 5 + 3 days x 2
    (date(2026, 12, 14), 20),   # capped at the daily limit
    (date(2026, 10, 31), 0),    # before the ramp starts: none
])
def test_the_daily_cap_starts_low_and_rises_slowly_to_the_limit(con, today, cap):
    assert settings.daily_cap(save_settings(con), today) == cap


def test_saving_again_without_the_list_or_signature_keeps_both(con):
    save_settings(con, do_not_contact=["rival.example"], signature="Owner")
    again = save_settings(con, daily_limit=10)
    assert again["do_not_contact"] == ["rival.example"] and again["signature"] == "Owner"


def test_an_explicit_empty_signature_clears_it_but_an_empty_list_never_empties_do_not_contact(con):
    save_settings(con, do_not_contact=["rival.example", "a@b.example"], signature="Owner")
    shown = actions.preview(con, "save_outreach_settings", 0, {**SETTINGS, "do_not_contact": [], "signature": ""})
    assert "removes" not in shown["will_happen"] and "Never emailed: 2 addresses or domains" in shown["will_happen"]
    again = actions.run(con, shown["preview_id"], "test")["settings"]
    assert again["do_not_contact"] == ["rival.example", "a@b.example"] and again["signature"] == ""


def test_a_shorter_list_from_memory_adds_new_entries_and_removes_none(con):
    save_settings(con, do_not_contact=["rival.example", "a@b.example"])
    again = save_settings(con, do_not_contact=["rival.example", "c@d.example"])
    assert again["do_not_contact"] == ["rival.example", "a@b.example", "c@d.example"]


def test_removing_from_do_not_contact_needs_an_explicit_list_and_the_preview_names_each_entry(con):
    save_settings(con, do_not_contact=["rival.example", "a@b.example"])
    shown = actions.preview(con, "save_outreach_settings", 0, {**SETTINGS, "remove_from_do_not_contact": ["A@B.example"]})
    assert "removes 1 entry from your do-not-contact list: a@b.example" in shown["will_happen"]
    again = actions.run(con, shown["preview_id"], "test")["settings"]
    assert again["do_not_contact"] == ["rival.example"] and "remove_from_do_not_contact" not in again


def test_removing_an_entry_that_is_not_on_the_list_is_refused(con):
    save_settings(con, do_not_contact=["rival.example"])
    with pytest.raises(ValueError, match="not on your do-not-contact list: other.example"):
        actions.preview(con, "save_outreach_settings", 0, {**SETTINGS, "remove_from_do_not_contact": ["other.example"]})


def test_the_preview_names_the_size_of_the_do_not_contact_list(con):
    save_settings(con, do_not_contact=["rival.example", "a@b.example"])
    shown = actions.preview(con, "save_outreach_settings", 0, SETTINGS)
    assert "Never emailed: 2 addresses or domains" in shown["will_happen"]


def test_the_settings_preview_says_the_ramp_s_first_day_as_a_day_not_a_key(con):
    """Fable minor 4: "from Sun 01 Nov 2026", the dashboard's date style, not "from 2026-11-01"."""
    shown = actions.preview(con, "save_outreach_settings", 0, SETTINGS)
    assert "a day from Sun 01 Nov 2026 and rising" in shown["will_happen"] and "2026-11-01" not in shown["will_happen"]
