import { CircleAlert, CircleCheck, Info, X } from "lucide-react";
import { createContext, useCallback, useContext, useState } from "react";

const ToastCtx = createContext(() => {});

export function ToastProvider({ children }) {
  const [toasts, setToasts] = useState([]);
  const dismiss = useCallback((id) => setToasts((t) => t.filter((x) => x.id !== id)), []);
  const push = useCallback(
    (message, tone = "success", ms = 3200) => {
      const id = Math.random().toString(36).slice(2);
      setToasts((t) => [...t.slice(-1), { id, message, tone }]);
      if (ms) setTimeout(() => dismiss(id), tone === "error" ? ms * 1.6 : ms);
    },
    [dismiss],
  );
  const Icon = { success: CircleCheck, error: CircleAlert, info: Info };
  const color = { success: "text-teal", error: "text-danger", info: "text-ink" };
  return (
    <ToastCtx.Provider value={push}>
      {children}
      <div className="pointer-events-none fixed top-[68px] left-1/2 z-[60] flex w-[420px] -translate-x-1/2 flex-col gap-2" aria-live="polite">
        {toasts.map((t) => {
          const I = Icon[t.tone];
          return (
            <div
              key={t.id}
              className="pointer-events-auto flex items-start gap-2.5 rounded-[var(--radius-panel)] border border-line bg-surface px-3.5 py-3 text-[13.5px] shadow-[0_10px_30px_-10px_rgba(23,50,77,0.35)]"
            >
              <I className={`mt-px size-4 shrink-0 ${color[t.tone]}`} />
              <div className="flex-1 text-text">{t.message}</div>
              <button onClick={() => dismiss(t.id)} aria-label="Dismiss" className="text-faint hover:text-text">
                <X className="size-3.5" />
              </button>
            </div>
          );
        })}
      </div>
    </ToastCtx.Provider>
  );
}

export const useToast = () => useContext(ToastCtx);
