/* Forgot password: asks the server to email a reset link. */

const forgotForm = document.getElementById("forgot-form");
const forgotButton = document.getElementById("forgot-button");

forgotForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  forgotForm.classList.add("was-validated");
  if (!forgotForm.checkValidity()) return;

  const { email } = UI.readForm(forgotForm);
  UI.setBusy(forgotButton, true);
  try {
    const { detail } = await API.forgotPassword(email);
    // The server gives the same answer for every email, so the page does too
    document.getElementById("forgot-done-message").textContent = detail;
    forgotForm.hidden = true;
    document.getElementById("forgot-done").hidden = false;
  } catch (error) {
    UI.showAlert(error.message);
    UI.setBusy(forgotButton, false);
  }
});
