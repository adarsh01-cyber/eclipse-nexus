"use client";

import * as React from "react";
import { ApiRequestError, apiGet } from "@/lib/api";
import type { Bbox, ParcelStats } from "@/types/api";

interface UseParcelStatsResult {
  stats: ParcelStats | null;
  loading: boolean;
  error: ApiRequestError | null;
  refetch: () => void;
}

/**
 * useParcelStats — server-side aggregation hook.
 *
 * Calls `GET /api/v1/parcels/stats?west&south&east&north&project_id`
 * whenever the bbox or project_id changes. Uses AbortController for
 * stale-request protection. Previous stats are preserved while loading.
 *
 * The backend computes all aggregates via SQL/PostGIS — no client-side
 * looping over parcels in React.
 *
 * Pass `bbox = null` to fetch global stats (no viewport filter).
 */
export function useParcelStats(
  bbox: Bbox | null,
  projectId: number | null,
): UseParcelStatsResult {
  const bboxKey = React.useMemo(
    () =>
      bbox
        ? `${bbox.west.toFixed(6)},${bbox.south.toFixed(6)},${bbox.east.toFixed(6)},${bbox.north.toFixed(6)}`
        : "",
    [bbox],
  );
  const projectKey = projectId == null ? "" : String(projectId);

  const [stats, setStats] = React.useState<ParcelStats | null>(null);
  const [loading, setLoading] = React.useState<boolean>(false);
  const [error, setError] = React.useState<ApiRequestError | null>(null);
  const [refetchToken, setRefetchToken] = React.useState(0);

  const refetch = React.useCallback(() => setRefetchToken((t) => t + 1), []);

  React.useEffect(() => {
    if (!bboxKey) return; // no viewport yet

    const controller = new AbortController();
    let stale = false;

    async function run() {
      setLoading(true);
      setError(null);
      try {
        const params: Record<
          string,
          string | number | boolean | undefined | null
        > = {
          west: bbox!.west,
          south: bbox!.south,
          east: bbox!.east,
          north: bbox!.north,
        };
        if (projectId != null) params.project_id = projectId;
        const result = await apiGet<ParcelStats>("/parcels/stats", params, {
          signal: controller.signal,
          nullSafe404: false,
        });
        if (stale || controller.signal.aborted) return;
        setStats(result);
      } catch (err) {
        if (stale || controller.signal.aborted) return;
        setError(
          err instanceof ApiRequestError
            ? err
            : new ApiRequestError(String(err), 0, null),
        );
        // Preserve previous stats on error.
      } finally {
        if (!stale && !controller.signal.aborted) setLoading(false);
      }
    }

    run();

    return () => {
      stale = true;
      controller.abort();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [bboxKey, projectKey, refetchToken]);

  return { stats, loading, error, refetch };
}
