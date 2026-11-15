/*
 * Sign-in state and page protection.
 * This check only improves the experience: a user could bypass it in the browser.
 * The real protection is on the server, where the API checks the token and role.
 */

const Auth = (() => {
  const FACTORY_ROLE = "FACTORY";

  function logout() {
    TokenStore.clear();
    window.location.href = "/login";
  }

  /** Signs in, then keeps the token only if the account is a factory. */
  async function signIn(email, password) {
    const { access_token: token } = await API.login(email, password);
    TokenStore.set(token);
    const user = await API.getMe();
    if (user.role !== FACTORY_ROLE) {
      TokenStore.clear();
      throw new ApiError(403, "This space is reserved for factory accounts.");
    }
    return user;
  }

  function setUpShell(user) {
    document.getElementById("header-user-name").textContent = user.name;
    document.getElementById("logout-button").addEventListener("click", logout);
  }

  /** The user could not be confirmed: show the reason instead of an empty page. */
  function showBlockingError(message) {
    document.getElementById("logout-button").addEventListener("click", logout);
    document.getElementById("page-content").hidden = true;
    document.body.classList.add("is-ready");
    UI.showError(document.getElementById("page-alert"), message, () => window.location.reload());
  }

  /**
   * Runs at the top of every protected page. The page stays hidden until the
   * user is confirmed, then loadPage(user) fills it.
   */
  async function protectPage(loadPage) {
    if (!TokenStore.get()) {
      window.location.href = "/login";
      return;
    }

    let user;
    try {
      user = await API.getMe();
    } catch (error) {
      if (error.status === 401) return; // api.js is already redirecting to /login
      showBlockingError(error.message);
      return;
    }

    if (user.role !== FACTORY_ROLE) {
      TokenStore.clear();
      window.location.href = "/login?reason=forbidden";
      return;
    }

    setUpShell(user);
    document.body.classList.add("is-ready");
    loadPage(user);
  }

  return { signIn, logout, protectPage };
})();
