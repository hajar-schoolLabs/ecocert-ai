/* New request: lists published standard versions and creates the request. */

const standardsList = document.getElementById("standards-list");
const newRequestForm = document.getElementById("new-request-form");
const formActions = document.getElementById("form-actions");
const createButton = document.getElementById("create-button");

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

async function loadStandards() {
  formActions.hidden = true;
  UI.showLoading(standardsList);
  try {
    const versions = await API.getPublishedStandards();
    if (versions.length === 0) {
      UI.showEmpty(standardsList, "No standards are published at the moment.");
      return;
    }
    standardsList.innerHTML = `<div class="row g-3">${versions.map(standardCard).join("")}</div>`;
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
    const application = await API.createApplication(Number(selected));
    window.location.href = `/factory/requests/${application.id}`;
  } catch (error) {
    UI.showAlert(error.message);
    UI.setBusy(createButton, false);
  }
});

Auth.protectPage(loadStandards);
