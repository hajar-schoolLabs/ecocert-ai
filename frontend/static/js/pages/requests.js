/* My requests: the status filter asks the API, the search filters what is loaded. */

const requestsList = document.getElementById("requests-list");
const statusFilter = document.getElementById("status-filter");
const searchFilter = document.getElementById("search-filter");

let loadedApplications = [];
let latestLoad = 0;

statusFilter.insertAdjacentHTML(
  "beforeend",
  Object.entries(UI.APPLICATION_STATUS)
    .map(([value, { label }]) => `<option value="${value}">${UI.escape(label)}</option>`)
    .join(""),
);

function renderList() {
  const search = searchFilter.value.trim().toLowerCase();
  const visible = loadedApplications.filter(
    (row) => row.standard_name.toLowerCase().includes(search),
  );

  if (visible.length > 0) {
    requestsList.innerHTML = UI.requestsTable(visible);
  } else if (search || statusFilter.value) {
    UI.showEmpty(requestsList, "No requests match these filters.");
  } else {
    UI.showEmpty(
      requestsList,
      "You have no certification requests yet.",
      '<a class="btn btn-primary btn-sm" href="/factory/requests/new">Create your first request</a>',
    );
  }
}

async function loadRequests() {
  // Only the newest load may display, if the filter changes quickly.
  latestLoad += 1;
  const thisLoad = latestLoad;
  UI.showLoading(requestsList);
  try {
    const applications = await API.getApplications(statusFilter.value);
    if (thisLoad !== latestLoad) return;
    loadedApplications = applications;
    renderList();
  } catch (error) {
    if (thisLoad === latestLoad) UI.showError(requestsList, error.message, loadRequests);
  }
}

statusFilter.addEventListener("change", loadRequests);
searchFilter.addEventListener("input", renderList);

Auth.protectPage(loadRequests);
