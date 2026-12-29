"""Standalone HTML for the validated coverage report. No scripts or remote assets."""
from base64 import b64encode
from hashlib import sha256
from html import escape


CSS = """
* {box-sizing:border-box}
body {margin:0;background:#f3f6fa;color:#172840;font:15px/1.55 system-ui,sans-serif;
      font-variant-numeric:tabular-nums;overflow-wrap:anywhere}
main {max-width:1080px;margin:auto;padding:32px 24px}
header {background:#14253f;color:white;padding:28px 32px;border-radius:18px;
        background-image:radial-gradient(circle at 90% 110%,transparent 86px,#233959 87px 116px,transparent 117px)}
small {color:#ffae81;font-weight:750;letter-spacing:.15em}
h1,h2,h3,p,ul {margin:0}
h1 {font-size:clamp(26px,4vw,38px);letter-spacing:-.04em;margin-top:7px;line-height:1.2}
h2 {font-size:20px;letter-spacing:-.02em}
h3 {font-size:15px}
p,footer {color:#51627a;margin-top:10px}
footer {text-align:center;font-size:13px;padding:12px}
section,details {background:white;border:1px solid #dce3ec;border-radius:15px;padding:22px 24px;margin-top:16px}
.grid {display:grid;grid-template-columns:1.35fr 1fr;gap:16px}
.grid>* {min-width:0}
.row,.tags {display:flex;gap:10px;align-items:center;flex-wrap:wrap}
.row {justify-content:space-between}
.badge,code {font-size:13px;border-radius:6px;padding:3px 9px;background:#edf2fa;color:#324e73}
.badge {font-weight:700;border-radius:20px;text-transform:capitalize}
.failed {color:#a42343;background:#ffe9ee}
.passed {color:#096550;background:#d9f6ed}
.blocked,.incomplete {color:#884a03;background:#fff1d6}
.chart {display:flex;align-items:center;gap:24px;margin:16px 0}
svg {width:136px;max-width:42%;height:auto}
.stats {display:grid;flex:1;grid-template-columns:repeat(2,1fr);gap:12px;line-height:1.3}
.stats b {display:block;font-size:24px}
.stats span {font-size:13px;color:#475970}
i {display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:5px}
.line {border-bottom:1px solid #e2e8f0;padding:8px 0}
.line b {font-size:18px}
.note {padding:12px 15px;background:#f3f6fa;border-radius:9px;font-size:14px}
.tags {margin-top:12px;gap:7px}
summary {cursor:pointer;font-weight:700}
summary::marker {color:#51627a}
summary code {margin:0 8px}
summary .badge {display:inline-block}
article {padding:14px 16px;background:#f6f8fc;border-radius:9px;margin-top:10px}
article small {color:#49617f;letter-spacing:.06em}
ul {padding-left:20px;color:#384e69}
li::marker {color:#657e98}
@media(max-width:760px){
 main {padding:14px}
 header,section,details {padding:16px}
 .grid {display:block}
 .chart {gap:12px}
 summary code {margin:0}
}
@media print {
 body {background:white;font-size:11pt;print-color-adjust:exact}
 main {padding:0}
 header {background:white;color:#14253f;padding:0}
 header small {color:#753610}
 section,details,article {break-inside:avoid}
}
"""
COLORS = {"passed": "#13816b", "failed": "#cc3656", "errors": "#7749ad", "skipped": "#b36c10"}


def chips(values):
    return '<div class="tags">' + "".join(f"<code>{escape(v)}</code>" for v in values) + "</div>"


def badge(status):
    return f'<span class="badge {escape(status)}">{escape(status.replace("_", " "))}</span>'


def assertions(counts, status):
    if counts is None:
        return '<p class="note">Assertion results unavailable. No pass or failure counts can be inferred.</p>'
    total = counts["total"]
    note = ""
    if status == "failed" and counts["passed"] == total:
        note = ('<p class="note">Every reported assertion passed, but the Postman CLI exited with an error. '
                'Check its output.</p>')
    arcs, legend = [], []
    offset = 0
    for key, color in COLORS.items():
        count = counts[key]
        if count:
            arcs.append(f'<circle cx="70" cy="70" r="60" fill="none" stroke="{color}" stroke-width="14" '
                        f'pathLength="100" stroke-dasharray="{100 * count / total} 100" '
                        f'stroke-dashoffset="{-100 * offset / total}" transform="rotate(-90 70 70)"/>')
        offset += count
        legend.append(f'<span><b>{count}</b><i class="{key}"></i>{key.title()}</span>')
    return f"""<div class="chart">
<svg viewBox="0 0 140 140" role="img" aria-label="{total} reported assertions">
{''.join(arcs)}
<g text-anchor="middle" fill="#172840"><text x="70" y="73" font-size="32" font-weight="700">{total}</text>
<text x="70" y="92" font-size="12">Assertions</text></g></svg>
<div class="stats">{''.join(legend)}</div></div>{note}"""


def binding(row):
    rule = row["rule"]
    codes = ", ".join(map(str, rule["allowed_statuses"]))
    parts = [f"""<details open><summary><code>{escape(row['test_id'])}</code>
<bdi>{escape(row['operation'])}</bdi> {badge(row['status'])}</summary>
<p>Binding {rule['binding_index']} &middot; {escape(rule['review_state'])} &middot; {escape(rule['decision'])}"""]
    if codes:
        parts.append(f" &middot; Allowed responses {escape(codes)}")
    parts.append(f"</p><p>{escape(row['next'])}</p>")
    if row["missing"]:
        parts.append("<h3>Missing prerequisites</h3>" + chips(row["missing"]))
    for req in row["requests"]:
        parts.append(f"""<article><small>COLLECTION ITEM {req['folder_index']} / REQUEST {req['request_index']}</small>
<h3><bdi>{escape(req['name'])}</bdi></h3><ul>""")
        if "rule_id" in req:
            parts.append(f"<li>Rule {escape(req['rule_id'])}</li>")
        parts.extend(f"<li><bdi>{escape(title)}</bdi></li>" for title in req["assertions"])
        parts.append("</ul></article>")
    return "".join(parts) + "</details>"


def render(report):
    """Render only build() output. All labels from the input files are plain text."""
    cat, run = report["catalog"], report["execution"]
    pending = sorted(set(cat["unbound"]).intersection(cat["structural_candidates"]))
    css = CSS + "".join(f"i.{k}{{background:{color}}}" for k, color in COLORS.items())
    digest = b64encode(sha256(css.encode()).digest()).decode("ascii")
    metrics = [("Catalog definitions", cat["definitions"]),
               ("With structural matches", len(cat["structural_candidates"])),
               ("Supported template IDs", len(cat["templates"])),
               ("Unbound definitions", len(cat["unbound"]))]
    scope = "".join(f'<div class="row line">{label}<b>{n}</b></div>' for label, n in metrics)
    counts = "".join(f'<span>{badge(k)} <b>{v}</b></span>' for k, v in report["binding_counts"].items())
    rows = "\n".join(binding(row) for row in report["bindings"])
    guidance = ("Expand or collapse bindings to inspect prerequisites or planned checks. "
                "Individual assertion outcomes are unknown." if rows else "No profile bindings supplied.")
    remaining = (f"<p>Unbound structural candidates ({len(pending)}). Review these with the API owner.</p>{chips(pending)}"
                 if pending else "<p>Unbound structural candidates - none</p>")
    evidence = ""
    if "rule_evidence" in report:
        data = report["rule_evidence"]
        if rows:
            guidance = "Expand bindings to inspect prerequisites and planned checks."
        evidence = (f"<section><h2>Rule evidence</h2><p>Fully observed {data['fully_observed']} "
                    f"of {data['confirmed']} confirmed rules.</p><ul>")
        for row in data["rules"]:
            review = "confirmed" if row["confirmed"] else "unconfirmed"
            evidence += (f"<li>{escape(row['rule_id'])} {escape(row['decision'])} "
                         f"({review}) - {escape(row['result'])}</li>")
        evidence += "</ul></section>"
    page = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'sha256-{digest}'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>API authorization coverage &middot; {escape(run['status'])}</title>
<style>{css}</style></head>
<body><main>
<header><small>POSTMAN API SECURITY KIT</small><h1>API authorization coverage</h1></header>
<div class="grid">
<section><div class="row"><h2>Execution</h2>{badge(run['status'])}</div>
{assertions(run['assertions'], run['status'])}
<p>{escape(run['next'])}</p>
<p class="note">Executed, passed and failed scenarios remain <strong>unknown</strong>. JUnit counts assertions only.</p>
</section>
<section><h2>Catalog scope</h2>{scope}
<p>Structural matches do not establish access rules. These counts overlap.</p></section>
</div>
{evidence}<section><div class="row"><h2>Profile bindings</h2><strong>{report['generated_requests']} generated requests</strong></div>
<div class="tags">{counts}</div>
<p>Matched answer policy &middot; {escape(report['matched_answer_policy'] or 'unverified')}</p>
<p>{guidance}</p>
</section>
{rows}
<section><h2>Remaining scope</h2><p>Supported templates</p>{chips(cat['templates'])}
{remaining}
</section>
<footer>Private report &middot; No framework compliance is implied.</footer>
</main></body></html>"""
    return page.encode("ascii", "xmlcharrefreplace").decode("ascii")
