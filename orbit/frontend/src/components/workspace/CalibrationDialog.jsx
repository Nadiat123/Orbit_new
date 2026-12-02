import { useEffect, useState } from "react";
import { imagePixelDistance } from "../../lib/viewport.js";
import { Button } from "../ui/Button.jsx";
import { Modal } from "../ui/Modal.jsx";

export function CalibrationDialog({ segment, image, onSave, onCancel, busy, error }) {
  const [distance, setDistance] = useState("");
  const [unit, setUnit] = useState("m");
  useEffect(() => setDistance(""), [segment]);
  const px = segment ? imagePixelDistance(segment.a, segment.b, image) : 0;
  const num = Number(distance);
  const valid = Number.isFinite(num) && num > 0;

  return (
    <Modal
      open={!!segment}
      title="Set map scale"
      onClose={onCancel}
      footer={
        <>
          <Button variant="secondary" onClick={onCancel}>
            Cancel
          </Button>
          <Button variant="primary" disabled={!valid} loading={busy} onClick={() => onSave({ distance: num, unit })}>
            Save scale
          </Button>
        </>
      }
    >
      <form
        onSubmit={(e) => {
          e.preventDefault();
          if (valid) onSave({ distance: num, unit });
        }}
      >
        <p className="text-[14px] text-muted">
          The line you drew is <span className="num text-text">{px.toFixed(0)} px</span> on the floor plan. How long is it in reality?
        </p>
        <div className="mt-3 flex gap-2">
          <input
            className="field num"
            type="number"
            step="any"
            min="0"
            inputMode="decimal"
            placeholder="e.g. 5"
            value={distance}
            onChange={(e) => setDistance(e.target.value)}
            aria-label="Real distance"
          />
          <select className="field w-28" value={unit} onChange={(e) => setUnit(e.target.value)} aria-label="Unit">
            <option value="m">metres</option>
            <option value="ft">feet</option>
          </select>
        </div>
        {valid && (
          <p className="mt-2 text-[12.5px] text-faint">
            Scale: <span className="num">{((num * (unit === "ft" ? 0.3048 : 1)) / px * 100).toFixed(2)} cm</span> per pixel
          </p>
        )}
        {error && <p className="mt-2 text-[13px] text-danger">{error}</p>}
        <button type="submit" hidden />
      </form>
    </Modal>
  );
}
