import { ImageUp } from "lucide-react";
import { useRef, useState } from "react";
import { Button } from "../ui/Button.jsx";

export const ACCEPTED = ["image/png", "image/jpeg"];

export function validateImageFile(file) {
  if (!file) return "Choose a file to import.";
  if (!ACCEPTED.includes(file.type) && !/\.(png|jpe?g)$/i.test(file.name)) return `“${file.name}” isn't a PNG or JPG.`;
  if (file.size > 15 * 1024 * 1024) return "Floor plans must be under 15 MB.";
  return null;
}

export function FloorPlanDropzone({ onFile, busy, error, disabled }) {
  const input = useRef(null);
  const [over, setOver] = useState(false);
  return (
    <div className="flex h-full items-center justify-center bg-canvas p-8">
      <div
        onDragOver={(e) => {
          e.preventDefault();
          setOver(true);
        }}
        onDragLeave={() => setOver(false)}
        onDrop={(e) => {
          e.preventDefault();
          setOver(false);
          if (!disabled) onFile(e.dataTransfer.files?.[0]);
        }}
        className={`flex w-full max-w-lg flex-col items-center rounded-[var(--radius-panel)] border-2 border-dashed px-10 py-12 text-center transition-colors ${
          over ? "border-teal bg-teal-soft" : "border-line-strong bg-surface"
        }`}
      >
        <ImageUp className="size-9 text-teal" strokeWidth={1.5} />
        <h2 className="mt-3 text-[17px] font-semibold text-ink">Import the floor plan</h2>
        <p className="mt-1 max-w-sm text-[14px] text-muted">Drop a PNG or JPG of the space you're surveying. It's stored with this survey on your laptop.</p>
        <Button variant="primary" className="mt-5" loading={busy} disabled={disabled} onClick={() => input.current?.click()}>
          Choose image
        </Button>
        <input
          ref={input}
          type="file"
          accept=".png,.jpg,.jpeg,image/png,image/jpeg"
          hidden
          onChange={(e) => {
            onFile(e.target.files?.[0]);
            e.target.value = "";
          }}
        />
        {disabled && <p className="mt-4 text-[13px] text-muted">Choose a survey mode before importing the plan.</p>}
        {error && <p className="mt-4 text-[13.5px] text-danger">{error}</p>}
        <p className="mt-5 text-[12.5px] text-faint">
          No plan handy? <code className="num">python -m app.seed_demo --floorplan-only plan.png</code> writes a sample.
        </p>
      </div>
    </div>
  );
}
