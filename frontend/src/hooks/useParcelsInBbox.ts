"use client";

import * as React from "react";
import { ApiRequestError, apiGet } from "@/lib/api";
import type { Bbox, Parcel } from "@/types/api";

interface UseParcelsInBboxResult {
  /** The most recent successful parcels response. Preserved while loading. */
  data: Parcel[] | null;
  loading: boolean;
  error: ApiRequestError | null;
  /** Bump to force a refetch of the current viewport. */
  refetch: () => void;
}

/**
 * useParcelsInBbox — viewport-aware parcel fetcher.
 *
 * Calls `GET /api/v1/parcels/?west&south&east&north&project_id&limit=1000`
 * whenever the bbox or project_id changes. Uses AbortController so a
 * rapid sequence of `moveend` events can't pile up stale requests.
 *
 * Previous data is preserved while a new request is in flight, so the
 * map doesn't blank out during panning.
 *
 * Pass `bbox = null` to disable fetching (e.g. before the map has
 * reported its first viewport).
 */
export function useParcelsInBbox(
  bbox: Bbox | null,
  projectId: number | null,
): UseParcelsInBboxResult {
  // Stable string key — only refetch when the actual values change.
  const bboxKey = React.useMemo(
    () =>
      bbox
        ? `${bbox.west.toFixed(6)},${bbox.south.toFixed(6)},${bbox.east.toFixed(6)},${bbox.north.toFixed(6)}`
        : "",
    [bbox],
  );
  const projectKey = projectId == null ? "" : String(projectId);

  const [data, setData] = React.useState<Parcel[] | null>(null);
  const [loading, setLoading] = React.useState<boolean>(false);
  const [error, setError] = React.useState<ApiRequestError | null>(null);
  const [refetchToken, setRefetchToken] = React.useState(0);

  const refetch = React.useCallback(() => setRefetchToken((t) => t + 1), []);

  React.useEffect(() => {
    if (!bboxKey) return; // no viewport yet

    const controller = new AbortController();
    // Stale-response guard: a token that increments on every new request.
    // Only the most recent request can write to state.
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
          limit: 1000,
        };
        if (projectId != null) params.project_id = projectId;
        const result = await apiGet<Parcel[]>("/parcels/", params, {
          signal: controller.signal,
        });
        if (stale || controller.signal.aborted) return;
        setData(result ?? []);
      } catch (err) {
        if (stale || controller.signal.aborted) return;
        setError(
          err instanceof ApiRequestError
            ? err
            : new ApiRequestError(String(err), 0, null),
        );
        // Preserve previous data on error — do NOT clear.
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

  return { data, loading, error, refetch };
}
