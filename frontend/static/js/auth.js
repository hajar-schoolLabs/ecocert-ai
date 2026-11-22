/*
 * Sign-in state and page protection.
 * This check only improves the experience: a user could bypass it in the browser.
 * The real protection is on the server, where the API checks the token and role.
 */

const Auth = (() => {
  const ADMIN_ROLE = "ADMIN";
  const FACTORY_ROLE = "FACTORY";
  const ROLE_HOME = {
    [ADMIN_ROLE]: "/admin/dashboard",
    [FACTORY_ROLE]: "/factory/dashboard",
  };

  function logout() {
    TokenStore.clear();
    window.location.href = "/login";
  }

  /** Signs in, then keeps the token only for a supported application role. */
  async function signIn(email, password) {
    const { access_token: token } = await API.login(email, password);
    TokenStore.set(token);
    const user = await API.getMe();
    if (!ROLE_HOME[user.role]) {
      TokenStore.clear();
      throw new ApiError(403, "This account cannot access the application.");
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
  async function protectPage(loadPage, requiredRole) {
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

    if (user.role !== requiredRole) {
      const destination = ROLE_HOME[user.role];
      if (destination) {
        window.location.href = destination;
      } else {
        TokenStore.clear();
        window.location.href = "/login?reason=forbidden";
      }
      return;
    }

    setUpShell(user);
    document.body.classList.add("is-ready");
    loadPage(user);
  }

  /**
   * For the sign-in pages: a user who is still signed in goes straight to their space,
   * so coming back from the public site never asks for the password again.
   * An expired token is cleared by api.js, and the sign-in form stays.
   */
  async function redirectIfSignedIn() {
    if (!TokenStore.get()) return false;
    try {
      const user = await API.getMe();
      const destination = ROLE_HOME[user.role];
      if (destination) {
        window.location.replace(destination);
        return true;
      }
    } catch {
      // Server unreachable or token refused: the user signs in normally
    }
    return false;
  }

  return {
    signIn,
    logout,
    redirectIfSignedIn,
    protectPage: (loadPage) => protectPage(loadPage, FACTORY_ROLE),
    protectAdminPage: (loadPage) => protectPage(loadPage, ADMIN_ROLE),
  };
})();
