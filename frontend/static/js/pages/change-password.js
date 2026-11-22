/*
 * Change password, for admins and factories. The server checks everything again:
 * the current password, and for admins the strong password rule.
 */
const ChangePasswordPage = (() => {
  const form = document.getElementById("password-form");
  const button = document.getElementById("password-button");
  const current = document.getElementById("current-password");
  const fresh = document.getElementById("new-password");
  const confirm = document.getElementById("confirm-password");
  const strongRequired = Boolean(form.closest("[data-strong-password]"));

  // Same rule as the server (auth_service.admin_password_problem), to help before sending
  function isStrong(value) {
    return value.length >= 12 && /[A-Z]/.test(value) && /[a-z]/.test(value)
      && /\d/.test(value) && /[^A-Za-z0-9\s]/.test(value);
  }

  function checkFields() {
    fresh.setCustomValidity(strongRequired && fresh.value && !isStrong(fresh.value) ? "weak" : "");
    confirm.setCustomValidity(confirm.value && confirm.value !== fresh.value ? "mismatch" : "");
  }

  async function submit(event) {
    event.preventDefault();
    checkFields();
    form.classList.add("was-validated");
    if (!form.checkValidity()) return;

    UI.setBusy(button, true);
    try {
      // Read the inputs directly: UI.readForm trims spaces, which can be part of a password
      const { detail } = await API.changePassword(current.value, fresh.value);
      form.reset();
      form.classList.remove("was-validated");
      UI.showAlert(detail, "success");
    } catch (error) {
      UI.showAlert(error.message);
    } finally {
      UI.setBusy(button, false);
    }
  }

  function load() {
    fresh.addEventListener("input", checkFields);
    confirm.addEventListener("input", checkFields);
    form.addEventListener("submit", submit);
    current.focus();
  }

  return { load };
})();
