import type { Level, Thresholds } from "@/lib/types";

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

// Times are simulated and have no zone, so read the text rather than converting it.
export function day(iso: string): string {
  return `${Number(iso.slice(8, 10))} ${MONTHS[Number(iso.slice(5, 7)) - 1]}`;
}

export function clock(iso: string): string {
  return iso.slice(11, 16);
}

export function dayTime(iso: string): string {
  return `${day(iso)}, ${clock(iso)}`;
}

/** UI names for the API's Low / Medium / High. */
export const SEVERITY: Record<Level, string> = { Low: "Normal", Medium: "Medium", High: "Critical" };

export const TEXT: Record<Level, string> = {
  Low: "text-normal",
  Medium: "text-medium",
  High: "text-critical",
};

export const FILL: Record<Level, string> = { Low: "bg-normal", Medium: "bg-medium", High: "bg-critical" };

/** The score range of each severity, from the model's own thresholds. */
export function bands({ medium, high }: Thresholds): Record<Level, string> {
  return { Low: `0–${medium - 1}`, Medium: `${medium}–${high - 1}`, High: `${high}–100` };
}

export function bandsText(thresholds: Thresholds): string {
  const range = bands(thresholds);
  return (["Low", "Medium", "High"] as const).map((l) => `${SEVERITY[l]} ${range[l]}`).join(" · ");
}

export function percent(share: number | null | undefined): string {
  return share == null ? "n/a" : `${(share * 100).toFixed(share === 1 || share === 0 ? 0 : 1)}%`;
}
