import { useState } from "react";
import { api } from "../../api/client.js";
import { Button } from "../ui/Button.jsx";
import { Modal } from "../ui/Modal.jsx";

export function CreateSurveyDialog({ open, onClose, onCreated }) {
  const [name, setName] = useState("");
  const [site, setSite] = useState("");
  const [ssid, setSsid] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  const submit = async (e) => {
    e?.preventDefault();
    if (!name.trim()) {
      setError("Give the survey a name.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const s = await api.createSession({ name: name.trim(), site: site.trim() || null, target_ssid: ssid.trim() || null });
      setName("");
      setSite("");
      setSsid("");
      onCreated(s);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="New survey"
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="primary" loading={busy} onClick={submit}>
            Create survey
          </Button>
        </>
      }
    >
      <form onSubmit={submit} className="space-y-3.5">
        <div>
          <label className="label" htmlFor="sv-name">
            Survey name
          </label>
          <input id="sv-name" className="field" value={name} onChange={(e) => setName(e.target.value)} placeholder="Level 2 corridor, morning" maxLength={120} />
        </div>
        <div>
          <label className="label" htmlFor="sv-site">
            Building or room <span className="font-normal text-faint">(optional)</span>
          </label>
          <input id="sv-site" className="field" value={site} onChange={(e) => setSite(e.target.value)} placeholder="Engineering Block" maxLength={120} />
        </div>
        <div>
          <label className="label" htmlFor="sv-ssid">
            Network you plan to survey <span className="font-normal text-faint">(optional)</span>
          </label>
          <input id="sv-ssid" className="field" value={ssid} onChange={(e) => setSsid(e.target.value)} placeholder="SSID, e.g. Campus-WiFi" maxLength={32} />
          <p className="mt-1 text-[12.5px] text-faint">You pick the exact access point (BSSID) once readings exist.</p>
        </div>
        {error && <p className="text-[13px] text-danger">{error}</p>}
        <button type="submit" hidden />
      </form>
    </Modal>
  );
}
