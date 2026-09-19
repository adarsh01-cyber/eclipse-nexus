"use client";

import * as React from "react";
import { ApiRequestError, apiGet } from "@/lib/api";
import type { DecisionIntelligenceSnapshot } from "@/types/api";

/**
 * useDecision — GET /api/v1/parcels/{parcelId}/decision
 *
 * Fetches the Decision Intelligence Snapshot for a parcel.
 * The snapshot is computed on-demand by the backend DecisionEngine.
 *
 * The frontend NEVER calculates decision_state, risk_score, or any
 * other business value. It is a pure presentation layer.
 *
 * Usage:
 *   const { data, loading, error, refetch } = useDecision("PARC001");
 */
export function useDecision(parcelId: string | null) {
  const [data, setData] = React.useState<DecisionIntelligenceSnapshot | null>(
    null,
  );
  const [loading, setLoading] = React.useState<boolean>(parcelId !== null);
  const [error, setError] = React.useState<ApiRequestError | null>(null);
  const [refetchToken, setRefetchToken] = React.useState(0);

  const refetch = React.useCallback(() => setRefetchToken((t) => t + 1), []);

  React.useEffect(() => {
    if (parcelId === null) {
      setData(null);
      setLoading(false);
      setError(null);
      return;
    }
    const controller = new AbortController();
    let stale = false;
    async function run() {
      setLoading(true);
      setError(null);
      try {
        const result = await apiGet<DecisionIntelligenceSnapshot>(
          `/parcels/${encodeURIComponent(parcelId!)}/decision`,
          undefined,
          { signal: controller.signal, nullSafe404: false },
        );
        if (!stale) setData(result);
      } catch (err) {
        if (stale || controller.signal.aborted) return;
        setError(
          err instanceof ApiRequestError
            ? err
            : new ApiRequestError(String(err), 0, null),
        );
        setData(null);
      } finally {
        if (!stale && !controller.signal.aborted) setLoading(false);
      }
    }
    run();
    return () => {
      stale = true;
      controller.abort();
    };
  }, [parcelId, refetchToken]);

  return { data, loading, error, refetch };
}
