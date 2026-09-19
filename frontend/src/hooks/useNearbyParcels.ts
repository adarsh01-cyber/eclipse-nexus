"use client";

import * as React from "react";
import { ApiRequestError, apiGet } from "@/lib/api";
import type { Parcel } from "@/types/api";

interface UseNearbyParcelsResult {
  nearby: Parcel[] | null;
  loading: boolean;
  error: ApiRequestError | null;
  refetch: () => void;
}

/**
 * useNearbyParcels — on-demand nearby-parcel fetcher.
 *
 * Calls `GET /api/v1/parcels/{parcelId}/nearby?radius_meters=500&limit=20`.
 *
 * IMPORTANT: This hook is **disabled by default**. It only fires when
 * `enabled` is true — typically because the user has clicked a
 * "Show nearby" button in the parcel detail panel. This prevents
 * automatic nearby requests on every map move.
 *
 * Uses AbortController for stale-request protection.
 */
export function useNearbyParcels(
  parcelId: string | null,
  radiusMeters: number = 500,
  limit: number = 20,
  enabled: boolean = false,
): UseNearbyParcelsResult {
  const [nearby, setNearby] = React.useState<Parcel[] | null>(null);
  const [loading, setLoading] = React.useState<boolean>(false);
  const [error, setError] = React.useState<ApiRequestError | null>(null);
  const [refetchToken, setRefetchToken] = React.useState(0);

  const refetch = React.useCallback(() => setRefetchToken((t) => t + 1), []);

  React.useEffect(() => {
    if (!enabled || !parcelId) return;

    const controller = new AbortController();
    let stale = false;

    async function run() {
      setLoading(true);
      setError(null);
      try {
        const result = await apiGet<Parcel[]>(
          `/parcels/${encodeURIComponent(parcelId!)}/nearby`,
          { radius_meters: radiusMeters, limit },
          { signal: controller.signal, nullSafe404: false },
        );
        if (stale || controller.signal.aborted) return;
        setNearby(result ?? []);
      } catch (err) {
        if (stale || controller.signal.aborted) return;
        setError(
          err instanceof ApiRequestError
            ? err
            : new ApiRequestError(String(err), 0, null),
        );
        setNearby(null);
      } finally {
        if (!stale && !controller.signal.aborted) setLoading(false);
      }
    }

    run();

    return () => {
      stale = true;
      controller.abort();
    };
  }, [parcelId, radiusMeters, limit, enabled, refetchToken]);

  return { nearby, loading, error, refetch };
}
