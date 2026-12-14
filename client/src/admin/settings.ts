import type { Settings } from "../api/types";

/** Saves the given settings and leaves all others as they are; returns them as the server stored them. */
export type SaveSettings = (changes: Partial<Settings>) => Promise<Settings>;
