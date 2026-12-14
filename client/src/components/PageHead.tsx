import type { ReactNode } from "react";
import { Icon, type IconName } from "./Icon";

interface Props {
  icon: IconName;
  label: string;
  title: ReactNode;
  children?: ReactNode;
}

/** The small label that stands above a title. */
export function Eyebrow({ icon, children }: { icon: IconName; children: ReactNode }) {
  return (
    <p className="eyebrow">
      <Icon name={icon} />
      {children}
    </p>
  );
}

/** The top of a page: label, title and a sentence about what is here. */
export function PageHead({ icon, label, title, children }: Props) {
  return (
    <header className="page-head">
      <Eyebrow icon={icon}>{label}</Eyebrow>
      <h1>{title}</h1>
      {children && <p>{children}</p>}
    </header>
  );
}
