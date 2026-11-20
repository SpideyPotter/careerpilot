// Build the CareerPilot final-evaluation deck (slides 0-14 + one backup slide).
// Usage: node build_deck.js <final-report-dir> <out.pptx> <pptx-skill-dir>
const path = require("path");
const fs = require("fs");
const pptxgen = require("pptxgenjs");
const React = require("react");
const ReactDOMServer = require("react-dom/server");
const sharp = require("sharp");
const fa = require("react-icons/fa");

const [, , DIR, OUT, SKILL] = process.argv;
const { applyTheme } = require(path.join(SKILL, "scripts/apply_theme.js"));
const FIG = (f) => path.join(DIR, "figures", f);
const SHOT = (f) => path.join(DIR, "screenshots", f);
const R = JSON.parse(fs.readFileSync(FIG("results.json"), "utf8"));
const N = JSON.parse(fs.readFileSync(FIG("fig_numbers.json"), "utf8"));
const B = R.before, A = R.after;

// ---------------------------------------------------------------- theme
const THEME = {
  name: "CareerPilot",
  headFontFace: "Cambria",
  bodyFontFace: "Calibri",
  colors: {
    dk1: "1A2B24", lt1: "FFFFFF", dk2: "17432F", lt2: "EEF4F0",
    accent1: "2E7D5B", accent2: "E3A13B", accent3: "C8553D", accent4: "4A6FA5",
    accent5: "6BA368", accent6: "8A939B", hlink: "2E7D5B", folHlink: "4A6FA5",
  },
};
const K = { ink: "1A2B24", green: "17432F", mid: "2E7D5B", mint: "EEF4F0", amber: "E3A13B", red: "C8553D",
  blue: "4A6FA5", crew: "6BA368", gray: "8A939B", line: "D5DED9", white: "FFFFFF", soft: "5B6B63" };

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.333 x 7.5 in
pres.title = "CareerPilot - Final Project Evaluation";
pres.author = "Ravindra Reddy, Sai Siddhartha, Sirisha, Abhiram";
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
const W = 13.333, M = 0.6;

pres.defineSlideMaster({
  title: "CP_DARK", background: { color: K.green },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: M, y: 2.0, w: W - 2 * M, h: 1.6, fontFace: "Cambria",
      fontSize: 40, bold: true, color: K.white, valign: "bottom", align: "left", margin: 0 }, text: "" } },
  ],
});
pres.defineSlideMaster({
  title: "CP_DARK_TOP", background: { color: K.green },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: M, y: 0.35, w: W - 2 * M - 1.2, h: 0.8, fontFace: "Cambria",
      fontSize: 30, bold: true, color: K.white, valign: "middle", align: "left", margin: 0 }, text: "" } },
  ],
});
pres.defineSlideMaster({
  title: "CP_CONTENT", background: { color: K.white },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: M, y: 0.35, w: W - 2 * M - 1.2, h: 0.8, fontFace: "Cambria",
      fontSize: 30, bold: true, color: K.green, valign: "middle", align: "left", margin: 0 }, text: "" } },
    { text: { text: "CareerPilot · Agentic AI (CSE3101) · BML Munjal University",
      options: { x: M, y: 7.05, w: 7, h: 0.3, fontSize: 10, color: K.gray, fontFace: "Calibri", margin: 0 } } },
  ],
});

// ---------------------------------------------------------------- helpers
async function icon(Comp, color, size = 256) {
  const svg = ReactDOMServer.renderToStaticMarkup(React.createElement(Comp, { color: "#" + color, size: String(size) }));
  const buf = await sharp(Buffer.from(svg)).png().toBuffer();
  return "image/png;base64," + buf.toString("base64");
}
async function badge(slide, Comp, x, y, d, fill, fg = K.white, name = "badge") {
  slide.addShape(pres.shapes.OVAL, { x, y, w: d, h: d, fill: { color: fill }, line: { color: fill }, objectName: name + " circle" });
  const p = d * 0.24;
  slide.addImage({ data: await icon(Comp, fg), x: x + p, y: y + p, w: d - 2 * p, h: d - 2 * p, objectName: name + " icon" });
}
function num(slide, n, dark = false) {
  slide.addText(`${n}`, { x: W - M - 1.0, y: 7.0, w: 1.0, h: 0.35, fontSize: 11, align: "right", margin: 0,
    color: dark ? "B9CFC3" : K.gray, isTextBox: true, objectName: "slide number" });
}
function txt(slide, text, o) {
  slide.addText(text, { fontFace: "Calibri", color: K.ink, margin: 0, isTextBox: true, valign: "top", ...o });
}
function card(slide, x, y, w, h, fill = K.mint, name = "card") {
  slide.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.08, fill: { color: fill }, line: { color: fill }, objectName: name });
}
function fitImage(file, maxW, maxH, ratio) {
  let w = maxW, h = maxW / ratio;
  if (h > maxH) { h = maxH; w = maxH * ratio; }
  return { w, h };
}
const head = (t) => ({ text: t, options: { bold: true, color: K.white, fill: { color: K.green }, fontSize: 12, valign: "middle" } });
const cell = (t, o = {}) => ({ text: t, options: { fontSize: 12, color: K.ink, valign: "middle", ...o } });
const tableOpts = (x, y, w, colW, extra = {}) => ({ x, y, w, colW, fontFace: "Calibri", border: { type: "solid", pt: 0.75, color: K.line },
  margin: [0.04, 0.07, 0.04, 0.07], autoPage: false, ...extra });

(async () => {
  const S = {};
  // ================================================================ 0 TITLE
  pres.addSection({ title: "Introduction" });
  let s = pres.addSlide({ masterName: "CP_DARK", sectionTitle: "Introduction" });
  s.addText("CareerPilot", { placeholder: "title" });
  txt(s, "An evidence-grounded multi-agent job application assistant built with Google ADK and CrewAI",
    { x: M, y: 3.7, w: 8.2, h: 0.9, fontSize: 20, color: "D8E6DE", italic: true });
  const team = [["Ravindra Reddy", "230480"], ["Sai Siddhartha", "230634"], ["Sirisha", "230643"], ["Abhiram", "230633"]];
  team.forEach(([n, e], i) => {
    txt(s, [{ text: n, options: { bold: true, fontSize: 16, color: K.white, breakLine: true } },
             { text: e, options: { fontSize: 13, color: "B9CFC3" } }], { x: M + i * 2.35, y: 5.05, w: 2.2, h: 0.75 });
  });
  txt(s, "Agentic AI (CSE3101) · Department of Computer Science and Engineering · BML Munjal University · November 2026",
    { x: M, y: 6.35, w: 11, h: 0.4, fontSize: 12, color: "B9CFC3" });
  await badge(s, fa.FaRoute, W - M - 2.3, 1.1, 2.3, K.mid, K.white, "title badge");
  num(s, 0, true);
  s.addNotes("CareerPilot finds jobs from employer careers pages and boards, ranks them against verified evidence, " +
    "fills employer forms, and submits only behind an approval bound to the exact payload. Built with ADK and CrewAI.");

  // ================================================================ 1 PROBLEM / OBJECTIVES
  s = pres.addSlide({ masterName: "CP_CONTENT", sectionTitle: "Introduction" });
  s.addText("Problem statement and objectives", { placeholder: "title" });
  txt(s, "Applying for jobs is many small, error-prone steps. One LLM prompt that “finds jobs and applies” can invent " +
    "qualifications, ignore hard constraints, obey text hidden in a listing, or submit something the candidate never saw.",
    { x: M, y: 1.3, w: W - 2 * M, h: 0.8, fontSize: 16, color: K.soft });
  const P = [
    [fa.FaSearch, "P1 · Fragmented discovery", "Roles are spread over careers pages, ATS feeds and boards; duplicates and stale posts"],
    [fa.FaBalanceScale, "P2 · Unreliable fit", "Keyword matching misses experience, location and authorisation rules"],
    [fa.FaKeyboard, "P3 · Error-prone forms", "Every ATS asks the same facts differently; generated answers can invent facts"],
    [fa.FaUserShield, "P4 · No control or audit", "Auto-apply tools submit without showing the payload, and can submit twice"],
  ];
  for (let i = 0; i < 4; i++) {
    const x = M + (i % 2) * 6.15, y = 2.3 + Math.floor(i / 2) * 1.55;
    card(s, x, y, 5.95, 1.35, K.mint, "problem card");
    await badge(s, P[i][0], x + 0.25, y + 0.3, 0.75, K.mid, K.white, "problem");
    txt(s, [{ text: P[i][1], options: { bold: true, fontSize: 16, color: K.green, breakLine: true } },
            { text: P[i][2], options: { fontSize: 14 } }], { x: x + 1.2, y: y + 0.2, w: 4.55, h: 1.0, valign: "middle" });
  }
  card(s, M, 5.55, W - 2 * M, 1.25, "FFF6E5", "objective card");
  await badge(s, fa.FaBullseye, M + 0.25, 5.8, 0.75, K.amber, K.white, "objective");
  txt(s, [{ text: "Objective  ", options: { bold: true, fontSize: 16, color: K.green } },
          { text: "a multi-agent system that keeps a fresh job pool, assesses fit from verified evidence, fills only inspected " +
            "form fields from verified facts, asks the user when a fact is missing, and submits only behind an approval bound to " +
            "the exact read-back. Users: final-year students and early-career candidates.", options: { fontSize: 14 } }],
    { x: M + 1.2, y: 5.65, w: W - 2 * M - 1.4, h: 1.05, valign: "middle" });
  num(s, 1);
  s.addNotes("Four problems P1-P4. Each later requirement and agent traces back to one of these or to a literature gap.");

  // ================================================================ 2 LITERATURE
  s = pres.addSlide({ masterName: "CP_CONTENT", sectionTitle: "Introduction" });
  s.addText("Literature review", { placeholder: "title" });
  const lit = [
    ["LinkedIn Easy Apply · Indeed Apply", "One-click apply inside one platform", "No cross-site pool; no fit explanation", "G1, G4"],
    ["Naukri · Indeed · LinkedIn (JobSpy)", "Large listing volume and filters", "Duplicates and stale posts; untrusted text", "G1, G6"],
    ["Jobscan", "Resume-to-JD keyword score", "Keyword overlap only; no hard eligibility rules", "G2"],
    ["Teal · Huntr", "Application tracking", "User still finds, judges and fills each form", "G1"],
    ["Simplify Copilot", "Autofill of common ATS fields", "Doesn't judge fit or verify free-text answers", "G3"],
    ["LazyApply · auto-apply bots", "Mass applications, generated answers", "No evidence grounding; no payload approval", "G3, G4"],
    ["ReAct · AutoGen · MetaGPT [5–7]", "Reasoning with tools; role-based agents", "One framework; free-form messages; weak provenance", "G5"],
    ["LLM-as-judge · prompt injection [10, 11]", "Scalable judging; injection threat model", "Judges share bias; tool agents read injected text", "G3, G6"],
  ];
  s.addTable([[head("Product / research"), head("What it offers"), head("What it does not do"), head("Gap")],
    ...lit.map((r, i) => r.map((t, j) => cell(t, { fill: { color: i % 2 ? K.white : K.mint }, bold: j === 0, color: j === 3 ? K.mid : K.ink })))],
    tableOpts(M, 1.3, W - 2 * M, [3.4, 3.2, 4.4, 1.13], { rowH: 0.42 }));
  const gaps = [["G1", "No unified, de-duplicated pool"], ["G2", "No hard eligibility rules"], ["G3", "Answers never verified"],
    ["G4", "No payload-bound approval"], ["G5", "Weak cross-framework provenance"], ["G6", "Exposed to prompt injection"]];
  gaps.forEach(([g, t], i) => {
    const x = M + i * 2.04;
    card(s, x, 5.45, 1.9, 1.35, "FFF6E5", "gap chip");
    txt(s, [{ text: g, options: { bold: true, fontSize: 18, color: K.amber, breakLine: true } }, { text: t, options: { fontSize: 13 } }],
      { x: x + 0.15, y: 5.55, w: 1.65, h: 1.2 });
  });
  num(s, 2);
  s.addNotes("One table of products and research; the right column names the gap each leaves. Gaps G1-G6 drive the requirements.");

  // ================================================================ 3 REQUIREMENTS
  s = pres.addSlide({ masterName: "CP_CONTENT", sectionTitle: "Introduction" });
  s.addText("Agent requirements", { placeholder: "title" });
  const reqs = [
    ["R1", "Collect and de-duplicate jobs from careers pages and boards", "P1 · G1", "CareerSupervisor discovery + Jobs MCP"],
    ["R2", "Extract resume facts; the user confirms them before use", "P2, P3 · G3", "Documents MCP server"],
    ["R3", "Rank with hard eligibility rules and an explanation", "P2 · G2", "Fit Analyst (CrewAI)"],
    ["R4", "Write answers only from verified claims", "P3 · G3", "Application Writer (CrewAI)"],
    ["R5", "Check every claim independently; at most one revision", "P3 · G3", "Reviewer (ADK) + ApplicationCoordinator"],
    ["R6", "Inspect, fill and read back real ATS forms", "P3", "Form planner + browser executor"],
    ["R7", "Approval bound to the exact payload; no duplicates", "P4 · G4", "Approval ledger"],
    ["R8", "Hash-checked shared state across frameworks", "G5", "Blackboard + A2A artifact references"],
    ["R9", "Keep untrusted text away from privileged tools", "G6", "Guardrails; MCP environment allow-list"],
    ["R10", "Ask for missing answers; show each role's state", "P3, P4", "Notifications + job lifecycle"],
    ["R11", "Measure success, latency and cost per agent", "Objective O6", "Callbacks, timing events, benchmark"],
  ];
  s.addTable([[head("Req"), head("Requirement"), head("Maps to"), head("Agent / component created")],
    ...reqs.map((r, i) => r.map((t, j) => cell(t, { fill: { color: i % 2 ? K.white : K.mint }, bold: j === 0 || j === 3,
      color: j === 3 ? K.green : j === 2 ? K.mid : K.ink })))],
    tableOpts(M, 1.3, W - 2 * M, [0.75, 5.35, 1.75, 4.28], { rowH: 0.43 }));
  txt(s, "P = problem (slide 1)   ·   G = literature gap (slide 2)   ·   every agent exists because of a requirement",
    { x: M, y: 6.55, w: 10, h: 0.35, fontSize: 12, color: K.soft, italic: true });
  num(s, 3);
  s.addNotes("Each requirement is mapped to a problem, a gap, or both, and produced one agent or component.");

  // ================================================================ 4 ARCHITECTURE
  pres.addSection({ title: "Design" });
  s = pres.addSlide({ masterName: "CP_CONTENT", sectionTitle: "Design" });
  s.addText("Multi-agent architecture", { placeholder: "title" });
  let d = fitImage(null, 7.9, 5.65, 1.412);
  s.addImage({ path: FIG("fig_architecture.png"), x: M, y: 1.25, w: d.w, h: d.h, objectName: "architecture diagram",
    altText: "End-to-end CareerPilot architecture: ADK control process, CrewAI research service over A2A, MCP servers, blackboard" });
  const ax = M + d.w + 0.35, aw = W - M - ax;
  const arch = [
    [fa.FaSitemap, "Hierarchical (chosen)", "The ADK CareerSupervisor owns each run and is the only agent that delegates"],
    [fa.FaStream, "Sequential stages", "profile → jobs → matches → shortlist: each stage needs the previous artifact"],
    [fa.FaCodeBranch, "Parallel fan-out", "Independent job sources are queried concurrently, then joined and de-duplicated"],
    [fa.FaRedo, "Bounded loop", "Writer → Reviewer, at most one revision, then pass, stop or ask the user"],
  ];
  for (let i = 0; i < 4; i++) {
    const y = 1.3 + i * 1.38;
    card(s, ax, y, aw, 1.22, K.mint, "orchestration card");
    await badge(s, arch[i][0], ax + 0.18, y + 0.3, 0.62, i === 0 ? K.amber : K.mid, K.white, "orchestration");
    txt(s, [{ text: arch[i][1], options: { bold: true, fontSize: 15, color: K.green, breakLine: true } },
            { text: arch[i][2], options: { fontSize: 13 } }], { x: ax + 0.95, y: y + 0.12, w: aw - 1.1, h: 1.0, valign: "middle" });
  }
  num(s, 4);
  s.addNotes("Two services: the ADK control process and the CrewAI research service, joined by A2A. Tools sit behind MCP; " +
    "shared state is the blackboard. Orchestration: hierarchical supervisor over sequential stages with a parallel fan-out.");

  // ================================================================ 5 ARCHITECTURE EVALUATION
  s = pres.addSlide({ masterName: "CP_CONTENT", sectionTitle: "Design" });
  s.addText("Architecture evaluation", { placeholder: "title" });
  const ar = N.arch, pct = (k) => Math.round(100 * (1 - ar.parallel[k].median / ar.sequential[k].median));
  txt(s, "Compared: sequential vs parallel discovery under the same ADK supervisor · 40 runs (5 profiles × 2 architectures × 4 repetitions, alternating order)",
    { x: M, y: 1.25, w: W - 2 * M, h: 0.5, fontSize: 14, color: K.soft });
  s.addChart(pres.charts.BAR, [
    { name: "Sequential", labels: ["Discovery stage", "Whole ADK workflow"], values: [Math.round(ar.sequential.discovery.median), Math.round(ar.sequential.workflow.median)] },
    { name: "Parallel (chosen)", labels: ["Discovery stage", "Whole ADK workflow"], values: [Math.round(ar.parallel.discovery.median), Math.round(ar.parallel.workflow.median)] },
  ], { x: M, y: 1.85, w: 6.6, h: 4.95, barDir: "col", barGrouping: "clustered", chartColors: [K.gray, K.mid],
    showTitle: true, title: "Median time (ms), fixture inference", titleFontSize: 14, titleColor: K.ink, titleFontFace: "+mn-lt",
    showValue: true, dataLabelPosition: "outEnd", dataLabelFontSize: 12, dataLabelColor: K.ink, dataLabelFontFace: "+mn-lt",
    catAxisLabelColor: K.soft, catAxisLabelFontSize: 12, catAxisLabelFontFace: "+mn-lt", valAxisLabelColor: K.soft,
    valAxisLabelFontSize: 11, valAxisLabelFontFace: "+mn-lt", valGridLine: { color: "E3E9E6", size: 0.5 }, catGridLine: { style: "none" },
    showLegend: true, legendPos: "b", legendFontSize: 12, legendFontFace: "+mn-lt", legendColor: K.ink, objectName: "architecture chart" });
  const stats = [[`−${pct("discovery")}%`, "discovery stage median"], [`−${pct("workflow")}%`, "whole workflow median"], ["20 / 20", "correct shortlists in both"]];
  stats.forEach(([v, l], i) => {
    const x = 7.55 + i * 1.75;
    txt(s, [{ text: v, options: { bold: true, fontSize: 30, color: i < 2 ? K.mid : K.green, fontFace: "Cambria", breakLine: true } },
            { text: l, options: { fontSize: 12, color: K.soft } }], { x, y: 1.9, w: 1.65, h: 1.3 });
  });
  card(s, 7.55, 3.45, W - M - 7.55, 2.75, K.mint, "why card");
  txt(s, [
    { text: "Why parallel discovery", options: { bold: true, fontSize: 16, color: K.green, breakLine: true } },
    { text: "Job sources are independent, so they can overlap: faster at identical accuracy", options: { bullet: true, fontSize: 14, breakLine: true, paraSpaceAfter: 6 } },
    { text: "Why a deterministic supervisor", options: { bold: true, fontSize: 16, color: K.green, breakLine: true } },
    { text: "Later stages depend on each other, so a fixed order adds no cost or randomness", options: { bullet: true, fontSize: 14, breakLine: true } },
    { text: "Every transition is logged and every stage restartable, which the approval and duplicate checks need", options: { bullet: true, fontSize: 14 } },
  ], { x: 7.8, y: 3.6, w: W - M - 8.05, h: 2.5 });
  num(s, 5);
  s.addNotes("Both modes are implemented behind one request field and were measured. Same shortlist every run; " +
    "parallel is faster because sources overlap. Honest caveat: one failing source fails the stage in both modes.");

  // ================================================================ 6 MCP
  s = pres.addSlide({ masterName: "CP_CONTENT", sectionTitle: "Design" });
  s.addText("Agent–tool communication through MCP", { placeholder: "title" });
  d = fitImage(null, 7.7, 5.6, 1.763);
  s.addImage({ path: FIG("fig_mcp.png"), x: M, y: 1.45, w: d.w, h: d.h, objectName: "mcp diagram",
    altText: "Agents call three FastMCP stdio servers through mcp_client.call_tool; results are validated and committed to the blackboard" });
  const mx = M + d.w + 0.35, mw = W - M - mx;
  const servers = [
    [fa.FaBriefcase, "Jobs server", "search_jobs · search_jobspy", "Employer careers feeds, JobSpy boards"],
    [fa.FaFileAlt, "Documents server", "validate_profile · extract_pdf_text", "Resume PDF parsing (pypdf)"],
    [fa.FaWpforms, "Forms server", "inspect · fill · read_back · upload · submit", "Playwright Chromium on employer sites"],
  ];
  for (let i = 0; i < 3; i++) {
    const y = 1.3 + i * 1.42;
    card(s, mx, y, mw, 1.27, K.mint, "server card");
    await badge(s, servers[i][0], mx + 0.18, y + 0.3, 0.65, K.amber, K.white, "server");
    txt(s, [{ text: servers[i][1], options: { bold: true, fontSize: 15, color: K.green, breakLine: true } },
            { text: servers[i][2], options: { fontSize: 13, fontFace: "Courier New", breakLine: true } },
            { text: servers[i][3], options: { fontSize: 12, color: K.soft } }], { x: mx + 1.0, y: y + 0.1, w: mw - 1.1, h: 1.1, valign: "middle" });
  }
  txt(s, [{ text: "Every call: ", options: { bold: true, color: K.green } },
          { text: "stdio transport, timed and logged, result validated with Pydantic, committed to the blackboard; subprocess environment allow-listed so API keys never reach tools" }],
    { x: mx, y: 5.6, w: mw, h: 1.2, fontSize: 13 });
  num(s, 6);
  s.addNotes("Three FastMCP servers. Be precise in the viva: the supervisor's discovery and profile checks call Jobs and Documents over MCP; " +
    "the Forms server exposes the browser actions as MCP tools, while the live application worker drives the same executor in-process.");

  // ================================================================ 7 MESSAGING / A2A
  s = pres.addSlide({ masterName: "CP_CONTENT", sectionTitle: "Design" });
  s.addText("Messaging pattern and agent-to-agent communication", { placeholder: "title" });
  d = fitImage(null, 8.6, 4.75, 1.82);
  s.addImage({ path: FIG("fig_agents.png"), x: M, y: 1.3, w: d.w, h: d.h, objectName: "agent system diagram",
    altText: "One run step by step: ADK stages, CrewAI rank and draft over A2A, MCP tools and the blackboard artifacts each stage writes" });
  const kx = M + d.w + 0.35, kw = W - M - kx;
  const kp = [["Blackboard", "shared state + point-to-point A2A"], ["2 services", "ADK control :8000 · CrewAI :9001"],
    ["2 + 2 agents", "2 CrewAI agents served over A2A, called by 2 ADK agents"]];
  kp.forEach(([v, l], i) => {
    card(s, kx, 1.3 + i * 1.3, kw, 1.15, K.mint, "fact card");
    txt(s, [{ text: v, options: { bold: true, fontSize: 22, color: K.green, fontFace: "Cambria", breakLine: true } },
            { text: l, options: { fontSize: 13 } }], { x: kx + 0.2, y: 1.38 + i * 1.3, w: kw - 0.3, h: 1.0, valign: "middle" });
  });
  card(s, M, 6.2, W - 2 * M, 0.7, "FFF6E5", "message card");
  txt(s, [{ text: "A2A message  ", options: { bold: true, color: K.green } },
          { text: "AgentRequest{run_id, operation: rank | draft, inputs: [ArtifactRef{id, version, sha256}]} → AgentResult{output: ArtifactRef, framework: CrewAI}",
            options: { fontFace: "Courier New", fontSize: 12 } }], { x: M + 0.2, y: 6.27, w: W - 2 * M - 0.4, h: 0.56, fontSize: 13, valign: "middle" });
  num(s, 7);
  s.addNotes("Agents never pass documents to each other: they commit immutable artifacts and pass references; the receiver re-hashes " +
    "before use. A2A 0.3 JSON-RPC with a bearer token compared in constant time.");

  // ================================================================ 8 SECURITY
  s = pres.addSlide({ masterName: "CP_CONTENT", sectionTitle: "Design" });
  s.addText("Securing the MAS", { placeholder: "title" });
  const sec = [
    [fa.FaFilter, "Guardrails", "constrain what agents produce", [
      "Pydantic contracts on every agent input and output",
      "Reviewer must cite artifact IDs; its output schema allows only IDs in scope",
      "Deterministic eligibility rules applied after model ranking",
      "Injection patterns in listings and form labels are flagged",
      "Form planner picks answer IDs; it never writes text"]],
    [fa.FaLock, "Safeguards", "protect actions and data", [
      "Single-use approval bound to the read-back SHA-256 (user, or opt-in auto-apply policy)",
      "Duplicate protection; uncertain submissions are held, never re-sent",
      "A2A bearer token, constant-time check; internal ports on loopback",
      "scrypt passwords; employer logins and Gmail tokens encrypted",
      "MCP subprocesses get an allow-listed environment"]],
    [fa.FaHeartbeat, "Callbacks", "observe and record", [
      "ADK before_agent_callback / after_agent_callback per run",
      "Timing and status events for every MCP call, A2A call, CrewAI task and review",
      "Blackboard commit events with artifact ID and SHA-256",
      "Activity log in the UI shows where each run stopped"]],
  ];
  for (let i = 0; i < 3; i++) {
    const x = M + i * 4.1, w = 3.9;
    card(s, x, 1.3, w, 5.3, i === 1 ? "FFF6E5" : K.mint, "security card");
    await badge(s, sec[i][0], x + 0.25, 1.5, 0.8, i === 1 ? K.amber : K.mid, K.white, "security");
    txt(s, [{ text: sec[i][1], options: { bold: true, fontSize: 20, color: K.green, fontFace: "Cambria", breakLine: true } },
            { text: sec[i][2], options: { fontSize: 13, color: K.soft, italic: true } }], { x: x + 1.2, y: 1.5, w: w - 1.35, h: 0.85, valign: "middle" });
    txt(s, sec[i][3].map((t, j, a) => ({ text: t, options: { bullet: true, breakLine: j < a.length - 1, paraSpaceAfter: 12 } })),
      { x: x + 0.25, y: 2.55, w: w - 0.45, h: 3.9, fontSize: 15 });
  }
  num(s, 8);
  s.addNotes("Layered so no single model decision can cause harm. Note for the viva: this deployment has auto-submit enabled; the policy " +
    "issues the hash-bound approval only after re-checking profile, settings and fit.");

  // ================================================================ 9 EXPERIMENTAL DESIGN
  pres.addSection({ title: "Validation" });
  s = pres.addSlide({ masterName: "CP_CONTENT", sectionTitle: "Validation" });
  s.addText("Experimental design for validation", { placeholder: "title" });
  const factors = [["5", "personas", "backend, frontend, data, mobile freshers; platform returner"], ["× 2", "information levels", "complete profile; one sensitive fact missing"],
    ["× 2", "prompt styles", "structured; evidence-first checklist"], ["× 2", "repetitions", "seeded schedule (seed 42) interleaves cells"], ["= 40", "trials per run", "every failure stays in the denominator"]];
  factors.forEach(([v, l, dsc], i) => {
    const x = M + i * 2.45;
    card(s, x, 1.35, 2.3, 2.35, i === 4 ? "FFF6E5" : K.mint, "factor card");
    txt(s, [{ text: v, options: { bold: true, fontSize: 34, color: i === 4 ? K.amber : K.green, fontFace: "Cambria", breakLine: true } },
            { text: l, options: { bold: true, fontSize: 15, color: K.green, breakLine: true } },
            { text: dsc, options: { fontSize: 13, color: K.soft } }], { x: x + 0.2, y: 1.45, w: 2.0, h: 2.2 });
  });
  s.addTable([[head("Run"), head("Inference"), head("Trials"), head("Purpose")],
    ...[["Fixture", "deterministic fixtures", "40", "Protocol correctness end to end"],
        ["Model, before fix (1 Nov)", "Gemini 3.1 Flash Lite", "40", "Baseline"],
        ["Model, after fix (19 Nov)", "Gemini 3.1 Flash Lite", "40", "Effect of the reviewer fix"],
        ["Orchestration", "fixture", "40", "Sequential vs parallel, alternating order"]].map((r, i) =>
      r.map((t, j) => cell(t, { fill: { color: i % 2 ? K.white : K.mint }, bold: j === 0 })))],
    tableOpts(M, 4.0, 7.6, [2.4, 2.1, 0.8, 2.3], { rowH: 0.45 }));
  card(s, 8.55, 4.0, W - M - 8.55, 2.3, K.mint, "variance card");
  txt(s, [{ text: "Coverage and variance", options: { bold: true, fontSize: 16, color: K.green, breakLine: true } },
          { text: "Each case has one eligible and one ineligible senior role", options: { bullet: true, breakLine: true, paraSpaceAfter: 6 } },
          { text: "Isolated A2A worker and database per trial", options: { bullet: true, breakLine: true, paraSpaceAfter: 6 } },
          { text: "Repetitions expose run-to-run model variance", options: { bullet: true } }],
    { x: 8.75, y: 4.12, w: W - M - 8.95, h: 2.1, fontSize: 14 });
  num(s, 9);
  s.addNotes("160 recorded runs in total. Personas cover different skill sets and experience; repetition measures variance.");

  // ================================================================ 10 VALIDATION
  s = pres.addSlide({ masterName: "CP_CONTENT", sectionTitle: "Validation" });
  s.addText("Validating the MAS", { placeholder: "title" });
  s.addChart(pres.charts.BAR, [
    { name: "Correct", labels: ["Before fix", "After fix"], values: [B.ok, A.ok] },
    { name: "Agent failure", labels: ["Before fix", "After fix"], values: [B.agent_failures, A.agent_failures] },
    { name: "Provider error", labels: ["Before fix", "After fix"], values: [B.provider_failures, A.provider_failures] },
  ], { x: M, y: 1.25, w: 5.6, h: 3.6, barDir: "bar", barGrouping: "stacked", chartColors: [K.mid, K.red, "B8BFC4"],
    showTitle: true, title: "Is it working? 40 trials each, Gemini 3.1 Flash Lite", titleFontSize: 14, titleColor: K.ink, titleFontFace: "+mn-lt",
    showValue: true, dataLabelPosition: "ctr", dataLabelFontSize: 12, dataLabelColor: K.white, dataLabelFontFace: "+mn-lt", dataLabelFormatCode: "0;;;", catAxisOrientation: "maxMin",
    catAxisLabelColor: K.soft, catAxisLabelFontSize: 12, catAxisLabelFontFace: "+mn-lt", valAxisHidden: true, valAxisMaxVal: 40,
    valGridLine: { style: "none" }, catGridLine: { style: "none" }, showLegend: true, legendPos: "b", legendFontSize: 12,
    legendFontFace: "+mn-lt", legendColor: K.ink, objectName: "outcome chart" });
  const vstats = [[`${B.by_case.missing_fact.ok} → ${A.by_case.missing_fact.ok}`, "of 20 missing-fact cases now ask the user"],
    ["0", "agent failures after the fix"], [`${A.ok}/${A.n - A.provider_failures}`, "correct when the provider answered"]];
  vstats.forEach(([v, l], i) => {
    txt(s, [{ text: v, options: { bold: true, fontSize: 28, color: K.green, fontFace: "Cambria", breakLine: true } },
            { text: l, options: { fontSize: 12, color: K.soft } }], { x: M + i * 1.9, y: 5.0, w: 1.8, h: 1.2 });
  });
  const st = B.stages;
  s.addTable([[head("Response time (median, 1 Nov)"), head("Seconds")],
    ...[["Fit Analyst (CrewAI)", st["Fit Analyst (CrewAI task)"].median], ["A2A rank round-trip", st["A2A rank round-trip (incl. Fit Analyst)"].median],
        ["Application Writer via A2A", st["Application Writer via A2A draft"].median], ["Independent Reviewer (ADK)", st["Independent Reviewer (ADK)"].median],
        ["Whole MAS workflow", B.workflow.median]].map((r, i) =>
      [cell(r[0], { fill: { color: i % 2 ? K.white : K.mint }, bold: i === 4 }), cell(r[1].toFixed(2), { fill: { color: i % 2 ? K.white : K.mint }, align: "right", bold: i === 4 })])],
    tableOpts(6.7, 1.3, W - M - 6.7, [4.4, 1.63], { rowH: 0.42 }));
  card(s, 6.7, 4.1, W - M - 6.7, 2.2, K.mint, "evaluation card");
  txt(s, [{ text: "Reference labels and LLM-as-judge", options: { bold: true, fontSize: 16, color: K.green, breakLine: true } },
          { text: "Human-written expected decisions and eligibility, hidden from the agents, scored by a deterministic grader", options: { bullet: true, breakLine: true, paraSpaceAfter: 5 } },
          { text: "The ADK Reviewer is the LLM-as-judge for the CrewAI Writer; its findings must cite evidence IDs", options: { bullet: true, breakLine: true, paraSpaceAfter: 5 } },
          { text: "On 19 Nov every stage was ~4× slower: Gemini returned HTTP 503 'overloaded'", options: { bullet: true } }],
    { x: 6.9, y: 4.2, w: W - M - 7.1, h: 2.05, fontSize: 13 });
  num(s, 10);
  s.addNotes("Before the fix the reviewer cited field paths instead of artifact IDs and the guardrail rejected it in all 20 missing-fact cases. " +
    "After constraining its output schema, no trial failed because of an agent; the 10 failures were provider 503/429/timeouts. A2A adds ~0.05 s.");

  // ================================================================ 11 TEAM
  pres.addSection({ title: "Team and demo" });
  s = pres.addSlide({ masterName: "CP_CONTENT", sectionTitle: "Team and demo" });
  s.addText("Team responsibility matrix", { placeholder: "title" });
  const members = ["Ravindra Reddy\n230480", "Sai Siddhartha\n230634", "Sirisha\n230643", "Abhiram\n230633"];
  const acts = [["Agent design / multi-agent architecture", 0, 1], ["Agent orchestration", 0, 3], ["State management", 0, 2], ["MCP design", 3, 0],
    ["A2A communication", 3, 1], ["Guardrails / callbacks", 1, 2], ["Observability", 2, 0], ["Integration and testing", 3, 2],
    ["Evaluation and documentation", 2, 1], ["Presentation / interface UI", 1, 3], ["Deployment", 3, 0], ["End-to-end evaluation (time, cost)", 2, 0],
    ["Prompt design and evidence grounding", 1, 2]];
  const mark = (i, lead, sup) => i === lead ? cell("Lead", { bold: true, color: K.white, fill: { color: K.mid }, align: "center" })
    : i === sup ? cell("Contributed", { color: K.green, fill: { color: "DCEBE2" }, align: "center" }) : cell("—", { color: K.gray, align: "center" });
  s.addTable([[head("Activity"), ...members.map((m) => ({ ...head(m), options: { ...head(m).options, align: "center" } }))],
    ...acts.map(([a, l, su], r) => [cell(a, { fill: { color: r % 2 ? K.white : K.mint } }), ...[0, 1, 2, 3].map((i) => mark(i, l, su))])],
    tableOpts(M, 1.25, W - 2 * M, [4.33, 1.95, 1.95, 1.95, 1.95], { rowH: 0.385 }));
  num(s, 11);
  s.addNotes("Lead = primary owner; Contributed = substantive work. Confirm this split with the team before presenting.");

  // ================================================================ 12 SCREENSHOTS
  s = pres.addSlide({ masterName: "CP_CONTENT", sectionTitle: "Team and demo" });
  s.addText("Demonstration screenshots", { placeholder: "title" });
  const shots = [["app_dashboard.png", "Overview: job pool, queue, questions"], ["app_history.png", "Per-role lifecycle history"],
    ["app_activity.png", "Activity log: callbacks, MCP timing"], ["landing.png", "Landing and sign-in"],
    ["app_blackboard.png", "Saved evidence: blackboard artifacts"], ["jobs.png", "Shared job pool"]];
  shots.forEach(([f, c], i) => {
    const col = i % 3, row = Math.floor(i / 3), w = 3.85, h = w / 1.6, x = M + col * 4.14, y = 1.25 + row * 2.95;
    s.addShape(pres.shapes.RECTANGLE, { x, y, w, h, fill: { color: K.white }, line: { color: K.line, width: 0.75 }, objectName: "screenshot frame" });
    s.addImage({ path: SHOT(f), x, y, w, h, sizing: { type: "cover", w, h }, objectName: "screenshot " + c, altText: c });
    txt(s, c, { x, y: y + h + 0.06, w, h: 0.3, fontSize: 12, color: K.soft });
  });
  num(s, 12);
  s.addNotes("Live system on AWS EC2. The history view shows the lifecycle: discovered, ranking, queued, processing, needs input, submitted.");

  // ================================================================ 13 CONCLUSIONS
  pres.addSection({ title: "Close" });
  s = pres.addSlide({ masterName: "CP_DARK_TOP", sectionTitle: "Close" });
  s.addText("Conclusions", { placeholder: "title" });
  const outs = [["2 frameworks", "ADK orchestrates and reviews; CrewAI ranks and writes; joined over A2A"],
    [`${A.ok}/40`, `after the reviewer fix (was ${B.ok}/40); no agent failures left`],
    [`−${pct("discovery")}%`, "discovery time with parallel fan-out, same shortlists"],
    ["4", "Greenhouse applications submitted with employer confirmation captured"],
    ["≈ 0.05 s", "A2A protocol overhead per hand-off"],
    ["177 / 178", "regression tests pass (1 skipped)"]];
  outs.forEach(([v, l], i) => {
    const x = M + (i % 3) * 4.1, y = 1.5 + Math.floor(i / 3) * 2.2;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w: 3.9, h: 1.9, rectRadius: 0.08, fill: { color: "21563E" }, line: { color: "21563E" }, objectName: "outcome card" });
    txt(s, [{ text: v, options: { bold: true, fontSize: 30, color: K.amber, fontFace: "Cambria", breakLine: true } },
            { text: l, options: { fontSize: 14, color: K.white } }], { x: x + 0.25, y: y + 0.2, w: 3.45, h: 1.55 });
  });
  txt(s, "Next: retries with back-off in the benchmark, a different-model judge, a larger dataset, more ATS platforms",
    { x: M, y: 6.1, w: W - 2 * M - 1.2, h: 0.4, fontSize: 14, color: "B9CFC3", italic: true });
  num(s, 13, true);
  s.addNotes("The guardrail found the defect, the fix removed it; the remaining limit is the provider (503/429, free-tier quota), not the agents.");

  // ================================================================ 14 REFERENCES
  s = pres.addSlide({ masterName: "CP_CONTENT", sectionTitle: "Close" });
  s.addText("References", { placeholder: "title" });
  const refs = ["[1] Google. Agent Development Kit (ADK) documentation. google.github.io/adk-docs",
    "[2] CrewAI. CrewAI documentation. docs.crewai.com",
    "[3] Agent2Agent (A2A) Protocol Specification v0.3. a2a-protocol.org",
    "[4] Anthropic. Model Context Protocol specification. modelcontextprotocol.io",
    "[5] Yao et al. ReAct: Synergizing Reasoning and Acting in Language Models. ICLR 2023",
    "[6] Wu et al. AutoGen: Next-Gen LLM Applications via Multi-Agent Conversation. 2023",
    "[7] Hong et al. MetaGPT: Meta Programming for a Multi-Agent Collaborative Framework. ICLR 2024",
    "[8] Wang et al. A Survey on LLM-based Autonomous Agents. Frontiers of CS, 2024",
    "[9] Hayes-Roth. A Blackboard Architecture for Control. Artificial Intelligence 26(3), 1985",
    "[10] Zheng et al. Judging LLM-as-a-Judge with MT-Bench and Chatbot Arena. NeurIPS 2023",
    "[11] Greshake et al. Compromising LLM-Integrated Applications with Indirect Prompt Injection. AISec 2023",
    "[12] Ji et al. Survey of Hallucination in Natural Language Generation. ACM Computing Surveys, 2023",
    "[13] Google. Gemini API pricing. ai.google.dev/gemini-api/docs/pricing",
    "[14] Microsoft. Playwright for Python. playwright.dev/python",
    "[15] JobSpy job board scraper. github.com/speedyapply/JobSpy",
    "[16] LinkedIn, Indeed, Naukri, Jobscan, Teal, Huntr, Simplify, LazyApply: product websites, Nov 2026"];
  [refs.slice(0, 8), refs.slice(8)].forEach((col, i) => {
    txt(s, col.map((t, j) => ({ text: t, options: { breakLine: j < col.length - 1, paraSpaceAfter: 10 } })),
      { x: M + i * 6.15, y: 1.35, w: 5.95, h: 5.5, fontSize: 13 });
  });
  num(s, 14);
  s.addNotes("References cited across the deck and the report.");

  // ================================================================ BACKUP: lifecycle
  pres.addSection({ title: "Backup" });
  s = pres.addSlide({ masterName: "CP_CONTENT", sectionTitle: "Backup" });
  s.addText("Backup: per-account job lifecycle", { placeholder: "title" });
  d = fitImage(null, W - 2 * M, 5.65, 1.422);
  s.addImage({ path: FIG("fig_lifecycle.png"), x: (W - d.w) / 2, y: 1.25, w: d.w, h: d.h, objectName: "lifecycle diagram",
    altText: "Job lifecycle from collection through ranking, filling, the approval gate and submission" });
  s.addNotes("Backup slide for questions about the lifecycle; delete if the deck must stop at slide 14.");

  await pres.writeFile({ fileName: OUT });
  await applyTheme(OUT, THEME);
  console.log("wrote", OUT);
})().catch((e) => { console.error(e); process.exit(1); });
