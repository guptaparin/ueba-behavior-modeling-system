import { Icon, type IconName } from "@/components/ui";

export type View = "alerts" | "baselines" | "simulator" | "metrics";

const VIEWS: { id: View; label: string; icon: IconName }[] = [
  { id: "alerts", label: "Live Alerts", icon: "alerts" },
  { id: "baselines", label: "User Baselines", icon: "users" },
  { id: "simulator", label: "Attack Simulator", icon: "simulate" },
  { id: "metrics", label: "Model Metrics", icon: "metrics" },
];

export default function IconRail({ view, onView }: { view: View; onView: (view: View) => void }) {
  return (
    <div className="p-3">
      <nav aria-label="Views" className="flex h-full flex-col items-center gap-3 rounded-2xl bg-rail pt-5">
        <span className="mb-6 text-sm font-semibold tracking-wide">UEBA</span>
        {VIEWS.map(({ id, label, icon }) => (
          <button
            key={id}
            type="button"
            title={label}
            aria-label={label}
            aria-current={view === id ? "page" : undefined}
            onClick={() => onView(id)}
            className="relative flex w-full justify-center py-2.5"
          >
            {view === id && <span className="absolute inset-y-1 left-0 w-1 rounded-r bg-accent" />}
            <span
              className={`rounded-lg p-2 ${view === id ? "bg-accent text-white" : "text-neutral-300 hover:bg-white/10"}`}
            >
              <Icon name={icon} />
            </span>
          </button>
        ))}
      </nav>
    </div>
  );
}
