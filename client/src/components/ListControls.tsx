import type { ReactNode } from "react";
import { Icon } from "./Icon";
import { Select } from "./Select";

interface Props {
  query: string;
  onQuery: (text: string) => void;
  placeholder: string;
  sort: string;
  sorts: Record<string, string>;
  onSort: (sort: string) => void;
  children?: ReactNode;
}

/** The search field and the order of a list, in one row. */
export function ListControls({ query, onQuery, placeholder, sort, sorts, onSort, children }: Props) {
  return (
    <form className="controls" role="search" onSubmit={(event) => event.preventDefault()}>
      <label className="search">
        <span className="visually-hidden">Suchen</span>
        <Icon name="search" />
        <input
          type="search"
          value={query}
          placeholder={placeholder}
          autoComplete="off"
          enterKeyHint="search"
          maxLength={100}
          onChange={(event) => onQuery(event.target.value)}
        />
      </label>
      <label className="sort">
        <span>Sortieren</span>
        <Select value={sort} onChange={onSort}>
          {Object.entries(sorts).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </Select>
      </label>
      {children}
    </form>
  );
}
