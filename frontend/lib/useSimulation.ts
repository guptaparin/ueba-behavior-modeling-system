"use client";

import { useEffect, useState } from "react";
import { ApiError, postJson } from "@/lib/api";
import type { Scenarios, SimParams, SimResult } from "@/lib/types";

const DEBOUNCE_MS = 150;

/** Uploaded data can have usual values outside the slider ranges, which the API would reject. */
function clamp(params: SimParams, ranges: Scenarios["ranges"]): SimParams {
  const out = { ...params };
  for (const [name, { min, max }] of Object.entries(ranges)) {
    const key = name as keyof SimParams;
    const value = out[key];
    if (typeof value === "number") Object.assign(out, { [key]: Math.min(Math.max(value, min), max) });
  }
  return out;
}

/** Previews a preset, then re-scores as it is tuned. Late responses are dropped. */
export function useSimulation(user: string | null, preset: string, ranges: Scenarios["ranges"] | undefined) {
  const key = `${user}|${preset}`;
  const [tuned, setTuned] = useState<{ key: string; params: SimParams }>();
  const [response, setResponse] = useState<{
    key: string;
    sent: SimParams | undefined;
    result?: SimResult;
    error?: string;
  }>();
  const sent = tuned?.key === key ? tuned.params : undefined;
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    if (!user) return;
    const controller = new AbortController();
    const timer = setTimeout(
      () => {
        postJson<SimResult>("/simulator/run", { user_id: user, preset, params: sent }, controller.signal).then(
          (result) => setResponse({ key, sent, result }),
          (error: ApiError) => {
            if (!controller.signal.aborted)
              setResponse((old) => ({ key, sent, result: old?.key === key ? old.result : undefined, error: error.message }));
          },
        );
      },
      sent ? DEBOUNCE_MS : 0,
    );
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [user, preset, key, sent, attempt]);

  const current = response?.key === key ? response : undefined;
  const values = sent ?? (current?.result && ranges ? clamp(current.result.params, ranges) : undefined);

  return {
    key: `${key}|${JSON.stringify(sent ?? null)}`,
    values,
    result: current?.result,
    error: current?.error,
    pending: !current || current.sent !== sent,
    /** What the preview was scored from; saving must send the same, not the clamped slider values. */
    sent,
    retry: () => setAttempt((a) => a + 1),
    tune: (patch: Partial<SimParams>) => {
      if (values && ranges) setTuned({ key, params: clamp({ ...values, ...patch }, ranges) });
    },
    reset: () => setTuned(undefined),
  };
}
