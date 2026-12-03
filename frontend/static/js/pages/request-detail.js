/*
 * Request details: lifecycle bar, actions, documents, analysis progress and results.
 * The factory never starts an analysis: the administrator does. This page shows
 * the file status, lets the factory submit, edit, cancel or withdraw when the
 * lifecycle allows it (README 12), polls the progress while it runs, then shows the results.
 */

const POLL_INTERVAL_MS = 3000;

// Step 1 runs once per standard version, so it is always done for a request.
const STANDARD_STEP_LABEL = "Standard criteria";
const AGENT_STEPS = [
  { code: "EMISSION", label: "Emission report" },
  { code: "VERIFICATION", label: "Document verification" },
  { code: "SCORING", label: "Certification score" },
  { code: "REPORT", label: "Report" },
];

// const CHART_COLORS = {
//   COMPLIANT: "#3c6751",
//   NON_COMPLIANT: "#9b3d2a",
//   UNDETERMINED: "#bba284",
//   threshold: "#4a3121",
// };
// The spec asks for a green / orange / red code: "undetermined" is orange now.
const CHART_COLORS = {
  COMPLIANT: "#2f7a52",
  NON_COMPLIANT: "#b4472f",
  UNDETERMINED: "#d08a2e",
  threshold: "#4a3121",
};
const RESULT_TONES = { COMPLIANT: "success", NON_COMPLIANT: "danger", UNDETERMINED: "warning" };
const SCORE_MESSAGES = {
  success: "Your score is in the certification range (80 and more).",
  warning: "Your score is in the conditional range (60 to 79).",
  danger: "Your score is under 60, the minimum for a conditional certification.",
  neutral: "No score is available.",
};

const OPERATOR_SYMBOLS = { "<": "<", "<=": "≤", ">": ">", ">=": "≥", "=": "=" };

const requestId = Number(document.getElementById("request-page").dataset.requestId);
const requestState = document.getElementById("request-state");
const requestContent = document.getElementById("request-content");
const documentsList = document.getElementById("documents-list");
const progressSteps = document.getElementById("progress-steps");
const progressWarning = document.getElementById("progress-warning");
const resultsSection = document.getElementById("results-section");
const requestActions = document.getElementById("request-actions");

// Statuses where an analysis report exists and is worth showing.
const STATUSES_WITH_RESULTS = [
  "ANALYSIS_COMPLETED", "NEEDS_REVISION", "CERTIFIED", "CONDITIONALLY_CERTIFIED", "REJECTED", "WITHDRAWN",
];

let application = null;
let latestProgress = null;
let pollTimer = null;
let criteriaChart = null;

/* ---------- Header and status message ---------- */

function missingDocuments() {
  const uploadedTypes = application.documents.map((row) => row.document_type);
  return application.standard_version.required_documents
    .filter((row) => row.is_required && !uploadedTypes.includes(row.document_type));
}

function missingNames() {
  return missingDocuments().map((row) => UI.DOCUMENT_TYPES[row.document_type] ?? row.document_type).join(", ");
}

function statusMessage() {
  const complete = missingDocuments().length === 0;
  switch (application.status) {
    case "DRAFT":
      return complete
        ? { tone: "success", text: "Your file is complete. Submit it when you are ready, so the administrator can validate it." }
        : { tone: "warning", text: `This request is a draft. Add the missing documents, then submit it. Missing: ${missingNames()}.` };
    case "PENDING":
      return {
        tone: "neutral",
        text: "Your request is submitted and waiting for validation. The administrator will launch the analysis.",
      };
    case "PROCESSING":
      return { tone: "info", text: "The analysis is in progress. This page updates automatically." };
    case "ERROR":
      return {
        tone: "danger",
        text: "A problem occurred during the analysis. The administrator can restart it, so you have nothing to do.",
      };
    case "ANALYSIS_COMPLETED":
      return { tone: "info", text: "The analysis is complete. The administrator is reviewing it before deciding." };
    case "NEEDS_REVISION":
      return complete
        ? { tone: "warning", text: "The administrator asked for corrections (see the comments below). Replace the documents concerned, then submit your request again." }
        : { tone: "warning", text: `The administrator asked for corrections (see the comments below). Missing: ${missingNames()}.` };
    case "CERTIFIED":
      return { tone: "success", text: "Approved: your factory is certified for this standard." };
    case "CONDITIONALLY_CERTIFIED":
      return { tone: "warning", text: "Certified with conditions: see the conditions in the administrator decision below." };
    case "REJECTED":
      return { tone: "danger", text: "Your request was rejected. You can create a new request for this standard." };
    case "CANCELLED":
      return { tone: "muted", text: "You cancelled this request. It stays in your history, and you can create a new one at any time." };
    case "WITHDRAWN":
      return { tone: "muted", text: "You withdrew this request. You can create a new one at any time." };
    default:
      return { tone: "neutral", text: "" };
  }
}

/** Short text for step 4 of the bar: which agent is running, from the last progress. */
function analysisDetail() {
  if (!latestProgress) return "";
  const statusByCode = Object.fromEntries(
    latestProgress.agents.map((agent) => [agent.agent_code, agent.status]),
  );
  const completed = AGENT_STEPS.filter((step) => statusByCode[step.code] === "COMPLETED").length;
  const running = AGENT_STEPS.find((step) => statusByCode[step.code] === "PROCESSING");
  return running
    ? `${running.label} (${completed + 1} of ${AGENT_STEPS.length})`
    : `${completed} of ${AGENT_STEPS.length} agents done`;
}

function renderLifecycle() {
  const complete = missingDocuments().length === 0;
  document.getElementById("lifecycle").innerHTML =
    UI.lifecycleBar(UI.lifecycleSteps(application.status, complete, analysisDetail()));
}

function renderHeader() {
  const { standard, version_number: versionNumber } = application.standard_version;
  document.getElementById("request-title").textContent = `Request #${application.id}`;
  document.getElementById("request-subtitle").innerHTML =
    `${UI.escape(standard.name)}, version ${UI.escape(versionNumber)}
     · Created ${UI.formatDate(application.created_at)}
     · Submitted ${UI.submittedText(application.submitted_at)}`;
  document.getElementById("request-status").innerHTML =
    UI.badge(UI.APPLICATION_STATUS, application.status);

  renderLifecycle();

  const { tone, text } = statusMessage();
  document.getElementById("request-message").innerHTML = text
    ? `<div class="alert status-${tone} border-0" role="status">${UI.escape(text)}</div>`
    : "";

  renderActions();
}

/* ---------- Actions: Submit, Edit, Cancel, Withdraw ---------- */

// Texts of the confirmation dialog, per action.
const CONFIRMATIONS = {
  // A draft is not kept when cancelled: it is deleted (README 12, rule 1).
  cancelDraft: {
    title: "Cancel this draft?",
    text: "A draft is not kept: it will be deleted with its documents. This cannot be undone.",
    button: "Delete draft",
    askReason: false,
    run: () => API.deleteDraft(requestId),
    after: () => { window.location.href = "/factory/requests"; },
  },
  cancel: {
    title: "Cancel this request?",
    text: "The request will be closed with the status Cancelled, before any analysis. It stays in your history with the reason you give.",
    button: "Cancel request",
    askReason: true,
    run: (reason) => API.cancelApplication(requestId, reason),
    after: () => loadRequest(),
  },
  withdraw: {
    title: "Withdraw this request?",
    text: "The request will be closed and no decision will be taken. Its results stay in your history.",
    button: "Withdraw request",
    askReason: true,
    run: (reason) => API.withdrawApplication(requestId, reason),
    after: () => loadRequest(),
  },
};

// Actions refused with 409 because the administrator launched the analysis meanwhile.
const LOCKABLE_ACTIONS = ["cancelDraft", "cancel"];

const confirmModalElement = document.getElementById("confirm-modal");
const confirmModal = new bootstrap.Modal(confirmModalElement);
const confirmForm = document.getElementById("confirm-form");
const confirmButton = document.getElementById("confirm-button");
const confirmReason = document.getElementById("confirm-reason");
const confirmError = document.getElementById("confirm-error");
let pendingAction = null;

/** A note under the message: what the factory can still change, or why it cannot. */
function renderNote(allowed) {
  const note = document.getElementById("request-note");
  let icon = "";
  let text = "";
  if (allowed.edit && application.status === "PENDING") {
    icon = "bi-clock-history";
    text = "Until the administrator launches the analysis, you can still edit or cancel this request. Every change is kept in the request history.";
  } else if (application.has_analysis && !UI.CLOSED_STATUSES.includes(application.status)) {
    icon = "bi-lock";
    text = "The analysis has started, so this request can no longer be edited or cancelled.";
  }
  note.innerHTML = text
    ? `<p class="request-note mb-0"><i class="bi ${icon}" aria-hidden="true"></i><span>${UI.escape(text)}</span></p>`
    : "";
}

function renderActions() {
  const allowed = UI.allowedActions(application.status, application.has_analysis);
  const complete = missingDocuments().length === 0;
  const main = [];
  const secondary = [];

  if (allowed.submit) {
    const label = application.status === "NEEDS_REVISION" ? "Submit again" : "Submit request";
    main.push(`
      <button class="btn btn-primary" type="button" data-action="submit" ${complete ? "" : "disabled"}
              ${complete ? "" : 'aria-describedby="submit-hint"'}>
        <i class="bi bi-send me-1" aria-hidden="true"></i>${label}
      </button>`);
  }
  if (allowed.edit) {
    main.push(`
      <a class="btn btn-outline-primary" href="/factory/requests/${requestId}/edit">
        <i class="bi bi-pencil me-1" aria-hidden="true"></i>Edit request
      </a>`);
  }
  if (allowed.cancel) {
    const action = allowed.cancelDeletes ? "cancelDraft" : "cancel";
    secondary.push(`
      <button class="btn btn-outline-danger" type="button" data-action="${action}">
        <i class="bi bi-x-circle me-1" aria-hidden="true"></i>${allowed.cancelDeletes ? "Cancel draft" : "Cancel request"}
      </button>`);
  }
  if (allowed.withdraw) {
    secondary.push(`
      <button class="btn btn-outline-danger" type="button" data-action="withdraw">
        <i class="bi bi-box-arrow-left me-1" aria-hidden="true"></i>Withdraw request
      </button>`);
  }

  const hint = allowed.submit && !complete
    ? '<div class="small text-secondary w-100" id="submit-hint">Add every required document to submit.</div>'
    : "";
  // Destructive actions sit apart, on the right on wide screens.
  const spacer = main.length && secondary.length ? '<span class="actions-spacer"></span>' : "";
  requestActions.innerHTML = main.join("") + spacer + secondary.join("") + hint;
  requestActions.hidden = main.length + secondary.length === 0;

  renderNote(allowed);
}

/** After a 409 on edit or cancel: say why, and show the request as it is now. */
async function showLocked() {
  await loadRequest();
  UI.showAlert(UI.LOCKED_MESSAGE, "warning");
}

async function submitRequest(button) {
  UI.setBusy(button, true);
  try {
    await API.submitApplication(requestId);
    await loadRequest();
    UI.showAlert("Your request has been submitted. It is now waiting for validation.", "success");
  } catch (error) {
    UI.showAlert(error.message);
    UI.setBusy(button, false);
  }
}

function openConfirmation(action) {
  pendingAction = action;
  const confirmation = CONFIRMATIONS[action];
  document.getElementById("confirm-title").textContent = confirmation.title;
  document.getElementById("confirm-text").textContent = confirmation.text;
  document.getElementById("confirm-reason-group").hidden = !confirmation.askReason;
  confirmButton.textContent = confirmation.button;
  confirmReason.value = "";
  confirmError.textContent = "";
  confirmModal.show();
}

requestActions.addEventListener("click", (event) => {
  const button = event.target.closest("button[data-action]");
  if (!button) return;
  if (button.dataset.action === "submit") {
    submitRequest(button);
  } else {
    openConfirmation(button.dataset.action);
  }
});

confirmForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const action = pendingAction;
  const confirmation = CONFIRMATIONS[action];
  confirmError.textContent = "";
  UI.setBusy(confirmButton, true);
  try {
    await confirmation.run(confirmReason.value.trim() || null);
    confirmModal.hide();
    confirmation.after();
  } catch (error) {
    if (error.status === 409 && LOCKABLE_ACTIONS.includes(action)) {
      confirmModal.hide();
      showLocked();
    } else {
      confirmError.textContent = error.message;
    }
  } finally {
    UI.setBusy(confirmButton, false);
  }
});

/* ---------- Documents ---------- */

function documentRow(required) {
  const type = required.document_type;
  const uploaded = application.documents.find((row) => row.document_type === type);
  // Uploads are allowed in DRAFT, PENDING and NEEDS_REVISION (README 12, rule 2).
  const canUpload = UI.allowedActions(application.status, application.has_analysis).upload;

  const fileInfo = uploaded
    ? `<div>${UI.escape(uploaded.original_filename)}</div>
       <div class="small text-secondary">
         ${UI.formatFileSize(uploaded.size_bytes)} · ${UI.formatDate(uploaded.uploaded_at)}
       </div>`
    : '<span class="text-secondary">Not uploaded</span>';

  const uploadControl = canUpload
    ? `<label class="btn btn-outline-primary btn-sm mb-0 upload-button">
         <span>${uploaded ? "Replace" : "Upload"}</span>
         <!-- <input class="visually-hidden" type="file" accept=".pdf,.csv" data-document-type="${type}"> -->
         <input class="visually-hidden" type="file" accept="${type === "SENSORS" ? ".csv" : ".pdf,.csv"}" data-document-type="${type}">
       </label>`
    : "";

  return `
    <tr>
      <td>
        ${UI.escape(UI.DOCUMENT_TYPES[type] ?? type)}
        <div class="small text-secondary">${required.is_required ? "Required" : "Optional"}</div>
      </td>
      <td class="text-break">
        ${fileInfo}
        <div class="small text-danger" id="error-${type}" role="alert"></div>
        <div class="mt-1">${uploadControl}</div>
      </td>
    </tr>`;
}

function renderDocuments() {
  const rows = application.standard_version.required_documents.map(documentRow).join("");
  documentsList.innerHTML = `
    <table class="table align-middle">
      <thead><tr><th>Document</th><th>File</th></tr></thead>
      <tbody>${rows}</tbody>
    </table>`;
}

async function handleFileChosen(input) {
  const type = input.dataset.documentType;
  const file = input.files[0];
  const errorArea = document.getElementById(`error-${type}`);
  errorArea.textContent = "";
  if (!file) return;

  // const validationError = UI.validateFile(file);
  // Sensor logs are read as a table by Agent 3: only a CSV makes sense there.
  const validationError = UI.validateFile(file)
    ?? (type === "SENSORS" && !file.name.toLowerCase().endsWith(".csv")
      ? "Sensor logs must be a CSV file (one row per day: date, NOx, SO2, PM...)." : null);
  if (validationError) {
    errorArea.textContent = validationError;
    input.value = "";
    return;
  }

  const label = input.closest("label");
  label.classList.add("disabled");
  label.querySelector("span").textContent = "Uploading...";
  try {
    await API.uploadDocument(requestId, type, file);
    const hasAnalysis = application.has_analysis;
    application = await API.getApplication(requestId);
    application.status = UI.normalizeStatus(application.status);
    application.has_analysis ??= hasAnalysis;
    renderHeader();
    renderDocuments();
  } catch (error) {
    errorArea.textContent = error.message;
    label.classList.remove("disabled");
    label.querySelector("span").textContent = "Try again";
    input.value = "";
  }
}

documentsList.addEventListener("change", (event) => {
  if (event.target.matches("input[type=file]")) handleFileChosen(event.target);
});

/* ---------- Progress ---------- */

function stepHtml(number, label, status) {
  const css = { PROCESSING: "is-processing", COMPLETED: "is-completed", ERROR: "is-error" }[status] ?? "";
  return `
    <li class="agent-step ${css}">
      <span class="agent-step-number" aria-hidden="true">${number}</span>
      <span class="agent-step-name">${UI.escape(label)}</span>
      ${UI.badge(UI.AGENT_STATUS, status)}
    </li>`;
}

function renderProgress(progress) {
  const statusByCode = Object.fromEntries(
    progress.agents.map((agent) => [agent.agent_code, agent.status]),
  );
  const steps = AGENT_STEPS.map(
    (step, index) => stepHtml(index + 2, step.label, statusByCode[step.code] ?? "PENDING"),
  );
  // Before the first analysis, say when the agents will start.
  const waiting = ["DRAFT", "PENDING"].includes(application.status) && !application.has_analysis
    ? '<p class="small text-secondary">The agents start when the administrator launches the analysis.</p>'
    : "";
  progressSteps.innerHTML = `
    ${waiting}
    <ol class="agent-steps">
      ${stepHtml(1, STANDARD_STEP_LABEL, "COMPLETED")}
      ${steps.join("")}
    </ol>`;
}

function stopPolling() {
  clearTimeout(pollTimer);
  pollTimer = null;
}

/** The next poll is only scheduled once the previous one has finished. */
function scheduleNextPoll() {
  pollTimer = setTimeout(pollProgress, POLL_INTERVAL_MS);
}

async function pollProgress() {
  try {
    const progress = await API.getProgress(requestId);
    progressWarning.innerHTML = "";
    latestProgress = progress;
    renderProgress(progress);
    renderLifecycle();
    if (progress.application_status === "PROCESSING") {
      scheduleNextPoll();
    } else {
      loadRequest();
    }
  } catch (error) {
    // A failed poll is not final: keep the last steps on screen and try again.
    progressWarning.innerHTML =
      `<div class="small text-danger mb-2" role="alert">${UI.escape(error.message)}</div>`;
    scheduleNextPoll();
  }
}

/* ---------- Results ---------- */

function limitText(criterion) {
  const symbol = OPERATOR_SYMBOLS[criterion.operator] ?? criterion.operator;
  return `${symbol} ${criterion.threshold_value} ${criterion.unit}`;
}

function criterionRow(criterion) {
  const value = criterion.retained_value != null
    ? `${criterion.retained_value} ${criterion.unit}`
    : "-";
  // On phones, value and limit move under the name so the result stays visible.
  return `
    <tr class="result-row tone-${RESULT_TONES[criterion.compliance_status] ?? "warning"} ${criterion.is_blocking ? "criterion-blocking" : ""}">
      <td>
        ${UI.escape(criterion.label)}
        ${criterion.is_blocking ? '<div class="blocking-tag">Blocking criterion</div>' : ""}
        <div class="small text-secondary d-sm-none">
          ${UI.escape(value)} (limit ${UI.escape(limitText(criterion))})
        </div>
      </td>
      <td class="d-none d-sm-table-cell">${UI.escape(value)}</td>
      <td class="d-none d-sm-table-cell">${UI.escape(limitText(criterion))}</td>
      <td>${UI.badge(UI.COMPLIANCE_STATUS, criterion.compliance_status)}</td>
    </tr>`;
}

function decisionHtml(decision) {
  if (!decision) {
    return '<p class="text-secondary mb-0">The administrator has not taken a decision yet.</p>';
  }
  const validity = decision.valid_until
    ? `<p class="small text-secondary mb-0">Valid until ${UI.formatDate(decision.valid_until)}</p>`
    : "";
  return `
    <div class="mb-2">${UI.badge(UI.DECISION, decision.decision)}</div>
    <p class="mb-1">${UI.escape(decision.justification)}</p>
    <p class="small text-secondary mb-0">Decided on ${UI.formatDate(decision.decided_at)}</p>
    ${validity}`;
}

function renderResults(result) {
  const compliant = result.criteria.filter((row) => row.compliance_status === "COMPLIANT").length;
  const nonCompliant = result.criteria.filter((row) => row.compliance_status === "NON_COMPLIANT").length;
  const hasMeasured = result.criteria.some(
    (row) => row.retained_value != null && Number(row.threshold_value) !== 0,
  );

  const undetermined = result.criteria.length - compliant - nonCompliant;
  const tone = UI.scoreTone(result.global_score);

  // The score was a plain number: it is now a ring colored by its range (green / orange / red).
  resultsSection.innerHTML = `
    <div class="row g-3 mb-3">
      <div class="col-md-4">
        <div class="card h-100 result-score-card tone-${tone}"><div class="card-body text-center">
          <h3 class="card-title">Global score</h3>
          <div class="d-flex justify-content-center my-2">${UI.scoreRing(result.global_score)}</div>
          <p class="small mb-0 result-score-text">${SCORE_MESSAGES[tone]}</p>
        </div></div>
      </div>
      <div class="col-md-4">
        <div class="card h-100"><div class="card-body">
          <h3 class="card-title">AI recommendation</h3>
          <div class="mb-2">${UI.badge(UI.RECOMMENDATION, result.recommendation)}</div>
          <div class="result-counts mb-2">
            <span class="gap-chip tone-success">${compliant} compliant</span>
            <span class="gap-chip tone-danger">${nonCompliant} non-compliant</span>
            ${undetermined > 0 ? `<span class="gap-chip tone-warning">${undetermined} to review</span>` : ""}
          </div>
          <p class="small text-secondary mb-0">The final decision belongs to the administrator.</p>
        </div></div>
      </div>
      <div class="col-md-4">
        <div class="card h-100"><div class="card-body">
          <h3 class="card-title">Administrator decision</h3>
          ${decisionHtml(result.decision)}
        </div></div>
      </div>
    </div>

    ${Object.keys(result.score_breakdown ?? {}).length ? `
    <div class="card mb-3"><div class="card-body">
      <h3 class="card-title">How your score is made</h3>
      <p class="small text-secondary">Points won in each part of the evaluation, out of its weight.</p>
      ${UI.scoreBreakdown(result.score_breakdown)}
    </div></div>` : ""}

    ${hasMeasured ? `
    <div class="card mb-3"><div class="card-body">
      <h3 class="card-title">Values compared to thresholds</h3>
      <p class="small text-secondary">
        Each bar is the value as a percentage of its threshold. The dashed line marks the threshold.
      </p>
      <div class="result-legend mb-2" aria-hidden="true">
        <span><i style="background:${CHART_COLORS.COMPLIANT}"></i> Compliant</span>
        <span><i style="background:${CHART_COLORS.UNDETERMINED}"></i> To review</span>
        <span><i style="background:${CHART_COLORS.NON_COMPLIANT}"></i> Non-compliant</span>
      </div>
      <div class="chart-box"><canvas id="criteria-chart" role="img"
        aria-label="Chart of each criterion value as a percentage of its threshold. The table below gives the same data."></canvas></div>
    </div></div>` : ""}

    <div class="card"><div class="card-body">
      <h3 class="card-title">Criteria</h3>
      <table class="table align-middle">
        <thead>
          <tr>
            <th>Criterion</th>
            <th class="d-none d-sm-table-cell">Value</th>
            <th class="d-none d-sm-table-cell">Limit</th>
            <th>Result</th>
          </tr>
        </thead>
        <tbody>${result.criteria.map(criterionRow).join("")}</tbody>
      </table>
    </div></div>`;

  if (hasMeasured) {
    renderChart(result.criteria);
  }
}

/**
 * Criteria use different units, so each value is shown as a percentage of its
 * threshold. That puts them on one scale, with the threshold always at 100%.
 */
function renderChart(criteria) {
  const measured = criteria.filter(
    (row) => row.retained_value != null && Number(row.threshold_value) !== 0,
  );
  if (!measured.length) return;
  const ratio = (row) => Math.round((Number(row.retained_value) / Number(row.threshold_value)) * 100);

  Chart.defaults.font.family = '"Poppins", system-ui, sans-serif';
  Chart.defaults.color = "#5e4330";

  if (criteriaChart) criteriaChart.destroy();
  criteriaChart = new Chart(document.getElementById("criteria-chart"), {
    data: {
      labels: measured.map((row) => row.code),
      datasets: [
        {
          type: "bar",
          data: measured.map(ratio),
          backgroundColor: measured.map((row) => CHART_COLORS[row.compliance_status]),
          borderRadius: 6,
          maxBarThickness: 56,
        },
        {
          type: "line",
          data: measured.map(() => 100),
          borderColor: CHART_COLORS.threshold,
          borderDash: [6, 4],
          borderWidth: 2,
          pointRadius: 0,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      scales: {
        y: { beginAtZero: true, ticks: { callback: (value) => `${value}%` } },
      },
      plugins: {
        legend: { display: false },
        tooltip: {
          filter: (item) => item.datasetIndex === 0,
          callbacks: {
            label: (item) => {
              const row = measured[item.dataIndex];
              return `${row.retained_value} ${row.unit} (limit ${limitText(row)})`;
            },
          },
        },
      },
    },
  });
}

async function loadResults() {
  resultsSection.hidden = false;
  UI.showLoading(resultsSection, "Loading results...");
  try {
    renderResults(await API.getResult(requestId));
  } catch (error) {
    // 404: no report exists (for example, withdrawn after a failed analysis). Nothing to show.
    if (error.status === 404) {
      resultsSection.hidden = true;
      return;
    }
    UI.showError(resultsSection, error.message, loadResults);
  }
}

/* ---------- Page start ---------- */

async function loadRequest() {
  stopPolling();
  requestContent.hidden = true;
  UI.showLoading(requestState);
  try {
    application = await API.getApplication(requestId);
    const progress = await API.getProgress(requestId);

    // The analysis may have finished between the two calls.
    application.status = UI.normalizeStatus(progress.application_status);
    // has_analysis decides Cancel versus Withdraw. The progress tells it too, if the API omits it.
    application.has_analysis ??= progress.attempt_number != null;
    latestProgress = progress;

    requestState.innerHTML = "";
    requestContent.hidden = false;
    renderHeader();
    renderDocuments();
    renderProgress(progress);

    if (application.status === "PROCESSING") scheduleNextPoll();
    if (application.has_analysis && STATUSES_WITH_RESULTS.includes(application.status)) {
      loadResults();
    } else {
      resultsSection.hidden = true;
    }
  } catch (error) {
    UI.showError(requestState, error.message, loadRequest);
  }
}

window.addEventListener("pagehide", stopPolling);

Auth.protectPage(loadRequest);
