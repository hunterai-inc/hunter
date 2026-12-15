# Sub-project 4: a wider Revenue Ontology (Slack, product docs, customer feedback) — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The owner can load Slack (a workspace export, or messages from their own Slack connector, from named channels only, never direct messages), the company's own product docs, and customer feedback (a CSV or connector records) into the brain; each becomes interactions of its own kind, linked exactly to what Hunter already holds; Claude reads Slack and feedback into facts under the existing quote check plus a Slack speaker rule; product docs never reach won-vs-lost counts; and the owner can forget a channel or source in one previewed step that removes its text from the database file.

**Architecture:** No new module and no new dependency. `ontology.toml` gains the `product` object, three links, three fact types and an `[interaction_kinds]` table. `ingest.py` gains one storage seam, `put_interaction(kind, ...)`, under which conversations, Slack threads, product docs and feedback are stored; then a section per source (product docs, feedback, the Slack channel list, Slack threads and linking, the Slack export reader, forgetting). `facts.py` keeps the only fact-storing path and adds the fences: product docs are never read and refused, the Slack buyer-side rule, `contact` on `buyer_role`, reading one kind first. `analyze.py` counts a fact only when its source is buyer evidence (`BUYER_EVIDENCE`, a constant) and adds products as a deal dimension. `actions.py` gains `set_slack_channels` and `forget_source`; the approved channel list lives in those actions' events, so no table is added. `query.status` reports interactions by kind. The MCP tools keep their names and grow parameters.

**Tech Stack:** Python 3.11+, uv, SQLite (`json_each`, `VACUUM`, `wal_checkpoint`), standard-library `zipfile`, `json`, `csv` and `html.parser`, `mcp>=2,<3`, pytest.

**Spec:** `docs/superpowers/specs/2026-12-15-ontology-sources-design.md` (binding).

## Global Constraints

- No model and no network in `src/hunter`. A Slack export is read from disk. A Slack connector is Claude's, not Hunter's: Hunter sees only the records Claude passes, and never a token.
- Counting is code. Every number comes from `analyze` or `query`.
- No fact without a quote. `facts.py` stays the only module that stores facts. The Slack buyer-side rule lives in `facts.record`. No new path stores a fact.
- The event log is append-only. Import events hold counts, never message text or people's names.
- Company data stays out of Git. Fixtures are invented, on `.example` domains, under `tests/fixtures/`. No real export, CSV or doc is committed; the Slack zip is built at test time.
- Hunter writes nothing to Slack, a CRM, a help desk or any file it imports.
- No terminal for users. Every step happens in chat.
- No claim of "production ready" or "enterprise grade". No claim that another product lacks a feature. The website never names Sellbird or Palantir.
- No new module. No new runtime dependency: JSON, zip, CSV and HTML are read with Python's standard library.
- The tool list stays at twenty-one names on this branch. `tests/test_mcp.py` is not edited (a parallel prediction branch moves it to twenty-three; the merge reconciles).
- **Buyer evidence** is exactly the interaction kinds `conversation`, `slack_thread` and `feedback`. `product_doc` is never buyer evidence. The set is a constant in `analyze.py`, not read from `ontology.toml`.
- Caps: a thread up to 300 messages or 30,000 characters; one message over 30,000 characters cut at that length and marked `[cut]`; a zip member over 20 MB uncompressed skipped; a product doc file over 2 MB not imported; at most 200 records per `hunter_add_records` call.
- Refusals, word for word: "Name the Slack channels to import first." · "This zip is not a Slack export: it has no channels.json." · "The export's channels.json could not be read. Export it from Slack again." (and the same for `users.json`) · "Hunter does not read PDFs. Ask Claude to pass this file's text." · "Name the product these docs are about." · "A product doc is your own text, not a buyer's. Hunter does not store buyer facts from it." · "In a Slack thread, a buyer fact must quote a message from someone at the buyer's company. This one is from person 1." (with the speaker's label).
- The `set_slack_channels` preview reads, for the spec's example: "Hunter will import 3 Slack channels: ext-northwind (northwind.example), ext-blueharbor and deals, from 2026-01-01. Direct messages and group messages are never imported."
- `uv run pytest -q` passes after every task. `uv run python bench/run.py --seeds 20` prints the same numbers as before (Task 13 records them).
- Never point `HUNTER_HOME` inside the checkout. Tests use the `con` fixture's temporary home.
- Commits start with `feat:`, `fix:` or `docs:`, are signed off (`git commit -s`), and end with the trailer `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Work happens on branch `revenue-engine` in this repository, after the GTM loop work there, and on the website repository's own `revenue-engine` branch for Task 14. No task pushes. Leave `docs/superpowers/` as it is.

## Review Focus

1. **A help desk's ticket export carries a `Status` column** (open, solved), and `status` is a deal-stage synonym: the file must import as feedback, not as deals with every row "open". Test in Task 10 (`test_a_ticket_export_with_status_and_email_columns_is_feedback`).
2. **A survey export has an `Email` column and its questions as headers**: it must be listed with its headers so Claude can ask which column is which, never imported as contacts (which would store every respondent's address and name). Test in Task 10 (`test_survey_headers_are_listed_then_imported_with_columns`).
3. **After a forget, SQLite reuses the deleted rows' ids** for the next objects: a new interaction must start unread, not inherit an old `interaction_read` event. Test in Task 11 (`test_an_object_that_reuses_a_forgotten_id_starts_unread`).
4. **A contact known only by email** (a deal row's contact has its address as its name) writes in Slack: the label must be "someone at <domain>", and the address must not be stored in the thread. Test in Task 6 (`test_a_contact_known_only_by_email_is_labelled_by_domain_and_the_email_is_not_stored`).
5. **The owner's own company is an account in the CRM**: a channel named after it (`lanternfly-ops`) must not link to it, and its people are never the buyer. Test in Task 7 (`test_a_channel_named_after_the_owner_s_own_company_never_links_to_it`).

## Rulings this plan makes (spec silent, ambiguous or in tension)

- **The onboard skill gap is closed in the skill, not with a new record kind.** `skills/hunter-onboard` told Claude to pass call-recorder records to `hunter_add_records`, which takes no conversations. The smaller honest change is the skill: a call recorder's transcripts come in as `.md` or `.txt` files through `hunter_import`, the route that works today. A `conversation` record kind would need its own identity, linking and header rules and tests, and §17 of the spec puts it out of scope. `ingest.import_records` adds one guard: a `conversation`, `transcript`, `interaction`, `call` or `email` kind is refused with a sentence that names the working route (Task 12), so Claude is steered rather than told only "unknown kind". The skill text changes in Task 13.
- **One storage seam for every interaction.** `ingest.put_interaction(con, kind, source, source_id, title, text, payload, props)` stores the source record and the object, sets `kind`, and logs `interaction_changed` when the text changed. Conversations keep their old object key (`<source>:<id>`) and source record kind `interaction`, so existing workspaces are unchanged; every new kind's key is `<kind>:<source>:<id>`, so one source name used for two kinds never joins them.
- **The approved channel list is the newest `set_slack_channels` action event's result**, less any channel a later `forget_source` removed. No table is added and the log stays append-only. `ingest.approved_slack(con)` reads it.
- **Speaker numbering across imports.** "person N" is numbered within one thread. A batch relabels every message it carries; messages kept from an earlier import keep their stored label, and new unknown authors are numbered after the highest kept number. An author with no email and no user id gets a number of their own per message rather than being merged with another unknown author.
- **Linking step 2 reads the domain from the stored label** (the last word of `Dana Reyes, northwind.example` or `someone at northwind.example`), so a thread whose earlier messages came through another route still links. Accounts at a `team_domains` domain are left out of every linking step.
- **A thread's facts move when it links**, as a conversation's do today (`UPDATE OR IGNORE fact SET object_id=...`).
- **`Status` alone does not make a CSV deals** when it also has a feedback text column and a score, subject or ticket id: help desk exports carry ticket status. Any other stage name, or a close date, still means deals.
- **A CSV whose headers end in `?` is a survey, not a contact list**, when nothing maps to feedback text or score. It is listed under `not_imported` with its headers.
- **A single CSV Hunter cannot recognise is listed, not refused.** `hunter_import` on one such file returns it under `not_imported` with its `headers` (as a folder import already did), so Claude can ask which column is which. `ingest.import_csv` called directly still raises, as before.
- **`columns` is for one CSV**, any kind. Its keys are Hunter's names (`id` means the record's own id); a folder import with `columns` is refused.
- **Feedback rows** from a CSV use source `feedback` and the id `<8-hex hash of the sorted headers>:<row id or content hash>`. Records from a connector use the source Claude names and need their own id.
- **Feedback facts** attach to the account, else the contact: `facts._about` tries `interaction_deal`, `interaction_account`, then `interaction_contact`. Conversations never have a contact link, so their facts land where they did.
- **Product docs:** `product:`, `title:` and `date:` lines are read only in `.md` and `.txt`; an HTML doc's title is its `<title>`. Only deal rows and product docs create a product (keyed by `slug` of its name); Slack and feedback link only to products that exist.
- **A deal row's product column** no longer becomes a deal property: it becomes `deal_product` links, and `analyze.deals` adds the linked product names as the dimension `product`.
- **`next_conversation(kind=...)` hands out that kind only**; when none is left it returns `{"remaining": 0, "other_kinds_remaining": n}`.
- **`forget_source` takes the three new kinds only** (`slack_thread`, `feedback`, `product_doc`) or a channel name. It sets `secure_delete`, deletes, logs one `interaction_changed` per deleted interaction (so a reused id starts unread) and one `forget` event with counts, commits, runs `VACUUM`, then `PRAGMA wal_checkpoint(TRUNCATE)`; `file_rewritten` in the result is false if another connection kept the checkpoint from finishing.
- **The parallel prediction build** adds `predict.py`, two tools and a bench task elsewhere. This plan assumes none of it: new tool tests go in a new file, `tests/test_mcp_sources.py`; `docs/tools.md` changes only inside the six sections this plan touches; `AGENTS.md` gains one line. Nothing here states a tool count.
- **The website's "Coming next" list loses one item**, whatever its count is when Task 14 runs (the GTM work may already have moved one out).

## File structure

```
src/hunter/
  ontology.toml   product object; deal_product, interaction_product, interaction_contact; buying_signal,
                  feature_request, strategy; [interaction_kinds]
  ingest.py       put_interaction; products from deal rows; contact role; product docs (files, records, HTML text);
                  feedback (synonyms, detection, columns, CSV, records, linking); the Slack channel list; Slack
                  threads (labels, cap, merge, records route) and linking; the Slack export reader; forgetting
  facts.py        kind_of, readable; product docs refused; the Slack rule; contact on buyer_role; next kind
  analyze.py      BUYER_EVIDENCE, evidence(); products as a dimension
  actions.py      set_slack_channels, forget_source
  query.py        status: interactions by kind, product docs, approved channels, two new gaps
  mcp_server.py   hunter_import(product, columns), hunter_next_conversation(kind), docstrings
tests/
  conftest.py            CRM_ACCOUNTS, crm fixture
  fixtures/product_docs/ route-planner.md, guides/fleet-tracker.txt, pricing.html, .drafts/old.md
  fixtures/slack_export/ channels.json, groups.json, users.json, dms.json, mpims.json, day files
  fixtures/feedback/     tickets.csv, nps.csv, reviews.csv, unknown.csv
  test_facts.py, test_ingest.py, test_analyze.py, test_query.py   added tests
  test_product_docs.py, test_slack.py, test_feedback.py, test_forget.py, test_mcp_sources.py   new
docs/*.md, skills/*/SKILL.md, CHANGELOG.md, AGENTS.md   Task 13
README.md, ../website/index.html, ../website/src/styles/sections.css   Task 14
```

Run the brain's suite with `uv run pytest -q` from the repository root.

---

### Task 1: The ontology file, nine fact types, and the interaction's `kind`

**Files:**
- Modify: `src/hunter/ontology.toml`
- Modify: `src/hunter/ingest.py` (the conversations section, `add_interaction`)
- Modify: `tests/test_facts.py`

**Spec:** §3 (one new object, three fact types, decisions: `interaction_contact`), §5 (the ontology file; interactions gain a `kind`; source record kinds).

**Interfaces:**
- Consumes: `ingest.put_source(con, source, kind, source_id, payload, text=None, source_ts=None) -> (int, bool)`, `ingest.upsert_object(con, type_, key, name, props, src_id) -> int`, `store.log`.
- Produces: `ingest.RECORD_KIND: dict[str, str]` (`conversation`→`interaction`, `slack_thread`, `product_doc`, `feedback` → themselves); `ingest.put_interaction(con, kind: str, source: str, source_id: str, title: str, text: str, payload: dict, props: dict) -> tuple[int, int, bool]` (interaction id, source record id, new or changed). The object gets props `kind` and `file` (the source id); its `prop_source["file"]` is the source record id, which `facts._source` already reads. `store.ontology()["facts"]` lists nine types; `store.ontology()["interaction_kinds"]` four kinds.

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_facts.py`:

```python


SIGNAL = "We need this live before our peak season starts in March."
REQUEST = "Could the planner send each driver a text when the route changes?"
STRATEGY = "Rep: I can run a two-week pilot on your busiest depot first."


@pytest.fixture
def said(world, tmp_path):
    """A second call on the Acme deal with a buying signal, a feature request and a seller's move."""
    from hunter import ingest

    (tmp_path / "calls" / "c.md").write_text(f"deal: Acme expansion\n\nBuyer: {SIGNAL}\nBuyer: {REQUEST}\n{STRATEGY}\nBuyer: Yes, that works.\n")
    ingest.import_conversations(world, tmp_path / "calls")
    return world


def test_the_ontology_has_nine_fact_types_and_four_interaction_kinds():
    from hunter import store

    onto = store.ontology()
    assert list(onto["facts"]) == ["objection", "buying_reason", "pain", "competitor", "decision_criterion", "buyer_role",
                                   "buying_signal", "feature_request", "strategy"]
    assert set(onto["interaction_kinds"]) == {"conversation", "slack_thread", "feedback", "product_doc"}
    assert "product" in onto["objects"]
    assert {"deal_product", "interaction_product", "interaction_contact"} <= set(onto["links"])


@pytest.mark.parametrize("kind, quote", [("buying_signal", SIGNAL), ("feature_request", REQUEST), ("strategy", STRATEGY)])
def test_each_new_fact_type_is_stored_with_a_true_quote_and_refused_with_a_changed_one(said, kind, quote):
    call = interaction(said, "c.md")
    changed = quote.rstrip(".") + " right away."
    result = facts.record(said, call, [{"type": kind, "value": "some value", "quote": quote},
                                       {"type": kind, "value": "other value", "quote": changed}])
    assert result["saved"] == [{"type": kind, "value": "some value"}]
    assert [r["reason"] for r in result["refused"]] == ["The quote does not appear word for word in the conversation."]


def test_a_conversation_is_stored_with_the_kind_conversation(world):
    import json

    props = json.loads(world.execute("SELECT props FROM object WHERE id=?", (interaction(world, "a.md"),)).fetchone()["props"])
    assert props["kind"] == "conversation" and props["type"] == "call"
```

- [ ] **Step 2: Run them to make sure they fail**

Run: `uv run pytest -q tests/test_facts.py`
Expected: FAIL: the ontology test (six types, no `interaction_kinds`), the three new-type tests (`'buying_signal' is not a fact type`), and the kind test with `KeyError: 'kind'`.

- [ ] **Step 3: Write the implementation**

In `src/hunter/ontology.toml`, replace:

```toml
[objects.interaction]
description = "A call, meeting, email or note. Its text is the evidence that facts quote."
key = "source file or record id"
```

with:

```toml
[objects.interaction]
description = "A call, meeting, email, note, Slack thread, product doc or piece of customer feedback. Its text is what facts quote."
key = "source and record id"

[objects.product]
description = "Something the company sells."
key = "normalised name"
```

In `src/hunter/ontology.toml`, replace:

```toml
interaction_account = { from = "interaction", to = "account", description = "The conversation was with this account." }
```

with:

```toml
interaction_account = { from = "interaction", to = "account", description = "The conversation was with this account." }
deal_product = { from = "deal", to = "product", description = "The deal is for this product." }
interaction_product = { from = "interaction", to = "product", description = "The text is about this product." }
interaction_contact = { from = "interaction", to = "contact", description = "This person wrote or took part in it." }
```

In `src/hunter/ontology.toml`, replace:

```toml
buyer_role = "The job of the person who drove or blocked the decision."
```

with:

```toml
buyer_role = "The job of the person who drove or blocked the decision."
buying_signal = "Something the buyer said that shows intent or timing."
feature_request = "Something the buyer asked the product to do."
strategy = "What the seller did that the buyer responded to."

# What each kind of interaction is. Set by the importer, never by a file's own header.
# Description only: which kinds count as buyer evidence is fixed in analyze.BUYER_EVIDENCE.
[interaction_kinds]
conversation = "A call, meeting, email or note, from a file, a connector or Sellbird. Buyer evidence."
slack_thread = "A Slack thread, or one day of a channel's messages outside threads. Buyer evidence."
feedback = "A support ticket, NPS or survey answer, or review. Buyer evidence, after the sale."
product_doc = "The company's own text about what it sells. Never buyer evidence."
```

In `src/hunter/ingest.py`, replace:

```python
def add_interaction(con, source: str, source_id: str, name: str, text: str, meta: dict) -> dict:
    """Store one conversation and link it to its deal or account.

    meta may name a deal (its name or record id), an account (its domain), a date, a type and a title.
    Linking is tried on every import, so a conversation imported before its deal links once the deal exists.
    """
    src_id, changed = put_source(con, source, "interaction", source_id, meta, text=text, source_ts=parse_date(meta.get("date")))
    key = f"{source}:{source_id}"
    existing = con.execute("SELECT id FROM object WHERE type='interaction' AND key=?", (key,)).fetchone()
    if changed or not existing:
        props = {"type": meta.get("type", "conversation"), "date": parse_date(meta.get("date")), "file": source_id}
        interaction = upsert_object(con, "interaction", key, meta.get("title") or name, props, src_id)
        if existing:  # its text changed, so it is unread again
            log(con, "interaction_changed", "hunter", interaction_id=interaction)
    else:
        interaction = existing["id"]
    deal, ambiguous = find_deal(con, source, str(meta["deal"])) if meta.get("deal") else (None, False)
```

with:

```python
# The source record kind each interaction kind is stored under. Conversations keep their old kind.
RECORD_KIND = {"conversation": "interaction", "slack_thread": "slack_thread", "product_doc": "product_doc", "feedback": "feedback"}


def put_interaction(con, kind: str, source: str, source_id: str, title: str, text: str, payload: dict, props: dict) -> tuple[int, int, bool]:
    """Store one interaction's text and its object. Returns (interaction, source record, whether it is new or changed).

    The kind is set here, by the importer, never by a file's own header. A conversation keeps its old key;
    every other kind's key starts with its kind, so a source name used for two kinds never joins them.
    """
    src_id, changed = put_source(con, source, RECORD_KIND[kind], source_id, payload, text=text, source_ts=props.get("date"))
    key = f"{source}:{source_id}" if kind == "conversation" else f"{kind}:{source}:{source_id}"
    existing = con.execute("SELECT id FROM object WHERE type='interaction' AND key=?", (key,)).fetchone()
    if changed or not existing:
        interaction = upsert_object(con, "interaction", key, title, {**props, "kind": kind, "file": source_id}, src_id)
        if existing:  # its text changed, so it is unread again
            log(con, "interaction_changed", "hunter", interaction_id=interaction)
    else:
        interaction = existing["id"]
    return interaction, src_id, changed


def add_interaction(con, source: str, source_id: str, name: str, text: str, meta: dict) -> dict:
    """Store one conversation and link it to its deal or account.

    meta may name a deal (its name or record id), an account (its domain), a date, a type and a title.
    Linking is tried on every import, so a conversation imported before its deal links once the deal exists.
    """
    props = {"type": meta.get("type", "conversation"), "date": parse_date(meta.get("date"))}
    interaction, src_id, changed = put_interaction(con, "conversation", source, source_id, meta.get("title") or name, text, meta, props)
    deal, ambiguous = find_deal(con, source, str(meta["deal"])) if meta.get("deal") else (None, False)
```

(The rest of `add_interaction` is unchanged.)

- [ ] **Step 4: Run the tests and make sure they pass**

Run: `uv run pytest -q`
Expected: PASS, with no other test broken.

- [ ] **Step 5: Commit**

```bash
git add src/hunter/ontology.toml src/hunter/ingest.py tests/test_facts.py
git commit -s -m "feat: Nine fact types, the product object and an interaction kind set by the importer

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 2: Products from deal rows, products as a dimension, and the contact's role

**Files:**
- Modify: `src/hunter/ingest.py` (`SYNONYMS`, `INTERNAL`, two new functions before `refuse_in_demo`, `import_rows`)
- Modify: `src/hunter/analyze.py` (`deals`)
- Modify: `tests/test_ingest.py`

**Spec:** §5 (Products; Contacts gain a `role`: the synonyms).

**Interfaces:**
- Consumes: `ingest.slug`, `ingest.upsert_object`, `ingest.add_link`.
- Produces: `ingest.find_product(con, name: str | None) -> int | None` (an existing product by `slug(name)`); `ingest.resolve_product(con, name: str | None, src_id: int) -> int | None` (find or create; whitespace collapsed; `None` for an empty name). Deal synonyms gain `product`; contact synonyms gain `role`. `analyze.deals(con)[i]["dims"]["product"]` is the set of linked product names.

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_ingest.py`:

```python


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
```

- [ ] **Step 2: Run them to make sure they fail**

Run: `uv run pytest -q tests/test_ingest.py`
Expected: FAIL: no `product` objects; `dims["product"]` is the raw string; `KeyError: 'role'` (the column was kept as `buying_role`).

- [ ] **Step 3: Write the implementation**

In `src/hunter/ingest.py`, replace:

```python
        "is_closed": ["hs_is_closed", "is closed", "isclosed"],
    },
```

with:

```python
        "is_closed": ["hs_is_closed", "is closed", "isclosed"],
        "product": ["product", "product name", "products"],
    },
```

In `src/hunter/ingest.py`, replace:

```python
        "account_id": ["associated company id", "company id"],
    },
}
```

with:

```python
        "account_id": ["associated company id", "company id"],
        "role": ["role", "contact role", "buying role"],
    },
}
```

In `src/hunter/ingest.py`, replace:

```python
INTERNAL = {"account_name", "account_domain", "account_id", "contact_email"}
```

with:

```python
INTERNAL = {"account_name", "account_domain", "account_id", "contact_email", "product"}
```

In `src/hunter/ingest.py`, replace:

```python
def refuse_in_demo(con) -> None:
```

with:

```python
def find_product(con, name: str | None) -> int | None:
    """A product Hunter already holds, by normalised name."""
    row = con.execute("SELECT id FROM object WHERE type='product' AND key=?", (slug(name or ""),)).fetchone()
    return row["id"] if row else None


def resolve_product(con, name: str | None, src_id: int) -> int | None:
    """Find a product by normalised name, or create it. Only deal rows and product docs create products."""
    name = " ".join(str(name or "").split())
    if not slug(name):
        return None
    return find_product(con, name) or upsert_object(con, "product", slug(name), name, {}, src_id)


def refuse_in_demo(con) -> None:
```

In `src/hunter/ingest.py` (`import_rows`), replace:

```python
            if account:
                add_link(con, "deal_account", deal, account, src_id)
            email = str(row.get("contact_email") or "").lower()
```

with:

```python
            if account:
                add_link(con, "deal_account", deal, account, src_id)
            for name in str(row.get("product") or "").split(";"):
                product = resolve_product(con, name, src_id)
                if product:
                    add_link(con, "deal_product", deal, product, src_id)
            email = str(row.get("contact_email") or "").lower()
```

In `src/hunter/analyze.py` (`deals`), replace:

```python
    accounts = {r["id"]: json.loads(r["props"]) for r in con.execute("SELECT id, props FROM object WHERE type='account'")}
```

with:

```python
    accounts = {r["id"]: json.loads(r["props"]) for r in con.execute("SELECT id, props FROM object WHERE type='account'")}
    products: dict[int, set] = {}
    for r in con.execute("SELECT l.from_id, o.name FROM link l JOIN object o ON o.id=l.to_id WHERE l.type='deal_product'"):
        products.setdefault(r["from_id"], set()).add(r["name"])
```

In `src/hunter/analyze.py` (`deals`), replace:

```python
        if isinstance(account.get("employees"), (int, float)):
            dims.setdefault("company_size", {size_band(account["employees"])})
```

with:

```python
        if isinstance(account.get("employees"), (int, float)):
            dims.setdefault("company_size", {size_band(account["employees"])})
        if r["id"] in products:
            dims["product"] = products[r["id"]]
```

- [ ] **Step 4: Run the tests and make sure they pass**

Run: `uv run pytest -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/hunter/ingest.py src/hunter/analyze.py tests/test_ingest.py
git commit -s -m "feat: Products from a deal's product column, as links and a dimension; a contact's role

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 3: Product docs, from files and from Claude, never read and never a fact

**Files:**
- Modify: `src/hunter/ingest.py` (imports; `import_conversations`; new helpers and a product docs section before `# --- folders and records from an agent`; `import_path`; `import_records`)
- Modify: `src/hunter/facts.py` (`unread`, `record`, two new functions)
- Create: `tests/fixtures/product_docs/route-planner.md`, `tests/fixtures/product_docs/guides/fleet-tracker.txt`, `tests/fixtures/product_docs/pricing.html`, `tests/fixtures/product_docs/.drafts/old.md`
- Create: `tests/test_product_docs.py`
- Modify: `tests/test_ingest.py` (one `match=`)

**Spec:** §4 (`.html` only as product docs), §7 (both routes; what a doc is for), §9 fences 1 and 2, §12 (identity), §14 (the product doc rows).

**Interfaces:**
- Consumes: `put_interaction` (Task 1), `resolve_product` (Task 2), `HEADER_LINE`, `refuse_in_demo`, `map_row`, `import_rows`.
- Produces (`ingest`): `header_lines(text: str, keys: set[str]) -> dict`; `all_or_nothing(con)` (a context manager: rolls back and re-raises on any error, commits otherwise); `html_text(html: str) -> tuple[str, str]` (text, title); `add_product_doc(con, source, source_id, title, text, product, date=None) -> bool`; `import_product_docs(con, path, product=None, source="product_docs") -> dict` (`files`, `new_or_changed`, `by_product`, `not_imported`); `import_product_doc_records(con, records, source) -> dict` (`rows`, `new_or_changed`, `skipped_no_identity`, `skipped_no_text`); constants `NAME_THE_PRODUCT`, `NO_PDF`, `NOT_A_DOC`, `TOO_BIG`, `MAX_DOC_BYTES`; `import_path(con, path, kind=None, product=None)` returns `product_docs` for kind `product_doc`; `RECORD_KINDS` (`deal`, `account`, `contact`, `product_doc`); `import_records` dispatches `product_doc`.
- Produces (`facts`): `PRODUCT_DOC` (the refusal sentence); `kind_of(row) -> str` (`conversation` when the prop is missing); `readable(row) -> bool`; `unread` skips what is not readable; `record` raises `ValueError(PRODUCT_DOC)` on a product doc.

- [ ] **Step 1: Write the fixtures**

Create `tests/fixtures/product_docs/route-planner.md`:

```markdown
title: Route Planner overview
date: 2026-11-02

# Route Planner

Route Planner plans every driver's day in minutes. Teams tell us manual routing takes hours every morning.
Quotes go out the same day, and each driver gets every change by text.
```

Create `tests/fixtures/product_docs/guides/fleet-tracker.txt`:

```text
product: Fleet Tracker
title: Fleet Tracker basics

Fleet Tracker shows where every van is, live. We want quotes out the same day.
```

Create `tests/fixtures/product_docs/pricing.html`:

```html
<!doctype html>
<html>
<head><title>Route Planner pricing</title><style>.plan { color: #222; }</style>
<script>var tracking = "SCRIPT-SENTINEL-7f3a";</script></head>
<body>
<nav><a href="/">Home</a> <a href="/docs">Docs</a> NAV-SENTINEL-2c9d</nav>
<main>
<h1>Pricing</h1>
<p>One plan per depot. Honestly, the implementation looks complex for a team our size, so setup is included.</p>
<ul><li>Unlimited drivers</li><li>Same-day quotes</li></ul>
</main>
</body>
</html>
```

Create `tests/fixtures/product_docs/.drafts/old.md` (a hidden folder, never imported as a doc):

```markdown
product: Old Product
A draft that is never imported.
```

- [ ] **Step 2: Write the failing tests**

In `tests/test_ingest.py`, replace:

```python
    with pytest.raises(ValueError, match="deal, account or contact"):
        ingest.import_records(con, "invoice", [], "hubspot")
```

with:

```python
    with pytest.raises(ValueError, match="kind must be one of: deal, account, contact"):
        ingest.import_records(con, "invoice", [], "hubspot")
```

Create `tests/test_product_docs.py`:

```python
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
    again = ingest.import_path(con, DOCS, kind="product_doc", product="Route Planner")
    assert again["product_docs"]["new_or_changed"] == 0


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
```

- [ ] **Step 3: Run them to make sure they fail**

Run: `uv run pytest -q tests/test_product_docs.py tests/test_ingest.py`
Expected: FAIL: seven product doc tests (`import_path() got an unexpected keyword argument 'product'`, and `kind must be deal, account or contact.` for the records route) and the edited `match=` in `test_ingest.py`. `test_a_folder_import_without_a_kind_still_ignores_html` already passes: it guards today's behaviour.

- [ ] **Step 4: Write the implementation**

In `src/hunter/ingest.py`, replace:

```python
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
```

with:

```python
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
```

In `src/hunter/ingest.py` (`import_conversations`), replace:

```python
        text = path.read_text(encoding="utf-8-sig", errors="replace")
        meta = {}
        for line in text.splitlines()[:8]:
            match = HEADER_LINE.match(line.strip())
            if not match or match.group(1).lower() not in HEADER_KEYS:
                break
            meta[match.group(1).lower()] = match.group(2).strip()
        added = add_interaction(con, source, f"{path.parent.name}/{path.name}", path.stem, text, meta)
```

with:

```python
        text = path.read_text(encoding="utf-8-sig", errors="replace")
        meta = header_lines(text, HEADER_KEYS)
        added = add_interaction(con, source, f"{path.parent.name}/{path.name}", path.stem, text, meta)
```

In `src/hunter/ingest.py`, replace:

```python
# --- folders and records from an agent ---------------------------------------------
```

with:

```python
def header_lines(text: str, keys: set[str]) -> dict:
    """The optional `key: value` lines at the top of a file, up to the first line that is not one."""
    meta = {}
    for line in text.splitlines()[:8]:
        match = HEADER_LINE.match(line.strip())
        if not match or match.group(1).lower() not in keys:
            break
        meta[match.group(1).lower()] = match.group(2).strip()
    return meta


@contextmanager
def all_or_nothing(con):
    """A Slack, product doc or feedback import that fails part-way stores nothing from that call."""
    try:
        yield
    except BaseException:
        con.rollback()
        raise
    con.commit()


# --- product docs ---------------------------------------------------------------------

DOC_SUFFIXES = (".md", ".txt", ".html", ".htm")
DOC_HEADER_KEYS = {"product", "title", "date"}
MAX_DOC_BYTES = 2 * 1024 * 1024
NAME_THE_PRODUCT = "Name the product these docs are about."
NO_PDF = "Hunter does not read PDFs. Ask Claude to pass this file's text."
NOT_A_DOC = "Hunter reads product docs in .md, .txt and .html only. Ask Claude to pass this file's text."
TOO_BIG = "Over 2 MB. Ask Claude to pass the text that matters."
DROP_TAGS = {"script", "style", "nav", "noscript", "template", "svg"}
BLOCK_TAGS = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article", "main",
              "header", "footer", "table", "ul", "ol", "pre", "blockquote", "dd", "dt"}


class _HTMLText(HTMLParser):
    """Plain text from HTML with the standard library. Script, style and navigation are dropped."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.title = ""
        self._skip = 0
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        if tag in DROP_TAGS:
            self._skip += 1
        elif tag == "title":
            self._in_title = True
        elif tag in BLOCK_TAGS:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in DROP_TAGS:
            self._skip = max(0, self._skip - 1)
        elif tag == "title":
            self._in_title = False
        elif tag in BLOCK_TAGS:
            self.parts.append("\n")

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        elif not self._skip:
            self.parts.append(data)


def html_text(html: str) -> tuple[str, str]:
    """(text, title) of an HTML page. The HTML itself is never stored."""
    parser = _HTMLText()
    parser.feed(html)
    parser.close()
    lines = (" ".join(line.split()) for line in "".join(parser.parts).splitlines())
    return "\n".join(line for line in lines if line), " ".join(parser.title.split())


def add_product_doc(con, source: str, source_id: str, title: str, text: str, product: str, date=None) -> bool:
    """Store one product doc, linked to its product and to nothing else. Returns whether it is new or changed."""
    product = " ".join(str(product).split())
    payload = {"title": title, "product": product, "date": parse_date(date)}
    interaction, src_id, changed = put_interaction(con, "product_doc", source, source_id, title, text, payload,
                                                   {"date": parse_date(date)})
    product_id = resolve_product(con, product, src_id)
    con.execute("DELETE FROM link WHERE type='interaction_product' AND from_id=? AND to_id!=?", (interaction, product_id))
    add_link(con, "interaction_product", interaction, product_id, src_id)
    return changed


def _files(path: Path) -> list[Path]:
    """One file, or every file under a folder, hidden folders and files left out."""
    if path.is_file():
        return [path]
    return sorted(p for p in path.rglob("*") if p.is_file() and not any(part.startswith(".") for part in p.relative_to(path).parts))


def import_product_docs(con, path: str | Path, product: str | None = None, source: str = "product_docs") -> dict:
    """Import the company's own docs (.md, .txt, .html) about a product.

    A doc is the seller's own text: it links only to its product, never enters the reading queue, and no
    fact is stored from it. A file's own `product:` line wins over the product named for the import.
    """
    docs, not_imported = [], []
    for file in _files(Path(path).expanduser()):
        suffix = file.suffix.lower()
        if suffix not in DOC_SUFFIXES:
            not_imported.append({"file": file.name, "reason": NO_PDF if suffix == ".pdf" else NOT_A_DOC})
        elif file.stat().st_size > MAX_DOC_BYTES:
            not_imported.append({"file": file.name, "reason": TOO_BIG})
        else:
            raw = file.read_text(encoding="utf-8-sig", errors="replace")
            if suffix in (".html", ".htm"):
                text, title = html_text(raw)
                meta = {"title": title} if title else {}
            else:
                text, meta = raw, header_lines(raw, DOC_HEADER_KEYS)
            docs.append((file, text, meta))
    if any(not (meta.get("product") or (product or "").strip()) for _, _, meta in docs):
        raise ValueError(NAME_THE_PRODUCT)
    counts = {"files": len(docs), "new_or_changed": 0, "by_product": {}}
    with all_or_nothing(con):
        for file, text, meta in docs:
            name = " ".join((meta.get("product") or product).split())
            counts["new_or_changed"] += add_product_doc(
                con, source, f"{file.parent.name}/{file.name}", meta.get("title") or file.stem, text, name, meta.get("date"))
            counts["by_product"][name] = counts["by_product"].get(name, 0) + 1
        log(con, "import", "hunter", source=source, kind="product_doc", files=counts["files"],
            new_or_changed=counts["new_or_changed"], not_imported=len(not_imported))
    return {**counts, "not_imported": not_imported}


def import_product_doc_records(con, records: list[dict], source: str) -> dict:
    """Product doc text Claude passes, such as a PDF it read: each record has id, title, text, product and maybe date."""
    if any(not str(r.get("product") or "").strip() for r in records):
        raise ValueError(NAME_THE_PRODUCT)
    counts = {"rows": 0, "new_or_changed": 0, "skipped_no_identity": 0, "skipped_no_text": 0}
    with all_or_nothing(con):
        for record in records:
            counts["rows"] += 1
            ident, text = str(record.get("id") or "").strip(), str(record.get("text") or "")
            if not ident:
                counts["skipped_no_identity"] += 1
            elif not text.strip():
                counts["skipped_no_text"] += 1
            else:
                counts["new_or_changed"] += add_product_doc(
                    con, source, ident, str(record.get("title") or ident), text, str(record["product"]), record.get("date"))
        log(con, "import", "hunter", source=source, kind="product_doc", **counts)
    return counts


# --- folders and records from an agent ---------------------------------------------
```

In `src/hunter/ingest.py`, replace:

```python
def import_path(con, path: str | Path, kind: str | None = None) -> dict:
    """Import one CSV, or a folder of CSV exports and conversation files."""
    refuse_in_demo(con)
    path = Path(path).expanduser()
    if not path.exists():
        raise ValueError(f"Nothing found at {path}.")
    if path.is_file():
```

with:

```python
def import_path(con, path: str | Path, kind: str | None = None, product: str | None = None) -> dict:
    """Import one CSV, or a folder of CSV exports and conversation files, or product docs (kind product_doc)."""
    refuse_in_demo(con)
    path = Path(path).expanduser()
    if not path.exists():
        raise ValueError(f"Nothing found at {path}.")
    if kind == "product_doc":
        docs = import_product_docs(con, path, product)
        return {"imported": [], "not_imported": docs.pop("not_imported"), "conversations": None, "product_docs": docs}
    if product:
        raise ValueError("product goes with kind product_doc, for the company's own docs.")
    if path.is_file():
```

In `src/hunter/ingest.py`, replace:

```python
def import_records(con, kind: str, records: list[dict], source: str = "agent") -> dict:
    """Import records an agent pulled from a connector. Field names are mapped as a CSV's columns are."""
    if kind not in SYNONYMS:
        raise ValueError("kind must be deal, account or contact.")
    if len(records) > MAX_RECORDS:
        raise ValueError(f"Send at most {MAX_RECORDS} records per call, and the rest in further calls.")
    refuse_in_demo(con)
    plain = lambda v: v if v is None or isinstance(v, str) else json.dumps(v, default=str) if isinstance(v, (list, dict)) else str(v)
    # HubSpot's API nests a record's fields under "properties".
    flat = [{**r, **r["properties"]} if isinstance(r.get("properties"), dict) else r for r in records]
    rows = [map_row(kind, {str(key): plain(value) for key, value in record.items() if key != "properties"}) for record in flat]
    counts = import_rows(con, kind, rows, source)
    total = con.execute("SELECT COUNT(*) FROM source_record WHERE source=? AND kind=?", (source, kind)).fetchone()[0]
    result = {"kind": kind, "source": source, **counts, "total_from_this_source": total}
    if kind == "deal" and rows and not any(k in row for row in rows for k in ("stage", "is_closed", "is_closed_won", "outcome")):
```

with:

```python
RECORD_KINDS = ("deal", "account", "contact", "product_doc")


def import_records(con, kind: str, records: list[dict], source: str = "agent") -> dict:
    """Import records an agent pulled from a connector. Field names are mapped as a CSV's columns are."""
    if kind not in RECORD_KINDS:
        raise ValueError(f"kind must be one of: {', '.join(RECORD_KINDS)}.")
    if len(records) > MAX_RECORDS:
        raise ValueError(f"Send at most {MAX_RECORDS} records per call, and the rest in further calls.")
    refuse_in_demo(con)
    plain = lambda v: v if v is None or isinstance(v, str) else json.dumps(v, default=str) if isinstance(v, (list, dict)) else str(v)
    # HubSpot's API nests a record's fields under "properties".
    flat = [{**r, **r["properties"]} if isinstance(r.get("properties"), dict) else r for r in records]
    flat = [{str(key): plain(value) for key, value in record.items() if key != "properties"} for record in flat]
    if kind == "product_doc":
        counts, rows = import_product_doc_records(con, flat, source), []
    else:
        rows = [map_row(kind, record) for record in flat]
        counts = import_rows(con, kind, rows, source)
    total = con.execute("SELECT COUNT(*) FROM source_record WHERE source=? AND kind=?", (source, kind)).fetchone()[0]
    result = {"kind": kind, "source": source, **counts, "total_from_this_source": total}
    if kind == "deal" and rows and not any(k in row for row in rows for k in ("stage", "is_closed", "is_closed_won", "outcome")):
```

In `src/hunter/facts.py`, replace:

```python
MIN_QUOTE = 12
```

with:

```python
MIN_QUOTE = 12
PRODUCT_DOC = "A product doc is your own text, not a buyer's. Hunter does not store buyer facts from it."
```

In `src/hunter/facts.py` (`unread`), replace:

```python
    rows = con.execute("SELECT * FROM object WHERE type='interaction' ORDER BY id").fetchall()
    return sorted((row for row in rows if row["id"] not in done), key=lambda row: tries.get(row["id"], 0))
```

with:

```python
    rows = [row for row in con.execute("SELECT * FROM object WHERE type='interaction' ORDER BY id") if readable(row)]
    return sorted((row for row in rows if row["id"] not in done), key=lambda row: tries.get(row["id"], 0))


def kind_of(row) -> str:
    """An interaction's kind. One stored before kinds existed is a conversation."""
    return json.loads(row["props"]).get("kind", "conversation")


def readable(row) -> bool:
    """Whether an interaction belongs in the reading queue. A product doc never does."""
    return kind_of(row) != "product_doc"
```

In `src/hunter/facts.py` (`record`), replace:

```python
    if not row:
        raise ValueError(f"No conversation has id {interaction_id}.")
    src_id, raw = _source(con, row)
```

with:

```python
    if not row:
        raise ValueError(f"No conversation has id {interaction_id}.")
    if kind_of(row) == "product_doc":
        raise ValueError(PRODUCT_DOC)
    src_id, raw = _source(con, row)
```

- [ ] **Step 5: Run the tests and make sure they pass**

Run: `uv run pytest -q`
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add src/hunter/ingest.py src/hunter/facts.py tests/fixtures/product_docs tests/test_product_docs.py tests/test_ingest.py
git commit -s -m "feat: Product docs from files and from Claude, linked to their product and never read as buyer text

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 4: The counting fence: seller text never reaches patterns, win/loss or tallies

**Files:**
- Modify: `src/hunter/analyze.py` (import, `BUYER_EVIDENCE`, `evidence`, `deals`, `fact_tallies`)
- Modify: `tests/test_analyze.py`

**Spec:** §2 (byte-for-byte), §9 (fence 3; "calls read" counts only buyer evidence), §15 ("Seller text kept out of patterns").

**Interfaces:**
- Consumes: `facts.kind_of` (Task 3), `ingest.import_product_docs` (Task 3), `sample.generate`, `sample.load`.
- Produces: `analyze.BUYER_EVIDENCE = frozenset({"conversation", "slack_thread", "feedback"})`; `analyze.evidence(con) -> tuple[set[int], set[int]]` (interaction ids that are buyer evidence; source record ids that are not, including every `product_doc` source record). `deals`, `patterns`, `win_loss` and `fact_tallies` skip any fact whose `source_record_id` is in the second set; `calls_read` counts only buyer-evidence interactions.

- [ ] **Step 1: Write the failing test**

Append to `tests/test_analyze.py`:

```python


def test_seller_text_never_changes_patterns_win_loss_or_tallies(con, tmp_path):
    import json
    from pathlib import Path

    from hunter import query, sample

    sample.generate(tmp_path / "s", deals=120, accounts=30)
    sample.load(con, tmp_path / "s")

    def snapshot():
        dims = analyze.win_loss(con)["dimensions"]
        out = {"patterns": analyze.patterns(con), "tallies": analyze.fact_tallies(con),
               "win_loss": {d: analyze.win_loss(con, d or None) for d in ["", *dims]}}
        return json.dumps(out, sort_keys=True, default=sorted)

    before, unread_before = snapshot(), query.status(con)["gaps"]["conversations_not_read"]
    ingest.import_product_docs(con, Path(__file__).parent / "fixtures" / "product_docs", "Route Planner")
    doc = con.execute("SELECT id, prop_source FROM object WHERE key LIKE 'product_doc:%' ORDER BY id").fetchone()
    with pytest.raises(ValueError, match="your own text"):
        facts.record(con, doc["id"], [{"type": "objection", "value": "complexity", "quote": COMPLEX}])
    won = con.execute("SELECT id FROM object WHERE type='deal' AND json_extract(props, '$.outcome')='won'").fetchone()["id"]
    src = json.loads(doc["prop_source"])["file"]
    for target in (won, doc["id"]):  # facts that reached a product doc by a path that skips facts.record
        con.execute("INSERT INTO fact(object_id, predicate, value, status, source_record_id, quote, created_at, created_by)"
                    " VALUES (?, 'objection', 'complexity', 'extracted', ?, 'Honestly, the implementation looks complex', '', 'sql')",
                    (target, src))
    assert snapshot() == before
    assert query.status(con)["gaps"]["conversations_not_read"] == unread_before
    assert not any(r["key"].startswith("product_doc:") for r in facts.unread(con))
```

(`ingest.import_product_docs` is called directly because `import_path` refuses real data while the sample's records are loaded.)

- [ ] **Step 2: Run it to make sure it fails**

Run: `uv run pytest -q tests/test_analyze.py`
Expected: FAIL at `assert snapshot() == before`: the fact inserted on a won deal from a product doc's record shows up in `patterns` and `fact_tallies`.

- [ ] **Step 3: Write the implementation**

In `src/hunter/analyze.py`, replace:

```python
from .facts import read_ids
```

with:

```python
from .facts import kind_of, read_ids
```

In `src/hunter/analyze.py`, replace:

```python
DECIDED = ("won", "lost")
```

with:

```python
DECIDED = ("won", "lost")
# The interaction kinds whose facts count as buyer evidence. Fixed here, not read from ontology.toml,
# so a user's own ontology file cannot move product docs across.
BUYER_EVIDENCE = frozenset({"conversation", "slack_thread", "feedback"})
```

In `src/hunter/analyze.py`, replace:

```python
def deals(con, goal: str = "won") -> list[dict]:
    """Every deal with its result for the goal and the dimensions it can be grouped by."""
    _goal(goal)
    read = read_ids(con)
```

with:

```python
def evidence(con) -> tuple[set[int], set[int]]:
    """(interactions that are buyer evidence, source records that are not).

    A fact whose source record is seller text is never counted, however it got there.
    """
    buyer, seller = set(), {r["id"] for r in con.execute("SELECT id FROM source_record WHERE kind='product_doc'")}
    for r in con.execute("SELECT * FROM object WHERE type='interaction'"):
        if kind_of(r) in BUYER_EVIDENCE:
            buyer.add(r["id"])
        else:
            seller.add(json.loads(r["prop_source"]).get("file"))
    return buyer, seller


def deals(con, goal: str = "won") -> list[dict]:
    """Every deal with its result for the goal and the dimensions it can be grouped by."""
    _goal(goal)
    read = read_ids(con)
    buyer, seller = evidence(con)
```

In `src/hunter/analyze.py` (`deals`), replace:

```python
    calls_read = {
        r["to_id"] for r in con.execute("SELECT from_id, to_id FROM link WHERE type='interaction_deal'") if r["from_id"] in read
    }
    fact_dims: dict[int, dict[str, set]] = {}
    for r in con.execute("SELECT object_id, predicate, value FROM fact WHERE status != 'rejected'"):
        fact_dims.setdefault(r["object_id"], {}).setdefault(r["predicate"], set()).add(r["value"])
```

with:

```python
    calls_read = {
        r["to_id"] for r in con.execute("SELECT from_id, to_id FROM link WHERE type='interaction_deal'")
        if r["from_id"] in read and r["from_id"] in buyer
    }
    fact_dims: dict[int, dict[str, set]] = {}
    for r in con.execute("SELECT object_id, predicate, value, source_record_id FROM fact WHERE status != 'rejected'"):
        if r["source_record_id"] in seller:
            continue
        fact_dims.setdefault(r["object_id"], {}).setdefault(r["predicate"], set()).add(r["value"])
```

In `src/hunter/analyze.py` (`fact_tallies`), replace:

```python
    by_id = {d["id"]: d for d in deals(con)}
    out: dict[str, dict[str, dict]] = {}
    seen = set()
    rows = con.execute(
        "SELECT f.predicate, f.value, f.quote, f.object_id, s.source_id FROM fact f"
        " JOIN source_record s ON s.id = f.source_record_id WHERE f.status != 'rejected' ORDER BY f.id"
    )
    for r in rows:
        deal = by_id.get(r["object_id"])
```

with:

```python
    by_id = {d["id"]: d for d in deals(con)}
    seller = evidence(con)[1]
    out: dict[str, dict[str, dict]] = {}
    seen = set()
    rows = con.execute(
        "SELECT f.predicate, f.value, f.quote, f.object_id, f.source_record_id, s.source_id FROM fact f"
        " JOIN source_record s ON s.id = f.source_record_id WHERE f.status != 'rejected' ORDER BY f.id"
    )
    for r in rows:
        if r["source_record_id"] in seller:
            continue
        deal = by_id.get(r["object_id"])
```

- [ ] **Step 4: Run the tests and make sure they pass**

Run: `uv run pytest -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/hunter/analyze.py tests/test_analyze.py
git commit -s -m "feat: Count a fact only when its source is buyer evidence, never a product doc

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 5: The Slack channel list, approved through a preview

**Files:**
- Modify: `src/hunter/ingest.py` (a Slack channel list section before `# --- folders and records from an agent`)
- Modify: `src/hunter/actions.py` (import, two functions, `ACTIONS`)
- Modify: `tests/conftest.py` (`CRM_ACCOUNTS`, the `crm` fixture)
- Create: `tests/test_slack.py`

**Spec:** §6 (Naming the channels), §3 decisions (the owner can tie a channel to a deal; links only to what exists), §13 (the list is stored as the action's event).

**Interfaces:**
- Consumes: `ingest.norm_domain`, `ingest.norm_name`, `ingest.find_alias`, `ingest.find_deal(con, source, ref) -> (int | None, bool)`, `ingest.parse_date`; `actions.preview(con, name, target_id=0, inputs=None)`, `actions.run(con, preview_id, actor)` (the run logs an `action` event whose payload holds `action`, `inputs` and `result`).
- Produces (`ingest`): `SLACK_NAME` (regex); `NAME_CHANNELS_FIRST`; `named_account(con, ref: str) -> int | None` (an account whose domain or normalised name is exactly `ref`); `clean_slack_channels(con, inputs: dict) -> dict` (`{"channels": [{"name", "account"?, "deal"?, "since"?}], "team_domains": [str]}`, or `ValueError`); `approved_slack(con) -> dict | None` (the same shape, from the newest `set_slack_channels` action's `result["approved"]`, less channels a later `forget_source` result names in `channel`); `slack_change(con, inputs) -> tuple[dict, list[str], str]` (the checked list, the channel names it drops, the preview sentence).
- Produces (`actions`): action `set_slack_channels`, target `"slack"`; its run result is `{"approved": <checked list>, "dropped": [names], "note"?: str}`.
- Produces (tests, `tests/conftest.py`): `CRM_ACCOUNTS` (Northwind `northwind.example`, Blue Harbor `blueharbor.example`, Lanternfly `lanternfly.example`, the owner's own company); fixture `crm(con)`: those accounts, the won deal "Northwind rollout" (record id `d1`) on Northwind, and the contact Dana Reyes `dana@northwind.example`, all from source `hubspot`.

- [ ] **Step 1: Write the failing tests**

Append to `tests/conftest.py`:

```python


CRM_ACCOUNTS = [{"_id": "a1", "name": "Northwind", "domain": "northwind.example"},
                {"_id": "a2", "name": "Blue Harbor", "domain": "blueharbor.example"},
                {"_id": "a3", "name": "Lanternfly", "domain": "lanternfly.example"}]


@pytest.fixture
def crm(con):
    """The owner's CRM, as Slack and feedback find it: three accounts (Lanternfly is the owner's own company),
    one won deal and one known contact."""
    from hunter import ingest

    ingest.import_rows(con, "account", CRM_ACCOUNTS, "hubspot")
    ingest.import_rows(con, "deal", [{"_id": "d1", "name": "Northwind rollout", "stage": "Closed Won",
                                      "account_domain": "northwind.example"}], "hubspot")
    ingest.import_rows(con, "contact", [{"email": "dana@northwind.example", "first_name": "Dana", "last_name": "Reyes"}], "hubspot")
    return con
```

Create `tests/test_slack.py`:

```python
import json

import pytest

from hunter import actions, ingest


def approve(con, channels, team_domains=("lanternfly.example",)):
    shown = actions.preview(con, "set_slack_channels", inputs={"channels": channels, "team_domains": list(team_domains)})
    return shown, actions.run(con, shown["preview_id"], "chat")


def test_nothing_is_approved_until_the_owner_names_channels(crm):
    assert ingest.approved_slack(crm) is None


def test_the_preview_names_every_channel_and_says_dms_are_never_imported(crm):
    shown, done = approve(crm, [{"name": "ext-northwind", "account": "northwind.example", "since": "2026-01-01"},
                                {"name": "ext-blueharbor", "since": "2026-01-01"}, {"name": "deals", "since": "2026-01-01"}],
                          team_domains=())
    assert shown["will_happen"] == (
        "Hunter will import 3 Slack channels: ext-northwind (northwind.example), ext-blueharbor and deals, from 2026-01-01. "
        "Direct messages and group messages are never imported.")
    assert [c["name"] for c in ingest.approved_slack(crm)["channels"]] == ["ext-northwind", "ext-blueharbor", "deals"]
    assert done["dropped"] == []


@pytest.mark.parametrize("name, words", [
    ("mpdm-dana--sam-1", "group direct message"), ("D024BE91L", "not a plain Slack channel name"),
    ("#general", "not a plain Slack channel name"), ("", "not a plain Slack channel name")])
def test_a_direct_message_or_a_name_that_is_not_a_channel_is_refused(crm, name, words):
    with pytest.raises(ValueError, match=words):
        actions.preview(crm, "set_slack_channels", inputs={"channels": [{"name": name}]})


@pytest.mark.parametrize("entry, words", [
    ({"name": "ext-x", "account": "nowhere.example"}, "no account whose domain or name is exactly"),
    ({"name": "ext-x", "deal": "No such deal"}, "no deal named or numbered"),
    ({"name": "ext-x", "since": "soon"}, "is not a date")])
def test_an_account_deal_or_date_hunter_cannot_find_is_refused(crm, entry, words):
    with pytest.raises(ValueError, match=words):
        actions.preview(crm, "set_slack_channels", inputs={"channels": [entry]})


def test_a_new_list_replaces_the_old_and_a_dropped_channel_is_not_deleted(crm):
    approve(crm, ["ext-northwind", "deals"])
    shown, done = approve(crm, [{"name": "ext-northwind", "deal": "Northwind rollout"}])
    assert "deals is taken off the list; what was imported stays until you forget it." in shown["will_happen"]
    assert "People at lanternfly.example are your team, never the buyer." in shown["will_happen"]
    assert done["dropped"] == ["deals"] and "forget_source" in done["note"]
    assert ingest.approved_slack(crm) == {"channels": [{"name": "ext-northwind", "deal": "Northwind rollout"}],
                                          "team_domains": ["lanternfly.example"]}
```

- [ ] **Step 2: Run them to make sure they fail**

Run: `uv run pytest -q tests/test_slack.py`
Expected: FAIL: `module 'hunter.ingest' has no attribute 'approved_slack'` and `'set_slack_channels' is not an action`.

- [ ] **Step 3: Write the implementation**

In `src/hunter/ingest.py`, replace:

```python
# --- folders and records from an agent ---------------------------------------------
```

with:

```python
# --- Slack: the channel list --------------------------------------------------------

SLACK_NAME = re.compile(r"^[a-z0-9][a-z0-9_-]{0,79}$")
NAME_CHANNELS_FIRST = "Name the Slack channels to import first."


def named_account(con, ref: str) -> int | None:
    """An account Hunter already holds whose domain or normalised name is exactly this."""
    domain, name = norm_domain(ref), norm_name(ref)
    return (find_alias(con, "account", f"d:{domain}") if domain else None) or (
        find_alias(con, "account", f"n:{name}") if name else None)


def clean_slack_channels(con, inputs: dict) -> dict:
    """The channel list the owner is asked to approve, checked. Only plain channel names; never a direct message."""
    channels = inputs.get("channels")
    if not isinstance(channels, list) or not channels:
        raise ValueError("Give channels: a list of the Slack channels to import, each with its name.")
    out, seen = [], set()
    for item in channels:
        item = {"name": item} if isinstance(item, str) else dict(item or {})
        name = str(item.get("name") or "").strip()
        if name.startswith("mpdm-"):
            raise ValueError(f"{name} is a group direct message. Hunter never imports direct messages.")
        if not SLACK_NAME.match(name):
            raise ValueError(f"'{name}' is not a plain Slack channel name: lower-case letters, digits, - and _, without #.")
        if name in seen:
            raise ValueError(f"{name} is listed twice.")
        seen.add(name)
        entry = {"name": name}
        if str(item.get("account") or "").strip():
            entry["account"] = str(item["account"]).strip()
            if not named_account(con, entry["account"]):
                raise ValueError(f"Hunter holds no account whose domain or name is exactly '{entry['account']}'.")
        if str(item.get("deal") or "").strip():
            entry["deal"] = str(item["deal"]).strip()
            deal, ambiguous = find_deal(con, "slack", entry["deal"])
            if not deal:
                raise ValueError(f"Two deals are called '{entry['deal']}'. Give the deal's record id." if ambiguous
                                 else f"Hunter holds no deal named or numbered '{entry['deal']}'.")
        if item.get("since"):
            entry["since"] = parse_date(item["since"])
            if not entry["since"]:
                raise ValueError(f"'{item['since']}' is not a date. Write it as 2026-01-01.")
        out.append(entry)
    team = sorted({d for d in (norm_domain(x) for x in inputs.get("team_domains") or []) if d})
    return {"channels": out, "team_domains": team}


def approved_slack(con) -> dict | None:
    """The newest approved channel list, less any channel forgotten since. None until the owner names channels."""
    approved = None
    rows = con.execute(
        "SELECT payload FROM event WHERE type='action'"
        " AND json_extract(payload, '$.action') IN ('set_slack_channels', 'forget_source') ORDER BY id"
    )
    for row in rows:
        payload = json.loads(row["payload"])
        result = payload.get("result")
        if not result:  # an action that failed changed nothing
            continue
        if payload["action"] == "set_slack_channels":
            approved = result["approved"]
        elif approved and result.get("channel"):
            approved = {**approved, "channels": [c for c in approved["channels"] if c["name"] != result["channel"]]}
    return approved


def _listed(items: list[str]) -> str:
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} and {items[-1]}"


def slack_change(con, inputs: dict) -> tuple[dict, list[str], str]:
    """(the checked list, the channels it drops, the sentence the owner approves)."""
    clean = clean_slack_channels(con, inputs)
    before = {c["name"] for c in (approved_slack(con) or {}).get("channels", [])}
    dropped = sorted(before - {c["name"] for c in clean["channels"]})
    sinces = {c.get("since") for c in clean["channels"]}
    shared = next(iter(sinces)) if len(sinces) == 1 else None
    phrases = []
    for c in clean["channels"]:
        notes = [c.get("account"), f"deal {c['deal']}" if c.get("deal") else None,
                 None if shared or not c.get("since") else f"from {c['since']}"]
        notes = [n for n in notes if n]
        phrases.append(c["name"] + (f" ({', '.join(notes)})" if notes else ""))
    count = len(clean["channels"])
    sentence = f"Hunter will import {count} Slack {'channel' if count == 1 else 'channels'}: {_listed(phrases)}"
    sentence += f", from {shared}." if shared else "."
    if clean["team_domains"]:
        sentence += f" People at {_listed(clean['team_domains'])} are your team, never the buyer."
    if dropped:
        sentence += (f" {_listed(dropped)} {'is' if len(dropped) == 1 else 'are'} taken off the list; what was imported "
                     "stays until you forget it.")
    return clean, dropped, sentence + " Direct messages and group messages are never imported."


# --- folders and records from an agent ---------------------------------------------
```

In `src/hunter/actions.py`, replace:

```python
from . import checks
```

with:

```python
from . import checks, ingest
```

In `src/hunter/actions.py`, replace:

```python
ACTIONS = {
```

with:

```python
def _slack_describe(con, target_id, inputs):
    return "slack", ingest.slack_change(con, inputs)[2]


def _slack_apply(con, target_id, inputs, actor):
    clean, dropped, _ = ingest.slack_change(con, inputs)
    result = {"approved": clean, "dropped": dropped}
    if dropped:
        result["note"] = (f"Nothing from {', '.join(dropped)} was deleted. To delete it, preview forget_source "
                          "with that channel.")
    return result


ACTIONS = {
```

In `src/hunter/actions.py`, replace:

```python
    "decline_check_change": (_decline_describe, _decline_apply),
}
```

with:

```python
    "decline_check_change": (_decline_describe, _decline_apply),
    "set_slack_channels": (_slack_describe, _slack_apply),
}
```

- [ ] **Step 4: Run the tests and make sure they pass**

Run: `uv run pytest -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/hunter/ingest.py src/hunter/actions.py tests/conftest.py tests/test_slack.py
git commit -s -m "feat: The Slack channel list, approved in chat through a preview; never a direct message

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 6: Slack threads from the owner's connector: labels, sides, merging and the cap

**Files:**
- Modify: `src/hunter/ingest.py` (a Slack threads section before `# --- folders and records from an agent`; `RECORD_KINDS`; `import_records`)
- Modify: `tests/test_slack.py`

**Spec:** §6 (Route (b); Threads and their text; Speaker labels; Side; title; The size cap), §12 (identity: source `slack`, `<channel_id>/<thread_ts>`, `<channel_id>/day/<YYYY-MM-DD>`; edits), §13 (never stored), §14 (refused channel; cap).

**Interfaces:**
- Consumes: `put_interaction` (Task 1), `all_or_nothing` (Task 3), `approved_slack`, `NAME_CHANNELS_FIRST` (Task 5), `find_alias`, `norm_domain`.
- Produces (`ingest`): `MAX_THREAD_MESSAGES = 300`, `MAX_THREAD_CHARS = 30_000`, `SLACK_TS`, `PERSON`, `SLACK_FIELDS`; `slack_day(ts: str) -> str`; `slack_counts() -> dict` (`messages`, `threads`, `new_or_changed`, `threads_cut`, `buyer_messages`, `skipped_no_ts`, `skipped_other`, `before_since`, `refused_channel: {where: n}`); `_speaker(con, email, team, numbers, key, offset) -> (label, side)`; `_put_thread(con, channel: dict, team: set[str], thread_id: str, batch: list[dict]) -> dict` (`interaction`, `src_id`, `changed`, `cut`, `messages`); `store_slack(con, approved: dict, messages: list[dict], counts: dict) -> None`; `_log_slack(con, counts)`; `import_slack_records(con, records: list[dict]) -> dict`. A message dict passed to `store_slack` has `channel`, `channel_id`, `ts`, `thread_ts`, `text`, `author_email`, `author_key`. A stored thread's payload is `{"channel", "channel_id", "messages": [{"ts", "speaker", "side", "text"}]}`; its text is one `[<speaker>] <text>` line per message; its props carry `date`, `channel`, `cut_at`. `RECORD_KINDS` gains `slack_message`; `STORED_AS = {"slack_message": "slack_thread"}`; the source is always `slack`.

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_slack.py`:

```python


DAY = 1767600000  # 2026-01-05 08:00 UTC


def msg(text, at, author=None, thread=None, channel="ext-northwind", channel_id="C01", **extra):
    """One message as Claude passes it from the owner's Slack connector."""
    record = {"channel": channel, "channel_id": channel_id, "ts": f"{DAY + at}.000100", "text": text, **extra}
    if author:
        record["author_email"] = author
    if thread is not None:
        record["thread_ts"] = f"{DAY + thread}.000100"
    return record


THREAD = [
    msg("We need this live before our Q3 peak, honestly.", 0, "dana@northwind.example", thread=0),
    msg("Understood. I'll send the rollout plan today.", 60, "sam@lanternfly.example", thread=0),
    msg("Our ops lead wants to see the driver app first.", 120, "lee@northwind.example", thread=0),
    msg("A friend of the team says hello.", 180, "pat@gmail.com", thread=0),
]


def thread_rows(con):
    return con.execute("SELECT o.id, o.name, o.props, s.text, s.payload, s.source_id FROM object o"
                       " JOIN source_record s ON s.id=json_extract(o.prop_source, '$.file')"
                       " WHERE o.type='interaction' AND s.kind='slack_thread' ORDER BY s.source_id").fetchall()


@pytest.fixture
def slack(crm):
    approve(crm, ["ext-northwind", "ext-blueharbor", "deals"])
    return crm


def test_slack_records_need_an_approved_channel_list(crm):
    with pytest.raises(ValueError, match="Name the Slack channels to import first."):
        ingest.import_records(crm, "slack_message", THREAD, "slack")


def test_a_thread_becomes_one_interaction_with_speaker_labels_and_no_names_in_its_title(slack):
    out = ingest.import_records(slack, "slack_message", THREAD, "whatever-claude-says")
    assert (out["source"], out["threads"], out["messages"], out["buyer_messages"]) == ("slack", 1, 4, 2)
    [row] = thread_rows(slack)
    assert row["source_id"] == f"C01/{DAY}.000100" and row["name"] == "#ext-northwind, 2026-01-05"
    assert row["text"] == (
        "[Dana Reyes, northwind.example] We need this live before our Q3 peak, honestly.\n"
        "[person 1] Understood. I'll send the rollout plan today.\n"
        "[someone at northwind.example] Our ops lead wants to see the driver app first.\n"
        "[person 2] A friend of the team says hello.")
    sides = [m["side"] for m in json.loads(row["payload"])["messages"]]
    assert sides == ["buyer", "unknown", "buyer", "unknown"]
    assert json.loads(row["props"])["kind"] == "slack_thread"


def test_emails_and_any_other_field_claude_passes_are_not_stored(slack):
    extra = [msg("Can we get a pilot in March?", 0, "lee@northwind.example", user_name="Lee Park", avatar="https://x.example/a.png",
                 user_id="U0LEE", title="Head of Ops")]
    ingest.import_records(slack, "slack_message", extra, "slack")
    stored = " ".join(str(v) for r in slack.execute("SELECT payload, text FROM source_record WHERE kind='slack_thread'") for v in r)
    for gone in ("lee@northwind.example", "Lee Park", "x.example", "U0LEE", "Head of Ops"):
        assert gone not in stored


def test_a_contact_known_only_by_email_is_labelled_by_domain_and_the_email_is_not_stored(slack):
    ingest.import_rows(slack, "deal", [{"_id": "d2", "name": "Harbor pilot", "contact_email": "ops@blueharbor.example"}], "hubspot")
    ingest.import_records(slack, "slack_message", [msg("Is the pilot still on for March?", 0, "ops@blueharbor.example")], "slack")
    [row] = thread_rows(slack)
    assert row["text"] == "[someone at blueharbor.example] Is the pilot still on for March?"
    assert "ops@blueharbor.example" not in row["payload"]


def test_lone_messages_on_one_day_make_one_interaction(slack):
    ingest.import_records(slack, "slack_message", [msg("First lone message today.", 0), msg("Second one.", 3600),
                                                   msg("Next day.", 86400)], "slack")
    assert [r["source_id"] for r in thread_rows(slack)] == ["C01/day/2026-01-05", "C01/day/2026-01-06"]


@pytest.mark.parametrize("record, where", [
    (msg("hi", 0, channel="dana-sam", channel_id="D024BE91L"), "direct messages"),
    (msg("hi", 0, channel="ext-northwind", channel_type="im"), "direct messages"),
    (msg("hi", 0, channel="mpdm-dana--sam-1", channel_id="G1"), "direct messages"),
    (msg("hi", 0, channel="random", channel_id="C09"), "random")])
def test_direct_messages_and_unapproved_channels_are_refused_and_counted(slack, record, where):
    out = ingest.import_records(slack, "slack_message", [record, THREAD[0]], "slack")
    assert out["refused_channel"] == {where: 1} and out["threads"] == 1
    assert [r["text"] for r in thread_rows(slack)] == ["[Dana Reyes, northwind.example] We need this live before our Q3 peak, honestly."]


def test_the_same_records_twice_change_nothing_and_an_edit_makes_the_thread_unread(slack):
    from hunter import facts

    ingest.import_records(slack, "slack_message", THREAD, "slack")
    assert ingest.import_records(slack, "slack_message", THREAD, "slack")["new_or_changed"] == 0
    thread = thread_rows(slack)[0]["id"]
    facts.record(slack, thread, [])
    assert thread not in [r["id"] for r in facts.unread(slack)]
    edited = [{**THREAD[2], "text": "Our ops lead wants to see the driver app and the pricing first."}]
    assert ingest.import_records(slack, "slack_message", edited, "slack")["new_or_changed"] == 1
    assert "the driver app and the pricing first" in thread_rows(slack)[0]["text"]
    assert thread in [r["id"] for r in facts.unread(slack)]


def test_messages_before_since_are_not_stored(crm):
    approve(crm, [{"name": "ext-northwind", "since": "2026-01-06"}])
    out = ingest.import_records(crm, "slack_message", [msg("Old news.", 0), msg("New news.", 86400)], "slack")
    assert out["before_since"] == 1 and [r["source_id"] for r in thread_rows(crm)] == ["C01/day/2026-01-06"]


def test_a_long_thread_is_cut_at_300_messages_and_one_long_message_at_30000_characters(slack):
    many = [msg(f"Message number {i}.", i, thread=0) for i in range(400)]
    ingest.import_records(slack, "slack_message", many[:200], "slack")
    out = ingest.import_records(slack, "slack_message", many[200:], "slack")
    assert out["threads_cut"] == 1
    row = thread_rows(slack)[0]
    assert len(json.loads(row["payload"])["messages"]) == 300 and json.loads(row["props"])["cut_at"] == 300
    ingest.import_records(slack, "slack_message", [msg("x" * 31000, 0, channel="deals", channel_id="C03")], "slack")
    long = [r for r in thread_rows(slack) if r["source_id"].startswith("C03")][0]
    assert long["text"].endswith("x [cut]") and len(long["text"]) == len("[person 1] ") + 30000 + len(" [cut]")
```

- [ ] **Step 2: Run them to make sure they fail**

Run: `uv run pytest -q tests/test_slack.py`
Expected: FAIL: the new tests with `kind must be one of: deal, account, contact, product_doc.`

- [ ] **Step 3: Write the implementation**

In `src/hunter/ingest.py`, replace:

```python
# --- folders and records from an agent ---------------------------------------------
```

with:

```python
# --- Slack: threads -------------------------------------------------------------------

MAX_THREAD_MESSAGES = 300
MAX_THREAD_CHARS = 30_000
SLACK_TS = re.compile(r"^\d{9,11}(\.\d+)?$")
PERSON = re.compile(r"^person (\d+)$")
SLACK_FIELDS = ("channel", "channel_id", "ts", "thread_ts", "text", "author_email", "channel_type")


def slack_day(ts: str) -> str:
    """The UTC day of a Slack timestamp."""
    return datetime.fromtimestamp(float(ts), timezone.utc).strftime("%Y-%m-%d")


def slack_counts() -> dict:
    return {"messages": 0, "threads": 0, "new_or_changed": 0, "threads_cut": 0, "buyer_messages": 0,
            "skipped_no_ts": 0, "skipped_other": 0, "before_since": 0, "refused_channel": {}}


def _speaker(con, email: str | None, team: set[str], numbers: dict, key: str, offset: int) -> tuple[str, str]:
    """(label, side) for one author, decided from the email address, which is then forgotten.

    A contact Hunter holds is named with their account's domain; someone at a known account's domain is
    "someone at <domain>"; anyone else, and anyone at the owner's own domains, is "person N" within the thread.
    """
    email = (email or "").strip().lower()
    domain = email.rpartition("@")[2] if "@" in email else ""
    if domain and domain not in team:
        contact = con.execute("SELECT id, name FROM object WHERE type='contact' AND key=?", (email,)).fetchone()
        if contact:
            account = con.execute(
                "SELECT o.props FROM link l JOIN object o ON o.id=l.to_id WHERE l.type='contact_account' AND l.from_id=?",
                (contact["id"],)).fetchone()
            where = (json.loads(account["props"]).get("domain") if account else None) or domain
            named = contact["name"] and "@" not in contact["name"]
            return (f"{contact['name']}, {where}" if named else f"someone at {where}"), "buyer"
        if norm_domain(domain) and find_alias(con, "account", f"d:{norm_domain(domain)}"):
            return f"someone at {domain}", "buyer"
    number = numbers.setdefault(key, offset + len(numbers) + 1)
    return f"person {number}", "unknown"


def _put_thread(con, channel: dict, team: set[str], thread_id: str, batch: list[dict]) -> dict:
    """Merge a batch of messages into one stored thread: by ts, a newer text replaces an older one (an edit)."""
    row = con.execute("SELECT payload FROM source_record WHERE source='slack' AND kind='slack_thread' AND source_id=?",
                      (thread_id,)).fetchone()
    incoming = {m["ts"]: m for m in sorted(batch, key=lambda m: float(m["ts"]))}
    kept = {m["ts"]: m for m in (json.loads(row["payload"])["messages"] if row else []) if m["ts"] not in incoming}
    offset = max((int(PERSON.match(m["speaker"]).group(1)) for m in kept.values() if PERSON.match(m["speaker"])), default=0)
    numbers: dict = {}
    for ts, m in incoming.items():
        speaker, side = _speaker(con, m.get("author_email"), team, numbers, m.get("author_key") or f"ts:{ts}", offset)
        kept[ts] = {"ts": ts, "speaker": speaker, "side": side, "text": m["text"]}
    messages, total, cut = [], 0, False
    for ts in sorted(kept, key=float):
        text = kept[ts]["text"]
        text = text if len(text) <= MAX_THREAD_CHARS else f"{text[:MAX_THREAD_CHARS]} [cut]"
        if len(messages) == MAX_THREAD_MESSAGES or (messages and total + len(text) > MAX_THREAD_CHARS):
            cut = True
            break
        messages.append({**kept[ts], "text": text})
        total += len(text)
    date = slack_day(messages[0]["ts"])
    payload = {"channel": channel["name"], "channel_id": thread_id.split("/")[0], "messages": messages}
    props = {"date": date, "channel": channel["name"], "cut_at": len(messages) if cut else None}
    text = "\n".join(f"[{m['speaker']}] {m['text']}" for m in messages)
    interaction, src_id, changed = put_interaction(con, "slack_thread", "slack", thread_id, f"#{channel['name']}, {date}",
                                                   text, payload, props)
    return {"interaction": interaction, "src_id": src_id, "changed": changed, "cut": cut, "messages": messages}


def store_slack(con, approved: dict, messages: list[dict], counts: dict) -> None:
    """Group checked messages into threads (a thread with its replies; else one channel's day) and store them."""
    channels = {c["name"]: c for c in approved["channels"]}
    threads: dict[str, list] = {}
    for m in messages:
        since = channels[m["channel"]].get("since")
        if since and slack_day(m["ts"]) < since:
            counts["before_since"] += 1
            continue
        thread = m.get("thread_ts") if SLACK_TS.match(m.get("thread_ts") or "") else None
        threads.setdefault(f"{m['channel_id']}/{thread}" if thread else f"{m['channel_id']}/day/{slack_day(m['ts'])}", []).append(m)
    for thread_id, batch in threads.items():
        stored = _put_thread(con, channels[batch[0]["channel"]], set(approved["team_domains"]), thread_id, batch)
        counts["messages"] += len(batch)
        counts["threads"] += 1
        counts["new_or_changed"] += stored["changed"]
        counts["threads_cut"] += stored["cut"]
        counts["buyer_messages"] += sum(m["side"] == "buyer" for m in stored["messages"])


def _log_slack(con, counts: dict) -> None:
    """The import event holds counts only: never a message's text or a person's name."""
    log(con, "import", "hunter", source="slack", kind="slack_thread", **{k: v for k, v in counts.items() if isinstance(v, int)})


def import_slack_records(con, records: list[dict]) -> dict:
    """Slack messages Claude pulled with the owner's own Slack connector, from approved channels only.

    Every field but those in SLACK_FIELDS is dropped before anything is stored. A direct message, a group
    direct message, or a channel not on the approved list is refused and counted.
    """
    approved = approved_slack(con)
    if not approved or not approved["channels"]:
        raise ValueError(NAME_CHANNELS_FIRST)
    names = {c["name"] for c in approved["channels"]}
    counts, messages = slack_counts(), []
    for record in records:
        r = {k: str(record[k]).strip() for k in SLACK_FIELDS if record.get(k) not in (None, "")}
        channel = r.get("channel", "").lstrip("#")
        direct = r.get("channel_type") in ("im", "mpim") or r.get("channel_id", "").startswith("D") or channel.startswith("mpdm-")
        if direct or channel not in names:
            where = "direct messages" if direct else channel or "no channel"
            counts["refused_channel"][where] = counts["refused_channel"].get(where, 0) + 1
        elif not SLACK_TS.match(r.get("ts", "")) or not r.get("channel_id"):
            counts["skipped_no_ts"] += 1
        elif not r.get("text"):
            counts["skipped_other"] += 1
        else:
            messages.append({"channel": channel, "channel_id": r["channel_id"], "ts": r["ts"], "thread_ts": r.get("thread_ts"),
                             "text": r["text"], "author_email": r.get("author_email"), "author_key": r.get("author_email")})
    with all_or_nothing(con):
        store_slack(con, approved, messages, counts)
        _log_slack(con, counts)
    return counts


# --- folders and records from an agent ---------------------------------------------
```

In `src/hunter/ingest.py`, replace:

```python
RECORD_KINDS = ("deal", "account", "contact", "product_doc")
```

with:

```python
RECORD_KINDS = ("deal", "account", "contact", "slack_message", "product_doc")
STORED_AS = {"slack_message": "slack_thread"}  # the source record kind a record kind is kept under
```

In `src/hunter/ingest.py` (`import_records`), replace:

```python
    if kind == "product_doc":
        counts, rows = import_product_doc_records(con, flat, source), []
    else:
        rows = [map_row(kind, record) for record in flat]
        counts = import_rows(con, kind, rows, source)
    total = con.execute("SELECT COUNT(*) FROM source_record WHERE source=? AND kind=?", (source, kind)).fetchone()[0]
```

with:

```python
    rows = []
    if kind == "slack_message":
        source, counts = "slack", import_slack_records(con, flat)  # export and connector fill the same threads
    elif kind == "product_doc":
        counts = import_product_doc_records(con, flat, source)
    else:
        rows = [map_row(kind, record) for record in flat]
        counts = import_rows(con, kind, rows, source)
    total = con.execute("SELECT COUNT(*) FROM source_record WHERE source=? AND kind=?",
                        (source, STORED_AS.get(kind, kind))).fetchone()[0]
```

- [ ] **Step 4: Run the tests and make sure they pass**

Run: `uv run pytest -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/hunter/ingest.py tests/test_slack.py
git commit -s -m "feat: Slack messages from the owner's connector become threads with speaker labels, never DMs

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 7: Linking a Slack thread to what Hunter already holds

**Files:**
- Modify: `src/hunter/ingest.py` (`slack_counts`; two helpers and `_link_thread` before `store_slack`; `store_slack`)
- Modify: `tests/test_slack.py`

**Spec:** §6 (Linking: the four steps, ambiguity, deal implies account, `interaction_contact`, retried on every import, never creates), §3 decisions (account name matched in channel names, not free text), §15 (the linking tests).

**Interfaces:**
- Consumes: `named_account` (Task 5), `find_deal`, `norm_name`, `add_link`, `_put_thread`'s result (Task 6).
- Produces: `_whole_word(needle, haystack, inner="a-z0-9") -> bool`; `_one(found: set) -> (int | None, bool)`; `_link_thread(con, channel: dict, team: set[str], thread: dict, batch: list[dict]) -> str` (`linked`, `unlinked` or `ambiguous`). `slack_counts()` gains `linked`, `unlinked`, `ambiguous`. A linked thread's facts move to its deal, else its account.

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_slack.py`:

```python


def links(con, thread_id):
    rows = con.execute("SELECT l.type, o.name FROM link l JOIN object o ON o.id=l.to_id JOIN object i ON i.id=l.from_id"
                       " JOIN source_record s ON s.id=json_extract(i.prop_source, '$.file')"
                       " WHERE s.kind='slack_thread' AND s.source_id=? ORDER BY l.type, o.name", (thread_id,))
    return [tuple(r) for r in rows]


ALONE = "C02/day/2026-01-05"


def test_the_channel_s_named_account_links_its_threads(crm):
    approve(crm, [{"name": "ops-shared", "account": "Northwind"}])
    out = ingest.import_records(crm, "slack_message", [msg("Anyone around?", 0, channel="ops-shared", channel_id="C02")], "slack")
    assert out["linked"] == 1 and links(crm, ALONE) == [("interaction_account", "Northwind")]


def test_the_channel_s_named_deal_links_the_deal_and_its_account(crm):
    approve(crm, [{"name": "ops-shared", "deal": "Northwind rollout"}])
    ingest.import_records(crm, "slack_message", [msg("Anyone around?", 0, channel="ops-shared", channel_id="C02")], "slack")
    assert links(crm, ALONE) == [("interaction_account", "Northwind"), ("interaction_deal", "Northwind rollout")]


def test_buyer_side_authors_of_one_account_link_the_thread(slack):
    out = ingest.import_records(slack, "slack_message", [msg("Pricing question for you.", 0, "kim@blueharbor.example", channel="deals",
                                                             channel_id="C02")], "slack")
    assert out["linked"] == 1 and links(slack, ALONE) == [("interaction_account", "Blue Harbor")]


def test_the_channel_name_links_by_whole_words_only(crm):
    approve(crm, ["ext-northwind", "northwinds"])
    ingest.import_records(crm, "slack_message", [msg("Status update.", 0), msg("Status update.", 0, channel="northwinds",
                                                                                 channel_id="C02")], "slack")
    assert links(crm, "C01/day/2026-01-05") == [("interaction_account", "Northwind")]
    assert links(crm, ALONE) == []


def test_a_full_domain_in_the_text_links_but_a_company_name_does_not(slack):
    ingest.import_records(slack, "slack_message", [
        msg("Sent the quote to ops@blueharbor.example this morning.", 0, channel="deals", channel_id="C02"),
        msg("Blue Harbor asked about pricing.", 0, channel="deals", channel_id="C03")], "slack")
    assert links(slack, ALONE) == [("interaction_account", "Blue Harbor")]
    assert links(slack, "C03/day/2026-01-05") == []


def test_a_channel_named_after_the_owner_s_own_company_never_links_to_it(slack):
    approve(slack, ["lanternfly-ops"])
    out = ingest.import_records(slack, "slack_message", [msg("Standup notes.", 0, "sam@lanternfly.example", channel="lanternfly-ops",
                                                             channel_id="C02")], "slack")
    assert out["unlinked"] == 1 and links(slack, ALONE) == []


def test_two_matches_leave_the_thread_unlinked_and_counted_as_ambiguous(slack):
    out = ingest.import_records(slack, "slack_message", [
        msg("Joint call next week?", 0, "lee@northwind.example", channel="deals", channel_id="C02", thread=0),
        msg("Works for us.", 60, "kim@blueharbor.example", channel="deals", channel_id="C02", thread=0)], "slack")
    assert (out["linked"], out["ambiguous"], out["unlinked"]) == (0, 1, 0)
    assert links(slack, f"C02/{DAY}.000100") == []


def test_slack_never_creates_an_account_contact_or_deal_and_links_known_contacts(slack):
    before = slack.execute("SELECT type, COUNT(*) FROM object WHERE type != 'interaction' GROUP BY type").fetchall()
    ingest.import_records(slack, "slack_message", THREAD + [msg("From a stranger.", 300, "x@unknown-co.example", thread=0)], "slack")
    after = slack.execute("SELECT type, COUNT(*) FROM object WHERE type != 'interaction' GROUP BY type").fetchall()
    assert [tuple(r) for r in before] == [tuple(r) for r in after]
    assert ("interaction_contact", "Dana Reyes") in links(slack, f"C01/{DAY}.000100")


def test_a_thread_imported_before_its_account_links_when_imported_again(con):
    approve(con, ["ext-harbor"], team_domains=())
    record = msg("See you at the depot.", 0, "kim@harbor.example", channel="ext-harbor", channel_id="C02")
    assert ingest.import_records(con, "slack_message", [record], "slack")["unlinked"] == 1
    ingest.import_rows(con, "account", [{"_id": "h", "name": "Harbor", "domain": "harbor.example"}], "hubspot")
    assert ingest.import_records(con, "slack_message", [record], "slack")["linked"] == 1
```

- [ ] **Step 2: Run them to make sure they fail**

Run: `uv run pytest -q tests/test_slack.py`
Expected: FAIL with `KeyError: 'linked'` (and `'unlinked'`, `'ambiguous'`), and empty `links(...)`.

- [ ] **Step 3: Write the implementation**

In `src/hunter/ingest.py`, replace:

```python
def slack_counts() -> dict:
    return {"messages": 0, "threads": 0, "new_or_changed": 0, "threads_cut": 0, "buyer_messages": 0,
            "skipped_no_ts": 0, "skipped_other": 0, "before_since": 0, "refused_channel": {}}
```

with:

```python
def slack_counts() -> dict:
    return {"messages": 0, "threads": 0, "new_or_changed": 0, "linked": 0, "unlinked": 0, "ambiguous": 0, "threads_cut": 0,
            "buyer_messages": 0, "skipped_no_ts": 0, "skipped_other": 0, "before_since": 0, "refused_channel": {}}
```

In `src/hunter/ingest.py`, replace:

```python
def store_slack(con, approved: dict, messages: list[dict], counts: dict) -> None:
```

with:

```python
def _whole_word(needle: str, haystack: str, inner: str = "a-z0-9") -> bool:
    return bool(needle) and re.search(rf"(?<![{inner}]){re.escape(needle)}(?![{inner}])", haystack) is not None


def _one(found: set) -> tuple[int | None, bool]:
    """(the match, whether the step found more than one). A step with no match lets the next one try."""
    return (next(iter(found)), False) if len(found) == 1 else (None, len(found) > 1)


def _link_thread(con, channel: dict, team: set[str], thread: dict, batch: list[dict]) -> str:
    """Link a thread to an account or deal Hunter already holds, by the four rules in order.

    1. the channel's own account and deal, as the owner approved them; 2. the buyer-side authors' domains, if
    they all belong to one account; 3. an account's domain without its last part, or its normalised name, as
    whole words in the channel name; 4. an account's domain written in full in the text. The first step that
    finds exactly one wins; one that finds more stops the search. Never creates an account, contact or deal.
    Returns linked, unlinked or ambiguous.
    """
    interaction, src_id, messages = thread["interaction"], thread["src_id"], thread["messages"]
    for email in {(m.get("author_email") or "").strip().lower() for m in batch} - {""}:
        contact = con.execute("SELECT id FROM object WHERE type='contact' AND key=?", (email,)).fetchone()
        if contact and email.rpartition("@")[2] not in team:
            add_link(con, "interaction_contact", interaction, contact["id"], src_id)
    accounts = []
    for r in con.execute("SELECT id, name, props FROM object WHERE type='account' ORDER BY id"):
        domain = json.loads(r["props"]).get("domain") or ""
        if domain not in team:
            accounts.append((r["id"], r["name"], domain))
    deal = find_deal(con, "slack", channel["deal"])[0] if channel.get("deal") else None
    account = named_account(con, channel["account"]) if channel.get("account") else None
    if deal and not account:
        row = con.execute("SELECT to_id FROM link WHERE type='deal_account' AND from_id=?", (deal,)).fetchone()
        account = row["to_id"] if row else None
    ambiguous = False
    if not (deal or account):
        domains = {m["speaker"].split()[-1] for m in messages if m["side"] == "buyer"}
        account, ambiguous = _one({a for a, _, d in accounts if d and d in domains})
    if not (deal or account or ambiguous):
        words = re.sub(r"[-_.]+", "_", channel["name"])
        account, ambiguous = _one({a for a, name, d in accounts
                                   if _whole_word(re.sub(r"[-_.]+", "_", d.rpartition(".")[0]), words) or _whole_word(norm_name(name), words)})
    if not (deal or account or ambiguous):
        text = "\n".join(m["text"] for m in messages).lower()
        account, ambiguous = _one({a for a, _, d in accounts if d and _whole_word(d, text, "a-z0-9.-")})
    if not (deal or account):
        return "ambiguous" if ambiguous else "unlinked"
    for link_type, target in (("interaction_deal", deal), ("interaction_account", account)):
        if target:
            con.execute("DELETE FROM link WHERE type=? AND from_id=? AND to_id!=?", (link_type, interaction, target))
            add_link(con, link_type, interaction, target, src_id)
    con.execute("UPDATE OR IGNORE fact SET object_id=? WHERE source_record_id=?", (deal or account, src_id))
    return "linked"


def store_slack(con, approved: dict, messages: list[dict], counts: dict) -> None:
```

In `src/hunter/ingest.py` (`store_slack`), replace:

```python
    for thread_id, batch in threads.items():
        stored = _put_thread(con, channels[batch[0]["channel"]], set(approved["team_domains"]), thread_id, batch)
        counts["messages"] += len(batch)
```

with:

```python
    team = set(approved["team_domains"])
    for thread_id, batch in threads.items():
        channel = channels[batch[0]["channel"]]
        stored = _put_thread(con, channel, team, thread_id, batch)
        counts[_link_thread(con, channel, team, stored, batch)] += 1
        counts["messages"] += len(batch)
```

- [ ] **Step 4: Run the tests and make sure they pass**

Run: `uv run pytest -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/hunter/ingest.py tests/test_slack.py
git commit -s -m "feat: Link Slack threads by the channel list, authors, channel name and domains, exactly

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 8: The Slack workspace export, from its zip or folder

**Files:**
- Modify: `src/hunter/ingest.py` (import `zipfile`; an export section before `# --- folders and records from an agent`; `import_path`)
- Create: `tests/fixtures/slack_export/` (fourteen files below)
- Modify: `tests/test_slack.py`

**Spec:** §6 (Route (a): steps 1 to 6; skipped messages), §12 (export then connector fill the same threads), §13 (never stored: DMs, other channels, profiles, user ids, emails, files, bots), §14 (the export rows), §15 (fixtures; "DMs never imported", "Only named channels", "No profiles, no emails").

**Interfaces:**
- Consumes: `approved_slack`, `NAME_CHANNELS_FIRST` (Task 5); `slack_counts`, `store_slack`, `_log_slack`, `SLACK_TS` (Tasks 6–7); `all_or_nothing` (Task 3).
- Produces: `MAX_EXPORT_MEMBER = 20 * 1024 * 1024`; `SKIP_SUBTYPES`; `DM_FOLDER`; `NOT_SLACK_ZIP`; class `SlackExport(path)` (a context manager with `has(name)`, `size(name)`, `read(name) -> bytes`, `day_files(folder) -> list[str]`; a zip is read in place); `is_slack_export(path: Path) -> bool`; `import_slack_export(con, path) -> dict` (the Slack counts plus `channels`, `channels_not_named`, `direct_message_folders_skipped`, `channels_not_found`, `not_imported`). `import_path` with no `kind` sends a `.zip`, or a folder with `channels.json` at its top, there and returns it under `slack`, with its `not_imported` moved to the top level.

- [ ] **Step 1: Write the fixtures**

Every person and company here is invented. Each DM, group DM, other-channel, bot, file and profile field carries a unique sentinel the tests look for in the database's bytes.

Create `tests/fixtures/slack_export/channels.json`:

```json
[
 {"id": "C01", "name": "ext-northwind"},
 {"id": "C02", "name": "ext-blueharbor"},
 {"id": "C03", "name": "deals"},
 {"id": "C04", "name": "random"}
]
```

Create `tests/fixtures/slack_export/groups.json`:

```json
[
 {"id": "G01", "name": "ext-cedar"}
]
```

Create `tests/fixtures/slack_export/users.json`:

```json
[
 {"id": "U01", "name": "dana", "real_name": "Dana Reyes", "tz": "PROFILE-SENTINEL-tz", "profile": {"email": "dana@northwind.example", "title": "PROFILE-SENTINEL-title", "phone": "PROFILE-SENTINEL-phone"}},
 {"id": "U02", "name": "sam", "real_name": "Sam Ortiz", "profile": {"email": "sam@lanternfly.example", "title": "Account executive"}},
 {"id": "U03", "name": "kim", "real_name": "Kim Halvorsen", "profile": {"email": "kim@blueharbor.example"}},
 {"id": "U04", "name": "lee", "real_name": "Lee Park", "profile": {"email": "lee@northwind.example", "phone": "PROFILE-SENTINEL-phone2"}}
]
```

Create `tests/fixtures/slack_export/dms.json`:

```json
[
 {"id": "D024BE91L", "members": ["U01", "U02"]}
]
```

Create `tests/fixtures/slack_export/mpims.json`:

```json
[
 {"id": "G9", "name": "mpdm-dana--sam--kim-1", "members": ["U01", "U02", "U03"]}
]
```

Create `tests/fixtures/slack_export/ext-northwind/2026-01-05.json`:

```json
[
 {"type": "message", "subtype": "channel_join", "user": "U04", "text": "<@U04> has joined the channel", "ts": "1767599940.000100"},
 {"type": "message", "user": "U01", "text": "We need this live before our Q3 peak, honestly.", "ts": "1767600000.000100", "thread_ts": "1767600000.000100", "reply_count": 3},
 {"type": "message", "user": "U02", "text": "Understood. I'll send the rollout plan today.", "ts": "1767600060.000100", "thread_ts": "1767600000.000100"},
 {"type": "message", "user": "U04", "text": "Our ops lead wants to see the driver app first.", "ts": "1767600120.000100", "thread_ts": "1767600000.000100"},
 {"type": "message", "subtype": "bot_message", "bot_id": "B01", "text": "BOT-SENTINEL-1d2e reminder", "ts": "1767600180.000100"},
 {"type": "message", "user": "U02", "text": "", "ts": "1767600240.000100", "files": [{"name": "FILE-SENTINEL-8b8b.pdf"}]},
 {"type": "message", "user": "U04", "text": "Lunch is on us when you visit the depot.", "ts": "1767600300.000100"}
]
```

Create `tests/fixtures/slack_export/ext-northwind/2026-01-06.json`:

```json
[
 {"type": "message", "user": "U01", "text": "Budget is approved for the pilot.", "ts": "1767686400.000100", "thread_ts": "1767600000.000100"}
]
```

Create `tests/fixtures/slack_export/ext-blueharbor/2026-01-05.json`:

```json
[
 {"type": "message", "user": "U03", "text": "Can the planner send each driver a text when the route changes?", "ts": "1767600010.000100"},
 {"type": "message", "user": "U03", "text": "A message with no timestamp at all."}
]
```

Create `tests/fixtures/slack_export/deals/2026-01-05.json`:

```json
[
 {"type": "message", "user": "U02", "text": "DEALS-SENTINEL-4c4c Northwind wants a pilot.", "ts": "1767600020.000100"}
]
```

Create `tests/fixtures/slack_export/deals/2026-01-07.json`:

```text
{this is not json
```

Create `tests/fixtures/slack_export/ext-cedar/2026-01-05.json`:

```json
[
 {"type": "message", "user": "U02", "text": "Cedar asked for the security review.", "ts": "1767600030.000100"}
]
```

Create `tests/fixtures/slack_export/random/2026-01-05.json`:

```json
[
 {"type": "message", "user": "U02", "text": "RANDOM-SENTINEL-5b1e lunch?", "ts": "1767600040.000100"}
]
```

Create `tests/fixtures/slack_export/D024BE91L/2026-01-05.json`:

```json
[
 {"type": "message", "user": "U01", "text": "DM-SENTINEL-9a7c between us", "ts": "1767600050.000100"}
]
```

Create `tests/fixtures/slack_export/mpdm-dana--sam--kim-1/2026-01-05.json`:

```json
[
 {"type": "message", "user": "U03", "text": "MPDM-SENTINEL-3e4d group chat", "ts": "1767600055.000100"}
]
```

- [ ] **Step 2: Write the failing tests**

In `tests/test_slack.py`, replace:

```python
import json

import pytest

from hunter import actions, ingest
```

with:

```python
import json
import shutil
import zipfile
from pathlib import Path

import pytest

from hunter import actions, ingest, store
```

Append to `tests/test_slack.py`:

```python


# --- the workspace export ---------------------------------------------------------------

EXPORT = Path(__file__).parent / "fixtures" / "slack_export"
SENTINELS = [b"DM-SENTINEL-9a7c", b"MPDM-SENTINEL-3e4d", b"RANDOM-SENTINEL-5b1e", b"PROFILE-SENTINEL", b"BOT-SENTINEL-1d2e",
             b"FILE-SENTINEL-8b8b", b"lee@northwind.example", b"kim@blueharbor.example", b"sam@lanternfly.example",
             b"Kim Halvorsen", b"Sam Ortiz", b"Lee Park", b"U01", b"U03"]


def zipped(tmp_path, folder=EXPORT):
    """The export as the zip Slack gives, built at run time so no binary is committed."""
    target = tmp_path / "export.zip"
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(folder.rglob("*")):
            if f.is_file():
                z.write(f, f.relative_to(folder).as_posix())
    return target


def approve_directly(con, names, team=("lanternfly.example",)):
    """An approved list written straight to the log, as if every name had passed the preview's checks."""
    store.log(con, "action", "chat", action="set_slack_channels", target="slack", inputs={},
              result={"approved": {"channels": [{"name": n} for n in names], "team_domains": list(team)}, "dropped": []})
    con.commit()


def db_bytes() -> bytes:
    path = store.db_path()
    return b"".join(p.read_bytes() for p in (path, path.with_name("hunter.db-wal")) if p.exists())


NAMED = ["ext-northwind", "ext-blueharbor", "deals", "ext-cedar"]


def test_the_export_imports_only_the_approved_channels(crm):
    approve(crm, NAMED)
    out = ingest.import_path(crm, EXPORT)
    slack = out["slack"]
    assert (slack["channels"], slack["channels_not_named"], slack["threads"]) == (4, 1, 5)
    assert (slack["skipped_other"], slack["skipped_no_ts"], slack["linked"]) == (3, 1, 3)
    assert out["not_imported"] == [{"file": "deals/2026-01-07.json", "reason": "Not a list of Slack messages in JSON."}]
    thread = [r for r in thread_rows(crm) if r["source_id"] == f"C01/{DAY}.000100"][0]
    assert thread["text"] == (
        "[Dana Reyes, northwind.example] We need this live before our Q3 peak, honestly.\n"
        "[person 1] Understood. I'll send the rollout plan today.\n"
        "[someone at northwind.example] Our ops lead wants to see the driver app first.\n"
        "[Dana Reyes, northwind.example] Budget is approved for the pilot.")
    assert ingest.import_path(crm, EXPORT)["slack"]["new_or_changed"] == 0


def test_the_zip_is_read_in_place_and_the_connector_fills_the_same_threads(crm, tmp_path):
    approve(crm, NAMED)
    assert ingest.import_path(crm, zipped(tmp_path))["slack"]["threads"] == 5
    assert not (tmp_path / "channels.json").exists()
    reply = msg("Can we start on the first of March?", 90000, "dana@northwind.example", thread=0)
    ingest.import_records(crm, "slack_message", [reply, THREAD[0]], "slack")
    thread = [r for r in thread_rows(crm) if r["source_id"] == f"C01/{DAY}.000100"]
    assert len(thread) == 1 and len(json.loads(thread[0]["payload"])["messages"]) == 5


def test_direct_messages_other_channels_profiles_and_emails_never_reach_the_database(crm, tmp_path):
    folder = tmp_path / "export"
    shutil.copytree(EXPORT, folder)
    channels = json.loads((folder / "channels.json").read_text())
    channels += [{"id": "D024BE91L", "name": "D024BE91L"}, {"id": "G9", "name": "mpdm-dana--sam--kim-1"}]
    (folder / "channels.json").write_text(json.dumps(channels))
    approve_directly(crm, NAMED + ["D024BE91L", "mpdm-dana--sam--kim-1"])
    out = ingest.import_path(crm, zipped(tmp_path, folder))
    assert out["slack"]["direct_message_folders_skipped"] == 2
    ingest.import_records(crm, "slack_message", [
        msg("DM-SENTINEL-9a7c by record", 0, channel="ext-northwind", channel_type="im"),
        msg("MPDM-SENTINEL-3e4d by record", 0, channel="mpdm-dana--sam--kim-1", channel_id="G9", channel_type="mpim"),
        msg("DM-SENTINEL-9a7c by id", 0, channel="ext-northwind", channel_id="D024BE91L")], "slack")
    data = db_bytes()
    assert b"Budget is approved for the pilot." in data
    assert [s for s in SENTINELS if s in data] == []


def test_an_approved_channel_missing_from_the_export_is_listed(crm):
    approve(crm, ["ext-northwind", "ext-someone-else"])
    assert ingest.import_path(crm, EXPORT)["slack"]["channels_not_found"] == ["ext-someone-else"]


def test_an_export_needs_an_approved_list_and_a_zip_needs_channels_json(crm, tmp_path):
    with pytest.raises(ValueError, match="Name the Slack channels to import first."):
        ingest.import_path(crm, EXPORT)
    other = tmp_path / "other.zip"
    with zipfile.ZipFile(other, "w") as z:
        z.writestr("notes.txt", "hello")
    with pytest.raises(ValueError, match="This zip is not a Slack export: it has no channels.json."):
        ingest.import_path(crm, other)


@pytest.mark.parametrize("name", ["channels.json", "users.json"])
def test_an_unreadable_channels_or_users_file_stops_the_import_and_stores_nothing(crm, tmp_path, name):
    approve(crm, NAMED)
    folder = tmp_path / "export"
    shutil.copytree(EXPORT, folder)
    (folder / name).write_text("{not json")
    before = crm.execute("SELECT COUNT(*) FROM source_record").fetchone()[0]
    with pytest.raises(ValueError, match=f"The export's {name} could not be read. Export it from Slack again."):
        ingest.import_path(crm, folder)
    assert crm.execute("SELECT COUNT(*) FROM source_record").fetchone()[0] == before


def test_a_zip_member_over_20_mb_is_skipped_and_listed(crm, tmp_path):
    approve(crm, NAMED)
    target = zipped(tmp_path)
    with zipfile.ZipFile(target, "a", zipfile.ZIP_DEFLATED) as z:
        z.writestr("deals/2026-01-08.json", "[" + " " * (20 * 1024 * 1024) + "]")
    out = ingest.import_path(crm, target)
    assert {"file": "deals/2026-01-08.json", "reason": "Over 20 MB uncompressed, so it was not read."} in out["not_imported"]
    assert out["slack"]["threads"] == 5
```

- [ ] **Step 3: Run them to make sure they fail**

Run: `uv run pytest -q tests/test_slack.py`
Expected: FAIL: the folder is imported as conversations and CSVs (`KeyError: 'slack'`), and the zip with `Give a .csv export, or a folder holding exports and conversation files.`

- [ ] **Step 4: Write the implementation**

In `src/hunter/ingest.py`, replace:

```python
import re
import sqlite3
from contextlib import contextmanager
```

with:

```python
import re
import sqlite3
import zipfile
from contextlib import contextmanager
```

In `src/hunter/ingest.py`, replace:

```python
# --- folders and records from an agent ---------------------------------------------
```

with:

```python
# --- Slack: the workspace export ---------------------------------------------------------

MAX_EXPORT_MEMBER = 20 * 1024 * 1024
SKIP_SUBTYPES = {"channel_join", "channel_leave", "channel_topic", "channel_purpose", "channel_name", "channel_archive",
                 "channel_unarchive", "group_join", "group_leave", "group_topic", "group_purpose", "group_name",
                 "bot_message", "bot_add", "bot_remove"}
DM_FOLDER = re.compile(r"^D[A-Z0-9]{6,}$")
NOT_SLACK_ZIP = "This zip is not a Slack export: it has no channels.json."


class SlackExport:
    """A Slack export, as the .zip Slack gives or its unzipped folder. A zip is read in place, never extracted."""

    def __init__(self, path: Path):
        self.path = path
        self.zip = zipfile.ZipFile(path) if path.is_file() else None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        if self.zip:
            self.zip.close()

    def has(self, name: str) -> bool:
        if self.zip:
            return name in self.zip.NameToInfo
        return (self.path / name).is_file()

    def size(self, name: str) -> int:
        return self.zip.getinfo(name).file_size if self.zip else (self.path / name).stat().st_size

    def read(self, name: str) -> bytes:
        return self.zip.read(name) if self.zip else (self.path / name).read_bytes()

    def day_files(self, folder: str) -> list[str]:
        """The day files of one channel folder, <folder>/<YYYY-MM-DD>.json, oldest first."""
        day = re.compile(rf"^{re.escape(folder)}/\d{{4}}-\d{{2}}-\d{{2}}\.json$")
        if self.zip:
            return sorted(n for n in self.zip.NameToInfo if day.match(n))
        folder_path = self.path / folder
        names = [f"{folder}/{p.name}" for p in folder_path.glob("*.json")] if folder_path.is_dir() else []
        return sorted(n for n in names if day.match(n))


def is_slack_export(path: Path) -> bool:
    """A folder or zip with channels.json at its top."""
    if path.is_dir():
        return (path / "channels.json").is_file()
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as z:
            return "channels.json" in z.NameToInfo
    return False


def _export_list(export: SlackExport, name: str, required: bool = False) -> list:
    """One of the export's top-level lists. A missing optional file is an empty list; an unreadable one stops the import."""
    if not export.has(name):
        if required:
            raise ValueError(NOT_SLACK_ZIP)
        return []
    unreadable = f"The export's {name} could not be read. Export it from Slack again."
    if export.size(name) > MAX_EXPORT_MEMBER:
        raise ValueError(unreadable)
    try:
        data = json.loads(export.read(name))
    except (ValueError, UnicodeDecodeError) as error:
        raise ValueError(unreadable) from error
    if not isinstance(data, list):
        raise ValueError(unreadable)
    return [item for item in data if isinstance(item, dict)]


def import_slack_export(con, path: str | Path) -> dict:
    """Import the approved channels from a Slack workspace export, and nothing else.

    Direct messages and group direct messages are never opened, even if named. users.json is read in memory
    only, to turn an author's id into an email address for linking; nothing from it is stored.
    """
    approved = approved_slack(con)
    if not approved or not approved["channels"]:
        raise ValueError(NAME_CHANNELS_FIRST)
    counts = {**slack_counts(), "channels": 0, "channels_not_named": 0, "direct_message_folders_skipped": 0,
              "channels_not_found": [], "not_imported": []}
    messages = []
    with SlackExport(Path(path)) as export:
        known = {str(c["name"]): str(c["id"]) for c in _export_list(export, "channels.json", True) + _export_list(export, "groups.json")
                 if c.get("name") and c.get("id")}
        never = {str(d.get("id")) for d in _export_list(export, "dms.json")}
        never |= {str(m.get(k)) for m in _export_list(export, "mpims.json") for k in ("id", "name")}
        emails = {str(u["id"]): str((u.get("profile") or {}).get("email") or "") for u in _export_list(export, "users.json") if u.get("id")}
        counts["channels_not_named"] = len(set(known) - {c["name"] for c in approved["channels"]})
        for channel in approved["channels"]:
            name, channel_id = channel["name"], known.get(channel["name"])
            if name in never or name.startswith("mpdm-") or DM_FOLDER.match(name) or (channel_id or "").startswith("D") or channel_id in never:
                counts["direct_message_folders_skipped"] += 1
                continue
            if not channel_id:
                counts["channels_not_found"].append(name)
                continue
            counts["channels"] += 1
            for day_file in export.day_files(name):
                if export.size(day_file) > MAX_EXPORT_MEMBER:
                    counts["not_imported"].append({"file": day_file, "reason": "Over 20 MB uncompressed, so it was not read."})
                    continue
                try:
                    day = json.loads(export.read(day_file))
                except (ValueError, UnicodeDecodeError):
                    day = None
                if not isinstance(day, list):
                    counts["not_imported"].append({"file": day_file, "reason": "Not a list of Slack messages in JSON."})
                    continue
                for m in day:
                    if not isinstance(m, dict) or m.get("subtype") in SKIP_SUBTYPES or m.get("bot_id") or not str(m.get("text") or "").strip():
                        counts["skipped_other"] += 1
                    elif not SLACK_TS.match(str(m.get("ts") or "")):
                        counts["skipped_no_ts"] += 1
                    else:
                        user = str(m.get("user") or "")
                        messages.append({"channel": name, "channel_id": channel_id, "ts": str(m["ts"]),
                                         "thread_ts": str(m.get("thread_ts") or "") or None, "text": str(m["text"]),
                                         "author_email": emails.get(user), "author_key": user or None})
    with all_or_nothing(con):
        store_slack(con, approved, messages, counts)
        _log_slack(con, counts)
    return counts


# --- folders and records from an agent ---------------------------------------------
```

In `src/hunter/ingest.py` (`import_path`), replace:

```python
    if product:
        raise ValueError("product goes with kind product_doc, for the company's own docs.")
    if path.is_file():
```

with:

```python
    if product:
        raise ValueError("product goes with kind product_doc, for the company's own docs.")
    if not kind and ((path.is_file() and path.suffix.lower() == ".zip") or (path.is_dir() and is_slack_export(path))):
        if not is_slack_export(path):
            raise ValueError(NOT_SLACK_ZIP)
        slack = import_slack_export(con, path)
        return {"imported": [], "not_imported": slack.pop("not_imported"), "conversations": None, "slack": slack}
    if path.is_file():
```

- [ ] **Step 5: Run the tests and make sure they pass**

Run: `uv run pytest -q`
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add src/hunter/ingest.py tests/fixtures/slack_export tests/test_slack.py
git commit -s -m "feat: Read the approved channels from a Slack export, zip or folder; never a DM or a profile

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 9: Reading Slack and roles into facts, and reading one kind first

**Files:**
- Modify: `src/hunter/facts.py` (imports, constants, `_about`, `next_conversation`, two new helpers, `record`)
- Modify: `tests/test_slack.py`
- Modify: `tests/test_facts.py`

**Spec:** §5 (Contacts gain a `role`: `contact` on `buyer_role`, linked only, never over an import, `role_not_set`), §6 (Reading Slack into facts), §10 (`hunter_next_conversation` kind; `hunter_record_facts`), §14 (Slack and `contact` rows), §15 (Quote checks; `buyer_role` and contacts).

**Interfaces:**
- Consumes: `ingest.RECORD_KIND` (Task 1), `ingest.upsert_object`, `kind_of`, `unread`, `quote_problem`; a Slack thread's payload `messages` (Task 6).
- Produces (`facts`): `READ_KINDS = ("conversation", "slack_thread", "feedback")`; `ACROSS_MESSAGES`, `NOT_THE_BUYER`, `SLACK_NOTE`; `next_conversation(con, kind: str | None = None) -> dict` (adds `kind`, and `rule` for a Slack thread; with a kind and nothing left: `{"remaining": 0, "other_kinds_remaining": n}`); `_slack_problem(quote, messages, kind) -> str | None`; `_set_role(con, interaction_id, email, role, src_id) -> str | None`; `record` result gains `role_set: [email]` and `role_not_set: [{"contact", "reason"}]` when they apply; `_about` tries `interaction_deal`, `interaction_account`, then `interaction_contact`.

- [ ] **Step 1: Write the failing tests**

In `tests/test_slack.py`, replace:

```python
from hunter import actions, ingest, store
```

with:

```python
from hunter import actions, facts, ingest, store
```

Append to `tests/test_slack.py`:

```python


# --- reading Slack into facts ------------------------------------------------------------


@pytest.fixture
def thread(slack):
    ingest.import_records(slack, "slack_message", THREAD, "slack")
    return thread_rows(slack)[0]["id"]


def test_a_buyer_fact_quoting_a_buyer_s_message_is_stored(slack, thread):
    out = facts.record(slack, thread, [{"type": "buying_signal", "value": "q3 deadline", "quote": "We need this live before our Q3 peak"}])
    assert out["saved"] == [{"type": "buying_signal", "value": "q3 deadline"}]


def test_a_buyer_fact_quoting_person_n_is_refused_but_a_strategy_is_stored(slack, thread):
    out = facts.record(slack, thread, [
        {"type": "objection", "value": "timing", "quote": "I'll send the rollout plan today."},
        {"type": "strategy", "value": "same day rollout plan", "quote": "I'll send the rollout plan today."}])
    assert [r["reason"] for r in out["refused"]] == [
        "In a Slack thread, a buyer fact must quote a message from someone at the buyer's company. This one is from person 1."]
    assert out["saved"] == [{"type": "strategy", "value": "same day rollout plan"}]


def test_a_quote_across_two_messages_is_refused(slack, thread):
    out = facts.record(slack, thread, [{"type": "pain", "value": "peak season",
                                        "quote": "before our Q3 peak, honestly. [person 1] Understood."}])
    assert [r["reason"] for r in out["refused"]] == ["In a Slack thread, a quote must sit inside one message, not run across two."]


def test_an_author_at_a_team_domain_is_person_n_even_when_an_account_has_that_domain(slack, thread):
    text = thread_rows(slack)[0]["text"]
    assert "[person 1] Understood." in text and "lanternfly" not in text


def test_reading_one_kind_first(slack, thread, tmp_path):
    (tmp_path / "calls").mkdir()
    (tmp_path / "calls" / "a.md").write_text("Buyer: we compared three vendors before this call.\n")
    ingest.import_conversations(slack, tmp_path / "calls")
    first = facts.next_conversation(slack, "slack_thread")
    assert first["interaction_id"] == thread and first["kind"] == "slack_thread" and "person N" in first["rule"]
    facts.record(slack, thread, [])
    assert facts.next_conversation(slack, "slack_thread") == {"remaining": 0, "other_kinds_remaining": 1}
    assert facts.next_conversation(slack)["kind"] == "conversation"
    with pytest.raises(ValueError, match="kind must be one of: conversation, slack_thread, feedback"):
        facts.next_conversation(slack, "product_doc")
```

Append to `tests/test_facts.py`:

```python


@pytest.fixture
def people(world):
    """Three contacts: one at the Acme deal's account, one at an account no conversation is about, one with an imported role."""
    from hunter import ingest

    ingest.import_rows(world, "contact", [{"email": "jo@acme.example", "name": "Jo Acme"},
                                          {"email": "ray@cedar.example", "name": "Ray Cedar"},
                                          {"email": "kai@acme.example", "name": "Kai Acme", "role": "Champion"}], "hubspot")
    return world


def test_a_buyer_role_with_a_linked_contact_sets_that_contact_s_role(people):
    import json

    call = interaction(people, "a.md")
    out = facts.record(people, call, [{"type": "buyer_role", "value": "economic buyer", "quote": COMPLEX, "contact": "Jo@Acme.example"}])
    assert out["role_set"] == ["jo@acme.example"]
    row = people.execute("SELECT props, prop_source FROM object WHERE key='jo@acme.example'").fetchone()
    source = people.execute("SELECT kind, source_id FROM source_record WHERE id=?", (json.loads(row["prop_source"])["role"],)).fetchone()
    assert json.loads(row["props"])["role"] == "economic buyer" and tuple(source) == ("interaction", "calls/a.md")


def test_a_buyer_role_for_an_unlinked_or_imported_contact_is_stored_without_setting_the_role(people):
    import json

    out = facts.record(people, interaction(people, "a.md"), [
        {"type": "buyer_role", "value": "economic buyer", "quote": COMPLEX, "contact": "ray@cedar.example"},
        {"type": "buyer_role", "value": "blocker", "quote": "We want quotes out the same day.", "contact": "kai@acme.example"}])
    assert len(out["saved"]) == 2 and "role_set" not in out
    assert [r["contact"] for r in out["role_not_set"]] == ["ray@cedar.example", "kai@acme.example"]
    assert "not linked" in out["role_not_set"][0]["reason"] and "import" in out["role_not_set"][1]["reason"]
    roles = {r["key"]: json.loads(r["props"]).get("role") for r in people.execute("SELECT key, props FROM object WHERE type='contact'")}
    assert roles == {"jo@acme.example": None, "ray@cedar.example": None, "kai@acme.example": "Champion"}
```

- [ ] **Step 2: Run them to make sure they fail**

Run: `uv run pytest -q tests/test_slack.py tests/test_facts.py`
Expected: FAIL: the person-1 objection and the two-message quote are saved; `next_conversation() takes 1 positional argument but 2 were given`; `KeyError: 'role_set'` and `'role_not_set'`.

- [ ] **Step 3: Write the implementation**

In `src/hunter/facts.py`, replace:

```python
from .store import log, now, ontology
```

with:

```python
from .ingest import RECORD_KIND, upsert_object
from .store import log, now, ontology
```

In `src/hunter/facts.py`, replace:

```python
PRODUCT_DOC = "A product doc is your own text, not a buyer's. Hunter does not store buyer facts from it."
```

with:

```python
PRODUCT_DOC = "A product doc is your own text, not a buyer's. Hunter does not store buyer facts from it."
READ_KINDS = ("conversation", "slack_thread", "feedback")
ACROSS_MESSAGES = "In a Slack thread, a quote must sit inside one message, not run across two."
NOT_THE_BUYER = ("In a Slack thread, a buyer fact must quote a message from someone at the buyer's company. "
                 "This one is from {speaker}.")
SLACK_NOTE = ("Each line starts with its speaker. Every fact type but strategy must quote one message from a named "
              "contact or 'someone at' a company; a 'person N' line can back only a strategy.")
```

In `src/hunter/facts.py`, replace:

```python
def _about(con, interaction_id: int) -> int:
    """The object a conversation's facts belong to: its deal, else its account, else itself."""
    for link_type in ("interaction_deal", "interaction_account"):
```

with:

```python
def _about(con, interaction_id: int) -> int:
    """The object a conversation's facts belong to: its deal, else its account, else its contact, else itself."""
    for link_type in ("interaction_deal", "interaction_account", "interaction_contact"):
```

In `src/hunter/facts.py`, replace:

```python
def next_conversation(con) -> dict:
    """The next unread conversation, with everything the agent needs to extract facts from it."""
    waiting = unread(con)
    if not waiting:
        return {"remaining": 0}
    row = waiting[0]
    target = con.execute("SELECT type, name FROM object WHERE id=?", (_about(con, row["id"]),)).fetchone()
    return {
        "interaction_id": row["id"],
        "name": row["name"],
        "about": None if target["type"] == "interaction" else {"type": target["type"], "name": target["name"]},
        "text": _source(con, row)[1],
        "fact_types": ontology()["facts"],
        "vocabulary": vocabulary(con),
        "remaining": len(waiting),
    }
```

with:

```python
def next_conversation(con, kind: str | None = None) -> dict:
    """The next unread conversation, with everything the agent needs to extract facts from it.

    kind (conversation, slack_thread or feedback) hands out that kind only, to read one kind first.
    A product doc is never handed out.
    """
    if kind and kind not in READ_KINDS:
        raise ValueError(f"kind must be one of: {', '.join(READ_KINDS)}.")
    everything = unread(con)
    waiting = [row for row in everything if not kind or kind_of(row) == kind]
    if not waiting:
        return {"remaining": 0, "other_kinds_remaining": len(everything)} if kind else {"remaining": 0}
    row = waiting[0]
    target = con.execute("SELECT type, name FROM object WHERE id=?", (_about(con, row["id"]),)).fetchone()
    out = {
        "interaction_id": row["id"],
        "name": row["name"],
        "kind": kind_of(row),
        "about": None if target["type"] == "interaction" else {"type": target["type"], "name": target["name"]},
        "text": _source(con, row)[1],
        "fact_types": ontology()["facts"],
        "vocabulary": vocabulary(con),
        "remaining": len(waiting),
    }
    if out["kind"] == "slack_thread":
        out["rule"] = SLACK_NOTE
    return out


def _slack_problem(quote: str, messages: list[dict], kind: str) -> str | None:
    """Within a Slack thread: the quote sits inside one message, and a buyer fact quotes a buyer's message."""
    inside = [m for m in messages if quote_problem(quote, m["text"]) is None]
    if not inside:
        return ACROSS_MESSAGES
    if kind != "strategy" and not any(m["side"] == "buyer" for m in inside):
        return NOT_THE_BUYER.format(speaker=inside[0]["speaker"])
    return None


def _set_role(con, interaction_id: int, email: str, role: str, src_id: int) -> str | None:
    """Give a contact the role a buyer_role fact names. Returns why it was not set, or None when it was.

    Only a contact linked to the conversation, its deal or its account; never over a role from an import.
    """
    contact = con.execute("SELECT id, key, prop_source FROM object WHERE type='contact' AND key=?", (email,)).fetchone()
    if not contact:
        return "Hunter holds no contact with that email address."
    linked = con.execute(
        "SELECT 1 FROM link WHERE (type='interaction_contact' AND from_id=:i AND to_id=:c)"
        " OR (type='deal_contact' AND to_id=:c AND from_id IN (SELECT to_id FROM link WHERE type='interaction_deal' AND from_id=:i))"
        " OR (type='contact_account' AND from_id=:c AND to_id IN ("
        "   SELECT to_id FROM link WHERE type='interaction_account' AND from_id=:i UNION"
        "   SELECT d.to_id FROM link d JOIN link i ON i.to_id=d.from_id"
        "   WHERE d.type='deal_account' AND i.type='interaction_deal' AND i.from_id=:i))",
        {"i": interaction_id, "c": contact["id"]}).fetchone()
    if not linked:
        return "That contact is not linked to this conversation, its deal or its account."
    before = json.loads(contact["prop_source"]).get("role")
    kind = con.execute("SELECT kind FROM source_record WHERE id=?", (before,)).fetchone() if before else None
    if kind and kind["kind"] not in RECORD_KIND.values():
        return "That contact's role came from an import, and Hunter never overwrites it with one read from a conversation."
    upsert_object(con, "contact", contact["key"], None, {"role": role}, src_id)
    return None
```

In `src/hunter/facts.py` (`record`), replace:

```python
    if kind_of(row) == "product_doc":
        raise ValueError(PRODUCT_DOC)
    src_id, raw = _source(con, row)
    target, types = _about(con, interaction_id), ontology()["facts"]
    saved, refused = [], []
    for item in items:
        kind, value, quote = str(item.get("type", "")), normalise_value(item.get("value", "")), str(item.get("quote", "")).strip()
        reason = None
        if kind not in types:
            reason = f"'{kind}' is not a fact type. Use one of: {', '.join(types)}."
        elif not value:
            reason = "The value is empty."
        else:
            reason = quote_problem(quote, raw, "conversation")
        if reason:
```

with:

```python
    if kind_of(row) == "product_doc":
        raise ValueError(PRODUCT_DOC)
    src_id, raw = _source(con, row)
    messages = None
    if kind_of(row) == "slack_thread":
        messages = json.loads(con.execute("SELECT payload FROM source_record WHERE id=?", (src_id,)).fetchone()["payload"])["messages"]
    target, types = _about(con, interaction_id), ontology()["facts"]
    saved, refused, roles_set, roles_not_set = [], [], [], []
    for item in items:
        kind, value, quote = str(item.get("type", "")), normalise_value(item.get("value", "")), str(item.get("quote", "")).strip()
        reason = None
        if kind not in types:
            reason = f"'{kind}' is not a fact type. Use one of: {', '.join(types)}."
        elif not value:
            reason = "The value is empty."
        else:
            reason = quote_problem(quote, raw, "conversation")
            if not reason and messages is not None:
                reason = _slack_problem(quote, messages, kind)
        if reason:
```

In `src/hunter/facts.py` (`record`), replace:

```python
        saved.append({"type": kind, "value": value})
    if saved or not items:  # a conversation whose facts were all refused comes back for another try
```

with:

```python
        saved.append({"type": kind, "value": value})
        email = str(item.get("contact") or "").strip().lower()
        if kind == "buyer_role" and email:
            why = _set_role(con, interaction_id, email, value, src_id)
            roles_set.append(email) if why is None else roles_not_set.append({"contact": email, "reason": why})
    if saved or not items:  # a conversation whose facts were all refused comes back for another try
```

In `src/hunter/facts.py` (`record`), replace:

```python
    con.commit()
    return {"saved": saved, "refused": refused, "vocabulary": vocabulary(con), "remaining": len(unread(con))}
```

with:

```python
    con.commit()
    out = {"saved": saved, "refused": refused, "vocabulary": vocabulary(con), "remaining": len(unread(con))}
    if roles_set:
        out["role_set"] = roles_set
    if roles_not_set:
        out["role_not_set"] = roles_not_set
    return out
```

- [ ] **Step 4: Run the tests and make sure they pass**

Run: `uv run pytest -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/hunter/facts.py tests/test_slack.py tests/test_facts.py
git commit -s -m "feat: A Slack buyer fact must quote one buyer's message; buyer_role can set a linked contact's role

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 10: Customer feedback from a CSV or a connector

**Files:**
- Modify: `src/hunter/ingest.py` (`SYNONYMS`, `detect_kind`, `map_row`, three new helpers, `import_csv`, a feedback section before `# --- Slack: the channel list`, `KIND_ORDER`, `import_path`, `RECORD_KINDS`, `import_records`)
- Modify: `src/hunter/facts.py` (`readable`)
- Create: `tests/fixtures/feedback/tickets.csv`, `nps.csv`, `reviews.csv`, `unknown.csv`
- Create: `tests/test_feedback.py`

**Spec:** §8 (synonyms; detection before contacts; naming columns; Route (b); what is stored; linking; where feedback facts go), §3 decisions (keeps only mapped columns; links only to what exists), §12 (feedback identity), §14 (the feedback rows), §15 (feedback stays out of won-vs-lost).

**Interfaces:**
- Consumes: `put_interaction` (Task 1), `find_product` (Task 2), `all_or_nothing` (Task 3), `parse_number`, `parse_date`, `norm_domain`, `norm_name`, `find_alias`, `add_link`.
- Produces (`ingest`): `SYNONYMS["feedback"]` (fields `_id`, `text`, `subject`, `score`, `feedback_type`, `date`, `email`, `account_name`, `account_domain`, `product`); `FEEDBACK_IDS`; `detect_kind(headers, named=()) -> str | None` (feedback before deals and contacts; a header ending in `?` stops the contact and account guesses); `_lookup(kind, columns=None) -> dict`; `map_row(kind, raw, columns=None, keep_unknown=True) -> dict`; `check_columns(kind, columns, headers, file) -> dict` (`id` becomes `_id`); `csv_headers(path) -> list[str]`; `import_csv(con, path, kind=None, source=None, columns=None)`; `_link_feedback(con, interaction, src_id, row) -> bool`; `import_feedback(con, rows, source, prefix="", need_id=False) -> dict` (`rows`, `new_or_changed`, `linked`, `unlinked`, `no_text`, `skipped_no_identity`); `import_feedback_csv(con, rows, headers, columns, source, file) -> dict` (adds `columns_not_kept`); `UNKNOWN_CSV`; `KIND_ORDER["feedback"] = 3`; `import_path(con, path, kind=None, product=None, columns=None)`; `RECORD_KINDS` gains `feedback`. A feedback interaction's props are `score`, `feedback_type`, `date`, and `score_only: true` when it has no text.
- Produces (`facts`): `readable` also leaves out `score_only` feedback.

- [ ] **Step 1: Write the fixtures**

Create `tests/fixtures/feedback/tickets.csv` (a help desk export: synonym headers, a `Status` column, columns that must not be kept):

```text
Ticket ID,Subject,Description,Status,Type,Requester Email,Company,Product,Created At,Priority,Agent Notes,Phone
T-100,Driver texts,Could the planner send each driver a text when the route changes?,open,question,dana@northwind.example,,Route Planner,2026-02-03,high,AGENT-SENTINEL-6a6a,PHONE-SENTINEL-555
T-101,Slow export,The weekly export takes ten minutes to finish.,solved,problem,kim@blueharbor.example,,,2026-02-04,low,,
T-102,Invoice,We were billed twice in January.,open,billing,ops@gmail.com,Orbit Freight,,2026-02-05,normal,,
T-103,Hello,Just saying the new map view is lovely.,solved,praise,someone@gmail.com,Nobody Ltd,,2026-02-06,low,,
```

Create `tests/fixtures/feedback/nps.csv` (a survey export: the questions are the headers):

```text
Respondent,Email,How likely are you to recommend Lanternfly?,Why?,Submitted At
RESPONDENT-SENTINEL-1,dana@northwind.example,9,Routing used to take hours every morning.,2026-03-01
RESPONDENT-SENTINEL-2,lee@northwind.example,4,,2026-03-02
```

Create `tests/fixtures/feedback/reviews.csv` (reviews with no ids):

```text
Rating,Review,Date,Company
5,Our dispatchers finally leave on time.,2026-03-10,Blue Harbor
2,Setup took longer than we were told.,2026-03-11,Northwind
```

Create `tests/fixtures/feedback/unknown.csv` (nothing maps):

```text
Respondent,Question 1,Question 2
someone,yes,no
```

- [ ] **Step 2: Write the failing tests**

Create `tests/test_feedback.py`:

```python
import json
from pathlib import Path

import pytest

from hunter import analyze, facts, ingest, store

FEEDBACK = Path(__file__).parent / "fixtures" / "feedback"
NPS_COLUMNS = {"score": "How likely are you to recommend Lanternfly?", "text": "Why?"}


@pytest.fixture
def known(crm):
    """The CRM, plus an account known only by name and the product the docs and deals name."""
    ingest.import_rows(crm, "account", [{"_id": "a4", "name": "Orbit Freight"}], "hubspot")
    ingest.import_rows(crm, "deal", [{"_id": "d1", "name": "Northwind rollout", "stage": "Closed Won",
                                      "account_domain": "northwind.example", "product": "Route Planner"}], "hubspot")
    return crm


def feedback(con):
    return con.execute("SELECT o.id, o.name, o.props, s.text, s.payload, s.source_id FROM object o"
                       " JOIN source_record s ON s.id=json_extract(o.prop_source, '$.file')"
                       " WHERE o.type='interaction' AND s.kind='feedback' ORDER BY s.source_id").fetchall()


def linked_to(con, interaction):
    rows = con.execute("SELECT l.type, o.name FROM link l JOIN object o ON o.id=l.to_id WHERE l.from_id=? ORDER BY l.type",
                       (interaction,))
    return [tuple(r) for r in rows]


def test_a_ticket_export_with_status_and_email_columns_is_feedback(known):
    out = ingest.import_path(known, FEEDBACK / "tickets.csv")
    [result] = out["imported"]
    assert (result["kind"], result["rows"], result["new_or_changed"], result["linked"], result["unlinked"]) == ("feedback", 4, 4, 3, 1)
    assert result["columns_not_kept"] == ["Status", "Priority", "Agent Notes", "Phone"]
    first = feedback(known)[0]
    assert first["text"] == "Driver texts\n\nCould the planner send each driver a text when the route changes?"
    assert json.loads(first["payload"]) == {"score": None, "feedback_type": "question", "date": "2026-02-03"}


def test_feedback_links_by_contact_domain_and_name_and_never_creates_objects(known):
    before = known.execute("SELECT type, COUNT(*) FROM object WHERE type != 'interaction' GROUP BY type").fetchall()
    ingest.import_path(known, FEEDBACK / "tickets.csv")
    after = known.execute("SELECT type, COUNT(*) FROM object WHERE type != 'interaction' GROUP BY type").fetchall()
    assert [tuple(r) for r in before] == [tuple(r) for r in after]
    by_title = {r["name"]: r["id"] for r in feedback(known)}
    assert linked_to(known, by_title["Driver texts"]) == [
        ("interaction_account", "Northwind"), ("interaction_contact", "Dana Reyes"), ("interaction_product", "Route Planner")]
    assert linked_to(known, by_title["Slow export"]) == [("interaction_account", "Blue Harbor")]
    assert linked_to(known, by_title["Invoice"]) == [("interaction_account", "Orbit Freight")]
    assert linked_to(known, by_title["Hello"]) == []


def test_columns_that_do_not_map_and_email_addresses_are_not_stored(known):
    ingest.import_path(known, FEEDBACK / "tickets.csv")
    ingest.import_path(known, FEEDBACK / "nps.csv", kind="feedback", columns=NPS_COLUMNS)
    data = b"".join(p.read_bytes() for p in (store.db_path(), store.db_path().with_name("hunter.db-wal")) if p.exists())
    for gone in (b"AGENT-SENTINEL-6a6a", b"PHONE-SENTINEL-555", b"RESPONDENT-SENTINEL", b"kim@blueharbor.example", b"lee@northwind.example"):
        assert gone not in data


def test_survey_headers_are_listed_then_imported_with_columns(known):
    out = ingest.import_path(known, FEEDBACK / "nps.csv")
    assert out["imported"] == [] and out["not_imported"][0]["headers"] == [
        "Respondent", "Email", "How likely are you to recommend Lanternfly?", "Why?", "Submitted At"]
    result = ingest.import_path(known, FEEDBACK / "nps.csv", columns=NPS_COLUMNS)["imported"][0]
    assert (result["kind"], result["rows"], result["no_text"], result["columns_not_kept"]) == ("feedback", 2, 1, ["Respondent"])
    scores = sorted(json.loads(r["props"])["score"] for r in feedback(known))
    assert scores == [4.0, 9.0]


def test_a_row_with_no_text_is_kept_for_its_score_but_never_read(known):
    ingest.import_path(known, FEEDBACK / "nps.csv", columns=NPS_COLUMNS)
    unread = {r["id"] for r in facts.unread(known)}
    with_text, score_only = sorted(feedback(known), key=lambda r: not r["text"])
    assert json.loads(score_only["props"])["score"] == 4.0 and json.loads(score_only["props"])["score_only"] is True
    assert with_text["id"] in unread and score_only["id"] not in unread


def test_columns_naming_a_missing_header_or_an_unknown_name_are_refused(known):
    with pytest.raises(ValueError, match="nps.csv has no column called 'Score'. Its columns are: Respondent, Email"):
        ingest.import_path(known, FEEDBACK / "nps.csv", kind="feedback", columns={"score": "Score"})
    with pytest.raises(ValueError, match="'mood' is not a column name Hunter uses for feedback"):
        ingest.import_path(known, FEEDBACK / "nps.csv", kind="feedback", columns={"mood": "Why?"})
    with pytest.raises(ValueError, match="one CSV file, not a folder"):
        ingest.import_path(known, FEEDBACK, columns=NPS_COLUMNS)


def test_a_feedback_file_with_no_text_or_score_is_refused_with_its_headers(known):
    with pytest.raises(ValueError, match="Its columns are: Respondent, Question 1, Question 2"):
        ingest.import_path(known, FEEDBACK / "unknown.csv", kind="feedback")
    assert feedback(known) == []


def test_rows_without_ids_are_known_by_their_content_and_a_second_import_changes_nothing(known, tmp_path):
    first = ingest.import_path(known, FEEDBACK / "reviews.csv")["imported"][0]
    assert (first["kind"], first["new_or_changed"]) == ("feedback", 2)
    assert ingest.import_path(known, FEEDBACK / "reviews.csv")["imported"][0]["new_or_changed"] == 0
    ingest.import_path(known, FEEDBACK / "nps.csv", columns=NPS_COLUMNS)
    assert ingest.import_path(known, FEEDBACK / "nps.csv", columns=NPS_COLUMNS)["imported"][0]["new_or_changed"] == 0
    changed = tmp_path / "reviews.csv"
    changed.write_text((FEEDBACK / "reviews.csv").read_text().replace("Rating,Review,Date,Company", "Stars,Review,Date,Company"))
    assert ingest.import_path(known, changed)["imported"][0]["new_or_changed"] == 2  # new headers: the rows come in again


def test_a_folder_imports_feedback_after_the_crm_rows(con, tmp_path):
    from conftest import write_csv

    folder = tmp_path / "exports"
    folder.mkdir()
    write_csv(folder / "accounts.csv", [{"Company name": "Blue Harbor", "Company Domain Name": "blueharbor.example"}])
    (folder / "reviews.csv").write_text((FEEDBACK / "reviews.csv").read_text())
    out = ingest.import_path(con, folder)
    assert [r["kind"] for r in out["imported"]] == ["account", "feedback"] and out["imported"][1]["linked"] == 1


def test_feedback_records_from_a_connector_need_their_own_id(known):
    records = [{"id": "z-1", "Comment": "Please add a dark mode to the driver app.", "CSAT": "3", "Customer Email": "dana@northwind.example",
                "Agent": "AGENT-SENTINEL-6a6a"},
               {"Comment": "No id on this one, so it is skipped."}]
    out = ingest.import_records(known, "feedback", records, "zendesk")
    assert (out["rows"], out["new_or_changed"], out["skipped_no_identity"], out["linked"], out["total_from_this_source"]) == (2, 1, 1, 1, 1)
    payload = known.execute("SELECT payload FROM source_record WHERE source='zendesk'").fetchone()["payload"]
    assert json.loads(payload)["score"] == 3.0 and "AGENT-SENTINEL" not in payload


def test_feedback_facts_sit_on_the_account_and_never_reach_won_vs_lost(known):
    before = json.dumps(analyze.patterns(known), sort_keys=True)
    ingest.import_path(known, FEEDBACK / "tickets.csv")
    ticket = [r for r in feedback(known) if r["name"] == "Driver texts"][0]["id"]
    out = facts.record(known, ticket, [{"type": "feature_request", "value": "driver texts",
                                        "quote": "send each driver a text when the route changes"}])
    assert out["saved"] and json.dumps(analyze.patterns(known), sort_keys=True) == before
    on = known.execute("SELECT o.type, o.name FROM fact f JOIN object o ON o.id=f.object_id").fetchone()
    assert tuple(on) == ("account", "Northwind")
    tally = analyze.fact_tallies(known)["feature_request"][0]
    assert (tally["won"], tally["not a deal"]) == (0, 1)
```

- [ ] **Step 3: Run them to make sure they fail**

Run: `uv run pytest -q tests/test_feedback.py`
Expected: FAIL: `tickets.csv` imports as `deal` (its `Status` column), `nps.csv` as `contact`, and `import_path() got an unexpected keyword argument 'columns'`.

- [ ] **Step 4: Write the implementation**

In `src/hunter/ingest.py`, replace:

```python
        "role": ["role", "contact role", "buying role"],
    },
}
```

with:

```python
        "role": ["role", "contact role", "buying role"],
    },
    "feedback": {
        "_id": ["id", "ticket id", "response id", "review id"],
        "text": ["comment", "comments", "feedback", "review", "response", "message", "body", "description"],
        "subject": ["subject", "title", "summary"],
        "score": ["score", "nps", "nps score", "rating", "csat", "stars"],
        "feedback_type": ["type", "channel", "feedback type"],
        "date": ["date", "created", "created at", "submitted at", "response date"],
        "email": ["email", "email address", "requester email", "customer email"],
        "account_name": ["company", "company name", "organization", "account"],
        "account_domain": ["domain", "website", "company domain"],
        "product": ["product", "product name"],
    },
}
FEEDBACK_IDS = {"ticket id", "response id", "review id"}
```

In `src/hunter/ingest.py`, replace:

```python
def detect_kind(headers: list[str]) -> str | None:
    lowered = {h.strip().lower() for h in headers}
    has = lambda kind, field: bool(lowered & set(SYNONYMS[kind][field]))
    if has("deal", "stage") or has("deal", "close_date"):
        return "deal"
    if has("contact", "email"):
```

with:

```python
def detect_kind(headers: list[str], named=()) -> str | None:
    """What a CSV holds, from its headers. named: Hunter names the owner gave columns for."""
    lowered = {h.strip().lower() for h in headers if h}
    has = lambda kind, field: bool(lowered & set(SYNONYMS[kind][field])) or field in named
    # A ticket export's Status column is not a deal stage, so only the other stage names rule feedback out.
    deal_only = has("deal", "close_date") or bool(lowered & (set(SYNONYMS["deal"]["stage"]) - {"status"}))
    if has("feedback", "text") and not deal_only and (
            has("feedback", "score") or has("feedback", "subject") or lowered & FEEDBACK_IDS or "_id" in named):
        return "feedback"
    if has("deal", "stage") or has("deal", "close_date"):
        return "deal"
    if any(h.strip().endswith("?") for h in headers if h):  # a survey's questions as headers: not a contact list
        return None
    if has("contact", "email"):
```

In `src/hunter/ingest.py`, replace:

```python
def map_row(kind: str, raw: dict) -> dict:
    """Rename a row's columns to Hunter's property names; unknown columns are kept under a tidy name."""
    lookup = {syn: field for field, syns in SYNONYMS[kind].items() for syn in reversed(syns)}
    out: dict = {}
    for header, value in raw.items():
        if header is None or value in (None, ""):
            continue
        field = lookup.get(header.strip().lower())
        if field and field not in out:
            out[field] = value
        else:
            out.setdefault(slug(header), value)
    return out
```

with:

```python
def _lookup(kind: str, columns: dict | None = None) -> dict:
    """Lower-cased header -> Hunter's name. A column the owner named wins over the synonyms for that name."""
    columns = columns or {}
    lookup = {syn: field for field, syns in SYNONYMS[kind].items() if field not in columns for syn in reversed(syns)}
    lookup.update({str(header).strip().lower(): field for field, header in columns.items()})
    return lookup


def map_row(kind: str, raw: dict, columns: dict | None = None, keep_unknown: bool = True) -> dict:
    """Rename a row's columns to Hunter's property names; unknown columns are kept under a tidy name, or dropped."""
    lookup = _lookup(kind, columns)
    out: dict = {}
    for header, value in raw.items():
        if header is None or value in (None, ""):
            continue
        field = lookup.get(header.strip().lower())
        if field and field not in out:
            out[field] = value
        elif keep_unknown:
            out.setdefault(slug(header), value)
    return out


def check_columns(kind: str, columns: dict, headers: list[str], file: str) -> dict:
    """The owner's {Hunter name: header} map, checked against the file. "id" means the record's own id."""
    fields = sorted("id" if f == "_id" else f for f in SYNONYMS[kind])
    present = {h.strip().lower() for h in headers if h}
    for field, header in columns.items():
        if field not in fields:
            raise ValueError(f"'{field}' is not a column name Hunter uses for {kind}. Use one of: {', '.join(fields)}.")
        if str(header).strip().lower() not in present:
            raise ValueError(f"{file} has no column called '{header}'. Its columns are: {', '.join(h for h in headers if h)}.")
    return {("_id" if field == "id" else field): header for field, header in columns.items()}


def csv_headers(path: Path) -> list[str]:
    with path.open(newline="", encoding="utf-8-sig", errors="replace") as handle:
        return next(csv.reader(handle, csv_dialect(path)), [])
```

In `src/hunter/ingest.py`, replace:

```python
def import_csv(con, path: str | Path, kind: str | None = None, source: str | None = None) -> dict:
    path = Path(path)
    with path.open(newline="", encoding="utf-8-sig", errors="replace") as handle:
        reader = csv.DictReader(handle, dialect=csv_dialect(path))
        kind = kind or detect_kind(reader.fieldnames or [])
        if kind not in SYNONYMS:
            raise ValueError(
                f"Could not tell whether {path.name} holds deals, accounts or contacts. "
                "Import it again with kind set to deal, account or contact."
            )
        rows = [map_row(kind, raw) for raw in reader]
    # The source does not depend on the file name, so next month's export updates the same deals.
    return {"file": path.name, "kind": kind, **import_rows(con, kind, rows, source or "csv")}
```

with:

```python
def import_csv(con, path: str | Path, kind: str | None = None, source: str | None = None, columns: dict | None = None) -> dict:
    path = Path(path)
    with path.open(newline="", encoding="utf-8-sig", errors="replace") as handle:
        reader = csv.DictReader(handle, dialect=csv_dialect(path))
        headers = list(reader.fieldnames or [])
        kind = kind or detect_kind(headers, {"_id" if f == "id" else f for f in columns or {}})
        if kind not in SYNONYMS:
            raise ValueError(
                f"Could not tell whether {path.name} holds deals, accounts, contacts or feedback. "
                "Import it again with kind set to deal, account, contact or feedback, or name its columns."
            )
        columns = check_columns(kind, columns or {}, headers, path.name)
        rows = [map_row(kind, raw, columns, keep_unknown=kind != "feedback") for raw in reader]
    if kind == "feedback":
        return {"file": path.name, "kind": kind, **import_feedback_csv(con, rows, headers, columns, source or "feedback", path.name)}
    # The source does not depend on the file name, so next month's export updates the same deals.
    return {"file": path.name, "kind": kind, **import_rows(con, kind, rows, source or "csv")}
```

In `src/hunter/ingest.py`, replace:

```python
# --- Slack: the channel list --------------------------------------------------------
```

with:

```python
# --- customer feedback -------------------------------------------------------------------


def _link_feedback(con, interaction: int, src_id: int, row: dict) -> bool:
    """Link one piece of feedback, exactly, to objects that already exist. Never creates one.

    1. the email, to a known contact and that contact's account; 2. the domain column, or the email's domain
    unless it is free mail, to a known account; 3. the company name, normalised, to a known account; 4. the
    product, to a known product, as well. Returns whether it reached an account or a contact.
    """
    email = str(row.get("email") or "").strip().lower()
    contact = con.execute("SELECT id FROM object WHERE type='contact' AND key=?", (email,)).fetchone() if "@" in email else None
    account = None
    if contact:
        add_link(con, "interaction_contact", interaction, contact["id"], src_id)
        found = con.execute("SELECT to_id FROM link WHERE type='contact_account' AND from_id=?", (contact["id"],)).fetchone()
        account = found["to_id"] if found else None
    domain = norm_domain(row.get("account_domain") or email.rpartition("@")[2])
    account = account or (find_alias(con, "account", f"d:{domain}") if domain else None)
    name = norm_name(row.get("account_name"))
    account = account or (find_alias(con, "account", f"n:{name}") if name else None)
    if account:
        con.execute("DELETE FROM link WHERE type='interaction_account' AND from_id=? AND to_id!=?", (interaction, account))
        add_link(con, "interaction_account", interaction, account, src_id)
    product = find_product(con, row.get("product"))
    if product:
        add_link(con, "interaction_product", interaction, product, src_id)
    if account or contact:  # feedback facts sit on the account, else the contact; never on a deal
        con.execute("UPDATE OR IGNORE fact SET object_id=? WHERE source_record_id=?", (account or contact["id"], src_id))
    return bool(account or contact)


def import_feedback(con, rows: list[dict], source: str, prefix: str = "", need_id: bool = False) -> dict:
    """Store feedback rows (already mapped to Hunter's names) as interactions of kind feedback.

    Its text is the subject and the text, nothing else. The email is used to link and is never stored. A row
    with no text is kept for its score but never put in the reading queue. Without an id, a row is known by a
    hash of its date, email or company, and text.
    """
    counts = {"rows": 0, "new_or_changed": 0, "linked": 0, "unlinked": 0, "no_text": 0, "skipped_no_identity": 0}
    with all_or_nothing(con):
        for row in rows:
            row = {k: (v.strip() if isinstance(v, str) else v) for k, v in row.items()}
            counts["rows"] += 1
            subject, body = str(row.get("subject") or ""), str(row.get("text") or "")
            ident = str(row.get("_id") or "")
            if not ident and need_id:
                counts["skipped_no_identity"] += 1
                continue
            if not ident:
                who = row.get("email") or row.get("account_name") or ""
                ident = "h" + hashlib.sha256("\x1f".join(map(str, (row.get("date") or "", who, subject, body))).encode()).hexdigest()[:16]
            text = "\n\n".join(part for part in (subject, body) if part)
            date = parse_date(row.get("date"))
            payload = {"score": parse_number(row.get("score")), "feedback_type": row.get("feedback_type"), "date": date}
            title = subject[:80] or f"Feedback{' ' + date if date else ''}"
            interaction, src_id, changed = put_interaction(con, "feedback", source, f"{prefix}{ident}", title, text, payload,
                                                           {**payload, "score_only": None if text else True})
            counts["new_or_changed"] += changed
            counts["no_text"] += not text
            counts["linked" if _link_feedback(con, interaction, src_id, row) else "unlinked"] += 1
        log(con, "import", "hunter", source=source, kind="feedback", **counts)
    return counts


def import_feedback_csv(con, rows: list[dict], headers: list[str], columns: dict, source: str, file: str) -> dict:
    """A feedback CSV. Its rows are keyed under a short hash of its sorted headers, so next month's export from
    the same tool updates the same rows. Columns that do not map are dropped and named."""
    lookup = _lookup("feedback", columns)
    mapped = {lookup.get(h.strip().lower()) for h in headers if h}
    if not mapped & {"text", "score"}:
        raise ValueError(
            f"Hunter could not tell which column of {file} holds the feedback or the score. Its columns are: "
            f"{', '.join(h for h in headers if h)}. Ask which is which, then import it again with columns, "
            'for example {"text": "<header>", "score": "<header>"}.')
    prefix = hashlib.sha256("\n".join(sorted(h.strip().lower() for h in headers if h)).encode()).hexdigest()[:8]
    counts = import_feedback(con, rows, source, f"{prefix}:")
    return {**counts, "columns_not_kept": [h for h in headers if h and h.strip().lower() not in lookup]}


# --- Slack: the channel list --------------------------------------------------------
```

In `src/hunter/ingest.py`, replace:

```python
KIND_ORDER = {"account": 0, "deal": 1, "contact": 2}
```

with:

```python
KIND_ORDER = {"account": 0, "deal": 1, "contact": 2, "feedback": 3}  # feedback last, so it links to the rest
UNKNOWN_CSV = ("Could not tell what it holds. Import it alone with kind set to deal, account, contact or feedback, "
               "or ask which column is which and import it again with columns.")
```

In `src/hunter/ingest.py`, replace:

```python
def import_path(con, path: str | Path, kind: str | None = None, product: str | None = None) -> dict:
    """Import one CSV, or a folder of CSV exports and conversation files, or product docs (kind product_doc)."""
```

with:

```python
def import_path(con, path: str | Path, kind: str | None = None, product: str | None = None, columns: dict | None = None) -> dict:
    """Import one CSV, a folder of CSV exports and conversation files, a Slack export, or product docs (kind product_doc).

    columns names the header for each of Hunter's names in one CSV, and wins over the synonyms.
    """
```

In `src/hunter/ingest.py` (`import_path`), replace:

```python
    if path.is_file():
        if path.suffix.lower() != ".csv":
            raise ValueError("Give a .csv export, or a folder holding exports and conversation files.")
        return {"imported": [import_csv(con, path, kind)], "not_imported": [], "conversations": None}
    found, not_imported = [], []
    for file in sorted(p for p in path.rglob("*.csv") if not any(part.startswith(".") for part in p.relative_to(path).parts)):
        with file.open(newline="", encoding="utf-8-sig", errors="replace") as handle:
            detected = detect_kind(next(csv.reader(handle, csv_dialect(file)), []))
        if detected:
            found.append((KIND_ORDER[detected], file, detected))
        else:
            not_imported.append(
                {"file": file.name, "reason": "Could not tell what it holds. Import it alone with kind set to deal, account or contact."}
            )
```

with:

```python
    if path.is_file():
        if path.suffix.lower() != ".csv":
            raise ValueError("Give a .csv export, or a folder holding exports and conversation files.")
        headers = csv_headers(path)
        if not kind and not columns and not detect_kind(headers):
            return {"imported": [], "not_imported": [{"file": path.name, "reason": UNKNOWN_CSV, "headers": headers}],
                    "conversations": None}
        return {"imported": [import_csv(con, path, kind, columns=columns)], "not_imported": [], "conversations": None}
    if columns:
        raise ValueError("Give columns with one CSV file, not a folder.")
    found, not_imported = [], []
    for file in sorted(p for p in path.rglob("*.csv") if not any(part.startswith(".") for part in p.relative_to(path).parts)):
        headers = csv_headers(file)
        detected = detect_kind(headers)
        if detected:
            found.append((KIND_ORDER[detected], file, detected))
        else:
            not_imported.append({"file": file.name, "reason": UNKNOWN_CSV, "headers": headers})
```

In `src/hunter/ingest.py`, replace:

```python
RECORD_KINDS = ("deal", "account", "contact", "slack_message", "product_doc")
```

with:

```python
RECORD_KINDS = ("deal", "account", "contact", "slack_message", "product_doc", "feedback")
```

In `src/hunter/ingest.py` (`import_records`), replace:

```python
    elif kind == "product_doc":
        counts = import_product_doc_records(con, flat, source)
    else:
```

with:

```python
    elif kind == "product_doc":
        counts = import_product_doc_records(con, flat, source)
    elif kind == "feedback":  # a help desk or survey connector; each record needs its own id
        counts = import_feedback(con, [map_row(kind, record, keep_unknown=False) for record in flat], source, need_id=True)
    else:
```

In `src/hunter/facts.py`, replace:

```python
def readable(row) -> bool:
    """Whether an interaction belongs in the reading queue. A product doc never does."""
    return kind_of(row) != "product_doc"
```

with:

```python
def readable(row) -> bool:
    """Whether an interaction belongs in the reading queue. A product doc never does, nor feedback with no text."""
    return kind_of(row) != "product_doc" and not json.loads(row["props"]).get("score_only")
```

- [ ] **Step 5: Run the tests and make sure they pass**

Run: `uv run pytest -q`
Expected: PASS, including the existing `test_import_path_takes_a_folder_and_reports_what_it_left` (its `mystery.csv` is still listed under `not_imported`, now with `headers`) and `test_unrecognised_csv_stops_with_an_instruction` (`import_csv` still raises).

- [ ] **Step 6: Commit**

```bash
git add src/hunter/ingest.py src/hunter/facts.py tests/fixtures/feedback tests/test_feedback.py
git commit -s -m "feat: Customer feedback from a CSV or a connector, linked exactly, kept out of won-vs-lost

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 11: Forgetting a Slack channel or a source, previewed, and gone from the file

**Files:**
- Modify: `src/hunter/ingest.py` (a forgetting section before `# --- folders and records from an agent`)
- Modify: `src/hunter/actions.py` (two functions, `ACTIONS`)
- Create: `tests/test_forget.py`

**Spec:** §2 (forget in one previewed step; the text is gone from the file), §3 decisions (deletion through preview and run, as `forget_source`), §11 (the preview sentence), §13 (Deleting: steps 1 to 5), §15 (Forget).

**Interfaces:**
- Consumes: `approved_slack` (Task 5; it already drops a channel named in a `forget_source` result's `channel`), `clear_props`, `store.log`; `actions.run` (logs the `action` event with the result after `apply` returns).
- Produces (`ingest`): `FORGET_KINDS`; `forget_target(con, inputs) -> dict` (`channel` or `source` and `kind`, `ids`, `facts`, `listed`); `forget_sentence(con, inputs) -> tuple[str, str]` (target `slack:<channel>` or `source:<source>:<kind>`, the sentence); `forget(con, inputs) -> dict` (`channel` or `source` and `kind`, `records`, `interactions`, `roles_cleared`, `facts`, `file_rewritten`). Commits, then runs `VACUUM` and `PRAGMA wal_checkpoint(TRUNCATE)`.
- Produces (`actions`): action `forget_source`.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_forget.py`:

```python
import json
from pathlib import Path

import pytest

from hunter import actions, facts, ingest, store

EXPORT = Path(__file__).parent / "fixtures" / "slack_export"
FEEDBACK = Path(__file__).parent / "fixtures" / "feedback"


def run(con, inputs):
    shown = actions.preview(con, "forget_source", inputs=inputs)
    return shown, actions.run(con, shown["preview_id"], "chat")


def db_bytes() -> bytes:
    path = store.db_path()
    return b"".join(p.read_bytes() for p in (path, path.with_name("hunter.db-wal")) if p.exists())


@pytest.fixture
def loaded(crm):
    shown = actions.preview(crm, "set_slack_channels", inputs={"channels": ["ext-northwind", "ext-blueharbor", "deals"],
                                                                "team_domains": ["lanternfly.example"]})
    actions.run(crm, shown["preview_id"], "chat")
    ingest.import_path(crm, EXPORT)
    deals = crm.execute("SELECT o.id FROM object o JOIN source_record s ON s.id=json_extract(o.prop_source, '$.file')"
                        " WHERE s.source_id='C03/day/2026-01-05'").fetchone()["id"]
    facts.record(crm, deals, [{"type": "strategy", "value": "offered a pilot", "quote": "Northwind wants a pilot."}])
    return crm


def test_forgetting_a_channel_deletes_its_threads_and_facts_from_the_file(loaded):
    assert b"DEALS-SENTINEL-4c4c" in db_bytes()
    shown, done = run(loaded, {"channel": "deals"})
    assert shown["will_happen"] == (
        "Hunter will delete 1 thread from #deals and the 1 fact quoted from them, and take #deals off the channel list. "
        "This cannot be undone. The log keeps one line saying it happened, with these counts.")
    assert (done["records"], done["interactions"], done["facts"], done["file_rewritten"]) == (1, 1, 1, True)
    assert b"DEALS-SENTINEL-4c4c" not in db_bytes() and b"offered a pilot" not in db_bytes()
    assert [c["name"] for c in ingest.approved_slack(loaded)["channels"]] == ["ext-northwind", "ext-blueharbor"]
    [event] = loaded.execute("SELECT payload FROM event WHERE type='forget'").fetchall()
    assert json.loads(event["payload"]) == {"channel": "deals", "records": 1, "interactions": 1, "roles_cleared": 0, "facts": 1}
    assert b"Budget is approved for the pilot." in db_bytes()


def test_forgetting_clears_a_role_the_forgotten_text_set(loaded):
    thread = loaded.execute("SELECT o.id FROM object o JOIN source_record s ON s.id=json_extract(o.prop_source, '$.file')"
                            " WHERE s.source_id LIKE 'C01/1%'").fetchone()["id"]
    out = facts.record(loaded, thread, [{"type": "buyer_role", "value": "budget holder", "quote": "Budget is approved for the pilot.",
                                         "contact": "dana@northwind.example"}])
    assert out["role_set"] == ["dana@northwind.example"]
    assert run(loaded, {"channel": "ext-northwind"})[1]["roles_cleared"] == 1
    props = json.loads(loaded.execute("SELECT props FROM object WHERE key='dana@northwind.example'").fetchone()["props"])
    assert "role" not in props


def test_forgetting_feedback_by_source_and_kind(crm):
    ingest.import_path(crm, FEEDBACK / "tickets.csv")
    shown, done = run(crm, {"source": "feedback", "kind": "feedback"})
    assert shown["will_happen"].startswith("Hunter will delete 4 feedback records from feedback and the 0 facts quoted from them.")
    assert done["records"] == 4 and b"billed twice in January" not in db_bytes()
    assert crm.execute("SELECT COUNT(*) FROM object WHERE type='interaction'").fetchone()[0] == 0


@pytest.mark.parametrize("inputs, words", [
    ({"channel": "random"}, "Hunter holds nothing from #random"),
    ({"source": "zendesk", "kind": "feedback"}, "Hunter holds no feedback records from zendesk"),
    ({"source": "hubspot", "kind": "deal"}, "Give a Slack channel, or a source with kind")])
def test_forgetting_what_hunter_does_not_hold_is_refused(loaded, inputs, words):
    with pytest.raises(ValueError, match=words):
        actions.preview(loaded, "forget_source", inputs=inputs)


def test_an_object_that_reuses_a_forgotten_id_starts_unread(loaded):
    threads = [r["id"] for r in loaded.execute("SELECT id FROM object WHERE type='interaction'")]
    for thread in threads:
        facts.record(loaded, thread, [])
    run(loaded, {"source": "slack", "kind": "slack_thread"})
    ingest.import_path(loaded, FEEDBACK / "reviews.csv")
    reviews = [r["id"] for r in loaded.execute("SELECT id FROM object WHERE type='interaction'")]
    assert set(reviews) & set(threads)  # SQLite gave the new rows ids the forgotten threads had
    assert {r["id"] for r in facts.unread(loaded)} == set(reviews)
```

- [ ] **Step 2: Run them to make sure they fail**

Run: `uv run pytest -q tests/test_forget.py`
Expected: FAIL: `'forget_source' is not an action.`

- [ ] **Step 3: Write the implementation**

In `src/hunter/ingest.py`, replace:

```python
# --- folders and records from an agent ---------------------------------------------
```

with:

```python
# --- forgetting a source -------------------------------------------------------------------

FORGET_KINDS = {"slack_thread": "Slack threads", "feedback": "feedback records", "product_doc": "product docs"}
IN_LIST = "(SELECT value FROM json_each(?))"


def _plural(n: int, noun: str) -> str:
    return f"{n} {noun}" if n != 1 else f"1 {noun[:-1] if noun.endswith('s') else noun}"


def forget_target(con, inputs: dict) -> dict:
    """What forget_source would delete: a Slack channel by name, or every record of one kind from one source."""
    channel = str(inputs.get("channel") or "").strip().lstrip("#")
    if channel:
        ids = [r["id"] for r in con.execute(
            "SELECT id FROM source_record WHERE source='slack' AND kind='slack_thread' AND json_extract(payload, '$.channel')=?",
            (channel,))]
        listed = channel in {c["name"] for c in (approved_slack(con) or {}).get("channels", [])}
        if not ids and not listed:
            raise ValueError(f"Hunter holds nothing from #{channel}, and it is not on the channel list.")
        what = {"channel": channel}
    else:
        source, kind = str(inputs.get("source") or "").strip(), str(inputs.get("kind") or "").strip()
        if kind not in FORGET_KINDS:
            raise ValueError("Give a Slack channel, or a source with kind slack_thread, feedback or product_doc.")
        ids = [r["id"] for r in con.execute("SELECT id FROM source_record WHERE source=? AND kind=?", (source, kind))]
        if not ids:
            raise ValueError(f"Hunter holds no {FORGET_KINDS[kind]} from {source}.")
        what, listed = {"source": source, "kind": kind}, False
    facts = con.execute(f"SELECT COUNT(*) FROM fact WHERE source_record_id IN {IN_LIST}", (json.dumps(ids),)).fetchone()[0]
    return {**what, "ids": ids, "facts": facts, "listed": listed}


def forget_sentence(con, inputs: dict) -> tuple[str, str]:
    """(the action's target, the sentence the owner approves)."""
    t = forget_target(con, inputs)
    quoted = f"and the {_plural(t['facts'], 'facts')} quoted from them"
    if "channel" in t:
        target, sentence = f"slack:{t['channel']}", f"Hunter will delete {_plural(len(t['ids']), 'threads')} from #{t['channel']} {quoted}"
        sentence += f", and take #{t['channel']} off the channel list." if t["listed"] else "."
    else:
        target = f"source:{t['source']}:{t['kind']}"
        sentence = f"Hunter will delete {_plural(len(t['ids']), FORGET_KINDS[t['kind']])} from {t['source']} {quoted}."
    return target, sentence + " This cannot be undone. The log keeps one line saying it happened, with these counts."


def forget(con, inputs: dict) -> dict:
    """Delete a source's records, the interactions built from them, their links, every fact quoting them, and any
    contact role they set; log one forget event with the counts; then rewrite the file so the text is gone from it.

    Commits. A Slack channel also leaves the approved list, through the action event that ran this.
    """
    t = forget_target(con, inputs)
    ids = json.dumps(t["ids"])
    con.execute("PRAGMA secure_delete=ON")
    interactions = [r["id"] for r in con.execute(
        f"SELECT id FROM object WHERE type='interaction' AND json_extract(prop_source, '$.file') IN {IN_LIST}", (ids,))]
    roles = 0
    for row in con.execute("SELECT key, prop_source FROM object WHERE type='contact'").fetchall():
        if json.loads(row["prop_source"]).get("role") in t["ids"]:
            clear_props(con, "contact", row["key"], ["role"])
            roles += 1
    counts = {"records": len(t["ids"]), "interactions": len(interactions), "roles_cleared": roles}
    counts["facts"] = con.execute(f"DELETE FROM fact WHERE source_record_id IN {IN_LIST}", (ids,)).rowcount
    con.execute(f"DELETE FROM link WHERE source_record_id IN {IN_LIST} OR from_id IN {IN_LIST} OR to_id IN {IN_LIST}",
                (ids, json.dumps(interactions), json.dumps(interactions)))
    con.execute(f"DELETE FROM object WHERE id IN {IN_LIST}", (json.dumps(interactions),))
    con.execute(f"DELETE FROM source_record WHERE id IN {IN_LIST}", (ids,))
    for interaction in interactions:  # a later object that reuses the id starts unread
        log(con, "interaction_changed", "hunter", interaction_id=interaction)
    what = {k: t[k] for k in ("channel", "source", "kind") if k in t}
    log(con, "forget", "hunter", **what, **counts)
    con.commit()
    con.execute("VACUUM")  # no deleted text left in the file's free pages
    busy = con.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()[0]
    return {**what, **counts, "file_rewritten": busy == 0}


# --- folders and records from an agent ---------------------------------------------
```

In `src/hunter/actions.py`, replace:

```python
ACTIONS = {
```

with:

```python
def _forget_describe(con, target_id, inputs):
    return ingest.forget_sentence(con, inputs)


def _forget_apply(con, target_id, inputs, actor):
    return ingest.forget(con, inputs)


ACTIONS = {
```

In `src/hunter/actions.py`, replace:

```python
    "set_slack_channels": (_slack_describe, _slack_apply),
}
```

with:

```python
    "set_slack_channels": (_slack_describe, _slack_apply),
    "forget_source": (_forget_describe, _forget_apply),
}
```

- [ ] **Step 4: Run the tests and make sure they pass**

Run: `uv run pytest -q`
Expected: PASS. (Removing either the `VACUUM` line or the `interaction_changed` loop makes a test here fail: the sentinel stays in the file, or a reused id counts as read.)

- [ ] **Step 5: Commit**

```bash
git add src/hunter/ingest.py src/hunter/actions.py tests/test_forget.py
git commit -s -m "feat: forget_source deletes a channel or source, its facts and roles, and rewrites the file

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 12: The status, the tools' new parameters, and the transcripts guard

**Files:**
- Modify: `src/hunter/query.py` (import, `status`)
- Modify: `src/hunter/mcp_server.py` (`hunter_import`, `hunter_next_conversation`, and the docstrings of `hunter_record_facts`, `hunter_add_records`, `hunter_preview_action`)
- Modify: `src/hunter/ingest.py` (`NO_TRANSCRIPTS`, `import_records`)
- Modify: `tests/test_query.py`
- Create: `tests/test_mcp_sources.py`

**Spec:** §10 (every row; no tool added), §2 (twenty-one names), §15 (Tools: the new parameters reach their functions). The onboard ruling at the top of this plan (the transcripts guard).

**Interfaces:**
- Consumes: everything from Tasks 3 to 11; `facts.kind_of`; `ingest.approved_slack`.
- Produces: a test that no module in `src/hunter` imports a network library. `query.status(con)` gains `interactions` (`{kind: count}`), `product_docs` (`{product name: count}`), `slack_channels` (approved names, or null), and gaps `slack_threads_not_linked` and `feedback_not_linked` (counts); `conversations_not_linked` now lists conversations only. MCP: `hunter_import(path, kind="", product="", columns=None)`, `hunter_next_conversation(kind="")`. `ingest.NO_TRANSCRIPTS`; `import_records` refuses `conversation`, `transcript`, `interaction`, `call` and `email` with it. The tool list is unchanged.

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_query.py`:

```python


def test_status_counts_interactions_by_kind_and_the_new_gaps(crm, tmp_path):
    from pathlib import Path

    from hunter import actions, ingest

    fixtures = Path(__file__).parent / "fixtures"
    shown = actions.preview(crm, "set_slack_channels", inputs={"channels": ["ext-northwind", "deals"]})
    actions.run(crm, shown["preview_id"], "chat")
    ingest.import_path(crm, fixtures / "slack_export")
    ingest.import_path(crm, fixtures / "product_docs", kind="product_doc", product="Route Planner")
    ingest.import_path(crm, fixtures / "feedback" / "tickets.csv")
    status = query.status(crm)
    assert status["interactions"] == {"slack_thread": 3, "product_doc": 3, "feedback": 4}
    assert status["product_docs"] == {"Fleet Tracker": 1, "Route Planner": 2}
    assert status["slack_channels"] == ["ext-northwind", "deals"]
    assert (status["gaps"]["slack_threads_not_linked"], status["gaps"]["feedback_not_linked"]) == (1, 2)
    assert status["gaps"]["conversations_not_linked"] == []
    assert status["gaps"]["conversations_not_read"] == 3 + 4
```

Create `tests/test_mcp_sources.py`:

```python
"""The new sources reach their functions through the existing tools. No tool is added."""

from pathlib import Path

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from hunter import mcp_server

FIXTURES = Path(__file__).parent / "fixtures"


def test_hunter_import_takes_product_docs_and_columns(crm):
    docs = mcp_server.hunter_import(str(FIXTURES / "product_docs"), kind="product_doc", product="Route Planner")
    assert docs["product_docs"]["files"] == 3
    nps = mcp_server.hunter_import(str(FIXTURES / "feedback" / "nps.csv"),
                                   columns={"score": "How likely are you to recommend Lanternfly?", "text": "Why?"})
    assert nps["imported"][0]["kind"] == "feedback"


def test_slack_goes_through_the_preview_and_the_records_tool(crm):
    shown = mcp_server.hunter_preview_action("set_slack_channels", inputs={"channels": [{"name": "ext-northwind"}]})
    mcp_server.hunter_run_action(shown["preview_id"])
    record = {"channel": "ext-northwind", "channel_id": "C01", "ts": "1767600000.000100", "text": "Is the pilot still on?",
              "author_email": "dana@northwind.example"}
    out = mcp_server.hunter_add_records("slack_message", [record], "slack-connector")
    assert (out["source"], out["threads"], out["total_from_this_source"]) == ("slack", 1, 1)
    nxt = mcp_server.hunter_next_conversation(kind="slack_thread")
    assert nxt["kind"] == "slack_thread"
    saved = mcp_server.hunter_record_facts(nxt["interaction_id"], [
        {"type": "buyer_role", "value": "project owner", "quote": "Is the pilot still on?", "contact": "dana@northwind.example"}])
    assert saved["role_set"] == ["dana@northwind.example"]
    gone = mcp_server.hunter_preview_action("forget_source", inputs={"channel": "ext-northwind"})
    assert mcp_server.hunter_run_action(gone["preview_id"])["records"] == 1


def test_transcripts_as_records_are_refused_with_the_way_that_works(crm):
    with pytest.raises(ToolError, match="download them as .md or .txt files"):
        mcp_server.hunter_add_records("conversation", [{"id": "1", "text": "hello"}], "gong")


def test_the_tool_descriptions_name_the_new_kinds_and_actions():
    say = lambda fn: " ".join(fn.__doc__.split())
    for word in ("slack_message", "product_doc", "feedback"):
        assert word in say(mcp_server.hunter_add_records)
    for word in ("set_slack_channels", "forget_source", "team_domains"):
        assert word in say(mcp_server.hunter_preview_action)
    assert "columns" in say(mcp_server.hunter_import) and "slack_thread" in say(mcp_server.hunter_next_conversation)


def test_no_module_in_src_hunter_imports_a_network_library():
    import ast

    banned = ("socket", "ssl", "http", "httpx", "requests", "urllib.request", "aiohttp", "ftplib", "smtplib")
    found = []
    for path in sorted(Path(mcp_server.__file__).parent.glob("*.py")):
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [node.module or ""]
            else:
                continue
            found += [f"{path.name}: {n}" for n in names if any(n == b or n.startswith(b + ".") for b in banned)]
    assert found == []
```

(The tool functions open the workspace through `store.connect()`, which reads the `HUNTER_HOME` the `con` fixture set, so they see the `crm` fixture's data.)

- [ ] **Step 2: Run them to make sure they fail**

Run: `uv run pytest -q tests/test_query.py tests/test_mcp_sources.py`
Expected: FAIL: `KeyError: 'interactions'`; `hunter_import() got an unexpected keyword argument 'product'`; `hunter_next_conversation() got an unexpected keyword argument 'kind'`; the transcripts refusal says `kind must be one of`; the docstrings lack the new words. `test_no_module_in_src_hunter_imports_a_network_library` already passes: spec §15 assumes a no-network check exists, and none did, so this one guards the new code from here on.

- [ ] **Step 3: Write the implementation**

In `src/hunter/query.py`, replace:

```python
from . import checks, facts, store
```

with:

```python
from . import checks, facts, ingest, store
```

In `src/hunter/query.py` (`status`), replace:

```python
    unlinked = [r["name"] for r in con.execute(
        "SELECT name FROM object WHERE type='interaction' AND id NOT IN"
        " (SELECT from_id FROM link WHERE type IN ('interaction_deal', 'interaction_account')) ORDER BY id"
    )]
```

with:

```python
    kinds: dict[str, int] = {}
    unlinked, not_linked = [], {"slack_thread": 0, "feedback": 0}
    linked = {r["from_id"] for r in con.execute(
        "SELECT from_id FROM link WHERE type IN ('interaction_deal', 'interaction_account', 'interaction_contact')")}
    to_deal_or_account = {r["from_id"] for r in con.execute(
        "SELECT from_id FROM link WHERE type IN ('interaction_deal', 'interaction_account')")}
    for r in con.execute("SELECT * FROM object WHERE type='interaction' ORDER BY id"):
        kind = facts.kind_of(r)
        kinds[kind] = kinds.get(kind, 0) + 1
        if kind == "conversation" and r["id"] not in to_deal_or_account:
            unlinked.append(r["name"])
        elif kind == "slack_thread" and r["id"] not in to_deal_or_account:
            not_linked["slack_thread"] += 1
        elif kind == "feedback" and r["id"] not in linked:
            not_linked["feedback"] += 1
    docs = {r["name"]: r["n"] for r in con.execute(
        "SELECT p.name, COUNT(*) n FROM link l JOIN object p ON p.id=l.to_id JOIN object d ON d.id=l.from_id"
        " WHERE l.type='interaction_product' AND d.key LIKE 'product_doc:%' GROUP BY p.name ORDER BY p.name")}
    approved = ingest.approved_slack(con)
```

In `src/hunter/query.py` (`status`), replace:

```python
        "conversations_not_linked": unlinked,
```

with:

```python
        "conversations_not_linked": unlinked,
        "slack_threads_not_linked": not_linked["slack_thread"],
        "feedback_not_linked": not_linked["feedback"],
```

In `src/hunter/query.py` (`status`), replace:

```python
        "facts": {r["status"]: r["n"] for r in con.execute("SELECT status, COUNT(*) n FROM fact GROUP BY status")},
        "sources": sources,
```

with:

```python
        "facts": {r["status"]: r["n"] for r in con.execute("SELECT status, COUNT(*) n FROM fact GROUP BY status")},
        "interactions": kinds,
        "product_docs": docs,
        "slack_channels": [c["name"] for c in approved["channels"]] if approved else None,
        "sources": sources,
```

In `src/hunter/ingest.py`, replace:

```python
STORED_AS = {"slack_message": "slack_thread"}  # the source record kind a record kind is kept under
```

with:

```python
STORED_AS = {"slack_message": "slack_thread"}  # the source record kind a record kind is kept under
NO_TRANSCRIPTS = ("Hunter does not take conversations or transcripts as records. Ask the person to download them "
                  "as .md or .txt files into one folder, then import that folder with hunter_import.")
```

In `src/hunter/ingest.py` (`import_records`), replace:

```python
    if kind not in RECORD_KINDS:
        raise ValueError(f"kind must be one of: {', '.join(RECORD_KINDS)}.")
```

with:

```python
    if kind in ("conversation", "transcript", "interaction", "call", "email"):
        raise ValueError(NO_TRANSCRIPTS)
    if kind not in RECORD_KINDS:
        raise ValueError(f"kind must be one of: {', '.join(RECORD_KINDS)}.")
```

In `src/hunter/mcp_server.py`, replace:

```python
@tool
def hunter_import(path: str, kind: str = "") -> dict:
    """Import a CSV export, or a folder of CSV exports and conversation files (.md, .txt).

    Safe to repeat: unchanged rows are skipped. Set kind to deal, account or contact only when a
    single CSV cannot be recognised on its own.
    """
    with closing(store.connect()) as con:
        return ingest.import_path(con, path, kind or None)
```

with:

```python
@tool
def hunter_import(path: str, kind: str = "", product: str = "", columns: dict | None = None) -> dict:
    """Import a CSV export; a folder of CSV exports and conversation files (.md, .txt); a Slack export (its .zip or
    folder, after set_slack_channels); or the company's own product docs.

    Safe to repeat: unchanged rows are skipped. Set kind to deal, account, contact or feedback only when a single
    CSV cannot be recognised on its own, or to product_doc for .md, .txt and .html docs, with product naming what
    they are about. columns maps Hunter's names to one CSV's headers when they cannot be told, for example
    {"score": "How likely are you to recommend us?", "text": "Why?"}.
    """
    with closing(store.connect()) as con:
        return ingest.import_path(con, path, kind or None, product or None, columns or None)
```

In `src/hunter/mcp_server.py`, replace:

```python
@tool
def hunter_next_conversation() -> dict:
    """The next unread conversation: its text, what it is about, the fact types, and the vocabulary already in use."""
    with closing(store.connect()) as con:
        return fact_store.next_conversation(con)
```

with:

```python
@tool
def hunter_next_conversation(kind: str = "") -> dict:
    """The next unread conversation: its text, what it is about, the fact types, and the vocabulary already in use.

    kind (conversation, slack_thread or feedback) reads that kind only, to read one kind first. Product docs are
    never handed out.
    """
    with closing(store.connect()) as con:
        return fact_store.next_conversation(con, kind or None)
```

In `src/hunter/mcp_server.py` (`hunter_record_facts`), replace:

```python
    """Record what a conversation said. Each fact is {"type", "value", "quote"}.

    The quote must be copied word for word from the conversation, or the fact is refused. Reuse a value
    from the vocabulary when one fits. Send an empty list when the conversation holds nothing to record.
    """
```

with:

```python
    """Record what a conversation said. Each fact is {"type", "value", "quote"}.

    The quote must be copied word for word from the conversation, or the fact is refused. In a Slack thread it
    must sit inside one message, and every type but strategy must quote a buyer's message. A buyer_role fact may
    add "contact" (an email address) to set that contact's role. Reuse a value from the vocabulary when one fits.
    Send an empty list when the conversation holds nothing to record.
    """
```

In `src/hunter/mcp_server.py` (`hunter_add_records`), replace:

```python
    """Add records you pulled from a connector the person has plugged in, such as a CRM.

    kind is deal, account or contact. source names where they came from, such as hubspot. Send at most 200
    records per call, with the source's own field names and each record's own id. The result gives the running
    total Hunter holds for that source: compare it with the source's own count before going on.
    """
```

with:

```python
    """Add records you pulled from a connector the person has plugged in, such as a CRM, Slack or a help desk.

    kind is deal, account or contact; slack_message (channel, channel_id, ts, thread_ts, text, author_email,
    channel_type; approved channels only, never direct messages); product_doc (id, title, text, product, date);
    or feedback (each with its own id). Transcripts are not taken as records: import them as files. source names
    where they came from, such as hubspot. Send at most 200 records per call, with the source's own field names
    and each record's own id. The result gives the running total Hunter holds for that source: compare it with
    the source's own count before going on.
    """
```

In `src/hunter/mcp_server.py` (`hunter_preview_action`), replace:

```python
    decline_check_change (target_id: the suggestion). Show will_happen to the person before running it."""
```

with:

```python
    decline_check_change (target_id: the suggestion), set_slack_channels (inputs: channels, each a name with an
    optional account, deal and since; team_domains, the owner's own email domains) and forget_source (inputs:
    channel, or source and kind). Show will_happen to the person before running it."""
```

- [ ] **Step 4: Run the tests and make sure they pass**

Run: `uv run pytest -q`
Expected: PASS, including `tests/test_mcp.py`, whose list of twenty-one tool names is unchanged.

- [ ] **Step 5: Commit**

```bash
git add src/hunter/query.py src/hunter/mcp_server.py src/hunter/ingest.py tests/test_query.py tests/test_mcp_sources.py
git commit -s -m "feat: The tools take the new sources and kinds, and the status counts interactions by kind

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 13: The guides, the skills, the changelog and the benchmark

**Files:**
- Modify: `docs/connecting-your-data.md`, `docs/tools.md`, `docs/facts-and-quotes.md`, `docs/patterns-and-statistics.md`, `docs/privacy-and-data.md`, `docs/how-it-works.md`, `docs/roadmap.md`, `docs/known-issues.md`, `CHANGELOG.md`, `AGENTS.md`
- Modify: `skills/hunter-onboard/SKILL.md`, `skills/hunter-read-calls/SKILL.md`, `skills/hunter-analyze/SKILL.md`

**Spec:** §16 (every item but the README and the website, which are Task 14), §13 (the privacy guide's Slack section, word for word where quoted below), §18 (the risks the guides state). AGENTS.md: docs follow the code, every relative link resolves, no claim that cannot be checked.

**Interfaces:**
- Consumes: the parameters, result keys, actions, refusal sentences and limits of Tasks 1 to 12. Copy each tool's wording from its docstring in `src/hunter/mcp_server.py`.
- Produces: docs only. No tool count is written anywhere in this task (the parallel prediction branch changes it; the merge reconciles).

- [ ] **Step 1: Find every place the change touches**

Run:

```bash
grep -rn -i "six fact types\|six types\|there are six\|call recorder\|four object types\|five link types\|slack, product docs and customer feedback\|deal\`, \`account\` or \`contact\`\|kind (\`deal\`" --include=*.md . | grep -v "docs/superpowers/\|docs/research/\|\.venv\|node_modules"
```

Expected: lines in the files listed above and in `README.md`. The steps below bring each one in line; `README.md` is Task 14.

- [ ] **Step 2: `docs/connecting-your-data.md`**

- After the table at the top, add: "Slack, your product docs and customer feedback come in the same two ways: a file or folder Claude points `hunter_import` at, or records Claude passes from a connector you added to Claude. See [Slack](#slack), [Product docs](#product-docs) and [Customer feedback](#customer-feedback)."
- In "How Hunter tells what a CSV holds", replace the numbered list with: (1) a feedback text column together with a score, a subject, or a ticket, response or review id, and no close date or stage column other than `Status`, means **feedback**; (2) otherwise a stage column or a close date column means **deals**; (3) otherwise, if any column name ends with `?`, the file is a survey and is listed with its columns; (4) otherwise an email column means **contacts**; (5) otherwise a domain, industry or name column means **accounts**. Then: "If none of those match, the file is listed under `not_imported` with its column names, and nothing is guessed. Tell Claude what the file holds and it imports it again with `kind` set to `deal`, `account`, `contact` or `feedback`, or with `columns` naming which column is which."
- In the **Deals** table add `| product | Product, Product Name, Products |`, and under the table: "A product column makes a product for each name (several in one cell are split on `;`) and links the deal to it. Products become something you can group deals by." In the **Contacts** table add `| role | Role, Contact Role, Buying Role |`.
- In "Records from a connector": change "such as HubSpot or a call recorder" to "such as HubSpot, Slack or a help desk"; change the kind bullet to "Each call names the kind (`deal`, `account`, `contact`, `slack_message`, `product_doc` or `feedback`) and the source, such as `hubspot`."; add the bullet "Call and meeting transcripts are not taken as records. Download them from the call recorder as `.md` or `.txt` files into one folder and import the folder."
- Add three sections before "## Sellbird":
  - `## Slack`: name the channels first (the `set_slack_channels` preview, its fields `name`, `account`, `deal`, `since` and `team_domains`, and the example sentence from Global Constraints); route 1, the export (`hunter_import` on the `.zip` or its folder; only the named channels are opened; direct messages and group direct messages never are, even if named; `users.json` is read in memory to match authors to contacts, and nothing from it is stored; exports on some Slack plans hold public channels only, so private channels then come through the connector); route 2, the connector (`hunter_add_records` with kind `slack_message` and the fields `channel`, `channel_id`, `ts`, `thread_ts`, `text`, `author_email`, `channel_type`; a message from a direct message or an unnamed channel is refused and counted under `refused_channel`; any other field is dropped); threads (a thread with its replies is one conversation; a channel's messages outside threads on one day, UTC, are one; an edited message replaces the old text and makes the thread unread again); speaker labels, with the two-line example from spec §6 (a contact Hunter holds: name and their company's domain; someone at a known company's domain: "someone at <domain>"; anyone else, and anyone at your own domains: "person 1", "person 2" within that thread); linking, the four steps in order, that a step finding two stops the search and the thread is counted as ambiguous, and that naming a channel's `deal` is the one way Slack can count against a deal's outcome; the cap (300 messages or 30,000 characters; `cut_at`; `threads_cut`); the result's counts.
  - `## Product docs`: `hunter_import` with kind `product_doc` and `product`; `.md`, `.txt`, `.html` and `.htm`, in the folder and its subfolders, hidden folders left out; a `product:`, `title:` or `date:` line at the top of a `.md` or `.txt` file; HTML stored as text with scripts, styles and navigation removed; a PDF or other file listed with "Hunter does not read PDFs. Ask Claude to pass this file's text."; a file over 2 MB listed; records with `id`, `title`, `text`, `product` and `date`; "A product doc is your own text. It is linked only to its product, it is never handed to Claude to read for buyer facts, and nothing in it counts in your win and loss patterns."
  - `## Customer feedback`: the synonym table from spec §8 (`id`, `text`, `subject`, `score`, `feedback_type`, `date`, `email`, the company's name, the company's domain, `product`), `columns` with the spec's NPS example, what is stored (subject and text; score, type and date; the email used to link and not stored; other columns dropped and named under `columns_not_kept`; a row with no text kept for its score and never read), linking (contact by email, then domain unless free mail, then company name, and the product), identity (a row's own id, else a hash of its date, email or company and text, under a short hash of the file's headers; a tool that changes its columns brings rows in again, and the result counts new rows), and that feedback facts sit on the company and never in won-vs-lost patterns.
- In "After loading", add two rows to the gaps table: `| Slack threads not linked | No rule matched exactly one company | Name the channel's account or deal in the channel list |` and `| Feedback not linked | No contact, domain or company name matched | Import the contacts or companies first, then the feedback again |`.

- [ ] **Step 3: `docs/tools.md`**

Change only these sections (a parallel branch edits others):

- `hunter_status`: in the `gaps` row add `slack_threads_not_linked` and `feedback_not_linked` (counts) and say `conversations_not_linked` lists conversations only; add rows `interactions` (interactions by kind), `product_docs` (docs per product) and `slack_channels` (the approved channel names, or null).
- `hunter_import`: the first sentence becomes the tool's docstring's first sentence; `kind` becomes "`deal`, `account`, `contact` or `feedback` for a single CSV that cannot be recognised on its own, or `product_doc`"; add rows `product` ("The product the docs are about. Only with kind `product_doc`") and `columns` ("For one CSV: Hunter's name for each column, such as `{"score": "How likely are you to recommend us?", "text": "Why?"}`. Wins over the recognised names"); in the returns, add `slack` (the Slack counts) and `product_docs` (`files`, `new_or_changed`, `by_product`), add `columns_not_kept`, `linked`, `unlinked` and `no_text` for a feedback CSV, and say `not_imported` entries carry `headers`.
- `hunter_add_records`: `kind` becomes the six kinds, with the fields of `slack_message` and `product_doc` and "feedback records each need their own id"; add "A transcript is refused: import transcripts as files." and that for `slack_message` the source is always `slack`.
- `hunter_next_conversation`: add the parameter `kind` (`conversation`, `slack_thread` or `feedback`), the result keys `kind` and `rule` (Slack threads), `other_kinds_remaining`, and "A product doc, and feedback with no text, are never handed out."
- `hunter_record_facts`: add `contact` on a `buyer_role` fact, the Slack rule (the quote sits inside one message; every type but `strategy` quotes a buyer's message), the product doc refusal, and the result keys `role_set` and `role_not_set`.
- `hunter_preview_action` and `hunter_run_action`: add `set_slack_channels` (inputs `channels`, each with `name` and optional `account`, `deal`, `since`; `team_domains`) and `forget_source` (inputs `channel`, or `source` with `kind` `slack_thread`, `feedback` or `product_doc`; its result `records`, `interactions`, `facts`, `roles_cleared`, `file_rewritten`).

- [ ] **Step 4: The other guides**

- `docs/facts-and-quotes.md`: "There are six types." becomes "There are nine types.", with three rows added to the table: `buying_signal` (Something the buyer said that shows intent or timing), `feature_request` (Something the buyer asked the product to do), `strategy` (What the seller did that the buyer responded to, quoted from the conversation). Add `## In a Slack thread` after "What the check does not do": the speaker labels; the quote must sit inside one message; every type but `strategy` must quote a buyer's message, or it is refused with the sentence in Global Constraints. Add `## Product docs`: "Hunter refuses every fact on a product doc: 'A product doc is your own text, not a buyer's. Hunter does not store buyer facts from it.'" In "Where a fact attaches", add: a Slack thread's facts go to its deal, else its account, else a contact who wrote in it; feedback's go to its company, else its contact, never a deal. Add `## Roles`: a `buyer_role` fact may carry `contact`, an email address; if that contact is linked to the conversation, its deal or its company, their `role` is set, with the conversation as its source; a role from an import is never overwritten; otherwise the fact is stored and `role_not_set` says why.
- `docs/patterns-and-statistics.md`: in "What can be compared", add the bullet "the products the deal is for, from a product column (the dimension `product`);". Add `## Which text counts` after it: buyer evidence is conversations, Slack threads and feedback, fixed in the code, not in `ontology.toml`; product docs never count, and a fact that reaches one by any path is left out of every count; a Slack thread counts against a deal only when its channel names that deal; feedback never reaches won-vs-lost patterns, because it comes from customers, nearly all of them won deals, so every feature request would look like it "wins more" by construction; feedback facts show on the company and in the tallies under "not a deal".
- `docs/privacy-and-data.md`: in "What Hunter reads", add rows for a Slack export (only the named channels; `users.json` in memory, nothing from it stored; a zip is read in place, never extracted), Slack messages Claude passes (only the named channels; any field but the seven named is dropped), product docs (the text; the HTML is not kept) and feedback (only the mapped columns). Add `## Slack` before "What is stored about people", with spec §13's "Stored" and "Never stored" lists as bullets, and this paragraph word for word: "Reading a thread or a ticket sends its text into the chat, like any conversation. If a channel must not reach a model provider, do not name it." Add `## Forgetting a source`: preview `forget_source` with a channel, or a source and kind; it deletes the records, the conversations built from them, their links, every fact quoting them and any role they set, logs one line with the counts, and rewrites the database file so the deleted text is not left in it; "Copies outside Hunter, such as a backup or the export zip itself, are yours to delete." In "The event log", add "the channel list you approved, and one line for each forget".
- `docs/how-it-works.md`: "four object types: account, contact, deal and interaction (a call, meeting, email or note)" becomes "five object types: account, contact, deal, product and interaction (a call, meeting, email, note, Slack thread, product doc or piece of feedback). Each interaction has a kind: conversation, slack_thread, product_doc or feedback."; "Five link types" becomes "Eight link types"; in "What happens when you plug data in", add a step: "Slack threads, product docs and feedback become interactions of their own kind, linked only to companies, contacts, deals and products Hunter already holds."; in "What happens when Claude reads a conversation", "the six fact types" becomes "the nine fact types", and add "Product docs are never handed out."
- `docs/roadmap.md`: delete "- Slack, product docs and customer feedback as sources." from "Not built", and add under "Built, not yet tried by anyone": "- **Slack, product docs and customer feedback as sources.** Tested on an invented Slack export, invented feedback files and invented docs; not yet run on a real workspace."
- `docs/known-issues.md`: under "## Importing", add:
  - "**A Slack author with no email in either route is 'person N'.** No buyer fact can come from their messages. The import result counts buyer-side messages, so a zero shows at once. Cold email: no."
  - "**'person N' numbers restart when a later import carries only part of a thread.** New unknown authors are numbered after the highest number already stored, so one person can get two numbers in one thread. Cold email: no."
  - "**Slack's export layout is not a published format.** Hunter reads the layout it was tested on and lists any day file it cannot read under `not_imported`. Cold email: no."
  - "**A feedback row with no id whose text is edited comes in as a new row.** The result counts new rows, so a jump is visible. Cold email: no."
  - "**A contacts CSV with both a text-like column (Comments, Description) and a Title or Subject column is read as feedback.** Import it with `kind` set to `contact`. Cold email: no."

- [ ] **Step 5: The skills**

In `skills/hunter-onboard/SKILL.md`, replace:

```markdown
   - **A connector they have already added to Claude** (HubSpot, a call recorder, anything).
     Pull the records with that connector's own tools and pass them to `hunter_add_records`,
     at most 200 per call, keeping each record's own field names and id. After the last
     batch, compare `total_from_this_source` with the count the connector reports, and tell
     the person if they differ. For more than about 2,000 records, suggest an export file.
```

with:

```markdown
   - **A connector they have already added to Claude** (HubSpot, a CRM, a help desk).
     Pull the records with that connector's own tools and pass them to `hunter_add_records`,
     at most 200 per call, keeping each record's own field names and id. After the last
     batch, compare `total_from_this_source` with the count the connector reports, and tell
     the person if they differ. For more than about 2,000 records, suggest an export file.
   - **Call recordings.** Hunter takes transcripts as files, not as connector records. Ask the
     person to download them from their call recorder as `.md` or `.txt` files into one folder,
     then call `hunter_import` with that folder.
   - **Slack.** Ask which channels to import, and their own email domains. Say that Hunter
     never imports direct messages. Preview `set_slack_channels` with `hunter_preview_action`,
     show its sentence, and run it only after a clear yes. Then call `hunter_import` on the
     export (the `.zip` or its folder), or pass messages from their Slack connector with
     `hunter_add_records`, kind `slack_message`, from those channels only. If a channel is
     about one deal, name it as that channel's `deal`: only then can what was said there count
     against that deal's outcome.
   - **Product docs.** Call `hunter_import` with the folder, `kind` `product_doc` and `product`
     set to what the docs are about. For a PDF it lists, read the PDF yourself and pass its text
     with `hunter_add_records`, kind `product_doc`. Say that docs never count as what a buyer said.
   - **Customer feedback.** Call `hunter_import` on the CSV. If it comes back under
     `not_imported` with its `headers`, ask the person which column holds the score and which
     the text, then import it again with `columns`, such as
     `{"score": "How likely are you to recommend us?", "text": "Why?"}`. From a help desk or
     survey connector, pass records with kind `feedback`, each with its own id.
```

In `skills/hunter-read-calls/SKILL.md`:

- Replace "1. Call `hunter_next_conversation`." with "1. Call `hunter_next_conversation`. To read one kind first, pass `kind`: `slack_thread`, `feedback` or `conversation`."
- After the `buyer_role` bullet, add three bullets: "`buying_signal`: something they said that shows intent or timing;", "`feature_request`: something they asked the product to do;", "`strategy`: what the seller did that the buyer responded to, quoted from the seller's own line;" and change "Record only what the **buyer** said or clearly meant:" to "Record only what the **buyer** said or clearly meant, and, for `strategy` only, what the seller did:".
- Add after step 4: "In a Slack thread each line starts with its speaker. Copy a quote from inside one message. Every type but `strategy` must quote a line from a named contact or from 'someone at' a company; a 'person N' line can back only a `strategy`. When you know whose role a `buyer_role` is, add `\"contact\"`, their email address."
- Change the rule "A rep's statement is not a buyer's fact." to "A rep's statement is not a buyer's fact. It can be a `strategy`, if the buyer responded to it."

In `skills/hunter-analyze/SKILL.md`, after the bullet "Fields under `one_sided` (such as a lost reason) are tallies, not comparisons.", add: "- Slack threads linked only to a company, and all customer feedback, are not in won-vs-lost patterns: feedback comes from customers, so counting it would make every request look like it wins. Their facts show on each company with `hunter_get`, and in the report's tallies under \"not a deal\". Product docs never count."

- [ ] **Step 6: CHANGELOG and AGENTS**

In `CHANGELOG.md`, under `## [Unreleased]` → `### Added`, add as the first bullets:

```markdown
- Slack, product docs and customer feedback as sources (sub-project 4). Slack from a workspace
  export or the owner's own Slack connector, from the channels the owner approves in a preview
  and no others; direct messages are never imported. Threads carry speaker labels, link exactly to
  companies and deals Hunter holds, and are cut at 300 messages or 30,000 characters. Product docs
  from `.md`, `.txt` and `.html` files or text Claude passes, linked to a product and never counted
  as buyer evidence. Feedback from a CSV (with `columns` for survey headers) or a connector, linked
  by contact, domain or company name, and kept out of won-vs-lost patterns.
- The product object, three fact types (`buying_signal`, `feature_request`, `strategy`), a `role`
  on contacts, and the actions `set_slack_channels` and `forget_source`. `forget_source` deletes a
  channel's or source's text and facts and rewrites the database file.
```

Under `### Changed`, add as the first bullets:

```markdown
- A deal's product column becomes products the deal links to, and the dimension `product`, instead
  of a free-text property.
- A single CSV Hunter cannot recognise is listed under `not_imported` with its column names, instead
  of stopping the import, so Claude can ask which column is which.
- A fact is counted only when its source is a conversation, a Slack thread or feedback. The
  benchmark's numbers did not move.
```

In `AGENTS.md`, replace:

```markdown
- `tests/` has one file per module. Run `uv run pytest -q`.
```

with:

```markdown
- `tests/` has one file per module, one per new source (`test_slack`, `test_feedback`, `test_product_docs`,
  `test_forget`), and invented fixtures under `tests/fixtures/`. Run `uv run pytest -q`.
```

- [ ] **Step 7: Check the links, the claims and the benchmark**

Run:

```bash
grep -rn -i "production ready\|enterprise grade\|palantir" --include=*.md docs README.md skills | grep -v "docs/superpowers/\|docs/research/"
uv run pytest -q
uv run --project outreach pytest -q outreach/tests
BASE=$(git log --format=%H --grep='Nine fact types, the product object' -1)~1
git worktree add "${TMPDIR:-/tmp}/hunter-before" "$BASE"
(cd "${TMPDIR:-/tmp}/hunter-before" && uv run python bench/run.py --seeds 20) > "${TMPDIR:-/tmp}/bench-before.txt"
uv run python bench/run.py --seeds 20 > "${TMPDIR:-/tmp}/bench-after.txt"
diff "${TMPDIR:-/tmp}/bench-before.txt" "${TMPDIR:-/tmp}/bench-after.txt" && echo "benchmark unchanged"
git worktree remove "${TMPDIR:-/tmp}/hunter-before"
```

Expected: the first command prints nothing; both suites pass; `benchmark unchanged`. (The fence leaves the benchmark alone because it has no product docs or feedback.) Click through every new relative link in the changed guides: `#slack`, `#product-docs` and `#customer-feedback` must resolve to the new headings. Report the benchmark's numbers as printed in the task's summary; `bench/RESULTS.md` and the README's benchmark section do not change.

- [ ] **Step 8: Commit**

```bash
git add docs/connecting-your-data.md docs/tools.md docs/facts-and-quotes.md docs/patterns-and-statistics.md \
  docs/privacy-and-data.md docs/how-it-works.md docs/roadmap.md docs/known-issues.md CHANGELOG.md AGENTS.md \
  skills/hunter-onboard/SKILL.md skills/hunter-read-calls/SKILL.md skills/hunter-analyze/SKILL.md
git commit -s -m "docs: Slack, product docs and feedback in the guides and skills; transcripts come in as files

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 14: The marketing gate: the README and the website

Run this task only after Tasks 1 to 13 are committed and both suites pass: the sources move out of "not built" only once they are built.

**Files:**
- Modify: `README.md`
- Modify (separate repository): `/Users/avibedi/Desktop/hunter/website/index.html`, `/Users/avibedi/Desktop/hunter/website/src/styles/sections.css`

**Spec:** §3 ruling "Marketing", §16 (the README; the website, published only with the owner's go-ahead). The website never names Sellbird or Palantir. No push, in either repository.

**Interfaces:**
- Consumes: the guides' headings from Task 13 (`docs/connecting-your-data.md#slack`).
- Produces: README and website wording only.

- [ ] **Step 1: The README**

In `README.md`, replace:

```markdown
| Revenue Ontology | **Plug in what you have** | CSV exports, call and email transcripts, records from a connector you already added to Claude, or Sellbird on the same computer. Importing the same file twice changes nothing. | [Connecting your data](docs/connecting-your-data.md) |
| Revenue Ontology | **Read the conversations** | Claude reads each call or thread and records what the buyer said: objections, buying reasons, pains, competitors, decision criteria and buyer roles. Hunter refuses any fact whose quote is not in the source, word for word. | [Facts and quotes](docs/facts-and-quotes.md) |
```

with:

```markdown
| Revenue Ontology | **Plug in what you have** | CSV exports, call and email transcripts, the Slack channels you name (never direct messages), your product docs, customer feedback, records from a connector you already added to Claude, or Sellbird on the same computer. Importing the same file twice changes nothing. | [Connecting your data](docs/connecting-your-data.md) |
| Revenue Ontology | **Read the conversations** | Claude reads each call, email thread, Slack thread and piece of feedback and records what the buyer said: objections, buying reasons, pains, competitors, decision criteria, buyer roles, buying signals and feature requests, and the seller's moves the buyer responded to. Hunter refuses any fact whose quote is not in the source, word for word. Your product docs are kept apart and never count as what a buyer said. | [Facts and quotes](docs/facts-and-quotes.md) |
```

In `README.md`, replace:

```markdown
| A connector you already added to Claude, such as HubSpot | Claude pulls the records and passes them to Hunter. The brain holds no keys. | Hundreds of records |
```

with:

```markdown
| A connector you already added to Claude, such as HubSpot | Claude pulls the records and passes them to Hunter. The brain holds no keys. | Hundreds of records |
| Slack, product docs and customer feedback | You name the Slack channels first. Then Claude imports the export, the docs folder or the feedback file, or passes records from your Slack or help desk connector | What buyers say outside calls and email, and what you sell. See [Slack](docs/connecting-your-data.md#slack) |
```

In `README.md`, replace the four tool rows:

```markdown
| `hunter_import` | Imports a CSV export, or a folder of exports and conversation files. Safe to repeat. |
| `hunter_add_records` | Takes records Claude pulled from a connector, at most 200 per call. |
```

with:

```markdown
| `hunter_import` | Imports a CSV export, a folder of exports and conversation files, a Slack export, product docs or a feedback file. Safe to repeat. |
| `hunter_add_records` | Takes records Claude pulled from a connector (a CRM, Slack, a help desk) or doc text it read, at most 200 per call. |
```

and:

```markdown
| `hunter_next_conversation` | Hands Claude the next unread conversation, the fact types and the vocabulary already in use. |
| `hunter_record_facts` | Stores what the buyer said. A fact whose quote is not in the text is refused. |
```

with:

```markdown
| `hunter_next_conversation` | Hands Claude the next unread conversation, Slack thread or piece of feedback, the fact types and the vocabulary already in use. Never a product doc. |
| `hunter_record_facts` | Stores what the buyer said. A fact whose quote is not in the text is refused, and in Slack a buyer fact must quote a buyer's own message. |
```

In `README.md`, under "## Not built yet", delete the line:

```markdown
- Slack, product docs and customer feedback as sources.
```

In `README.md`, in the documentation table, replace `Export files, transcripts and connector records; every column name Hunter recognises` with `Export files, transcripts, Slack, product docs, feedback and connector records; every column name Hunter recognises`, and `The six fact types, the quote check, the vocabulary, and correcting a fact` with `The nine fact types, the quote check, the Slack rule, and correcting a fact`.

Run: `grep -n -i "six fact\|slack, product docs and customer feedback as sources" README.md`
Expected: nothing.

- [ ] **Step 2: Commit the README**

```bash
git add README.md
git commit -s -m "docs: Slack, product docs and customer feedback join the Revenue Ontology layer in the README

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

- [ ] **Step 3: The website's branch**

Run:

```bash
cd /Users/avibedi/Desktop/hunter/website
git status --short
git switch revenue-engine 2>/dev/null || git switch -c revenue-engine
```

Expected: a clean tree before the switch (if it is not, stop and ask the owner), then on `revenue-engine`. If the branch already existed, an earlier change (such as the GTM plan's) may already have taken an item out of "Coming next"; the steps below remove one more item, whatever the count is.

- [ ] **Step 4: The Ontology layer row**

In `/Users/avibedi/Desktop/hunter/website/index.html`, replace:

```html
<span class="row__title">Revenue Ontology. CRM exports, call and email transcripts, and won and lost outcomes go into one store of accounts, contacts, deals and conversations.</span>
```

with:

```html
<span class="row__title">Revenue Ontology. CRM exports, call and email transcripts, the Slack channels you name, your product docs, customer feedback, and won and lost outcomes go into one store of accounts, contacts, deals, products and conversations.</span>
```

- [ ] **Step 5: "Coming next" loses "More sources"**

In `/Users/avibedi/Desktop/hunter/website/index.html`:

- Delete the list item whose name is "More sources":

```html
            <li class="loop__step" data-blade="3"><!--svg:mark--><span class="loop__name display">More sources</span><span class="state state--plain">Slack, product docs and customer feedback</span></li>
```

  (its `data-blade` number may differ if an earlier change renumbered the list).
- Renumber `data-blade` on the items left so they run 1, 2, … in order, with no gap. `src/styles/sections.css` styles blades 1 to 4 by number, so a gap would draw the wrong blade.
- In the lede ("The three layers above are built. These four come next. None of them is built yet, and none has a date."), lower the count word by one to match the items left: "four" becomes "three", or "three" becomes "two". If one item is left, write "This one comes next. It is not built yet, and has no date."

In `/Users/avibedi/Desktop/hunter/website/src/styles/sections.css`, in the comment "Coming next: the heading and the list of four", change the count word to the same number.

- [ ] **Step 6: Check the site**

Run:

```bash
cd /Users/avibedi/Desktop/hunter/website
grep -n -i "sellbird\|palantir\|production ready\|enterprise grade" index.html src -r
grep -n "More sources\|data-blade" index.html
npm run build
```

Expected: the first command prints nothing; "More sources" is gone and the `data-blade` numbers run from 1 with no gap; the build finishes with no TypeScript error. Open `dist/index.html` (or `npm run preview`) and look at the Ontology row and the "Coming next" list: the count in the lede matches the items shown.

- [ ] **Step 7: Commit the website (no push)**

```bash
cd /Users/avibedi/Desktop/hunter/website
git add index.html src/styles/sections.css
git commit -s -m "docs: Slack, product docs and customer feedback move from Coming next into the Ontology layer

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

Tell the owner the website commit is on `revenue-engine`, unpushed, and published only with their go-ahead.

---

## Self-review

**Spec coverage.** §2: loading each source (Tasks 3, 6, 8, 10), counts (Tasks 6–8, 10), the quote check and nine types (Tasks 1, 9), byte-for-byte patterns (Task 4), DMs never stored on the file's bytes (Task 8), forget in one previewed step (Task 11), twenty-one names (Task 12, `tests/test_mcp.py` untouched), suite and benchmark (Task 13), docs (Tasks 13–14). §3 rulings: product object and links (Tasks 1–2), fact types (Task 1), roles (Tasks 2, 9), quote rule (Task 9), Slack routes (Tasks 6, 8), named channels and no DMs (Tasks 5, 6, 8), thread interactions and exact linking (Tasks 6–7), text only (Tasks 6, 8), product docs (Task 3), feedback (Task 10), pattern safety (Tasks 3, 4, 10), MCP (Task 12), marketing (Task 14); the decisions: `interaction_contact` (Tasks 1, 7, 10), channel and day grouping (Task 6), channel names not free text (Task 7), the Slack buyer rule (Task 9), channel-to-deal (Tasks 5, 7), never creating (Tasks 7, 10), mapped columns only (Task 10), `forget_source` (Task 11). §4 rules: Global Constraints. §5: Tasks 1–4. §6: Tasks 5–9. §7: Task 3. §8: Task 10. §9: Tasks 3, 4, 9, 10. §10: Task 12. §12: Tasks 3, 6, 8, 10. §13: Tasks 6, 8, 10, 11. §14: every row has a test (Tasks 3, 6, 8, 9, 10, 11). §15: the fixtures and tests named there (Tasks 3, 4, 6–11, 12); "no network": the spec assumed an existing check, and none existed, so Task 12 adds one that fails if any module in `src/hunter` imports a network library. §16: Tasks 13–14. §17: nothing out of scope is built; the onboard gap is closed in the skill, with a guard in code (Rulings). §18: the guides state the risks (Task 13).

**Placeholder scan.** No step says "add appropriate", "similar to" or "TBD". Code steps show the code; doc steps give the sentences that carry a rule or a number, and say what each section covers.

**Type consistency.** `put_interaction(con, kind, source, source_id, title, text, payload, props) -> (int, int, bool)` is used the same way in Tasks 1, 3, 6 and 10. `approved_slack(con) -> dict | None` with `channels` and `team_domains` in Tasks 5–8, 11, 12. `kind_of(row)` and `readable(row)` from Task 3 are used in Tasks 4, 9, 10, 12. `import_path(con, path, kind=None, product=None, columns=None)` grows in Tasks 3, 8 and 10 and is called that way in Task 12. `RECORD_KINDS` grows from four (Task 3) to five (Task 6) to six (Task 10). Result keys (`linked`, `unlinked`, `ambiguous`, `threads_cut`, `refused_channel`, `columns_not_kept`, `role_set`, `role_not_set`, `file_rewritten`) match between code, tests and the docs task.

**Review Focus.** Each of its five lines has a test in its owning task (Tasks 10, 10, 11, 6, 7). Checked and left out of the five: a folder with both a Slack `channels.json` and CSVs (it is a Slack export; covered by detection), a product doc moved to another product (its old link is replaced in `add_product_doc`), and an edited message arriving through the connector after the export (Task 8's test).

**Tried.** Tasks 1 to 12 were applied, in order and exactly as written, to a fresh copy of `revenue-engine` at `2081f1a` with the GTM docs on top; the suite passed at every task boundary (280, 283, 291, 292, 302, 314, 323, 331, 338, 349, 356 and 362 tests), the outreach suite passed (447), and `bench/run.py --seeds 20` printed the same output before and after.
