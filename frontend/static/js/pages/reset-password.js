/* Reset password: reads the token from the emailed link and sets the new password. */

const resetToken = new URLSearchParams(window.location.search).get("token");
// Take the token out of the address bar, so it does not stay in the browser history
if (resetToken) window.history.replaceState(null, "", window.location.pathname);

const resetForm = document.getElementById("reset-form");
const resetButton = document.getElementById("reset-button");
const passwordInput = document.getElementById("password");
const confirmInput = document.getElementById("password-confirm");

if (!resetToken) {
  resetForm.hidden = true;
  UI.showAlert("This reset link is not complete. Please ask for a new one.");
}

// The confirmation must match the password
function checkConfirmation() {
  confirmInput.setCustomValidity(
    confirmInput.value && confirmInput.value !== passwordInput.value ? "mismatch" : "",
  );
}
passwordInput.addEventListener("input", checkConfirmation);
confirmInput.addEventListener("input", checkConfirmation);

resetForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  checkConfirmation();
  resetForm.classList.add("was-validated");
  if (!resetForm.checkValidity()) return;

  UI.setBusy(resetButton, true);
  try {
    await API.resetPassword(resetToken, passwordInput.value);
    window.location.href = "/login?reason=password_reset";
  } catch (error) {
    UI.showAlert(error.message);
    UI.setBusy(resetButton, false);
  }
});
