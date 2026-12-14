import { Icon } from "./Icon";
import { Link } from "./Link";

const VIEWS = [
  { href: "/", name: "Flugblätter", paths: ["", "flugblatt"] },
  { href: "/aktionen", name: "Aktionen", paths: ["aktionen"] },
  { href: "/preise", name: "Preise", paths: ["preise"] },
  { href: "/verwaltung", name: "Verwaltung", paths: ["verwaltung"] },
];

/** Switches between light and dark and remembers the choice on this device. */
function toggleTheme() {
  const root = document.documentElement;
  const dark = root.dataset.theme
    ? root.dataset.theme === "dark"
    : window.matchMedia("(prefers-color-scheme: dark)").matches;
  root.dataset.theme = dark ? "light" : "dark";
  try {
    localStorage.setItem("feschtgsport-theme", root.dataset.theme);
  } catch {
    // storage is blocked: the choice lasts until the page is closed
  }
}

/** Name, main navigation and the theme button. `active` is the first part of the address. */
export function Header({ active }: { active: string }) {
  return (
    <header className="top">
      <Link className="wordmark" href="/" aria-label="Feschtgsport, Startseite">
        Feschtgsport
      </Link>
      <nav className="views" aria-label="Hauptnavigation">
        {VIEWS.map((view) => (
          <Link key={view.href} href={view.href} aria-current={view.paths.includes(active) ? "page" : undefined}>
            {view.name}
          </Link>
        ))}
      </nav>
      <button type="button" className="icon-button theme" aria-label="Hell oder dunkel" onClick={toggleTheme}>
        <Icon name="theme" />
      </button>
    </header>
  );
}
