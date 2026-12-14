import { useState, type ReactNode } from "react";

interface Props {
  src: string | null;
  width: number;
  height: number;
  fallback?: ReactNode;
  eager?: boolean;
}

/** A decorative picture in a fixed box, with something else in its place when it can't be loaded. */
export function Picture({ src, width, height, fallback = null, eager = false }: Props) {
  const [broken, setBroken] = useState<string | null>(null);
  if (!src || broken === src) {
    return fallback;
  }
  return (
    <img
      src={src}
      alt=""
      width={width}
      height={height}
      loading={eager ? "eager" : "lazy"}
      decoding="async"
      referrerPolicy="no-referrer"
      onError={() => setBroken(src)}
    />
  );
}
