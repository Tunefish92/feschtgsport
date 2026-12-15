import { useState } from "react";
import { install, isIos, isPhone, openInChromeLink, shortcutOnlyBrowser, useInstall } from "../lib/install";
import { Icon } from "./Icon";
import { Modal } from "./Modal";

/** Tells Android users of Brave, Firefox and co. that their browser only makes a shortcut, and offers Chrome. */
function ShortcutOnlyHint({ browser }: { browser: string }) {
  return (
    <div className="install-hint">
      <p>
        {browser} legt am Handy nur eine Verknüpfung an, keine richtige App: Feschtgsport öffnet sich dann als Tab mit
        Adressleiste.
      </p>
      <p className="muted">
        In Chrome lässt es sich über ⋮ → „App installieren“ als App installieren. Chrome muss dafür nicht der
        Standardbrowser sein.
      </p>
      <a className="button" href={openInChromeLink()}>
        In Chrome öffnen <Icon name="arrow" />
      </a>
    </div>
  );
}

/**
 * The "App" button in the header. Uses the browser's own install prompt where there is one
 * (Android Chrome, Edge, Samsung, desktop Chrome); otherwise, and always on iPhone, it explains
 * the few taps. In Brave, Firefox and co. on Android it first explains that they only make a
 * shortcut and points to Chrome; over plain http it says that only the https address installs
 * the app. Hidden once the page runs as an installed app, and on computers
 * whose browser can't install it.
 */
export function InstallButton() {
  const { prompt, installed } = useInstall();
  const [help, setHelp] = useState(false);
  const browser = shortcutOnlyBrowser();
  // Over plain http (the address at home) Android can only make a shortcut, whatever the browser.
  const secure = window.isSecureContext;

  if (installed || (!prompt && !isPhone())) {
    return null;
  }

  /** The browser's install dialog, or the instructions (always in shortcut-only browsers). */
  async function open() {
    if (prompt && !browser) {
      await install();
      return;
    }
    setHelp(true);
  }

  return (
    <>
      <button type="button" className="install-button" onClick={() => void open()}>
        <Icon name="download" /> App
      </button>
      {help && (
        <Modal
          title="Feschtgsport als App"
          onClose={() => setHelp(false)}
          footer={
            <>
              {browser && prompt && (
                <button type="button" className="button" onClick={() => void install()}>
                  Trotzdem als Verknüpfung
                </button>
              )}
              <button type="button" className="button button-main" onClick={() => setHelp(false)}>
                Verstanden
              </button>
            </>
          }
        >
          {!secure && !isIos() && (
            <p className="problem">
              Über diese Adresse (http) kann der Browser nur eine Verknüpfung anlegen. Als richtige App installieren
              geht nur über die sichere Adresse mit https.
            </p>
          )}
          {secure && browser && <ShortcutOnlyHint browser={browser} />}
          {isIos() ? (
            <ol className="install-steps">
              <li>
                Tippe in Safari unten auf <Icon name="share" /> „Teilen“.
              </li>
              <li>
                Wähle <Icon name="plus" /> „Zum Home-Bildschirm“.
              </li>
              <li>Tippe auf „Hinzufügen“, fertig.</li>
            </ol>
          ) : (
            secure &&
            !browser && (
              <ol className="install-steps">
                <li>Öffne das Menü des Browsers (⋮ oben rechts).</li>
                <li>
                  Tippe auf „App installieren“. Steht dort nur „Zum Startbildschirm hinzufügen“, wähle danach
                  „Installieren“, nicht „Verknüpfung erstellen“.
                </li>
              </ol>
            )
          )}
          <p className="muted">
            Als App startet Feschtgsport im Vollbild, ohne Adressleiste, direkt vom Startbildschirm. Neue Preise kommen
            von selbst, eine neue Version braucht keine Installation.
          </p>
        </Modal>
      )}
    </>
  );
}
