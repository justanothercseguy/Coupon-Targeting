"""Write the evidence document: one standalone HTML file with all the proof.

The website is for using the model (dashboard, scoring). The evidence behind it,
the test results, confidence intervals, library cross-checks, how the system is
built and the written report, lives in this separate document instead.

Every number is read from the same JSON files the website uses
(web/public/data/*.json, written by `python -m uplift.pipeline.export_web`) and
from the registry model cards, so nothing is typed by hand.

    python -m uplift.pipeline.export_web
    python -m uplift.pipeline.export_evidence

Writes docs/evidence.html, plus a copy at web/public/evidence.html so the site
can link to it. The file needs no internet: charts are inline SVG.
"""
from __future__ import annotations

import json
import math
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "web" / "public" / "data"
REGISTRY = ROOT / "models" / "registry"
OUTPUTS = [ROOT / "docs" / "evidence.html", ROOT / "web" / "public" / "evidence.html"]

RUNS = ["criteo_full_visit", "criteo_full_conversion", "hillstrom_visit_seeds", "synthetic_seeds"]
ORDER = ["x_learner", "s_learner", "t_learner", "class_transformation", "response", "random"]
LABEL = {"x_learner": "X-learner", "s_learner": "S-learner", "t_learner": "T-learner",
         "class_transformation": "Class transformation", "response": "Buy-likelihood", "random": "Random"}
# Dark-surface chart colours, the same as the website's (validated against #17150f).
COLOR = {"x_learner": "#338ced", "response": "#e76624", "s_learner": "#00a888",
         "t_learner": "#d28e05", "class_transformation": "#e24d8b", "random": "#8a857a"}


# ---------- number formatting (same rules as web/src/lib/data.js) ----------

def missing(x):
    return x is None or (isinstance(x, float) and math.isnan(x))


def fmt(x, d=3):
    return "–" if missing(x) else f"{x:.{d}f}"


def pts(x, d=2):
    return "–" if missing(x) else f"{x * 100:.{d}f} pts"


def num(x):
    return f"{round(x):,}"


def mean_sd(m, scale=1.0, d=3):
    """'mean ± sd' over the 5 random splits."""
    if not m:
        return "–"
    return f"{m['mean'] * scale:.{d}f} ± {m['sd'] * scale:.{d}f}"


# ---------- small inline-SVG charts ----------

def line_chart(series, x_label, y_label, width=760, height=320):
    """series: list of (name, colour, xs, ys). xs in 0..1 (share of customers)."""
    left, right, top, bottom = 64, 16, 12, 44
    pw, ph = width - left - right, height - top - bottom
    ys_all = [y for _, _, _, ys in series for y in ys if not missing(y)]
    y_min, y_max = min(0.0, min(ys_all)), max(ys_all)
    span = (y_max - y_min) or 1.0

    def sx(x):
        return left + x * pw

    def sy(y):
        return top + ph - (y - y_min) / span * ph

    parts = []
    for i in range(5):  # horizontal grid lines with labels
        v = y_min + span * i / 4
        parts.append(f'<line x1="{left}" x2="{left + pw}" y1="{sy(v):.1f}" y2="{sy(v):.1f}" class="grid"/>'
                     f'<text x="{left - 8}" y="{sy(v) + 4:.1f}" text-anchor="end">{num(v)}</text>')
    for i in range(6):  # x ticks every 20%
        x = i / 5
        parts.append(f'<text x="{sx(x):.1f}" y="{top + ph + 18}" text-anchor="middle">{i * 20}%</text>')
    parts.append(f'<line x1="{left}" x2="{left + pw}" y1="{sy(0):.1f}" y2="{sy(0):.1f}" class="zero"/>')
    for name, colour, xs, ys in series:
        pts_ = " ".join(f"{sx(x):.1f},{sy(y):.1f}" for x, y in zip(xs, ys) if not missing(y))
        parts.append(f'<polyline points="{pts_}" fill="none" stroke="{colour}" stroke-width="2">'
                     f'<title>{escape(name)}</title></polyline>')
    parts.append(f'<text x="{left + pw / 2}" y="{height - 6}" text-anchor="middle">{escape(x_label)}</text>')
    parts.append(f'<text transform="translate(14 {top + ph / 2}) rotate(-90)" text-anchor="middle">{escape(y_label)}</text>')
    return f'<svg viewBox="0 0 {width} {height}" class="chart" role="img" aria-label="{escape(y_label)}">{"".join(parts)}</svg>'


def bar_chart(bins, groups, y_label, width=760, height=260):
    """groups: list of (name, colour, values) drawn side by side for each bin."""
    left, right, top, bottom = 56, 16, 12, 44
    pw, ph = width - left - right, height - top - bottom
    vals = [v for _, _, vs in groups for v in vs if not missing(v)]
    y_min, y_max = min(0.0, min(vals)), max(0.0, max(vals))
    span = (y_max - y_min) or 1.0

    def sy(y):
        return top + ph - (y - y_min) / span * ph

    slot = pw / len(bins)
    bar_w = (slot - 10) / len(groups)
    parts = []
    for i in range(5):
        v = y_min + span * i / 4
        parts.append(f'<line x1="{left}" x2="{left + pw}" y1="{sy(v):.1f}" y2="{sy(v):.1f}" class="grid"/>'
                     f'<text x="{left - 8}" y="{sy(v) + 4:.1f}" text-anchor="end">{v:.1f}</text>')
    for b_i, b in enumerate(bins):
        x0 = left + b_i * slot + 5
        parts.append(f'<text x="{x0 + (slot - 10) / 2:.1f}" y="{top + ph + 18}" text-anchor="middle">{b}</text>')
        for g_i, (name, colour, vs) in enumerate(groups):
            v = vs[b_i]
            if missing(v):
                continue
            y0, y1 = sorted([sy(0), sy(v)])
            parts.append(f'<rect x="{x0 + g_i * bar_w:.1f}" y="{y0:.1f}" width="{bar_w - 2:.1f}" height="{max(y1 - y0, 1):.1f}" '
                         f'fill="{colour}" rx="2"><title>{escape(name)}, decile {b}: {v:.2f} pts</title></rect>')
    parts.append(f'<line x1="{left}" x2="{left + pw}" y1="{sy(0):.1f}" y2="{sy(0):.1f}" class="zero"/>')
    parts.append(f'<text x="{left + pw / 2}" y="{height - 6}" text-anchor="middle">Decile of predicted score (1 = top)</text>')
    parts.append(f'<text transform="translate(14 {top + ph / 2}) rotate(-90)" text-anchor="middle">{escape(y_label)}</text>')
    return f'<svg viewBox="0 0 {width} {height}" class="chart" role="img" aria-label="{escape(y_label)}">{"".join(parts)}</svg>'


def legend(items):
    return '<div class="legend">' + "".join(
        f'<span><i style="background:{c}"></i>{escape(n)}</span>' for n, c in items) + "</div>"


def table(head, rows):
    h = "".join(f"<th>{escape(c)}</th>" for c in head)
    b = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f'<div class="scroll"><table><thead><tr>{h}</tr></thead><tbody>{b}</tbody></table></div>'


# ---------- sections ----------

def run_section(key, run, crosscheck):
    models = [m for m in ORDER if m in run["models"]]
    out = [f'<section id="{key}"><h3>{escape(run["label"])}</h3>',
           f'<p class="muted">{num(run["n_total"])} customers, {run["treated_share"] * 100:.0f}% treated, '
           f'outcome rate {run["outcome_rate"] * 100:.2f}%.</p>']

    curves = [(LABEL[m], COLOR[m], run["models"][m]["curve"]["share"], run["models"][m]["curve"]["value"]) for m in models]
    out.append("<h4>Qini curves</h4><p class=\"muted\">Sort customers by the model's score, then count the extra "
               "outcomes the treatment really caused among the top x%. Higher and earlier is better; gray is random.</p>")
    out.append(legend([(LABEL[m], COLOR[m]) for m in models]))
    out.append(line_chart(curves, "Share of customers targeted (best first)", "Extra outcomes (Qini)"))

    has_pehe = any(run["models"][m].get("pehe") for m in models)
    head = ["Model", "Qini", "95% CI (split 0)", "AUUC", "Uplift, top 10%", "Uplift, top 30%"] + (["PEHE"] if has_pehe else [])
    rows = []
    for m in models:
        r = run["models"][m]
        ci = r["qini"].get("seed0_ci")
        row = [LABEL[m], mean_sd(r["qini"]), f"[{fmt(ci[0])}, {fmt(ci[1])}]" if ci else "–", mean_sd(r["auuc"]),
               mean_sd(r["uplift_at_10"], 100, 2) + " pts", mean_sd(r["uplift_at_30"], 100, 2) + " pts"]
        if has_pehe:
            row.append(fmt(r["pehe"]["mean"], 4) if r.get("pehe") else "–")
        rows.append(row)
    out.append("<h4>Results</h4>" + table(head, rows))

    if run.get("paired"):
        rows = []
        for k, v in run["paired"].items():
            for met in ["qini", "uplift_at_10", "uplift_at_30"]:
                r = v[met]
                f = fmt if met == "qini" else pts
                verdict = "better" if r["diff_ci_low"] > 0 else "worse" if r["diff_ci_high"] < 0 else "no clear difference"
                rows.append([LABEL[k.replace("_minus_response", "")],
                             "Qini" if met == "qini" else f"Uplift, top {met[-2:]}%", f(r["a"]), f(r["b"]),
                             f'{f(r["diff"])} [{f(r["diff_ci_low"])}, {f(r["diff_ci_high"])}] <span class="muted">({verdict})</span>'])
        out.append("<h4>Direct comparison with buy-likelihood targeting</h4><p class=\"muted\">Both models scored on "
                   "the same test customers and the same 200 bootstrap resamples, so the interval is for the difference itself.</p>")
        out.append(table(["Model", "Metric", "Model", "Buy-likelihood", "Difference [95% CI]"], rows))

    d = run["models"]["x_learner"]["deciles"]
    out.append("<h4>Decile check (X-learner)</h4><p class=\"muted\">Customers split into 10 equal groups by score. "
               "For a trustworthy model, actual uplift falls from group 1 to 10 and lines up with the prediction.</p>")
    out.append(legend([("Predicted", COLOR["random"]), ("Actual (treated minus control)", COLOR["x_learner"])]))
    out.append(bar_chart(d["bin"], [("Predicted", COLOR["random"], [v * 100 for v in d["predicted_uplift"]]),
                                    ("Actual", COLOR["x_learner"], [None if missing(v) else v * 100 for v in d["actual_uplift"]])],
                         "Uplift (pts)"))

    cc = crosscheck.get(key.replace("_seeds", ""))
    if cc:
        rows = [[LABEL[m], fmt(v["ours"], 4), fmt(v.get("scikit_uplift", v.get("causalml")), 4),
                 "CausalML" if "causalml" in v else "scikit-uplift"] for m, v in cc.items()]
        out.append("<h4>Cross-check with libraries (same split, same base learner)</h4>")
        out.append(table(["Model", "Ours (Qini)", "Library (Qini)", "Library"], rows))
        out.append('<p class="muted">Class transformation differs on purpose: ours re-weights for unequal treated and '
                   "control groups, scikit-uplift's assumes 50/50.</p>")
    out.append("</section>")
    return "".join(out)


def report_section(proof):
    v, c, h = proof["criteo_full_visit"], proof["criteo_full_conversion"], proof["hillstrom_visit_seeds"]
    pv, pc = v["paired"]["x_learner_minus_response"], c["paired"]["x_learner_minus_response"]
    u = pv["uplift_at_10"]
    return f"""<section id="report"><h2>Report</h2>
<h4>Problem</h4><p>A buy-likelihood model ranks customers by their chance of buying and wastes coupons on people who
would buy anyway. Uplift modelling estimates how much a coupon <em>changes</em> each customer's chance of buying (the
conditional average treatment effect). No one is observed both with and without a coupon, so models are trained and
evaluated on randomized experiments.</p>
<h4>Method</h4><p>S-, T- and X-learners and class transformation were implemented from scratch on LightGBM, tuned on a
validation slice of the training data, and evaluated on held-out test sets over 5 random splits. Metrics (Qini, AUUC,
uplift at k, deciles, bootstrap intervals) were also written from scratch and match scikit-uplift exactly.</p>
<h4>Results</h4><ul>
<li>Criteo visits: in the top 10%, the X-learner found {pts(u["diff"])} more real uplift than buy-likelihood targeting
({pts(u["a"])} vs {pts(u["b"])}; 95% CI of the gap {pts(u["diff_ci_low"])} to {pts(u["diff_ci_high"])}).
Beyond the top 20% the rankings converge.</li>
<li>Criteo purchases: buy-likelihood targeting is slightly better (Qini gap {fmt(pc["qini"]["diff"])}, CI
{fmt(pc["qini"]["diff_ci_low"])} to {fmt(pc["qini"]["diff_ci_high"])}). On Criteo, the people the ads move most are
largely the likely buyers.</li>
<li>Hillstrom: every uplift model beats buy-likelihood (X-learner Qini {fmt(h["models"]["x_learner"]["qini"]["mean"])}
vs {fmt(h["models"]["response"]["qini"]["mean"])}).</li></ul>
<h4>Limitations</h4><ul>
<li>Offline evaluation only. Criteo is an ad experiment, not a coupon one, and its features are anonymised.</li>
<li>Money figures anywhere in the project are simulated under stated assumptions.</li>
<li>Segments (persuadable, sure thing and so on) are estimates; no individual's group can be observed.</li>
<li>A live system would face drift, changing coupon values and novelty effects; the random holdout is how they would be caught.</li></ul>
<h4>Next steps</h4><p>DR- or R-learner, multi-treatment uplift on Hillstrom (men's vs women's email), and a deployed API.</p>
</section>"""


def shops_section() -> str:
    """The per-shop models. Simulated and real shops are labelled and kept apart from
    the dataset results above."""
    from uplift.pipeline.registry import Registry
    from uplift.shops.build_demo import true_uplift_check
    from uplift.shops.train import list_shops

    reg = Registry(REGISTRY)
    out = ['<section id="shops"><h2>Shop models</h2><p class="muted">Each shop on the site has its own model, trained '
           "through the same steps (data checks, 70/30 split, X-learner, bootstrap intervals). Simulated shops show the "
           "method on realistic signals that no public dataset records; they are not evidence about real customers.</p>"]
    for s in list_shops(REGISTRY):
        model, card = reg.load(s["ref"])
        m = card["metrics"]
        tag = '<span class="tag sim">SIMULATED</span>' if card.get("simulated") else '<span class="tag">real data</span>'
        out.append(f"<h3>{escape(s['name'])} {tag}</h3><p>{escape(card['shop']['description'])}</p>")
        rows = [[i["title"], escape(i["detail"])] for i in card["checks"]["items"]]
        out.append("<h4>Data checks</h4>" + table(["Check", "Result"], rows))
        rows = [[k.replace("uplift_at_", "Uplift, top ").replace("qini", "Qini") + ("%" if "uplift" in k else ""),
                 (pts if "uplift" in k else fmt)(v["estimate"]),
                 f"[{(pts if 'uplift' in k else fmt)(v['ci_low'])}, {(pts if 'uplift' in k else fmt)(v['ci_high'])}]"]
                for k, v in m.items() if isinstance(v, dict)]
        out.append(f"<h4>Held-out test ({num(card['data']['n_test'])} customers)</h4>"
                   + table(["Metric", "Estimate", "95% CI"], rows))
        out.append(f"<p><b>Trust: {card['trust']['level']}.</b> {escape(card['trust']['text'])}</p>")
        if card.get("simulated") and s["id"] == "demo_store_simulated":
            r = true_uplift_check(model, card)
            out.append(f"<p>Because the data is simulated, the true effect on every customer is known: on 20,000 new "
                       f"simulated customers, predicted and true uplift correlate at {r:.2f}.</p>")
        imp = list(card["importance"].items())[:6]
        out.append("<h4>Details that move the prediction most</h4>"
                   + table(["Detail", "Average effect on uplift"], [[escape(k), pts(v)] for k, v in imp]))
    out.append("</section>")
    return "".join(out)


def built_section(built, readable_card):
    card, lat, batch = built["card"], built["latency"], built["batch"]
    boxes = [("Config (YAML)", "seeded"), ("Train + tune", "LightGBM, S/T/X"), ("Evaluate", "Qini, CIs, 5 seeds"),
             ("Model registry", "versioned + card"), ("FastAPI", "score 1 or a batch"), ("Batch scoring", "parallel, resumable")]
    w, gap, h = 150, 26, 56
    g = []
    for i, (t, s) in enumerate(boxes):
        x = i * (w + gap)
        g.append(f'<rect x="{x}" y="2" width="{w}" height="{h}" rx="8" fill="#211e16" stroke="#3d382c"/>'
                 f'<text x="{x + w / 2}" y="26" text-anchor="middle" class="strong">{t}</text>'
                 f'<text x="{x + w / 2}" y="44" text-anchor="middle">{s}</text>')
        if i < len(boxes) - 1:
            g.append(f'<line x1="{x + w + 2}" y1="{h / 2 + 2}" x2="{x + w + gap - 3}" y2="{h / 2 + 2}" stroke="#8a857a" marker-end="url(#arr)"/>')
    diagram = (f'<svg viewBox="0 0 {len(boxes) * (w + gap) - gap} {h + 4}" class="chart" role="img" aria-label="Pipeline">'
               '<defs><marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto">'
               f'<path d="M0,0 L10,5 L0,10 z" fill="#8a857a"/></marker></defs>{"".join(g)}</svg>')

    rules = card["decision_rules"]
    served = (f"<p>Production model <code>{card['ref']}</code> (git {card['git_commit']}), trained on "
              f"{num(card['data']['n_fit'])} Criteo customers. Test set ({num(card['data']['n_test'])} customers): "
              f"Qini {fmt(card['metrics']['qini'], 4)}, real uplift in the top 10% {pts(card['metrics']['uplift_at_10'])}. "
              f"Decision: send a coupon to the top {rules['target_share'] * 100:.1f}% by predicted uplift; a 5% random "
              "holdout never gets one, so real impact can still be measured after launch.</p>")
    if readable_card:
        r = readable_card
        served += (f"<p>Live-form model <code>{r['ref']}</code>, trained on {num(r['data']['n_fit'])} Hillstrom customers "
                   f"(readable details: months since purchase, spend, men's/women's items, new customer, area, channel). "
                   f"Test set ({num(r['data']['n_test'])} customers): Qini {fmt(r['metrics']['qini'], 4)}, uplift in the top "
                   f"10% {pts(r['metrics']['uplift_at_10'])}. Sends to uplift of at least "
                   f"{pts(r['decision_rules']['target_threshold'], 1)} (top {r['decision_rules']['target_share'] * 100:.0f}%).</p>")

    lat_rows = [["1 customer", f"{lat['single']['p50_ms']} ms", f"{lat['single']['p95_ms']} ms", f"{lat['single']['p99_ms']} ms", "–"]]
    lat_rows += [[f"{k} customers", f"{v['p50_ms']} ms", f"{v['p95_ms']} ms", f"{v['p99_ms']} ms", num(v["customers_per_second"])]
                 for k, v in lat["batch"].items()]
    batch_rows = [[k, num(v["rows"]), v["workers"], f"{v['wall_seconds']} s", num(v["rows_per_second"])]
                  for k, v in batch.items() if v.get("wall_seconds") and v.get("rows_scored_this_run")]
    seg = batch.get("full_w4_segments")
    seg_note = (f'<p>Full run: {seg["send_coupon"] * 100:.2f}% of customers get a coupon; '
                f'{seg["holdout"] * 100:.2f}% are in the holdout.</p>') if seg else ""
    return (f'<section id="built"><h2>How it\'s built</h2>{diagram}<h4>Models served</h4>{served}'
            f'<h4>API latency</h4><p class="muted">{escape(lat["setup"]["where"])}, {lat["setup"]["cpu_count"]} CPU cores.</p>'
            + table(["Request", "p50", "p95", "p99", "Customers/s"], lat_rows)
            + "<h4>Batch scoring</h4>" + table(["Run", "Customers", "Workers", "Time", "Customers/s"], batch_rows)
            + seg_note + "</section>")


CSS = """
:root{color-scheme:dark}
body{margin:0;background:#0d0c09;color:#f2efe8;font:15px/1.6 system-ui,-apple-system,"Segoe UI",sans-serif}
main{max-width:900px;margin:0 auto;padding:40px 24px 80px}
h1{font-size:30px;margin:0 0 4px}h2{font-size:22px;margin:48px 0 8px;border-top:1px solid #2f2b22;padding-top:28px}
h3{font-size:18px;margin:32px 0 4px;color:#f5b800}h4{margin:22px 0 6px;font-size:15px}
.muted{color:#a39d90}a{color:#f5b800}code{background:#211e16;padding:1px 5px;border-radius:4px}
nav{display:flex;flex-wrap:wrap;gap:8px 16px;margin:16px 0 0;font-size:14px}
.note{border-left:2px solid #f5b800;background:#3a2f0b99;padding:10px 14px;border-radius:6px}
section{margin-bottom:8px}
.chart{width:100%;height:auto;background:#17150f;border:1px solid #2f2b22;border-radius:12px;padding:8px;box-sizing:border-box}
.chart text{fill:#a39d90;font-size:11px}.chart text.strong{fill:#f2efe8;font-size:13px;font-weight:600}
.chart .grid{stroke:#2f2b22}.chart .zero{stroke:#474747}
.legend{display:flex;flex-wrap:wrap;gap:6px 16px;font-size:13px;color:#a39d90;margin:6px 0}
.legend i{display:inline-block;width:14px;height:3px;border-radius:2px;margin-right:6px;vertical-align:middle}
.scroll{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:13.5px;font-variant-numeric:tabular-nums}
th{text-align:left;color:#a39d90;font-weight:500;padding:6px 10px 6px 0;border-bottom:1px solid #2f2b22}
td{padding:6px 10px 6px 0;border-bottom:1px solid #2f2b2299}
.tag{font-size:11px;font-weight:500;text-transform:uppercase;padding:1px 6px;border-radius:4px;background:#211e16;color:#a39d90;vertical-align:middle}
.tag.sim{background:#3a2f0b;color:#f5b800}
"""


def build():
    proof = json.loads((DATA / "proof.json").read_text())
    built = json.loads((DATA / "built.json").read_text())
    card_path = REGISTRY / "s_learner_hillstrom_visit" / "v1" / "card.json"
    readable_card = json.loads(card_path.read_text()) if card_path.exists() else None

    nav = "".join(f'<a href="#{k}">{escape(proof[k]["label"])}</a>' for k in RUNS)
    body = [f"""<h1>Coupon uplift: the evidence</h1>
<p class="muted">Test results, confidence intervals, library cross-checks, how the system is built, and the report.
All numbers are from held-out test sets of randomized experiments, averaged over 5 random splits and retrainings
(mean ± sd); brackets are 95% bootstrap intervals on split 0.</p>
<p class="note">Offline evaluation on randomized-trial data (Criteo, Hillstrom) and synthetic data. Not a claim of real
business impact.</p>
<nav><a href="#report">Report</a><a href="#results">Results</a>{nav}<a href="#shops">Shop models</a><a href="#built">How it's built</a></nav>""",
            report_section(proof), '<h2 id="results">Results by dataset</h2>']
    body += [run_section(k, proof[k], proof.get("crosscheck", {})) for k in RUNS]
    body.append(shops_section())
    body.append(built_section(built, readable_card))
    html = (f'<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width, initial-scale=1">'
            f"<title>Coupon uplift: the evidence</title><style>{CSS}</style></head>"
            f"<body><main>{''.join(body)}</main></body></html>\n")
    for out in OUTPUTS:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(html, encoding="utf-8")
        print("wrote", out.relative_to(ROOT))


if __name__ == "__main__":
    build()
