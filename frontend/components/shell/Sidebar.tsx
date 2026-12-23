import { Icon, type IconName } from "@/components/ui";
import type { Show } from "@/lib/filter";
import type { Level, Summary } from "@/lib/types";

const SEVERITIES: { show: Show; label: string; icon: IconName; count: (s: Summary) => number }[] = [
  { show: "all", label: "All", icon: "all", count: (s) => s.total },
  { show: "High", label: "Critical", icon: "critical", count: (s) => s.levels.High },
  { show: "Medium", label: "Medium", icon: "medium", count: (s) => s.levels.Medium },
  { show: "normal", label: "Normal", icon: "check", count: (s) => s.total - s.anomalies },
];

export function riskColor(score: number, medium: number, high: number): Level {
  return score >= high ? "High" : score >= medium ? "Medium" : "Low";
}

export default function Sidebar({
  summary,
  show,
  user,
  onShow,
  onUser,
}: {
  summary: Summary | undefined;
  show: Show | null;
  user: string | null;
  onShow: (show: Show) => void;
  onUser: (user: string) => void;
}) {
  return (
    <aside className="hidden min-h-0 flex-col border-r border-line min-[1100px]:flex">
      <h2 className="px-4 pt-6 pb-4 text-2xl font-semibold">Alerts</h2>
      <ul>
        {SEVERITIES.map((row) => (
          <li key={row.show}>
            <button
              type="button"
              aria-pressed={show === row.show}
              onClick={() => onShow(row.show)}
              className={`flex w-full items-center gap-3 px-4 py-3 text-sm ${show === row.show ? "bg-raised" : "hover:bg-raised/60"}`}
            >
              <Icon name={row.icon} />
              {row.label}
              <span
                className={`ml-auto min-w-6 rounded-md px-1.5 py-0.5 text-center text-[11px] tabular-nums ${show === row.show ? "bg-accent" : "text-muted"}`}
              >
                {summary ? row.count(summary).toLocaleString("en") : "–"}
              </span>
            </button>
          </li>
        ))}
      </ul>

      <div className="mt-4 flex items-baseline justify-between px-4 pb-2">
        <h3 className="text-sm font-semibold">Monitored users</h3>
        <span className="text-[10px] text-muted" title="Highest score in the last 7 days of simulated time">
          7-day peak
        </span>
      </div>
      <ul className="min-h-0 flex-1 overflow-y-auto pb-3">
        {summary?.users.map((u) => (
          <li key={u.user_id}>
            <button
              type="button"
              aria-pressed={user === u.user_id}
              onClick={() => onUser(u.user_id)}
              title={u.role}
              className={`flex w-full items-center gap-2 px-4 py-2 text-xs ${user === u.user_id ? "bg-accent" : "hover:bg-raised"}`}
            >
              <span className="truncate">{u.user_id}</span>
              <span className="ml-auto tabular-nums">{u.risk}</span>
            </button>
          </li>
        ))}
      </ul>
    </aside>
  );
}
