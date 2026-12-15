import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { InstallButton } from "./InstallButton";

const chromeOnAndroid = "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 Chrome/131.0 Mobile Safari/537.36";

/** Pretends to be an Android phone, reached over https or plain http; `brave` adds Brave's marker. */
function androidPhone(secure: boolean, brave = false) {
  vi.spyOn(navigator, "userAgent", "get").mockReturnValue(chromeOnAndroid);
  vi.stubGlobal("isSecureContext", secure);
  if (brave) {
    Object.defineProperty(navigator, "brave", { value: {}, configurable: true });
  }
}

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  Reflect.deleteProperty(navigator, "brave");
});

test("over plain http Android is told that only the https address installs the app", () => {
  androidPhone(false);
  render(<InstallButton />);
  fireEvent.click(screen.getByRole("button", { name: /App/ }));
  expect(screen.getByText(/nur über die sichere Adresse mit https/)).toBeTruthy();
  expect(screen.queryByText(/„App installieren“/)).toBeNull();
});

test("over https a browser without install dialog gets the menu steps, Brave included", () => {
  androidPhone(true, true);
  render(<InstallButton />);
  fireEvent.click(screen.getByRole("button", { name: /App/ }));
  expect(screen.getByText(/„App installieren“ oder „Zum Startbildschirm hinzufügen“/)).toBeTruthy();
  expect(screen.queryByText(/nur eine Verknüpfung/)).toBeNull();
  expect(screen.queryByText(/https/)).toBeNull();
});

test("where the browser offers its install dialog, App opens it straight away, also in Brave", async () => {
  androidPhone(true, true);
  const event = Object.assign(new Event("beforeinstallprompt"), {
    prompt: vi.fn(() => Promise.resolve()),
    userChoice: Promise.resolve({ outcome: "accepted" as const }),
  });
  render(<InstallButton />);
  act(() => {
    window.dispatchEvent(event);
  });
  await act(async () => {
    fireEvent.click(screen.getByRole("button", { name: /App/ }));
  });
  expect(event.prompt).toHaveBeenCalledOnce();
  expect(screen.queryByRole("dialog")).toBeNull();
  // installed: the button is gone
  expect(screen.queryByRole("button", { name: /App/ })).toBeNull();
});
