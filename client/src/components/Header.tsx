import { useEffect, useState } from "react";
import { Icon, type IconName } from "./Icon";
import { InstallButton } from "./InstallButton";
import { Link } from "./Link";

const VIEWS: { href: string; name: string; icon: IconName; paths: string[] }[] = [
  { href: "/", name: "Start", icon: "home", paths: [""] },
  { href: "/flugblaetter", name: "Flugblätter", icon: "leaflet", paths: ["flugblaetter", "flugblatt"] },
  { href: "/aktionen", name: "Aktionen", icon: "percent", paths: ["aktionen"] },
  { href: "/preise", name: "Preise", icon: "tag", paths: ["preise", "warenkorb"] },
  { href: "/verwaltung", name: "Verwaltung", icon: "settings", paths: ["verwaltung"] },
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

/** Whether the page is scrolled down, so the header needs a ground of its own. */
function useScrolled(): boolean {
  const [scrolled, setScrolled] = useState(false);
  useEffect(() => {
    const look = () => setScrolled(window.scrollY > 12);
    look();
    window.addEventListener("scroll", look, { passive: true });
    return () => window.removeEventListener("scroll", look);
  }, []);
  return scrolled;
}

/** Name, main navigation, the app button and the theme button. `active` is the first part of the address. */
export function Header({ active }: { active: string }) {
  const scrolled = useScrolled();
  return (
    <header className={scrolled ? "nav nav-solid" : "nav"}>
      <Link className="brand" href="/" aria-label="Feschtgsport, Startseite">
        <img src="/favicon.svg" alt="" width={36} height={36} />
        <span>
          <strong>Feschtgsport</strong>
          <small>Preise im Blick</small>
        </span>
      </Link>
      <nav className="nav-links" aria-label="Hauptnavigation">
        {VIEWS.map((view) => (
          <Link key={view.href} href={view.href} aria-current={view.paths.includes(active) ? "page" : undefined}>
            <Icon name={view.icon} />
            {view.name}
          </Link>
        ))}
      </nav>
      <div className="nav-tools">
        <InstallButton />
        <button type="button" className="icon-button theme" aria-label="Hell oder dunkel" onClick={toggleTheme}>
          <Icon name="moon" />
          <Icon name="sun" />
        </button>
      </div>
    </header>
  );
}
