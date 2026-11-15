/*
 * New request: lists published standard versions and creates the request as a draft.
 * The same page edits a request (/factory/requests/{id}/edit): it preselects the
 * current standard and saves the new choice instead of creating a request.
 */

const standardsList = document.getElementById("standards-list");
const newRequestForm = document.getElementById("new-request-form");
const formActions = document.getElementById("form-actions");
const createButton = document.getElementById("create-button");
const editRequestId = Number(newRequestForm.dataset.editRequestId) || null;

function standardCard(version) {
  const { standard } = version;
  const requiredDocuments = version.required_documents
    .filter((row) => row.is_required)
    .map((row) => UI.DOCUMENT_TYPES[row.document_type] ?? row.document_type)
    .join(", ");

  return `
    <div class="col-md-6">
      <input class="btn-check" type="radio" name="standard_version_id"
             id="version-${version.id}" value="${version.id}" required>
      <label class="standard-option" for="version-${version.id}">
        <span class="fw-semibold d-block">${UI.escape(standard.name)}</span>
        <span class="small text-secondary d-block mb-2">
          ${UI.escape(standard.sector)} · Version ${version.version_number}
          · Published ${UI.formatDate(version.published_at)}
        </span>
        <span class="small d-block mb-2">${UI.escape(standard.description)}</span>
        <span class="small d-block">${version.criteria.length} criteria</span>
        <span class="small d-block">Required documents: ${UI.escape(requiredDocuments)}</span>
      </label>
    </div>`;
}

/** In edit mode, returns the request, or null after showing why it cannot be edited. */
async function loadRequestToEdit() {
  const application = await API.getApplication(editRequestId);
  if (application.has_analysis === undefined) {
    const progress = await API.getProgress(editRequestId);
    application.has_analysis = progress.attempt_number != null;
  }
  if (!UI.allowedActions(application.status, application.has_analysis).edit) {
    UI.showEmpty(
      standardsList,
      UI.CLOSED_STATUSES.includes(UI.normalizeStatus(application.status))
        ? "This request is closed, so it can no longer be edited."
        : UI.LOCKED_MESSAGE,
      `<a class="btn btn-primary btn-sm" href="/factory/requests/${editRequestId}">Back to the request</a>`,
    );
    return null;
  }
  return application;
}

async function loadStandards() {
  formActions.hidden = true;
  UI.showLoading(standardsList);
  try {
    const application = editRequestId ? await loadRequestToEdit() : null;
    if (editRequestId && !application) return;

    const versions = await API.getPublishedStandards();
    if (versions.length === 0) {
      UI.showEmpty(standardsList, "No standards are published at the moment.");
      return;
    }
    standardsList.innerHTML = `<div class="row g-3">${versions.map(standardCard).join("")}</div>`;
    if (application) {
      const current = document.getElementById(`version-${application.standard_version_id}`);
      if (current) current.checked = true;
    }
    formActions.hidden = false;
  } catch (error) {
    UI.showError(standardsList, error.message, loadStandards);
  }
}

newRequestForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const selected = new FormData(newRequestForm).get("standard_version_id");
  if (!selected) {
    UI.showAlert("Please choose a standard.");
    return;
  }

  UI.setBusy(createButton, true);
  try {
    const application = editRequestId
      ? await API.updateApplication(editRequestId, Number(selected))
      : await API.createApplication(Number(selected));
    window.location.href = `/factory/requests/${application.id}`;
  } catch (error) {
    // 409 on an edit: the administrator launched the analysis while this page was open.
    const locked = editRequestId && error.status === 409;
    UI.showAlert(locked ? UI.LOCKED_MESSAGE : error.message, locked ? "warning" : "danger");
    UI.setBusy(createButton, false);
    if (locked) formActions.hidden = true;
  }
});

Auth.protectPage(loadStandards);
