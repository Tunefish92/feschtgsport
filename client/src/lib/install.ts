import { useSyncExternalStore } from "react";

/** Chrome's install prompt event (not in TypeScript's DOM types). */
export interface InstallPromptEvent extends Event {
  prompt: () => Promise<void>;
  userChoice: Promise<{ outcome: "accepted" | "dismissed" }>;
}

/** What the page knows about installing itself as an app. */
export interface InstallState {
  /** The browser's saved install prompt (Android Chrome, Edge, desktop Chrome), if it offered one. */
  prompt: InstallPromptEvent | null;
  /** True when the page runs as an installed app (home screen or desktop window). */
  installed: boolean;
}

/** True when the page runs as an installed web app. */
export function runsInstalled(): boolean {
  const iosStandalone = (navigator as Navigator & { standalone?: boolean }).standalone === true;
  return iosStandalone || window.matchMedia?.("(display-mode: standalone)").matches === true;
}

let state: InstallState = { prompt: null, installed: runsInstalled() };
const listeners = new Set<() => void>();

/** Replaces the state and tells every component that shows it. */
function update(next: Partial<InstallState>): void {
  state = { ...state, ...next };
  listeners.forEach((listener) => listener());
}

// The browser offers installing only once per page load: the event is kept for the button.
window.addEventListener("beforeinstallprompt", (event) => {
  event.preventDefault();
  update({ prompt: event as InstallPromptEvent });
});
window.addEventListener("appinstalled", () => update({ installed: true, prompt: null }));

/** The install state, kept current. */
export function useInstall(): InstallState {
  return useSyncExternalStore(
    (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    () => state,
  );
}

/** Shows the browser's own install dialog; true when the app was installed. */
export async function install(): Promise<boolean> {
  const prompt = state.prompt;
  if (!prompt) {
    return false;
  }
  await prompt.prompt();
  const choice = await prompt.userChoice;
  if (choice.outcome === "accepted") {
    update({ installed: true, prompt: null });
    return true;
  }
  return false;
}

/** True on iPhone and iPad (also iPadOS, which reports itself as a Mac with touch). */
export function isIos(): boolean {
  return (
    /iphone|ipad|ipod/i.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1)
  );
}

/** True on a phone or tablet, where the app belongs on the home screen. */
export function isPhone(): boolean {
  return isIos() || /Android|Mobi/i.test(navigator.userAgent);
}

/**
 * The Android browser in use when it can only put a shortcut on the home screen, or null.
 * Only Chrome (and Samsung Internet on Samsung phones) installs a web app as a real Android app
 * (a WebAPK, made by Google's Play services) that is listed among the apps. Brave, Edge, Firefox,
 * Opera and DuckDuckGo put a full-screen shortcut on the home screen that the app list never shows.
 */
export function shortcutOnlyBrowser(): string | null {
  const agent = navigator.userAgent;
  if (!/Android/i.test(agent)) {
    return null;
  }
  // Brave hides itself in the user agent but adds navigator.brave.
  if ("brave" in navigator) {
    return "Brave";
  }
  if (/EdgA\//.test(agent)) {
    return "Edge";
  }
  if (/Firefox\//.test(agent)) {
    return "Firefox";
  }
  if (/OPR\//.test(agent)) {
    return "Opera";
  }
  if (/DuckDuckGo\//.test(agent)) {
    return "DuckDuckGo";
  }
  return null;
}

/**
 * An Android intent link that opens the current page in Chrome, or the Chrome page in the Play
 * Store when Chrome isn't installed. Only works from a tap on a link.
 */
export function openInChromeLink(): string {
  const { host, pathname } = window.location;
  const fallback = encodeURIComponent("https://play.google.com/store/apps/details?id=com.android.chrome");
  return `intent://${host}${pathname}#Intent;scheme=https;package=com.android.chrome;S.browser_fallback_url=${fallback};end`;
}
