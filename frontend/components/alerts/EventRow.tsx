import { LevelLabel, UnseenBadge } from "@/components/ui";
import { dayTime, FILL } from "@/lib/format";
import type { FeedItem } from "@/lib/types";

const STATUS_LABEL = { new: "", escalated: "Escalated", safe: "Marked safe", locked: "Locked" };

export default function EventRow({
  item,
  selected,
  onSelect,
}: {
  item: FeedItem;
  selected: boolean;
  onSelect: () => void;
}) {
  return (
    <li id={`event-${item.id}`} className="border-b border-line">
      <button
        type="button"
        aria-pressed={selected}
        onClick={onSelect}
        className={`w-full px-5 py-3.5 text-left ${selected ? "bg-accent" : "hover:bg-raised"}`}
      >
        <span className="flex items-center gap-2">
          <span
            className={`size-2.5 rounded-full ${FILL[item.level]} ${selected ? "ring-2 ring-black/50" : ""}`}
          />
          <span className="truncate text-sm font-semibold">{item.user_id}</span>
          <span className={`ml-auto text-[11px] ${selected ? "" : "text-muted"}`}>
            {dayTime(item.login_time)}
          </span>
        </span>
        <span className="mt-1 flex items-center gap-2 pl-[18px] text-xs">
          <span className="truncate">{item.title}</span>
          <span className="ml-auto whitespace-nowrap">
            {/* Severity colours are unreadable on the accent, so selected text stays white. */}
            {selected ? (
              <span className="font-medium">
                {item.level === "High" ? "Critical" : item.level === "Medium" ? "Medium" : "Normal"}
              </span>
            ) : (
              <LevelLabel level={item.level} />
            )}
            <span className="ml-2 font-semibold tabular-nums">{item.score}</span>
          </span>
        </span>
        <span className={`mt-1 block truncate pl-[18px] text-xs ${selected ? "" : "text-muted"}`}>
          {item.preview}
        </span>
        {(item.unseen_pattern || item.status !== "new") && (
          <span className="mt-1.5 flex items-center gap-2 pl-[18px]">
            {item.unseen_pattern && <UnseenBadge onAccent={selected} />}
            <span className={`text-[10px] ${selected ? "" : "text-muted"}`}>{STATUS_LABEL[item.status]}</span>
          </span>
        )}
      </button>
    </li>
  );
}
