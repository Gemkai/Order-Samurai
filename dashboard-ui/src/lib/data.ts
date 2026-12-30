import type { WIDPayload, Pillars, PillarKey, MetricEnvelope } from "@/types"
import type { PieData } from "@/components/charts/pie-chart"

/** Model tiers in greys: colour on this page is kept for status and pillar names. */
export const TIER_COLORS: Record<string, string> = {
  PREMIUM:  "rgba(255,255,255,0.92)",
  STANDARD: "rgba(255,255,255,0.72)",
  CLOUD:    "rgba(255,255,255,0.56)",
  FAST:     "rgba(255,255,255,0.44)",
  LOCAL:    "rgba(255,255,255,0.34)",
  FREE:     "rgba(255,255,255,0.26)",
  unknown:  "rgba(255,255,255,0.18)",
}
export const tierMixColor = (tier: string) => TIER_COLORS[tier] ?? TIER_COLORS.unknown

export const TIER_MODEL_LABELS: Record<string, string> = {
  PREMIUM:  "Premium models",
  STANDARD: "Standard models",
  CLOUD:    "Other cloud models",
  FAST:     "Fast models",
  LOCAL:    "Local models",
  FREE:     "Free models",
  unknown:  "Unattributed activity",
}

export async function loadPayload(): Promise<WIDPayload> {
  const isDemo = typeof window !== "undefined" && (
    window.location.search.includes("demo") ||
    window.location.hash.includes("demo") ||
    window.location.pathname.includes("demo")
  )
  const primaryPath = isDemo ? "wid_payload.json" : "/wid_payload.json"
  let res = await fetch(primaryPath, { cache: "no-store" }).catch(() => null)
  if (!res || !res.ok) {
    res = await fetch("wid_payload.json", { cache: "no-store" }).catch(() => null)
  }
  if (!res || !res.ok) {
    res = await fetch("./wid_payload.json", { cache: "no-store" }).catch(() => null)
  }
  if (!res || !res.ok) {
    res = await fetch("/wid_payload.json", { cache: "no-store" }).catch(() => null)
  }
  if (!res || !res.ok) throw new Error(`failed to load payload: ${res?.status ?? 404}`)
  return res.json()
}

export interface FlatMetric {
  group: string
  key: string
  env: MetricEnvelope
}

export function flatten(pillars: Pillars, pk: PillarKey): FlatMetric[] {
  const groups = pillars[pk] ?? {}
  const out: FlatMetric[] = []
  for (const [group, metrics] of Object.entries(groups)) {
    for (const [key, env] of Object.entries(metrics)) out.push({ group, key, env })
  }
  return out
}

const num = (v: string): number => {
  const n = parseFloat(String(v).replace(/[^0-9.-]/g, ""))
  return Number.isFinite(n) ? n : 0
}

/** "FAST:48% LOCAL:41% ..." -> pie slices. */
export function parseMix(val: string): PieData[] {
  return val
    .split(/\s+/)
    .map((tok) => tok.split(":"))
    .filter((p) => p.length === 2)
    .map(([label, pct]) => ({ label, value: num(pct), color: tierMixColor(label) }))
    .filter((s) => s.value > 0)
}

export function liveSimCounts(pillars: Pillars): { live: number; sim: number } {
  let live = 0
  let sim = 0
  for (const groups of Object.values(pillars)) {
    for (const metrics of Object.values(groups)) {
      for (const env of Object.values(metrics)) { if (env.is_simulated) sim++; else live++ }
    }
  }
  return { live, sim }
}

// Per-metric copy: `what` = what the number measures · `fix` = what running the remediation does.
// Descriptive display names. Metric KEYS stay stable (history, thresholds.json and
// reflex IDs are keyed on them) — only what the user sees changes. Fallback for
// unmapped keys is underscore→space.
export const METRIC_LABELS: Record<string, string> = {
  // Bow — operational
  Error_Rate: "Task Error Rate",
  Latency_P50: "Median Turn Latency",
  Latency_P95: "Tail Turn Latency (P95)",
  Complexity_Weighted_Throughput: "Complexity-Weighted Throughput",
  Tool_Calls: "Tool Invocations",
  Fallback_Recovery_Rate: "Model Fallback Recovery",
  Session_Count: "Work Sessions",
  Avg_Session_Turns: "Avg Turns per Session",
  Processes_Reaped: "Stale Processes Reaped",
  Agent_Autonomy_Ratio: "Autonomous Action Share",
  Agent_Process_Count: "Live Agent Processes",
  Mechanism_Orphans: "Dormant Mechanisms",
  Scheduled_Job_Failures: "Scheduled job failures",
  Stale_Branch_Count: "Unmerged branch candidates",
  Lane_Pending_Age: "Tickets Stuck at the Lane",
  Approved_Unexecuted_HITL: "Approved, Never Executed",
  Governance_Pass_Rate: "Verifier Pass Rate",
  Verifier_Failures: "Failing Verifier Checks",
  Estimated_Agent_Time_Saved: "Est. Agent Time Saved",
  MCP_Smoke_Fails: "MCP Server Failures",
  // Sword — security
  Vulnerability_MTTR: "Vulnerability Time-to-Patch",
  Boundary_Violations: "Workspace Boundary Violations",
  Secrets_Detected: "Hardcoded Secrets Found",
  Rule_Violations: "Principle Rule Violations",
  Rule_Violations_Lifetime: "Principle Rule Violations (Lifetime)",
  Canary_Failures: "Secret Canary Trips",
  Gate_Canary_Fault: "Security Gate Self-Test Fault",
  Skill_Safety_Findings: "Skill Supply-Chain Findings",
  Deprecated_Deps: "Outdated Dependencies",
  Governance_Review_Findings: "Governance Review Findings",
  Kill_Chains_Disrupted: "Attack Chains Disrupted",
  Kill_Chains_Detected: "Attack Chains Detected",
  Kill_Chains_Open: "Attack Chains Open",
  Open_CVEs: "Open CVEs",
  Vulnerability_Window_Days: "Oldest Open CVE (days)",
  Pending_Chain_Proposals: "Pending Chain Proposals",
  // Brush — architecture & efficiency
  Total_Cost: "Estimated cost (partial coverage)",
  Unbounded_Wait_Count: "Waits Without a Timeout",
  Retrieval_Latency_P95_ms: "Search Latency P95 (ms)",
  Retrieval_Search_Failures: "Failed Searches",
  Token_Spend: "Total Tokens Used",
  Cost_Per_Task: "Cost per Task",
  Token_Execution_Density: "Tokens per Completed Task",
  Local_Routing_Share: "Local Model Share",
  Estimated_Cost_Savings: "Cost Savings",
  Revision_Ratio: "Rewrite-vs-Edit Ratio",
  Subagent_Efficiency_Index: "Subagent ROI Index",
  Chain_Depth_Avg: "Orchestration Load (Median)",
  Hardcoded_Path_Incidents: "Hardcoded Path Leaks",
  Root_Hygiene_Issues: "Repo Root Clutter",
  Architecture_Scorecard_Grade: "Architecture Grade",
  // Arts — craft & UX
  Slop_Density: "AI Slop Density",
  Frustration_Signals: "User Frustration Signals",
  Frustration_Signals_Lifetime: "User Frustration Signals (Lifetime)",
  Rework_Loops: "Rework Loops",
  Rework_Loops_Lifetime: "Rework Loops (Lifetime)",
  Simplify_Runs: "Simplify Pass Count",
  Simplify_Age: "Days Since Simplify Pass",
  Doc_Parity_Issues: "Documentation gaps",
  Craft_Improvements: "Craft Improvements",
  Skill_Conflicts: "Overlapping Skills",
  Wiki_Health_Score: "Knowledge Vault Health",
  Wiki_Article_Count: "Vault Articles",
  Raw_Pending: "Unprocessed Captures",
  OKF_Conformance: "Vault Format Conformance",
  Index_Drift: "Vault Index Drift",
  Wiki_Orphans: "Orphaned Vault Notes",
  // Meta
  Instrumentation_Coverage: "Metric Coverage",
}

export function metricLabel(key: string): string {
  return METRIC_LABELS[key] ?? key.replace(/_/g, " ")
}

/** What to do about a metric that needs attention, for the metric pop-up. Plain advice: a command belongs to the
 *  repair buttons, not here. A metric without an entry shows no advice. */
export const METRIC_ADVICE: Record<string, string> = {
  Scheduled_Job_Failures: "Open the log of each failed job and fix the cause. The number clears at the next audit after a clean run.",
  MCP_Smoke_Fails: "Check that each failing MCP server still starts, and that its address and credentials are current. Remove the ones you no longer use.",
  Stale_Branch_Count: "Go through the branches one by one. Merge what is still needed and delete what landed another way or was given up.",
  Mechanism_Orphans: "For each hook or script that never runs, either fix what should start it or remove it.",
  Governance_Pass_Rate: "Run the health check, fix the first check it reports as failing, then run it again.",
  Kill_Chains_Open: "Review each open chain, then block, patch or quarantine what it used. The count covers this week only, so a chain nobody handled drops off next week.",
  Secrets_Detected: "Treat a real match as leaked: replace the credential at its provider first, then remove it from the file. If it is a test value, move it out of the scanned files.",
  Gate_Canary_Fault: "Treat the guard as off until its self-test passes again. Reinstall the hooks, then run the health check.",
  Open_CVEs: "Upgrade the affected packages, the most severe first, and run your tests after each one.",
  Deprecated_Deps: "Upgrade the packages with a known vulnerability first. The others can wait for a planned update.",
  Total_Cost: "Long sessions send their whole context again on every request. Start a new session when the subject changes, and use a smaller model for simple work.",
  Unbounded_Wait_Count: "Give each call or loop a time limit. The right value depends on what the code waits for, so choose it case by case.",
  Retrieval_Latency_P95_ms: "Check that the local search service is running and not busy. With few searches, one slow search can set this number.",
  Retrieval_Search_Failures: "Check that the local search service is running and that every collection it is asked for still exists.",
  OKF_Conformance: "Add the missing header fields to the notes that fail the format check.",
  Index_Drift: "Add the missing notes to the index and remove the entries whose note is gone.",
  Raw_Pending: "Turn the waiting captures into notes, or delete the ones you no longer need.",
  Doc_Parity_Issues: "Update or add the document for each change on the list, and fix the references that point nowhere.",
}

export const METRIC_DOCS: Record<string, { what: string; fix: string }> = {
  Index_Drift: { what: "Notes missing from the vault index, plus index entries whose note no longer exists.", fix: "/wiki reports which index entries to add or remove." },
  OKF_Conformance: { what: "Share of the knowledge vault's notes whose header has the required fields.", fix: "/wiki reports the notes that need their header fixed." },
  Retrieval_Search_Failures: { what: "Knowledge searches that got no valid answer from the search service. An empty result counts as an answer.", fix: "Check that the local search service is running and that the collection it is asked for exists." },
  Retrieval_Latency_P95_ms: { what: "How long the slow tail of knowledge searches takes, in milliseconds. A small sample can swing it.", fix: "Check that the local search service is running and not busy." },
  Unbounded_Wait_Count: { what: "Places in the running code that can wait forever: a call or a retry loop with no time limit.", fix: "Give each call or loop a time limit. The right value depends on what the code waits for." },
  Vulnerability_Window_Days: { what: "Age in days of the oldest known vulnerability that is still open.", fix: "/pip-safe-upgrade tries the safe upgrades first and reports what it would change." },
  Open_CVEs: { what: "Known vulnerabilities in the installed Python and npm dependencies, from the latest dependency audit.", fix: "/pip-safe-upgrade tries the safe upgrades first and reports what it would change." },
  Kill_Chains_Open: { what: "Attack chains detected this week with nothing recorded that stopped them, such as a block or a patch. Two of the 14 chains have a working detection today.", fix: "Review each open chain and block, patch or quarantine what it used." },
  Scheduled_Job_Failures: { what: "Scheduled jobs on this machine whose last recorded run failed, from the latest mechanism audit. It is a snapshot, not a count of failures during the week.", fix: "Open the log of each failed job and fix the cause." },
  // Bow — operational
  Error_Rate: { what: "Share of agent tasks that ended in error vs success.", fix: "/investigate root-causes the failing tasks before they compound." },
  Latency_P50: { what: "Median turn latency (ms) across tasks.", fix: "/investigate finds the slow path driving median latency." },
  Latency_P95: { what: "95th-percentile turn latency (ms) — the slow tail.", fix: "/investigate isolates the worst-case slow turns." },
  Complexity_Weighted_Throughput: { what: "Sum of task complexity scores across successful runs.", fix: "/context-optimization optimizes task workflows to reduce complexity." },
  Tool_Calls: { what: "Total tool invocations across tasks.", fix: "/context-optimization cuts redundant tool calls per turn." },
  Fallback_Recovery_Rate: { what: "Percent of model failures gracefully recovered by cascading fallback paths.", fix: "/model-selector optimizes the provider chains and routing strategy." },
  Session_Count: { what: "Distinct work sessions in the window.", fix: "/context-optimization keeps each session focused." },
  Avg_Session_Turns: { what: "Average turns per session — how long it takes to resolve work. High means thrash.", fix: "/plan up front cuts back-and-forth by fixing the approach before execution." },
  Processes_Reaped: { what: "Stale/duplicate background processes the reaper killed.", fix: "/guard checks why orphan processes are spawning." },
  Agent_Autonomy_Ratio: { what: "Percent of agent execution steps initiated autonomously by reflexes vs user prompts.", fix: "Advisory only — auto-firing the autonomy loop to raise this number would be circular (its own runs are the numerator). Raise real autonomy by wiring more verified reflexes." },
  Agent_Process_Count: { what: "Live python/node process footprint right now.", fix: "Advisory only — not auto-reaped (self-heal is too blunt and would target the governance stack itself). Investigate the spawner if the count climbs." },
  Mechanism_Orphans: { what: "Hooks and scripts that are set up but show no sign of running.", fix: "/audit-mechanisms reports which ones run and which do not." },
  Stale_Branch_Count: { what: "Local branches that are not merged into the main branch and have no open pull request. Squash and rebase merges do not show as merged, so review a branch before calling it stale.", fix: "/git-hygiene sorts the branches by evidence. Deleting one is your call, never automatic." },
  Lane_Pending_Age: { what: "Factory tickets whose LAST ledger state is still lane-pending (awaiting-lane / pr-pending / repair-pending) for longer than one dispatcher poll (15 min). Each one is work the lane was told to land and never consumed — the dispatcher misreports these as dead workers.", fix: "/git-hygiene lane-triage lists the stuck tickets with their approval evidence; landing or releasing one is a human merge." },
  Approved_Unexecuted_HITL: { what: "HITL queue rows from the factory that a human APPROVED but nothing ever started executing (executing_at unset) for longer than one poll. The direct signal of an approval the automation dropped — distinct from Tickets Stuck at the Lane because a queue row can outlive its ticket.", fix: "/captain reads back the approved-never-executed rows and either re-dispatches or retires each one — the dispatcher owns every spawn, so this stays a steer, not an auto-fire." },
  Governance_Pass_Rate: { what: "Percent of governance verifier checks that passed.", fix: "/audit-mechanisms surfaces and helps fix the failing checks." },
  Verifier_Failures: { what: "Count of FAILing governance verifier checks.", fix: "Run the doctor to see and resolve each failure." },
  // Sword — security
  Vulnerability_MTTR: { what: "Vulnerability Mean Time to Resolution — average days to patch a threat after detection.", fix: "/pip-safe-upgrade executes the patch safely (dry-run, CVE priority, ML-constraint aware)." },
  Boundary_Violations: { what: "Attempts to cross declared layer/archive boundaries.", fix: "Advisory only — guard is preventive, not a remediator (it can't fix an existing crossing). Review the violation in the doctor's boundary verifier and quarantine the offending path; a deterministic boundary-restore bin is planned." },
  Secrets_Detected: { what: "Credentials in a known format found in the files Order Samurai scans. A match is a candidate: check it before you act.", fix: "/security-audit reports where each one is and what to replace." },
  Rule_Violations: { what: "Logged violations of CLAUDE.md principle rules.", fix: "/policy-enforcement-audit triages and closes the recurring violations." },
  Canary_Failures: { what: "Failed secret-canary tripwires — a fail can mean exfil or a broken detector.", fix: "/security-audit investigates the regression and treats it as a live exposure." },
  Gate_Canary_Fault: { what: "Security-gate self-test: 1 if the gate failed its last canary or the canary is stale (a stale all-clear isn't an all-clear).", fix: "/guard re-runs the gate canary and repairs the gate if it stopped blocking." },
  Skill_Safety_Findings: { what: "Critical+warning findings from the red-team safety scan of installed skills.", fix: "Advisory only — no deterministic auto-fix (supply-chain-risk-auditor audits dependency packages, not installed skills). Manually review the flagged skills for injection/secret/subprocess risk." },
  Deprecated_Deps: { what: "Outdated dependency packages (supply-chain drift). The actionable core is the CVE subset — the raw count is dominated by the pinned ML stack.", fix: "/pip-safe-upgrade dry-runs and applies safe upgrades — CVEs first, ML-constraint aware." },
  // Brush — architecture & efficiency
  Total_Cost: { what: "Estimated cost of the recorded sessions, at list prices. Usage without a known price is left out, so this is not your provider's bill.", fix: "/context-optimization reports where tokens are wasted." },
  Token_Spend: { what: "Total tokens (prompt+completion) consumed.", fix: "/context-optimization reduces prompt bloat and rework." },
  Cost_Per_Task: { what: "Mean $ cost per task.", fix: "/context-optimization lowers the per-task token footprint." },
  Token_Execution_Density: { what: "Tokens consumed per successful operation — efficiency.", fix: "/context-optimization improves output-per-token (incl. cavecrew-compressed subagent results, ~60% smaller)." },
  Local_Routing_Share: { what: "Percent of tasks kept on the LOCAL model tier (Ollama) — cheaper, private, offline-capable. Higher is better.", fix: "/context-optimization routes more sensitive/bulk work to the local LLM per policy." },
  Revision_Ratio: { what: "Share of edits that were full rewrites (CLOBBER) vs surgical.", fix: "/simplify favors small, surgical edits over rewrites." },
  Simplify_Age: { what: "Days since /simplify last ran — recency of the second-draft quality gate. Lower is better.", fix: "/simplify now to refresh the gate before quality drifts." },
  Subagent_Efficiency_Index: { what: "Ratio of successful sessions to subagents spawned. Higher means cleaner inline execution.", fix: "/simplify refactors tasks to run inline, reducing subagent overhead." },
  Hardcoded_Path_Incidents: { what: "Hardcoded machine/repo paths vs canonical-truth paths.", fix: "/simplify routes paths through the canonical resolver." },
  Root_Hygiene_Issues: { what: "Top-level entries that breach the root-hygiene policy.", fix: "/doctor checks workspace health and restores the declared root structure." },
  Architecture_Scorecard_Grade: { what: "Weighted architecture grade (0–100) from the scorecard rubric.", fix: "/architecture reviews and raises the lowest-scoring category." },
  // Arts — craft & UX
  Slop_Density: { what: "AI-slop filler phrases per 1k words of output.", fix: "/humanizer rewrites slop-heavy output into clean prose." },
  Frustration_Signals: { what: "User turns expressing dissatisfaction (friction).", fix: "/investigate finds what triggered the friction." },
  Rework_Loops: { what: "User turns asking for correction/redo.", fix: "/insights diagnoses the friction patterns behind the redo requests." },
  Simplify_Runs: { what: "Times the mandated /simplify gate ran.", fix: "Run /simplify before presenting code — it's a required gate." },
  Doc_Parity_Issues: { what: "Code changed without a matching document, plus broken references when a file audit supplies them. It counts coverage, not whether a document is right.", fix: "/wiki reconciles docs with the live runtime." },
  Skill_Conflicts: { what: "Groups of overlapping/conflicting skills.", fix: "/skill-consolidator merges the redundant skills." },
  MCP_Smoke_Fails: { what: "MCP servers failing the connectivity smoke test.", fix: "/mcp-setup repairs the failing MCP server config." },
  // Sword — governance ops
  Governance_Review_Findings: { what: "Total CRITICAL + HIGH issues found in the latest governance code review pass.", fix: "/governance-review opens the adversarial review and addresses the flagged findings." },
  Kill_Chains_Disrupted: { what: "Distinct attack kill-chains actually remediated this week — at least one block/patch/quarantine/revert event. Detection alone does not count.", fix: "/guard runs the kill-chain scanner and surfaces active chains awaiting closure." },
  Kill_Chains_Detected: { what: "Distinct attack kill-chains with any observed event this week, including log-only detections not yet remediated. Detected minus disrupted = open exposure.", fix: "/guard reviews detected chains and drives them to disruption (block/patch/quarantine)." },
  Pending_Chain_Proposals: { what: "Kill-chain proposals queued for operator approval — chains the autonomic layer identified but has not yet acted on.", fix: "/guard reviews and approves (or rejects) the pending proposals." },
  // Bow — autonomic
  Estimated_Agent_Time_Saved: { what: "Estimated hours for the backlog items agents finished this week, from minutes per kind of task.", fix: "/audit-mechanisms ensures the dojo and reflex engine are calibrated and operational." },
  // Brush — token efficiency
  Estimated_Cost_Savings: { what: "Dollars saved this week: cost-per-task improvement vs prior week at this week's task volume — an estimate from recorded token use at list prices, not your bill.", fix: "/cost-breakdown-audit attributes spend across model tiers and tasks to find the highest-ROI routing change." },
  Chain_Depth_Avg: { what: "Median Agent/Task tool-call count per session (orchestration load). High values signal sessions that lean heavily on subagents instead of inline work — correlates with latency and cost overhead.", fix: "/subagent-audit identifies sessions that over-orchestrate and proposes inline alternatives." },
  // Arts — craft
  Craft_Improvements: { what: "Real count of discrete craft wins this week — skill promotions plus completed arts backlog items. Vibe-alignment and doc-parity deltas are tracked as their own metrics and shown in the hero breakdown.", fix: "/improve-system accelerates the learning loop that drives this metric higher." },
  // Arts — Knowledge vault (cross-component: Knowledge → Governance)
  Wiki_Health_Score: { what: "0–100 composite health of the Knowledge vault: penalties for pending raw notes, orphaned articles, stale articles, and empty topic domains.", fix: "/wiki compiles pending raw notes, fixes orphaned articles, and updates stale content." },
  Wiki_Article_Count: { what: "Total curated wiki articles across all topic domains in the Knowledge vault. Informational — not a graded metric.", fix: "/wiki runs the compile step to process raw notes into curated articles." },
  Raw_Pending: { what: "Raw notes in the Knowledge vault inbox not yet compiled into wiki articles. Accumulation means the learning loop is stalled.", fix: "/wiki compiles the raw inbox into structured wiki articles." },
  Wiki_Orphans: { what: "Wiki articles with no incoming wikilinks from anywhere in the vault. Orphaned articles are hard to discover and dilute graph coverage.", fix: "/wiki cross-links orphaned articles to relevant existing content." },
  // Meta
  Instrumentation_Coverage: { what: "Percent of this pillar's gradeable metrics that are live (not simulated). Low coverage means the pillar score is based on thin data — the number is less trustworthy.", fix: "/audit-mechanisms surfaces un-wired scouts and missing telemetry fields that would bring more metrics live." },
}
