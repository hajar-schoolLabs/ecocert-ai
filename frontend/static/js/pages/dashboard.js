/* Dashboard: request counters by status and the most recent requests. */

const LATEST_COUNT = 5;

const statCards = document.getElementById("stat-cards");
const latestRequests = document.getElementById("latest-requests");

// Eleven statuses are too many cards, so the dashboard groups them by what the factory must do.
const COUNTER_GROUPS = [
  { label: "Drafts", icon: "bi-pencil-square", tone: "neutral", statuses: ["DRAFT"] },
  { label: "Waiting for validation", icon: "bi-hourglass-split", tone: "neutral", statuses: ["PENDING"] },
  {
    label: "In analysis", icon: "bi-cpu", tone: "info",
    statuses: ["PROCESSING", "ANALYSIS_COMPLETED", "ERROR"],
  },
  { label: "Corrections requested", icon: "bi-arrow-repeat", tone: "warning", statuses: ["NEEDS_REVISION"] },
  {
    label: "Certified", icon: "bi-patch-check", tone: "success",
    statuses: ["CERTIFIED", "CONDITIONALLY_CERTIFIED"],
  },
  { label: "Closed", icon: "bi-archive", tone: "muted", statuses: ["REJECTED", "CANCELLED", "WITHDRAWN"] },
];

function renderCounters(applications) {
  statCards.innerHTML = COUNTER_GROUPS.map(({ label, icon, tone, statuses }) => {
    const value = applications.filter((row) => statuses.includes(UI.normalizeStatus(row.status))).length;
    return `
    <div class="col-6 col-md-4 col-xl-2">
      <div class="card stat-card h-100">
        <div class="card-body">
          <span class="stat-icon status-${tone}" aria-hidden="true"><i class="bi ${icon}"></i></span>
          <div>
            <div class="stat-value">${value}</div>
            <div class="stat-label">${UI.escape(label)}</div>
          </div>
        </div>
      </div>
    </div>`;
  }).join("");
  document.getElementById("requests-total").textContent =
    applications.length === 1 ? "1 request in total" : `${applications.length} requests in total`;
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
