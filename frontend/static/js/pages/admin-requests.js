/*
 * Admin: requests sent by the factories, and the launch of their analysis (Agents 2 to 5).
 * Data comes from GET /api/admin/applications (admin role required on the server).
 */
const requestsList = document.getElementById("requests-list");
const searchInput = document.getElementById("filter-search");
const statusSelect = document.getElementById("filter-status");
let latestRequestsLoad = 0;

const REQUEST_STATUS_LABELS = {
  PENDING: "Pending",
  PROCESSING: "Analysis in progress",
  ANALYSIS_COMPLETED: "Analysis completed",
  NEEDS_REVISION: "Needs revision",
  ERROR: "Error",
  CERTIFIED: "Certified",
  CONDITIONALLY_CERTIFIED: "Conditionally certified",
  REJECTED: "Rejected",
  WITHDRAWN: "Withdrawn",
  CANCELLED: "Cancelled",
};
const DOCUMENT_LABELS = {
  EMISSION: "Emission report",
  PERMIT: "Permit",
  SENSORS: "Sensor logs",
  INSPECTION: "Inspection report",
};

/** Goes through request() of api.js, so the token and the error messages behave as everywhere else. */
function getAdminApplications(status, search) {
  const params = new URLSearchParams();
  if (status) params.set("status", status);
  if (search) params.set("q", search);
  const query = params.toString();
  return request(`/api/admin/applications${query ? `?${query}` : ""}`);
}
const getAdminApplication = (id) => request(`/api/admin/applications/${encodeURIComponent(id)}`);

// function statusLabel(status) {
//   const label = REQUEST_STATUS_LABELS[status] ?? status;
//   return `<span class="badge text-bg-secondary">${UI.escape(label)}</span>`;
// }
// Every status was the same gray badge: the colors of ui.js (green, orange, red...) are reused,
// with the admin wording kept.
function statusLabel(status) {
  const label = REQUEST_STATUS_LABELS[status] ?? status;
  const tone = UI.APPLICATION_STATUS[status]?.tone ?? "neutral";
  return `<span class="status-badge status-${tone}">${UI.escape(label)}</span>`;
}

function formatSize(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function renderRequests(applications) {
  if (applications.length === 0) {
    UI.showEmpty(requestsList, "No request matches.");
    return;
  }
  const rows = applications.map((a) => `
    <tr data-request-row="${UI.escape(a.id)}">
      <td class="batch-cell">${CAN_LAUNCH.includes(a.status) ? `
        <input class="form-check-input" type="checkbox" data-batch-select="${UI.escape(a.id)}"
               aria-label="Select request ${UI.escape(a.id)} (${UI.escape(a.factory.name)})"
               ${selectedIds.has(String(a.id)) ? "checked" : ""}>` : ""}</td>
      <!-- <td>#${UI.escape(a.id)}</td> -->
      <td>${UI.escape(a.id)}</td>
      <td class="fw-semibold">${UI.escape(a.factory.name)}
        <div class="text-secondary small fw-normal">${UI.escape(a.factory.sector)} · ${UI.escape(a.factory.country)}</div>
      </td>
      <td>${UI.escape(a.standard_name)} <span class="text-secondary">v${UI.escape(a.version_number)}</span></td>
      <td data-status-cell>${statusLabel(a.status)}</td>
      <td>${UI.formatDate(a.submitted_at)}</td>
      <td>${UI.escape(a.documents_count)}</td>
      <td class="text-end">
        <button class="btn btn-outline-secondary btn-sm" type="button" data-toggle-request="${UI.escape(a.id)}">Details</button>
      </td>
    </tr>
    <tr hidden data-detail-row="${UI.escape(a.id)}"><td colspan="8" class="bg-light"></td></tr>`).join("");

  const launchable = applications.filter((a) => CAN_LAUNCH.includes(a.status));
  // Selected rows that are no longer launchable (or filtered out) are dropped
  const visible = new Set(launchable.map((a) => String(a.id)));
  [...selectedIds].forEach((id) => { if (!visible.has(id)) selectedIds.delete(id); });

  requestsList.innerHTML = `
    ${batchBar(launchable.length)}
    <div class="table-responsive">
      <table class="table align-middle">
        <thead>
          <tr>
            <th class="batch-cell">${launchable.length ? `
              <input class="form-check-input" type="checkbox" data-batch-all
                     aria-label="Select all the requests that can be analysed">` : ""}</th>
            <th>No.</th><th>Factory</th><th>Standard</th><th>Status</th><th>Submitted on</th><th>Documents</th>
            <th><span class="visually-hidden">Details</span></th>
          </tr>
        </thead>
        <tbody>${rows}</tbody>
      </table>
    </div>`;
  updateBatchBar();
}

function renderDetail(detail) {
  const documents = detail.documents.length
    ? detail.documents.map((d) => `
        <li>${UI.escape(DOCUMENT_LABELS[d.document_type] ?? d.document_type)} :
          ${UI.escape(d.original_filename)} <span class="text-secondary">(${formatSize(d.size_bytes)}, uploaded on ${UI.formatDate(d.uploaded_at)})</span>
        </li>`).join("")
    : '<li class="text-secondary">No documents.</li>';
  const history = detail.status_history.map((h) => `
        <li>${UI.formatDate(h.changed_at)} :
          ${h.from_status ? `${UI.escape(REQUEST_STATUS_LABELS[h.from_status] ?? h.from_status)} → ` : ""}${UI.escape(REQUEST_STATUS_LABELS[h.to_status] ?? h.to_status)}
          <span class="text-secondary">(${UI.escape(h.reason)})</span>
        </li>`).join("");
  // return `
  //   <div class="row g-4 py-2">
  //     <div class="col-md-6"><h3 class="h6">Documents</h3><ul class="mb-0">${documents}</ul></div>
  //     <div class="col-md-6"><h3 class="h6">History</h3><ul class="mb-0">${history}</ul></div>
  //   </div>`;
  return `
    <div class="row g-4 py-2">
      <div class="col-md-6"><h3 class="h6">Documents</h3><ul class="mb-0">${documents}</ul></div>
      <div class="col-md-6"><h3 class="h6">History</h3><ul class="mb-0">${history}</ul></div>
      <div class="col-12" data-analysis-panel="${UI.escape(detail.id)}">${renderAnalysis(detail)}</div>
    </div>`;
}

/* ── Analysis (Agents 2 to 5) ───────────────────────────────────────────── */

// The orchestrator starts an analysis from these statuses; ERROR means "run it again".
const CAN_LAUNCH = ["PENDING", "ERROR"];
const AGENT_NAMES = {
  EMISSION: "Agent 2 · Emissions",
  VERIFICATION: "Agent 3 · Documents",
  SCORING: "Agent 4 · Score",
  REPORT: "Agent 5 · Report",
};

const runAnalysis = (id) =>
  request(`/api/agents/pipelines/applications/${encodeURIComponent(id)}/run`, { method: "POST" });

function launchButton(detail) {
  if (!CAN_LAUNCH.includes(detail.status)) return "";
  const label = detail.latest_analysis ? "Run the analysis again" : "Launch analysis";
  return `
    <button class="btn btn-success btn-sm" type="button" data-run-analysis="${UI.escape(detail.id)}">
      <i class="bi bi-play-fill" aria-hidden="true"></i> ${label}
    </button>`;
}

function renderAgents(agents) {
  if (!agents.length) return "";
  const items = agents.map((a) => `
    <li class="d-flex flex-wrap gap-2 align-items-center">
      <span>${UI.escape(AGENT_NAMES[a.code] ?? a.code)}</span>
      ${UI.badge(UI.AGENT_STATUS, a.status)}
      ${a.error_message ? `<span class="text-danger small">${UI.escape(a.error_message)}</span>` : ""}
    </li>`).join("");
  return `<ul class="list-unstyled d-grid gap-1 mb-3">${items}</ul>`;
}

// function renderReport(report) {
//   if (!report) return "";
//   const points = (report.analysis ?? []).map((p) => `<li>${UI.escape(p)}</li>`).join("");
//   const list = (title, values) => values?.length
//     ? `<p class="mb-1"><strong>${title}:</strong> ${values.map(UI.escape).join(", ")}</p>` : "";
//   return `
//     <div class="border rounded p-3 bg-white">
//       <h4 class="h6">Report (Agent 5)</h4>
//       <p>${UI.escape(report.factory_summary ?? "")}</p>
//       ${points ? `<ul>${points}</ul>` : ""}
//       ${list("Compliant pollutants", report.compliant_pollutants)}
//       ${list("Non-compliant pollutants", report.non_compliant_pollutants)}
//       ${list("Inconsistencies", report.inconsistencies)}
//       <p class="mb-1"><strong>Permit:</strong> ${UI.escape(report.permit_status ?? "-")}
//         · <strong>Inspection:</strong> ${UI.escape(report.inspection_status ?? "-")}</p>
//       <p class="mb-0"><strong>Conclusion:</strong> ${UI.escape(report.conclusion ?? "")}</p>
//     </div>`;
// }

// The report was plain text lines. It is now a visual report: score ring, score
// breakdown, one explained row per pollutant (spec §9), and a PDF export.
const PERMIT_TONES = {
  valid: ["success", "Valid"], expired: ["danger", "Expired"],
  missing: ["danger", "Missing"], needs_review: ["warning", "To review"],
};
const INSPECTION_TONES = {
  compliant: ["success", "Compliant"], non_compliant: ["danger", "Non-compliant"],
  needs_review: ["warning", "To review"],
};
const COMPLIANCE_TONES = { COMPLIANT: "success", NON_COMPLIANT: "danger", UNDETERMINED: "warning" };

function fact(label, [tone, value]) {
  return `<div class="report-fact tone-${tone}"><span>${UI.escape(label)}</span><strong>${UI.escape(value)}</strong></div>`;
}

function explanationTable(details) {
  if (!details?.length) return "";
  const rows = details.map((row) => {
    const value = row.value === null || row.value === undefined ? "-" : `${row.value} ${row.unit ?? ""}`;
    const limit = row.limit === null || row.limit === undefined ? "-" : `${row.limit} ${row.unit ?? ""}`;
    return `
      <tr class="result-row tone-${COMPLIANCE_TONES[row.compliance_status] ?? "warning"}">
        <td class="fw-semibold">${UI.escape(row.code)}
          ${row.is_blocking ? '<div class="blocking-tag">Blocking</div>' : ""}</td>
        <td>${UI.escape(value)}</td>
        <td>${UI.escape(limit)}</td>
        <td>${UI.gapChip(row.gap_percent)}</td>
        <td>${UI.pointsBar(row.points, row.max_points)}</td>
        <td class="explain-text">${UI.escape(row.explanation)}</td>
      </tr>`;
  }).join("");
  return `
    <section>
      <h5 class="report-section-title"><i class="bi bi-bar-chart-steps" aria-hidden="true"></i>
        Why this score: pollutant by pollutant</h5>
      <div class="table-responsive">
        <table class="table explain-table align-middle">
          <thead><tr><th>Pollutant</th><th>Value</th><th>Limit</th><th>Gap</th>
            <th>Points</th><th>Explanation</th></tr></thead>
          <tbody>${rows}</tbody>
        </table>
      </div>
    </section>`;
}

function renderReport(report, analysis = {}, detail = {}) {
  if (!report) return "";
  const scoring = analysis.scoring ?? {};
  const details = report.pollutant_details?.length ? report.pollutant_details : scoring.pollutant_details;
  const breakdown = Object.keys(report.score_breakdown ?? {}).length
    ? report.score_breakdown : scoring.score_breakdown;
  const score = analysis.global_score ?? report.score;
  const points = (report.analysis ?? []).map((p) => `<li>${UI.escape(p)}</li>`).join("");
  const inconsistencies = (report.inconsistencies ?? []).map((p) => `<li>${UI.escape(p)}</li>`).join("");
  const pollutantFact = (label, values, tone) =>
    fact(label, [values?.length ? tone : "neutral", values?.length ? values.join(", ") : "None"]);

  return `
    <article class="report-card mt-2">
      <header class="report-hero">
        ${UI.scoreRing(score)}
        <div>
          <div class="report-eyebrow">AI report · Agent 5</div>
          <h4>${UI.escape(detail.factory?.name ?? "Factory")}</h4>
          <p class="text-secondary mb-2">${UI.escape(detail.standard_name ?? "")}
            ${detail.version_number ? `v${UI.escape(detail.version_number)}` : ""}</p>
          <div class="d-flex flex-wrap gap-2">
            ${analysis.recommendation ? UI.badge(UI.RECOMMENDATION, analysis.recommendation) : ""}
            ${report.decision ? `<span class="status-badge status-${UI.scoreTone(score)}">Proposed: ${UI.escape(report.decision)}</span>` : ""}
          </div>
        </div>
        <div class="report-hero-actions">
          <button class="btn btn-outline-primary btn-sm" type="button"
                  data-download-report="${UI.escape(detail.id ?? "")}">
            <i class="bi bi-file-earmark-pdf" aria-hidden="true"></i> Download PDF
          </button>
        </div>
      </header>
      <div class="report-body">
        <p class="mb-0">${UI.escape(report.factory_summary ?? "")}</p>
        <div class="report-facts">
          ${pollutantFact("Compliant", report.compliant_pollutants, "success")}
          ${pollutantFact("Non-compliant", report.non_compliant_pollutants, "danger")}
          ${fact("Permit", PERMIT_TONES[report.permit_status] ?? ["neutral", report.permit_status ?? "-"])}
          ${fact("Inspection", INSPECTION_TONES[report.inspection_status] ?? ["neutral", report.inspection_status ?? "-"])}
        </div>
        ${breakdown && Object.keys(breakdown).length ? `
          <section>
            <h5 class="report-section-title"><i class="bi bi-pie-chart" aria-hidden="true"></i>
              Score breakdown</h5>
            ${UI.scoreBreakdown(breakdown)}
          </section>` : ""}
        ${explanationTable(details)}
        ${points ? `
          <section>
            <h5 class="report-section-title"><i class="bi bi-list-check" aria-hidden="true"></i> Analysis</h5>
            <ul class="report-points">${points}</ul>
          </section>` : ""}
        ${inconsistencies ? `
          <section>
            <h5 class="report-section-title"><i class="bi bi-exclamation-triangle" aria-hidden="true"></i>
              Inconsistencies</h5>
            <ul class="report-warning-list">${inconsistencies}</ul>
          </section>` : ""}
        <div class="report-callout"><strong>Conclusion.</strong> ${UI.escape(report.conclusion ?? "")}</div>
      </div>
    </article>`;
}

const downloadReportPdf = (id) =>
  requestBlob(`/api/admin/applications/${encodeURIComponent(id)}/report.pdf`);

async function downloadReport(button) {
  const id = button.dataset.downloadReport;
  UI.setBusy(button, true);
  try {
    const blob = await downloadReportPdf(id);
    const url = URL.createObjectURL(blob);
    const link = Object.assign(document.createElement("a"), {
      href: url, download: `ecocert-report-request-${id}.pdf`,
    });
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 10000);
  } catch (error) {
    UI.showAlert(error.message);
  } finally {
    UI.setBusy(button, false);
  }
}

function renderAnalysis(detail) {
  const analysis = detail.latest_analysis;
  let body;
  if (!analysis) {
    body = '<p class="text-secondary mb-2">No analysis has run for this request yet.</p>';
  } else {
    const score = analysis.global_score === null ? "-" : `${analysis.global_score} / 100`;
    body = `
      <p class="mb-2">Attempt ${UI.escape(analysis.attempt_number)} ·
        ${UI.badge(UI.AGENT_STATUS, analysis.status)} ·
        started on ${UI.formatDate(analysis.started_at)}</p>
      <p class="mb-2"><strong>Score:</strong> ${UI.escape(score)}
        ${analysis.recommendation ? ` · ${UI.badge(UI.RECOMMENDATION, analysis.recommendation)}` : ""}</p>
      ${analysis.error_message
        ? `<div class="alert status-danger border-0 py-2">${UI.escape(analysis.error_message)}</div>` : ""}
      ${renderAgents(analysis.agents)}
      ${renderReport(analysis.report, analysis, detail)}
      ${renderDecision(detail)}`;
  }
  return `
    <div class="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-2">
      <h3 class="h6 mb-0">Analysis</h3>
      ${launchButton(detail)}
    </div>
    ${body}
    <p class="small text-secondary mb-0" data-analysis-progress hidden aria-live="polite">
      <span class="spinner-border spinner-border-sm" aria-hidden="true"></span>
      Agents 2 to 5 are running. With the local model this can take several minutes:
      keep this page open.
    </p>`;
}

/* ── Decision of the administrator ──────────────────────────────────────── */

const DECISION_CHOICES = [
  ["GRANTED", "Certify"],
  ["CONDITIONAL", "Certify with conditions"],
  ["CORRECTIONS_REQUESTED", "Request corrections"],
  ["REJECTED", "Reject"],
];

const takeDecision = (id, body) =>
  request(`/api/admin/applications/${encodeURIComponent(id)}/decision`, { method: "POST", json: body });

function renderDecision(detail) {
  const analysis = detail.latest_analysis;
  if (analysis.decision) {
    const d = analysis.decision;
    return `
      <div class="border rounded p-3 bg-white mt-3">
        <h4 class="h6">Decision</h4>
        <div class="mb-2">${UI.badge(UI.DECISION, d.decision)}</div>
        <p class="mb-1">${UI.escape(d.justification)}</p>
        <p class="small text-secondary mb-0">Decided on ${UI.formatDate(d.decided_at)}
          ${d.valid_until ? ` · valid until ${UI.formatDate(d.valid_until)}` : ""}</p>
      </div>`;
  }
  if (detail.status !== "ANALYSIS_COMPLETED") return "";
  const id = UI.escape(detail.id);
  const options = DECISION_CHOICES.map(([value, label]) =>
    `<option value="${value}">${label}</option>`).join("");
  return `
    <form class="border rounded p-3 bg-white mt-3" data-decision-form="${id}" novalidate>
      <h4 class="h6">Your decision</h4>
      <p class="small text-secondary">The AI only recommends. The decision is yours, and the factory will see it with your justification.</p>
      <div class="row g-2">
        <div class="col-md-6">
          <label class="form-label" for="decision-${id}">Decision</label>
          <select class="form-select" id="decision-${id}" name="decision" required>
            <option value="">Choose…</option>${options}
          </select>
        </div>
        <div class="col-md-6" data-validity>
          <label class="form-label" for="valid-${id}">Valid until <span class="text-secondary">(optional)</span></label>
          <input class="form-control" id="valid-${id}" name="valid_until" type="date">
        </div>
        <div class="col-12">
          <label class="form-label" for="justification-${id}">Justification</label>
          <textarea class="form-control" id="justification-${id}" name="justification" rows="3"
                    minlength="10" maxlength="2000" required
                    placeholder="Why this decision; the conditions or the corrections expected"></textarea>
        </div>
      </div>
      <div class="d-flex justify-content-end mt-2">
        <button class="btn btn-primary btn-sm" type="submit">Save the decision</button>
      </div>
    </form>`;
}

async function submitDecision(form) {
  const id = form.dataset.decisionForm;
  const decision = form.elements.decision.value;
  const justification = form.elements.justification.value.trim();
  const validUntil = form.elements.valid_until.value;
  form.querySelector("[data-decision-error]")?.remove();
  const fail = (message) => form.insertAdjacentHTML("afterbegin",
    `<div class="alert status-danger border-0 py-2" data-decision-error>${UI.escape(message)}</div>`);
  if (!decision) return fail("Choose a decision.");
  if (justification.length < 10) return fail("Write a justification of at least 10 characters.");

  const certifying = decision === "GRANTED" || decision === "CONDITIONAL";
  const button = form.querySelector('button[type="submit"]');
  UI.setBusy(button, true);
  try {
    await takeDecision(id, {
      decision, justification, valid_until: certifying && validUntil ? validUntil : null,
    });
    const cell = form.closest("td");
    cell.innerHTML = renderDetail(await getAdminApplication(id));
    refreshStatus(id);
  } catch (error) {
    UI.setBusy(button, false);
    fail(error.message);
  }
}

async function launchAnalysis(button) {
  const id = button.dataset.runAnalysis;
  const panel = requestsList.querySelector(`[data-analysis-panel="${CSS.escape(id)}"]`);
  const cell = panel.closest("td");
  const progress = panel.querySelector("[data-analysis-progress]");
  UI.setBusy(button, true);
  progress.hidden = false;
  let failure = null;
  try {
    // await runAnalysis(id);
    const result = await runAnalysis(id);
    // With the Celery worker the API answers at once ("queued"): wait until the
    // request leaves "Analysis in progress", showing each agent as it finishes.
    if (result && result.status === "queued") await waitForAnalysis(id, cell);
  } catch (error) {
    failure = error.message;
  }
  // Show the saved result (or the saved error), then refresh the status in the list
  try {
    cell.innerHTML = renderDetail(await getAdminApplication(id));
    if (failure) {
      cell.querySelector(`[data-analysis-panel="${CSS.escape(id)}"]`).insertAdjacentHTML(
        "afterbegin", `<div class="alert status-danger border-0 py-2">${UI.escape(failure)}</div>`);
    }
  } catch (error) {
    progress.hidden = true;
    UI.setBusy(button, false);
    panel.insertAdjacentHTML("afterbegin",
      `<div class="alert status-danger border-0 py-2">${UI.escape(failure ?? error.message)}</div>`);
    return;
  }
  refreshStatus(id);
}

const POLL_DELAY_MS = 5000;
const POLL_MAX_MS = 60 * 60 * 1000; // the worker stops a task after 1 hour

/** Reads the request every 5 s while the worker runs the agents. */
async function waitForAnalysis(id, cell) {
  const started = Date.now();
  while (Date.now() - started < POLL_MAX_MS) {
    await new Promise((resolve) => setTimeout(resolve, POLL_DELAY_MS));
    if (!cell.isConnected) return; // the admin closed the details or left the page
    const detail = await getAdminApplication(id);
    if (detail.status !== "PROCESSING") return;
    cell.innerHTML = renderDetail(detail);
    const progress = cell.querySelector("[data-analysis-progress]");
    if (progress) progress.hidden = false;
    cell.querySelectorAll("[data-run-analysis]").forEach((b) => UI.setBusy(b, true));
  }
  throw new Error("The analysis is still running. Refresh the page later to see the result.");
}

/** Updates the status badge of one row without closing its open details. */
async function refreshStatus(id) {
  try {
    const applications = await getAdminApplications(statusSelect.value, searchInput.value.trim());
    const current = applications.find((a) => String(a.id) === String(id));
    const button = requestsList.querySelector(`[data-toggle-request="${CSS.escape(id)}"]`);
    // if (current && button) button.closest("tr").children[3].innerHTML = statusLabel(current.status);
    // The checkbox column moved the status cell: it is found by its data attribute.
    if (current && button) setRowStatus(id, current.status);
  } catch {
    // The list keeps the old badge; the details already show the new status.
  }
}

/* ── Launch several requests at once (spec §3.2: "one or several") ─────── */

const selectedIds = new Set();
let batchWatch = null;

const runBatch = (ids) =>
  request("/api/agents/pipelines/applications/run-batch", {
    method: "POST",
    json: { application_ids: ids.map(Number) },
  });

function batchBar(launchableCount) {
  if (!launchableCount && !batchWatch) return '<div id="batch-bar" hidden></div>';
  return `
    <div class="batch-bar" id="batch-bar" aria-live="polite">
      <div class="batch-bar-text">
        <span class="batch-bar-icon"><i class="bi bi-collection-play" aria-hidden="true"></i></span>
        <span data-batch-count>Select requests to analyse them together.</span>
      </div>
      <div class="batch-progress" data-batch-progress hidden></div>
      <button class="btn btn-success btn-sm ms-auto" type="button" data-batch-launch disabled>
        <i class="bi bi-play-fill" aria-hidden="true"></i> Launch selected
      </button>
    </div>`;
}

function updateBatchBar() {
  const count = selectedIds.size;
  const label = requestsList.querySelector("[data-batch-count]");
  const button = requestsList.querySelector("[data-batch-launch]");
  if (!label || !button) return;
  label.textContent = count
    ? `${count} request${count > 1 ? "s" : ""} selected. They run one after another.`
    : "Select requests to analyse them together.";
  button.disabled = count === 0 || Boolean(batchWatch);
  requestsList.querySelector("#batch-bar")?.classList.toggle("is-active", count > 0 || Boolean(batchWatch));
  const all = requestsList.querySelector("[data-batch-all]");
  if (all) {
    const boxes = requestsList.querySelectorAll("[data-batch-select]");
    all.checked = boxes.length > 0 && [...boxes].every((box) => box.checked);
    all.indeterminate = count > 0 && !all.checked;
  }
}

function setRowStatus(id, status) {
  const row = requestsList.querySelector(`[data-request-row="${CSS.escape(String(id))}"]`);
  if (!row) return;
  row.querySelector("[data-status-cell]").innerHTML = statusLabel(status);
  const cell = row.querySelector(".batch-cell");
  if (!CAN_LAUNCH.includes(status) && cell) cell.innerHTML = "";
}

function renderBatchProgress(states) {
  const box = requestsList.querySelector("[data-batch-progress]");
  if (!box) return;
  const total = states.length;
  const done = states.filter((s) => s !== "PROCESSING").length;
  const failed = states.filter((s) => s === "ERROR").length;
  const percent = total ? Math.round((done / total) * 100) : 0;
  box.hidden = false;
  box.innerHTML = `
    <div class="d-flex justify-content-between small mb-1">
      <span>${done} of ${total} analysed${failed ? ` · <span class="text-danger">${failed} failed</span>` : ""}</span>
      <span>${percent}%</span>
    </div>
    <div class="progress" role="progressbar" aria-label="Batch progress"
         aria-valuenow="${percent}" aria-valuemin="0" aria-valuemax="100">
      <div class="progress-bar ${done < total ? "progress-bar-striped progress-bar-animated" : ""}"
           style="width: ${percent}%"></div>
    </div>`;
}

async function launchSelected(button) {
  const ids = [...selectedIds];
  if (!ids.length) return;
  const confirmed = window.confirm(
    `Launch the analysis of ${ids.length} request${ids.length > 1 ? "s" : ""}? ` +
    "The worker runs them one after another (several minutes each with the local model).",
  );
  if (!confirmed) return;
  UI.setBusy(button, true);
  let answer;
  try {
    answer = await runBatch(ids);
  } catch (error) {
    UI.setBusy(button, false);
    UI.showAlert(error.message);
    return;
  }
  selectedIds.clear();
  const queued = answer.results.filter((r) => r.status === "queued").map((r) => String(r.application_id));
  const refused = answer.results.filter((r) => r.status === "refused");
  queued.forEach((id) => setRowStatus(id, "PROCESSING"));
  requestsList.querySelectorAll("[data-batch-select]").forEach((box) => { box.checked = false; });
  const refusedText = refused.length
    ? ` Not started: ${refused.map((r) => `#${r.application_id} (${r.detail})`).join("; ")}.` : "";
  UI.showAlert(`${answer.queued} analysis queued.${refusedText}`, refused.length ? "warning" : "success");
  UI.setBusy(button, false);
  if (queued.length) watchBatch(queued);
  updateBatchBar();
}

/** Reads the list every 5 s and updates the badges until every queued request is done. */
function watchBatch(ids) {
  if (batchWatch) clearInterval(batchWatch);
  renderBatchProgress(ids.map(() => "PROCESSING"));
  const tick = async () => {
    let applications;
    try {
      applications = await getAdminApplications("", "");
    } catch {
      return; // tried again at the next tick
    }
    const states = ids.map((id) => applications.find((a) => String(a.id) === id)?.status ?? "PROCESSING");
    ids.forEach((id, index) => setRowStatus(id, states[index]));
    renderBatchProgress(states);
    if (states.every((s) => s !== "PROCESSING")) {
      clearInterval(batchWatch);
      batchWatch = null;
      updateBatchBar();
      const failed = states.filter((s) => s === "ERROR").length;
      UI.showAlert(
        failed ? `The batch is finished: ${failed} analysis failed. Open its details to run it again.`
          : "The batch is finished. Open each request to read its report and decide.",
        failed ? "warning" : "success",
      );
    }
  };
  batchWatch = setInterval(tick, POLL_DELAY_MS);
  updateBatchBar();
}

async function loadRequests() {
  latestRequestsLoad += 1;
  const thisLoad = latestRequestsLoad;
  UI.showLoading(requestsList, "Loading requests…");
  try {
    const applications = await getAdminApplications(statusSelect.value, searchInput.value.trim());
    if (thisLoad !== latestRequestsLoad) return;
    if (!Array.isArray(applications)) throw new Error("The server response for the requests is invalid.");
    renderRequests(applications);
  } catch (error) {
    if (thisLoad === latestRequestsLoad) UI.showError(requestsList, error.message, loadRequests);
  }
}

requestsList.addEventListener("click", async (event) => {
  const batchLaunch = event.target.closest("[data-batch-launch]");
  if (batchLaunch) {
    launchSelected(batchLaunch);
    return;
  }
  const pdf = event.target.closest("[data-download-report]");
  if (pdf) {
    downloadReport(pdf);
    return;
  }
  const launch = event.target.closest("[data-run-analysis]");
  if (launch) {
    launchAnalysis(launch);
    return;
  }
  const button = event.target.closest("[data-toggle-request]");
  if (!button) return;
  const id = button.dataset.toggleRequest;
  const row = requestsList.querySelector(`[data-detail-row="${CSS.escape(id)}"]`);
  const cell = row.firstElementChild;
  if (!row.hidden) {
    row.hidden = true;
    return;
  }
  row.hidden = false;
  if (cell.dataset.loaded) return;
  cell.textContent = "Loading…";
  UI.setBusy(button, true);
  try {
    cell.innerHTML = renderDetail(await getAdminApplication(id));
    cell.dataset.loaded = "1";
  } catch (error) {
    cell.textContent = error.message;
  } finally {
    UI.setBusy(button, false);
  }
});

requestsList.addEventListener("submit", (event) => {
  const form = event.target.closest("[data-decision-form]");
  if (!form) return;
  event.preventDefault();
  submitDecision(form);
});

// The validity date only applies to a certification
requestsList.addEventListener("change", (event) => {
  const box = event.target.closest("[data-batch-select]");
  if (box) {
    if (box.checked) selectedIds.add(box.dataset.batchSelect);
    else selectedIds.delete(box.dataset.batchSelect);
    updateBatchBar();
    return;
  }
  if (event.target.closest("[data-batch-all]")) {
    requestsList.querySelectorAll("[data-batch-select]").forEach((item) => {
      item.checked = event.target.checked;
      if (item.checked) selectedIds.add(item.dataset.batchSelect);
      else selectedIds.delete(item.dataset.batchSelect);
    });
    updateBatchBar();
    return;
  }
  const select = event.target.closest('[data-decision-form] select[name="decision"]');
  if (!select) return;
  const certifying = select.value === "GRANTED" || select.value === "CONDITIONAL";
  select.form.querySelector("[data-validity]").hidden = !certifying;
});

let searchTimer;
searchInput.addEventListener("input", () => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(loadRequests, 300);
});
statusSelect.addEventListener("change", loadRequests);
document.getElementById("requests-filters").addEventListener("submit", (e) => e.preventDefault());

window.AdminPage = { load: loadRequests };
