const standardDetail = document.getElementById("standard-detail");

function renderStandardDetail(standard) {
  const versions = Array.isArray(standard.versions) ? standard.versions : [];
  const versionRows = versions.map((version) => `
    <tr>
      <td>
        <a href="/admin/standards/${encodeURIComponent(standard.id)}/versions/${encodeURIComponent(version.version_number)}">
          v${UI.escape(version.version_number)}
        </a>
      </td>
      <td>${UI.badge(UI.STANDARD_STATUS, version.status)}</td>
      <td>${UI.formatDate(version.created_at)}</td>
      <td>${UI.formatDate(version.published_at)}</td>
    </tr>`).join("");

  standardDetail.innerHTML = `
    <h2 class="card-title">${UI.escape(standard.name)}</h2>
    <dl class="row mb-4">
      <dt class="col-sm-3">Sector</dt>
      <dd class="col-sm-9">${UI.escape(standard.sector)}</dd>
      <dt class="col-sm-3">Description</dt>
      <dd class="col-sm-9">${UI.escape(standard.description || "No description.")}</dd>
      <dt class="col-sm-3">Created on</dt>
      <dd class="col-sm-9">${UI.formatDate(standard.created_at)}</dd>
    </dl>
    <h3 class="h6">Versions</h3>
    ${versions.length ? `
      <div class="table-responsive">
        <table class="table align-middle">
          <thead>
            <tr>
              <th>Version</th>
              <th>Status</th>
              <th>Created on</th>
              <th>Published on</th>
            </tr>
          </thead>
          <tbody>${versionRows}</tbody>
        </table>
      </div>` : '<p class="text-secondary mb-0">No versions registered.</p>'}`;
}

async function loadStandardDetail() {
  UI.showLoading(standardDetail, "Loading details…");
  try {
    const standard = await API.getStandard(window.standardId);
    renderStandardDetail(standard);
  } catch (error) {
    UI.showError(standardDetail, error.message, loadStandardDetail);
  }
}

window.AdminPage = { load: loadStandardDetail };
