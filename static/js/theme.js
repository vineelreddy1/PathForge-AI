/**
 * Centralized Theme Manager for AI-Powered Learning Path Generator
 * Handles Dark/Light switching, localStorage persistence, system preference detection,
 * cross-tab synchronization, and toggle button state updates.
 */

(function () {
  const THEME_STORAGE_KEY = 'app-theme';

  /**
   * Determine preferred theme:
   * 1. Saved preference in localStorage
   * 2. System preference (prefers-color-scheme: dark)
   * 3. Fallback to 'dark'
   */
  function getPreferredTheme() {
    try {
      const savedTheme = localStorage.getItem(THEME_STORAGE_KEY);
      if (savedTheme === 'light' || savedTheme === 'dark') {
        return savedTheme;
      }
    } catch (e) {
      console.warn('localStorage access failed:', e);
    }

    if (window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches) {
      return 'dark';
    }
    // Default to dark mode to preserve original design identity
    return 'dark';
  }

  /**
   * Apply theme to the document and update all toggle buttons
   */
  function applyTheme(theme) {
    const root = document.documentElement;
    root.setAttribute('data-theme', theme);

    // Update all theme toggle buttons across the DOM
    const toggles = document.querySelectorAll('.theme-toggle, [data-theme-toggle]');
    toggles.forEach((btn) => {
      const iconEl = btn.querySelector('.theme-toggle-icon');
      const textEl = btn.querySelector('.theme-toggle-text');

      if (theme === 'dark') {
        // Currently Dark mode -> button allows switching to Light mode
        if (iconEl) iconEl.textContent = '☀️';
        if (textEl) textEl.textContent = 'Light';
        btn.setAttribute('aria-label', 'Switch to light mode');
        btn.setAttribute('title', 'Switch to light mode');
        btn.setAttribute('data-current-theme', 'dark');
      } else {
        // Currently Light mode -> button allows switching to Dark mode
        if (iconEl) iconEl.textContent = '🌙';
        if (textEl) textEl.textContent = 'Dark';
        btn.setAttribute('aria-label', 'Switch to dark mode');
        btn.setAttribute('title', 'Switch to dark mode');
        btn.setAttribute('data-current-theme', 'light');
      }
    });

    // Dispatch an event for any components that need to respond
    window.dispatchEvent(new CustomEvent('themechange', { detail: { theme } }));
  }

  /**
   * Toggle between dark and light themes
   */
  function toggleTheme() {
    const currentTheme = document.documentElement.getAttribute('data-theme') || getPreferredTheme();
    const nextTheme = currentTheme === 'dark' ? 'light' : 'dark';

    try {
      localStorage.setItem(THEME_STORAGE_KEY, nextTheme);
    } catch (e) {
      console.warn('localStorage save failed:', e);
    }

    applyTheme(nextTheme);
  }

  // Expose toggleTheme globally for inline onclick handlers
  window.toggleTheme = toggleTheme;

  // Initial theme application
  const initialTheme = getPreferredTheme();
  applyTheme(initialTheme);

  // Initialize toggle buttons when DOM is loaded
  function initToggleButtons() {
    applyTheme(document.documentElement.getAttribute('data-theme') || getPreferredTheme());

    const toggles = document.querySelectorAll('.theme-toggle, [data-theme-toggle]');
    toggles.forEach((btn) => {
      // Remove any existing click listener to avoid duplicates
      btn.removeEventListener('click', toggleTheme);
      btn.addEventListener('click', toggleTheme);
    });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initToggleButtons);
  } else {
    initToggleButtons();
  }

  // Cross-tab synchronization
  window.addEventListener('storage', (event) => {
    if (event.key === THEME_STORAGE_KEY && event.newValue) {
      if (event.newValue === 'light' || event.newValue === 'dark') {
        applyTheme(event.newValue);
      }
    }
  });

  // Listen to OS system theme changes if user hasn't explicitly set a preference
  if (window.matchMedia) {
    window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', (e) => {
      try {
        if (!localStorage.getItem(THEME_STORAGE_KEY)) {
          applyTheme(e.matches ? 'dark' : 'light');
        }
      } catch (err) {}
    });
  }
})();
