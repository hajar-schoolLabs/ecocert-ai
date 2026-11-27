/*
 * Factory dashboard: where the factory stands, its latest score and what to do next.
 * Uses only existing API routes: /api/factories/me, /api/applications,
 * /api/applications/{id}/result and /api/standards/published.
 * (The previous page is js/pages/dashboard.js, kept unchanged.)
 */
const factoryDashboard = document.getElementById("factory-dashboard");

const RESULT_STATUSES = ["ANALYSIS_COMPLETED", "NEEDS_REVISION", "CERTIFIED", "CONDITIONALLY_CERTIFIED", "REJECTED"];
const ACTIVE_STATUSES = ["DRAFT", "PENDING", "PROCESSING", "ANALYSIS_COMPLETED", "ERROR", "NEEDS_REVISION"];
const CERTIFIED_STATUSES = ["CERTIFIED", "CONDITIONALLY_CERTIFIED"];

// What the factory must do (or wait for), for the request it is working on
const NEXT_STEP = {
  DRAFT: ["bi-cloud-arrow-up", "Upload your documents", "Add the 4 documents, then submit the request.", "Continue the request"],
  NEEDS_REVISION: ["bi-arrow-repeat", "Corrections requested", "Read the comment of the administrator, replace the documents, then submit again.", "Make the corrections"],
  PENDING: ["bi-hourglass-split", "Waiting for the administrator", "Your request is complete. The administrator will launch the AI analysis.", "Follow the request"],
  PROCESSING: ["bi-cpu", "AI analysis in progress", "Five agents are reading your documents. It takes a few minutes.", "Follow the analysis"],
  ERROR: ["bi-cpu", "Analysis to be run again", "The administrator will run the analysis again. You have nothing to do.", "Follow the request"],
  ANALYSIS_COMPLETED: ["bi-clipboard-check", "Analysis completed", "Your score is ready. The administrator now takes the decision.", "See the results"],
};

const COUNTER_GROUPS = [
  { label: "Drafts", icon: "bi-pencil-square", tone: "neutral", statuses: ["DRAFT"] },
  { label: "In progress", icon: "bi-cpu", tone: "warning", statuses: ["PENDING", "PROCESSING", "ANALYSIS_COMPLETED", "ERROR"] },
  { label: "Corrections", icon: "bi-arrow-repeat", tone: "warning", statuses: ["NEEDS_REVISION"] },
  { label: "Certified", icon: "bi-patch-check", tone: "success", statuses: CERTIFIED_STATUSES },
  { label: "Closed", icon: "bi-archive", tone: "neutral", statuses: ["REJECTED", "CANCELLED", "WITHDRAWN"] },
];

function latestFirst(rows) {
  return [...rows].sort((a, b) => new Date(b.updated_at ?? b.created_at) - new Date(a.updated_at ?? a.created_at));
}

function greetingText() {
  const hour = new Date().getHours();
  if (hour < 5 || hour >= 18) return "Good evening";
  return hour < 12 ? "Good morning" : "Good afternoon";
}

function heroHtml(factory, applications) {
  const certified = latestFirst(applications).find((a) => CERTIFIED_STATUSES.includes(UI.normalizeStatus(a.status)));
  const badge = certified
    ? `<span class="fdash-seal is-certified"><i class="bi bi-patch-check-fill" aria-hidden="true"></i>
         ${UI.normalizeStatus(certified.status) === "CERTIFIED" ? "Certified" : "Certified with conditions"}
         · ${UI.escape(certified.standard_name)}</span>`
    : '<span class="fdash-seal"><i class="bi bi-patch-question" aria-hidden="true"></i> Not certified yet</span>';
  return `
    <section class="dash-hero fdash-hero">
      <div class="dash-hero-text">
        <span class="dash-eyebrow">${greetingText()}</span>
        <h2>${UI.escape(factory?.name ?? "Your factory")}</h2>
        <p class="fdash-meta">
          <span><i class="bi bi-building" aria-hidden="true"></i> ${UI.escape(factory?.sector ?? "-")}</span>
          <span><i class="bi bi-geo-alt" aria-hidden="true"></i> ${UI.escape(factory?.country ?? "-")}</span>
        </p>
        ${badge}
        <div class="dash-hero-actions mt-3">
          <a class="btn btn-light" href="/factory/requests/new"><i class="bi bi-plus-lg" aria-hidden="true"></i> New request</a>
          ${certified && factory ? `<a class="btn btn-outline-light" href="/usines/${encodeURIComponent(factory.id)}">
            <i class="bi bi-globe2" aria-hidden="true"></i> My public page</a>` : ""}
          <a class="btn btn-outline-light" href="/factory/profile"><i class="bi bi-sliders" aria-hidden="true"></i> Profile</a>
        </div>
      </div>
      <div class="fdash-hero-art" aria-hidden="true"><i class="bi bi-tree"></i></div>
    </section>`;
}

function nextStepHtml(active) {
  if (!active) {
    return `
      <section class="dash-card fdash-next">
        <header><h3>Next step</h3></header>
        <div class="fdash-next-body">
          <span class="fdash-next-icon"><i class="bi bi-rocket-takeoff" aria-hidden="true"></i></span>
          <div>
            <strong>Start a certification</strong>
            <p class="text-secondary mb-3">Choose a published standard and send your documents.</p>
            <a class="btn btn-primary btn-sm" href="/factory/requests/new">Create a request</a>
          </div>
        </div>
      </section>`;
  }
  const status = UI.normalizeStatus(active.status);
  const [icon, title, text, action] = NEXT_STEP[status] ?? NEXT_STEP.PENDING;
  return `
    <section class="dash-card fdash-next">
      <header><h3>Next step</h3><span>Request #${UI.escape(active.id)} · ${UI.escape(active.standard_name)}</span></header>
      <div class="fdash-next-body">
        <span class="fdash-next-icon is-${status.toLowerCase()}"><i class="bi ${icon}" aria-hidden="true"></i></span>
        <div class="flex-grow-1">
          <strong>${UI.escape(title)}</strong>
          <p class="text-secondary mb-3">${UI.escape(text)}</p>
          <a class="btn btn-primary btn-sm" href="/factory/requests/${encodeURIComponent(active.id)}">${UI.escape(action)}</a>
        </div>
      </div>
      <div class="fdash-journey">${UI.lifecycleBar(UI.lifecycleSteps(active.status, null))}</div>
    </section>`;
}

function scoreHtml(result, row) {
  if (!result) {
    return `
      <section class="dash-card fdash-score">
        <header><h3>Latest score</h3></header>
        <div class="dash-empty">
          <i class="bi bi-speedometer2" aria-hidden="true"></i>
          <span>Your score appears here after the AI analysis of a request.</span>
        </div>
      </section>`;
  }
  const criteria = result.criteria ?? [];
  const count = (status) => criteria.filter((c) => c.compliance_status === status).length;
  const toReview = criteria.length - count("COMPLIANT") - count("NON_COMPLIANT");
  return `
    <section class="dash-card fdash-score">
      <header><h3>Latest score</h3><span>${UI.escape(row.standard_name)} · ${UI.formatDate(result.finished_at)}</span></header>
      <div class="fdash-score-body">
        ${UI.scoreRing(result.global_score)}
        <div class="fdash-score-side">
          ${result.recommendation ? UI.badge(UI.RECOMMENDATION, result.recommendation) : ""}
          <div class="result-counts mt-2">
            <span class="gap-chip tone-success">${count("COMPLIANT")} compliant</span>
            <span class="gap-chip tone-danger">${count("NON_COMPLIANT")} non-compliant</span>
            ${toReview > 0 ? `<span class="gap-chip tone-warning">${toReview} to review</span>` : ""}
          </div>
          <a class="dash-link d-inline-block mt-3" href="/factory/requests/${encodeURIComponent(row.id)}">
            See the details <i class="bi bi-arrow-right" aria-hidden="true"></i></a>
        </div>
      </div>
      ${Object.keys(result.score_breakdown ?? {}).length ? `<div class="mt-3">${UI.scoreBreakdown(result.score_breakdown)}</div>` : ""}
    </section>`;
}

function pollutantsHtml(result) {
  const rows = (result?.criteria ?? []).filter((c) => c.retained_value !== null && c.retained_value !== undefined
    && Number(c.threshold_value) > 0);
  if (!rows.length) return "";
  const tones = { COMPLIANT: "success", NON_COMPLIANT: "danger", UNDETERMINED: "warning" };
  return `
    <section class="dash-card">
      <header><h3>Your emissions vs the limits</h3><span>% of each limit</span></header>
      <ul class="fdash-gauges">${rows.map((c) => {
        const percent = Math.round((Number(c.retained_value) / Number(c.threshold_value)) * 100);
        return `
          <li class="tone-${tones[c.compliance_status] ?? "warning"}">
            <div class="d-flex justify-content-between small mb-1">
              <strong>${UI.escape(c.code)}</strong>
              <span>${UI.escape(c.retained_value)} / ${UI.escape(c.threshold_value)} ${UI.escape(c.unit)}</span>
            </div>
            <div class="fdash-gauge" role="img" aria-label="${UI.escape(c.code)}: ${percent}% of the limit">
              <i style="width: ${Math.min(percent, 100)}%"></i><b style="left: ${Math.min(100, 10000 / Math.max(percent, 100))}%"></b>
            </div>
            <span class="fdash-gauge-text">${percent}% of the limit${percent > 100 ? " · above" : ""}</span>
          </li>`;
      }).join("")}</ul>
    </section>`;
}

function countersHtml(applications) {
  return `
    <section class="dash-kpis fdash-kpis" aria-label="My requests by status">
      ${COUNTER_GROUPS.map(({ label, icon, tone, statuses }) => {
        const value = applications.filter((a) => statuses.includes(UI.normalizeStatus(a.status))).length;
        return `
          <a class="dash-kpi tone-${value ? tone : "neutral"}" href="/factory/requests">
            <span class="dash-kpi-icon"><i class="bi ${icon}" aria-hidden="true"></i></span>
            <span class="dash-kpi-value">${value}</span>
            <span class="dash-kpi-label">${UI.escape(label)}</span>
          </a>`;
      }).join("")}
    </section>`;
}

function standardsHtml(standards) {
  const list = (standards ?? []).slice(0, 4);
  return `
    <section class="dash-card">
      <header><h3>Published standards</h3><span>${(standards ?? []).length} available</span></header>
      ${list.length ? `<ul class="dash-list">${list.map((v) => `
        <li>
          <span class="dash-avatar"><i class="bi bi-award" aria-hidden="true"></i></span>
          <span class="flex-grow-1"><strong>${UI.escape(v.standard?.name ?? "Standard")}</strong>
            <span class="d-block small text-secondary">Version ${UI.escape(v.version_number)}
            ${v.standard?.sector ? ` · ${UI.escape(v.standard.sector)}` : ""}</span></span>
        </li>`).join("")}</ul>
        <a class="dash-link" href="/factory/requests/new">Apply to a standard <i class="bi bi-arrow-right" aria-hidden="true"></i></a>`
        : '<div class="dash-empty"><i class="bi bi-journal" aria-hidden="true"></i><span>No standard is published yet.</span></div>'}
    </section>`;
}

const CHECKLIST = [
  ["bi-file-earmark-bar-graph", "Emission report", "PDF with the yearly values (NOx, SO2, PM...)"],
  ["bi-file-earmark-check", "Environmental permit", "Valid on the evaluation date"],
  ["bi-filetype-csv", "Sensor readings", "CSV: one row per day, one column per pollutant"],
  ["bi-clipboard2-check", "Inspection report", "Latest inspection of the plant"],
];

function checklistHtml() {
  return `
    <section class="dash-card">
      <header><h3>Documents to prepare</h3><span>PDF or CSV, 10 MB max</span></header>
      <ul class="fdash-checklist">${CHECKLIST.map(([icon, title, text]) => `
        <li><i class="bi ${icon}" aria-hidden="true"></i>
          <span><strong>${title}</strong><span class="d-block small text-secondary">${text}</span></span></li>`).join("")}
      </ul>
    </section>`;
}

async function loadFactoryDashboard() {
  UI.showLoading(factoryDashboard, "Loading your dashboard…");
  try {
    const [factory, applications, standards] = await Promise.all([
      API.getMyFactory().catch(() => null),
      API.getApplications(),
      API.getPublishedStandards().catch(() => []),
    ]);
    const sorted = latestFirst(applications);
    const active = sorted.find((a) => ACTIVE_STATUSES.includes(UI.normalizeStatus(a.status)));
    const withResult = sorted.find((a) => a.has_analysis && RESULT_STATUSES.includes(UI.normalizeStatus(a.status)));
    const result = withResult ? await API.getResult(withResult.id).catch(() => null) : null;

    factoryDashboard.innerHTML = `
      ${heroHtml(factory, applications)}
      ${countersHtml(applications)}
      <div class="dash-grid">
        <div class="dash-span-2 fdash-stack">
          ${nextStepHtml(active)}
          ${scoreHtml(result, withResult)}
        </div>
        <div class="fdash-stack">
          ${pollutantsHtml(result)}
          ${standardsHtml(standards)}
          ${checklistHtml()}
        </div>
        <section class="dash-card dash-span-3">
          <header><h3>Latest requests</h3>
            <a class="dash-link" href="/factory/requests">All my requests <i class="bi bi-arrow-right" aria-hidden="true"></i></a></header>
          <div id="fdash-latest"></div>
        </section>
      </div>`;
    const latest = document.getElementById("fdash-latest");
    if (applications.length) latest.innerHTML = UI.requestsTable(sorted.slice(0, 5));
    else UI.showEmpty(latest, "You have no certification requests yet.",
      '<a class="btn btn-primary btn-sm" href="/factory/requests/new">Create your first request</a>');
  } catch (error) {
    UI.showError(factoryDashboard, error.message, loadFactoryDashboard);
  }
}

Auth.protectPage(loadFactoryDashboard);
