/* Dashboard: request counters by status and the most recent requests. */

const LATEST_COUNT = 5;

const statCards = document.getElementById("stat-cards");
const latestRequests = document.getElementById("latest-requests");

function renderCounters(applications) {
  const cards = [
    { label: "All requests", value: applications.length },
    ...Object.entries(UI.APPLICATION_STATUS).map(([status, { label }]) => ({
      label,
      value: applications.filter((row) => row.status === status).length,
    })),
  ];

  statCards.innerHTML = cards.map(({ label, value }) => `
    <div class="col-6 col-md-4 col-xl">
      <div class="card stat-card h-100">
        <div class="card-body">
          <div class="stat-value">${value}</div>
          <div class="stat-label">${UI.escape(label)}</div>
        </div>
      </div>
    </div>`).join("");
}

async function loadDashboard() {
  statCards.innerHTML = "";
  UI.showLoading(latestRequests);
  try {
    const applications = await API.getApplications();
    renderCounters(applications);

    if (applications.length === 0) {
      UI.showEmpty(
        latestRequests,
        "You have no certification requests yet.",
        '<a class="btn btn-primary btn-sm" href="/factory/requests/new">Create your first request</a>',
      );
      return;
    }
    latestRequests.innerHTML = UI.requestsTable(applications.slice(0, LATEST_COUNT));
  } catch (error) {
    UI.showError(latestRequests, error.message, loadDashboard);
  }
}

Auth.protectPage(loadDashboard);
