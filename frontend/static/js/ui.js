/*
 * Display helpers shared by all pages: labels, badges, formats,
 * and the loading / empty / error states.
 */

const UI = (() => {
  const APPLICATION_STATUS = {
    PENDING: { label: "Pending", tone: "neutral" },
    PROCESSING: { label: "Processing", tone: "warning" },
    ANALYSIS_COMPLETED: { label: "Analysis completed", tone: "success" },
    ERROR: { label: "Processing error", tone: "danger" },
  };

  const STANDARD_STATUS = {
    DRAFT: { label: "Brouillon", tone: "neutral" },
    PUBLISHED: { label: "Publié", tone: "success" },
    CLOSED: { label: "Clôturé", tone: "neutral" },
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
    UNDETERMINED: { label: "Undetermined", tone: "neutral" },
  };

  const RECOMMENDATION = {
    FAVORABLE: { label: "Favorable", tone: "success" },
    CONDITIONAL: { label: "Conditional", tone: "warning" },
    UNFAVORABLE: { label: "Unfavorable", tone: "danger" },
  };

  const DECISION = {
    GRANTED: { label: "Certification granted", tone: "success" },
    CONDITIONAL: { label: "Conditional certification", tone: "warning" },
    REFUSED: { label: "Certification refused", tone: "danger" },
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
    const status = statusMap[value] ?? { label: value, tone: "neutral" };
    return `<span class="status-badge status-${status.tone}">${escape(status.label)}</span>`;
  }

  function formatDate(value) {
    if (!value) return "-";
    return new Date(value).toLocaleDateString("en-GB", {
      day: "2-digit", month: "short", year: "numeric",
    });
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
        <td>#${row.id}</td>
        <td>
          ${escape(row.standard_name)} <span class="text-secondary small">v${row.version_number}</span>
          <div class="d-md-none mt-1">${badge(APPLICATION_STATUS, row.status)}</div>
        </td>
        <td class="d-none d-md-table-cell">${formatDate(row.submitted_at)}</td>
        <td class="d-none d-md-table-cell">${badge(APPLICATION_STATUS, row.status)}</td>
        <td class="text-end"><a href="/factory/requests/${row.id}">View</a></td>
      </tr>`).join("");

    // On phones, the status moves under the standard so the table fits the screen.
    return `
      <table class="table align-middle">
        <thead>
          <tr>
            <th>Request</th>
            <th>Standard</th>
            <th class="d-none d-md-table-cell">Submitted</th>
            <th class="d-none d-md-table-cell">Status</th>
            <th><span class="visually-hidden">Action</span></th>
          </tr>
        </thead>
        <tbody>${rows}</tbody>
      </table>`;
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

  /** Toggles a submit button between normal and busy. */
  function setBusy(button, busy) {
    if (busy) button.dataset.label = button.textContent;
    button.disabled = busy;
    button.textContent = busy ? "Please wait..." : button.dataset.label;
  }

  return {
    APPLICATION_STATUS, STANDARD_STATUS, AGENT_STATUS, COMPLIANCE_STATUS, RECOMMENDATION, DECISION,
    DOCUMENT_TYPES, SECTORS,
    escape, badge, formatDate, formatFileSize, validateFile,
    showLoading, showEmpty, showError, showAlert, requestsTable, readForm, setBusy,
  };
})();
