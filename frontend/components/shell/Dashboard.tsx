"use client";

import { useCallback, useEffect, useState } from "react";
import AlertsView from "@/components/alerts/AlertsView";
import BaselinesView from "@/components/baselines/BaselinesView";
import DataDialog from "@/components/data/DataDialog";
import MetricsView from "@/components/metrics/MetricsView";
import SimulatorView from "@/components/simulator/SimulatorView";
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
  // Both live here so they survive the remount that follows a dataset switch.
  const [view, setView] = useState<View>("alerts");
  const [dataOpen, setDataOpen] = useState(false);

  useEffect(() => {
    const timer = setInterval(() => setBeat((b) => b + 1), HEALTH_POLL_MS);
    return () => clearInterval(timer);
  }, []);

  const dataset = health.data?.dataset;

  return (
    <>
      {health.error ? (
        // With no backend there are no scores to show: nothing is cached or faked.
        <Screen title="Backend offline">
          Scores come only from the model behind the API at 127.0.0.1:8000. Start it with{" "}
          <code>.\start.ps1</code>. This page reconnects on its own.
        </Screen>
      ) : !health.data ? (
        <Screen title="Connecting to the backend…" />
      ) : !dataset ? (
        <Screen title="No trained model">
          Run <code>backend\.venv\Scripts\python backend\train.py</code>, then restart the backend.
        </Screen>
      ) : (
        // Remount on a dataset switch: ids, users and filters all belong to one dataset.
        <Workspace
          key={dataset.id}
          dataset={dataset}
          view={view}
          onView={setView}
          onOpenData={() => setDataOpen(true)}
        />
      )}
      {dataOpen && <DataDialog onClose={() => setDataOpen(false)} onChanged={() => setBeat((b) => b + 1)} />}
    </>
  );
}

function Screen({ title, children }: { title: string; children?: React.ReactNode }) {
  return (
    <main className="h-dvh">
      <Note title={title}>{children}</Note>
    </main>
  );
}

function Workspace({
  dataset,
  view,
  onView,
  onOpenData,
}: {
  dataset: NonNullable<Health["dataset"]>;
  view: View;
  onView: (view: View) => void;
  onOpenData: () => void;
}) {
  const [filter, setFilter] = useState<FeedFilter>({ show: "all", user: null, search: "" });
  const [selected, setSelected] = useState<number | null>(null);
  const [paused, setPaused] = useState(false);
  const [baselineUser, setBaselineUser] = useState<string | null>(null);
  const [simUser, setSimUser] = useState<string | null>(null);
  const [summaryVersion, setSummaryVersion] = useState(0);
  const summary = useApi<Summary>("/summary", summaryVersion);
  const refreshSummary = useCallback(() => setSummaryVersion((v) => v + 1), []);

  const openEvent = (id: number) => {
    setFilter({ show: "all", user: null, search: "" });
    setSelected(id);
    onView("alerts");
  };
  const simulate = (user: string | null) => {
    if (user) setSimUser(user);
    onView("simulator");
  };

  return (
    <main className="grid h-dvh min-w-[900px] grid-cols-[96px_340px_minmax(0,1fr)] grid-rows-[minmax(0,1fr)] overflow-hidden min-[1100px]:grid-cols-[96px_224px_380px_minmax(0,1fr)]">
      <IconRail view={view} onView={onView} />
      <Sidebar
        summary={summary.data}
        show={view === "alerts" ? filter.show : null}
        user={{ alerts: filter.user, baselines: baselineUser, simulator: simUser, metrics: null }[view]}
        onShow={(show) => {
          setFilter((f) => ({ ...f, show }));
          onView("alerts");
        }}
        onUser={(user) => {
          if (view === "alerts") setFilter((f) => ({ ...f, user: f.user === user ? null : user }));
          else if (view === "simulator") setSimUser(user);
          else {
            setBaselineUser(user);
            onView("baselines");
          }
        }}
      />
      {view === "alerts" && (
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
          onSimulate={simulate}
          onOpenData={onOpenData}
        />
      )}
      {view === "baselines" && (
        <BaselinesView
          summary={summary.data}
          user={baselineUser}
          onUser={setBaselineUser}
          onOpenEvent={openEvent}
          onSimulate={simulate}
        />
      )}
      {view === "simulator" && (
        <SimulatorView
          summary={summary.data}
          user={simUser}
          onUser={setSimUser}
          onOpenEvent={openEvent}
          onSaved={refreshSummary}
        />
      )}
      {view === "metrics" && <MetricsView dataset={dataset} onOpenData={onOpenData} />}
    </main>
  );
}
