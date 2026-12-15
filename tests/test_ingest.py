import json

import pytest
from conftest import DEALS, write_csv

from hunter import ingest


def objects(con, type_):
    rows = con.execute("SELECT * FROM object WHERE type=? ORDER BY id", (type_,)).fetchall()
    return [{**dict(r), "props": json.loads(r["props"]), "prop_source": json.loads(r["prop_source"])} for r in rows]


def test_csv_deals_are_detected_and_mapped(con, tmp_path):
    result = ingest.import_csv(con, write_csv(tmp_path / "deals.csv", DEALS))
    assert (result["kind"], result["rows"], result["new_or_changed"]) == ("deal", 3, 3)
    deals = {d["name"]: d["props"] for d in objects(con, "deal")}
    assert [deals[n]["outcome"] for n in ("Acme expansion", "Bolt pilot", "Cedar new")] == ["won", "lost", "open"]
    assert deals["Acme expansion"]["amount"] == 12000.0
    assert deals["Acme expansion"]["close_date"] == "2026-10-12"
    assert deals["Acme expansion"]["segment"] == "mid"
    assert "acme.example" in [a["key"] for a in objects(con, "account")]


def test_importing_the_same_file_twice_changes_nothing(con, tmp_path):
    path = write_csv(tmp_path / "deals.csv", DEALS)
    ingest.import_csv(con, path)
    before = con.execute("SELECT COUNT(*) FROM object").fetchone()[0]
    assert ingest.import_csv(con, path)["new_or_changed"] == 0
    assert con.execute("SELECT COUNT(*) FROM object").fetchone()[0] == before


def test_a_changed_row_updates_its_deal_in_place(con, tmp_path):
    ingest.import_csv(con, write_csv(tmp_path / "deals.csv", DEALS))
    changed = [dict(DEALS[0]), dict(DEALS[1]), {**DEALS[2], "Deal Stage": "Closed Won"}]
    assert ingest.import_csv(con, write_csv(tmp_path / "deals.csv", changed))["new_or_changed"] == 1
    deals = objects(con, "deal")
    assert len(deals) == 3 and deals[2]["props"]["outcome"] == "won"


def test_every_property_names_its_source_record(con, tmp_path):
    ingest.import_csv(con, write_csv(tmp_path / "deals.csv", DEALS))
    deal = objects(con, "deal")[0]
    source = con.execute("SELECT kind FROM source_record WHERE id=?", (deal["prop_source"]["outcome"],)).fetchone()
    assert source["kind"] == "deal" and set(deal["prop_source"]) == set(deal["props"])


def test_accounts_match_by_domain_then_name(con, tmp_path):
    ingest.import_csv(con, write_csv(tmp_path / "deals.csv", DEALS))
    accounts = [
        {"Company name": "Bolt", "Company Domain Name": "bolt.example", "Industry": "Logistics", "Number of Employees": "40"},
        {"Company name": "ACME, Inc", "Company Domain Name": "acme.example", "Industry": "Retail", "Number of Employees": "900"},
    ]
    ingest.import_csv(con, write_csv(tmp_path / "accounts.csv", accounts))
    by_key = {a["key"]: a["props"] for a in objects(con, "account")}
    assert len(by_key) == 3
    assert by_key["bolt.example"]["industry"] == "Logistics" and by_key["bolt.example"]["employees"] == 40.0
    assert by_key["acme.example"]["industry"] == "Retail"


def test_same_name_with_different_domains_stays_separate(con, tmp_path):
    rows = [
        {"Company name": "Orbit", "Company Domain Name": "orbit.example"},
        {"Company name": "Orbit", "Company Domain Name": "orbit-labs.example"},
    ]
    ingest.import_csv(con, write_csv(tmp_path / "accounts.csv", rows))
    assert len(objects(con, "account")) == 2
    assert con.execute("SELECT COUNT(*) FROM event WHERE type='possible_duplicate'").fetchone()[0] == 1


def test_rows_without_identity_are_skipped_and_counted(con, tmp_path):
    rows = [{"Email": "dana@harbor.example", "First Name": "Dana"}, {"Email": "", "First Name": "Nobody"}]
    result = ingest.import_csv(con, write_csv(tmp_path / "contacts.csv", rows))
    assert result["kind"] == "contact" and result["skipped_no_identity"] == 1
    assert len(objects(con, "contact")) == 1


def test_free_mail_contacts_do_not_create_accounts(con, tmp_path):
    ingest.import_csv(con, write_csv(tmp_path / "contacts.csv", [{"Email": "sam@gmail.com", "First Name": "Sam"}]))
    assert objects(con, "account") == []


FREE = ["live.com", "msn.com", "ymail.com", "googlemail.com", "gmx.de", "gmx.net", "web.de", "yandex.ru", "mail.ru",
        "qq.com", "163.com", "proton.me", "protonmail.com", "pm.me", "hey.com", "fastmail.com", "zoho.com", "me.com",
        "mac.com", "yahoo.co.uk", "hotmail.fr", "outlook.de", "icloud.com", "aol.com", "mail.com", "naver.com"]


@pytest.mark.parametrize("domain", FREE)
def test_a_contact_at_any_common_free_mail_domain_makes_no_company(con, tmp_path, domain):
    """Audit I6: contacts at live.com and googlemail.com were all one company."""
    ingest.import_csv(con, write_csv(tmp_path / "contacts.csv", [{"Email": f"sam@{domain}", "First Name": "Sam"},
                                                                 {"Email": f"kim@{domain}", "First Name": "Kim"}]))
    assert objects(con, "account") == [] and ingest.norm_domain(domain) == "" and ingest.free_mail(domain)


@pytest.mark.parametrize("value", ["sites.google.com", "m.facebook.com", "https://uk.linkedin.com/company/x",
                                   "mail.yahoo.com", "GMAIL.COM."])
def test_a_page_on_a_shared_host_or_its_subdomain_is_no_company(value):
    assert ingest.norm_domain(value) == ""


@pytest.mark.parametrize("value", ["acme.example?x=1", "acme.example:8080", "https://www.acme.example:443/p?q=1#top",
                                   "user@acme.example", "ACME.example.", "acme.example#about"])
def test_a_domain_loses_its_port_query_and_fragment(value):
    """Audit minor 7."""
    assert ingest.norm_domain(value) == "acme.example"


def test_checks_and_ingest_share_one_list_of_shared_hosts():
    from hunter import checks

    for host in ("live.com", "sites.google.com", "m.facebook.com", "linktr.ee"):
        assert not checks.own_site(host), host
    assert checks.own_site("acme.example")


def test_unrecognised_csv_stops_with_an_instruction(con, tmp_path):
    with pytest.raises(ValueError, match="kind set to"):
        ingest.import_csv(con, write_csv(tmp_path / "mystery.csv", [{"foo": "1", "bar": "2"}]))


def test_spreadsheet_made_csv_imports(con, tmp_path):
    path = tmp_path / "deals.csv"
    path.write_bytes(b"\xef\xbb\xbfDeal Name,Deal Stage,Amount\nCaf\xe9 rollout,Closed Won,\"$1,500.50\"\n")
    assert ingest.import_csv(con, path)["new_or_changed"] == 1
    assert objects(con, "deal")[0]["props"]["amount"] == 1500.5


def test_header_only_csv_imports_nothing(con, tmp_path):
    path = tmp_path / "deals.csv"
    path.write_text("Deal Name,Deal Stage\n")
    assert ingest.import_csv(con, path)["rows"] == 0


def test_conversations_link_to_deals_and_report_unlinked(world):
    counts = world.execute("SELECT payload FROM event WHERE type='import' ORDER BY id DESC").fetchone()
    assert json.loads(counts["payload"])["linked_to_deal"] == 1
    assert json.loads(counts["payload"])["unlinked"] == 1
    linked = world.execute(
        "SELECT d.name FROM link l JOIN object d ON d.id=l.to_id WHERE l.type='interaction_deal'"
    ).fetchall()
    assert [r["name"] for r in linked] == ["Acme expansion"]


def test_a_speaker_label_is_not_a_header(world):
    payload = world.execute("SELECT payload FROM source_record WHERE source_id='calls/b.txt'").fetchone()["payload"]
    assert json.loads(payload) == {}


def test_import_path_takes_a_folder_and_reports_what_it_left(con, tmp_path):
    folder = tmp_path / "export"
    (folder / "calls").mkdir(parents=True)
    write_csv(folder / "deals.csv", DEALS)
    write_csv(folder / "mystery.csv", [{"foo": "1"}])
    (folder / "calls" / "a.md").write_text("deal: Acme expansion\n\nBuyer: hello there, thanks for the time.\n")
    result = ingest.import_path(con, folder)
    assert [r["kind"] for r in result["imported"]] == ["deal"]
    assert result["not_imported"][0]["file"] == "mystery.csv"
    assert result["conversations"]["linked_to_deal"] == 1


def test_import_path_refuses_a_missing_path(con, tmp_path):
    with pytest.raises(ValueError, match="Nothing found"):
        ingest.import_path(con, tmp_path / "nope")


def test_an_explicit_outcome_is_kept(con):
    ingest.import_rows(con, "deal", [
        {"_id": "1", "name": "Cold contact", "stage": "lost", "outcome": "none"},
        {"_id": "2", "name": "Real loss", "stage": "lost"}], "t")
    assert [d["props"]["outcome"] for d in objects(con, "deal")] == ["none", "lost"]


def test_records_from_an_agent_are_mapped_and_totalled(con):
    records = [{"Record ID": 7, "Deal Name": "Connector deal", "Deal Stage": "Closed Won", "Amount": 5000,
                "Associated Company": "Harbor", "tags": ["a", "b"]}]
    result = ingest.import_records(con, "deal", records, "hubspot")
    assert (result["rows"], result["new_or_changed"], result["total_from_this_source"]) == (1, 1, 1)
    deal = objects(con, "deal")[0]
    assert deal["key"] == "hubspot:7" and deal["props"]["outcome"] == "won" and deal["props"]["amount"] == 5000.0
    assert deal["props"]["tags"] == '["a", "b"]'
    assert ingest.import_records(con, "deal", records, "hubspot")["new_or_changed"] == 0


def test_records_are_refused_when_too_many_or_of_an_unknown_kind(con):
    with pytest.raises(ValueError, match="at most 200"):
        ingest.import_records(con, "deal", [{"id": i} for i in range(201)], "hubspot")
    with pytest.raises(ValueError, match="kind must be one of: deal, account, contact"):
        ingest.import_records(con, "invoice", [], "hubspot")


def test_millisecond_dates_parse_without_a_deprecation_warning():
    import warnings

    with warnings.catch_warnings():
        warnings.simplefilter("error")
        assert ingest.parse_date("1760227200000") == "2025-10-12"


def test_an_account_with_only_an_id_gets_its_own_key(con):
    ingest.import_rows(con, "account", [{"_id": "9", "industry": "Retail"}, {"_id": "10", "industry": "Logistics"}], "t")
    assert [a["key"] for a in objects(con, "account")] == ["id:t:9", "id:t:10"]


def test_a_second_column_for_the_same_field_is_kept(con, tmp_path):
    rows = [{"Deal Name": "Two stages", "Deal Stage": "Closed Won", "Status": "Active"}]
    ingest.import_csv(con, write_csv(tmp_path / "deals.csv", rows))
    props = objects(con, "deal")[0]["props"]
    assert (props["stage"], props["status"]) == ("Closed Won", "Active")


def test_a_deal_does_not_rename_a_known_contact(con):
    ingest.import_rows(con, "contact", [{"email": "dana@harbor.example", "first_name": "Dana", "last_name": "Reyes"}], "t")
    ingest.import_rows(con, "deal", [{"_id": "1", "name": "Harbor deal", "contact_email": "dana@harbor.example"}], "t")
    assert [c["name"] for c in objects(con, "contact")] == ["Dana Reyes"]


@pytest.mark.parametrize("raw, want", [
    ("12.000,00", 12000.0), ("1.234.567", 1234567.0), ("12,50", 12.5),
    ("$12,000.00", 12000.0), ("12,000", 12000.0), ("-3.5", -3.5), ("", None),
    ("1.500", 1500.0), ("1,500", 1500.0), ("0.125", 0.125), ("12.5", 12.5), ("1.50", 1.5)])
def test_numbers_in_either_style(raw, want):
    assert ingest.parse_number(raw) == want


@pytest.mark.parametrize("raw", ["2026-03-01T23:30:00+02:00", "2026-03-01T10:00:00Z", "2026-03-01T10:00:00.123Z"])
def test_dates_with_a_timezone(raw):
    assert ingest.parse_date(raw) == "2026-03-01"


def test_a_stage_that_says_won_t_is_not_a_win():
    assert ingest.outcome_of({"stage": "Won't proceed"}) == "open"
    assert ingest.outcome_of({"stage": "Closed Won"}) == "won"


def test_a_folder_import_reads_exports_in_subfolders_but_not_hidden_ones(con, tmp_path):
    (tmp_path / "exports" / "deals").mkdir(parents=True)
    (tmp_path / "exports" / ".cache").mkdir()
    write_csv(tmp_path / "exports" / "deals" / "deals.csv", DEALS)
    write_csv(tmp_path / "exports" / ".cache" / "old.csv", DEALS)
    out = ingest.import_path(con, tmp_path / "exports")
    assert [i["file"] for i in out["imported"]] == ["deals.csv"]


def test_a_european_spreadsheet_export_imports_with_the_right_amounts(con, tmp_path):
    path = tmp_path / "deals.csv"
    path.write_text("Deal Name;Deal Stage;Amount;Close Date\nAcme;Closed Won;12.000,50;2026-02-01\n", encoding="utf-8-sig")
    out = ingest.import_path(con, path)
    assert out["imported"][0]["kind"] == "deal"
    props = json.loads(con.execute("SELECT props FROM object WHERE type='deal'").fetchone()["props"])
    assert props["amount"] == 12000.5 and props["outcome"] == "won"


def test_a_tab_separated_export_imports(con, tmp_path):
    path = tmp_path / "deals.csv"
    path.write_text("Deal Name\tDeal Stage\tAmount\nAcme\tClosed Won\t900\n", encoding="utf-8")
    assert ingest.import_path(con, path)["imported"][0]["kind"] == "deal"


def test_an_apostrophe_in_a_semicolon_export_keeps_the_name_whole(con, tmp_path):
    path = tmp_path / "deals.csv"
    path.write_text("Deal Name;Deal Stage;Amount\nO'Brien renewal;Closed Won;900\nBolt 'pilot';Closed Lost;5\n", encoding="utf-8")
    ingest.import_path(con, path)
    assert "O'Brien renewal" in [r["name"] for r in con.execute("SELECT name FROM object WHERE type='deal'")]


def test_a_deal_s_product_column_links_it_to_products_split_on_semicolons(con, tmp_path):
    rows = [{**DEALS[0], "Product": "Route Planner; Fleet Tracker"}, {**DEALS[1], "Product": "route planner"}, DEALS[2]]
    path = write_csv(tmp_path / "deals.csv", rows)
    ingest.import_csv(con, path)
    products = objects(con, "product")
    assert [(p["key"], p["name"]) for p in products] == [("route_planner", "Route Planner"), ("fleet_tracker", "Fleet Tracker")]
    linked = con.execute(
        "SELECT d.name deal, p.name product FROM link l JOIN object d ON d.id=l.from_id JOIN object p ON p.id=l.to_id"
        " WHERE l.type='deal_product' ORDER BY l.id").fetchall()
    assert [tuple(r) for r in linked] == [("Acme expansion", "Route Planner"), ("Acme expansion", "Fleet Tracker"),
                                          ("Bolt pilot", "Route Planner")]
    assert "product" not in objects(con, "deal")[0]["props"]
    assert ingest.import_csv(con, path)["new_or_changed"] == 0 and len(objects(con, "product")) == 2


def test_products_are_a_deal_dimension(con, tmp_path):
    from hunter import analyze

    ingest.import_csv(con, write_csv(tmp_path / "deals.csv", [{**DEALS[0], "Product": "Route Planner; Fleet Tracker"}]))
    deal = analyze.deals(con)[0]
    assert deal["dims"]["product"] == {"Route Planner", "Fleet Tracker"}
    assert "product" in analyze.win_loss(con)["dimensions"]


def test_a_contact_s_buying_role_is_kept_as_role(con, tmp_path):
    rows = [{"Email": "dana@northwind.example", "First Name": "Dana", "Buying Role": "Economic buyer"}]
    ingest.import_csv(con, write_csv(tmp_path / "contacts.csv", rows))
    assert objects(con, "contact")[0]["props"]["role"] == "Economic buyer"


def test_a_changed_product_cell_drops_the_deal_s_old_product_links(con):
    ingest.import_rows(con, "deal", [{"_id": "p1", "name": "Pilot", "stage": "Proposal", "product": "Route Planner;Fleet Tracker"}], "crm")
    ingest.import_rows(con, "deal", [{"_id": "p1", "name": "Pilot", "stage": "Proposal", "product": "Fleet Tracker"}], "crm")
    linked = con.execute("SELECT p.name FROM link l JOIN object p ON p.id=l.to_id WHERE l.type='deal_product'").fetchall()
    assert [r["name"] for r in linked] == ["Fleet Tracker"]
    ingest.import_rows(con, "deal", [{"_id": "p1", "name": "Pilot", "stage": "Closed Won"}], "crm")
    assert con.execute("SELECT COUNT(*) FROM link WHERE type='deal_product'").fetchone()[0] == 0


def test_a_hand_made_deal_csv_with_a_description_is_deals_not_feedback():
    assert ingest.detect_kind(["Title", "Status", "Description", "Amount"]) == "deal"
    assert ingest.detect_kind(["Name", "Status", "Description", "Owner", "Close Date"]) == "deal"
    # a help desk export keeps its ticket id, and that still says feedback
    assert ingest.detect_kind(["Ticket ID", "Subject", "Status", "Description", "Owner"]) == "feedback"
    assert ingest.detect_kind(["Comment", "Score", "Created"]) == "feedback"


def test_a_link_in_a_transcript_folder_to_a_file_outside_it_is_refused_and_listed(con, tmp_path):
    outside = tmp_path / "elsewhere"
    outside.mkdir()
    (outside / "secret.md").write_text("Buyer: OUTSIDE-SENTINEL-77aa\n")
    calls = tmp_path / "calls"
    calls.mkdir()
    (calls / "a.md").write_text("Buyer: we spoke about timing.\n")
    (calls / "b.md").symlink_to(outside / "secret.md")
    (calls / "c.md").symlink_to(calls / "a.md")  # a link that stays inside the folder is read
    out = ingest.import_path(con, calls)
    assert {"file": "b.md", "reason": ingest.LINK_OUT} in out["not_imported"]
    assert out["conversations"]["files"] == 2
    stored = " ".join(r["text"] or "" for r in con.execute("SELECT text FROM source_record"))
    assert "OUTSIDE-SENTINEL-77aa" not in stored
    assert "b.md" not in " ".join(r["payload"] for r in con.execute("SELECT payload FROM event"))


@pytest.mark.parametrize("headers, expected", [
    (["Comment", "Score", "Created Date"], "feedback"),
    (["Subject", "Description", "Owner", "Created at"], "feedback"),
    (["Title", "Description", "Rep", "Rating"], "feedback"),
    (["Email", "Rating", "Comment", "Owner"], "feedback"),
    (["Title", "Status", "Description", "Amount"], "deal"),
    (["Title", "Description", "Value", "Rating", "Comment"], "feedback"),
    (["Name", "Status", "Description", "Deal Amount"], "deal"),
])
def test_owner_created_date_rep_and_value_alone_never_make_a_file_deals(headers, expected):
    assert ingest.detect_kind(headers) == expected


def test_a_lead_export_with_a_rating_and_description_is_not_feedback_and_weak_words_do_not_make_it_deals():
    assert ingest.detect_kind(["First Name", "Last Name", "Company", "Rating", "Description", "Owner"]) == "account"
    assert ingest.detect_kind(["Subject", "Description", "Owner", "Created at"]) == "feedback"


# --- fix-brain: conversation files with the same folder and file name (audit I9), size, hidden folders --------


def test_two_files_with_the_same_folder_and_file_name_stay_apart_and_a_second_import_changes_nothing(con, tmp_path):
    for top, said in (("x", "Buyer: ALPHA text."), ("y", "Buyer: BETA text.")):
        (tmp_path / "calls" / top / "calls").mkdir(parents=True)
        (tmp_path / "calls" / top / "calls" / "notes.md").write_text(said + "\n")
    (tmp_path / "calls" / "one.md").write_text("Buyer: ONE.\n")
    first = ingest.import_conversations(con, tmp_path / "calls")
    texts = sorted(r["text"] for r in con.execute("SELECT text FROM source_record WHERE kind='interaction'"))
    assert first["new_or_changed"] == 3 and len(texts) == 3 and any("ALPHA" in t for t in texts) and any("BETA" in t for t in texts)
    assert ingest.import_conversations(con, tmp_path / "calls")["new_or_changed"] == 0
    ids = {r["source_id"] for r in con.execute("SELECT source_id FROM source_record WHERE kind='interaction'")}
    assert "calls/one.md" in ids  # a file without a clash keeps the id earlier versions gave it


def test_a_conversation_file_over_two_megabytes_is_listed_not_read(con, tmp_path):
    calls = tmp_path / "calls"
    calls.mkdir()
    (calls / "huge.txt").write_text("Buyer: " + "x" * (2 * 1024 * 1024 + 10))
    (calls / "ok.md").write_text("Buyer: fine.\n")
    out = ingest.import_path(con, calls)
    assert out["conversations"]["files"] == 1 and {"file": "huge.txt", "reason": ingest.TOO_BIG_CONVERSATION} in out["not_imported"]


def test_conversation_files_in_hidden_folders_are_not_read(con, tmp_path):
    calls = tmp_path / "calls"
    (calls / ".obsidian").mkdir(parents=True)
    (calls / ".obsidian" / "workspace.md").write_text("Buyer: HIDDEN.\n")
    (calls / "a.md").write_text("Buyer: seen.\n")
    assert ingest.import_path(con, calls)["conversations"]["files"] == 1
    assert "HIDDEN" not in " ".join(r["text"] or "" for r in con.execute("SELECT text FROM source_record"))


def test_a_later_row_from_another_source_does_not_rename_an_account(con):
    """Audit minor 6: an inbound lead typing acme renamed the CRM's Acme Corporation."""
    from hunter import platforms

    ingest.import_rows(con, "account", [{"_id": "a1", "name": "Acme Corporation", "domain": "acme.example"}], "hubspot")
    ingest.resolve_account(con, 1, "inbound", "acme", "acme.example")
    assert [r["name"] for r in con.execute("SELECT name FROM object WHERE type='account'")] == ["Acme Corporation"]
    ingest.import_rows(con, "account", [{"_id": "a1", "name": "Acme Corp", "domain": "acme.example"}], "hubspot")
    assert [r["name"] for r in con.execute("SELECT name FROM object WHERE type='account'")] == ["Acme Corp"]  # its own CRM may


def test_an_account_named_only_by_its_domain_takes_a_real_name_later(con):
    ingest.import_rows(con, "contact", [{"email": "kim@birch.example", "name": "Kim"}], "hubspot")
    ingest.resolve_account(con, 1, "inbound", "Birch Labs", "birch.example")
    assert [r["name"] for r in con.execute("SELECT name FROM object WHERE type='account'")] == ["Birch Labs"]


def test_a_csv_cell_longer_than_python_s_default_limit_imports(con, tmp_path):
    """Audit minor 10: a cell over 131,072 characters stopped a folder import part-way."""
    path = write_csv(tmp_path / "deals.csv", [{"Deal Name": "Long", "Deal Stage": "Closed Won", "Notes": "x" * 200_000}])
    assert ingest.import_csv(con, path)["new_or_changed"] == 1
