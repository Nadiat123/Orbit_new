import { CircleAlert, Loader2 } from "lucide-react";
import { Button } from "./Button.jsx";

export function Spinner({ label = "Loading…" }) {
  return (
    <div className="flex items-center gap-2 text-[13.5px] text-muted" role="status">
      <Loader2 className="size-4 animate-spin" />
      {label}
    </div>
  );
}

export function ErrorState({ error, onRetry }) {
  return (
    <div className="flex max-w-md flex-col items-start gap-3 rounded-[var(--radius-panel)] border border-[#f5c6cc] bg-danger-soft px-4 py-3.5">
      <div className="flex items-start gap-2 text-[14px] text-danger">
        <CircleAlert className="mt-0.5 size-4 shrink-0" />
        <span>{error?.message || String(error)}</span>
      </div>
      {onRetry && (
        <Button size="sm" variant="secondary" onClick={onRetry}>
          Try again
        </Button>
      )}
    </div>
  );
}

export function Logo({ compact = false }) {
  return (
    <div className="flex items-center gap-2.5">
      <svg viewBox="0 0 32 32" className="size-7" aria-hidden>
        <rect width="32" height="32" rx="7" fill="#17324D" />
        <ellipse cx="16" cy="16" rx="11" ry="5.2" fill="none" stroke="#8FD3D8" strokeWidth="1.8" transform="rotate(-28 16 16)" />
        <circle cx="16" cy="16" r="3.6" fill="#fff" />
        <circle cx="25.2" cy="11.1" r="2" fill="#8FD3D8" />
      </svg>
      {!compact && (
        <span className="text-[17px] font-semibold tracking-[0.14em] text-ink">ORBIT</span>
      )}
    </div>
  );
}
