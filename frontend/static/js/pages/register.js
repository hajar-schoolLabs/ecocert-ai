/* Registration page: creates the user account and its factory in one request. */

const registerForm = document.getElementById("register-form");
const registerButton = document.getElementById("register-button");
const passwordInput = document.getElementById("password");
const confirmInput = document.getElementById("confirm_password");

document.getElementById("sector").insertAdjacentHTML(
  "beforeend",
  UI.SECTORS.map((sector) => `<option value="${sector}">${sector}</option>`).join(""),
);

function checkPasswordsMatch() {
  const matches = passwordInput.value === confirmInput.value;
  confirmInput.setCustomValidity(matches ? "" : "The passwords do not match.");
}

passwordInput.addEventListener("input", checkPasswordsMatch);
confirmInput.addEventListener("input", checkPasswordsMatch);

registerForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  checkPasswordsMatch();
  registerForm.classList.add("was-validated");
  if (!registerForm.checkValidity()) return;

  const values = UI.readForm(registerForm);
  const account = {
    name: values.name,
    email: values.email,
    password: passwordInput.value, // not trimmed: spaces can be part of a password
    factory: {
      name: values.factory_name,
      sector: values.sector,
      country: values.country,
      address: values.address,
      technical_contact: values.technical_contact,
      phone: values.phone,
    },
  };

  UI.setBusy(registerButton, true);
  try {
    await API.register(account);
    window.location.href = "/login?reason=registered";
  } catch (error) {
    UI.showAlert(error.message);
    UI.setBusy(registerButton, false);
  }
});
