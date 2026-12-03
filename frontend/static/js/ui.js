/*
 * Display helpers shared by all pages: labels, badges, formats,
 * and the loading / empty / error states.
 */

const UI = (() => {
  /*
   * Final outcomes: the only mapping from database values to the labels the factory sees.
   * The enum values stay as the backend defines them (decision: GRANTED, CONDITIONAL,
   * REJECTED; request: CERTIFIED, CONDITIONALLY_CERTIFIED, REJECTED, CANCELLED).
   * Every page reads these labels through APPLICATION_STATUS and DECISION below.
   */
  const APPROVED = { label: "Approved", tone: "success" };
  const WITH_CONDITIONS = { label: "Certified with conditions", tone: "warning" };
  const REJECTED = { label: "Rejected", tone: "danger" };
  const CANCELLED = { label: "Cancelled", tone: "muted" };

  const OUTCOME_LABELS = {
    GRANTED: APPROVED,
    CERTIFIED: APPROVED,
    CONDITIONAL: WITH_CONDITIONS,
    CONDITIONALLY_CERTIFIED: WITH_CONDITIONS,
    REJECTED,
    CANCELLED,
  };

  // The 11 lifecycle statuses of a request (README 12, section 1.2), active ones first.
  const APPLICATION_STATUS = {
    DRAFT: { label: "Draft", tone: "neutral" },
    PENDING: { label: "Waiting for validation", tone: "neutral" },
    PROCESSING: { label: "Analysis in progress", tone: "info" },
    ANALYSIS_COMPLETED: { label: "Analysis completed", tone: "info" },
    ERROR: { label: "Analysis error", tone: "danger" },
    NEEDS_REVISION: { label: "Corrections requested", tone: "warning" },
    CERTIFIED: OUTCOME_LABELS.CERTIFIED,
    CONDITIONALLY_CERTIFIED: OUTCOME_LABELS.CONDITIONALLY_CERTIFIED,
    REJECTED: OUTCOME_LABELS.REJECTED,
    CANCELLED: OUTCOME_LABELS.CANCELLED,
    WITHDRAWN: { label: "Withdrawn", tone: "muted" },
  };

  const DECISION = {
    GRANTED: OUTCOME_LABELS.GRANTED,
    CONDITIONAL: OUTCOME_LABELS.CONDITIONAL,
    REJECTED: OUTCOME_LABELS.REJECTED,
    CORRECTIONS_REQUESTED: { label: "Corrections requested", tone: "warning" },
  };

  // Older data may still say REFUSED (the value before the lifecycle migration).
  const STATUS_ALIASES = { REFUSED: "REJECTED" };

  /** Maps a status from the API to the name the frontend uses. */
  function normalizeStatus(value) {
    return STATUS_ALIASES[value] ?? value;
  }

  const CLOSED_STATUSES = ["CERTIFIED", "CONDITIONALLY_CERTIFIED", "REJECTED", "CANCELLED", "WITHDRAWN"];

  // Shown when the API answers 409 to an edit or a cancel: the analysis has already started.
  const LOCKED_MESSAGE =
    "The administrator has already launched the analysis, so this request can no longer be edited or cancelled.";

  /**
   * Which actions the factory may take (README 12, section 1.6).
   * Edit and Cancel exist only before the first analysis. Cancelling a draft deletes it;
   * cancelling a submitted request sets it to CANCELLED. After an analysis, the factory
   * can only withdraw. hasAnalysis is true once the administrator launched an analysis.
   */
  function allowedActions(status, hasAnalysis) {
    const current = normalizeStatus(status);
    const beforeAnalysis = ["DRAFT", "PENDING"].includes(current) && !hasAnalysis;
    return {
      submit: ["DRAFT", "NEEDS_REVISION"].includes(current),
      edit: beforeAnalysis,
      cancel: beforeAnalysis,
      cancelDeletes: current === "DRAFT",
      upload: ["DRAFT", "PENDING", "NEEDS_REVISION"].includes(current),
      withdraw: (current === "PENDING" && hasAnalysis)
        || ["ERROR", "ANALYSIS_COMPLETED", "NEEDS_REVISION"].includes(current),
    };
  }

  const LIFECYCLE_LABELS = [
    "Request created",
    "Documents complete",
    "Waiting for validation",
    "Analysis in progress",
    "Analysis completed",
    "Decision",
  ];

  /**
   * The six-step bar. Steps 1-2 come from the data, the others from the status.
   * documentsComplete may be null when unknown (the requests list does not load documents).
   * analysisDetail is the agent sub-detail shown under step 4 while the analysis runs.
   * Returns one { label, state, detail } per step; state is done, current, error, stopped or todo.
   */
  function lifecycleSteps(status, documentsComplete, analysisDetail = "") {
    const current = normalizeStatus(status);
    const documentsStep = documentsComplete ? 2 : 1;
    let draftDetail = "";
    if (documentsComplete === true) draftDetail = "Ready to submit";
    if (documentsComplete === false) draftDetail = "Documents missing";

    // done: how many steps are finished; current: index of the step to highlight.
    const position = {
      DRAFT: { done: documentsStep, current: documentsStep, detail: draftDetail },
      // A correction cycle goes back to the documents, then to a new submission.
      NEEDS_REVISION: { done: documentsStep, current: documentsStep, detail: "Corrections requested" },
      PENDING: { done: 2, current: 2, detail: "Waiting for the administrator" },
      PROCESSING: { done: 3, current: 3, detail: analysisDetail },
      ERROR: { done: 3, current: 3, state: "error", detail: "Analysis error" },
      ANALYSIS_COMPLETED: { done: 5, current: 5, detail: "Waiting for the decision" },
      CERTIFIED: { done: 5, current: 5, state: "done", detail: APPLICATION_STATUS.CERTIFIED.label },
      CONDITIONALLY_CERTIFIED: {
        done: 5, current: 5, state: "done", detail: APPLICATION_STATUS.CONDITIONALLY_CERTIFIED.label,
      },
      REJECTED: { done: 5, current: 5, state: "error", detail: APPLICATION_STATUS.REJECTED.label },
      // A cancelled or withdrawn request stops; the bar shows it as stopped at the start.
      CANCELLED: { done: 0, current: 0, state: "stopped", detail: APPLICATION_STATUS.CANCELLED.label },
      WITHDRAWN: { done: 0, current: 0, state: "stopped", detail: APPLICATION_STATUS.WITHDRAWN.label },
    }[current] ?? { done: 0, current: null };

    return LIFECYCLE_LABELS.map((label, index) => {
      if (index === position.current) {
        return { label, state: position.state ?? "current", detail: position.detail ?? "" };
      }
      return { label, state: index < position.done ? "done" : "todo", detail: "" };
    });
  }

  const STEP_STATE_TEXT = {
    done: "done", current: "in progress", error: "failed", stopped: "stopped", todo: "not started",
  };
  const STEP_ICONS = { done: "bi-check-lg", error: "bi-exclamation-lg", stopped: "bi-x-lg" };

  /** Returns the HTML of the six-step bar. */
  function lifecycleBar(steps) {
    const items = steps.map((step, index) => {
      const icon = STEP_ICONS[step.state];
      // The highlighted step: in progress, failed, stopped, or the final decision.
      const active = ["current", "error", "stopped"].includes(step.state) || Boolean(step.detail);
      return `
      <li class="lifecycle-step is-${step.state}" ${active ? 'aria-current="step"' : ""}>
        <span class="lifecycle-dot" aria-hidden="true">
          ${icon ? `<i class="bi ${icon}"></i>` : index + 1}
        </span>
        <span class="lifecycle-label">${escape(step.label)}</span>
        ${step.detail ? `<span class="lifecycle-detail">${escape(step.detail)}</span>` : ""}
        <span class="visually-hidden">(${STEP_STATE_TEXT[step.state]})</span>
      </li>`;
    }).join("");
    return `<ol class="lifecycle-bar" aria-label="Request progress">${items}</ol>`;
  }

  /** A compact bar for tables: six segments and a "Step n of 6" text. */
  function lifecycleMini(status) {
    const steps = lifecycleSteps(status, null);
    const highlighted = steps.findIndex((step) => step.state !== "done" && step.state !== "todo");
    const number = highlighted === -1 ? steps.length : highlighted + 1;
    const segments = steps.map((step) => `<span class="mini-segment is-${step.state}"></span>`).join("");
    return `
      <div class="lifecycle-mini" title="${escape(steps[number - 1].label)}">
        <div class="mini-track" aria-hidden="true">${segments}</div>
        <span class="small text-secondary">Step ${number} of ${steps.length}
          <span class="visually-hidden">: ${escape(steps[number - 1].label)}</span></span>
      </div>`;
  }

  // Old French labels, kept for reference (the UI is in English):
  // const STANDARD_STATUS = {
  //   DRAFT: { label: "Brouillon", tone: "neutral" },
  //   PUBLISHED: { label: "Publié", tone: "success" },
  //   CLOSED: { label: "Clôturé", tone: "neutral" },
  // };
  const STANDARD_STATUS = {
    DRAFT: { label: "Draft", tone: "neutral" },
    PUBLISHED: { label: "Published", tone: "success" },
    CLOSED: { label: "Closed", tone: "neutral" },
  };

  const AGENT_STATUS = {
    PENDING: { label: "Pending", tone: "neutral" },
    PROCESSING: { label: "Processing", tone: "warning" },
    COMPLETED: { label: "Completed", tone: "success" },
    ERROR: { label: "Error", tone: "danger" },
  };

  const COMPLIANCE_STATUS = {
    COMPLIANT: { label: "Compliant", tone: "success" },
    NON_COMPLIANT: { label: "Non-compliant", tone: "danger" },
    // UNDETERMINED: { label: "Undetermined", tone: "neutral" },
    // Spec color code: green / orange / red. A value to review is orange.
    UNDETERMINED: { label: "To review", tone: "warning" },
  };

  const RECOMMENDATION = {
    FAVORABLE: { label: "Favorable", tone: "success" },
    CONDITIONAL: { label: "Conditional", tone: "warning" },
    UNFAVORABLE: { label: "Unfavorable", tone: "danger" },
  };


  const DOCUMENT_TYPES = {
    EMISSION: "Emission report",
    PERMIT: "Environmental permit",
    SENSORS: "Sensor readings",
    INSPECTION: "Inspection report",
  };

  const SECTORS = ["Cement", "Steel", "Energy", "Chemicals", "Other"];

  const MAX_FILE_SIZE_MB = 10;
  const ALLOWED_EXTENSIONS = ["pdf", "csv"];

  /** Makes a value safe to place in HTML, so user or API text cannot run as code. */
  function escape(value) {
    const element = document.createElement("div");
    element.textContent = value ?? "";
    return element.innerHTML.replaceAll('"', "&quot;");
  }

  /** Returns the HTML of a status badge, using one of the maps above. */
  function badge(statusMap, value) {
    const status = statusMap[value] ?? statusMap[normalizeStatus(value)] ?? { label: value, tone: "neutral" };
    return `<span class="status-badge status-${status.tone}">${escape(status.label)}</span>`;
  }

  function formatDate(value) {
    if (!value) return "-";
    return new Date(value).toLocaleDateString("en-GB", {
      day: "2-digit", month: "short", year: "numeric",
    });
  }

  /** A draft has no submission date yet (README 12, section 1.6). Returns HTML. */
  function submittedText(value) {
    return value ? formatDate(value) : '<span class="text-secondary">Not submitted yet</span>';
  }

  function formatFileSize(bytes) {
    if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  }

  /** Returns an error message for a bad file, or null when the file is valid. */
  function validateFile(file) {
    const extension = file.name.split(".").pop().toLowerCase();
    if (!file.name.includes(".") || !ALLOWED_EXTENSIONS.includes(extension)) {
      return "Only PDF and CSV files are accepted.";
    }
    if (file.size === 0) return "This file is empty.";
    if (file.size > MAX_FILE_SIZE_MB * 1024 * 1024) {
      return `This file is larger than ${MAX_FILE_SIZE_MB} MB.`;
    }
    return null;
  }

  function showLoading(container, message = "Loading...") {
    container.innerHTML = `
      <div class="state-box" role="status">
        <div class="spinner-border mb-2" aria-hidden="true"></div>
        <p class="mb-0">${escape(message)}</p>
      </div>`;
  }

  /** actionHtml is optional trusted HTML, such as a link to the next step. */
  function showEmpty(container, message, actionHtml = "") {
    container.innerHTML = `
      <div class="state-box">
        <i class="bi bi-inbox" aria-hidden="true"></i>
        <p>${escape(message)}</p>
        ${actionHtml}
      </div>`;
  }

  function showError(container, message, onRetry) {
    container.innerHTML = `
      <div class="state-box state-error" role="alert">
        <i class="bi bi-exclamation-triangle" aria-hidden="true"></i>
        <p>${escape(message)}</p>
        ${onRetry ? '<button class="btn btn-outline-primary btn-sm" type="button">Try again</button>' : ""}
      </div>`;
    if (onRetry) container.querySelector("button").addEventListener("click", onRetry);
  }

  /** Shows a message at the top of the page. tone: success, warning, danger or neutral. */
  function showAlert(message, tone = "danger") {
    const area = document.getElementById("page-alert");
    area.innerHTML = `<div class="alert status-${tone} border-0" role="alert">${escape(message)}</div>`;
  }

  /** Returns the requests table used by the dashboard and the requests page. */
  function requestsTable(applications) {
    const rows = applications.map((row) => `
      <tr>
        <!-- <td class="fw-semibold">#${row.id}</td> -->
        <td class="fw-semibold">${row.id}</td>
        <td>
          ${escape(row.standard_name)} <span class="text-secondary small">v${escape(row.version_number)}</span>
          <div class="d-md-none mt-1">${badge(APPLICATION_STATUS, row.status)}</div>
        </td>
        <td class="d-none d-md-table-cell">${submittedText(row.submitted_at)}</td>
        <td class="d-none d-lg-table-cell">${lifecycleMini(row.status)}</td>
        <td class="d-none d-md-table-cell">${badge(APPLICATION_STATUS, row.status)}</td>
        <td class="text-end">
          <a class="btn btn-sm btn-outline-primary" href="/factory/requests/${row.id}"
             aria-label="Open request ${row.id}">Open</a>
        </td>
      </tr>`).join("");

    // On phones, the status moves under the standard so the table fits the screen.
    return `
      <div class="table-responsive">
        <table class="table align-middle requests-table">
          <thead>
            <tr>
              <th>Request</th>
              <th>Standard</th>
              <th class="d-none d-md-table-cell">Submitted</th>
              <th class="d-none d-lg-table-cell">Progress</th>
              <th class="d-none d-md-table-cell">Status</th>
              <th><span class="visually-hidden">Action</span></th>
            </tr>
          </thead>
          <tbody>${rows}</tbody>
        </table>
      </div>`;
  }

  /** Turns a form's fields into an object, trimming text and dropping blank values to null. */
  function readForm(form) {
    const values = {};
    new FormData(form).forEach((value, key) => {
      const text = value.trim();
      values[key] = text === "" ? null : text;
    });
    return values;
  }

  /** Toggles a button between normal and busy. Its own markup (icons included) comes back after. */
  function setBusy(button, busy) {
    if (busy) {
      button.dataset.label = button.innerHTML;
      button.textContent = "Please wait...";
    } else if (button.dataset.label !== undefined) {
      button.innerHTML = button.dataset.label;
    }
    button.disabled = busy;
  }


  /* ── Result visuals shared by the admin report and the factory results ── */

  // Spec thresholds: >= 80 certified (green), 60-79 conditional (orange), < 60 rejected (red)
  function scoreTone(score) {
    if (score === null || score === undefined || Number.isNaN(Number(score))) return "neutral";
    if (Number(score) >= 80) return "success";
    if (Number(score) >= 60) return "warning";
    return "danger";
  }

  const SCORE_TONE_TEXT = {
    success: "Certification range (80 and more)",
    warning: "Conditional range (60 to 79)",
    danger: "Rejection range (under 60)",
    neutral: "No score",
  };

  /** A ring filled to the score, colored by its range. */
  function scoreRing(score, { size = "lg", caption = "out of 100" } = {}) {
    const value = score === null || score === undefined ? null : Math.round(Number(score) * 10) / 10;
    const tone = scoreTone(value);
    const percent = value === null ? 0 : Math.max(0, Math.min(100, value));
    return `
      <div class="score-ring score-ring-${size} tone-${tone}" style="--score: ${percent}"
           role="img" aria-label="Score ${value ?? "not available"} out of 100. ${SCORE_TONE_TEXT[tone]}.">
        <div class="score-ring-inner">
          <span class="score-ring-value">${value ?? "-"}</span>
          <span class="score-ring-caption">${escape(caption)}</span>
        </div>
      </div>`;
  }

  // Default weights of Agent 4 (README 13): the max of each part of the score
  const SCORE_PARTS = [
    ["pollutants", "Pollutants", 40, "bi-cloud-haze2"],
    ["coherence", "Declared vs measured", 20, "bi-arrow-left-right"],
    ["permit", "Permit", 15, "bi-file-earmark-check"],
    ["additional", "Other pollutants", 10, "bi-plus-circle"],
    ["inspection", "Inspection", 10, "bi-clipboard-check"],
    ["history", "History", 5, "bi-clock-history"],
  ];

  /** One bar per part of the score: points won out of the weight. */
  function scoreBreakdown(breakdown) {
    if (!breakdown || !Object.keys(breakdown).length) return "";
    const rows = SCORE_PARTS.filter(([key]) => breakdown[key] !== undefined).map(([key, label, max, icon]) => {
      const points = Number(breakdown[key]);
      const ratio = max ? Math.max(0, Math.min(1, points / max)) : 0;
      const tone = ratio >= 0.8 ? "success" : ratio >= 0.4 ? "warning" : "danger";
      return `
        <div class="breakdown-row">
          <div class="breakdown-label"><i class="bi ${icon}" aria-hidden="true"></i> ${escape(label)}</div>
          <div class="breakdown-track" role="img" aria-label="${escape(label)}: ${points} of ${max} points">
            <div class="breakdown-fill tone-${tone}" style="width: ${Math.round(ratio * 100)}%"></div>
          </div>
          <div class="breakdown-points"><strong>${points}</strong> / ${max}</div>
        </div>`;
    }).join("");
    return `<div class="breakdown">${rows}</div>`;
  }

  /** "+12.5% above" in red, "-30% below" in green. */
  function gapChip(gap) {
    if (gap === null || gap === undefined) return '<span class="gap-chip tone-warning">No value</span>';
    const above = Number(gap) > 0;
    return `<span class="gap-chip tone-${above ? "danger" : "success"}">
      <i class="bi bi-arrow-${above ? "up" : "down"}-right" aria-hidden="true"></i>
      ${Math.abs(Number(gap))}% ${above ? "above" : "below"}</span>`;
  }

  /** Small bar: points of one pollutant out of its share. */
  function pointsBar(points, maxPoints) {
    const ratio = maxPoints ? Math.max(0, Math.min(1, Number(points) / Number(maxPoints))) : 0;
    const tone = ratio >= 0.999 ? "success" : ratio > 0 ? "warning" : "danger";
    return `
      <div class="points-bar" role="img" aria-label="${points} of ${maxPoints} points">
        <div class="points-track"><div class="points-fill tone-${tone}" style="width: ${Math.round(ratio * 100)}%"></div></div>
        <span>${Number(points)} / ${Number(maxPoints)}</span>
      </div>`;
  }

  return {
    OUTCOME_LABELS, APPLICATION_STATUS, STANDARD_STATUS, AGENT_STATUS,
    COMPLIANCE_STATUS, RECOMMENDATION, DECISION,
    DOCUMENT_TYPES, SECTORS, CLOSED_STATUSES, LOCKED_MESSAGE,
    normalizeStatus, allowedActions, lifecycleSteps, lifecycleBar, lifecycleMini,
    escape, badge, formatDate, submittedText, formatFileSize, validateFile,
    showLoading, showEmpty, showError, showAlert, requestsTable, readForm, setBusy,
    scoreTone, scoreRing, scoreBreakdown, gapChip, pointsBar,
  };
})();
