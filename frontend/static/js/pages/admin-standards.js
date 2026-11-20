const standardsList = document.getElementById("standards-list");
const standardForm = document.getElementById("standard-form");
const createButton = document.getElementById("create-standard-button");
let latestStandardsLoad = 0;

function renderStandards(standards) {
  if (standards.length === 0) {
    UI.showEmpty(standardsList, "Aucune norme n’est enregistrée.");
    return;
  }

  const rows = standards.map((standard) => {
    const versions = Array.isArray(standard.versions) ? standard.versions : [];
    const versionSummary = versions.length
      ? versions.map((version) => `
          <div class="mb-1">
            v${UI.escape(version.version_number)}
            ${UI.badge(UI.STANDARD_STATUS, version.status)}
          </div>`).join("")
      : '<span class="text-secondary">Aucune version</span>';

    return `
      <tr>
        <td class="fw-semibold">${UI.escape(standard.name)}</td>
        <td>${UI.escape(standard.sector)}</td>
        <td>${versionSummary}</td>
        <td>${UI.formatDate(standard.created_at)}</td>
        <td class="text-end">
          <a href="/admin/standards/${encodeURIComponent(standard.id)}">Détail</a>
          <button class="btn btn-outline-danger btn-sm ms-2"
                  type="button"
                  data-delete-standard="${UI.escape(standard.id)}"
                  data-standard-name="${UI.escape(standard.name)}"
                  aria-label="Supprimer ${UI.escape(standard.name)}">
            Supprimer
          </button>
        </td>
      </tr>`;
  }).join("");

  standardsList.innerHTML = `
    <div class="table-responsive">
      <table class="table align-middle">
        <thead>
          <tr>
            <th>Nom</th>
            <th>Secteur</th>
            <th>Versions</th>
            <th>Créée le</th>
            <th><span class="visually-hidden">Détail</span></th>
          </tr>
        </thead>
        <tbody>${rows}</tbody>
      </table>
    </div>`;
}

async function loadStandards() {
  latestStandardsLoad += 1;
  const thisLoad = latestStandardsLoad;
  UI.showLoading(standardsList, "Chargement des normes…");
  try {
    const standards = await API.getStandards();
    if (thisLoad !== latestStandardsLoad) return;
    if (!Array.isArray(standards)) {
      throw new Error("La réponse du serveur pour les normes est invalide.");
    }
    renderStandards(standards);
  } catch (error) {
    if (thisLoad === latestStandardsLoad) {
      UI.showError(standardsList, error.message, loadStandards);
    }
  }
}

standardForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  standardForm.classList.add("was-validated");
  if (!standardForm.checkValidity()) return;

  UI.setBusy(createButton, true);
  try {
    await API.createStandard(new FormData(standardForm));
    standardForm.reset();
    standardForm.classList.remove("was-validated");
    UI.showAlert("La norme a été créée.", "success");
    await loadStandards();
  } catch (error) {
    UI.showAlert(error.message);
  } finally {
    UI.setBusy(createButton, false);
  }
});

standardsList.addEventListener("click", async (event) => {
  const button = event.target.closest("[data-delete-standard]");
  if (!button) return;

  const standardName = button.dataset.standardName;
  if (!window.confirm(`Supprimer la norme « ${standardName} » ?`)) return;

  UI.setBusy(button, true);
  try {
    await API.deleteStandard(button.dataset.deleteStandard);
    UI.showAlert(`La norme « ${standardName} » a été supprimée.`, "success");
    await loadStandards();
  } catch (error) {
    UI.showAlert(error.message);
  } finally {
    UI.setBusy(button, false);
  }
});

window.AdminPage = { load: loadStandards };
