"use client";

import { ErrorNote, Icon, LevelLabel, Note, SectionTitle } from "@/components/ui";
import { bands, FILL, percent, SEVERITY } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import type { Health, Level, Metrics, Thresholds } from "@/lib/types";

const LEVELS: Level[] = ["Low", "Medium", "High"];

const words = (name: string) => name.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase());

const FEATURES: Record<string, string> = {
  login_hour_dev: "Login hour vs. usual",
  weekend_dev: "Unusual weekend login",
  duration_dev: "Session length vs. usual",
  failed_attempts: "Failed attempts",
  new_device: "New device",
  new_ip_range: "New IP range",
  new_location: "New location",
  distance_km: "Distance from usual location",
  travel_speed_kmh: "Travel speed since last session",
  files_dev: "Files accessed vs. usual",
  data_dev: "Data transferred vs. usual",
  sensitive_excess: "Extra sensitive files",
  days_since_login: "Days since last login",
};

export default function MetricsView({
  dataset,
  onOpenData,
}: {
  dataset: NonNullable<Health["dataset"]>;
  onOpenData: () => void;
}) {
  const { data, error, retry } = useApi<Metrics>("/metrics");
  const source = !data
    ? ""
    : data.data === "synthetic"
      ? "Synthetic data: these numbers describe generated activity, not real-world accuracy."
      : data.accuracy_available
        ? "Measured on the labelled rows of your uploaded file."
        : "Uploaded file.";

  return (
    <>
      <section aria-label="Headline metrics" className="flex min-h-0 flex-col border-r border-line">
        <header className="flex items-center justify-between px-5 pt-6 pb-3">
          <h1 className="text-2xl font-semibold">Model Metrics</h1>
          <button
            type="button"
            onClick={onOpenData}
            aria-label="Datasets and CSV upload"
            title="Datasets and CSV upload"
            className="rounded-full bg-accent p-2"
          >
            <Icon name="plus" className="size-4" />
          </button>
        </header>
        <div className="min-h-0 flex-1 overflow-y-auto border-t border-line">
          <Stat label="Dataset" value={dataset.name} small />
          {data?.accuracy_available && (
            <>
              <Stat label="Critical recall" value={percent(data.per_class.High.recall)} hint="Share of attacks caught as Critical" />
              <Stat label="Critical precision" value={percent(data.per_class.High.precision)} hint="Share of Critical alerts that were attacks" />
              <Stat label="PR-AUC, Critical" value={data.pr_auc_high?.toFixed(3) ?? "n/a"} />
              <Stat
                label="False alerts per 1,000 normal sessions"
                value={data.false_alerts_per_1000?.toFixed(0) ?? "n/a"}
              />
              <Stat
                label="Unseen Pattern badge on normal sessions"
                value={percent(data.unseen_badge_rate_normal)}
              />
            </>
          )}
        </div>
      </section>

      <section aria-label="Evaluation" className="min-h-0 overflow-y-auto">
        {error ? (
          <ErrorNote title="Couldn't load metrics" onRetry={retry}>
            {error.message}
          </ErrorNote>
        ) : !data ? (
          <Note title="Loading metrics…" />
        ) : (
          <article className="space-y-8 px-7 py-6">
            <p className="rounded-lg bg-raised px-4 py-3 text-xs">{source}</p>
            <ScoreBands thresholds={data.thresholds} />
            {!data.accuracy_available ? (
              <p className="text-sm text-muted">{data.reason}</p>
            ) : (
              <>
                <section>
                  <SectionTitle>Per class, {data.test_sessions.toLocaleString("en")} held-out sessions</SectionTitle>
                  <Table head={["Class", "Precision", "Recall", "F1", "Sessions"]}>
                    {LEVELS.map((level) => {
                      const row = data.per_class[level];
                      return (
                        <tr key={level} className="border-b border-line">
                          <th scope="row" className="py-2 text-left">
                            <LevelLabel level={level} />
                          </th>
                          <Cell>{percent(row.precision)}</Cell>
                          <Cell>{percent(row.recall)}</Cell>
                          <Cell>{row.f1?.toFixed(3) ?? "n/a"}</Cell>
                          <Cell>{row.support}</Cell>
                        </tr>
                      );
                    })}
                  </Table>
                </section>

                <section>
                  <SectionTitle>Confusion matrix</SectionTitle>
                  <Table head={["Actual \\ predicted", ...LEVELS.map((l) => SEVERITY[l])]}>
                    {data.confusion_matrix.map((row, i) => {
                      const total = row.reduce((a, b) => a + b, 0) || 1;
                      return (
                        <tr key={LEVELS[i]}>
                          <th scope="row" className="py-1 text-left font-normal">
                            {SEVERITY[LEVELS[i]]}
                          </th>
                          {row.map((count, j) => (
                            <td key={j} className="p-px">
                              {/* One hue, stronger for a larger share of the actual class. */}
                              <div
                                className="rounded py-3 text-center font-semibold tabular-nums"
                                style={{
                                  background: `color-mix(in srgb, var(--color-accent) ${Math.round((count / total) * 100)}%, var(--color-raised))`,
                                }}
                              >
                                {count}
                              </div>
                            </td>
                          ))}
                        </tr>
                      );
                    })}
                  </Table>
                </section>

                {Object.keys(data.leave_one_attack_out).length > 0 && (
                  <section>
                    <SectionTitle>Attacks the model never trained on</SectionTitle>
                    <p className="mb-2 text-xs text-muted">
                      The Random Forest is retrained without one attack type, then tested on it.
                    </p>
                    <Table head={["Held-out attack", "Events", "Flagged", "Critical", "Flagged or badged"]}>
                      {Object.entries(data.leave_one_attack_out).map(([attack, r]) => (
                        <tr key={attack} className="border-b border-line">
                          <th scope="row" className="py-2 text-left font-normal">
                            {words(attack)}
                          </th>
                          <Cell>{r.events}</Cell>
                          <Cell>{percent(r.flagged)}</Cell>
                          <Cell>{percent(r.critical)}</Cell>
                          <Cell>{percent(r.flagged_or_badged)}</Cell>
                        </tr>
                      ))}
                    </Table>
                  </section>
                )}

                <Importance values={data.feature_importance} />
              </>
            )}
          </article>
        )}
      </section>
    </>
  );
}

function ScoreBands({ thresholds }: { thresholds: Thresholds }) {
  const { medium, high } = thresholds;
  const range = bands(thresholds);
  const width: Record<Level, number> = { Low: medium, Medium: high - medium, High: 101 - high };
  return (
    <section>
      <SectionTitle>How a score becomes a severity</SectionTitle>
      <ul className="flex gap-0.5">
        {LEVELS.map((level) => (
          <li key={level} className="min-w-0" style={{ flexGrow: width[level], flexBasis: 0 }}>
            <span aria-hidden="true" className={`block h-2 rounded ${FILL[level]}`} />
            <LevelLabel level={level} className="mt-1.5 block text-xs" />
            <span className="block text-lg font-semibold tabular-nums">{range[level]}</span>
          </li>
        ))}
      </ul>
      <p className="mt-2 text-xs text-muted">
        Score = 70 × Random Forest risk + 30 × Isolation Forest percentile. The cut-offs were tuned on
        validation data, so they are not round numbers: a score of {medium - 1} is still {SEVERITY.Low}.
      </p>
    </section>
  );
}

function Stat({ label, value, hint, small }: { label: string; value: string; hint?: string; small?: boolean }) {
  return (
    <div className="border-b border-line px-5 py-3.5">
      <p className="text-[11px] text-muted">{label}</p>
      <p className={`font-semibold break-words ${small ? "text-sm" : "text-2xl"}`}>{value}</p>
      {hint && <p className="text-[11px] text-muted">{hint}</p>}
    </div>
  );
}

function Table({ head, children }: { head: string[]; children: React.ReactNode }) {
  return (
    <table className="w-full text-xs">
      <thead className="text-muted">
        <tr className="border-b border-line">
          {head.map((h, i) => (
            <th key={h} className={`py-2 font-normal ${i ? "text-right" : "text-left"}`}>
              {h}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>{children}</tbody>
    </table>
  );
}

function Cell({ children }: { children: React.ReactNode }) {
  return <td className="py-2 text-right tabular-nums">{children}</td>;
}

function Importance({ values }: { values: Record<string, number> }) {
  const rows = Object.entries(values).sort((a, b) => b[1] - a[1]);
  const largest = rows[0]?.[1] || 1;
  return (
    <section>
      <SectionTitle>What the Random Forest relies on</SectionTitle>
      <ul className="text-xs">
        {rows.map(([name, value]) => (
          <li key={name} className="grid grid-cols-[13rem_1fr_3rem] items-center gap-3 py-1.5">
            <span>{FEATURES[name] ?? words(name)}</span>
            <span aria-hidden="true" className="h-2.5">
              <span className="block h-full rounded-r bg-accent" style={{ width: `${(value / largest) * 100}%` }} />
            </span>
            <span className="text-right tabular-nums">{percent(value)}</span>
          </li>
        ))}
      </ul>
    </section>
  );
}
