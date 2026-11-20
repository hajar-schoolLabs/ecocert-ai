const versionDetail = document.getElementById("standard-version-detail");
let currentPdfUrl = null;
let nextCriterionIndex = 0;
let latestVersionLoad = 0;

function extractedCriterionDrafts(extracted) {
  if (!extracted || typeof extracted !== "object") return [];

  const drafts = [];
  for (const group of ["pollutants", "additional_pollutants"]) {
    const values = extracted[group];
    if (!values || typeof values !== "object" || Array.isArray(values)) continue;
    for (const [name, threshold] of Object.entries(values)) {
      if (threshold === null) continue;
      drafts.push({
        code: name,
        label: name,
        operator: "",
        threshold_value: threshold,
        unit: "",
        comparison_basis: "",
        weight: "",
        is_blocking: "",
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
          <h4 class="h6 mb-0">Critère ${index + 1}</h4>
          <button class="btn btn-outline-danger btn-sm" type="button" data-remove-criterion>
            Retirer
          </button>
        </div>
        <div class="row g-3">
          <div class="col-md-4">
            <label class="form-label" for="${id("code")}">Code</label>
            <input class="form-control" id="${id("code")}" name="code" maxlength="100"
                   value="${value("code")}" required>
            <div class="invalid-feedback">Saisissez le code du critère.</div>
          </div>
          <div class="col-md-8">
            <label class="form-label" for="${id("label")}">Libellé</label>
            <input class="form-control" id="${id("label")}" name="label" maxlength="200"
                   value="${value("label")}" required>
            <div class="invalid-feedback">Saisissez le libellé du critère.</div>
          </div>
          <div class="col-md-3">
            <label class="form-label" for="${id("operator")}">Opérateur</label>
            <select class="form-select" id="${id("operator")}" name="operator" required>
              <option value="" disabled ${criterion.operator ? "" : "selected"}>Sélectionnez…</option>
              ${operators.map((operator) => `
                <option value="${operator}" ${criterion.operator === operator ? "selected" : ""}>
                  ${operator}
                </option>`).join("")}
            </select>
            <div class="invalid-feedback">Sélectionnez l’opérateur indiqué par la norme.</div>
          </div>
          <div class="col-md-3">
            <label class="form-label" for="${id("threshold_value")}">Seuil</label>
            <input class="form-control" type="number" step="any"
                   id="${id("threshold_value")}" name="threshold_value"
                   value="${value("threshold_value")}" required>
            <div class="invalid-feedback">Saisissez un seuil vérifié dans la norme.</div>
          </div>
          <div class="col-md-3">
            <label class="form-label" for="${id("unit")}">Unité</label>
            <input class="form-control" id="${id("unit")}" name="unit" maxlength="50"
                   value="${value("unit")}" required>
            <div class="invalid-feedback">Saisissez l’unité indiquée par la norme.</div>
          </div>
          <div class="col-md-3">
            <label class="form-label" for="${id("weight")}">Pondération</label>
            <input class="form-control" type="number" min="0" max="100" step="0.01"
                   id="${id("weight")}" name="weight" value="${value("weight")}">
            <div class="invalid-feedback">Saisissez une valeur de 0 à 100 ou laissez vide si non définie.</div>
          </div>
          <div class="col-md-8">
            <label class="form-label" for="${id("comparison_basis")}">Base de comparaison</label>
            <input class="form-control" id="${id("comparison_basis")}" name="comparison_basis"
                   maxlength="150" value="${value("comparison_basis")}"
                   required>
            <div class="invalid-feedback">Saisissez la base de comparaison vérifiée.</div>
          </div>
          <div class="col-md-4">
            <label class="form-label" for="${id("is_blocking")}">Critère bloquant</label>
            <select class="form-select" id="${id("is_blocking")}" name="is_blocking">
              <option value="" disabled ${criterion.is_blocking === null || criterion.is_blocking === undefined || criterion.is_blocking === "" ? "selected" : ""}>Sélectionnez…</option>
              <option value="false" ${criterion.is_blocking === false || criterion.is_blocking === "false" ? "selected" : ""}>Non</option>
              <option value="true" ${criterion.is_blocking === true || criterion.is_blocking === "true" ? "selected" : ""}>Oui</option>
            </select>
            <div class="invalid-feedback">Choisissez Oui ou Non, ou laissez vide si non défini.</div>
          </div>
        </div>
      </div>
    </div>`;
}

function renderSavedCriteria(criteria) {
  if (!criteria.length) {
    return '<p class="text-secondary mb-0">Aucun critère validé n’est enregistré.</p>';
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
        ? "Non défini"
        : UI.escape(criterion.weight)}</td>
      <td>${criterion.is_blocking === null || criterion.is_blocking === undefined
        ? "Non défini"
        : criterion.is_blocking ? "Oui" : "Non"}</td>
    </tr>`;
  }).join("");
  return `
    <div class="table-responsive">
      <table class="table align-middle">
        <thead>
          <tr>
            <th>Code</th><th>Libellé</th><th>Seuil</th>
            <th>Base de comparaison</th><th>Pondération</th><th>Bloquant</th>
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

  versionDetail.innerHTML = `
    <div class="d-flex flex-wrap align-items-center gap-2 mb-4">
      <h2 class="h4 mb-0">${UI.escape(standard.name)} — Version ${UI.escape(version.version_number)}</h2>
      ${UI.badge(UI.STANDARD_STATUS, version.status)}
    </div>
    <div class="row g-4">
      <div class="col-xl-5">
        <section class="card h-100">
          <div class="card-body">
            <h3 class="h5 card-title">PDF original</h3>
            <p class="text-secondary">Document source associé à cette version.</p>
            <div id="standard-version-pdf" aria-live="polite"></div>
          </div>
        </section>
      </div>
      <div class="col-xl-7">
        <section class="card mb-4">
          <div class="card-body">
            <div class="d-flex flex-wrap align-items-center justify-content-between gap-2">
              <h3 class="h5 card-title mb-0">Extraction Agent 1</h3>
              <button class="btn btn-outline-primary" type="button" data-extract-criteria
                      ${isDraft ? "" : "disabled"}>
                Lancer l’extraction
              </button>
            </div>
            <p class="text-secondary mt-2 mb-0">
              La sortie brute est conservée séparément des critères validés.
            </p>
            <details class="mt-3">
              <summary>Consulter la sortie brute</summary>
              <pre class="bg-body-tertiary p-3 mt-2 rounded text-wrap" id="raw-extracted-criteria"></pre>
            </details>
          </div>
        </section>
        <section class="card">
          <div class="card-body">
            <h3 class="h5 card-title">Critères validés</h3>
            ${isDraft && hasExtraction ? `
              <p class="text-secondary">
                Vérifiez les données de la source. Si la règle métier les définit, renseignez
                la pondération et le caractère bloquant; sinon laissez ces champs vides.
                Ne les déduisez pas du PDF.
              </p>
              <form id="criteria-form" novalidate>
                <div id="criterion-editors"></div>
                <div class="d-flex flex-wrap gap-2">
                  <button class="btn btn-outline-primary" type="button" data-add-criterion>
                    Ajouter un critère
                  </button>
                  <button class="btn btn-primary" type="submit" data-save-criteria>
                    Enregistrer les critères validés
                  </button>
                </div>
              </form>` : `
              ${!isDraft
                ? '<p class="alert alert-info">Cette version n’est pas en brouillon. Ses critères sont en lecture seule.</p>'
                : '<p class="alert alert-info">Aucune sortie d’extraction n’est disponible. Les critères ne peuvent pas encore être validés.</p>'}
              <div id="saved-criteria"></div>`}
          </div>
        </section>
      </div>
    </div>`;

  document.getElementById("raw-extracted-criteria").textContent = hasExtraction
    ? JSON.stringify(rawCriteria, null, 2)
    : "Aucune extraction enregistrée.";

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
  UI.showLoading(pdfContainer, "Chargement du PDF…");
  try {
    const pdf = await API.getStandardVersionPdf(window.standardId, window.versionNumber);
    if (loadId !== latestVersionLoad) return;
    if (currentPdfUrl) URL.revokeObjectURL(currentPdfUrl);
    currentPdfUrl = URL.createObjectURL(pdf);
    const safeUrl = UI.escape(currentPdfUrl);
    pdfContainer.innerHTML = `
      <p><a href="${safeUrl}" target="_blank" rel="noopener">Ouvrir le PDF dans un nouvel onglet</a></p>
      <div class="ratio ratio-4x3">
        <iframe src="${safeUrl}" title="PDF original de la version"></iframe>
      </div>`;
  } catch (error) {
    if (loadId === latestVersionLoad) {
      UI.showError(pdfContainer, error.message, () => loadOriginalPdf(loadId));
    }
  }
}

async function loadVersion() {
  const loadId = ++latestVersionLoad;
  UI.showLoading(versionDetail, "Chargement de la version…");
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
  const extractButton = event.target.closest("[data-extract-criteria]");
  if (extractButton) {
    UI.setBusy(extractButton, true);
    try {
      await API.extractStandardCriteria(window.standardId, window.versionNumber);
      UI.showAlert("L’extraction est terminée. La sortie brute a été enregistrée.", "success");
      await loadVersion();
    } catch (error) {
      UI.showAlert(error.message);
    } finally {
      UI.setBusy(extractButton, false);
    }
    return;
  }

  if (event.target.closest("[data-add-criterion]")) {
    document.getElementById("criterion-editors").insertAdjacentHTML(
      "beforeend",
      renderCriterionEditor({
        code: "",
        label: "",
        operator: "",
        threshold_value: "",
        unit: "",
        comparison_basis: "",
        weight: "",
        is_blocking: "",
      }),
    );
    return;
  }

  const removeButton = event.target.closest("[data-remove-criterion]");
  if (removeButton) removeButton.closest(".criterion-edit-card").remove();
});

versionDetail.addEventListener("submit", async (event) => {
  if (event.target.id !== "criteria-form") return;
  event.preventDefault();
  const form = event.target;
  form.classList.add("was-validated");
  if (!form.checkValidity()) return;

  const cards = Array.from(form.querySelectorAll(".criterion-edit-card"));
  if (!cards.length) {
    UI.showAlert("Ajoutez au moins un critère avant l’enregistrement.");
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
      "Les critères validés sont enregistrés séparément de la sortie brute.",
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
