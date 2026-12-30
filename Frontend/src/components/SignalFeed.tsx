import type { Signal } from "@/types/dashboard";
import SignalBadge from "./SignalBadge";

interface SignalFeedItem {
  companyId: string;
  companyName: string;
  signal: Signal;
}

interface SignalFeedProps {
  items: SignalFeedItem[];
  onCompanyClick: (companyId: string) => void;
}

/**
 * Scrolling strip of the newest signals, newest first. The list is the
 * dashboard data fetched on page load, not a live stream, so it is labelled
 * "Latest signals" rather than "live". With reduced motion it stops
 * scrolling and becomes a plain horizontal scroller.
 */
const SignalFeed = ({ items, onCompanyClick }: SignalFeedProps) => {
  const doubled = [...items, ...items]; // duplicate for seamless loop

  return (
    <div className="border-b bg-card overflow-hidden">
      <div className="flex items-center gap-2 px-4 md:px-6 pt-3 pb-1">
        <span className="text-xs font-medium text-muted-foreground uppercase tracking-wider">Latest signals</span>
        <span className="text-xs text-muted-foreground font-mono tabular-nums">{items.length}</span>
      </div>
      {/* Edges fade out so items aren't cut hard against the page edge. */}
      <div className="overflow-hidden motion-reduce:overflow-x-auto motion-reduce:[scrollbar-width:thin] [mask-image:linear-gradient(to_right,transparent,black_24px,black_calc(100%-24px),transparent)]">
        {/* No padding or gap while it scrolls: the loop shifts by exactly -50%, so
            each copy must be exactly half the strip's width (item margins are
            symmetric). Padding is added only in the static reduced-motion mode. */}
        <div className="flex w-max animate-ticker hover:[animation-play-state:paused] motion-reduce:animate-none motion-reduce:px-3 md:motion-reduce:px-5">
          {doubled.map((item, i) => (
            <button
              key={i}
              onClick={() => onCompanyClick(item.companyId)}
              // The second copy only exists for the loop; keep it out of tab order.
              tabIndex={i >= items.length ? -1 : undefined}
              aria-hidden={i >= items.length ? true : undefined}
              className={`flex-shrink-0 flex items-center gap-3 px-3 py-2 m-1 rounded-md hover:bg-surface-hover transition-colors cursor-pointer ${i >= items.length ? "motion-reduce:hidden" : ""}`}
            >
              <SignalBadge type={item.signal.type} />
              <span className="text-sm font-medium text-foreground whitespace-nowrap">{item.companyName}</span>
              <span className="text-xs text-muted-foreground whitespace-nowrap max-w-[200px] truncate">{item.signal.description}</span>
              <span className="text-xs text-muted-foreground font-mono tabular-nums whitespace-nowrap">{item.signal.daysAgo}d ago</span>
            </button>
          ))}
        </div>
      </div>
    </div>
  );
};

export default SignalFeed;
