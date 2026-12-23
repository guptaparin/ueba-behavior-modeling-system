"use client";

import { useEffect, useState } from "react";
import { api, ApiError } from "@/lib/api";

/**
 * GET `path`. Bumping `version` refetches while the old data stays on screen;
 * data for a different path is never returned.
 */
export function useApi<T>(path: string | null, version = 0) {
  const [state, setState] = useState<{ path: string; data?: T; error?: ApiError }>();

  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    if (path === null) return;
    const controller = new AbortController();
    api<T>(path, { signal: controller.signal }).then(
      (data) => setState({ path, data }),
      (error: ApiError) => {
        if (!controller.signal.aborted) setState({ path, error });
      },
    );
    return () => controller.abort();
  }, [path, version, attempt]);

  const current = state?.path === path ? state : undefined;
  return { data: current?.data, error: current?.error, retry: () => setAttempt((a) => a + 1) };
}
