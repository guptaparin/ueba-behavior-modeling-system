"use client";

import { useEffect, useRef, useState } from "react";
import { Icon } from "@/components/ui";
import { api, API, ApiError, type RowError } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import type { DatasetRow, ImportResult } from "@/lib/types";

const MAX_BYTES = 20 * 1024 * 1024;

type Outcome = { result: ImportResult } | { message: string; rows: RowError[] };

export default function DataDialog({ onClose, onChanged }: { onClose: () => void; onChanged: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [version, setVersion] = useState(0);
  const datasets = useApi<DatasetRow[]>("/datasets", version);
  const [busy, setBusy] = useState(false);
  const [outcome, setOutcome] = useState<Outcome>();

  useEffect(() => {
    dialog.current?.showModal();
  }, []);

  const run = async (work: () => Promise<Outcome | undefined>) => {
    setBusy(true);
    setOutcome(undefined);
    try {
      setOutcome(await work());
      setVersion((v) => v + 1);
      onChanged();
    } catch (e) {
      const error = e as ApiError;
      setOutcome({ message: error.message, rows: error.rows });
    } finally {
      setBusy(false);
    }
  };

  const upload = (file: File) =>
    run(async () => {
      if (file.size > MAX_BYTES) return { message: "The file is larger than 20 MB.", rows: [] };
      const form = new FormData();
      form.append("file", file);
      return { result: await api<ImportResult>("/datasets", { method: "POST", body: form }) };
    });

  const activate = (id: number) =>
    run(async () => {
      await api(`/datasets/${id}/activate`, { method: "POST" });
      return undefined;
    });

  return (
    <dialog
      ref={dialog}
      onClose={onClose}
      aria-labelledby="data-title"
      className="m-auto max-h-[85dvh] w-[34rem] overflow-y-auto rounded-xl border border-line bg-raised p-6 text-white backdrop:bg-black/70"
    >
      <div className="flex items-center justify-between">
        <h2 id="data-title" className="text-lg font-semibold">
          Data
        </h2>
        <button type="button" onClick={() => dialog.current?.close()} aria-label="Close">
          <Icon name="close" />
        </button>
      </div>

      <h3 className="mt-4 text-sm font-semibold">Upload a CSV of login sessions</h3>
      <p className="mt-1 text-xs text-muted">
        Up to 20 MB and 50,000 rows. The file stays on this machine.{" "}
        <a href={`${API}/datasets/template`} className="text-accent underline">
          Download template
        </a>
      </p>
      <input
        type="file"
        accept=".csv,text/csv"
        aria-label="CSV file"
        disabled={busy}
        onChange={(e) => {
          const file = e.target.files?.[0];
          e.target.value = "";
          if (file) upload(file);
        }}
        className="mt-3 w-full text-xs file:mr-3 file:rounded-lg file:border-0 file:bg-accent file:px-3 file:py-2 file:text-xs file:font-medium file:text-white"
      />

      <div aria-live="polite" className="mt-3 text-xs">
        {busy && <p>Working… training on a large file can take a while.</p>}
        {outcome && "result" in outcome && (
          <div className="space-y-1 border-t border-line pt-3">
            <p className="font-semibold text-normal">
              Imported {outcome.result.rows_imported.toLocaleString("en")} sessions
              {outcome.result.rows_skipped > 0 && `, skipped ${outcome.result.rows_skipped}`}. This is now the
              active dataset.
            </p>
            <p>{outcome.result.note}</p>
            {outcome.result.unknown_locations.length > 0 && (
              <p className="text-medium">
                No coordinates for {outcome.result.unknown_locations.join(", ")}: distance and travel checks are
                skipped there.
              </p>
            )}
            <Rows rows={outcome.result.errors} />
          </div>
        )}
        {outcome && "message" in outcome && (
          <div role="alert" className="border-t border-line pt-3">
            <p className="font-semibold text-critical">{outcome.message}</p>
            <Rows rows={outcome.rows} />
          </div>
        )}
      </div>

      <h3 className="mt-5 text-sm font-semibold">Datasets</h3>
      {datasets.error && <p className="text-xs text-critical">{datasets.error.message}</p>}
      <ul className="text-xs">
        {datasets.data?.map((d) => (
          <li key={d.id} className="flex items-center gap-3 border-b border-line py-2.5">
            <span className="min-w-0">
              <span className="block truncate">{d.name}</span>
              <span className="text-muted">
                {d.kind === "synthetic" ? "Synthetic demo" : "Upload"} · {d.events.toLocaleString("en")} events
              </span>
            </span>
            {d.is_active ? (
              <span className="ml-auto text-accent">Active</span>
            ) : (
              <button
                type="button"
                disabled={busy}
                onClick={() => activate(d.id)}
                className="ml-auto rounded-lg bg-raised-2 px-3 py-1.5 hover:bg-accent disabled:opacity-50"
              >
                Switch to
              </button>
            )}
          </li>
        ))}
      </ul>
    </dialog>
  );
}

function Rows({ rows }: { rows: RowError[] }) {
  if (!rows.length) return null;
  return (
    <ul className="mt-2 max-h-32 overflow-y-auto text-muted">
      {rows.map((row, i) => (
        <li key={i}>
          Line {row.line}: {row.error}
        </li>
      ))}
    </ul>
  );
}
