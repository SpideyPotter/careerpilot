"""Compare the model benchmarks before and after the reviewer-citation fix.

Usage: results.py <figs-out-dir> <benchmark-dir-before> <benchmark-dir-after>
Writes <figs-out-dir>/results.json and the comparison figures.
"""
import collections, glob, json, re, statistics as st, sys
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

OUT, RUNS = Path(sys.argv[1]), {"before": Path(sys.argv[2]), "after": Path(sys.argv[3])}
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9})
PROVIDER = {"provider_overloaded": "Provider overloaded (HTTP 503)", "rate_limited": "Provider rate limit (HTTP 429)",
            "provider_timeout": "Provider timeout (HTTP 504 / read timeout)"}
TIMEOUTS = {"ReadTimeout", "ConnectTimeout", "TimeoutError", "Timeout", "APITimeoutError"}
STAGES = [("CrewAI", "rank", "Fit Analyst (CrewAI task)"), ("A2A", "rank", "A2A rank round-trip (incl. Fit Analyst)"),
          ("A2A", "draft", "Application Writer via A2A draft"), ("ADK.reviewer", "review", "Independent Reviewer (ADK)")]


def p95(v):
    v = sorted(v); return v[int(.95 * (len(v) - 1))]


def cause(trial_dir, row):
    """Classify a failed trial as an agent failure or a provider failure, from saved evidence."""
    if row.get("failure_category") == "review_invalid_evidence_refs":
        return "Reviewer cited field paths, not artifact IDs (agent)"
    err = (row.get("errors") or [{}])[0]
    if err.get("reason") in PROVIDER:
        return PROVIDER[err["reason"]]
    for f in glob.glob(f"{trial_dir}/*/*/failure.json"):
        if json.load(open(f)).get("error_type") in TIMEOUTS:
            return PROVIDER["provider_timeout"]
    return f"Other: {err.get('error_type') or row.get('failure_category')}"


res = {}
for key, d in RUNS.items():
    rows = [json.loads(l) for l in open(d / "results.jsonl")]
    man = json.load(open(d / "manifest.json"))
    rep = (d / "report.md").read_text()
    causes = collections.Counter(cause(d / f"trial-{r['trial']:03d}", r) for r in rows if not r["task_success"])
    agent_fail = sum(v for k, v in causes.items() if "(agent)" in k or k.startswith("Other"))
    by_case = {}
    for kind in ("complete", "missing_fact"):
        sub = [r for r in rows if r["case_id"].endswith(kind)]
        by_case[kind] = dict(n=len(sub), ok=sum(r["task_success"] for r in sub))
    styles = {}
    for s in sorted({r["prompt_style"] for r in rows}):
        sub = [r for r in rows if r["prompt_style"] == s]
        okw = [r["workflow_seconds"] for r in sub if r["task_success"] and r.get("workflow_seconds")]
        styles[s] = dict(n=len(sub), ok=sum(r["task_success"] for r in sub),
                         median_workflow=st.median(okw) if okw else None,
                         cost=sum(r["estimated_cost_usd"] or 0 for r in sub if r["task_success"]))
    personas = {}
    for p in sorted({r["persona"] for r in rows}):
        sub = [r for r in rows if r["persona"] == p]
        personas[p] = dict(n=len(sub), ok=sum(r["task_success"] for r in sub))
    per = collections.defaultdict(list)
    for f in glob.glob(f"{d}/trial-*/workflow/*/events.json"):
        for e in json.load(open(f)):
            if e.get("status") == "ok" and e.get("duration_ms", 0) > 0:
                per[(e["agent"], e["operation"])].append(e["duration_ms"] / 1000)
    okwf = [r["workflow_seconds"] for r in rows if r["task_success"] and r.get("workflow_seconds")]
    priced = [r["estimated_cost_usd"] for r in rows if r.get("estimated_cost_usd")]
    toks = [r["reported_token_usage"] for r in rows if r["task_success"] and r.get("reported_token_usage")]
    m_all = re.search(r"all reported tokens.*?\$([0-9.]+) across (\d+) stage", rep)
    res[key] = dict(
        model=man["review_model"], git_dirty=man["git_dirty"], n=len(rows), ok=sum(r["task_success"] for r in rows),
        causes=dict(causes), agent_failures=agent_fail, provider_failures=sum(causes.values()) - agent_fail,
        a2a_verified=sum(bool(r.get("a2a_rank_and_draft_verified")) for r in rows),
        no_submission=sum(r["checks"]["no_submission"] for r in rows),
        eligibility=sum(r["checks"]["eligibility_accuracy"] for r in rows),
        by_case=by_case, styles=styles, personas=personas,
        stages={lab: dict(n=len(per[(a, o)]), median=st.median(per[(a, o)]), p95=p95(per[(a, o)]), max=max(per[(a, o)]))
                for a, o, lab in STAGES if per[(a, o)]},
        workflow=dict(n=len(okwf), median=st.median(okwf), p95=p95(okwf), max=max(okwf)),
        cost_success=sum(priced), cost_per_success=sum(priced) / len(priced) if priced else None, priced=len(priced),
        cost_all=float(m_all.group(1)) if m_all else None, stage_records=int(m_all.group(2)) if m_all else None,
        tokens_in=st.mean(t["input_tokens"] for t in toks) if toks else None,
        tokens_out=st.mean(t["output_tokens"] for t in toks) if toks else None,
        total_wall=sum(r["wall_seconds"] for r in rows))
json.dump(res, open(OUT / "results.json", "w"), indent=1)

# ---------- Figure: outcome of every trial, before vs after the fix ----------
fig, ax = plt.subplots(figsize=(8, 2.5))
labels = ["1 Nov 2026 — before fix", "19 Nov 2026 — after fix"]
cats = [("Correct outcome", "#5AA469", lambda r: r["ok"]), ("Agent failure", "#D9534F", lambda r: r["agent_failures"]),
        ("Provider failure (503 / 429 / timeout)", "#B8B8B8", lambda r: r["provider_failures"])]
for i, k in enumerate(["before", "after"]):
    left = 0
    for name, col, f in cats:
        v = f(res[k])
        ax.barh(i, v, left=left, color=col, edgecolor="white", label=name if i == 0 else None)
        if v: ax.text(left + v / 2, i, str(v), ha="center", va="center", fontsize=8.5, color="white", weight="bold")
        left += v
ax.set_yticks([0, 1], labels); ax.invert_yaxis(); ax.set_xlim(0, 40); ax.set_xlabel("trials (of 40), Gemini 3.1 Flash Lite, seed 42")
ax.legend(loc="lower center", bbox_to_anchor=(.5, 1.02), ncol=3, frameon=False, fontsize=8)
ax.spines[["top", "right"]].set_visible(False)
fig.tight_layout(); fig.savefig(OUT / "fig_fix_outcomes.png", dpi=200, bbox_inches="tight"); plt.close(fig)

# ---------- Figure: per-agent latency, after the fix ----------
d = RUNS["after"]
per = collections.defaultdict(list); wf = []
for f in glob.glob(f"{d}/trial-*/workflow/*/events.json"):
    for e in json.load(open(f)):
        if e.get("status") == "ok" and e.get("duration_ms", 0) > 0:
            per[(e["agent"], e["operation"])].append(e["duration_ms"] / 1000)
wf = [json.loads(l)["workflow_seconds"] for l in open(d / "results.jsonl") if json.loads(l)["task_success"]]
names = ["Fit Analyst\n(CrewAI)", "A2A rank\nround-trip", "Writer via A2A\n(CrewAI)", "Reviewer\n(ADK)", "Whole MAS\nworkflow"]
data = [per[(a, o)] for a, o, _ in STAGES] + [wf]
fig, ax = plt.subplots(figsize=(8, 3.2))
bp = ax.boxplot(data, tick_labels=names, patch_artist=True, widths=.5)
for p in bp["boxes"]: p.set_facecolor("#B9D3EE")
for i, v in enumerate(data, 1): ax.text(i + .28, st.median(v), f"{st.median(v):.2f}s", fontsize=7.5, va="center")
ax.set_ylabel("seconds"); ax.grid(axis="y", alpha=.3)
ax.set_title("Per-agent and end-to-end response time after the fix — successful calls, Gemini 3.1 Flash Lite (19 Nov 2026)", fontsize=8.5)
fig.tight_layout(); fig.savefig(OUT / "fig_agent_latency_after.png", dpi=200, bbox_inches="tight"); plt.close(fig)
print(json.dumps(res, indent=1))
