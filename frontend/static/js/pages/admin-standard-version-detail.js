const versionDetail = document.getElementById("standard-version-detail");
let currentPdfUrl = null;
let nextCriterionIndex = 0;
let latestVersionLoad = 0;

// shared defaults applied to any new criterion card (extracted or manually added).
const CRITERION_DEFAULTS = {
  code: "",
  label: "",
  operator: "<=",
  threshold_value: "",
  unit: "mg/Nm³",
  // "Daily average" matches the most common comparison basis used in emission standards.
  comparison_basis: "Daily average",
  weight: null,
  is_blocking: null,
};

function extractedCriterionDrafts(extracted) {
  if (!extracted || typeof extracted !== "object") return [];

  const drafts = [];
  for (const group of ["pollutants", "additional_pollutants"]) {
    const values = extracted[group];
    if (!values || typeof values !== "object" || Array.isArray(values)) continue;
    for (const [name, threshold] of Object.entries(values)) {
      if (threshold === null) continue;
      drafts.push({
        ...CRITERION_DEFAULTS,
        code: name,
        label: name,
        threshold_value: threshold,
      });
    }
  }
  return drafts;
}

function renderCriterionEditor(criterion) {
  const index = nextCriterionIndex++;
  const id = (field) => `criterion-${index}-${field}`;
  const value = (field) => UI.escape(criterion[field] ?? "");
  const operators = ["<", "<=", ">", ">=", "="];

  return `
    <div class="card mb-3 criterion-edit-card">
      <div class="card-body">
        <div class="d-flex align-items-center justify-content-between mb-3">
          <h4 class="h6 mb-0">Criterion ${index + 1}</h4>
          <button class="btn btn-outline-danger btn-sm" type="button" data-remove-criterion>
            Remove
          </button>
        </div>
        <div class="row g-3">
          <div class="col-md-4">
            <label class="form-label" for="${id("code")}">Code</label>
            <input class="form-control" id="${id("code")}" name="code" maxlength="100"
                   value="${value("code")}" required>
            <div class="invalid-feedback">Enter the criterion code.</div>
          </div>
          <div class="col-md-8">
            <label class="form-label" for="${id("label")}">Label</label>
            <input class="form-control" id="${id("label")}" name="label" maxlength="200"
                   value="${value("label")}" required>
            <div class="invalid-feedback">Enter the criterion label.</div>
          </div>
          <div class="col-md-3">
            <label class="form-label" for="${id("operator")}">Operator</label>
            <select class="form-select" id="${id("operator")}" name="operator" required>
              <option value="" disabled ${criterion.operator ? "" : "selected"}>Select…</option>
              ${operators.map((operator) => `
                <option value="${operator}" ${criterion.operator === operator ? "selected" : ""}>
                  ${operator}
                </option>`).join("")}
            </select>
            <div class="invalid-feedback">Select the operator given by the standard.</div>
          </div>
          <div class="col-md-3">
            <label class="form-label" for="${id("threshold_value")}">Threshold</label>
            <input class="form-control" type="number" step="any"
                   id="${id("threshold_value")}" name="threshold_value"
                   value="${value("threshold_value")}" required>
            <div class="invalid-feedback">Enter a threshold checked against the standard.</div>
          </div>
          <div class="col-md-3">
            <label class="form-label" for="${id("unit")}">Unit</label>
            <input class="form-control" id="${id("unit")}" name="unit" maxlength="50"
                   value="${value("unit")}" required>
            <div class="invalid-feedback">Enter the unit given by the standard.</div>
          </div>
          <div class="col-md-3">
            <label class="form-label" for="${id("weight")}">Weight</label>
            <input class="form-control" type="number" min="0" max="100" step="0.01"
                   id="${id("weight")}" name="weight" value="${value("weight")}">
            <div class="invalid-feedback">Enter a value from 0 to 100, or leave empty if not defined.</div>
          </div>
          <div class="col-md-8">
            <label class="form-label" for="${id("comparison_basis")}">Comparison basis</label>
            <input class="form-control" id="${id("comparison_basis")}" name="comparison_basis"
                   maxlength="150" value="${value("comparison_basis")}"
                   required>
            <div class="invalid-feedback">Enter the verified comparison basis.</div>
          </div>
          <div class="col-md-4">
            <label class="form-label" for="${id("is_blocking")}">Blocking criterion</label>
            <select class="form-select" id="${id("is_blocking")}" name="is_blocking">
              <option value="" disabled ${criterion.is_blocking === null || criterion.is_blocking === undefined || criterion.is_blocking === "" ? "selected" : ""}>Select…</option>
              <option value="false" ${criterion.is_blocking === false || criterion.is_blocking === "false" ? "selected" : ""}>No</option>
              <option value="true" ${criterion.is_blocking === true || criterion.is_blocking === "true" ? "selected" : ""}>Yes</option>
            </select>
            <div class="invalid-feedback">Choose Yes or No, or leave empty if not defined.</div>
          </div>
        </div>
      </div>
    </div>`;
}

function renderSavedCriteria(criteria) {
  if (!criteria.length) {
    return '<p class="text-secondary mb-0">No validated criterion is registered.</p>';
  }

  const rows = criteria.map((criterion) => {
    const threshold = [
      criterion.operator,
      criterion.threshold_value,
      criterion.unit,
    ].map(UI.escape).join(" ");
    return `
    <tr>
      <td>${UI.escape(criterion.code)}</td>
      <td>${UI.escape(criterion.label)}</td>
      <td>${threshold}</td>
      <td>${UI.escape(criterion.comparison_basis)}</td>
      <td>${criterion.weight === null || criterion.weight === undefined
        ? "Not defined"
        : UI.escape(criterion.weight)}</td>
      <td>${criterion.is_blocking === null || criterion.is_blocking === undefined
        ? "Not defined"
        : criterion.is_blocking ? "Yes" : "No"}</td>
    </tr>`;
  }).join("");
  return `
    <div class="table-responsive">
      <table class="table align-middle">
        <thead>
          <tr>
            <th>Code</th><th>Label</th><th>Threshold</th>
            <th>Comparison basis</th><th>Weight</th><th>Blocking</th>
          </tr>
        </thead>
        <tbody>${rows}</tbody>
      </table>
    </div>`;
}

function renderVersion(standard, version) {
  const isDraft = version.status === "DRAFT";
  const rawCriteria = version.extracted_criteria;
  const hasExtraction = rawCriteria && typeof rawCriteria === "object";
  const criteria = Array.isArray(version.criteria) ? version.criteria : [];

  // There was no way to publish from the admin pages (only through the API docs).
  // A draft can be published once Agent 1 has extracted its criteria (the API checks it too).
  const publishBlock = isDraft ? `
      <div class="ms-auto text-end">
        <button class="btn btn-success" type="button" data-publish-version
                ${hasExtraction ? "" : "disabled"}>
          <i class="bi bi-check2-circle" aria-hidden="true"></i> Publish this version
        </button>
        ${hasExtraction ? "" : `
        <p class="small text-secondary mb-0 mt-1">Run the Agent 1 extraction before publishing.</p>`}
      </div>` : "";
  // A published version could not be closed from the admin pages either.
  const closeBlock = version.status === "PUBLISHED" ? `
      <div class="ms-auto text-end">
        <button class="btn btn-outline-danger" type="button" data-close-version>
          <i class="bi bi-lock" aria-hidden="true"></i> Close this version
        </button>
        <p class="small text-secondary mb-0 mt-1">New requests stop; current requests keep it.</p>
      </div>` : "";

  versionDetail.innerHTML = `
    <div class="d-flex flex-wrap align-items-center gap-2 mb-4">
      <h2 class="h4 mb-0">${UI.escape(standard.name)} — Version ${UI.escape(version.version_number)}</h2>
      ${UI.badge(UI.STANDARD_STATUS, version.status)}
      ${publishBlock}
      ${closeBlock}
    </div>
    <div class="row g-4">
      <div class="col-xl-5">
        <section class="card h-100">
          <div class="card-body">
            <h3 class="h5 card-title">Original PDF</h3>
            <p class="text-secondary">Source document attached to this version.</p>
            <div id="standard-version-pdf" aria-live="polite"></div>
          </div>
        </section>
      </div>
      <div class="col-xl-7">
        <section class="card mb-4">
          <div class="card-body">
            <div class="d-flex flex-wrap align-items-center justify-content-between gap-2">
              <h3 class="h5 card-title mb-0">Agent 1 extraction</h3>
              <button class="btn btn-outline-primary" type="button" data-extract-criteria
                      ${isDraft ? "" : "disabled"}>
                Run the extraction
              </button>
            </div>
            <p class="text-secondary mt-2 mb-0">
              The raw output is kept separate from the validated criteria.
            </p>
            <div class="extraction-progress mt-3" id="extraction-progress" hidden aria-live="polite"></div>
            <details class="mt-3">
              <summary>View the raw output</summary>
              <pre class="bg-body-tertiary p-3 mt-2 rounded text-wrap" id="raw-extracted-criteria"></pre>
            </details>
          </div>
        </section>
        <section class="card">
          <div class="card-body">
            <h3 class="h5 card-title">Validated criteria</h3>
            ${isDraft && hasExtraction ? `
              <p class="text-secondary">
                Check the data against the source. If the business rule defines them, fill in
                the weight and the blocking flag; otherwise leave these fields empty.
                Do not infer them from the PDF.
              </p>
              <form id="criteria-form" novalidate>
                <div id="criterion-editors"></div>
                <div class="d-flex flex-wrap gap-2">
                  <button class="btn btn-outline-primary" type="button" data-add-criterion>
                    Add a criterion
                  </button>
                  <button class="btn btn-primary" type="submit" data-save-criteria>
                    Save the validated criteria
                  </button>
                </div>
              </form>` : `
              ${!isDraft
                ? '<p class="alert alert-info">This version is not a draft. Its criteria are read-only.</p>'
                : '<p class="alert alert-info">No extraction output is available. The criteria cannot be validated yet.</p>'}
              <div id="saved-criteria"></div>`}
          </div>
        </section>
      </div>
    </div>`;

  document.getElementById("raw-extracted-criteria").textContent = hasExtraction
    ? JSON.stringify(rawCriteria, null, 2)
    : "No extraction registered.";

  if (isDraft && hasExtraction) {
    const editors = document.getElementById("criterion-editors");
    const initialCriteria = criteria.length ? criteria : extractedCriterionDrafts(rawCriteria);
    nextCriterionIndex = 0;
    editors.innerHTML = initialCriteria.map(renderCriterionEditor).join("");
  } else {
    document.getElementById("saved-criteria").innerHTML = renderSavedCriteria(criteria);
  }
}

async function loadOriginalPdf(loadId) {
  const pdfContainer = document.getElementById("standard-version-pdf");
  UI.showLoading(pdfContainer, "Loading the PDF…");
  try {
    const pdf = await API.getStandardVersionPdf(window.standardId, window.versionNumber);
    if (loadId !== latestVersionLoad) return;
    if (currentPdfUrl) URL.revokeObjectURL(currentPdfUrl);
    currentPdfUrl = URL.createObjectURL(pdf);
    const safeUrl = UI.escape(currentPdfUrl);
    pdfContainer.innerHTML = `
      <p><a href="${safeUrl}" target="_blank" rel="noopener">Open the PDF in a new tab</a></p>
      <div class="ratio ratio-4x3">
        <iframe src="${safeUrl}" title="Original PDF of the version"></iframe>
      </div>`;
  } catch (error) {
    if (loadId === latestVersionLoad) {
      UI.showError(pdfContainer, error.message, () => loadOriginalPdf(loadId));
    }
  }
}

async function loadVersion() {
  const loadId = ++latestVersionLoad;
  UI.showLoading(versionDetail, "Loading the version…");
  try {
    const [standard, version] = await Promise.all([
      API.getStandard(window.standardId),
      API.getStandardVersion(window.standardId, window.versionNumber),
    ]);
    if (loadId !== latestVersionLoad) return;
    renderVersion(standard, version);
    await loadOriginalPdf(loadId);
  } catch (error) {
    if (loadId === latestVersionLoad) {
      UI.showError(versionDetail, error.message, loadVersion);
    }
  }
}

versionDetail.addEventListener("click", async (event) => {
  const publishButton = event.target.closest("[data-publish-version]");
  if (publishButton) {
    const confirmed = window.confirm(
      "Publish this version? Factories will be able to apply to it, " +
      "and its criteria can no longer be changed.",
    );
    if (!confirmed) return;
    UI.setBusy(publishButton, true);
    try {
      await API.publishStandardVersion(window.standardId, window.versionNumber);
      UI.showAlert("The version is published. Factories can now apply to it.", "success");
      await loadVersion();
    } catch (error) {
      UI.showAlert(error.message);
      UI.setBusy(publishButton, false);
    }
    return;
  }

  const closeButton = event.target.closest("[data-close-version]");
  if (closeButton) {
    const confirmed = window.confirm(
      "Close this version? Factories will no longer be able to apply to it. " +
      "Requests already sent keep this version. This cannot be undone.",
    );
    if (!confirmed) return;
    UI.setBusy(closeButton, true);
    try {
      await API.closeStandardVersion(window.standardId, window.versionNumber);
      UI.showAlert("The version is closed. Factories can no longer apply to it.", "success");
      await loadVersion();
    } catch (error) {
      UI.showAlert(error.message);
      UI.setBusy(closeButton, false);
    }
    return;
  }

  const extractButton = event.target.closest("[data-extract-criteria]");
  if (extractButton) {
    UI.setBusy(extractButton, true);
    try {
      // await API.extractStandardCriteria(window.standardId, window.versionNumber);
      const answer = await API.extractStandardCriteria(window.standardId, window.versionNumber);
      // With the worker the API answers at once: follow the task until it ends.
      if (answer?.status === "queued") await waitForExtraction(answer.task_id);
      UI.showAlert("The extraction is complete. The raw output has been saved.", "success");
      await loadVersion();
    } catch (error) {
      UI.showAlert(error.message);
    } finally {
      if (extractButton.isConnected) UI.setBusy(extractButton, false);
    }
    return;
  }

  if (event.target.closest("[data-add-criterion]")) {
    document.getElementById("criterion-editors").insertAdjacentHTML(
      "beforeend",
      renderCriterionEditor({ ...CRITERION_DEFAULTS }),
    );
    return;
  }

  const removeButton = event.target.closest("[data-remove-criterion]");
  if (removeButton) removeButton.closest(".criterion-edit-card").remove();
});

const EXTRACTION_STEPS = {
  waiting: ["bi-hourglass-split", "Waiting in the queue", "The worker finishes the current task first (an analysis can take several minutes)."],
  running: ["bi-cpu", "Agent 1 is reading the standard", "Mistral on CPU takes about 8 minutes. You can leave this page: the result is saved."],
};

function renderExtractionProgress(state, startedAt) {
  const box = document.getElementById("extraction-progress");
  if (!box) return;
  const [icon, title, text] = EXTRACTION_STEPS[state] ?? EXTRACTION_STEPS.waiting;
  const seconds = Math.round((Date.now() - startedAt) / 1000);
  const elapsed = `${Math.floor(seconds / 60)} min ${String(seconds % 60).padStart(2, "0")} s`;
  box.hidden = false;
  box.innerHTML = `
    <div class="extraction-icon is-${state}"><i class="bi ${icon}" aria-hidden="true"></i></div>
    <div class="flex-grow-1">
      <div class="d-flex justify-content-between gap-2">
        <strong>${title}</strong><span class="text-secondary small">${elapsed}</span>
      </div>
      <p class="small text-secondary mb-2">${text}</p>
      <div class="progress extraction-bar"><div class="progress-bar progress-bar-striped progress-bar-animated"
        style="width: ${state === "running" ? Math.min(95, 10 + seconds / 6) : 6}%"></div></div>
    </div>`;
}

const EXTRACTION_POLL_MS = 5000;
const EXTRACTION_MAX_MS = 60 * 60 * 1000; // the worker stops a task after 1 hour

/** Reads the task state every 5 s until Agent 1 has finished. */
async function waitForExtraction(taskId) {
  const startedAt = Date.now();
  let state = "waiting";
  const timer = setInterval(() => renderExtractionProgress(state, startedAt), 1000);
  renderExtractionProgress(state, startedAt);
  try {
    while (Date.now() - startedAt < EXTRACTION_MAX_MS) {
      await new Promise((resolve) => setTimeout(resolve, EXTRACTION_POLL_MS));
      const answer = await API.getExtractionStatus(taskId);
      if (answer.status === "success") return;
      if (answer.status === "error") throw new Error(`Agent 1 failed: ${answer.detail ?? "unknown error"}`);
      state = answer.status;
    }
    throw new Error("The extraction is still running. Refresh the page later to see the result.");
  } finally {
    clearInterval(timer);
    const box = document.getElementById("extraction-progress");
    if (box) box.hidden = true;
  }
}

versionDetail.addEventListener("submit", async (event) => {
  if (event.target.id !== "criteria-form") return;
  event.preventDefault();
  const form = event.target;
  form.classList.add("was-validated");
  if (!form.checkValidity()) return;

  const cards = Array.from(form.querySelectorAll(".criterion-edit-card"));
  if (!cards.length) {
    UI.showAlert("Add at least one criterion before saving.");
    return;
  }

  const criteria = cards.map((card) => {
    const field = (name) => card.querySelector(`[name="${name}"]`).value.trim();
    const blockingValue = field("is_blocking");
    return {
      code: field("code"),
      label: field("label"),
      operator: field("operator"),
      threshold_value: field("threshold_value"),
      unit: field("unit"),
      comparison_basis: field("comparison_basis"),
      weight: field("weight") || null,
      is_blocking: blockingValue === "" ? null : blockingValue === "true",
    };
  });
  const saveButton = form.querySelector("[data-save-criteria]");
  UI.setBusy(saveButton, true);
  try {
    await API.replaceStandardVersionCriteria(
      window.standardId,
      window.versionNumber,
      criteria,
    );
    UI.showAlert(
      "The validated criteria are saved separately from the raw output.",
      "success",
    );
    await loadVersion();
  } catch (error) {
    UI.showAlert(error.message);
  } finally {
    UI.setBusy(saveButton, false);
  }
});

window.addEventListener("pagehide", () => {
  if (currentPdfUrl) URL.revokeObjectURL(currentPdfUrl);
});

window.AdminPage = { load: loadVersion };
