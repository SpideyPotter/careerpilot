import json, statistics as st, collections, glob, sys
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

OUT = sys.argv[1]
ARCH = sys.argv[2]          # arch-eval.json
BENCH = sys.argv[3]         # benchmark-model-40-v1 dir
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9})

C = dict(adk="#DCEBFA", crew="#E4F3E1", mcp="#FFF1D6", store="#EEE6F7", user="#F3F3F3",
         ext="#FBE3E3", edge="#38475A")


def box(ax, x, y, w, h, text, fc, bold=False, fs=8.5):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.08",
                                fc=fc, ec=C["edge"], lw=1))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fs,
            weight="bold" if bold else "normal", wrap=True)


def arrow(ax, a, b, text="", style="-|>", ls="-", off=(0, 0), color=None, rad=0.0):
    ax.add_patch(FancyArrowPatch(a, b, arrowstyle=style, mutation_scale=11, lw=1,
                                 color=color or C["edge"], ls=ls,
                                 connectionstyle=f"arc3,rad={rad}"))
    if text:
        ax.text((a[0] + b[0]) / 2 + off[0], (a[1] + b[1]) / 2 + off[1], text, fontsize=7,
                ha="center", va="center", color="#203040",
                bbox=dict(fc="white", ec="none", pad=0.6))


def canvas(w, h):
    fig, ax = plt.subplots(figsize=(w, h))
    ax.set_xlim(0, w * 10); ax.set_ylim(0, h * 10); ax.axis("off")
    return fig, ax


def save(fig, name):
    fig.savefig(f"{OUT}/{name}.png", dpi=200, bbox_inches="tight")
    plt.close(fig)


# ---------- Figure: end-to-end MAS architecture ----------
fig, ax = canvas(10, 7.2)
box(ax, 2, 62, 22, 7, "Candidate (browser)\nlanding · jobs · profile\napplications", C["user"], fs=8)
box(ax, 30, 62, 40, 7, "FastAPI control service (api.py)\nauth · sessions · body limits · run ownership", C["user"], fs=8)
box(ax, 76, 62, 22, 7, "Notifications\n(missing answers, sign-in)", C["user"], fs=8)
arrow(ax, (24, 65.5), (30, 65.5))
ax.text(27, 67, "HTTPS", fontsize=7, ha="center")
arrow(ax, (70, 65.5), (76, 65.5))

ax.add_patch(FancyBboxPatch((2, 24), 60, 34, boxstyle="round,pad=0.02", fc="none", ec="#4A78B0", lw=1.2, ls="--"))
ax.text(4, 55.5, "Google ADK — control process", fontsize=8.5, weight="bold", color="#2B5C94")
box(ax, 5, 41, 25, 10, "Form planner + Browser\nexecutor (Playwright)\nfill · read-back · approve", C["adk"], True, 7.6)
box(ax, 35, 41, 25, 10, "CareerSupervisor\n(ADK BaseAgent)\nsequential stages,\nparallel discovery fan-out", C["adk"], True, 7.6)
box(ax, 5, 26.5, 25, 9.5, "Independent Application\nReviewer (ADK LlmAgent)\nevidence-cited findings", C["adk"], True, 7.6)
box(ax, 35, 26.5, 25, 9.5, "ApplicationCoordinator\n(ADK BaseAgent)\nwrite → review loop\n(≤ 1 revision)", C["adk"], True, 7.6)
arrow(ax, (55, 62), (52, 51), "run request", off=(4.5, 0))
arrow(ax, (36, 62), (20, 51), "selected job", off=(-10, 3.5))
arrow(ax, (24, 41), (38, 36), "question\nneeds text", off=(-1.5, 0))
arrow(ax, (35, 31), (30, 31))
ax.text(32.5, 33, "review", fontsize=7, ha="center")

ax.add_patch(FancyBboxPatch((66, 24), 32, 34, boxstyle="round,pad=0.02", fc="none", ec="#3E8A3A", lw=1.2, ls="--"))
ax.text(68, 55.5, "CrewAI — research service", fontsize=8.5, weight="bold", color="#2E6D2B")
ax.text(68, 52.8, "A2A 0.3 JSON-RPC server :9001", fontsize=7.2, color="#2E6D2B")
box(ax, 70, 41, 25, 9, "Fit Analyst\n(CrewAI Agent + Task)\noperation: rank", C["crew"], True, 7.8)
box(ax, 70, 27, 25, 9, "Application Writer\n(CrewAI Agent + Task)\noperation: draft", C["crew"], True, 7.8)
arrow(ax, (60, 46), (70, 46))
ax.text(65, 48.3, "A2A rank", fontsize=7, ha="center", color="#203040")
arrow(ax, (60, 31.5), (70, 31.5))
ax.text(65, 33.8, "A2A draft", fontsize=7, ha="center", color="#203040")

box(ax, 2, 6, 26, 12, "MCP servers (stdio)\nJobs · Documents · Forms\n→ careers pages, ATS forms,\njob boards, PDFs", C["mcp"], True, 7.4)
box(ax, 32, 6, 38, 12, "Blackboard / shared state (SQLite)\nimmutable SHA-256-checked artifacts\nevents · lifecycle · approvals", C["store"], True, 7.6)
box(ax, 74, 6, 24, 12, "Gemini API\n(LLM inference)", C["ext"], True, 8)
arrow(ax, (15, 24), (15, 18), "tool calls", off=(0, 0))
arrow(ax, (46, 24), (46, 18), "put / resolve", off=(0, 0))
arrow(ax, (72, 24), (64, 18), "refs in / outputs", off=(3, 0.5))
arrow(ax, (90, 24), (90, 18), "LLM", off=(0, 0))
ax.text(50, 1.2, "Orchestration: hierarchical ADK supervisor over a sequential pipeline with a parallel discovery stage; "
        "agents exchange artifact IDs, never raw copies.", ha="center", fontsize=7.5, style="italic")
save(fig, "fig_architecture")

# ---------- Figure: MCP agent-tool communication ----------
fig, ax = canvas(10, 5.6)
box(ax, 2, 22, 20, 12, "ADK agents\n(CareerSupervisor,\nCoordinator,\nBrowser executor)", C["adk"], True, 8)
box(ax, 30, 22, 18, 12, "mcp_client.call_tool\nstdio ClientSession\n+ timing event\n+ error capture", C["mcp"], True, 7.6)
servers = [("Jobs MCP (FastMCP)", "search_jobs(source, board)\nsearch_jobspy(search)", 40),
           ("Documents MCP (FastMCP)", "validate_profile(profile)\nextract_pdf_text(base64)", 22),
           ("Forms MCP (FastMCP)", "open_session · inspect_form\nfill_fields · read_back_fields\nupload_resume · prepare_application\nsubmit_application · close_session", 3)]
for title, tools, y in servers:
    box(ax, 54, y, 26, 13, f"{title}\n\n{tools}", C["mcp"], False, 6.4)
    arrow(ax, (48, 28), (54, y + 6.5))
ext = [("Greenhouse / Lever /\nAshby / Workday feeds,\nJobSpy boards", 43), ("pypdf\n(PDF text)", 25), ("Playwright Chromium\n(allow-listed origins)", 6)]
for t, y in ext:
    box(ax, 83, y, 16, 8, t, C["ext"], False, 6.6)
    arrow(ax, (80, y + 4), (83, y + 4))
arrow(ax, (22, 28), (30, 28), "JSON args")
arrow(ax, (30, 25), (22, 25), "typed result", off=(0, -1.6))
box(ax, 2, 4, 46, 10, "Every result is Pydantic-validated (JobBatch, Profile, FormSchema)\nand committed to the Blackboard with provenance + SHA-256", C["store"], False, 7.4)
arrow(ax, (12, 22), (12, 14))
save(fig, "fig_mcp")

# ---------- Figure: messaging / A2A sequence ----------
fig, ax = canvas(10, 6.4)
lanes = [("Candidate /\nUI", 6), ("ADK Supervisor /\nCoordinator", 24), ("Blackboard\n(SQLite)", 43), ("A2A client\n→ server", 61),
         ("CrewAI Fit\nAnalyst / Writer", 79), ("ADK\nReviewer", 95)]
for name, x in lanes:
    ax.text(x, 61, name, ha="center", va="bottom", fontsize=7.4, weight="bold")
    ax.plot([x, x], [3, 58], color="#9AA5B1", lw=0.8, ls="--")
steps = [
    (6, 24, "1 run request (verified profile)"),
    (24, 43, "2 put profile, jobs, evidence → artifact IDs"),
    (24, 61, "3 AgentRequest{run_id, op=rank, inputs=[IDs]}"),
    (61, 79, "4 bearer-token JSON-RPC message/send"),
    (79, 43, "5 resolve IDs, verify SHA-256, read"),
    (79, 43, "6 put matches + fit-details (lineage)"),
    (79, 24, "7 AgentResult{output=artifact ID}"),
    (24, 6, "8 shortlist + lifecycle state"),
    (24, 79, "9 draft (only for an inspected form question)"),
    (24, 95, "10 review: claims vs. evidence IDs"),
    (95, 43, "11 put review; pass / revise once / needs_input"),
]
y = 55
for a, b, t in steps:
    arrow(ax, (a, y), (b, y))
    ax.text((a + b) / 2, y + 1.4, t, ha="center", fontsize=6.6, bbox=dict(fc="white", ec="none", pad=0.3))
    y -= 4.7
save(fig, "fig_messaging")

# ---------- Figure: deployment ----------
fig, ax = canvas(10, 4.6)
ax.add_patch(FancyBboxPatch((22, 3), 76, 38, boxstyle="round,pad=0.02", fc="#FAFAFA", ec="#C47A00", lw=1.2, ls="--"))
ax.text(24, 38.5, "AWS EC2 · Ubuntu 26.04 · systemd user service `careerpilot`", fontsize=8, weight="bold", color="#8A5600")
box(ax, 2, 18, 16, 9, "Evaluator /\ncandidate browser", C["user"], True, 8)
box(ax, 25, 18, 16, 9, "HTTPS reverse proxy\n(public :443)", C["ext"], True, 7.6)
box(ax, 45, 24, 22, 10, ".venv-control\nuvicorn api:app\n127.0.0.1:8000 (ADK, MCP)", C["adk"], False, 7.2)
box(ax, 45, 7, 22, 10, ".venv-crew\nuvicorn a2a_server:app\n127.0.0.1:9001 (CrewAI)", C["crew"], False, 7.2)
box(ax, 72, 24, 23, 10, "data/careerpilot.db (SQLite)\nuploads · Playwright Chromium", C["store"], False, 7.2)
box(ax, 72, 7, 23, 10, ".env (600): model IDs,\nGemini key, service token", C["mcp"], False, 7.2)
arrow(ax, (18, 22.5), (25, 22.5), "HTTPS")
arrow(ax, (41, 22.5), (45, 28))
arrow(ax, (56, 24), (56, 17), "A2A + token")
arrow(ax, (67, 29), (72, 29))
arrow(ax, (67, 12), (72, 12))
save(fig, "fig_deployment")

# ---------- Figure: architecture comparison ----------
rows = json.load(open(ARCH))
agg = collections.defaultdict(lambda: collections.defaultdict(list))
for r in rows:
    ev = r["report"]["events"]; a = r["architecture"]
    jobs = [e for e in ev if e["agent"] == "mcp.jobs"]
    s0 = min(e["created"] - e["duration_ms"] / 1000 for e in jobs); e0 = max(e["created"] for e in jobs)
    agg[a]["discovery"].append((e0 - s0) * 1000)
    b = [e for e in ev if e["operation"] == "before_agent_callback"][0]["created"]
    f = [e for e in ev if e["operation"] == "after_agent_callback"][0]["created"]
    agg[a]["workflow"].append((f - b) * 1000)
fig, axs = plt.subplots(1, 2, figsize=(8, 3.1))
for ax, key, title in [(axs[0], "discovery", "Discovery stage (ms)"), (axs[1], "workflow", "ADK workflow (ms)")]:
    data = [agg["sequential"][key], agg["parallel"][key]]
    bp = ax.boxplot(data, tick_labels=["Sequential", "Parallel"], patch_artist=True, widths=0.5)
    for p, c in zip(bp["boxes"], ["#9DB8D9", "#8CC08A"]):
        p.set_facecolor(c)
    for i, d in enumerate(data, 1):
        ax.text(i + .29, st.median(d), f"median {st.median(d):.0f}", fontsize=7.5, va="center")
    ax.set_title(title, fontsize=9); ax.grid(axis="y", alpha=.3); ax.set_xlim(.5, 2.9)
fig.suptitle("Sequential vs parallel orchestration — 20 runs each, 5 personas, fixture inference", fontsize=9)
fig.tight_layout(); save(fig, "fig_arch_compare")

# ---------- Figure: per-agent latency (model benchmark) ----------
per = collections.defaultdict(list); wall = []
for f in glob.glob(f"{BENCH}/trial-*/workflow/*/events.json"):
    for e in json.load(open(f)):
        if e["duration_ms"] > 0:
            per[(e["agent"], e["operation"])].append(e["duration_ms"] / 1000)
for f in glob.glob(f"{BENCH}/trial-*/result.json"):
    wall.append(json.load(open(f))["workflow_seconds"])
order = [("CrewAI", "rank", "Fit Analyst\n(CrewAI)"), ("A2A", "rank", "A2A rank\nround-trip"),
         ("A2A", "draft", "Writer via A2A\n(CrewAI)"), ("ADK.reviewer", "review", "Reviewer\n(ADK)")]
fig, ax = plt.subplots(figsize=(8, 3.2))
data = [per[(a, o)] for a, o, _ in order] + [wall]
bp = ax.boxplot(data, tick_labels=[l for *_, l in order] + ["Whole MAS\nworkflow"], patch_artist=True, widths=.5, showfliers=True)
for p in bp["boxes"]:
    p.set_facecolor("#B9D3EE")
for i, d in enumerate(data, 1):
    ax.text(i + .28, st.median(d), f"{st.median(d):.2f}s", fontsize=7.5, va="center")
ax.set_ylabel("seconds"); ax.grid(axis="y", alpha=.3)
ax.set_title("Per-agent and end-to-end response time — 40 Gemini 3.1 Flash Lite trials (1 Nov 2026)", fontsize=9)
fig.tight_layout(); save(fig, "fig_agent_latency")
summary = {f"{a}:{o}": dict(n=len(per[(a, o)]), median=st.median(per[(a, o)]),
                             p95=sorted(per[(a, o)])[int(.95 * (len(per[(a, o)]) - 1))], max=max(per[(a, o)]))
           for a, o, _ in order}
summary["workflow"] = dict(n=len(wall), median=st.median(wall), p95=sorted(wall)[int(.95 * (len(wall) - 1))], max=max(wall))
summary["arch"] = {a: {k: dict(median=st.median(v), mean=st.mean(v), p95=sorted(v)[int(.95 * (len(v) - 1))])
                       for k, v in m.items()} for a, m in agg.items()}
json.dump(summary, open(f"{OUT}/fig_numbers.json", "w"), indent=1)
print(json.dumps(summary, indent=1))


# ---------- Figure: per-job lifecycle (states as shown to the user in pool.js) ----------
fig, ax = canvas(10, 7)
G = dict(main="#DCEBFA", rank="#E4F3E1", user="#FFF1D6", stop="#FBE3E3", done="#CFEBCB", gate="#EEE6F7")
def st_(x, y, t, fc, w=18, h=7, fs=7.6, bold=True):
    box(ax, x, y, w, h, t, fc, bold, fs)
# collection strip
ax.text(2, 67.5, "Collection (background, every 30 min by default)", fontsize=8, weight="bold", color="#203040")
box(ax, 2, 59, 40, 6.5, "Sources: employer careers pages (Greenhouse, Lever, Ashby,\nWorkday) · job boards via JobSpy (Indeed, Naukri, LinkedIn)", C["user"], fs=7)
box(ax, 47, 59, 18, 6.5, "Jobs MCP server\nsearch_jobs · search_jobspy", C["mcp"], fs=7)
box(ax, 70, 59, 28, 6.5, "De-duplicate · freshness/closure\ncheck → shared job pool", C["store"], fs=7)
arrow(ax, (42, 62.25), (47, 62.25)); arrow(ax, (65, 62.25), (70, 62.25))
# row 1: assessment
st_(4, 46, "Discovered", G["main"]); st_(29, 46, "Ranking\nCrewAI Fit Analyst (A2A)", G["rank"], fs=7.2)
st_(54, 46, "Ranked ·\nawaiting scheduling", G["main"]); st_(79, 46, "Queued to fill", G["main"])
arrow(ax, (84, 59), (13, 53.2), rad=0.0, ls=":")
arrow(ax, (22, 49.5), (29, 49.5)); arrow(ax, (47, 49.5), (54, 49.5)); ax.text(50.5, 47.2, "fit ≥\ncriteria", fontsize=6.2, ha="center", va="top")
arrow(ax, (72, 49.5), (79, 49.5))
# ranking outcomes (below row 1, left)
for i, (t, fc) in enumerate([("Low fit", G["stop"]), ("Eligibility\nquestion", G["user"]), ("Unsupported\nform", G["stop"]), ("Retry\nscheduled", G["rank"])]):
    st_(2 + i * 11.5, 35, t, fc, w=10.5, h=6.5, fs=6.8)
    arrow(ax, (36, 46), (7.25 + i * 11.5, 41.5), ls="--")
arrow(ax, (42.5, 41.5), (40, 46), rad=-0.5)   # retry -> ranking
ax.text(47.5, 41.8, "provider rate limit:\nretry, answers kept", fontsize=6.3, color="#203040")
# row 2: application (right to left)
st_(79, 30, "Signing in\n(employer account)", G["main"], fs=7.2)
st_(54, 30, "Processing application\nfill + read-back", G["main"], fs=7.2)
st_(29, 22, "Filled ·\nprepared, not submitted", G["done"], fs=7.2)
arrow(ax, (88, 46), (88, 37))
arrow(ax, (79, 33.5), (72, 33.5))
arrow(ax, (54, 31), (47, 27))
st_(79, 19, "Verifying employer\nemail (Gmail)", G["user"], fs=7)
arrow(ax, (88, 30), (88, 26), style="<|-|>")
st_(54, 19, "Needs your input\n(grouped questions)", G["user"], fs=7)
arrow(ax, (63, 30), (63, 26))
arrow(ax, (72, 22.5), (79.5, 46), rad=0.25); ax.text(66, 40, "answers saved →\nresumes first", fontsize=6.4, ha="center")
# row 3: submission
st_(29, 6, "Approval gate: user, or\nopt-in auto-apply policy ·\npayload SHA-256 · single use", G["gate"], w=20, h=8, fs=6.5)
st_(56, 7, "Submitting", G["main"], w=15)
st_(78, 11, "Submitted", G["done"], w=18, h=5.5)
st_(78, 3, "Submission unconfirmed\n→ reconcile before retry", G["stop"], w=20, h=6, fs=6.6)
arrow(ax, (38, 22), (39, 14)); arrow(ax, (49, 10), (56, 10))
arrow(ax, (71, 11), (78, 13.5)); arrow(ax, (71, 9), (78, 6))
# notes + legend
box(ax, 2, 15, 22, 9, "From any active state:\nListing unavailable /\nJob closed", G["stop"], fs=6.8)
for i, (lab, fc) in enumerate([("agent / system step", G["main"]), ("CrewAI ranking", G["rank"]), ("needs the user", G["user"]), ("stopped / blocked", G["stop"]), ("prepared / done", G["done"])]):
    ax.add_patch(FancyBboxPatch((2, 10.5 - i * 2.4), 2, 1.6, boxstyle="square,pad=0", fc=fc, ec=C["edge"], lw=.6))
    ax.text(5, 11.3 - i * 2.4, lab, fontsize=6.3, va="center")
save(fig, "fig_lifecycle")


# ---------- Figure: agent system — one run, step by step ----------
fig, ax = canvas(11.5, 6.2)
lanes = [("Google ADK", 43, 15, "#2B5C94", C["adk"]), ("CrewAI (A2A server)", 28, 12, "#2E6D2B", C["crew"]),
         ("MCP tools", 15, 10, "#8A5600", C["mcp"]), ("Blackboard", 2, 10, "#5B3F86", C["store"])]
for name, y, h, col, fc in lanes:
    ax.add_patch(FancyBboxPatch((0, y), 115, h, boxstyle="square,pad=0", fc=fc, ec="none", alpha=.35))
    ax.text(3.2, y + h / 2, name.replace(" (", "\n("), fontsize=7, weight="bold", color=col, rotation=90, ha="center", va="center")
X = [9 + 14.6 * i for i in range(7)]; W = 12
ax.annotate("", xy=(X[3] + W, 60.5), xytext=(X[0], 60.5), arrowprops=dict(arrowstyle="-", color="#2B5C94"))
ax.text((X[0] + X[3] + W) / 2, 61.4, "CareerSupervisor (ADK BaseAgent) — stages 1–4", fontsize=7.4, ha="center", color="#2B5C94", weight="bold")
ax.annotate("", xy=(X[5] + W, 60.5), xytext=(X[4], 60.5), arrowprops=dict(arrowstyle="-", color="#2B5C94"))
ax.text((X[4] + X[5] + W) / 2, 61.4, "ApplicationCoordinator — 5–6", fontsize=7.4, ha="center", color="#2B5C94", weight="bold")
ax.text(X[6] + W / 2, 61.4, "Browser stage — 7", fontsize=7.4, ha="center", color="#2B5C94", weight="bold")
adk = {0: "1 Validate profile\n& evidence", 1: "2 Discover jobs\nparallel fan-out\n(asyncio.gather)", 3: "4 Shortlist\neligibility rules,\ndedupe by job ID",
       5: "6 Review\nADK Reviewer\n(LlmAgent,\ncites artifact IDs)", 6: "7 Fill & read back\nForm planner +\nBrowser executor"}
for i, t in adk.items(): box(ax, X[i], 45, W, 10.5, t, C["adk"], True, 6.6)
box(ax, X[2], 29.5, W, 9, "3 Rank\nFit Analyst\n(Agent + Task)", C["crew"], True, 6.6)
box(ax, X[4], 29.5, W, 9, "5 Draft\nApplication Writer\n(Agent + Task)", C["crew"], True, 6.6)
for i, t in {0: "Documents\nvalidate_profile ·\nextract_pdf_text", 1: "Jobs\nsearch_jobs ·\nsearch_jobspy", 6: "Forms\ninspect · fill ·\nread_back · upload\n· submit"}.items():
    box(ax, X[i], 16, W, 8, t, C["mcp"], False, 6.3)
    arrow(ax, (X[i] + W / 2, 45), (X[i] + W / 2, 24), style="<|-|>")
arts = ["profile", "jobs", "matches,\nfit-details", "shortlist", "draft,\nquestions", "review", "form plan,\nread-back"]
for i, t in enumerate(arts):
    box(ax, X[i] + 1.5, 3, W - 3, 6.5, t, "white", False, 6.3)
ax.text(60, .4, "every hand-off is an immutable ArtifactRef {id, version, sha256}; the receiver re-checks the hash", fontsize=6.6, ha="center", style="italic")
arrow(ax, (X[0] + W, 50), (X[1], 50))
arrow(ax, (X[1] + W, 50), (X[2] + 3, 38.5), "A2A rank", off=(1, 3))
arrow(ax, (X[2] + W - 3, 38.5), (X[3], 50))
arrow(ax, (X[3] + W, 50), (X[4] + 3, 38.5), "A2A draft", off=(1, 3))
arrow(ax, (X[4] + W - 3, 38.5), (X[5], 50))
arrow(ax, (X[5] + 3, 45), (X[4] + W, 33), "revise (≤ 1)", off=(4.5, -1.5), rad=0.3, ls="--")
arrow(ax, (X[5] + W, 50), (X[6], 50)); ax.text(X[5] + W + 1.3, 47.3, "pass", fontsize=6.6, ha="center")
ax.text(X[5] + W / 2, 57, "needs_input → ask user", fontsize=6.4, ha="center", color="#8A5600")
ax.text(X[6] + W / 2, 57, "→ approval → submit", fontsize=6.4, ha="center", color="#5B3F86")
for i in range(7):
    ax.add_patch(FancyArrowPatch((X[i] + W / 2 + 3, 44.8 if i not in (2, 4) else 29.3), (X[i] + W / 2 + 3, 9.6),
                 arrowstyle="-|>", mutation_scale=8, lw=.7, color="#8C7AA8", ls=":"))
save(fig, "fig_agents")
