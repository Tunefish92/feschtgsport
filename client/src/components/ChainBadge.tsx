import { chainStyle } from "../lib/chains";

/** A chain's name on its own colours. */
export function ChainBadge({ chain, name }: { chain: string; name: string }) {
  return (
    <span className="chain" style={chainStyle(chain)}>
      {name}
    </span>
  );
}
