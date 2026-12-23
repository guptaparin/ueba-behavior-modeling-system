import { SectionTitle } from "@/components/ui";
import { bandsText, SEVERITY, TEXT } from "@/lib/format";
import type { Explained } from "@/lib/types";

const SHOWN = 6;

export function Score({ result }: { result: Explained }) {
  const scale = `${bandsText(result.thresholds)}. Cut-offs tuned on validation data.`;
  return (
    <div className="flex flex-wrap items-center gap-x-6 gap-y-2">
      <p title={scale} className={`text-6xl font-semibold tabular-nums ${TEXT[result.level]}`}>
        {result.score}
        <span className="text-base font-normal text-muted"> / 100</span>
      </p>
      <div className="space-y-1 text-xs text-muted">
        <p className={`text-base font-semibold ${TEXT[result.level]}`}>{SEVERITY[result.level]} risk</p>
        <p>
          Random Forest {(70 * result.rf_risk).toFixed(1)} of 70 · Isolation Forest{" "}
          {(30 * result.iso_percentile).toFixed(1)} of 30
        </p>
        <p title={scale} className="text-[11px]">
          {bandsText(result.thresholds)}
        </p>
        {result.limited_history && <p>Limited history: compared with the whole population.</p>}
      </div>
    </div>
  );
}

export function ComparisonTable({ result }: { result: Explained }) {
  return (
    <section>
      <SectionTitle>Baseline vs. this session</SectionTitle>
      <table className="w-full table-fixed text-left text-xs">
        <thead className="text-muted">
          <tr className="border-b border-line">
            <th className="w-1/4 py-2 pr-3 font-normal">Signal</th>
            <th className="py-2 pr-3 font-normal">Usual</th>
            <th className="py-2 font-normal">This session</th>
          </tr>
        </thead>
        <tbody>
          {result.comparison.map((row) => (
            <tr key={row.label} className="border-b border-line align-top">
              <th scope="row" className="py-2 pr-3 font-normal text-muted">
                {row.label}
              </th>
              <td className="py-2 pr-3 break-words">{row.usual}</td>
              <td className={`py-2 break-words ${row.unusual ? "font-semibold text-medium" : ""}`}>
                {row.current}
                {row.unusual && <span className="ml-2 text-[10px] font-normal">unusual</span>}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

const signed = (points: number) => `${points > 0 ? "+" : points < 0 ? "−" : ""}${Math.abs(points).toFixed(1)}`;

/** SHAP contributions. Start + reasons + other factors + Isolation Forest = score. */
export function Reasons({ result }: { result: Explained }) {
  const { base_points, iso_points, contributions } = result.explanation;
  const ranked = [...contributions].sort((a, b) => Math.abs(b.points) - Math.abs(a.points));
  const shown = ranked.slice(0, SHOWN);
  const rest = ranked.slice(SHOWN).reduce((sum, c) => sum + c.points, 0);
  const largest = Math.max(...shown.map((c) => Math.abs(c.points)), iso_points, 1);

  const rows = [
    ...shown.map((c) => ({ key: c.feature, label: c.reason, points: c.points })),
    { key: "other", label: "All other factors", points: rest },
    { key: "iso", label: "Isolation Forest: how unusual overall", points: iso_points },
  ];

  return (
    <section>
      <SectionTitle>Why this score</SectionTitle>
      <ul className="text-xs">
        <li className="flex justify-between border-b border-line py-2 text-muted">
          <span>Average starting point</span>
          <span className="tabular-nums">{base_points.toFixed(1)}</span>
        </li>
        {rows.map((row) => (
          <li key={row.key} className="grid grid-cols-[1fr_7rem_3.5rem] items-center gap-3 border-b border-line py-2">
            <span>{row.label}</span>
            <span aria-hidden="true" className="h-1.5">
              <span
                className={`block h-full rounded-r ${row.points > 0 ? "bg-accent" : "bg-neutral-600"}`}
                style={{ width: `${(Math.abs(row.points) / largest) * 100}%` }}
              />
            </span>
            <span className="text-right tabular-nums">{signed(row.points)}</span>
          </li>
        ))}
        <li className="flex justify-between py-2 font-semibold">
          <span>Score</span>
          <span className="tabular-nums">{result.raw_score.toFixed(1)}</span>
        </li>
      </ul>
      <p className="text-[11px] text-muted">Purple bars raise the score; grey bars lower it.</p>
    </section>
  );
}
