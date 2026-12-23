"use client";

import { useCallback, useEffect, useState } from "react";
import AlertsView from "@/components/alerts/AlertsView";
import IconRail, { type View } from "@/components/shell/IconRail";
import Sidebar from "@/components/shell/Sidebar";
import { Note } from "@/components/ui";
import type { FeedFilter } from "@/lib/filter";
import { useApi } from "@/lib/useApi";
import type { Health, Summary } from "@/lib/types";

const HEALTH_POLL_MS = 5000;

export default function Dashboard() {
  const [beat, setBeat] = useState(0);
  const health = useApi<Health>("/health", beat);

  useEffect(() => {
    const timer = setInterval(() => setBeat((b) => b + 1), HEALTH_POLL_MS);
    return () => clearInterval(timer);
  }, []);

  // With no backend there are no scores to show: nothing is cached or faked.
  if (health.error)
    return (
      <Screen title="Backend offline">
        Scores come only from the model behind the API at 127.0.0.1:8000. Start it with{" "}
        <code>.\start.ps1</code>. This page reconnects on its own.
      </Screen>
    );
  if (!health.data) return <Screen title="Connecting to the backend…" />;
  if (!health.data.dataset)
    return (
      <Screen title="No trained model">
        Run <code>backend\.venv\Scripts\python backend\train.py</code>, then restart the backend.
      </Screen>
    );

  // Remount on a dataset switch: ids, users and filters all belong to one dataset.
  return <Workspace key={health.data.dataset.id} dataset={health.data.dataset} />;
}

function Screen({ title, children }: { title: string; children?: React.ReactNode }) {
  return (
    <main className="h-dvh">
      <Note title={title}>{children}</Note>
    </main>
  );
}

function Workspace({ dataset }: { dataset: NonNullable<Health["dataset"]> }) {
  const [view, setView] = useState<View>("alerts");
  const [filter, setFilter] = useState<FeedFilter>({ show: "all", user: null, search: "" });
  const [selected, setSelected] = useState<number | null>(null);
  const [paused, setPaused] = useState(false);
  const [summaryVersion, setSummaryVersion] = useState(0);
  const summary = useApi<Summary>("/summary", summaryVersion);
  const refreshSummary = useCallback(() => setSummaryVersion((v) => v + 1), []);

  return (
    <main className="grid h-dvh min-w-[900px] grid-cols-[96px_340px_minmax(0,1fr)] grid-rows-[minmax(0,1fr)] overflow-hidden min-[1100px]:grid-cols-[96px_224px_380px_minmax(0,1fr)]">
      <IconRail view={view} onView={setView} />
      <Sidebar
        summary={summary.data}
        show={view === "alerts" ? filter.show : null}
        user={view === "alerts" ? filter.user : null}
        onShow={(show) => {
          setFilter((f) => ({ ...f, show }));
          setView("alerts");
        }}
        onUser={(user) => {
          setFilter((f) => ({ ...f, user: f.user === user ? null : user }));
          setView("alerts");
        }}
      />
      {view === "alerts" ? (
        <AlertsView
          dataset={dataset}
          simTime={summary.data?.sim_time}
          filter={filter}
          onFilter={setFilter}
          selected={selected}
          onSelect={setSelected}
          paused={paused}
          onPause={setPaused}
          onLiveEvent={refreshSummary}
          onSimulate={() => setView("simulator")}
        />
      ) : (
        <div className="col-span-2 border-l border-line">
          <Note title="Arrives in the next milestone" />
        </div>
      )}
    </main>
  );
}
