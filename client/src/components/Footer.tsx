import { atHome } from "../lib/network";

/** Where the numbers come from, and the links few people need. The API description only opens at home. */
export function Footer() {
  return (
    <footer className="footer">
      <div>
        <p>Preise aus den Shops und Apps der Ketten, ohne Gewähr. Im Geschäft kann es anders stehen.</p>
        <nav aria-label="Weitere Seiten">
          {atHome() && <a href="/api/docs">API</a>}
          <a href="/licenses.txt">Lizenzen</a>
          <a href="https://github.com/Tunefish92/feschtgsport" target="_blank" rel="noreferrer">
            GitHub
          </a>
        </nav>
      </div>
    </footer>
  );
}
