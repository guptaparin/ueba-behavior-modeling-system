import type { ComponentProps, ReactNode } from "react";
import { SEVERITY, TEXT } from "@/lib/format";
import type { Level } from "@/lib/types";

const ICONS = {
  alerts: "M6 9a6 6 0 0 1 12 0c0 7 3 8 3 8H3s3-1 3-8M10.3 21a2 2 0 0 0 3.4 0",
  users: "M16 20v-1a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v1M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8M22 20v-1a4 4 0 0 0-3-3.9M16 3.1a4 4 0 0 1 0 7.8",
  simulate: "M13 2 3 14h8l-1 8 10-12h-8l1-8",
  metrics: "M3 3v18h18M8 17v-5M13 17V7M18 17v-8",
  all: "M22 12h-6l-2 3h-4l-2-3H2M5.5 5.1 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.5-6.9A2 2 0 0 0 16.8 4H7.2a2 2 0 0 0-1.7 1.1",
  critical: "M7.9 2h8.2L22 7.9v8.2L16.1 22H7.9L2 16.1V7.9ZM12 8v4M12 16h.01",
  medium: "m21.7 18-8-14a2 2 0 0 0-3.4 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.7-3M12 9v4M12 17h.01",
  check: "M22 11.1V12a10 10 0 1 1-5.9-9.1M22 4 12 14l-3-3",
  search: "M11 19a8 8 0 1 0 0-16 8 8 0 0 0 0 16M21 21l-4.3-4.3",
  plus: "M12 5v14M5 12h14",
  pause: "M8 5v14M16 5v14",
  play: "m6 4 14 8-14 8Z",
  escalate: "M12 19V5M5 12l7-7 7 7",
  safe: "M20 13c0 5-3.5 7.5-8 9-4.5-1.5-8-4-8-9V5l8-3 8 3ZM9 12l2 2 4-4",
  lock: "M5 11h14v10H5ZM8 11V7a4 4 0 0 1 8 0v4",
  reopen: "M3 12a9 9 0 1 0 3-6.7L3 8M3 3v5h5",
  close: "M18 6 6 18M6 6l12 12",
};

export type IconName = keyof typeof ICONS;

export function Icon({ name, className = "size-5" }: { name: IconName; className?: string }) {
  return (
    <svg
      className={`shrink-0 ${className}`}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d={ICONS[name]} />
    </svg>
  );
}

export function LevelLabel({ level, className = "" }: { level: Level; className?: string }) {
  return <span className={`font-medium ${TEXT[level]} ${className}`}>{SEVERITY[level]}</span>;
}

export function UnseenBadge({ onAccent = false }: { onAccent?: boolean }) {
  return (
    <span
      className={`inline-block rounded-full border px-2 py-px text-[10px] font-medium ${onAccent ? "border-white text-white" : "border-accent text-accent"}`}
      title="The Isolation Forest finds this unusual (top 10% against normal behaviour). It does not change the score."
    >
      Unseen Pattern
    </span>
  );
}

export function ToolButton({ icon, children, ...props }: ComponentProps<"button"> & { icon: IconName }) {
  return (
    <button
      type="button"
      {...props}
      className="flex items-center gap-2 rounded-lg px-2.5 py-1.5 text-xs text-neutral-200 hover:bg-raised-2 disabled:cursor-default disabled:text-neutral-600 disabled:hover:bg-transparent"
    >
      <Icon name={icon} className="size-4" />
      {children}
    </button>
  );
}

/** Loading, empty and error states. */
export function Note({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div role="status" className="flex h-full flex-col items-center justify-center gap-2 p-8 text-center">
      <p className="text-sm font-medium">{title}</p>
      {children && <div className="max-w-sm text-xs leading-relaxed text-muted">{children}</div>}
    </div>
  );
}

export function ErrorNote({
  title,
  onRetry,
  children,
}: {
  title: string;
  onRetry: () => void;
  children?: ReactNode;
}) {
  return (
    <Note title={title}>
      <p>{children}</p>
      <button type="button" onClick={onRetry} className="mt-3 rounded-lg bg-accent px-3 py-1.5 font-medium text-white">
        Try again
      </button>
    </Note>
  );
}

export function SectionTitle({ children }: { children: ReactNode }) {
  return <h2 className="mb-3 text-sm font-semibold">{children}</h2>;
}
