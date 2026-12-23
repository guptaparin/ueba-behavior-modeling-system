"use client";

import { useState } from "react";
import { riskColor } from "@/components/shell/Sidebar";
import { ErrorNote, Icon, LevelLabel, Note, SectionTitle } from "@/components/ui";
import { dayTime, FILL, SEVERITY } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import type { Baseline, Metrics, Summary } from "@/lib/types";

export default function BaselinesView({
  summary,
  user,
  onUser,
  onOpenEvent,
  onSimulate,
}: {
  summary: Summary | undefined;
  user: string | null;
  onUser: (user: string) => void;
  onOpenEvent: (id: number) => void;
  onSimulate: (user: string) => void;
}) {
  const [search, setSearch] = useState("");
  const metrics = useApi<Metrics>("/metrics");
  const shown = user ?? summary?.users[0]?.user_id ?? null;
  const { data, error, retry } = useApi<Baseline>(shown && `/users/${encodeURIComponent(shown)}/baseline`);
  const needle = search.trim().toLowerCase();
  const users = summary?.users.filter((u) => `${u.user_id} ${u.role}`.toLowerCase().includes(needle)) ?? [];
  const thresholds = metrics.data?.thresholds;

  return (
    <>
      <section aria-label="Users" className="flex min-h-0 flex-col border-r border-line">
        <header className="space-y-3 px-5 pt-6 pb-3">
          <h1 className="text-2xl font-semibold">User Baselines</h1>
          <label className="flex items-center gap-3 rounded-xl bg-raised px-4 py-2.5 text-muted focus-within:outline-2 focus-within:outline-accent">
            <Icon name="search" className="size-4" />
            <input
              type="search"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search user or role"
              aria-label="Search users"
              className="w-full bg-transparent text-sm text-white outline-none placeholder:text-muted"
            />
          </label>
        </header>
        <ul className="min-h-0 flex-1 overflow-y-auto border-t border-line">
          {users.map((u) => (
            <li key={u.user_id} className="border-b border-line">
              <button
                type="button"
                aria-pressed={u.user_id === shown}
                onClick={() => onUser(u.user_id)}
                className={`flex w-full items-center gap-3 px-5 py-3 text-left ${u.user_id === shown ? "bg-accent" : "hover:bg-raised"}`}
              >
                {thresholds && (
                  <span
                    className={`size-2.5 rounded-full ${FILL[riskColor(u.risk, thresholds.medium, thresholds.high)]} ${u.user_id === shown ? "ring-2 ring-black/50" : ""}`}
                  />
                )}
                <span>
                  <span className="block text-sm font-semibold">{u.user_id}</span>
                  <span className={`block text-xs ${u.user_id === shown ? "" : "text-muted"}`}>{u.role}</span>
                </span>
                <span className="ml-auto text-right">
                  <span className="block text-sm font-semibold tabular-nums">{u.risk}</span>
                  <span className={`block text-[10px] ${u.user_id === shown ? "" : "text-muted"}`}>7-day peak</span>
                </span>
              </button>
            </li>
          ))}
          {summary && !users.length && <Note title="No matching users" />}
        </ul>
      </section>

      <section aria-label="Learned baseline" className="min-h-0 overflow-y-auto">
        {error ? (
          <ErrorNote title="Couldn't load this user" onRetry={retry}>
            {error.message}
          </ErrorNote>
        ) : !data ? (
          <Note title="Loading baseline…" />
        ) : (
          <article className="space-y-7 px-7 py-6">
            <header className="flex items-start gap-4">
              <div>
                <h2 className="text-lg font-semibold">{data.user_id}</h2>
                <p className="text-xs text-muted">
                  {data.role} · {data.home_city} · learned from {data.session_count} sessions
                </p>
                {data.limited_history && (
                  <p className="mt-1 text-xs text-medium">Limited history: scored against the whole population.</p>
                )}
              </div>
              <button
                type="button"
                onClick={() => onSimulate(data.user_id)}
                className="ml-auto flex items-center gap-2 rounded-lg bg-accent px-3 py-1.5 text-xs font-medium whitespace-nowrap"
              >
                <Icon name="simulate" className="size-4" />
                Simulate attack
              </button>
            </header>

            <dl className="grid grid-cols-2 gap-px border-y border-line bg-line xl:grid-cols-3">
              {[
                ["Usual login window", `${data.login_from}–${data.login_to}`],
                ["Session length", `${data.duration_hours.toFixed(1)} h`],
                ["Files per session", Math.round(data.files).toLocaleString("en")],
                ["Data per session", `${Math.round(data.data_mb).toLocaleString("en")} MB`],
                ["Sensitive files", Math.round(data.sensitive_files).toString()],
                ["Weekend logins", `${Math.round(data.weekend_rate * 100)}%`],
              ].map(([label, value]) => (
                <div key={label} className="bg-bg py-3 pr-3 pl-1">
                  <dt className="text-[11px] text-muted">{label}</dt>
                  <dd className="text-lg font-semibold">{value}</dd>
                </div>
              ))}
            </dl>

            <section>
              <SectionTitle>Recent session scores</SectionTitle>
              <div className="flex h-32 items-end gap-0.5 border-b border-line">
                {data.recent.map((event) => {
                  const label = `${dayTime(event.login_time)}: score ${event.score}, ${SEVERITY[event.level]}`;
                  return (
                    <button
                      key={event.id}
                      type="button"
                      title={label}
                      aria-label={`${label}. Open alert`}
                      onClick={() => onOpenEvent(event.id)}
                      className="flex h-full max-w-6 flex-1 items-end hover:bg-raised-2"
                    >
                      <span
                        className={`w-full rounded-t ${FILL[event.level]}`}
                        style={{ height: `${Math.max(event.score, 2)}%` }}
                      />
                    </button>
                  );
                })}
              </div>
              <p className="mt-2 flex flex-wrap gap-x-4 text-[11px] text-muted">
                <span>Last {data.recent.length} sessions, oldest first. Select a bar to open it.</span>
                {(["Low", "Medium", "High"] as const).map((level) => (
                  <span key={level} className="flex items-center gap-1">
                    <span className={`size-2 rounded-full ${FILL[level]}`} />
                    <LevelLabel level={level} />
                  </span>
                ))}
              </p>
            </section>

            <div className="grid gap-6 xl:grid-cols-3">
              <List title="Known devices" items={data.devices} extra={data.learned_devices} />
              <List title="Known IP ranges" items={data.ip_ranges} />
              <List title="Known locations" items={data.locations} />
            </div>
          </article>
        )}
      </section>
    </>
  );
}

function List({ title, items, extra = [] }: { title: string; items: string[]; extra?: string[] }) {
  return (
    <section>
      <SectionTitle>{title}</SectionTitle>
      <ul className="text-xs">
        {items.map((item) => (
          <li key={item} className="border-b border-line py-2">
            {item}
          </li>
        ))}
        {extra.map((item) => (
          <li key={item} className="border-b border-line py-2">
            {item} <span className="text-accent">learned since</span>
          </li>
        ))}
        {!items.length && !extra.length && <li className="text-muted">No history</li>}
      </ul>
    </section>
  );
}
