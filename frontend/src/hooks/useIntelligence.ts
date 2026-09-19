"use client";

import * as React from "react";
import { ApiRequestError, apiGet } from "@/lib/api";
import type { IntelligenceSnapshot } from "@/types/api";

/**
 * useIntelligence — GET /api/v1/parcels/{parcelId}/intelligence
 *
 * Fetches the Contextual Intelligence Snapshot for a parcel.
 * The snapshot is computed on-demand by the backend IntelligenceEngine.
 *
 * The frontend NEVER calculates intelligence signals, distance, quality,
 * or freshness. It is a pure presentation layer.
 *
 * Usage:
 *   const { data, loading, error, refetch } = useIntelligence("PARC001");
 */
export function useIntelligence(parcelId: string | null) {
  const [data, setData] = React.useState<IntelligenceSnapshot | null>(null);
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
        const result = await apiGet<IntelligenceSnapshot>(
          `/parcels/${encodeURIComponent(parcelId!)}/intelligence`,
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
