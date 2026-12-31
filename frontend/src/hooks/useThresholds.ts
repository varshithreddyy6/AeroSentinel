import { useEffect, useState } from "react";
import { api } from "../services/api";

export interface Thresholds {
  low_battery_pct: number;
  max_altitude_m: number;
}

const DEFAULTS: Thresholds = { low_battery_pct: 20, max_altitude_m: 120 };

/** Safety thresholds configured on the backend (/api/health). */
export function useThresholds(): Thresholds {
  const [thresholds, setThresholds] = useState<Thresholds>(DEFAULTS);
  useEffect(() => {
    let active = true;
    api.get<{ thresholds?: Thresholds }>("/health")
      .then((res) => {
        if (active && res.data.thresholds) setThresholds(res.data.thresholds);
      })
      .catch(() => { /* keep defaults if health is unavailable */ });
    return () => { active = false; };
  }, []);
  return thresholds;
}
