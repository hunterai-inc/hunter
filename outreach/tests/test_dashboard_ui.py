"""The visual system: tokens (dark from the visual spec, light from the same scale), the icon sprite, the components
and the shell, run in node against the stand-in DOM. Skipped without node where it needs node."""

import importlib.util
import re

import pytest
from dashboard_js import ALL_PAGES, NODE, WEB, WS, home_answer, real_answers, render_page, render_shell, run_scripts

needs_node = pytest.mark.skipif(not NODE, reason="node is not installed")
ROOT = WEB.parents[3]
ICON_NAMED = re.compile(r"""(?:icon|trailing)\s*[:(]\s*'([a-z0-9-]+)'""")
SPEC_DARK = {
    "--bg-app": "#1E1C1A", "--bg-sunken": "#232120", "--bg-bar": "#292726", "--bg-raised": "#2E2C28",
    "--bg-hover": "#343230", "--bg-active-nav": "#2E2C28", "--bg-button": "#46423E", "--bg-button-hover": "#4F4B47",
    "--bg-chip": "#3A3835", "--bg-kbd": "#232120", "--bg-track": "#46423E", "--bg-toggle-off": "#5C5852",
    "--bg-scrim": "rgb(12 11 10 / 0.6)", "--line": "#3A3836", "--line-soft": "#343230", "--line-strong": "#575350",
    "--line-input": "#4F4D49", "--line-divider": "#3A3836", "--text-1": "#F5F3F0", "--text-2": "#B5B1AD",
    "--text-3": "#9D9996", "--text-4": "#8E8A85", "--icon": "#85817C", "--icon-hover": "#B5B1AD",
    "--accent": "#4882CE", "--accent-text": "#6E9BD8", "--accent-tint": "#2D3038", "--accent-tint-line": "#354051",
    "--accent-strong": "#3D74BF", "--dot-green": "#3FCF6B", "--dot-amber": "#FBBD0A", "--dot-red": "#F04A50",
    "--dot-blue": "#4BA3FF", "--dot-violet": "#C27DFF", "--dot-grey": "#8E8981",
    "--home": "#F5D90A", "--home-tile": "#343127", "--home-line": "#484435", "--home-nav": "#3A352B",
    "--outbound": "#3D8BF2", "--outbound-tile": "#2B2C30", "--outbound-line": "#3A4250", "--outbound-nav": "#363A3F",
    "--sequences": "#6E70F5", "--sequences-tile": "#2C2B30", "--sequences-line": "#3E3D52",
    "--sequences-nav": "#37363B", "--accounts": "#E6559A", "--accounts-tile": "#37292B",
    "--accounts-line": "#55343F", "--accounts-nav": "#453236", "--people": "#2DBFA5", "--people-tile": "#29302D",
    "--people-line": "#344A44", "--people-nav": "#2F3A36", "--opportunities": "#F08A3C",
    "--opportunities-tile": "#362D26", "--opportunities-line": "#54402F", "--opportunities-nav": "#42352B",
    "--setup": "#B5B1AD", "--setup-tile": "#302E2C", "--setup-line": "#45423F", "--setup-nav": "#3A3836",
}


def themes():
    css = (WEB / "tokens.css").read_text()
    parse = lambda block: dict((k, v.strip()) for k, v in re.findall(r"(--[a-z0-9-]+)\s*:\s*([^;]+);", block))
    dark = re.search(r':root,\s*\[data-theme="dark"\]\s*\{(.*?)\n\}', css, re.S).group(1)
    light = re.search(r'\[data-theme="light"\]\s*\{(.*?)\n\}', css, re.S).group(1)
    return parse(dark), parse(light)


def luminance(hex_colour: str) -> float:
    channels = [int(hex_colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def contrast(a: str, b: str) -> float:
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def test_the_dark_tokens_are_the_visual_spec_s_and_the_light_theme_defines_every_one():
    dark, light = themes()
    for name, value in SPEC_DARK.items():
        assert dark.get(name) == value, name
    assert set(dark) == set(light), set(dark) ^ set(light)


def test_text_stays_readable_in_both_themes():
    for theme in themes():
        assert contrast(theme["--text-3"], theme["--bg-raised"]) >= 4.5
        assert contrast(theme["--text-2"], theme["--bg-sunken"]) >= 4.5
        assert contrast(theme["--text-1"], theme["--bg-app"]) >= 7
        assert contrast(theme["--amber-text"], theme["--bg-app"]) >= 4.5   # "Demo — invented data"
        assert contrast(theme["--icon"], theme["--bg-bar"]) >= 3   # non-text icons


def test_placeholders_clear_4_5_to_1_in_the_light_theme_and_3_to_1_in_the_dark_one():
    # Chosen: light --text-4 carries meaning (the Search label and its kbd hint), so it gets the full 4.5; the dark
    # value is the visual spec's and stays at the 3:1 that placeholders need.
    dark, light = themes()
    for bg in ("--bg-bar", "--bg-raised"):
        assert contrast(light["--text-4"], light[bg]) >= 4.5, bg
        assert contrast(dark["--text-4"], dark[bg]) >= 3, bg


def test_the_panel_edge_is_one_hairline_not_a_border_plus_a_ring():
    for theme in themes():
        assert "0 0 0 1px" not in theme["--shadow-panel"]
    css = (WEB / "app.css").read_text()
    assert re.search(r"\.panel \{[^}]*border: 1px solid", css)


def test_the_brand_row_is_not_lifted_above_the_page_header():
    brand = re.search(r"^\.brand \{([^}]*)\}", (WEB / "app.css").read_text(), re.M).group(1)
    assert "margin-top" not in brand


def test_the_sprite_holds_the_icons_the_dashboard_names_and_its_licence_ships():
    spec = importlib.util.spec_from_file_location("dashboard_sprite", ROOT / "scripts" / "dashboard_sprite.py")
    sprite_script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sprite_script)
    svg = (WEB / "icons.svg").read_text()
    ids = set(re.findall(r'<symbol id="([a-z0-9-]+)"', svg))
    icons = {i[2:] for i in ids if i.startswith("i-")}
    assert {"hunter-mark", "hunter-word"} <= ids and icons == set(sprite_script.ICONS)
    sources = "\n".join(p.read_text() for p in sorted(WEB.glob("*.js"))) + (WEB / "index.html").read_text()
    named = set(ICON_NAMED.findall(sources)) | set(re.findall(r"#i-([a-z0-9-]+)", sources))
    assert named <= icons, named - icons
    assert "lucide-react 0.453.0" in svg[:300] and "ISC" in svg[:300]
    assert "ISC" in (WEB / "icons-LICENSE.txt").read_text()
    assert "Lucide" in (WEB.parents[2] / "NOTICE").read_text()


def test_the_sidebar_has_the_seven_pages_and_nothing_hunter_does_not_have():
    html = (WEB / "index.html").read_text()
    items = re.findall(r'<a class="nav-item" id="nav-[a-z]+" href="(#[^"]+)" data-page="([a-z]+)"', html)
    assert [page for _, page in items] == ["home", "outbound", "sequences", "accounts", "people", "opportunities", "setup"]
    for word in ("Chat", "Automations", "Meetings", "Templates", "Add widget"):
        assert word not in html, word
    for piece in ("<!--hunter:sprite-->", 'id="open-palette"', 'id="kbd-mod"', 'id="collapse"', 'id="bell"',
                  'id="page-tile"', 'id="page-icon"', 'id="page-actions"', 'id="page-bar"', 'id="toasts"'):
        assert piece in html, piece


def test_no_file_names_the_product_the_look_was_measured_from():
    files = list(WEB.glob("*.js")) + list(WEB.glob("*.css")) + [WEB / "index.html"]
    word = "".join(chr(c) for c in (114, 111, 120))   # built from character codes: this file never spells it either
    for path in files:
        assert not re.search(r"\b" + word + r"\b", path.read_text(), re.I), path.name


@needs_node
def test_a_bar_over_nothing_draws_a_bare_track_and_says_so():
    got = run_scripts("""
      const bar = js('segBar')([{ label: 'Sent today', count: 0, dot: 'blue' }], 0, { title: 'Sent today' });
      const some = js('segBar')([{ label: 'Interested', count: 3, dot: 'green' }, { label: 'Opted out', count: 1, dot: 'violet' }], 40);
      return { parts: bar.childNodes.length, label: bar.getAttribute('aria-label'),
               grow: some.childNodes.map(n => n.style.props['flex-grow']),
               titles: some.childNodes.map(n => n.getAttribute('title')) };""")
    assert got["parts"] == 0 and got["label"] == "Sent today. Sent today: 0 of 0."
    assert got["grow"] == ["3", "1", "36"] and got["titles"][:2] == ["Interested: 3 of 40", "Opted out: 1 of 40"]


@needs_node
def test_avatars_show_a_letter_or_a_question_mark_never_markup():
    got = run_scripts("""
      const a = n => js('avatar')(n).getAttribute('data-initial');
      return [a('Lakeview Dental'), a('  émile'), a('<img src=x>'), a(''), a(null), a('42 Dental')];""")
    assert got == ["L", "É", "?", "?", "?", "4"]


@needs_node
def test_need_chips_use_the_five_labels_verbatim_with_their_dots():
    got = run_scripts("""
      const c = t => { const el = js('needChip')(t === null ? null : { tier: t }); return [el.textContent, el.firstChild.className]; };
      return ['strong', 'some', 'none', 'unchecked', 'met', null].map(c);""")
    assert got == [["Strong need evidence", "dot dot-green"], ["Some need evidence", "dot dot-blue"],
                   ["No need evidence found", "dot dot-grey"], ["Not checked enough", "dot dot-hollow"],
                   ["Need may already be met", "dot dot-amber"], ["Not checked enough", "dot dot-hollow"]]


def test_the_five_need_tier_labels_live_in_ui_js_only_and_match_the_api():
    from hunter_outreach.dashboard import api

    ui = (WEB / "ui.js").read_text()
    for key, label in api.TIER_LABELS.items():
        assert f"{key}: '{label}'" in ui, key
        for path in WEB.glob("*.js"):
            if path.name != "ui.js":
                assert label not in path.read_text(), (path.name, label)


@needs_node
def test_tables_show_a_dash_for_missing_values_and_the_total_in_the_first_header():
    got = run_scripts("""
      const t = js('table')([{ label: 'Company', key: 'name' }, { label: 'State', key: 'state' }, { label: 'Sent', key: 'sent', num: true }],
        [{ name: 'Lakeview Dental', state: null, sent: 0 }], { total: 220, numbers: true });
      return { th: t.all('th').map(x => x.textContent), td: t.all('td').map(x => x.textContent) };""")
    assert got["th"] == ["Row", "Company (220)", "Sent"]   # State is empty in every row: it says nothing, so it is left out
    assert got["td"] == ["1", "Lakeview Dental", "0"]
    kept = run_scripts("""
      const t = js('table')([{ label: 'Company', key: 'name' }, { label: 'State', key: 'state' }, { label: 'City', key: 'city' }],
        [{ name: 'Lakeview Dental', state: null, city: 'Leeds' }, { name: 'Harbor', state: 'lead', city: null }]);
      return t.all('td').map(x => x.textContent);""")
    assert kept == ["Lakeview Dental", "—", "Leeds", "Harbor", "lead", "—"]


@needs_node
def test_the_shell_draws_the_page_header_and_the_workspace():
    seen = render_shell({"/api/home": home_answer(workspace={"name": "demo", "demo": True, "label": "Demo — invented data"},
                                                  workspace_label="Sam Rivera")},
                        after="document.body.appendChild(document.createTextNode('TILE=' + document.getElementById('page-tile').getAttribute('data-page') + ' ICON=' + document.getElementById('page-icon').getAttribute('href') + ' WS=' + document.getElementById('ws-name').textContent + ' NOTE=' + document.getElementById('ws-note').textContent + ' AV=' + document.getElementById('ws-avatar').textContent));")
    assert seen["title"] == "Home"
    assert "TILE=home ICON=#i-house WS=Sam Rivera NOTE=Demo — invented data AV=SR" in seen["toasts"]


@needs_node
def test_the_sidebar_collapses_to_the_rail_and_remembers_it_only_where_it_can():
    after = ("document.getElementById('collapse').click(); document.body.appendChild(document.createTextNode("
             "'RAIL=' + document.getElementById('shell').classList.contains('rail') + ' KEPT=' + storage.items['hunter.sidebar']));")
    kept = render_shell({"/api/home": home_answer()}, after=after)
    assert "RAIL=true KEPT=rail" in kept["toasts"]
    sandboxed = render_shell({"/api/home": home_answer()}, before="storage.throws = true;", after=after)
    assert "RAIL=true KEPT=undefined" in sandboxed["toasts"]


@needs_node
def test_command_k_opens_the_palette_with_the_pages_and_finds_companies():
    accounts = {"workspace": WS, "leads": [{"account_id": 7, "name": "Lakeview Dental", "domain": "lakeview.example",
                                            "need": {"tier": "strong"}}],
                "counts": {}, "tier_counts": {}, "total": 1, "offset": 0, "limit": 8, "need_set": True,
                "need_signals": 3, "need_met_signals": 0, "fits": [], "tiers": []}
    answers = {"/api/home": home_answer(), "/api/accounts": accounts}
    opened = render_shell(answers, after="docSays('keydown', { key: 'k', metaKey: true });")
    for word in ("Pages", "Home", "Outbound", "Sequences", "Accounts", "People", "Opportunities", "Setup"):
        assert word in opened["toasts"], word
    typed = render_shell(answers, after="""docSays('keydown', { key: 'k', ctrlKey: true });
      const input = document.body.find(e => e.tagName === 'INPUT' && e.className === 'palette-input');
      input.value = 'Lake'; input.dispatch('input'); await settle(260);""")
    assert "Companies" in typed["toasts"] and "Lakeview Dental" in typed["toasts"]
    assert "Strong need evidence" in typed["toasts"]
    assert ["fetch", "/api/accounts?q=Lake&limit=8", "GET", None] in typed["calls"]


@needs_node
async def test_every_icon_a_page_draws_is_in_the_sprite(con, tmp_path):
    answers, account = await real_answers(con, tmp_path)
    ids = set(re.findall(r'<symbol id="([a-z0-9-]+)"', (WEB / "icons.svg").read_text()))
    drawn = set()
    for page, parts in ALL_PAGES:
        drawn |= set(render_page(page, [str(account) if p == "ACCOUNT" else p for p in parts], answers)["icons"])
    assert {i.lstrip("#") for i in drawn} <= ids, {i.lstrip("#") for i in drawn} - ids


@needs_node
def test_the_view_that_cannot_reach_hunter_has_its_own_look_and_one_way_on():
    got = run_scripts("""
      const v = js('unreachableView')();
      return { cls: v.className, buttons: v.all('button').map(b => b.textContent), text: v.textContent };""")
    assert "unreachable" in got["cls"].split()
    assert got["buttons"] == ["Try again", "Ask Claude to open it in the browser pane"]
    assert "This view cannot reach Hunter here" in got["text"]


def test_route_changes_are_announced_by_one_small_status_line_not_by_the_whole_page():
    html = (WEB / "index.html").read_text()
    assert 'id="page"' in html and "aria-live" not in re.search(r'<div[^>]*id="page"[^>]*>', html).group(0)
    status = re.search(r'<[a-z]+[^>]*id="route-status"[^>]*>', html).group(0)
    assert 'role="status"' in status and "visually-hidden" in status and 'aria-live="polite"' in status
    assert re.search(r"\.visually-hidden \{[^}]*clip", (WEB / "app.css").read_text())
    assert "role: 'alert'" not in (WEB / "app.js").read_text()


@needs_node
def test_the_status_line_says_the_new_page_title_only():
    seen = render_shell({"/api/home": home_answer()},
                        after="document.body.appendChild(document.createTextNode('STATUS=' + document.getElementById('route-status').textContent + ';'));")
    assert "STATUS=Home;" in seen["toasts"]


@needs_node
def test_the_collapse_button_keeps_its_title_label_and_icon_in_step_where_the_choice_is_kept_and_where_not():
    after = ("const b = document.getElementById('collapse'); const say = k => document.body.appendChild(document.createTextNode(k + '=' + [b.getAttribute('title'), b.getAttribute('aria-label'), document.getElementById('collapse-icon').getAttribute('href')].join('|') + ';'));"
             "say('A'); b.click(); say('B'); b.click(); say('C');")
    for before in ("", "storage.throws = true;"):
        got = render_shell({"/api/home": home_answer()}, before=before, after=after)["toasts"]
        assert "A=Collapse sidebar|Collapse sidebar|#i-panel-left;" in got, before
        assert "B=Expand sidebar|Expand sidebar|#i-panel-left-open;" in got, before
        assert "C=Collapse sidebar|Collapse sidebar|#i-panel-left;" in got, before


@needs_node
def test_command_k_again_while_the_palette_is_open_does_not_open_a_second_one():
    got = render_shell({"/api/home": home_answer()}, after="""docSays('keydown', { key: 'k', metaKey: true });
      docSays('keydown', { key: 'k', ctrlKey: true });
      const n = document.body.childNodes.filter(c => c.tagName === 'DIALOG').length;
      document.body.appendChild(document.createTextNode('DIALOGS=' + n + ';'));""")
    assert "DIALOGS=1;" in got["toasts"]


@needs_node
def test_the_palette_names_its_active_row_says_no_match_correctly_and_drops_stale_companies():
    accounts = {"workspace": WS, "leads": [{"account_id": 7, "name": "Lakeview Dental", "domain": "lakeview.example",
                                            "need": {"tier": "strong"}}],
                "counts": {}, "tier_counts": {}, "total": 1, "offset": 0, "limit": 8, "need_set": True,
                "need_signals": 3, "need_met_signals": 0, "fits": [], "tiers": []}
    got = render_shell({"/api/home": home_answer(), "/api/accounts": accounts}, after="""docSays('keydown', { key: 'k', metaKey: true });
      const input = document.body.find(e => e.tagName === 'INPUT' && e.className === 'palette-input');
      const out = [];
      const act = () => { const a = input.getAttribute('aria-activedescendant'); const row = a && document.body.find(e => e.getAttribute && e.getAttribute('id') === a);
        return [a, row && row.getAttribute('aria-selected')]; };
      out.push(act());
      input.dispatch('keydown', { key: 'ArrowDown' });
      out.push(act());
      input.value = 'Lake'; input.dispatch('input'); await settle(260);
      out.push(document.body.textContent.includes('Lakeview Dental'));
      input.value = 'Lakex'; input.dispatch('input');
      out.push(document.body.textContent.includes('Lakeview Dental'));
      input.value = 'zzzz'; input.dispatch('input'); await settle(5);
      out.push(document.body.textContent);
      document.body.appendChild(document.createTextNode('PAL=' + JSON.stringify(out) + 'END'));""")
    pal = json_of(got["toasts"], "PAL=")
    assert pal[0][0] and pal[0][1] == "true" and pal[1][0] != pal[0][0] and pal[1][1] == "true"
    assert pal[2] is True and pal[3] is False   # the old company is gone the moment the query changes
    assert "No page or company matches “zzzz”" not in pal[4] and "No match for “zzzz”" not in pal[4]   # still looking
    assert "Searching" in pal[4]


def json_of(text, key):
    import json

    return json.loads(text.split(key, 1)[1].split("]END", 1)[0] + "]")


@needs_node
def test_the_palette_says_no_match_only_after_the_search_came_back_empty():
    empty = {"workspace": WS, "leads": [], "counts": {}, "tier_counts": {}, "total": 0, "offset": 0, "limit": 8,
             "need_set": True, "need_signals": 0, "need_met_signals": 0, "fits": [], "tiers": []}
    got = render_shell({"/api/home": home_answer(), "/api/accounts": empty}, after="""docSays('keydown', { key: 'k', metaKey: true });
      const input = document.body.find(e => e.tagName === 'INPUT' && e.className === 'palette-input');
      input.value = 'zzzz'; input.dispatch('input'); await settle(260);""")
    assert "No match for “zzzz”" in got["toasts"] and "No company matches" not in got["toasts"]


def test_the_shell_looks_its_nav_items_up_by_id():
    app = (WEB / "app.js").read_text()
    assert "querySelectorAll" not in app and "querySelector(" not in app
    html = (WEB / "index.html").read_text()
    for page in ("home", "outbound", "sequences", "accounts", "people", "opportunities", "setup"):
        assert f'id="nav-{page}"' in html, page


@needs_node
def test_the_active_page_is_marked_on_its_nav_item_alone():
    got = render_shell({"/api/home": home_answer()}, after="""const say = id => document.getElementById(id).getAttribute('aria-current');
      document.body.appendChild(document.createTextNode('NAV=' + [say('nav-home'), say('nav-outbound'), say('nav-setup')].join('|') + ';'));""")
    assert "NAV=page||;" in got["toasts"]


def test_the_old_helpers_are_gone_and_every_icon_in_the_sprite_is_used():
    ui = (WEB / "ui.js").read_text()
    for name in ("widget", "empty", "tag", "tierTag", "fitTag", "stat", "rowsList", "row"):
        assert f"function {name}(" not in ui, name
    icons = {i[2:] for i in re.findall(r'<symbol id="(i-[a-z0-9-]+)"', (WEB / "icons.svg").read_text())}
    sources = "\n".join(p.read_text() for p in sorted(WEB.glob("*.js"))) + (WEB / "index.html").read_text()
    for name in sorted(icons):
        assert f"'{name}'" in sources or f"#i-{name}" in sources, f"{name} is in the sprite but nothing uses it"


def test_the_legacy_wrapper_and_its_styles_are_gone():
    assert "legacy" not in (WEB / "app.js").read_text()
    assert ".legacy" not in (WEB / "app.css").read_text()


@needs_node
async def test_another_page_or_tab_opens_at_its_top_and_a_reload_keeps_the_place(con, tmp_path):
    answers, _ = await real_answers(con, tmp_path)
    after = """const page = document.getElementById('page');
      const say = w => document.body.appendChild(document.createTextNode(w + '=' + page.scrollTop + ';'));
      page.scrollTop = 400; await js('route()'); say('SAME');
      window.location.hash = '#setup/needs'; await js('route()'); say('TAB');
      page.scrollTop = 400; window.location.hash = '#home'; await js('route()'); say('PAGE');"""
    seen = render_shell(answers, before="window.location.hash = '#setup/sending';", after=after)
    assert "SAME=400;" in seen["toasts"] and "TAB=0;" in seen["toasts"] and "PAGE=0;" in seen["toasts"]
