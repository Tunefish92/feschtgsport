import { cleanup } from "@testing-library/react";
import { afterEach } from "vitest";
import { forgetAnswers } from "./lib/useApi";

// jsdom has no layout, so nothing ever gets a size
globalThis.ResizeObserver ??= class {
  observe() {}
  unobserve() {}
  disconnect() {}
};

// nor does it scroll
window.scrollTo = () => {};

// jsdom knows <dialog> but not its methods
HTMLDialogElement.prototype.showModal ??= function showModal(this: HTMLDialogElement) {
  this.open = true;
};
HTMLDialogElement.prototype.close ??= function close(this: HTMLDialogElement) {
  this.open = false;
  this.dispatchEvent(new Event("close"));
};

afterEach(() => {
  cleanup();
  forgetAnswers();
  history.replaceState(null, "", "/");
});
