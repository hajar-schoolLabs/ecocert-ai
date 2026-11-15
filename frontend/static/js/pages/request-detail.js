/*
 * Request details: documents, analysis progress and results.
 * The factory never starts an analysis: the administrator does. This page shows
 * the file status, polls the progress while it runs, then shows the results.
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

const CHART_COLORS = {
  COMPLIANT: "#3c6751",
  NON_COMPLIANT: "#9b3d2a",
  UNDETERMINED: "#bba284",
  threshold: "#4a3121",
};

const OPERATOR_SYMBOLS = { "<": "<", "<=": "≤", ">": ">", ">=": "≥", "=": "=" };

const requestId = Number(document.getElementById("request-page").dataset.requestId);
const requestState = document.getElementById("request-state");
const requestContent = document.getElementById("request-content");
const documentsList = document.getElementById("documents-list");
const progressSteps = document.getElementById("progress-steps");
const progressWarning = document.getElementById("progress-warning");
const resultsSection = document.getElementById("results-section");

let application = null;
let pollTimer = null;
let criteriaChart = null;

/* ---------- Header and status message ---------- */

function missingDocuments() {
  const uploadedTypes = application.documents.map((row) => row.document_type);
  return application.standard_version.required_documents
    .filter((row) => row.is_required && !uploadedTypes.includes(row.document_type));
}

function statusMessage() {
  const missing = missingDocuments();
  switch (application.status) {
    case "PENDING":
      if (missing.length > 0) {
        const names = missing.map((row) => UI.DOCUMENT_TYPES[row.document_type]).join(", ");
        return { tone: "warning", text: `Your file is incomplete. Missing documents: ${names}.` };
      }
      return {
        tone: "success",
        text: "Your file is complete. It is waiting for the administrator to launch the analysis.",
      };
    case "PROCESSING":
      return { tone: "warning", text: "The analysis is in progress. This page updates automatically." };
    case "ERROR":
      return {
        tone: "danger",
        text: "A problem occurred during the analysis. The administrator can restart it, so you have nothing to do.",
      };
    default:
      return { tone: "success", text: "The analysis is complete. Your results are below." };
  }
}

function renderHeader() {
  const { standard, version_number: versionNumber } = application.standard_version;
  document.getElementById("request-title").textContent = `Request #${application.id}`;
  document.getElementById("request-subtitle").textContent =
    `${standard.name}, version ${versionNumber} · Submitted ${UI.formatDate(application.submitted_at)}`;
  document.getElementById("request-status").innerHTML =
    UI.badge(UI.APPLICATION_STATUS, application.status);

  const { tone, text } = statusMessage();
  document.getElementById("request-message").innerHTML =
    `<div class="alert status-${tone} border-0" role="status">${UI.escape(text)}</div>`;
}

/* ---------- Documents ---------- */

function documentRow(required) {
  const type = required.document_type;
  const uploaded = application.documents.find((row) => row.document_type === type);
  const canUpload = application.status === "PENDING";

  const fileInfo = uploaded
    ? `<div>${UI.escape(uploaded.original_filename)}</div>
       <div class="small text-secondary">
         ${UI.formatFileSize(uploaded.size_bytes)} · ${UI.formatDate(uploaded.uploaded_at)}
       </div>`
    : '<span class="text-secondary">Not uploaded</span>';

  const uploadControl = canUpload
    ? `<label class="btn btn-outline-primary btn-sm mb-0 upload-button">
         <span>${uploaded ? "Replace" : "Upload"}</span>
         <input class="visually-hidden" type="file" accept=".pdf,.csv" data-document-type="${type}">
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

  const validationError = UI.validateFile(file);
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
    application = await API.getApplication(requestId);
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
  progressSteps.innerHTML = `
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
    renderProgress(progress);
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
  const value = criterion.retained_value === null
    ? "-"
    : `${criterion.retained_value} ${criterion.unit}`;
  // On phones, value and limit move under the name so the result stays visible.
  return `
    <tr class="${criterion.is_blocking ? "criterion-blocking" : ""}">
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

  resultsSection.innerHTML = `
    <div class="row g-3 mb-3">
      <div class="col-md-4">
        <div class="card h-100"><div class="card-body text-center">
          <h3 class="card-title">Global score</h3>
          <div class="score-value">${Number(result.global_score)}</div>
          <div class="text-secondary small">out of 100</div>
        </div></div>
      </div>
      <div class="col-md-4">
        <div class="card h-100"><div class="card-body">
          <h3 class="card-title">AI recommendation</h3>
          <div class="mb-2">${UI.badge(UI.RECOMMENDATION, result.recommendation)}</div>
          <p class="small text-secondary mb-0">
            ${compliant} compliant, ${nonCompliant} non-compliant.
            The final decision belongs to the administrator.
          </p>
        </div></div>
      </div>
      <div class="col-md-4">
        <div class="card h-100"><div class="card-body">
          <h3 class="card-title">Administrator decision</h3>
          ${decisionHtml(result.decision)}
        </div></div>
      </div>
    </div>

    <div class="card mb-3"><div class="card-body">
      <h3 class="card-title">Values compared to thresholds</h3>
      <p class="small text-secondary">
        Each bar is the value as a percentage of its threshold. The dashed line marks the threshold.
      </p>
      <div class="chart-box"><canvas id="criteria-chart" role="img"
        aria-label="Chart of each criterion value as a percentage of its threshold. The table below gives the same data."></canvas></div>
    </div></div>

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

  renderChart(result.criteria);
}

/**
 * Criteria use different units, so each value is shown as a percentage of its
 * threshold. That puts them on one scale, with the threshold always at 100%.
 */
function renderChart(criteria) {
  const measured = criteria.filter(
    (row) => row.retained_value !== null && Number(row.threshold_value) !== 0,
  );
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
    application.status = progress.application_status;

    requestState.innerHTML = "";
    requestContent.hidden = false;
    renderHeader();
    renderDocuments();
    renderProgress(progress);

    if (application.status === "PROCESSING") scheduleNextPoll();
    if (application.status === "ANALYSIS_COMPLETED") {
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
