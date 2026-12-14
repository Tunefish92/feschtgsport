// Runs before the first paint, so a chosen theme never flashes the other one.
try {
  const theme = localStorage.getItem("feschtgsport-theme");
  if (theme === "light" || theme === "dark") {
    document.documentElement.dataset.theme = theme;
  }
} catch {
  // storage is blocked: the system's theme applies
}
