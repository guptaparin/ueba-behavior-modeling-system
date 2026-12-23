"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api, API, ApiError } from "@/lib/api";
import { matches, toQuery, type FeedFilter } from "@/lib/filter";
import type { FeedItem, FeedPage, TriageStatus } from "@/lib/types";

interface FeedState {
  key: string;
  filter: FeedFilter;
  items: FeedItem[];
  cursor: number | null;
  total: number;
  error?: string;
  moreError?: string;
}

export type StreamState = "live" | "connecting" | "paused" | "off";

/** Newest first, one entry per event id. */
function merge(a: FeedItem[], b: FeedItem[]): FeedItem[] {
  const byId = new Map([...a, ...b].map((item) => [item.id, item]));
  return [...byId.values()].sort((x, y) => y.id - x.id);
}

export function useFeed(
  filter: FeedFilter,
  { paused, streams }: { paused: boolean; streams: boolean },
  onFirstPage: (items: FeedItem[]) => void,
  onLive: (item: FeedItem, shown: boolean) => void,
) {
  const key = toQuery(filter);
  const [state, setState] = useState<FeedState>();
  const [version, setVersion] = useState(0);
  const [connected, setConnected] = useState(false);
  const current = state?.key === key ? state : undefined;

  useEffect(() => {
    const controller = new AbortController();
    api<FeedPage>(`/events?${key}`, { signal: controller.signal }).then(
      (page) => {
        setState((old) => ({
          key,
          filter,
          items: old?.key === key ? merge(old.items, page.items) : page.items,
          cursor: old?.key === key && !old.error ? old.cursor : page.next_cursor,
          total: page.total,
        }));
        onFirstPage(page.items);
      },
      (error: ApiError) => {
        if (!controller.signal.aborted)
          setState({ key, filter, items: [], cursor: null, total: 0, error: error.message });
      },
    );
    return () => controller.abort();
    // `filter` and `onFirstPage` change identity on every render; `key` stands for the filter.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, version]);

  // The stream handler outlives renders, so it reads the current filter from here.
  const latest = useRef(filter);
  useEffect(() => {
    latest.current = filter;
  });

  const receive = useCallback(
    (item: FeedItem) => {
      const searching = Boolean(latest.current.search.trim());
      const shown = !searching && matches(item, latest.current);
      // Search also covers IP addresses, which feed items don't carry: ask the server.
      if (searching) setVersion((v) => v + 1);
      else if (shown)
        setState((old) =>
          !old || old.items.some((i) => i.id === item.id) || !matches(item, old.filter)
            ? old
            : { ...old, items: [item, ...old.items], total: old.total + 1 },
        );
      onLive(item, shown);
    },
    [onLive],
  );

  useEffect(() => {
    if (paused || !streams) return;
    const source = new EventSource(`${API}/stream`);
    let dropped = false;
    source.onopen = () => {
      setConnected(true);
      // Refetch to fill the gap left by a dropped connection.
      if (dropped) setVersion((v) => v + 1);
      dropped = false;
    };
    source.onerror = () => {
      dropped = true;
      setConnected(false);
    };
    source.onmessage = (message) => receive(JSON.parse(message.data) as FeedItem);
    return () => {
      source.close();
      setConnected(false);
    };
  }, [paused, streams, receive]);

  const loadMore = useCallback(async () => {
    if (!current?.cursor) return;
    try {
      const page = await api<FeedPage>(`/events?${key}&cursor=${current.cursor}`);
      setState((old) =>
        old?.key === key
          ? { ...old, items: merge(old.items, page.items), cursor: page.next_cursor, moreError: undefined }
          : old,
      );
    } catch (error) {
      setState((old) => (old?.key === key ? { ...old, moreError: (error as ApiError).message } : old));
    }
  }, [current, key]);

  const setStatus = useCallback((id: number, status: TriageStatus) => {
    setState(
      (old) => old && { ...old, items: old.items.map((i) => (i.id === id ? { ...i, status } : i)) },
    );
  }, []);

  const stream: StreamState = !streams ? "off" : paused ? "paused" : connected ? "live" : "connecting";

  return {
    loading: !current,
    items: current?.items ?? [],
    total: current?.total ?? 0,
    hasMore: Boolean(current?.cursor),
    error: current?.error,
    moreError: current?.moreError,
    retry: () => setVersion((v) => v + 1),
    stream,
    loadMore,
    setStatus,
  };
}
