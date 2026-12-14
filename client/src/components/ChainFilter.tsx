import type { ChainCount } from "../api/types";
import { chainStyle } from "../lib/chains";
import { count } from "../lib/format";

interface Props {
  chains: ChainCount[];
  value: string;
  onChange: (chain: string) => void;
}

/** One button per chain. The chosen chain stays visible even when it has no results. */
export function ChainFilter({ chains, value, onChange }: Props) {
  const total = chains.reduce((sum, entry) => sum + entry.count, 0);
  const entries = [{ chain: "", name: "Alle", count: total }, ...chains];
  if (value && !chains.some((entry) => entry.chain === value)) {
    entries.push({ chain: value, name: value, count: 0 });
  }
  return (
    <div className="chips" role="group" aria-label="Nach Kette filtern">
      {entries.map((entry) => (
        <button
          key={entry.chain}
          type="button"
          className="chip"
          aria-pressed={value === entry.chain}
          onClick={() => onChange(entry.chain)}
        >
          {entry.chain && <span className="chain-dot" style={chainStyle(entry.chain)} />}
          {entry.name} <span className="chip-count">{count(entry.count)}</span>
        </button>
      ))}
    </div>
  );
}
