import type { CSSProperties } from "react";

/** Background and text colour of each chain, close to what its shops look like and readable on each other. */
const COLOURS: Record<string, [string, string]> = {
  billa: ["#ffe000", "#a3000b"],
  "billa-plus": ["#c8000f", "#ffffff"],
  spar: ["#00733a", "#ffffff"],
  hofer: ["#0a3f87", "#ffffff"],
  lidl: ["#0050aa", "#fff04a"],
  penny: ["#b80f17", "#ffd400"],
  mpreis: ["#2b2f36", "#ffffff"],
  tundg: ["#0b5f80", "#ffffff"],
  mueller: ["#f28a1c", "#231200"],
  bipa: ["#cf0a6c", "#ffffff"],
  dm: ["#2c2b7c", "#ffffff"],
  gurkerl: ["#8cc63f", "#14260a"],
  adeg: ["#006b3c", "#ffe14d"],
  nahundfrisch: ["#b3261e", "#ffffff"],
  unimarkt: ["#c9430a", "#ffffff"],
  metro: ["#003b7e", "#ffe500"],
  norma: ["#c44a00", "#ffffff"],
  sutterluety: ["#5b7a1f", "#ffffff"],
};

/** The chain's colours as CSS variables; a chain without its own gets the neutral ones of the theme. */
export function chainStyle(chain: string): CSSProperties | undefined {
  const colours = COLOURS[chain];
  return colours && ({ "--chain": colours[0], "--chain-text": colours[1] } as CSSProperties);
}
