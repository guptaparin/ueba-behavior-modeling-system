import type { Scenarios, SimParams } from "@/lib/types";

const hhmm = (hour: number) => {
  const minutes = Math.round(hour * 60) % (24 * 60);
  return `${String(Math.floor(minutes / 60)).padStart(2, "0")}:${String(minutes % 60).padStart(2, "0")}`;
};

export default function Controls({
  values,
  hour,
  ranges,
  locations,
  onChange,
  onReset,
}: {
  values: SimParams;
  /** The login hour actually scored; a travel gap overrides the chosen one. */
  hour: number;
  ranges: Scenarios["ranges"];
  locations: string[];
  onChange: (patch: Partial<SimParams>) => void;
  onReset: () => void;
}) {
  const gap = values.travel_gap_hours;
  const cities = locations.includes(values.location) ? locations : [values.location, ...locations];

  return (
    <form className="space-y-4" onSubmit={(e) => e.preventDefault()}>
      <div className="flex items-baseline justify-between">
        <h2 className="text-sm font-semibold">Tune the session</h2>
        <button type="button" onClick={onReset} className="text-xs text-accent">
          Reset preset
        </button>
      </div>

      {/* Moving the hour drops the travel gap, which would otherwise decide the login time. */}
      <Slider
        label="Login hour"
        shown={hhmm(hour)}
        value={hour}
        {...ranges.hour}
        step={0.25}
        onChange={(v) => onChange({ hour: v, travel_gap_hours: null })}
      />
      <Slider
        label="Session length"
        shown={`${values.duration_hours.toFixed(1)} h`}
        value={values.duration_hours}
        {...ranges.duration_hours}
        step={0.1}
        onChange={(v) => onChange({ duration_hours: v })}
      />
      <Slider
        label="Failed attempts"
        shown={String(values.failed_attempts)}
        value={values.failed_attempts}
        {...ranges.failed_attempts}
        onChange={(v) => onChange({ failed_attempts: v })}
      />
      <Slider
        label="Files accessed"
        shown={values.files_accessed.toLocaleString("en")}
        value={values.files_accessed}
        {...ranges.files_accessed}
        curved
        onChange={(v) => onChange({ files_accessed: Math.round(v) })}
      />
      <Slider
        label="Data transferred"
        shown={`${Math.round(values.data_mb).toLocaleString("en")} MB`}
        value={values.data_mb}
        {...ranges.data_mb}
        curved
        onChange={(v) => onChange({ data_mb: Math.round(v) })}
      />
      <Slider
        label="Sensitive files"
        shown={String(values.sensitive_files)}
        value={values.sensitive_files}
        {...ranges.sensitive_files}
        onChange={(v) => onChange({ sensitive_files: v })}
      />

      <Select label="Location" value={values.location} onChange={(v) => onChange({ location: v })}>
        {cities.map((city) => (
          <option key={city}>{city}</option>
        ))}
      </Select>
      <div className="grid grid-cols-2 gap-3">
        <Select label="Device" value={values.device} onChange={(v) => onChange({ device: v as SimParams["device"] })}>
          <option value="usual">Usual</option>
          <option value="new">Unknown</option>
        </Select>
        <Select label="IP range" value={values.ip} onChange={(v) => onChange({ ip: v as SimParams["ip"] })}>
          <option value="usual">Usual</option>
          <option value="new">New</option>
        </Select>
      </div>

      <label className="flex items-center gap-2 text-xs">
        <input
          type="checkbox"
          checked={gap !== null}
          onChange={(e) => onChange(e.target.checked ? { travel_gap_hours: 1 } : { travel_gap_hours: null, hour })}
          className="accent-accent"
        />
        Login soon after the last session
      </label>
      {gap !== null && (
        <Slider
          label="Hours since last logout"
          shown={`${gap.toFixed(2)} h`}
          value={gap}
          {...ranges.travel_gap_hours}
          step={0.25}
          onChange={(v) => onChange({ travel_gap_hours: v })}
        />
      )}
    </form>
  );
}

/** `curved` gives fine control at small values on a very long range. */
function Slider({
  label,
  shown,
  value,
  min,
  max,
  step = 1,
  curved = false,
  onChange,
}: {
  label: string;
  shown: string;
  value: number;
  min: number;
  max: number;
  step?: number;
  curved?: boolean;
  onChange: (value: number) => void;
}) {
  return (
    <label className="block text-xs">
      <span className="flex justify-between">
        <span className="text-muted">{label}</span>
        <span className="tabular-nums">{shown}</span>
      </span>
      <input
        type="range"
        min={curved ? 0 : min}
        max={curved ? 1000 : max}
        step={curved ? 1 : step}
        value={curved ? Math.round(Math.sqrt(value / max) * 1000) : value}
        aria-valuetext={shown}
        onChange={(e) => {
          const position = Number(e.target.value);
          onChange(curved ? (position / 1000) ** 2 * max : position);
        }}
        className="mt-1 w-full accent-accent"
      />
    </label>
  );
}

function Select({
  label,
  value,
  onChange,
  children,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  children: React.ReactNode;
}) {
  return (
    <label className="block text-xs text-muted">
      {label}
      <select
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="mt-1 w-full rounded-lg bg-raised px-2 py-2 text-xs text-white"
      >
        {children}
      </select>
    </label>
  );
}
