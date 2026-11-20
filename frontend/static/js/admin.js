Auth.protectAdminPage(() => {
  if (window.AdminPage) window.AdminPage.load();
});
