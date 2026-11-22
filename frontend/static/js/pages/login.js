/* Sign-in page: validates the form, signs in, opens the dashboard. */

const REASON_MESSAGES = {
  expired: { text: "Your session has expired. Please sign in again.", tone: "warning" },
  forbidden: { text: "Your account cannot access that space.", tone: "danger" },
  registered: { text: "Your account has been created. You can now sign in.", tone: "success" },
  password_reset: { text: "Your password has been changed. You can now sign in.", tone: "success" },
};

// Already signed in (for example coming back from the public site): open the dashboard
Auth.redirectIfSignedIn();

const reason = new URLSearchParams(window.location.search).get("reason");
if (REASON_MESSAGES[reason]) {
  UI.showAlert(REASON_MESSAGES[reason].text, REASON_MESSAGES[reason].tone);
}

const loginForm = document.getElementById("login-form");
const loginButton = document.getElementById("login-button");

loginForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  loginForm.classList.add("was-validated");
  if (!loginForm.checkValidity()) return;

  const { email, password } = UI.readForm(loginForm);
  UI.setBusy(loginButton, true);
  try {
    const user = await Auth.signIn(email, password);
    window.location.href = user.role === "ADMIN" ? "/admin/dashboard" : "/factory/dashboard";
  } catch (error) {
    UI.showAlert(error.message);
    UI.setBusy(loginButton, false);
  }
});
