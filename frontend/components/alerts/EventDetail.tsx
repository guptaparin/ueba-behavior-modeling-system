"use client";

import { useState } from "react";
import { ComparisonTable, Reasons, Score } from "@/components/alerts/Explanation";
import { ErrorNote, Icon, Note, ToolButton, UnseenBadge, type IconName } from "@/components/ui";
import { ApiError, postJson } from "@/lib/api";
import { dayTime } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import type { EventDetail as Detail, TriageAction, TriageStatus } from "@/lib/types";

const ACTIONS: { action: TriageAction; label: string; icon: IconName; status: TriageStatus }[] = [
  { action: "escalate", label: "Escalate", icon: "escalate", status: "escalated" },
  { action: "mark_safe", label: "Mark safe", icon: "safe", status: "safe" },
  { action: "lock_user", label: "Lock user", icon: "lock", status: "locked" },
  { action: "reopen", label: "Reopen", icon: "reopen", status: "new" },
];

const HISTORY: Record<TriageAction, string> = {
  escalate: "Escalated",
  mark_safe: "Marked safe",
  lock_user: "User lock recorded",
  reopen: "Reopened",
};

export default function EventDetail({
  id,
  onStatus,
  onSimulate,
}: {
  id: number | null;
  onStatus: (id: number, status: TriageStatus) => void;
  onSimulate: (user: string | null) => void;
}) {
  const [version, setVersion] = useState(0);
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<{ id: number; message: string }>();
  const { data, error, retry } = useApi<Detail>(id === null ? null : `/events/${id}`, version);

  const triage = async (action: TriageAction) => {
    if (id === null) return;
    setBusy(true);
    setFailure(undefined);
    try {
      const result = await postJson<{ status: TriageStatus }>(`/events/${id}/triage`, { action });
      onStatus(id, result.status);
      setVersion((v) => v + 1);
    } catch (e) {
      setFailure({ id, message: (e as ApiError).message });
    } finally {
      setBusy(false);
    }
  };

  return (
    <section aria-label="Event detail" className="flex min-h-0 flex-col">
      <header className="flex items-center gap-1 border-b border-line px-4 py-4">
        {ACTIONS.map((a) => (
          <ToolButton
            key={a.action}
            icon={a.icon}
            disabled={!data || busy || data.status === a.status}
            onClick={() => triage(a.action)}
          >
            {a.label}
          </ToolButton>
        ))}
        <button
          type="button"
          onClick={() => onSimulate(data?.user_id ?? null)}
          title="Simulate attack"
          className="ml-auto flex items-center gap-2 rounded-lg bg-accent px-3 py-1.5 text-xs font-medium whitespace-nowrap"
        >
          <Icon name="simulate" className="size-4" />
          Simulate attack
        </button>
      </header>

      <div className="min-h-0 flex-1 overflow-y-auto">
        {id === null ? (
          <Note title="Select an event">Its score, baseline comparison and reasons appear here.</Note>
        ) : error ? (
          <ErrorNote title="Couldn't load this event" onRetry={retry}>
            {error.message}
          </ErrorNote>
        ) : !data ? (
          <Note title="Scoring details…" />
        ) : (
          <article className="space-y-7 px-7 py-6">
            <div>
              <h2 className="text-lg font-semibold">{data.user_id}</h2>
              <p className="text-sm">{data.title}</p>
              <p className="mt-1 text-xs text-muted">
                {dayTime(data.login_time)} to {dayTime(data.logout_time)} · {data.location} · {data.device} ·{" "}
                {data.ip_address}
              </p>
              {data.unseen_pattern && (
                <p className="mt-2">
                  <UnseenBadge />
                </p>
              )}
            </div>
            {failure?.id === data.id && (
              <p role="alert" className="text-xs text-critical">
                {failure.message}
              </p>
            )}
            <Score result={data} />
            <ComparisonTable result={data} />
            <Reasons result={data} />
            {data.history.length > 0 && (
              <section>
                <h2 className="mb-2 text-sm font-semibold">Triage history</h2>
                <ul className="space-y-1 text-xs text-muted">
                  {data.history.map((entry, i) => (
                    <li key={i}>
                      {HISTORY[entry.action]} · {entry.at.slice(0, 16).replace("T", " ")}
                    </li>
                  ))}
                </ul>
                <p className="mt-2 text-[11px] text-muted">
                  Recorded in this app only. No real account is locked and the models don&apos;t change.
                </p>
              </section>
            )}
          </article>
        )}
      </div>
    </section>
  );
}
