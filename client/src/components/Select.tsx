import type { ReactNode } from "react";

interface Props {
  value: string;
  onChange: (value: string) => void;
  children: ReactNode;
  /** The visible name, when no label element surrounds the dropdown. */
  label?: string;
  disabled?: boolean;
}

/**
 * A dropdown in the page's look. It stays the browser's own select, so keys, screen readers and the
 * phone's picker work as usual; where the browser lets a page style the list (Chrome, Edge), the list
 * opens as a card in the same look (see `.select` in base.css).
 */
export function Select({ value, onChange, children, label, disabled }: Props) {
  return (
    <span className="select">
      <select value={value} aria-label={label} disabled={disabled} onChange={(event) => onChange(event.target.value)}>
        {children}
      </select>
    </span>
  );
}
