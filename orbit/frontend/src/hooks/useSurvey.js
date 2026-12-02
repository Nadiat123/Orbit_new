import { useCallback, useEffect, useState } from "react";
import { api } from "../api/client.js";

/** Loads everything the workspace needs for one survey and exposes refreshers. */
export function useSurvey(sessionId) {
  const [session, setSession] = useState(null);
  const [points, setPoints] = useState([]);
  const [measurements, setMeasurements] = useState([]);
  const [networks, setNetworks] = useState([]);
  const [error, setError] = useState(null);
  const [loading, setLoading] = useState(true);

  const refreshSession = useCallback(async () => setSession(await api.getSession(sessionId)), [sessionId]);

  const refreshData = useCallback(async () => {
    const [p, m, n, s] = await Promise.all([
      api.listPoints(sessionId),
      api.listMeasurements(sessionId),
      api.listNetworks(sessionId),
      api.getSession(sessionId),
    ]);
    setPoints(p);
    setMeasurements(m);
    setNetworks(n);
    setSession(s);
  }, [sessionId]);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      await refreshData();
    } catch (e) {
      setError(e);
    } finally {
      setLoading(false);
    }
  }, [refreshData]);

  useEffect(() => {
    load();
  }, [load]);

  return { session, setSession, points, setPoints, measurements, networks, error, loading, load, refreshData, refreshSession };
}
