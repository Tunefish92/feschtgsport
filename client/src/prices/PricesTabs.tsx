import { Icon } from "../components/Icon";
import { Link } from "../components/Link";

/** Switches between searching articles and comparing the basket. */
export function PricesTabs({ active }: { active: "artikel" | "warenkorb" }) {
  return (
    <nav className="chips prices-tabs" aria-label="Preise">
      <Link className="chip" href="/preise" aria-current={active === "artikel" ? "page" : undefined}>
        <Icon name="tag" /> Artikel
      </Link>
      <Link className="chip" href="/warenkorb" aria-current={active === "warenkorb" ? "page" : undefined}>
        <Icon name="basket" /> Warenkorb
      </Link>
    </nav>
  );
}
