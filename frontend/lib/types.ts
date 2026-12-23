// Shapes returned by the FastAPI backend (backend/app/routes.py).

export type Level = "Low" | "Medium" | "High";
export type TriageStatus = "new" | "escalated" | "safe" | "locked";
export type TriageAction = "escalate" | "mark_safe" | "lock_user" | "reopen";

export interface FeedItem {
  id: number;
  user_id: string;
  login_time: string;
  score: number;
  level: Level;
  unseen_pattern: boolean;
  anomaly: boolean;
  status: TriageStatus;
  title: string;
  preview: string;
  location: string;
  device: string;
}

export interface FeedPage {
  items: FeedItem[];
  next_cursor: number | null;
  total: number;
}

export interface Comparison {
  label: string;
  usual: string;
  current: string;
  unusual: boolean;
}

export interface Contribution {
  feature: string;
  points: number;
  value: number;
  reason: string;
}

export interface Explained {
  score: number;
  raw_score: number;
  level: Level;
  unseen_pattern: boolean;
  rf_risk: number;
  iso_percentile: number;
  limited_history: boolean;
  comparison: Comparison[];
  explanation: { base_points: number; iso_points: number; contributions: Contribution[] };
}

export interface TriageEntry {
  action: TriageAction;
  at: string;
}

export interface EventDetail extends FeedItem, Explained {
  logout_time: string;
  ip_address: string;
  failed_attempts: number;
  files_accessed: number;
  data_mb: number;
  sensitive_files: number;
  history: TriageEntry[];
}

export interface Health {
  status: string;
  model_loaded: boolean;
  dataset: { id: number; name: string; kind: "synthetic" | "upload"; events: number } | null;
}

export interface MonitoredUser {
  user_id: string;
  role: string;
  risk: number;
}

export interface Summary {
  total: number;
  levels: Record<Level, number>;
  anomalies: number;
  users: MonitoredUser[];
  sim_time: string;
}
