/*
 * Admin dashboard: statistics of the platform (GET /api/admin/stats, admin only).
 * Counters, requests per month, score ranges, statuses, pollutants most often
 * non-compliant, requests waiting for an analysis and the recent activity.
 */
const dashboard = document.getElementById("admin-dashboard");
const dashboardCharts = [];

const getAdminStats = () => request("/api/admin/stats");

const PALETTE = {
  forest: "#234736",
  green: "#2f7a52",
  sage: "#789e8a",
  orange: "#d08a2e",
  red: "#b4472f",
  gold: "#997857",
  sand: "#e6dcc8",
  brown: "#5e4330",
};

const STATUS_LABELS = {
  PENDING: "Pending",
  PROCESSING: "In progress",
  ANALYSIS_COMPLETED: "To decide",
  ERROR: "Error",
  NEEDS_REVISION: "Corrections",
  CERTIFIED: "Certified",
  CONDITIONALLY_CERTIFIED: "Conditional",
  REJECTED: "Rejected",
  WITHDRAWN: "Withdrawn",
  CANCELLED: "Cancelled",
};
const STATUS_COLORS = {
  PENDING: PALETTE.gold, PROCESSING: PALETTE.sage, ANALYSIS_COMPLETED: PALETTE.forest,
  ERROR: PALETTE.red, NEEDS_REVISION: PALETTE.orange, CERTIFIED: PALETTE.green,
  CONDITIONALLY_CERTIFIED: PALETTE.orange, REJECTED: PALETTE.red,
  WITHDRAWN: "#a8a29a", CANCELLED: "#c9c3ba",
};

function greeting() {
  const hour = new Date().getHours();
  if (hour < 5) return "Good evening";
  if (hour < 12) return "Good morning";
  if (hour < 18) return "Good afternoon";
  return "Good evening";
}

function monthLabel(key) {
  const [year, month] = key.split("-").map(Number);
  return new Date(year, month - 1, 1).toLocaleDateString("en-GB", { month: "short" });
}

function timeAgo(value) {
  const minutes = Math.round((Date.now() - new Date(value).getTime()) / 60000);
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours} h ago`;
  const days = Math.round(hours / 24);
  return days < 30 ? `${days} d ago` : UI.formatDate(value);
}

function shorten(text, max = 110) {
  const value = String(text ?? "");
  return value.length > max ? `${value.slice(0, max - 1).trimEnd()}…` : value;
}

function statusChip(status) {
  const tone = UI.APPLICATION_STATUS[status]?.tone ?? "neutral";
  return `<span class="status-badge status-${tone}">${UI.escape(STATUS_LABELS[status] ?? status)}</span>`;
}

function kpi({ icon, label, value, hint, tone, href }) {
  const tag = href ? "a" : "div";
  return `
    <${tag} class="dash-kpi tone-${tone}" ${href ? `href="${href}"` : ""}>
      <span class="dash-kpi-icon"><i class="bi ${icon}" aria-hidden="true"></i></span>
      <span class="dash-kpi-value">${UI.escape(value)}</span>
      <span class="dash-kpi-label">${UI.escape(label)}</span>
      ${hint ? `<span class="dash-kpi-hint">${UI.escape(hint)}</span>` : ""}
    </${tag}>`;
}

function emptyNote(text) {
  return `<div class="dash-empty"><i class="bi bi-inbox" aria-hidden="true"></i><span>${UI.escape(text)}</span></div>`;
}

function renderHero(stats) {
  const c = stats.counters;
  const actions = [];
  if (c.waiting) actions.push(`<strong>${c.waiting}</strong> request${c.waiting > 1 ? "s" : ""} waiting for an analysis`);
  if (c.to_decide) actions.push(`<strong>${c.to_decide}</strong> report${c.to_decide > 1 ? "s" : ""} waiting for your decision`);
  if (c.in_progress) actions.push(`<strong>${c.in_progress}</strong> analysis running`);
  const name = document.getElementById("header-user-name")?.textContent.trim();
  return `
    <section class="dash-hero">
      <div class="dash-hero-text">
        <span class="dash-eyebrow">${new Date().toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long", year: "numeric" })}</span>
        <h2>${greeting()}${name ? `, ${UI.escape(name)}` : ""}</h2>
        <p>${actions.length ? `You have ${actions.join(", ")}.` : "Everything is up to date: no request is waiting for you."}</p>
        <div class="dash-hero-actions">
          <a class="btn btn-light" href="/admin/requests"><i class="bi bi-folder2-open" aria-hidden="true"></i> Open the requests</a>
          <a class="btn btn-outline-light" href="/admin/standards"><i class="bi bi-journal-text" aria-hidden="true"></i> Standards</a>
        </div>
      </div>
      <div class="dash-hero-score">
        ${UI.scoreRing(stats.scores.average, { caption: "average score" })}
        <span>Best: <strong>${stats.scores.best ?? "-"}</strong></span>
      </div>
    </section>`;
}

function renderKpis(stats) {
  const c = stats.counters;
  const rate = stats.certification_rate;
  return `
    <section class="dash-kpis" aria-label="Key figures">
      ${kpi({ icon: "bi-inboxes", label: "Requests", value: c.requests, hint: "drafts not counted", tone: "neutral", href: "/admin/requests" })}
      ${kpi({ icon: "bi-hourglass-split", label: "Waiting", value: c.waiting, hint: "to analyse", tone: c.waiting ? "warning" : "neutral", href: "/admin/requests" })}
      ${kpi({ icon: "bi-clipboard-check", label: "To decide", value: c.to_decide, hint: "reports ready", tone: c.to_decide ? "warning" : "neutral", href: "/admin/requests" })}
      ${kpi({ icon: "bi-patch-check", label: "Certified factories", value: c.certified_factories, hint: `${c.certified} certification${c.certified === 1 ? "" : "s"}`, tone: "success" })}
      ${kpi({ icon: "bi-percent", label: "Certification rate", value: rate === null ? "-" : `${rate}%`, hint: "of final decisions", tone: rate === null ? "neutral" : rate >= 50 ? "success" : "danger" })}
      ${kpi({ icon: "bi-stopwatch", label: "Analysis time", value: stats.average_analysis_minutes === null ? "-" : `${stats.average_analysis_minutes} min`, hint: `${c.failed_analyses} failed`, tone: c.failed_analyses ? "danger" : "neutral" })}
    </section>`;
}

function renderPollutants(rows) {
  if (!rows.length) return emptyNote("No non-compliant pollutant so far.");
  const max = Math.max(...rows.map((r) => r.count));
  return `<ul class="dash-bars">${rows.map((r) => `
    <li>
      <span class="dash-bar-label">${UI.escape(r.code)}</span>
      <span class="dash-bar-track"><i style="width: ${Math.round((r.count / max) * 100)}%"></i></span>
      <span class="dash-bar-value">${r.count}</span>
    </li>`).join("")}</ul>`;
}

function renderWaiting(rows) {
  if (!rows.length) return emptyNote("No request is waiting.");
  return `<ul class="dash-list">${rows.map((r) => `
    <li>
      <span class="dash-avatar">${UI.escape((r.factory ?? "?").slice(0, 1).toUpperCase())}</span>
      <span class="flex-grow-1">
        <strong>${UI.escape(r.factory)}</strong>
        <span class="d-block small text-secondary">Request #${UI.escape(r.id)} · ${r.submitted_at ? timeAgo(r.submitted_at) : "-"}</span>
      </span>
      ${statusChip(r.status)}
    </li>`).join("")}</ul>
    <a class="dash-link" href="/admin/requests">Select them and launch the analyses <i class="bi bi-arrow-right" aria-hidden="true"></i></a>`;
}

function renderActivity(rows) {
  if (!rows.length) return emptyNote("No activity yet.");
  return `<ol class="dash-timeline">${rows.map((r) => {
    const tone = UI.APPLICATION_STATUS[r.to_status]?.tone ?? "neutral";
    return `
      <li class="tone-${tone === "info" ? "neutral" : tone}">
        <span class="dash-dot" aria-hidden="true"></span>
        <div>
          <p class="mb-0"><strong>${UI.escape(r.factory ?? "A factory")}</strong>
            · ${UI.escape(STATUS_LABELS[r.to_status] ?? r.to_status)}</p>
          <p class="small text-secondary mb-0" title="${UI.escape(r.reason)}">${UI.escape(shorten(r.reason))} · ${timeAgo(r.changed_at)}</p>
        </div>
      </li>`;
  }).join("")}</ol>`;
}

function renderDashboard(stats) {
  const ranges = stats.scores.ranges;
  const analysed = ranges.certified + ranges.conditional + ranges.rejected;
  dashboard.innerHTML = `
    ${renderHero(stats)}
    ${renderKpis(stats)}
    <div class="dash-grid">
      <section class="dash-card dash-span-2">
        <header><h3>Requests per month</h3><span>last 6 months</span></header>
        <div class="dash-chart"><canvas id="chart-months" role="img"
          aria-label="Requests submitted and certifications per month"></canvas></div>
      </section>
      <section class="dash-card">
        <header><h3>Score ranges</h3><span>${analysed} analysed</span></header>
        ${analysed ? `
          <div class="dash-chart dash-chart-donut"><canvas id="chart-scores" role="img"
            aria-label="${ranges.certified} certified range, ${ranges.conditional} conditional, ${ranges.rejected} rejected"></canvas></div>
          <ul class="dash-legend">
            <li><i style="background:${PALETTE.green}"></i> 80 and more <strong>${ranges.certified}</strong></li>
            <li><i style="background:${PALETTE.orange}"></i> 60 to 79 <strong>${ranges.conditional}</strong></li>
            <li><i style="background:${PALETTE.red}"></i> Under 60 <strong>${ranges.rejected}</strong></li>
          </ul>` : emptyNote("No analysis completed yet.")}
      </section>
      <section class="dash-card">
        <header><h3>Requests by status</h3></header>
        ${Object.keys(stats.by_status).length
          ? '<div class="dash-chart"><canvas id="chart-status" role="img" aria-label="Number of requests in each status"></canvas></div>'
          : emptyNote("No request yet.")}
      </section>
      <section class="dash-card">
        <header><h3>Most often non-compliant</h3><span>latest analyses</span></header>
        ${renderPollutants(stats.non_compliant_pollutants)}
      </section>
      <section class="dash-card">
        <header><h3>Waiting for an analysis</h3></header>
        ${renderWaiting(stats.waiting_requests)}
      </section>
      <section class="dash-card dash-span-3">
        <header><h3>Recent activity</h3></header>
        ${renderActivity(stats.recent_activity)}
      </section>
    </div>`;
  renderCharts(stats);
}

function renderCharts(stats) {
  dashboardCharts.splice(0).forEach((chart) => chart.destroy());
  if (typeof Chart === "undefined") return; // CDN not reachable: the numbers stay visible
  Chart.defaults.font.family = '"Poppins", system-ui, sans-serif';
  Chart.defaults.color = PALETTE.brown;

  const months = document.getElementById("chart-months");
  if (months) {
    const context = months.getContext("2d");
    const gradient = context.createLinearGradient(0, 0, 0, 260);
    gradient.addColorStop(0, "rgba(47, 122, 82, 0.9)");
    gradient.addColorStop(1, "rgba(120, 158, 138, 0.35)");
    dashboardCharts.push(new Chart(months, {
      data: {
        labels: stats.per_month.map((m) => monthLabel(m.month)),
        datasets: [
          { type: "bar", label: "Submitted", data: stats.per_month.map((m) => m.submitted),
            backgroundColor: gradient, borderRadius: 8, maxBarThickness: 38 },
          { type: "line", label: "Certified", data: stats.per_month.map((m) => m.certified),
            borderColor: PALETTE.gold, backgroundColor: PALETTE.gold, tension: 0.35,
            pointRadius: 4, pointHoverRadius: 6, borderWidth: 2.5 },
        ],
      },
      options: {
        responsive: true, maintainAspectRatio: false,
        plugins: { legend: { position: "bottom", labels: { usePointStyle: true, boxWidth: 8 } } },
        scales: {
          y: { beginAtZero: true, ticks: { precision: 0 }, grid: { color: "rgba(94, 67, 48, 0.08)" } },
          x: { grid: { display: false } },
        },
      },
    }));
  }

  const scores = document.getElementById("chart-scores");
  if (scores) {
    const r = stats.scores.ranges;
    dashboardCharts.push(new Chart(scores, {
      type: "doughnut",
      data: {
        labels: ["80 and more", "60 to 79", "Under 60"],
        datasets: [{ data: [r.certified, r.conditional, r.rejected],
          backgroundColor: [PALETTE.green, PALETTE.orange, PALETTE.red], borderWidth: 3, borderColor: "#fff",
          hoverOffset: 6 }],
      },
      options: { responsive: true, maintainAspectRatio: false, cutout: "68%", plugins: { legend: { display: false } } },
    }));
  }

  const status = document.getElementById("chart-status");
  if (status) {
    const entries = Object.entries(stats.by_status).sort((a, b) => b[1] - a[1]);
    dashboardCharts.push(new Chart(status, {
      type: "bar",
      data: {
        labels: entries.map(([s]) => STATUS_LABELS[s] ?? s),
        datasets: [{ data: entries.map(([, n]) => n), backgroundColor: entries.map(([s]) => STATUS_COLORS[s] ?? PALETTE.sage),
          borderRadius: 6, maxBarThickness: 22 }],
      },
      options: {
        indexAxis: "y", responsive: true, maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: { x: { beginAtZero: true, ticks: { precision: 0 }, grid: { color: "rgba(94, 67, 48, 0.08)" } },
                  y: { grid: { display: false } } },
      },
    }));
  }
}

async function loadDashboard() {
  UI.showLoading(dashboard, "Loading the statistics…");
  try {
    renderDashboard(await getAdminStats());
  } catch (error) {
    UI.showError(dashboard, error.message, loadDashboard);
  }
}

window.AdminPage = { load: loadDashboard };
