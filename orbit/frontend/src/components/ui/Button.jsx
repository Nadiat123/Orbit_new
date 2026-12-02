import { Loader2 } from "lucide-react";

const VARIANTS = {
  primary: "bg-ink text-white hover:bg-ink-2 disabled:bg-ink/40",
  accent: "bg-teal text-white hover:bg-teal-strong disabled:bg-teal/40",
  secondary: "bg-surface text-text border border-line-strong hover:bg-panel hover:border-faint disabled:text-faint",
  ghost: "text-muted hover:bg-black/5 hover:text-text disabled:text-faint",
  danger: "bg-danger text-white hover:bg-[#93192a] disabled:bg-danger/40",
  "danger-ghost": "text-danger hover:bg-danger-soft disabled:text-faint",
  demo: "bg-demo-soft text-demo border border-demo-line hover:bg-[#ffeac2] disabled:opacity-50",
};

const SIZES = {
  sm: "h-7 px-2.5 text-[13px] gap-1.5",
  md: "h-8.5 px-3 text-[13.5px] gap-2",
  lg: "h-10 px-4 text-[14.5px] gap-2",
};

export function Button({ variant = "secondary", size = "md", icon: Icon, loading, className = "", children, ...rest }) {
  return (
    <button
      className={`inline-flex shrink-0 items-center justify-center rounded-[var(--radius-control)] font-medium whitespace-nowrap transition-colors ${VARIANTS[variant]} ${SIZES[size]} ${className}`}
      disabled={loading || rest.disabled}
      {...rest}
    >
      {loading ? <Loader2 className="size-4 animate-spin" /> : Icon ? <Icon className="size-4" strokeWidth={1.9} /> : null}
      {children}
    </button>
  );
}

export function IconButton({ icon: Icon, label, active, className = "", size = "md", ...rest }) {
  const dim = size === "sm" ? "size-7" : "size-9";
  return (
    <button
      aria-label={label}
      title={label}
      aria-pressed={active}
      className={`inline-flex ${dim} items-center justify-center rounded-[var(--radius-control)] transition-colors ${
        active ? "bg-ink text-white" : "text-muted hover:bg-black/5 hover:text-text disabled:text-faint/60"
      } ${className}`}
      {...rest}
    >
      <Icon className="size-[18px]" strokeWidth={1.8} />
    </button>
  );
}
