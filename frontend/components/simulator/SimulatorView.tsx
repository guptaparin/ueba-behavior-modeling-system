"use client";

import { useState } from "react";
import { ComparisonTable, Reasons, Score } from "@/components/alerts/Explanation";
import Controls from "@/components/simulator/Controls";
import { ErrorNote, Note, UnseenBadge } from "@/components/ui";
import { ApiError, postJson } from "@/lib/api";
import { dayTime } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import { useSimulation } from "@/lib/useSimulation";
import type { Scenarios, SimResult, Summary } from "@/lib/types";

const ABOUT: Record<string, string> = {
  typical: "This user's own normal session, for comparison.",
  impossible_travel: "A far-away login an hour after the last logout.",
  brute_force: "Many failed attempts, then a login from a new device.",
  data_exfiltration: "A large pull of files and data, many of them sensitive.",
  off_hours_insider: "The right person at the wrong time, taking more than usual.",
  new_device_takeover: "Unknown device, new IP range and new city together.",
};

export default function SimulatorView({
  summary,
  user,
  onUser,
  onOpenEvent,
  onSaved,
}: {
  summary: Summary | undefined;
  user: string | null;
  onUser: (user: string) => void;
  onOpenEvent: (id: number) => void;
  onSaved: () => void;
}) {
  const [preset, setPreset] = useState("impossible_travel");
  const scenarios = useApi<Scenarios>("/simulator/scenarios");
  const byName = summary?.users.toSorted((a, b) => a.user_id.localeCompare(b.user_id)) ?? [];
  // By name, not by risk: saving an attack re-ranks users and must not switch the target.
  const shown = user ?? byName[0]?.user_id ?? null;
  const sim = useSimulation(shown, preset, scenarios.data?.ranges);
  const [saved, setSaved] = useState<{ key: string; id?: number; error?: string }>();
  const [saving, setSaving] = useState(false);
  const note = saved?.key === sim.key ? saved : undefined;

  const save = async () => {
    setSaving(true);
    try {
      const result = await postJson<SimResult>("/simulator/run", {
        user_id: shown,
        preset,
        params: sim.sent,
        save: true,
      });
      setSaved({ key: sim.key, id: result.event_id ?? undefined });
      onSaved();
    } catch (e) {
      setSaved({ key: sim.key, error: (e as ApiError).message });
    } finally {
      setSaving(false);
    }
  };

  return (
    <>
      <section aria-label="Scenarios" className="flex min-h-0 flex-col border-r border-line">
        <header className="space-y-3 px-5 pt-6 pb-3">
          <h1 className="text-2xl font-semibold">Attack Simulator</h1>
          <label className="block text-xs text-muted">
            Target user
            <select
              value={shown ?? ""}
              onChange={(e) => onUser(e.target.value)}
              className="mt-1 w-full rounded-xl bg-raised px-3 py-2.5 text-sm text-white"
            >
              {byName.map((u) => (
                <option key={u.user_id} value={u.user_id}>
                  {u.user_id} ({u.role})
                </option>
              ))}
            </select>
          </label>
        </header>
        <ul className="min-h-0 flex-1 overflow-y-auto border-t border-line">
          {scenarios.data?.presets.map((p) => (
            <li key={p.id} className="border-b border-line">
              <button
                type="button"
                aria-pressed={p.id === preset}
                onClick={() => {
                  setPreset(p.id);
                  sim.reset();
                }}
                className={`w-full px-5 py-3.5 text-left ${p.id === preset ? "bg-accent" : "hover:bg-raised"}`}
              >
                <span className="block text-sm font-semibold">{p.name}</span>
                <span className={`block text-xs ${p.id === preset ? "" : "text-muted"}`}>{ABOUT[p.id]}</span>
              </button>
            </li>
          ))}
        </ul>
      </section>

      <section aria-label="Simulated session" className="@container min-h-0 overflow-y-auto">
        {scenarios.error ? (
          <ErrorNote title="Couldn't load the simulator" onRetry={scenarios.retry}>
            {scenarios.error.message}
          </ErrorNote>
        ) : !scenarios.data || !sim.values || !sim.result ? (
          sim.error ? (
            <ErrorNote title="Couldn't score this session" onRetry={sim.retry}>
              {sim.error}
            </ErrorNote>
          ) : (
            <Note title="Scoring…" />
          )
        ) : (
          // Narrow: score, sliders, reasons, with the score pinned. Wide: sliders beside the rest.
          <div className="grid items-start gap-x-8 gap-y-6 px-7 pb-6 @2xl:grid-cols-[15rem_minmax(0,1fr)]">
              <div
                className="sticky top-0 z-10 min-w-0 space-y-3 border-b border-line bg-bg py-4 @2xl:static @2xl:col-start-2 @2xl:border-0 @2xl:pb-0"
                aria-live="polite"
              >
                <p className="text-xs text-muted">
                  Simulated login {dayTime(sim.result.login_time)} · scored by the model
                  {sim.pending && " · updating…"}
                </p>
                <Score result={sim.result} />
                {sim.result.unseen_pattern && <UnseenBadge />}
                {sim.error && (
                  <p role="alert" className="text-xs text-critical">
                    {sim.error} Showing the last scored values.
                  </p>
                )}
                <div className="flex flex-wrap items-center gap-3">
                  <button
                    type="button"
                    onClick={save}
                    disabled={saving || sim.pending || note?.id !== undefined}
                    className="rounded-lg bg-accent px-3 py-1.5 text-xs font-medium disabled:opacity-50"
                  >
                    Add to live feed
                  </button>
                  {note?.id !== undefined && (
                    <button type="button" onClick={() => onOpenEvent(note.id!)} className="text-xs text-accent">
                      Added. View alert
                    </button>
                  )}
                  {note?.error && (
                    <span role="alert" className="text-xs text-critical">
                      {note.error}
                    </span>
                  )}
                </div>
              </div>
              <div className="@2xl:col-start-1 @2xl:row-span-2 @2xl:row-start-1 @2xl:pt-6">
                <Controls
                  values={sim.values}
                  hour={sim.values.travel_gap_hours === null ? sim.values.hour : sim.result.params.hour}
                  ranges={scenarios.data.ranges}
                  locations={scenarios.data.locations}
                  onChange={sim.tune}
                  onReset={sim.reset}
                />
              </div>
              <div className="min-w-0 space-y-7 @2xl:col-start-2">
                <Reasons result={sim.result} />
                <ComparisonTable result={sim.result} />
              </div>
          </div>
        )}
      </section>
    </>
  );
}
