import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { InstallButton } from "./InstallButton";

const chromeOnAndroid = "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 Chrome/131.0 Mobile Safari/537.36";

/** Pretends to be Chrome on an Android phone, reached over https or plain http. */
function androidPhone(secure: boolean) {
  vi.spyOn(navigator, "userAgent", "get").mockReturnValue(chromeOnAndroid);
  vi.stubGlobal("isSecureContext", secure);
}

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

test("over plain http Android is told that only the https address installs the app", () => {
  androidPhone(false);
  render(<InstallButton />);
  fireEvent.click(screen.getByRole("button", { name: /App/ }));
  expect(screen.getByText(/nur über die sichere Adresse mit https/)).toBeTruthy();
  expect(screen.queryByText(/Tippe auf „App installieren“/)).toBeNull();
});

test("over https Android gets the steps to install the app", () => {
  androidPhone(true);
  render(<InstallButton />);
  fireEvent.click(screen.getByRole("button", { name: /App/ }));
  expect(screen.getByText(/Tippe auf „App installieren“/)).toBeTruthy();
  expect(screen.queryByText(/nur über die sichere Adresse mit https/)).toBeNull();
});
