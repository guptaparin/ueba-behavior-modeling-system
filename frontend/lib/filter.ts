import type { FeedItem, Level } from "@/lib/types";

/**
 * One selection shared by the sidebar and the pills, so they can't contradict each other.
 * "normal" means not an anomaly: Low severity and no Unseen Pattern badge.
 */
export type Show = "all" | "anomalies" | "normal" | Extract<Level, "High" | "Medium">;

export interface FeedFilter {
  show: Show;
  user: string | null;
  search: string;
}

export function toQuery({ show, user, search }: FeedFilter): string {
  const query = new URLSearchParams();
  if (show === "High" || show === "Medium") query.set("severity", show);
  else query.set("view", show);
  if (user) query.set("user", user);
  if (search.trim()) query.set("search", search.trim());
  return query.toString();
}

/** Whether a streamed item belongs in the filtered feed (search is handled by the server). */
export function matches(item: FeedItem, { show, user }: FeedFilter): boolean {
  if (user && item.user_id !== user) return false;
  if (show === "all") return true;
  if (show === "anomalies") return item.anomaly;
  if (show === "normal") return !item.anomaly;
  return item.level === show;
}
