const PATHS = {
  close: "M6 6l12 12M18 6L6 18",
  left: "M15 5l-7 7 7 7",
  right: "M9 5l7 7-7 7",
  arrow: "M5 12h14M13 6l6 6-6 6",
  moon: "M12 3a9 9 0 1 0 9 9 7 7 0 0 1-9-9z",
  sun: "M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8zM12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4",
  zoomIn: "M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14zM16 16l5 5M11 8v6M8 11h6",
  zoomOut: "M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14zM16 16l5 5M8 11h6",
  search: "M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14zM16 16l5 5",
  plus: "M12 5v14M5 12h14",
  home: "M3 11l9-8 9 8M5 9.5V21h5v-6h4v6h5V9.5",
  leaflet: "M12 6c-2-1.6-4.6-2-9-2v14c4.4 0 7 .4 9 2 2-1.6 4.6-2 9-2V4c-4.4 0-7 .4-9 2zM12 6v14",
  percent: "M19 5L5 19M7 4.5a2.5 2.5 0 1 0 0 5 2.5 2.5 0 0 0 0-5zM17 14.5a2.5 2.5 0 1 0 0 5 2.5 2.5 0 0 0 0-5z",
  tag: "M3 12V4a1 1 0 0 1 1-1h8l9 9-9 9zM7.5 7.5h.01",
  chart: "M3 3v18h18M7 15l4-5 3 3 6-8",
  drop: "M3 6l6 7 4-4 8 9M21 12v6h-6",
  clock: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM12 7v5l3.5 2",
  shop: "M4 10v10h16V10M3 10l2-6h14l2 6zM9 20v-6h6v6",
  settings: "M4 7h9M17 7h3M4 17h3M11 17h9M15 5v4M9 15v4",
  basket: "M3 10h18l-2 10H5zM8 10l4-7 4 7",
  download: "M12 3v12M7 10l5 5 5-5M5 21h14",
  share: "M12 3v12M8 7l4-4 4 4M6 11H5v10h14V11h-1",
};

export type IconName = keyof typeof PATHS;

/** A line icon in the colour of the text; decoration only, the button around it carries the label. */
export function Icon({ name }: { name: IconName }) {
  return (
    <svg className="icon" viewBox="0 0 24 24" width="22" height="22" aria-hidden="true">
      <path d={PATHS[name]} />
    </svg>
  );
}
