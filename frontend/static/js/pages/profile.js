/* Factory profile: shows the factory information and saves changes. */

const profileForm = document.getElementById("profile-form");
const profileState = document.getElementById("profile-state");
const saveButton = document.getElementById("save-button");
const EDITABLE_FIELDS = ["name", "sector", "country", "address", "technical_contact", "phone"];

function fillForm(factory, user) {
  // Keeps a value saved earlier even if it is not in the current sector list.
  const sectors = [...new Set([...UI.SECTORS, factory.sector])];
  document.getElementById("sector").innerHTML = sectors
    .map((sector) => `<option value="${UI.escape(sector)}">${UI.escape(sector)}</option>`)
    .join("");

  EDITABLE_FIELDS.forEach((field) => {
    profileForm.elements[field].value = factory[field] ?? "";
  });
  document.getElementById("account_email").value = user.email;
}

async function loadProfile(user) {
  profileForm.hidden = true;
  UI.showLoading(profileState);
  try {
    fillForm(await API.getMyFactory(), user);
    profileState.innerHTML = "";
    profileForm.hidden = false;
  } catch (error) {
    UI.showError(profileState, error.message, () => loadProfile(user));
  }
}

profileForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  profileForm.classList.add("was-validated");
  if (!profileForm.checkValidity()) return;

  UI.setBusy(saveButton, true);
  try {
    await API.updateMyFactory(UI.readForm(profileForm));
    UI.showAlert("Your changes have been saved.", "success");
  } catch (error) {
    UI.showAlert(error.message);
  } finally {
    UI.setBusy(saveButton, false);
  }
});

Auth.protectPage(loadProfile);
