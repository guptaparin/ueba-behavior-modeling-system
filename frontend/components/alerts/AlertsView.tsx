"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import EventDetail from "@/components/alerts/EventDetail";
import EventRow from "@/components/alerts/EventRow";
import { ErrorNote, Icon, Note } from "@/components/ui";
import type { FeedFilter } from "@/lib/filter";
import { dayTime } from "@/lib/format";
import { useFeed, type StreamState } from "@/lib/useFeed";
import type { FeedItem, Health } from "@/lib/types";

const PILLS = [
  { show: "all", label: "All" },
  { show: "anomalies", label: "Anomalies" },
  { show: "normal", label: "Normal" },
] as const;

const STREAM_LABEL: Record<StreamState, string> = {
  live: "Live",
  connecting: "Connecting…",
  paused: "Paused",
  off: "No live stream for uploads",
};

export default function AlertsView({
  dataset,
  simTime,
  filter,
  onFilter,
  selected,
  onSelect,
  paused,
  onPause,
  onLiveEvent,
  onSimulate,
  onOpenData,
}: {
  dataset: NonNullable<Health["dataset"]>;
  simTime: string | undefined;
  filter: FeedFilter;
  onFilter: (filter: FeedFilter) => void;
  selected: number | null;
  onSelect: (id: number | null | ((old: number | null) => number | null)) => void;
  paused: boolean;
  onPause: (paused: boolean) => void;
  onLiveEvent: () => void;
  onSimulate: (user: string | null) => void;
  onOpenData: () => void;
}) {
  const list = useRef<HTMLDivElement>(null);
  const search = useRef<HTMLInputElement>(null);
  const [unseen, setUnseen] = useState(0);

  const feed = useFeed(
    filter,
    { paused, streams: dataset.kind === "synthetic" },
    (items) => onSelect((old) => old ?? items[0]?.id ?? null),
    useCallback(
      (_item: FeedItem, shown: boolean) => {
        onLiveEvent();
        if (shown && (list.current?.scrollTop ?? 0) > 40) setUnseen((n) => n + 1);
      },
      [onLiveEvent],
    ),
  );

  const change = (next: Partial<FeedFilter>) => {
    onFilter({ ...filter, ...next });
    setUnseen(0);
    list.current?.scrollTo({ top: 0 });
  };

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (document.querySelector("dialog[open]")) return;
      const typing = event.target instanceof HTMLInputElement || event.target instanceof HTMLSelectElement;
      if (event.key === "/" && !typing) {
        event.preventDefault();
        search.current?.focus();
        return;
      }
      if (event.key !== "ArrowDown" && event.key !== "ArrowUp") return;
      if (event.target instanceof HTMLSelectElement || !feed.items.length) return;
      event.preventDefault();
      const at = feed.items.findIndex((i) => i.id === selected);
      const step = event.key === "ArrowDown" ? 1 : -1;
      const next = feed.items[Math.min(Math.max(at + step, 0), feed.items.length - 1)];
      onSelect(next.id);
      document.getElementById(`event-${next.id}`)?.scrollIntoView({ block: "nearest" });
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [feed.items, selected, onSelect]);

  return (
    <>
      <section aria-label="Alert feed" className="relative flex min-h-0 flex-col border-r border-line">
        <header className="space-y-3 px-5 pt-6 pb-3">
          <div className="flex items-center justify-between">
            <h1 className="text-2xl font-semibold">Live Alerts</h1>
            <div className="flex gap-2">
            {feed.stream !== "off" && (
              <button
                type="button"
                onClick={() => onPause(!paused)}
                aria-label={paused ? "Resume live stream" : "Pause live stream"}
                title={paused ? "Resume live stream" : "Pause live stream"}
                className="rounded-full bg-accent p-2"
              >
                <Icon name={paused ? "play" : "pause"} className="size-4" />
              </button>
            )}
              <button
                type="button"
                onClick={onOpenData}
                aria-label="Datasets and CSV upload"
                title="Datasets and CSV upload"
                className="rounded-full bg-accent p-2"
              >
                <Icon name="plus" className="size-4" />
              </button>
            </div>
          </div>
          <p className="flex items-center gap-2 text-[11px] text-muted">
            <span
              className={`size-2 rounded-full ${feed.stream === "live" ? "bg-normal" : "bg-neutral-600"}`}
            />
            {STREAM_LABEL[feed.stream]}
            {simTime && <span className="ml-auto">Sim time {dayTime(simTime)}</span>}
          </p>
          <label className="flex items-center gap-3 rounded-xl bg-raised px-4 py-2.5 text-muted focus-within:outline-2 focus-within:outline-accent">
            <Icon name="search" className="size-4" />
            <input
              ref={search}
              type="search"
              value={filter.search}
              maxLength={100}
              onChange={(e) => change({ search: e.target.value })}
              placeholder="Search user, city, device or IP"
              aria-label="Search alerts"
              className="w-full bg-transparent text-sm text-white outline-none placeholder:text-muted"
            />
          </label>
          <div className="grid grid-cols-3 gap-1 rounded-xl bg-raised p-1">
            {PILLS.map((pill) => (
              <button
                key={pill.show}
                type="button"
                aria-pressed={filter.show === pill.show}
                onClick={() => change({ show: pill.show })}
                className={`rounded-lg py-1.5 text-xs ${filter.show === pill.show ? "bg-accent" : "text-muted hover:text-white"}`}
              >
                {pill.label}
              </button>
            ))}
          </div>
          <div className="flex min-h-5 items-center gap-2 text-[11px] text-muted">
            {!feed.loading && <span>{feed.total.toLocaleString("en")} events</span>}
            {filter.user && (
              <button
                type="button"
                onClick={() => change({ user: null })}
                className="ml-auto flex items-center gap-1 rounded-full bg-raised px-2 py-0.5 text-white"
              >
                {filter.user}
                <Icon name="close" className="size-3" />
                <span className="sr-only">Clear user filter</span>
              </button>
            )}
          </div>
        </header>

        {unseen > 0 && (
          <button
            type="button"
            onClick={() => {
              list.current?.scrollTo({ top: 0, behavior: "smooth" });
              setUnseen(0);
            }}
            className="absolute top-60 left-1/2 z-10 -translate-x-1/2 rounded-full border border-white/20 bg-accent px-3 py-1 text-xs"
          >
            {unseen} new
          </button>
        )}

        <div
          ref={list}
          onScroll={(e) => e.currentTarget.scrollTop < 8 && setUnseen(0)}
          className="min-h-0 flex-1 overflow-y-auto border-t border-line"
        >
          {feed.loading ? (
            <Note title="Loading alerts…" />
          ) : feed.error ? (
            <ErrorNote title="Couldn't load alerts" onRetry={feed.retry}>
              {feed.error}
            </ErrorNote>
          ) : !feed.items.length ? (
            <Note title="No matching events">Try another filter or clear the search.</Note>
          ) : (
            <>
              <ul>
                {feed.items.map((item) => (
                  <EventRow
                    key={item.id}
                    item={item}
                    selected={item.id === selected}
                    onSelect={() => onSelect(item.id)}
                  />
                ))}
              </ul>
              {feed.moreError && (
                <p role="alert" className="px-5 pt-3 text-center text-xs text-critical">
                  {feed.moreError}
                </p>
              )}
              {feed.hasMore && (
                <button type="button" onClick={feed.loadMore} className="w-full py-4 text-xs text-accent">
                  {feed.moreError ? "Try again" : "Load more"}
                </button>
              )}
            </>
          )}
        </div>
      </section>

      <EventDetail id={selected} onStatus={feed.setStatus} onSimulate={onSimulate} />
    </>
  );
}
