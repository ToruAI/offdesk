// Loaded in <head> before the styles paint: the chosen theme, or the one of the system when nothing was chosen.
try {
  const theme = localStorage.getItem('fde-theme');
  if (theme === 'light' || theme === 'dark') document.documentElement.dataset.theme = theme;
} catch { /* private mode */ }
