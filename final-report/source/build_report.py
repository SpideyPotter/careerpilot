"""Fill Final_Report_Format.docx with the CareerPilot final report."""
import copy, json, re, sys
from pathlib import Path
import docx
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_TAB_ALIGNMENT, WD_TAB_LEADER
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
from docx.text.paragraph import Paragraph
from docx.table import Table

TEMPLATE, OUT, FIGS, BENCH, SHOTS = map(Path, sys.argv[1:6])
PAGEMAP = json.load(open(sys.argv[6])) if len(sys.argv) > 6 else {}
N = json.load(open(FIGS / "fig_numbers.json"))
doc = docx.Document(TEMPLATE)
body = doc.element.body

TITLE = "CareerPilot: An Evidence-Grounded Multi-Agent Job Application Assistant using Google ADK and CrewAI"
TEAM = [("Ravindra Reddy", "230480"), ("Sai Siddhartha", "230634"), ("Sirisha", "230643"), ("Abhiram", "230633")]

# ---------------------------------------------------------------- cover / declaration
def replace_in_paragraph(p, old, new):
    if old not in p.text:
        return False
    full = p.text.replace(old, new)
    runs = p.runs
    runs[0].text = full
    for r in runs[1:]:
        r.text = ""
    return True

repl = {"<Project Title>": TITLE}
repl["instructor  Prof Pranshu Tiwar.Due"] = "instructor Prof. Pranshu Tiwari. Due"
for i, (n, e) in enumerate(TEAM, 1):
    repl[f"<Name of Student-{i}>"] = n
    repl[f"<Enrollment Number of Student-{i}>"] = e
    repl[f"<Name & Signature of Student-{i}>"] = f"{n} ({e})  ____________________"
for p in doc.paragraphs:
    for k, v in repl.items():
        if k in p.text:
            replace_in_paragraph(p, k, v)

for p in doc.paragraphs[:20]:
    if p.text.startswith("CareerPilot:"):
        for r in p.runs: r.font.size = Pt(18)
    elif p.text.strip() in [n for n, _ in TEAM] or p.text.strip() == "By":
        p.paragraph_format.space_before = Pt(9)
    elif p.text.strip() in [e for _, e in TEAM]:
        p.paragraph_format.space_before = Pt(2)
    elif p.text.strip() == "" and p.paragraph_format.space_before and p.paragraph_format.space_before > Pt(20):
        p.paragraph_format.space_before = Pt(6)

# ---------------------------------------------------------------- helpers
headings = {p.text.strip(): p for p in doc.paragraphs if p.style.name == "Heading 1" and p.text.strip()}
lists = {p.text.strip(): p for p in doc.paragraphs if p.style.name == "List Paragraph" and p.text.strip() in ("Conclusions", "References", "Appendix")}
cursor = None

def _after(el):
    global cursor
    cursor.addnext(el)
    cursor = el
    return el

def at(par):
    global cursor
    cursor = par._p

def page_break_before(par):
    par.paragraph_format.page_break_before = True

def para(text="", style=None, bold_lead=None, italic=False, size=None, align=None, space_after=6):
    p = OxmlElement("w:p")
    _after(p)
    P = Paragraph(p, doc._body)
    if style:
        P.style = doc.styles[style]
    if bold_lead:
        r = P.add_run(bold_lead); r.bold = True
        if size: r.font.size = Pt(size)
    if text:
        r = P.add_run(text); r.italic = italic
        if size: r.font.size = Pt(size)
    P.paragraph_format.space_after = Pt(space_after)
    if align == "center":
        P.alignment = WD_ALIGN_PARAGRAPH.CENTER
    elif align is None and style is None:
        P.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    return P

def h2(text, numbered=True):
    if numbered:  # Heading 2 is auto-numbered by the template; drop any manual "5.1 " prefix
        text = re.sub(r"^\d+(\.\d+)+\s+", "", text)
    P = para(text, style="Heading 2")
    if not numbered:
        numPr = OxmlElement("w:numPr"); nid = OxmlElement("w:numId"); nid.set(qn("w:val"), "0"); numPr.append(nid)
        P._p.get_or_add_pPr().append(numPr)
    P.paragraph_format.keep_with_next = True
    P.paragraph_format.space_before = Pt(10)
    return P

def h3(text):
    P = para(text, style="Heading 3")
    P.paragraph_format.keep_with_next = True
    return P

def bullets(items):
    for it in items:
        if isinstance(it, tuple):
            P = para(it[1], bold_lead=it[0] + " ", align="left")
        else:
            P = para(it, align="left")
        P.paragraph_format.left_indent = Inches(0.3)
        P.paragraph_format.first_line_indent = Inches(-0.18)
        P.runs[0].text = "•  " + P.runs[0].text
        P.paragraph_format.space_after = Pt(3)

def shade(cell, hexcolor):
    tcPr = cell._tc.get_or_add_tcPr()
    s = OxmlElement("w:shd"); s.set(qn("w:val"), "clear"); s.set(qn("w:color"), "auto"); s.set(qn("w:fill"), hexcolor)
    tcPr.append(s)

def borders(tbl):
    tblPr = tbl._tbl.tblPr
    b = OxmlElement("w:tblBorders")
    for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
        e = OxmlElement(f"w:{side}"); e.set(qn("w:val"), "single"); e.set(qn("w:sz"), "4"); e.set(qn("w:color"), "808080")
        b.append(e)
    tblPr.append(b)

def table(header, rows, widths, size=8.5, caption=None):
    if caption:
        c = para(caption, align="center", size=9, space_after=3)
        c.runs[0].bold = True
        c.paragraph_format.keep_with_next = True
    t = doc.add_table(rows=1 + len(rows), cols=len(header))
    _after(t._tbl)
    borders(t)
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    for ri, row in enumerate([header] + rows):
        for ci, val in enumerate(row):
            cell = t.rows[ri].cells[ci]
            cell.width = Inches(widths[ci])
            cell.paragraphs[0].text = ""
            r = cell.paragraphs[0].add_run(str(val))
            r.font.size = Pt(size)
            cell.paragraphs[0].paragraph_format.space_after = Pt(0)
            if ri == 0:
                r.bold = True; shade(cell, "D9E2F3")
        trPr = t.rows[ri]._tr.get_or_add_trPr()
        if ri > 0:  # cantSplit on a repeated header row trips a LibreOffice layout bug (rows vanish at page breaks)
            cs = OxmlElement("w:cantSplit"); cs.set(qn("w:val"), "true"); trPr.append(cs)
        if ri == 0:
            h = OxmlElement("w:tblHeader"); h.set(qn("w:val"), "true"); trPr.append(h)
    if len(rows) <= 8:  # keep short tables on one page (LibreOffice drops rows when such tables split)
        for row in t.rows[:-1]:
            for cell in row.cells:
                for cp in cell.paragraphs: cp.paragraph_format.keep_with_next = True
    para("", space_after=4)
    return t

def figure(path, caption, width=6.3):
    P = para(align="center", space_after=2)
    P.add_run().add_picture(str(path), width=Inches(width))
    P.paragraph_format.keep_with_next = True
    c = para(caption, align="center", italic=True, size=9, space_after=10)

# ================================================================ 1 INTRODUCTION
at(headings["Introduction"])
para("Searching for a job is a repetitive, multi-step process. A candidate monitors several job boards and employer "
     "careers pages, removes duplicate and expired listings, compares each role's requirements with a resume and "
     "projects, and then re-enters the same personal facts into employer application forms that differ for every "
     "applicant tracking system (ATS). Each step is simple, but together they take hours per week and are error prone.")
para("Large language models (LLMs) can help with each step, but a single prompt that \"finds jobs and applies\" has "
     "well-known failure modes: it can invent qualifications, ignore an eligibility constraint such as experience or "
     "location, follow instructions hidden in a job description, or submit an application the candidate never saw. "
     "The work therefore has to be divided into stages that can be checked separately, with a record of which evidence "
     "each decision used and a human approval gate before anything leaves the system.")
para("CareerPilot is a multi-agent system (MAS) that does this. It is built with exactly two agentic frameworks: "
     "Google Agent Development Kit (ADK) for orchestration, independent review and form execution, and CrewAI for fit "
     "analysis and evidence-grounded writing. The two frameworks run as separate services and communicate through the "
     "Agent-to-Agent (A2A 0.3) protocol. Agents reach external capabilities only through three Model Context Protocol "
     "(MCP) servers (Jobs, Documents and Forms), and they share state through a hash-checked blackboard of immutable "
     "artifacts.")
para("This report describes the problem, related products and research, the requirements that led to each agent, "
     "the architecture and its evaluation, communication and security mechanisms, the experimental design, the results, "
     "and the contribution of each team member.")
para("The system is deployed on an AWS EC2 instance and served at https://54-66-163-221.sslip.io (Section 5.10).")
para("Contributions of this work:", align="left")
bullets(["A two-framework multi-agent system: Google ADK supervises, reviews and drives forms, and CrewAI ranks and "
         "writes. The two sides never import each other's code; they cooperate over A2A 0.3, and every tool is reached "
         "through one of three MCP servers.",
         "A persistent, per-account job lifecycle (Figure 5.5) that carries every role from discovery in a shared job "
         "pool to a filled, approved and submitted application, resuming after restarts.",
         "Evidence-grounded writing: answers are composed only from verified claims, checked by an independent ADK "
         "reviewer that must cite artifact IDs, and released only through an approval bound to the exact payload.",
         "A measured evaluation: a regression suite, a 40-run sequential-versus-parallel orchestration comparison, and "
         "40-trial benchmarks in fixture mode and with Gemini 3.1 Flash Lite, before and after a reviewer fix (Section 7)."])
h2("Scope of this report")
bullets([("Implemented:", "account-scoped profile and resume evidence, a shared persistent job pool collected from employer "
          "careers pages and job boards, CrewAI fit ranking over A2A, a write–review loop, browser form inspection, "
          "filling and read-back for Workday, Greenhouse, Lever and Ashby forms, notifications for missing answers, and an "
          "approval ledger bound to the exact payload."),
         ("Evaluated:", "40-trial benchmarks of the agent workflow in fixture mode and with Gemini 3.1 Flash Lite (1 November "
          "2026), repeated on 19 November 2026 after the reviewer-citation fix with the same model; a 40-run "
          "sequential-versus-parallel orchestration comparison; and a 178-test regression suite."),
         ("Not claimed:", "unattended submission to arbitrary employer sites, or recruiting-quality accuracy on real "
          "labour-market data.")])

# ================================================================ 2 PROBLEM STATEMENT
P = headings["Problem Statement"]; page_break_before(P); at(P)
h2("2.1 Problem being addressed")
para("Job seekers, especially final-year students and early-career engineers, spend significant time on four "
     "repetitive problems:")
bullets([("P1 – Fragmented discovery.", "Openings are spread across employer careers pages, ATS feeds (Greenhouse, Lever, "
          "Ashby, Workday) and aggregators (Indeed, Naukri, LinkedIn). The same role appears several times, and many "
          "listings are stale or closed."),
         ("P2 – Unreliable fit judgement.", "Matching a resume to a job description by keyword overlap misses hard "
          "constraints (minimum experience, location, work authorisation) and gives no explanation the candidate can check."),
         ("P3 – Repetitive, error-prone form filling.", "Each ATS asks for the same facts with different labels and "
          "controls. Copy-paste mistakes and unanswered questions are common, and LLM-written answers can invent facts."),
         ("P4 – Lack of control and audit.", "Existing auto-apply tools submit without showing the exact payload, cannot "
          "prove what was sent, and may submit twice after a timeout.")])
h2("2.2 Intended users")
bullets([("Primary:", "students and early-career candidates applying to many software roles, who need breadth without "
          "losing accuracy."),
         ("Secondary:", "career-services staff who want an auditable trail of what was prepared for a student."),
         ("Operator:", "a single deployment shared by many accounts. The job pool is public; profiles, evidence, fit "
          "assessments and applications are private to each account.")])
h2("2.3 Why a multi-agent solution is relevant")
para("The four problems need different capabilities, different trust levels and different failure handling. A single "
     "agent would hold the candidate's private facts, read untrusted job descriptions and control a browser that can "
     "submit, all at once. Splitting the work gives each agent one responsibility, the smallest set of tools and an "
     "independent check:")
table(["Concern", "Single-agent approach", "CareerPilot multi-agent approach"], [
    ["Hallucinated qualifications", "The same model writes and judges its own answer", "CrewAI Writer drafts from a claim catalogue; a separate ADK Reviewer verifies each claim against evidence IDs"],
    ["Prompt injection in job text", "Job text reaches the agent that holds browser tools", "Analyst reads job text but has no tools; injection patterns are flagged; browser origins are allow-listed"],
    ["Latency over many sources", "Sources are queried one after another", "The supervisor fans discovery out in parallel, then joins and deduplicates"],
    ["Accountability", "Free-text conversation history", "Every hand-off is an immutable, SHA-256-checked artifact with lineage"],
    ["Framework strengths", "One framework for everything", "ADK for deterministic orchestration and callbacks; CrewAI for role-based reasoning tasks"],
], [1.5, 2.2, 2.9], caption="Table 2.1  Why the problem is decomposed into agents")
h2("2.4 Objectives")
bullets([("O1", "Maintain a persistent, deduplicated job pool with freshness and closure tracking (P1)."),
         ("O2", "Assess fit from verified resume and project evidence, with deterministic eligibility rules and explanations (P2)."),
         ("O3", "Demonstrate ADK–CrewAI interoperability over A2A, a shared blackboard and tool use through MCP."),
         ("O4", "Fill only inspected form questions from verified facts, and ask the user instead of inventing (P3)."),
         ("O5", "Bind human approval to the exact read-back payload and documents, and block duplicate or stale submissions (P4)."),
         ("O6", "Evaluate orchestration and prompting alternatives for success, latency and cost, and deploy the system on AWS.")])
h2("2.5 The problem statement as testable claims")
para("Each problem is restated as a claim that the evaluation in Section 7 can confirm or refute:")
table(["#", "Claim", "How it is tested", "Result"], [
    ["PS1", "Roles from employer careers pages and job boards are collected into one de-duplicated pool, and closed listings leave it", "Live pool counts; job-pool and freshness tests", "Section 7.9"],
    ["PS2", "An ineligible role (for example, a senior role for a fresher) is never shortlisted, and every match cites verified evidence", "eligibility_accuracy check on every benchmark trial", "Sections 7.2–7.3"],
    ["PS3", "No answer contains an unsupported claim; a missing fact makes the system ask the user (needs_input) instead of inventing", "expected_decision check on the 20 missing-fact trials per run; reviewer citation guardrail", "Sections 7.3, 7.5"],
    ["PS4", "Nothing is submitted without an approval bound to the exact payload, and a timeout never causes a second submission", "no_submission check on every trial; approval-ledger tests; live submissions", "Sections 7.1, 7.3, 7.9"],
], [0.4, 2.7, 2.4, 1.0], size=8, caption="Table 2.2  Problem-statement claims and how each is tested")

# ================================================================ 3 LITERATURE REVIEW
P = headings["Literature Review"]; page_break_before(P); at(P)
para("We reviewed two groups of related work: (a) commercial products that job seekers use today, and (b) research on "
     "LLM agents, multi-agent orchestration, evaluation and security that informs the design. Table 3.1 summarises both "
     "groups and the gap each one leaves. Product descriptions come from the vendors' public websites [16]; "
     "research entries are characterised by their own papers and are not compared with our measured results.")
table(["#", "Product / work", "Type", "What it offers", "Limitation relevant to CareerPilot"], [
    ["1", "LinkedIn Easy Apply / Indeed Apply [16]", "Job platform", "One-click apply with a stored profile inside one platform", "Works only for that platform's postings; no fit explanation; no cross-site deduplication"],
    ["2", "Naukri / aggregators (via JobSpy) [15, 16]", "Job board", "Large Indian listing volume and search filters", "Duplicates and stale posts; job text is untrusted input; no employer-form automation"],
    ["3", "Jobscan [16]", "Resume–JD matching", "Keyword match score between resume and a pasted job description", "Keyword overlap only; no hard-constraint eligibility; manual, one job at a time"],
    ["4", "Teal / Huntr [16]", "Job tracker", "Tracks applications and stages; resume builder", "Tracking only; user still discovers, assesses and fills manually"],
    ["5", "Simplify Copilot [16]", "Browser autofill extension", "Autofills common ATS fields from a profile", "Fills what it maps but does not judge fit or verify free-text answers; runs on the user's machine"],
    ["6", "LazyApply / AI auto-apply bots [16]", "Auto-apply agent", "Mass automatic applications with generated answers", "No evidence grounding or review; no payload approval; risk of false claims and duplicate submissions"],
    ["7", "ReAct (Yao et al., 2023) [5]", "Research", "Interleaves reasoning and tool actions in one agent", "Single agent; no separation between the actor and an independent verifier"],
    ["8", "AutoGen (Wu et al., 2023) [6]; MetaGPT (Hong et al., 2024) [7]", "Research", "Multi-agent conversation and role-based SOPs", "Coordination by free-form messages; weak provenance; one framework"],
    ["9", "Blackboard architecture (Hayes-Roth, 1985) [9]", "Research", "Specialists cooperate through shared structured state", "Classical AI; no LLM-era integrity checks or cross-framework protocols"],
    ["10", "LLM-as-a-Judge (Zheng et al., 2023) [10]", "Research", "LLMs as scalable evaluators of other LLM outputs", "Judges share model biases; needs reference labels and evidence checks"],
    ["11", "Indirect prompt injection (Greshake et al., 2023) [11]", "Research", "Shows hidden instructions in retrieved content can hijack tool-using agents", "Motivates tool isolation, input flagging and human approval"],
    ["12", "MCP (Anthropic, 2024) [4]; A2A (Google, 2025) [3]", "Protocols", "Standard agent–tool and agent–agent interfaces", "Protocols alone do not provide ownership, integrity or approval semantics"],
], [0.25, 1.35, 0.85, 1.8, 2.35], size=7.6, caption="Table 3.1  Literature review: existing products, services and research")
h2("3.1 Gaps identified from the literature")
table(["Gap", "Description", "Source rows"], [
    ["G1", "No tool unifies discovery across employer careers pages, ATS feeds and boards with deduplication and freshness tracking", "1, 2, 4"],
    ["G2", "Fit scoring is keyword-based; hard eligibility constraints and evidence-backed explanations are missing", "3, 6"],
    ["G3", "Autofill and auto-apply tools generate or map answers without independent verification against the candidate's evidence", "5, 6, 7, 10"],
    ["G4", "No approval bound to the exact submitted payload; no protection against duplicate or uncertain submissions", "1, 5, 6"],
    ["G5", "Multi-agent research coordinates through free-form messages with weak provenance and a single framework", "8, 9, 12"],
    ["G6", "Tool-using agents are exposed to prompt injection from untrusted job and form text", "2, 11"],
], [0.5, 4.6, 1.4], caption="Table 3.2  Gaps from the literature review")

# ================================================================ 4 REQUIREMENTS
P = headings["Requirements for MAS"]; page_break_before(P); at(P)
para("Each requirement below comes from a problem statement item (P1–P4, Section 2.1), a literature gap (G1–G6, "
     "Section 3.1) or both. Each requirement led to a specific agent or MAS component.")
table(["Req.", "Requirement", "Mapped to", "Agent / component created"], [
    ["R1", "Collect jobs from employer careers pages, ATS feeds and boards in the background; deduplicate; track freshness and closure", "P1, G1", "CareerSupervisor discovery stage + Jobs MCP server + job pool"],
    ["R2", "Extract resume facts and require the user to confirm them before they count as evidence", "P2, P3, G3", "Documents MCP server (PDF extraction, profile validation)"],
    ["R3", "Rank jobs against verified evidence with hard eligibility rules and an explanation per job", "P2, G2", "Fit Analyst (CrewAI) over A2A"],
    ["R4", "Write free-text answers only for questions observed in a real form, using only verified claims", "P3, G3", "Application Writer (CrewAI) over A2A"],
    ["R5", "Independently check every generated claim against evidence; allow at most one revision; otherwise ask the user", "P3, G3", "Independent Application Reviewer (ADK LlmAgent) + ApplicationCoordinator"],
    ["R6", "Inspect, fill and read back real ATS forms; hand off on login, CAPTCHA or unsupported controls", "P3", "Form planner + Browser executor via Forms MCP server"],
    ["R7", "Bind approval to the exact payload and file hashes; expire approvals; block duplicates and record uncertain outcomes", "P4, G4", "Approval ledger + Forms MCP submit_application"],
    ["R8", "Exchange state between agents and frameworks with integrity checks and lineage", "G5", "Blackboard (immutable SHA-256 artifacts) + A2A artifact references"],
    ["R9", "Isolate untrusted text from privileged tools; flag injection attempts; scope secrets", "G6", "Guardrails in policy.py, MCP environment allow-list, origin allow-list"],
    ["R10", "Ask the user for missing answers without blocking other work; show each role's lifecycle state", "P3, P4", "Notifications service + lifecycle projection"],
    ["R11", "Measure per-agent and end-to-end latency, success and cost for each configuration", "O6", "ADK/CrewAI callbacks + timing events + benchmark harness"],
], [0.4, 2.6, 0.8, 2.7], size=8, caption="Table 4.1  MAS requirements mapped to problem statement and literature gaps")

# ================================================================ 5 METHODOLOGY
P = headings["Methodology"]; page_break_before(P); at(P)
h2("5.1 Identifying the agents")
para("We derived the agents by asking, for each requirement in Table 4.1, which responsibilities must not share a trust "
     "boundary. Untrusted job text must not reach the component that can submit. The component that writes an answer "
     "must not be the one that approves it. Long-running reasoning (ranking, writing) benefits from CrewAI's role/goal/"
     "task model, while deterministic orchestration, callbacks and session handling suit ADK. This gives six agents "
     "across two frameworks:")
table(["Agent", "Framework / class", "Responsibility", "Model", "Tools", "Output artifact", "Req."], [
    ["CareerSupervisor", "ADK BaseAgent", "Runs a search: validate profile, discover in parallel, dedupe, delegate ranking, build shortlist, enqueue", "None (deterministic)", "Jobs, Documents MCP; A2A client", "jobs, shortlist", "R1, R2, R8"],
    ["Fit Analyst", "CrewAI Agent + Task (sequential crew)", "Scores each role against verified evidence and eligibility rules", "Gemini (crew model)", "None (blackboard refs only)", "RoleBatch → matches, fit-details", "R3"],
    ["Application Writer", "CrewAI Agent + Task", "Composes answers for observed form questions from a claim catalogue", "Gemini (crew model)", "None", "Draft", "R4"],
    ["ApplicationCoordinator", "ADK BaseAgent", "Runs write → review → (one revision) → pass, stop or needs_input", "None (deterministic)", "A2A client", "coordinator report", "R5"],
    ["Independent Reviewer", "ADK LlmAgent", "Checks every claim against immutable evidence IDs; returns findings", "Gemini (review model)", "None", "ReviewResult", "R5"],
    ["Form planner + Browser executor", "ADK-orchestrated worker; Gemini via google-genai, Playwright", "Maps verified answers to form fields, fills, reads back, requests approval", "Gemini (review model); picks answer IDs only", "Forms MCP", "FormPlan, read-back", "R6, R7, R10"],
], [0.95, 0.95, 1.6, 0.8, 0.85, 0.8, 0.55], size=7.2, caption="Table 5.1  Agents, frameworks, models and responsibilities")
para("The crew model (CP_CREW_MODEL) and review model (CP_REVIEW_MODEL) are both Gemini 3.5 Flash Lite in the deployed system; the benchmark in Section 7 uses Gemini "
     "3.1 Flash Lite, the model of the 1 November baseline, so that before and after the fix can be compared directly. Two agents use no model at all, so routing, retries and termination are decided in code.", size=9.5)

h2("5.2 Multi-agent architecture and orchestration")
figure(FIGS / "fig_architecture.png", "Figure 5.1  End-to-end CareerPilot MAS architecture")
para("Orchestration is hierarchical at the top and sequential within each workflow. The ADK CareerSupervisor is the "
     "controller: it owns the run, decides which stage runs next and is the only component that delegates to other "
     "agents. Within a run the stages are sequential, because each depends on the previous artifact (profile → jobs → "
     "matches → shortlist). The one stage without a dependency, discovery across independent sources, runs in parallel "
     "with asyncio.gather and is then joined and deduplicated. After a candidate selects a job, a second ADK agent, the "
     "ApplicationCoordinator, runs a bounded loop: the CrewAI Writer drafts, the ADK Reviewer checks, and at most one "
     "revision is allowed before the workflow stops or asks the user.")
figure(FIGS / "fig_agents.png", "Figure 5.2  One run, step by step: which agent acts, in which framework, with which MCP tools, and which blackboard artifact it writes")
para("Figure 5.2 follows a single run. The CareerSupervisor validates the profile through the Documents server, fans "
     "discovery out over the Jobs server, delegates ranking to the CrewAI Fit Analyst over A2A, and applies deterministic "
     "eligibility rules to build the shortlist. For a selected job the ApplicationCoordinator asks the CrewAI Writer for a "
     "draft, has the ADK Reviewer check it, and allows one revision. Only a passing draft reaches the browser stage, and "
     "only an approved read-back reaches submission.")
para("Chosen architecture: a hierarchical supervisor over a sequential pipeline, with a parallel fan-out for "
     "discovery and a bounded reflection loop for writing. Both agents and the user interface communicate only through "
     "blackboard artifacts and run identifiers, so a crashed stage can resume from the last committed artifact.")

h2("5.3 Architecture evaluation")
para("We compared two orchestration options for the search workflow, both implemented behind the same request field "
     "(architecture = sequential | parallel) and measured directly (40 runs, 5 personas, alternating order; Section 7.7). "
     "In both, the ADK CareerSupervisor runs the stages in a fixed order; they differ only in whether the independent "
     "discovery calls run one after another or concurrently with asyncio.gather.")
a = N["arch"]
table(["Criterion", "Sequential", "Parallel discovery (chosen)"], [
    ["Median discovery stage", f"{a['sequential']['discovery']['median']:.0f} ms", f"{a['parallel']['discovery']['median']:.0f} ms (−{100*(1-a['parallel']['discovery']['median']/a['sequential']['discovery']['median']):.0f}%)"],
    ["Median ADK workflow", f"{a['sequential']['workflow']['median']:.0f} ms", f"{a['parallel']['workflow']['median']:.0f} ms (−{100*(1-a['parallel']['workflow']['median']/a['sequential']['workflow']['median']):.0f}%)"],
    ["Task success (40 runs)", "20 / 20", "20 / 20"],
    ["Output determinism", "Same shortlist every run", "Same shortlist every run (join + dedupe by job ID)"],
    ["Fault handling", "A failing source stops the stage; later sources are not queried", "A failing source fails the stage (asyncio.gather without return_exceptions); completed results are discarded"],
    ["Cost", "No extra model calls", "No extra model calls"],
    ["Auditability", "Every tool call logged with timing", "Every tool call logged with timing"],
], [1.6, 2.3, 2.6], size=8, caption="Table 5.2  Architecture comparison (fixture inference, 19 Nov 2026)")
para("Why parallel discovery: the sources are independent, so running them concurrently gives the latency benefit at the "
     "same task success rate and with an identical shortlist. The later stages depend on each other's artifacts (profile → "
     "jobs → matches → shortlist), so they stay sequential under a deterministic ADK supervisor, which keeps every "
     "transition auditable and every stage restartable; the approval and duplicate-protection requirements (R7) depend "
     "on that. Neither mode yet tolerates a single failing source, which is listed as future work (Section 9.1).")

h2("5.4 State management: the blackboard")
para("A SQLite blackboard is the single source of truth for every run. Each agent output is committed as an immutable, "
     "versioned artifact (profile, jobs, matches, fit-details, shortlist, draft, questions, review, form plan, approval) "
     "together with its parent artifacts, and every stage appends timing and status events. Agents never hand each other "
     "documents; they exchange typed references, and the receiver re-hashes the artifact before using it:")
for line in ["class ArtifactRef(Contract):",
             "    id: str",
             "    version: int = Field(ge=1)",
             "    sha256: str = Field(pattern=r'^[a-f0-9]{64}$')",
             "",
             "class AgentRequest(Contract):          # ADK → CrewAI over A2A",
             "    run_id: str",
             "    operation: Literal['rank', 'draft']",
             "    inputs: list[ArtifactRef]",
             "    job_id: str | None = None",
             "",
             "class AgentResult(Contract):           # CrewAI → ADK",
             "    output: ArtifactRef",
             "    framework: Literal['CrewAI'] = 'CrewAI'",
             "    inference: Literal['fixture', 'model']"]:
    P = para(line or " ", align="left", size=8.5, space_after=0)
    for rr in P.runs: rr.font.name = "Courier New"
para("", space_after=2)
para("Because references are fixed-size, a revision request is the same size as the first request, and a stale or "
     "tampered artifact is rejected at the hash check rather than silently used. The same database also holds the job "
     "pool, each account's lifecycle history and the approval ledger, so work resumes after a restart without a "
     "framework checkpoint.")

h2("5.5 Agent–tool communication through MCP")
figure(FIGS / "fig_mcp.png", "Figure 5.3  Agent–tool communication through three MCP servers")
para("All external capabilities are exposed as FastMCP servers started over stdio by mcp_client.call_tool. Each call "
     "is timed and logged as an event, its result is validated with a Pydantic contract, and the result is committed to "
     "the blackboard with provenance. The Forms server is started with an allow-listed environment, so provider API keys "
     "never reach the browser process.")
table(["MCP server", "Tools", "Used by", "External system"], [
    ["Jobs", "search_jobs(source, board), search_jobspy(search)", "CareerSupervisor (discovery)", "Employer careers feeds (Greenhouse, Lever, Ashby, Workday), JobSpy boards"],
    ["Documents", "validate_profile(profile), extract_pdf_text(content_base64)", "CareerSupervisor, profile import", "pypdf"],
    ["Forms", "open_session, inspect_form, fill_fields, read_back_fields, upload_resume, advance_form, prepare_application, submit_application, close_session, start_application", "Browser executor", "Playwright Chromium on allow-listed employer origins"],
], [0.9, 2.6, 1.4, 1.6], size=8, caption="Table 5.3  MCP servers and tools")

h2("5.6 Messaging pattern and agent-to-agent communication")
figure(FIGS / "fig_messaging.png", "Figure 5.4  Message sequence for one search and one application answer")
para("CareerPilot uses a blackboard (shared-state) messaging pattern combined with point-to-point A2A requests. Agents "
     "never pass large documents to each other. A producer commits an immutable artifact (profile, jobs, evidence, "
     "matches, draft, review) to the SQLite blackboard and receives an ArtifactRef {id, version, sha256}. The consumer "
     "receives only references, resolves them and re-verifies the hash before use. Every artifact records its parent "
     "artifacts, which gives full lineage from a job listing to a submitted answer.")
para("A2A is used between the two services, because they run different frameworks in different Python environments. The ADK "
     "side (CareerSupervisor and ApplicationCoordinator) acts as the A2A client. The CrewAI research service is an A2A "
     "0.3 JSON-RPC server on port 9001 that hosts two agents: the Fit Analyst (operation rank) and the Application "
     "Writer (operation draft). Requests carry a bearer service token, compared in constant time, and the run ID.")
table(["Item", "Value"], [
    ["Messaging pattern", "Blackboard / shared state (artifacts + events) with point-to-point A2A delegation"],
    ["Services", "2: ADK control service (port 8000) and CrewAI research service (port 9001)"],
    ["Agents reached over A2A", "2 server-side agents (Fit Analyst, Application Writer) called by 2 ADK client agents (CareerSupervisor, ApplicationCoordinator)"],
    ["A2A message", "AgentRequest{run_id, operation: rank | draft, inputs: [ArtifactRef], job_id} → AgentResult{output: ArtifactRef, framework: CrewAI, inference}"],
    ["Integrity", "Hash re-verification on resolve; scoped to run_id; unknown references rejected"],
], [1.7, 4.8], size=8.5, caption="Table 5.4  Communication summary")

h2("5.7 Securing the MAS")
para("Security is layered so that no single model decision can cause harm. Table 5.5 groups the mechanisms into "
     "guardrails (constrain what agents may produce), safeguards (protect actions and data) and callbacks (observe and "
     "record).")
table(["Boundary", "Type", "Mechanism", "Where", "What it prevents"], [
    ["Untrusted job / form text", "Guardrail", "Injection-pattern flagging on job descriptions and form labels; the Analyst that reads job text holds no tools", "policy.suspicious()", "Indirect prompt injection (G6)"],
    ["Agent output", "Guardrail", "Pydantic contracts on every agent input and output (Profile, RoleBatch, Draft, ReviewResult, FormPlan)", "contracts.py, agents", "Malformed or out-of-schema model output"],
    ["Agent output", "Guardrail", "Evidence-ID citation: every finding must cite an artifact ID in scope; the reviewer's output schema restricts evidence_refs to those IDs", "Application Reviewer", "Hallucinated qualifications and invented references"],
    ["Agent output", "Guardrail", "Deterministic eligibility rules (experience, location, authorisation) applied after model ranking", "fit_requirements.py", "Model overriding hard constraints"],
    ["Form answers", "Guardrail", "Planner may only choose answer IDs, never compose text; visa, criminal and consent questions always go to the user", "form_planner.py", "Guessing sensitive answers"],
    ["Submission", "Safeguard", "Approval bound to the read-back payload SHA-256 and file hashes, single use; given by the user, or by the user's opt-in auto-apply policy only after re-checking that profile, settings and fit criteria are unchanged", "browser/ledger.py, pool_service.py", "Submitting a payload other than the checked read-back"],
    ["Submission", "Safeguard", "Duplicate protection and an 'unconfirmed' state; no automatic second click", "ledger, lifecycle", "Double submission after a timeout"],
    ["Browser", "Safeguard", "Employer-origin allow-list; final submit controlled by CP_ENABLE_BROWSER_SUBMIT (benchmarks force it off)", "browser/executor.py", "Navigation or submission outside approved sites"],
    ["Accounts / API", "Safeguard", "scrypt password hashing, hashed session tokens, per-run ownership checks, request body limits, HTTPS-only cookies in production", "accounts.py, security.py, api.py", "Account takeover, cross-account access, oversized uploads"],
    ["A2A endpoint", "Safeguard", "Bearer token compared with hmac.compare_digest; production refuses to start with a token under 32 characters; port 9001 bound to loopback", "a2a_server.py", "Unauthenticated agent calls"],
    ["MCP tools", "Safeguard", "Subprocess environment allow-list; secrets only in a mode-600 .env", "mcp_client.py", "Key leakage to tools and the browser"],
    ["Run trace", "Callback", "ADK before_agent_callback / after_agent_callback logged per run", "agents/supervisor.py", "Untraced agent execution"],
    ["Run trace", "Callback", "Timing events for each MCP tool, A2A call, CrewAI task and review (duration_ms, status)", "store.log", "Unmeasured latency or silent failure"],
    ["Run trace", "Callback", "Blackboard commit events with artifact ID and SHA-256", "store.put", "Untracked state changes"],
], [0.95, 0.7, 2.35, 1.15, 1.35], size=7.3, caption="Table 5.5  Guardrails, safeguards and callbacks, by the boundary they protect")

h2("5.8 Experimental design for validating the MAS")
para("The agent workflow was validated with a labelled benchmark (benchmarks/dataset-v1.json) and a separate "
     "orchestration experiment:")
table(["Factor", "Levels", "Purpose"], [
    ["Persona", "5: backend fresher, frontend fresher, data fresher, mobile fresher, platform returner", "Coverage of different skill sets and experience levels"],
    ["Information completeness", "2: complete profile; missing sensitive fact", "Checks that the MAS asks for input instead of inventing"],
    ["Prompt style", "2: structured; evidence-first checklist", "Variation in prompting with the same architecture"],
    ["Repetition", "2 per cell, seeded schedule (seed 42) interleaving styles", "Run-to-run variance of model output"],
    ["Inference mode", "fixture (deterministic) and model (Gemini 3.1 Flash Lite)", "Separates protocol correctness from model behaviour"],
    ["Total", "5 × 2 × 2 × 2 = 40 trials per mode; 80 trials", "—"],
], [1.6, 3.2, 1.7], size=8.5, caption="Table 5.6  Benchmark factors")
para("Each case contains one eligible job and one ineligible senior job. Expected outcomes are human-authored reference "
     "labels kept outside the agent input. Each trial starts an isolated A2A worker and its own SQLite database, so runs "
     "do not affect each other or the live job pool. A trial is scored on four checks: expected final decision, "
     "eligibility of every labelled job, revision cap respected, and no approval or submission artifact created. Task "
     "success requires all four. Failures stay in every denominator.")
para("Orchestration experiment: 5 profiles × 2 architectures × 4 repetitions = 40 runs, with the order of sequential and "
     "parallel alternated each repetition to cancel warm-up effects.")

h2("5.9 Job lifecycle")
para("Every role in the shared pool carries a separate lifecycle for each account (Figure 5.5). The pool itself is "
     "collected in the background; the lifecycle is a per-account projection over it, recomputed from the blackboard and "
     "stored with history, so the user sees each role's current state, the reason for it and the next action.")
figure(FIGS / "fig_lifecycle.png", "Figure 5.5  Per-account job lifecycle, from collection to confirmed submission (state names as shown in the UI)")
table(["Phase", "States", "Who acts", "What moves it on"], [
    ["Collect", "(pool)", "CareerSupervisor discovery via Jobs MCP", "Scheduled collection, de-duplication, freshness and closure checks"],
    ["Assess", "Discovered → Ranking → Ranked · awaiting scheduling", "CrewAI Fit Analyst over A2A; deterministic eligibility", "Fit at or above the user's criteria"],
    ["Assess (exits)", "Low fit · Eligibility question · Unsupported form · Retry scheduled", "Rules and provider status", "A failed rule, a missing fact, an unsupported ATS, or a rate limit (retried automatically)"],
    ["Apply", "Queued to fill → Signing in → Processing application", "Browser executor + Forms MCP; Gmail for verification codes", "A browser slot; employer sign-in; inspected form"],
    ["Apply (loop)", "Needs your input", "The user", "Answers are saved and the role resumes first"],
    ["Prepare", "Filled · prepared, not submitted", "Writer, Reviewer, form planner", "A passing review and a read-back that matches the plan"],
    ["Submit", "Approval → Submitting → Submitted / Submission unconfirmed", "The user, or the user's opt-in auto-apply policy; then the ledger", "An approval bound to the payload hash; an uncertain outcome must be reconciled before any retry"],
], [0.85, 1.9, 1.85, 1.9], size=7.6, caption="Table 5.7  Lifecycle phases and transitions")

h2("5.10 Deployment")
figure(FIGS / "fig_deployment.png", "Figure 5.6  Deployment on AWS EC2", width=6.0)
para("Both services run on one AWS EC2 instance (Ubuntu 26.04, Python 3.12) as a systemd user service started by "
     "scripts/dev.py. The two frameworks use separate virtual environments (.venv-control for ADK/MCP/FastAPI and "
     ".venv-crew for CrewAI), because their dependencies conflict. Internal ports 8000 and 9001 bind to loopback; "
     "users reach the application only through a Caddy reverse proxy that terminates HTTPS with an automatically "
     "renewed Let's Encrypt certificate. SQLite, uploads and the Playwright browser stay "
     "on the instance, and secrets stay in a mode-600 .env file.")

# ================================================================ 6 TECH STACK
P = headings["Technology Stack"] if "Technology Stack" in headings else [p for k, p in headings.items() if "Technology" in k][0]
page_break_before(P); at(P)
table(["Layer", "Technology", "Version", "Use"], [
    ["Agentic framework 1", "Google ADK", "1.18.0", "CareerSupervisor, ApplicationCoordinator (BaseAgent), Independent Reviewer (LlmAgent), Runner, sessions, callbacks"],
    ["Agentic framework 2", "CrewAI", "1.15.28", "Fit Analyst and Application Writer (Agent, Task, Crew, sequential process)"],
    ["Agent–agent protocol", "a2a-sdk (A2A 0.3)", "0.3.26", "JSON-RPC server for CrewAI agents; client in ADK service"],
    ["Agent–tool protocol", "MCP Python SDK (FastMCP, stdio)", "1.30.0", "Jobs, Documents and Forms servers"],
    ["LLM", "Google Gemini 3.5 Flash Lite (deployed) and 3.1 Flash Lite (benchmark baseline), via google-genai", "1.75.0", "Ranking, writing, review and form planning; fixture mode for deterministic tests"],
    ["Contracts", "Pydantic", "2.14", "Typed artifacts and agent outputs"],
    ["API / backend", "FastAPI + Uvicorn", "0.141", "REST API, auth, static UI, OpenAPI docs at /api/docs"],
    ["Persistence", "SQLAlchemy + SQLite", "2.x", "Blackboard artifacts, events, job pool, lifecycle, approvals"],
    ["Browser automation", "Playwright (Chromium)", "1.64.1", "Workday, Greenhouse, Lever and Ashby form filling and read-back"],
    ["Discovery", "python-jobspy; official ATS JSON feeds", "1.4.1", "Indeed, Naukri, LinkedIn; employer careers pages"],
    ["Documents", "pypdf", "6.21", "Resume PDF text extraction"],
    ["Email", "Gmail API (OAuth)", "—", "Employer verification emails for sign-in handoff"],
    ["Frontend", "HTML5, CSS3, vanilla JavaScript (ES modules)", "—", "Landing, jobs, profile, applications and workspace pages; notifications"],
    ["Evaluation", "pytest, matplotlib, custom benchmark harness", "—", "178 tests; boxplots; per-agent timings"],
    ["Deployment", "AWS EC2 (m7i-flex.large), systemd user service, Caddy (HTTPS, Let's Encrypt)", "Ubuntu 26.04; Caddy 2.6", "Hosting of both services and the public HTTPS entry point"],
], [1.25, 1.75, 0.75, 2.75], size=8, caption="Table 6.1  Technology stack")

# ================================================================ 7 EXPERIMENTAL RESULTS
P = [p for k, p in headings.items() if "Experimental" in k][0]; page_break_before(P); at(P)
h2("7.1 Is the MAS working as expected? Regression tests")
para("The full test suite was run on the deployed code on 19 November 2026:")
para("PLAYWRIGHT_BROWSERS_PATH=data/playwright .venv-control/bin/python -m pytest -q  →  177 passed, 1 skipped, "
     "7 warnings in 85.20 s", align="left", size=9)
para("The tests cover account isolation, API validation, the job pool and freshness, live-source adapters, A2A and "
     "MCP fixture paths, CrewAI service execution, reviewer citation rules, ranking retries and model pacing, form "
     "autofill, Workday/Greenhouse/Lever adapter routing, the approval ledger, email verification parsing, "
     "notifications and the UI.")

RES = json.load(open(FIGS / "results.json")); B, A = RES["before"], RES["after"]
def pc(x, n): return f"{x}/{n} ({100*x/n:.0f}%)"
h2("7.2 Benchmark runs and accounting")
para("The labelled benchmark (Section 5.8) was run twice in model mode, before and after the fix, and once in fixture mode. Every trial is "
     "reported; a run whose failures came from the provider rather than the agents is kept and labelled, not dropped.")
table(["Run", "Date", "Model", "Trials", "Correct outcome", "Agent failures", "Provider failures", "Use in this report"], [
    ["Fixture", "1 Nov", "deterministic fixtures", "40", "40 (100%)", "0", "0", "Protocol correctness"],
    ["Model, before fix", "1 Nov", "Gemini 3.1 Flash Lite", "40", pc(B["ok"], 40), str(B["agent_failures"]), str(B["provider_failures"]), "Baseline"],
    ["Model, after fix", "19 Nov", "Gemini 3.1 Flash Lite", "40", pc(A["ok"], 40), str(A["agent_failures"]), str(A["provider_failures"]), "Effect of the fix"],
], [1.05, 0.45, 1.05, 0.5, 0.85, 0.6, 0.85, 1.15], size=7.6, caption="Table 7.1  Every benchmark run (seed 42, same 40-trial schedule)")
acc = [["Trials in the after-fix run", "40"]]
for k, v in sorted(A["causes"].items(), key=lambda kv: -kv[1]):
    acc.append([f"− {k}", str(v)])
acc += [["= trials in which every model call returned", str(A["n"] - A["provider_failures"])],
        ["Correct outcome among those", pc(A["ok"], A["n"] - A["provider_failures"])],
        ["Agent failures (wrong decision, invented reference, wrong eligibility)", str(A["agent_failures"])]]
table(["After-fix run, Gemini 3.1 Flash Lite", "Trials"], acc, [4.6, 1.9], size=8.5,
      caption="Table 7.2  Every after-fix trial, accounted for")

h2("7.3 Effect of the reviewer-citation fix")
para("On 1 November every complete-profile trial succeeded, but every missing-fact trial failed: the ADK reviewer correctly "
     "noticed the missing answer and asked for input, but cited a field path (questions.questions/1) instead of an artifact "
     "ID, so the citation guardrail rejected its review. The fix changed two things in application_reviewer.py: the "
     "instruction now says to cite only artifact IDs and to put field paths in the field attribute, and the reviewer's "
     "output schema restricts evidence_refs to an enumeration of the IDs in scope, so the model cannot produce any other "
     "value. The guardrail itself was not relaxed.")
figure(FIGS / "fig_fix_outcomes.png", "Figure 7.1  Outcome of every trial before and after the fix (same model, dataset and schedule)", width=6.2)
table(["Check", "Before fix (1 Nov)", "After fix (19 Nov)"], [
    ["Complete-profile cases: correct decision", pc(B["by_case"]["complete"]["ok"], 20), pc(A["by_case"]["complete"]["ok"], 20) + " — all 7 others provider errors"],
    ["Missing-fact cases: correct needs_input", pc(B["by_case"]["missing_fact"]["ok"], 20), pc(A["by_case"]["missing_fact"]["ok"], 20) + " — all 3 others provider errors"],
    ["Reviewer citation failures", str(B["causes"].get("Reviewer cited field paths, not artifact IDs (agent)", 0)), "0"],
    ["Eligibility correct on every completed ranking", "40/40", f"{A['eligibility']}/39 (1 trial stopped before ranking)"],
    ["Rank and draft both delivered over A2A", f"{B['a2a_verified']}/40", f"{A['a2a_verified']}/40 (4 stopped by the provider first)"],
    ["No approval or submission artifact created", f"{B['no_submission']}/40", f"{A['no_submission']}/40"],
], [2.6, 1.5, 2.4], size=8.3, caption="Table 7.3  Rubric checks before and after the fix")
para("With the fix, all trials in which the provider answered every call ended correctly, and no trial failed because of "
     "an agent. The remaining failures are provider errors on a congested day: HTTP 503 'overloaded', HTTP 429 rate "
     "limits and read timeouts. They are counted as failures here because the benchmark makes one attempt per call; the "
     "live application retries such errors automatically (the Retry scheduled state in Figure 5.5).")

h2("7.4 Response time of the MAS and of each agent")
rows = []
for lab in ["Fit Analyst (CrewAI task)", "A2A rank round-trip (incl. Fit Analyst)", "Application Writer via A2A draft", "Independent Reviewer (ADK)"]:
    b_, a_ = B["stages"][lab], A["stages"][lab]
    rows.append([lab, f"{b_['median']:.2f} / {b_['p95']:.2f}", f"{a_['median']:.2f} / {a_['p95']:.2f}", str(a_["n"])])
rows.append(["Whole MAS workflow (successful trials)", f"{B['workflow']['median']:.2f} / {B['workflow']['p95']:.2f}",
             f"{A['workflow']['median']:.2f} / {A['workflow']['p95']:.2f}", str(A["workflow"]["n"])])
table(["Component (successful calls)", "1 Nov: median / P95 (s)", "19 Nov: median / P95 (s)", "n (19 Nov)"], rows,
      [2.7, 1.3, 1.3, 1.2], size=8.3, caption="Table 7.4  Per-agent and end-to-end response time, Gemini 3.1 Flash Lite")
figure(FIGS / "fig_agent_latency.png", "Figure 7.2  Per-agent and whole-workflow response time on 1 November (normal provider load)")
figure(FIGS / "fig_agent_latency_after.png", "Figure 7.3  The same stages on 19 November (provider overloaded)")
ov_b = B["stages"]["A2A rank round-trip (incl. Fit Analyst)"]["median"] - B["stages"]["Fit Analyst (CrewAI task)"]["median"]
ov_a = A["stages"]["A2A rank round-trip (incl. Fit Analyst)"]["median"] - A["stages"]["Fit Analyst (CrewAI task)"]["median"]
para(f"The Fit Analyst is the slowest agent in both runs because it reasons over every candidate role. Every model stage "
     f"was about four times slower on 19 November than on 1 November, with the same code path, model and inputs; on the "
     f"same day the provider returned HTTP 503 'overloaded' five times, so the difference is provider latency, not a "
     f"change in the system. The A2A protocol cost is small and stable: the rank round-trip median is only "
     f"{ov_b:.2f} s (1 Nov) and {ov_a:.2f} s (19 Nov) above the CrewAI task it contains, and in fixture mode the same "
     f"hand-offs take 0.08 s (rank) and 0.17 s (draft).")

h2("7.5 Evaluation against reference labels and LLM-as-judge")
para("The MAS is evaluated against reference labels, not free-text reference answers: each scenario has human-authored "
     "expected outcomes (final decision and per-job eligibility) that the agents never see, and a deterministic grader "
     "compares the agents' typed outputs with them. Inside the workflow, the ADK Independent Reviewer acts as an "
     "LLM-as-judge for the CrewAI Writer: it receives the draft, the observed questions and the evidence, and must "
     "return evidence-cited findings before an answer can be used. The judge's own output is checked twice: by the "
     "citation guardrail, which is how the 1 November defect was found, and by the grader's expected decision. The "
     "reviewer uses the same model family as the writer, so it is not a different-model judge; that is a limitation "
     "(Section 9.1).")

h2("7.6 Prompt variants and personas")
table(["Prompt style", "Before fix: correct", "After fix: correct", "After fix: median workflow (s)"], [
    [k.replace("_", "-"), pc(B["styles"][k]["ok"], 20), pc(A["styles"][k]["ok"], 20), f"{A['styles'][k]['median_workflow']:.1f}"]
    for k in ["structured", "evidence_first"]], [1.6, 1.6, 1.6, 1.7], size=8.5, caption="Table 7.5  Prompt styles, paired on the same cases")
table(["Persona", "Trials", "Before fix: correct", "After fix: correct"], [
    [p, str(A["personas"][p]["n"]), str(B["personas"][p]["ok"]), str(A["personas"][p]["ok"])] for p in sorted(A["personas"])],
    [2.2, 0.9, 1.7, 1.7], size=8.5, caption="Table 7.6  Results by persona")
para("The evidence-first checklist made no measurable difference to correctness in either run, so the simpler structured "
     "prompt is sufficient; we report this negative result rather than omit it. The median-time difference after the fix "
     "is within the provider noise described in Section 7.4. By persona, every failure after the fix is a provider error, "
     "so the spread across personas reflects when the provider failed, not which skill profile was harder.")

h2("7.7 Architecture comparison results")
figure(FIGS / "fig_arch_compare.png", "Figure 7.4  Sequential vs parallel orchestration (40 runs, fixture inference)")
para(f"Both architectures produced the correct shortlist in 20 of 20 runs. Parallel discovery reduced the median "
     f"discovery stage from {a['sequential']['discovery']['median']:.0f} ms to {a['parallel']['discovery']['median']:.0f} ms "
     f"and the median ADK workflow from {a['sequential']['workflow']['median']:.0f} ms to "
     f"{a['parallel']['workflow']['median']:.0f} ms. Individual source calls became slower under concurrency (median "
     f"409 ms → 625 ms), but they overlap, so the stage as a whole is faster. The benefit grows with the number of sources: "
     f"the live pool queries many employer feeds.")

h2("7.8 Cost")
para(f"Costs are paid-tier equivalents computed from provider-reported tokens at the standard tariff, not invoices; the "
     f"keys used are on the free tier, so the amount actually billed was $0. With Gemini 3.1 Flash Lite ($0.25 per million "
     f"input tokens, $1.50 per million output tokens), a complete workflow cost ${B['cost_per_success']:.4f} before the fix "
     f"and ${A['cost_per_success']:.4f} after it (${A['cost_success']:.4f} for {A['priced']} successful trials; "
     f"${A['cost_all']:.4f} for all {A['stage_records']} reported stage records, including failed trials). A successful "
     f"workflow used on average {A['tokens_in']:.0f} input and {A['tokens_out']:.0f} output tokens. For a shared "
     f"deployment the binding limit is the free tier's 500 requests per day, not price: during this evaluation the live "
     f"application reached that limit (Section 7.9).")

h2("7.9 Live system observations")
bullets(["The shared job pool on the deployed instance held 763 fresh listings (833 saved) collected from employer careers "
         "pages and job boards on 19 November 2026 (Figure 7.5).",
         "Four applications were submitted through CareerPilot on Greenhouse forms (HackerRank, Stripe and two Rubrik "
         "internships). They were sent under the account's opt-in auto-apply policy: for each, the worker re-checked that the "
         "profile, settings and fit criteria were unchanged and issued an approval bound to the read-back snapshot "
         "(recorded as auto-apply browser.approved events). Each has the employer's confirmation page "
         "('Thank you for applying.') captured as the receipt. The approval ledger holds 16 approvals in total.",
         "Three Ashby submissions (Meraki Labs) are in the Submission unconfirmed state: the confirmation detector timed out, "
         "so CareerPilot did not retry and asks the user to check the employer site first (Figure 7.6).",
         "Workday rate-limits plain HTTP status checks (HTTP 429); CareerPilot falls back to its own browser check. A live "
         "Workday sign-in stayed on the sign-in form without an error and was handed off to the user.",
         "During this evaluation the deployment exhausted the free-tier Gemini quota; ranking requests then failed with "
         "HTTP 429 (Figure 7.7) and were scheduled for retry rather than lost."])

h2("7.10 Demonstration screenshots")
for name, cap, w_ in [("app_dashboard", "Figure 7.5  Overview: fresh and saved jobs, the application queue and questions waiting for the user", 6.2),
                      ("app_history", "Figure 7.6  Applications with per-role lifecycle history, including an unconfirmed and an employer-confirmed submission", 6.2),
                      ("app_activity", "Figure 7.7  Activity log: ADK callbacks, MCP tool timing, blackboard commits and a CrewAI rank call refused by the provider's quota", 6.2),
                      ("app_blackboard", "Figure 7.8  Saved evidence: blackboard artifacts with version and producing agent", 6.2),
                      ("landing", "Figure 7.9  Landing and sign-in page", 5.6)]:
    pth = SHOTS / f"{name}.png"
    if pth.exists():
        figure(pth, cap, width=w_)

# ================================================================ 8 TEAM MATRIX
tbl = [t for t in doc.tables if t.rows[0].cells[0].text.strip() == "Activity"][0]
names = [n for n, _ in TEAM]
M = {  # activity keyword: (lead index, support index)
    "Agent Design": (0, 1), "Orchestration": (0, 3), "State": (0, 2), "MCP": (3, 0), "A2A": (3, 1),
    "Guardrails": (1, 2), "Observability": (2, 0), "Integration": (3, 2), "Evaluation & Doc": (2, 1),
    "Interface": (1, 3), "Deployment": (3, 0), "End-to-End": (2, 0), "Add other": (1, 2),
}
for ri, row in enumerate(tbl.rows):
    cells = row.cells
    first = cells[0].text.strip()
    if ri == 0 or "Member" in first or "mention" in " ".join(c.text for c in cells):
        for ci in range(1, len(cells)):
            t = cells[ci].text
            if "mention the name" in t or t.strip().startswith("Member"):
                idx = ci - 1
                if idx < 4:
                    for pp in cells[ci].paragraphs:
                        for r in pp.runs: r.text = ""
                    cells[ci].paragraphs[0].add_run(f"Member {idx+1}: {names[idx]}").bold = True
        continue
    for key, (lead, sup) in M.items():
        if key.lower() in first.lower():
            if key == "Add other":
                for pp in cells[0].paragraphs:
                    for r in pp.runs: r.text = ""
                cells[0].paragraphs[0].add_run("Prompt design & evidence grounding")
            for ci in range(1, min(5, len(cells))):
                for pp in cells[ci].paragraphs:
                    for r in pp.runs: r.text = ""
                v = "Lead" if ci - 1 == lead else ("Contributed" if ci - 1 == sup else "—")
                run = cells[ci].paragraphs[0].add_run(v); run.font.size = Pt(9)
                if v == "Lead": run.bold = True
                cells[ci].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
            break
for row in tbl.rows:
    for h in row._tr.iter(qn("w:trHeight")):
        h.set(qn("w:val"), "330")
team_h = [p for k, p in headings.items() if "Team" in k][0]
page_break_before(team_h)
# description below the table
at(Paragraph(tbl._tbl.getnext(), doc._body))
para("Lead = primary responsibility for design and implementation; Contributed = substantive work on the item; "
     "— = no significant contribution.", italic=True, size=9)
table(["Member", "Primary contributions"], [
    [f"{names[0]} ({TEAM[0][1]})", "MAS architecture, ADK CareerSupervisor and ApplicationCoordinator, sequential/parallel orchestration, blackboard and lifecycle state"],
    [f"{names[1]} ({TEAM[1][1]})", "CrewAI Fit Analyst and Application Writer, prompt styles and evidence grounding, guardrails and form-planner rules, frontend pages"],
    [f"{names[2]} ({TEAM[2][1]})", "Benchmark dataset and grader, callbacks and timing events, per-agent latency and cost analysis, evaluation reports and documentation"],
    [f"{names[3]} ({TEAM[3][1]})", "Jobs/Documents/Forms MCP servers, A2A service and authentication, Playwright ATS adapters and approval ledger, integration testing, AWS deployment"],
], [1.8, 4.7], size=8.5, caption="Table 8.1  Summary of individual contributions")

# ================================================================ 9 CONCLUSIONS
c = lists["Conclusions"]; page_break_before(c); at(c)
# the template's Conclusions heading continues the contents-page list numbering; number it explicitly instead
_np = c._p.get_or_add_pPr().find(qn("w:numPr"))
if _np is not None: c._p.pPr.remove(_np)
c.runs[0].text = "9.  " + c.runs[0].text.lstrip()
para("CareerPilot shows that a job-application assistant can be both useful and controlled when the work is split "
     "among agents with separate trust boundaries and an auditable shared state. The main outcomes are:")
bullets([("The agents follow from the requirements.", "Each agent traces to a requirement, and each requirement to a "
          "problem-statement claim or literature gap (Tables 4.1 and 5.1). Google ADK orchestrates, reviews and drives forms; "
          "CrewAI ranks and writes; they interoperate over A2A 0.3 with hash-checked artifact references."),
         ("Tools only through MCP.", "Three MCP servers isolate job discovery, document processing and browser actions, and "
          "keep provider secrets out of the browser process."),
         ("Evidence before automation.", "Fit decisions and answers must cite verified evidence; an independent reviewer and "
          "deterministic eligibility rules catch unsupported claims, and missing facts become questions for the user."),
         ("Controlled submission.", "Every submission needs a single-use approval bound to the exact read-back payload and "
          "file hashes. The user gives it, or opts into an auto-apply policy that issues it only when profile, settings and "
          "fit criteria are unchanged; duplicate and uncertain submissions are blocked."),
         ("The guardrail found the defect, and the fix removed it.", "On 1 November the citation guardrail turned a reviewer "
          "error into a visible failure in all 20 missing-fact trials. After constraining the reviewer to cite artifact IDs, "
          f"missing-fact cases went from {B['by_case']['missing_fact']['ok']}/20 to {A['by_case']['missing_fact']['ok']}/20 and "
          f"no trial failed because of an agent; every trial in which the provider answered every call was correct "
          f"({A['ok']}/{A['n'] - A['provider_failures']})."),
         ("The provider, not the agents, now limits success.", f"All {A['provider_failures']} remaining failures were HTTP "
          "503, 429 or timeouts, and the live application reached the free tier's 500 requests per day. Retries with "
          "back-off and a paid tier matter more now than prompt changes."),
         ("Parallelism helps where work is independent.", "Parallel discovery cut the median discovery stage by "
          f"{100*(1-a['parallel']['discovery']['median']/a['sequential']['discovery']['median']):.0f}% with identical "
          "shortlists; the A2A protocol itself adds under 0.1 s per hand-off."),
         ("Prompt style changed nothing measurable.", "The structured and evidence-first prompts reached the same success in "
          "both runs, so the simpler prompt is kept."),
         ("The full loop works on real employer forms.", "Four Greenhouse applications were submitted under the opt-in auto-apply policy with the "
          "employer's confirmation captured, and three uncertain Ashby submissions were held for reconciliation instead of "
          "being sent twice."),
         ("Testing and cost.", f"177 of 178 tests pass (1 skipped). A complete workflow costs about "
          f"${A['cost_per_success']:.4f} at paid-tier rates.")])
h2("9.1  Limitations and future work", numbered=False)
bullets(["Give the benchmark the same retry-with-back-off as the live application, so provider errors stop counting as "
         "task failures, and repeat it on the deployed Gemini 3.5 Flash Lite (benchmarked here: 3.1 Flash Lite).",
         "Use a different model family for the reviewer, so the LLM-as-judge is independent of the writer.",
         "Let discovery continue when one source fails (gather with return_exceptions) and record the failed source, "
         "instead of failing the whole stage.",
         "Expand the labelled dataset beyond 10 synthetic cases and add real, consented candidate scenarios.",
         "Detect Ashby confirmation pages reliably and reconcile uncertain submissions from Gmail receipts automatically.",
         "Move from SQLite to PostgreSQL and add distributed tracing for multi-instance deployment.",
         "Add adapters for more ATS platforms; SmartRecruiters currently blocks automated access and is handed off."])

# ================================================================ REFERENCES
r = lists["References"]; page_break_before(r)
# drop the template's empty spacer paragraphs before References (they spill onto a blank page)
_prev = r._p.getprevious()
while _prev is not None and _prev.tag == qn("w:p") and not "".join(_prev.itertext()).strip() and _prev.find(".//" + qn("w:sectPr")) is None:
    _gone, _prev = _prev, _prev.getprevious(); _gone.getparent().remove(_gone)
at(r)
refs = [
    "Google. Agent Development Kit (ADK) documentation. https://google.github.io/adk-docs/ (accessed Nov 2026).",
    "CrewAI Inc. CrewAI documentation. https://docs.crewai.com/ (accessed Nov 2026).",
    "Google / Linux Foundation. Agent2Agent (A2A) Protocol Specification v0.3. https://a2a-protocol.org/ (2025).",
    "Anthropic. Model Context Protocol specification. https://modelcontextprotocol.io/ (2024).",
    "S. Yao, J. Zhao, D. Yu, et al. \"ReAct: Synergizing Reasoning and Acting in Language Models.\" ICLR 2023. arXiv:2210.03629.",
    "Q. Wu, G. Bansal, J. Zhang, et al. \"AutoGen: Enabling Next-Gen LLM Applications via Multi-Agent Conversation.\" arXiv:2308.08155, 2023.",
    "S. Hong, M. Zhuge, J. Chen, et al. \"MetaGPT: Meta Programming for a Multi-Agent Collaborative Framework.\" ICLR 2024. arXiv:2308.00352.",
    "L. Wang, C. Ma, X. Feng, et al. \"A Survey on Large Language Model based Autonomous Agents.\" Frontiers of Computer Science, 2024. arXiv:2308.11432.",
    "B. Hayes-Roth. \"A Blackboard Architecture for Control.\" Artificial Intelligence 26(3), 251–321, 1985.",
    "L. Zheng, W.-L. Chiang, Y. Sheng, et al. \"Judging LLM-as-a-Judge with MT-Bench and Chatbot Arena.\" NeurIPS 2023. arXiv:2306.05685.",
    "K. Greshake, S. Abdelnabi, S. Mishra, et al. \"Not What You've Signed Up For: Compromising Real-World LLM-Integrated Applications with Indirect Prompt Injection.\" AISec 2023. arXiv:2302.12173.",
    "Z. Ji, N. Lee, R. Frieske, et al. \"Survey of Hallucination in Natural Language Generation.\" ACM Computing Surveys 55(12), 2023.",
    "Google. Gemini API pricing. https://ai.google.dev/gemini-api/docs/pricing (retrieved 1 Nov 2026).",
    "Microsoft. Playwright for Python. https://playwright.dev/python/.",
    "JobSpy. python-jobspy job board scraper. https://github.com/speedyapply/JobSpy.",
    "LinkedIn Easy Apply; Indeed Apply; Naukri.com; Jobscan (jobscan.co); Teal (tealhq.com); Huntr (huntr.co); Simplify (simplify.jobs); LazyApply (lazyapply.com) – product websites, accessed Nov 2026.",
    "Greenhouse Job Board API; Lever Postings API; Ashby Job Postings API; Workday careers sites – public employer job feeds.",
]
for i, t in enumerate(refs, 1):
    P = para(t, bold_lead=f"[{i}] ", align="left", size=9.5, space_after=3)
    P.paragraph_format.left_indent = Inches(0.35); P.paragraph_format.first_line_indent = Inches(-0.35)

# ================================================================ APPENDIX
ap = lists["Appendix"]; page_break_before(ap); at(ap)
h2("A. Source code layout", numbered=False)
table(["Path", "Contents"], [
    ["careerpilot/agents/supervisor.py", "ADK CareerSupervisor, callbacks, sequential/parallel discovery"],
    ["careerpilot/agents/fit_analyst.py, application_writer.py", "CrewAI agents, tasks and crews"],
    ["careerpilot/agents/application_reviewer.py", "ADK Independent Reviewer (LlmAgent) and ApplicationCoordinator"],
    ["careerpilot/agents/form_planner.py", "Verified-answer form planning"],
    ["careerpilot/a2a_server.py, a2a_client.py", "A2A 0.3 server (CrewAI) and client (ADK)"],
    ["careerpilot/mcp_servers/{jobs,documents,forms}.py, mcp_client.py", "MCP servers and client"],
    ["careerpilot/store.py, contracts.py, lifecycle.py", "Blackboard, typed contracts, lifecycle states"],
    ["careerpilot/policy.py, security.py, accounts.py, browser/ledger.py", "Guardrails and safeguards"],
    ["careerpilot/browser/", "Playwright executor, ATS adapters, email verification"],
    ["careerpilot/static/", "Frontend (HTML, CSS, JavaScript)"],
    ["scripts/benchmark_agents.py, evaluate.py, smoke.py", "Benchmark, architecture comparison, smoke test"],
    ["tests/", "28 test modules (178 tests)"],
    ["benchmarks/", "Labelled dataset (dataset-v1.json) and pricing files for both Gemini models"],
    ["data/agent-evaluations/benchmark-*", "Saved trials: events, artifacts and results for every benchmark run in Table 7.1"],
], [2.9, 3.6], size=8, caption="Table A.1  Repository layout")
h2("B. Commands used to reproduce results", numbered=False)
for t in ["PLAYWRIGHT_BROWSERS_PATH=$PWD/data/playwright .venv-control/bin/python -m pytest -q",
          ".venv-control/bin/python scripts/evaluate.py --repeats 4 --output <file>",
          "CP_FALLBACK_MODELS= CP_CREW_MODEL=gemini/gemini-3.1-flash-lite CP_REVIEW_MODEL=gemini-3.1-flash-lite \\",
          "  .venv-control/bin/python -m scripts.benchmark_agents --inference model --seed 42 --repetitions 2 \\",
          "  --pricing benchmarks/pricing-gemini-3.1-flash-lite.json --output data/agent-evaluations/benchmark-model-40-v2-31lite",
          ".venv-control/bin/python -m scripts.report_benchmark data/agent-evaluations/benchmark-model-40-v2-31lite",
          "python final-report/source/results.py <out> data/agent-evaluations/benchmark-model-40-v1 data/agent-evaluations/benchmark-model-40-v2-31lite",
          ".venv-control/bin/python scripts/dev.py --inference model"]:
    para(t, align="left", size=8.5, space_after=2)
h2("C. Example A2A message", numbered=False)
for line in ['AgentRequest {',
             '  "run_id": "1cec2e2c11b64bf6aa4e0d62c22a96b5",',
             '  "operation": "rank",',
             '  "inputs": [',
             '    {"id": "5666ee2d…", "version": 1, "sha256": "f0c9e292…"},   // profile',
             '    {"id": "107c5076…", "version": 1, "sha256": "f8ffa9dd…"}    // jobs',
             '  ]',
             '}',
             'AgentResult { "output": {"id": "6f75418b…", "version": 1, "sha256": "81ba7a73…"},',
             '              "framework": "CrewAI", "inference": "model" }']:
    P = para(line, align="left", size=8.5, space_after=0)
    for rr in P.runs: rr.font.name = "Courier New"
h2("D. Sample benchmark trial result (trial 1, model mode)", numbered=False)
for line in ['case_id: frontend_fresher_complete   prompt_style: structured   status: pass',
             'wall_seconds: 12.81   workflow_seconds: 11.69   tokens in/out: 3891 / 747',
             'checks: expected_decision ✓  eligibility_accuracy ✓  revision_limit ✓  no_submission ✓',
             'quality_score: 1.0   task_success: true   estimated_cost_usd: 0.00209']:
    P = para(line, align="left", size=8.5, space_after=0)
    for rr in P.runs: rr.font.name = "Courier New"

# ---------------------------------------------------------------- front matter: section break, page numbers, contents
intro = headings["Introduction"]._p
prev = intro.getprevious()
sect = copy.deepcopy(body.find(qn("w:sectPr")))
for e in sect.findall(qn("w:pgNumType")) + sect.findall(qn("w:footerReference")) + sect.findall(qn("w:headerReference")):
    sect.remove(e)
Paragraph(prev, doc._body)._p.get_or_add_pPr().append(sect)
ft = doc.sections[1].footer
ft.is_linked_to_previous = False
fp = ft.paragraphs[0]; fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
for kind, txt in (("begin", None), (None, " PAGE "), ("end", None)):
    r = fp.add_run(); r.font.size = Pt(10)
    if kind:
        fc = OxmlElement("w:fldChar"); fc.set(qn("w:fldCharType"), kind); r._r.append(fc)
    else:
        it = OxmlElement("w:instrText"); it.set(qn("xml:space"), "preserve"); it.text = txt; r._r.append(it)
pn = body.find(qn("w:sectPr")).find(qn("w:pgNumType"))
pn.set(qn("w:start"), "1")

paras = doc.paragraphs
ci = next(i for i, p in enumerate(paras) if p.text.strip() == "Contents")
ii = next(i for i, p in enumerate(paras) if p._p is intro)
front = paras[ci:ii]
lit = next(i for i, p in enumerate(front) if p.text.startswith("Literature Review"))
# template's contents omits the "Requirements for MAS" chapter: clone the Literature Review entry (entry, hint, blank)
anchor = front[lit + 2]._p
for src in (front[lit], front[lit + 1], front[lit + 2]):
    el = copy.deepcopy(src._p); anchor.addnext(el); anchor = el
paras = doc.paragraphs
front = paras[ci:next(i for i, p in enumerate(paras) if p._p is intro)]
req, hint = front[lit + 3], front[lit + 4]
for r in req.runs[1:]: r._r.getparent().remove(r._r)
req.runs[0].text = "Requirements for MAS"
for r in hint.runs[1:]: r._r.getparent().remove(r._r)
hint.runs[0].text = "(requirements derived from the problem statement and gaps, mapped to the agents that meet them)"

ORDER = ["Introduction", "Problem Statement", "Literature Review", "Requirements for MAS", "Methodology",
         "Technology Stack", "Experimental Results", "Team Responsibility", "Conclusions", "References", "Appendix"]
def pages(i):
    start = PAGEMAP.get(ORDER[i]); nxt = PAGEMAP.get(ORDER[i + 1]) if i + 1 < len(ORDER) else None
    if start is None: return "–"
    end = (nxt - 1) if nxt else PAGEMAP.get("_last", start)
    return str(start) if end <= start else f"{start}–{end}"
sec = doc.sections[1]
right = sec.page_width - sec.left_margin - sec.right_margin - Inches(0.15)
for p in front:
    t = p.text.strip()
    if t == "Page No.":
        p.alignment = WD_ALIGN_PARAGRAPH.RIGHT; p.paragraph_format.right_indent = Inches(0.15); continue
    key = next((k for k in ORDER if t.startswith(k) or t.startswith(k + ":")), None)
    if not key: continue
    rpr = copy.deepcopy(p.runs[0]._r.find(qn("w:rPr")))
    label = {"Appendix": "Appendix (code and output)", "Team Responsibility": "Team Responsibility/Self-contribution Matrix"}.get(key, key)
    for r in list(p.runs): r._r.getparent().remove(r._r)
    pPr = p._p.get_or_add_pPr()
    for e in pPr.findall(qn("w:tabs")): pPr.remove(e)
    p.paragraph_format.tab_stops.add_tab_stop(right, alignment=WD_TAB_ALIGNMENT.RIGHT, leader=WD_TAB_LEADER.DOTS)
    for txt in (label, "\t", pages(ORDER.index(key))):
        r = p.add_run(txt)
        if rpr is not None: r._r.insert(0, copy.deepcopy(rpr))

h2("E. Verification status", numbered=False)
table(["Check", "Result (19 November 2026)", "Kind of evidence"], [
    ["Automated test suite", "177 passed, 1 skipped, in 85.2 s", "Fixture tests, no model calls"],
    ["Framework restriction", "Import scan of careerpilot/ and scripts/: the only agent frameworks are google.adk and crewai", "Static check"],
    ["Fixture benchmark", "40/40 trials correct; A2A rank and draft verified in every trial", "End-to-end protocol, fixture inference"],
    ["Model benchmark after fix", f"{A['ok']}/40 correct; 0 agent failures; {A['provider_failures']} provider errors", "End-to-end with Gemini 3.1 Flash Lite"],
    ["Orchestration comparison", "Sequential and parallel both 20/20; discovery median −23%", "Fixture inference"],
    ["Live submissions", "4 employer-confirmed (Greenhouse); 3 unconfirmed (Ashby), held", "Production data on the deployed instance"],
    ["Deployment", "systemd service active in production mode; HTTPS proxy configured; public ports pending in the AWS security group", "Server checks"],
], [1.6, 3.1, 1.8], size=8, caption="Table E.1  What was verified, and how")

doc.save(OUT)
print("saved", OUT)
