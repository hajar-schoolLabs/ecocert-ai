/*
 * Public site: if the visitor is still signed in, the "Sign in" button becomes
 * "My space" and opens their dashboard, so they never type their password again.
 * The token is the one saved by the application (localStorage "ecocert_token").
 * Nothing changes for visitors who are not signed in.
 */
(() => {
  const link = document.getElementById("session-link");
  const token = localStorage.getItem("ecocert_token");
  if (!link || !token) return;

  const ROLE_HOME = { ADMIN: "/admin/dashboard", FACTORY: "/factory/dashboard" };
  const apiUrl = link.dataset.apiUrl || "http://localhost:8000";

  fetch(`${apiUrl}/api/auth/me`, { headers: { Authorization: `Bearer ${token}` } })
    .then((response) => {
      if (response.status === 401) localStorage.removeItem("ecocert_token"); // expired session
      return response.ok ? response.json() : null;
    })
    .then((user) => {
      const destination = user && ROLE_HOME[user.role];
      if (!destination) return;
      link.href = destination;
      link.textContent = "My space";
      link.title = `Signed in as ${user.name}`;
    })
    .catch(() => {
      // API unreachable: keep the "Sign in" button
    });
})();
