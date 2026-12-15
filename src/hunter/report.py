"""The win/loss report: one self-contained HTML page and a plain-text version of the same numbers."""

from __future__ import annotations

import json
from html import escape as e
from pathlib import Path

from . import analyze, query, store

MARK = (
    '<svg viewBox="38 768 396 396" width="26" height="26" aria-hidden="true">'
    '<polygon points="236,768 368,768 236,900 104,900"/><polygon points="302,834 434,966 434,1098 302,966"/>'
    '<polygon points="236,1031 368,1031 236,1163 104,1163"/><polygon points="38,834 170,966 170,1098 38,966"/></svg>'
)
CSS = """
:root{--paper:#F7F6F4;--ink:#0B0B0B;--soft:#6B6862;--line:#DEDBD5;--fill:#0B0B0B;--rest:#C9C5BD}
*{box-sizing:border-box}
body{margin:0;background:var(--paper);color:var(--ink);font:16px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI",Helvetica,Arial,sans-serif}
main{max-width:860px;margin:0 auto;padding:40px 24px 80px}
h1,h2{font-family:"Iowan Old Style","Palatino Linotype",Palatino,Georgia,serif;font-weight:500;letter-spacing:-.01em}
h1{font-size:clamp(34px,6vw,54px);line-height:1.05;margin:56px 0 12px}
h2{font-size:26px;margin:64px 0 8px;padding-top:24px;border-top:1px solid var(--line)}
.brand{display:flex;align-items:center;gap:10px;font-weight:700;letter-spacing:.08em}
.soft{color:var(--soft)} .small{font-size:14px}
.banner{display:inline-block;border:1px solid var(--ink);padding:4px 10px;font-size:13px;margin-top:8px}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:24px;margin-top:32px}
.stat b{display:block;font:500 40px/1.1 "Iowan Old Style","Palatino Linotype",Palatino,Georgia,serif}
.pattern{padding:20px 0;border-bottom:1px solid var(--line)}
.tag{font-size:12px;text-transform:uppercase;letter-spacing:.08em;border:1px solid var(--ink);padding:2px 8px}
.tag.strong{background:var(--ink);color:var(--paper)}
.bars{display:grid;grid-template-columns:110px 1fr 48px;gap:6px 12px;align-items:center;font-size:14px;margin-top:10px}
.bar{height:10px;background:var(--line)} .bar i{display:block;height:100%;background:var(--fill)} .bar.rest i{background:var(--rest)}
table{width:100%;border-collapse:collapse;margin-top:12px} th,td{text-align:left;padding:8px 8px 8px 0;border-bottom:1px solid var(--line)}
th{font-size:12px;text-transform:uppercase;letter-spacing:.08em;color:var(--soft);font-weight:600}
details{margin:6px 0 14px} summary{cursor:pointer;font-size:14px;color:var(--soft)}
blockquote{margin:10px 0;padding-left:14px;border-left:2px solid var(--ink)} blockquote small{display:block;color:var(--soft)}
td.n,th.n{text-align:right;width:1%;white-space:nowrap}
@media (max-width:600px){main{padding:24px 16px 64px} th,td{padding:6px 6px 6px 0} th.n{letter-spacing:0}}
footer{margin-top:72px;padding-top:24px;border-top:1px solid var(--line);color:var(--soft);font-size:14px}
"""


def build(con) -> dict:
    """Everything the report shows, as plain data."""
    status = query.status(con)
    closed_dates = sorted(d["close_date"] for d in analyze.deals(con) if d["outcome"] != "open" and d["close_date"])
    return {
        "generated": store.now(),
        "synthetic": status["demo"],
        "status": status,
        "analysis": analyze.patterns(con),
        "facts": analyze.fact_tallies(con),
        "date_range": [closed_dates[0], closed_dates[-1]] if closed_dates else None,
    }


def pct(rate: float | None) -> str:
    return "no rate" if rate is None else f"{round(rate * 100)}%"


def label(name: str) -> str:
    return name.replace("_", " ")


def sentence(p: dict) -> str:
    return (
        f"{p['value']} ({label(p['dimension'])}) {p['direction']}: {p['won']} of {p['n']} won ({pct(p['win_rate'])}), "
        f"against {p['rest_won']} of {p['rest_won'] + p['rest_lost']} elsewhere ({pct(p['rest_win_rate'])})."
    )


def tested_line(a: dict) -> str:
    return (
        f"{a['tested']} comparisons tested; {a['no_clear_difference']} showed no clear difference; "
        f"{len(a['insufficient'])} groups had fewer than {analyze.MIN_N} closed deals."
    )


def gap_lines(status: dict) -> list[str]:
    gaps, lines = status["gaps"], []
    if gaps["conversations_not_read"]:
        lines.append(f"{gaps['conversations_not_read']} conversations have not been read yet.")
    if gaps["conversations_not_linked"]:
        names = ", ".join(gaps["conversations_not_linked"][:5])
        lines.append(
            f"{len(gaps['conversations_not_linked'])} conversations are not linked to a deal or account ({names}). "
            "Tell your assistant which deal each one belongs to, and it can link them."
        )
    if gaps["deals_without_account"]:
        lines.append(f"{gaps['deals_without_account']} deals have no account.")
    if gaps["possible_duplicate_accounts"]:
        names = ", ".join(str(d.get("name")) for d in gaps["possible_duplicate_accounts"][:5])
        lines.append(f"{len(gaps['possible_duplicate_accounts'])} account names appear under more than one domain ({names}).")
    if gaps["rows_skipped_on_import"]:
        lines.append(f"{gaps['rows_skipped_on_import']} rows were skipped on import because they had no id, email or name.")
    return lines or ["No gaps found."]


FOOTNOTE = (
    "Counts come from the imported records. Patterns compare closed deals only, using Fisher's exact test with a "
    "correction for the number of comparisons. A pattern is a difference in counts, not a cause."
)
SYNTHETIC = "Synthetic sample data. Facts were pre-extracted for the demo."


def by_source_line(a: dict) -> str:
    """Where the closed deals came from, when more than one source counted: the headline mixes them otherwise."""
    counts = a.get("counted_by_source") or {}
    if len(counts) < 2:
        return ""
    return "Counted by source: " + ", ".join(f"{source} {n}" for source, n in counts.items()) + "."


def render_text(data: dict) -> str:
    a = data["analysis"]
    lines = ["HUNTER WIN/LOSS REPORT", f"Generated {data['generated']}"]
    if data["synthetic"]:
        lines.append(SYNTHETIC)
    lines += ["", f"Closed deals: {a['closed']} ({a['won']} won, {a['lost']} lost). Win rate: {pct(a['win_rate'])}. "
                  f"Open deals, not counted: {a['open']}."]
    if by_source_line(a):
        lines.append(by_source_line(a))
    if a.get("note"):
        lines.append(a["note"])
    lines += ["", "WHAT SEPARATES WON FROM LOST"]
    lines += [f"- [{p['label']}] {sentence(p)}" for p in a["patterns"]] or ["- No pattern passed the test."]
    lines.append(tested_line(a))
    for kind, tallies in data["facts"].items():
        lines += ["", label(kind).upper()]
        lines += [f"- {t['value']}: in {t['lost']} lost deals, {t['won']} won, {t['open']} open"
                  + (f", {t['not a deal']} with no deal" if t.get("not a deal") else "") for t in tallies]
    for one in a["one_sided"]:
        lines += ["", f"{label(one['dimension']).upper()} (recorded only for {one['only_recorded_for']} deals, so not compared)"]
        lines += [f"- {value}: {count}" for value, count in one["counts"].items()]
    lines += ["", "DATA GAPS"] + [f"- {line}" for line in gap_lines(data["status"])]
    lines += ["", FOOTNOTE]
    return "\n".join(lines) + "\n"


def _pattern_html(p: dict) -> str:
    width = lambda rate: round((rate or 0) * 100)
    return (
        f'<div class="pattern" data-testid="pattern"><span class="tag {e(p["label"])}">{e(p["label"])}</span>'
        f"<p>{e(sentence(p))}</p>"
        f'<div class="bars"><span>With it</span><div class="bar"><i style="width:{width(p["win_rate"])}%"></i></div><span>{pct(p["win_rate"])}</span>'
        f'<span>Elsewhere</span><div class="bar rest"><i style="width:{width(p["rest_win_rate"])}%"></i></div><span>{pct(p["rest_win_rate"])}</span></div></div>'
    )


def _facts_html(kind: str, tallies: list[dict]) -> str:
    rows = []
    for t in tallies:
        quotes = "".join(
            f"<blockquote>{e(q['quote'])}<small>{e(q['deal'] or 'no deal')} &middot; {e(q['outcome'])} &middot; {e(q['file'])}</small></blockquote>"
            for q in t["quotes"][:12]
        )
        more = f'<p class="soft small">{len(t["quotes"]) - 12} more not shown.</p>' if len(t["quotes"]) > 12 else ""
        rows.append(
            f'<tr><td>{e(t["value"])}<details><summary>{len(t["quotes"])} quotes</summary>{quotes}{more}</details></td>'
            f'<td class="n">{t["lost"]}</td><td class="n">{t["won"]}</td><td class="n">{t["open"]}</td></tr>'
        )
    return (
        f"<h2>{e(label(kind).capitalize())}</h2><table><thead><tr><th>What buyers said</th>"
        f'<th class="n">Lost</th><th class="n">Won</th><th class="n">Open</th></tr></thead><tbody>{"".join(rows)}</tbody></table>'
    )


def render_html(data: dict) -> str:
    a = data["analysis"]
    period = f"{data['date_range'][0]} to {data['date_range'][1]}" if data["date_range"] else "no closed deals"
    patterns = "".join(_pattern_html(p) for p in a["patterns"]) or f'<p>{e(a.get("note") or "No pattern passed the test.")}</p>'
    one_sided = "".join(
        f"<h2>{e(label(o['dimension']).capitalize())}</h2><p class='soft small'>Recorded only for {e(o['only_recorded_for'])} deals, so it is "
        "counted but not compared.</p><table><tbody>"
        + "".join(f'<tr><td>{e(v)}</td><td class="n">{n}</td></tr>' for v, n in o["counts"].items())
        + "</tbody></table>"
        for o in a["one_sided"]
    )
    blob = json.dumps(data, default=list).replace("</", "<\\/")
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>Hunter win/loss report</title><style>{CSS}</style></head><body><main>"
        f'<div class="brand">{MARK}<span>HUNTER</span></div>'
        f'<h1>Why deals are won and lost</h1><p class="soft">Generated {e(data["generated"])} from {e(data["status"]["workspace"])}</p>'
        + (f'<p class="banner">{SYNTHETIC}</p>' if data["synthetic"] else "")
        + f'<div class="stats"><div class="stat"><b data-testid="closed">{a["closed"]}</b>closed deals counted</div>'
        f'<div class="stat"><b data-testid="win-rate">{pct(a["win_rate"])}</b>{a["won"]} won of {a["closed"]}</div>'
        f'<div class="stat"><b>{a["open"]}</b>open deals, not counted</div></div><p class="soft small">Closed between {e(period)}.'
        + (f' {e(by_source_line(a))}' if by_source_line(a) else "") + '</p>'
        f"<h2>What separates won from lost</h2>{patterns}<p class='soft small'>{e(tested_line(a))}</p>"
        + "".join(_facts_html(kind, tallies) for kind, tallies in data["facts"].items())
        + one_sided
        + "<h2>Data gaps</h2><ul>" + "".join(f"<li>{e(line)}</li>" for line in gap_lines(data["status"])) + "</ul>"
        f"<footer><p>{e(FOOTNOTE)}</p><p>Not measured: why any single deal was won or lost, and anything not in the imported files.</p></footer>"
        f'</main><script type="application/json" id="hunter-data">{blob}</script></body></html>'
    )


def write(con, folder: str | Path | None = None) -> dict:
    data = build(con)
    folder = Path(folder) if folder else store.workspace_dir() / "reports"
    folder.mkdir(parents=True, exist_ok=True)
    stem = folder / f"win-loss-{data['generated'][:10]}"
    text = render_text(data)
    stem.with_suffix(".html").write_text(render_html(data), encoding="utf-8")
    stem.with_suffix(".txt").write_text(text, encoding="utf-8")
    return {"html": str(stem.with_suffix(".html")), "text": str(stem.with_suffix(".txt")), "summary": text}
