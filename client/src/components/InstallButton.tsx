import { useState } from "react";
import { install, isIos, isPhone, useInstall } from "../lib/install";
import { Icon } from "./Icon";
import { Modal } from "./Modal";

/**
 * The "App" button in the header. Uses the browser's own install dialog wherever there is one: in
 * Chrome and Samsung Internet that makes a real app, in Brave, Edge, Opera and co. a full-screen
 * app on the home screen, both fine for Feschtgsport, which takes no shares from other apps.
 * Without such a dialog, and always on iPhone, it explains the few taps; over plain http on Android
 * it says that only the https address installs the app. Hidden once the page runs as an installed
 * app, and on computers whose browser can't install it.
 */
export function InstallButton() {
  const { prompt, installed } = useInstall();
  const [help, setHelp] = useState(false);
  // Over plain http (the address at home) Android can only make a shortcut, whatever the browser.
  const secure = window.isSecureContext;

  if (installed || (!prompt && !isPhone())) {
    return null;
  }

  /** The browser's install dialog, or the instructions where the browser offers none. */
  async function open() {
    if (prompt) {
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
            <button type="button" className="button button-main" onClick={() => setHelp(false)}>
              Verstanden
            </button>
          }
        >
          {!secure && !isIos() && (
            <p className="problem">
              Über diese Adresse (http) kann der Browser nur eine Verknüpfung anlegen. Als richtige App installieren
              geht nur über die sichere Adresse mit https.
            </p>
          )}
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
            secure && (
              <ol className="install-steps">
                <li>Öffne das Menü des Browsers (⋮ oben oder unten rechts).</li>
                <li>
                  Tippe auf „App installieren“ oder „Zum Startbildschirm hinzufügen“. Fragt der Browser danach, wähle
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
