/*
 * Admin: requests sent by the factories (read only).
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

function statusLabel(status) {
  const label = REQUEST_STATUS_LABELS[status] ?? status;
  return `<span class="badge text-bg-secondary">${UI.escape(label)}</span>`;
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
    <tr>
      <td>#${UI.escape(a.id)}</td>
      <td class="fw-semibold">${UI.escape(a.factory.name)}
        <div class="text-secondary small fw-normal">${UI.escape(a.factory.sector)} · ${UI.escape(a.factory.country)}</div>
      </td>
      <td>${UI.escape(a.standard_name)} <span class="text-secondary">v${UI.escape(a.version_number)}</span></td>
      <td>${statusLabel(a.status)}</td>
      <td>${UI.formatDate(a.submitted_at)}</td>
      <td>${UI.escape(a.documents_count)}</td>
      <td class="text-end">
        <button class="btn btn-outline-secondary btn-sm" type="button" data-toggle-request="${UI.escape(a.id)}">Details</button>
      </td>
    </tr>
    <tr hidden data-detail-row="${UI.escape(a.id)}"><td colspan="7" class="bg-light"></td></tr>`).join("");

  requestsList.innerHTML = `
    <div class="table-responsive">
      <table class="table align-middle">
        <thead>
          <tr>
            <th>No.</th><th>Factory</th><th>Standard</th><th>Status</th><th>Submitted on</th><th>Documents</th>
            <th><span class="visually-hidden">Details</span></th>
          </tr>
        </thead>
        <tbody>${rows}</tbody>
      </table>
    </div>`;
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
  return `
    <div class="row g-4 py-2">
      <div class="col-md-6"><h3 class="h6">Documents</h3><ul class="mb-0">${documents}</ul></div>
      <div class="col-md-6"><h3 class="h6">History</h3><ul class="mb-0">${history}</ul></div>
    </div>`;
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

let searchTimer;
searchInput.addEventListener("input", () => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(loadRequests, 300);
});
statusSelect.addEventListener("change", loadRequests);
document.getElementById("requests-filters").addEventListener("submit", (e) => e.preventDefault());

window.AdminPage = { load: loadRequests };
