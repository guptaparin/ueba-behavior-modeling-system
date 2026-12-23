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

/** The model's tuned cut-offs: scores from `medium` are Medium, from `high` Critical. */
export interface Thresholds {
  medium: number;
  high: number;
}

export interface Explained {
  score: number;
  raw_score: number;
  level: Level;
  unseen_pattern: boolean;
  rf_risk: number;
  iso_percentile: number;
  thresholds: Thresholds;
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

export interface Baseline {
  user_id: string;
  role: string;
  home_city: string;
  session_count: number;
  limited_history: boolean;
  login_from: string;
  login_to: string;
  duration_hours: number;
  files: number;
  data_mb: number;
  sensitive_files: number;
  weekend_rate: number;
  devices: string[];
  learned_devices: string[];
  ip_ranges: string[];
  locations: string[];
  recent: { id: number; login_time: string; score: number; level: Level }[];
}

export interface SimParams {
  hour: number;
  duration_hours: number;
  failed_attempts: number;
  files_accessed: number;
  data_mb: number;
  sensitive_files: number;
  travel_gap_hours: number | null;
  location: string;
  device: "usual" | "new";
  device_name: string;
  ip: "usual" | "new";
}

export interface Scenarios {
  presets: { id: string; name: string }[];
  ranges: Record<string, { min: number; max: number }>;
  locations: string[];
}

export interface SimResult extends Explained {
  event_id: number | null;
  params: SimParams;
  login_time: string;
}

export interface Metrics {
  data: "synthetic" | "upload";
  accuracy_available: boolean;
  thresholds: Thresholds;
  reason?: string;
  sessions?: number;
  // Present only when accuracy_available.
  test_sessions: number;
  per_class: Record<Level, { precision: number | null; recall: number | null; f1: number | null; support: number }>;
  confusion_matrix: number[][];
  pr_auc_high: number | null;
  false_alerts_per_1000: number | null;
  unseen_badge_rate_normal: number | null;
  leave_one_attack_out: Record<
    string,
    { events: number; flagged: number; critical: number; flagged_or_badged: number }
  >;
  feature_importance: Record<string, number>;
}

export interface DatasetRow {
  id: number;
  name: string;
  kind: "synthetic" | "upload";
  created_at: string;
  is_active: boolean;
  events: number;
}

export interface ImportResult {
  rows_imported: number;
  rows_skipped: number;
  errors: { line: number; error: string }[];
  unknown_locations: string[];
  forest_retrained: boolean;
  note: string;
}
