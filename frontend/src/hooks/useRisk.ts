"use client";

import * as React from "react";
import { ApiRequestError, apiGet, apiPost } from "@/lib/api";
import type { Bbox, RiskAssessmentSnapshot, RiskSummary } from "@/types/api";

// ---------------------------------------------------------------------------
// useRiskLatest — GET /parcels/{id}/risk/latest
// ---------------------------------------------------------------------------

export function useRiskLatest(parcelId: string | null) {
  const [data, setData] = React.useState<RiskAssessmentSnapshot | null>(null);
  const [loading, setLoading] = React.useState(false);
  const [error, setError] = React.useState<ApiRequestError | null>(null);
  const [refetchToken, setRefetchToken] = React.useState(0);

  const refetch = React.useCallback(() => setRefetchToken((t) => t + 1), []);

  React.useEffect(() => {
    if (!parcelId) {
      setData(null);
      return;
    }
    const controller = new AbortController();
    let stale = false;
    async function run() {
      setLoading(true);
      setError(null);
      try {
        const result = await apiGet<RiskAssessmentSnapshot>(
          `/parcels/${encodeURIComponent(parcelId!)}/risk/latest`,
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

// ---------------------------------------------------------------------------
// useAssessRisk — POST /parcels/{id}/risk/assess
// ---------------------------------------------------------------------------

export function useAssessRisk() {
  const [loading, setLoading] = React.useState(false);
  const [error, setError] = React.useState<ApiRequestError | null>(null);

  const assess = React.useCallback(
    async (parcelId: string): Promise<RiskAssessmentSnapshot | null> => {
      setLoading(true);
      setError(null);
      try {
        const result = await apiPost<RiskAssessmentSnapshot>(
          `/parcels/${encodeURIComponent(parcelId)}/risk/assess`,
        );
        return result;
      } catch (err) {
        setError(
          err instanceof ApiRequestError
            ? err
            : new ApiRequestError(String(err), 0, null),
        );
        return null;
      } finally {
        setLoading(false);
      }
    },
    [],
  );

  return { assess, loading, error };
}

// ---------------------------------------------------------------------------
// useRiskSummary — GET /risk/summary with bbox + project_id filters
// ---------------------------------------------------------------------------

export function useRiskSummary(bbox: Bbox | null, projectId: number | null) {
  const bboxKey = React.useMemo(
    () =>
      bbox
        ? `${bbox.west.toFixed(4)},${bbox.south.toFixed(4)},${bbox.east.toFixed(4)},${bbox.north.toFixed(4)}`
        : "",
    [bbox],
  );
  const projectKey = projectId == null ? "" : String(projectId);

  const [data, setData] = React.useState<RiskSummary | null>(null);
  const [loading, setLoading] = React.useState(false);
  const [error, setError] = React.useState<ApiRequestError | null>(null);
  const [refetchToken, setRefetchToken] = React.useState(0);

  const refetch = React.useCallback(() => setRefetchToken((t) => t + 1), []);

  React.useEffect(() => {
    const controller = new AbortController();
    let stale = false;
    async function run() {
      setLoading(true);
      setError(null);
      try {
        const params: Record<
          string,
          string | number | boolean | undefined | null
        > = {};
        if (bbox) {
          params.west = bbox.west;
          params.south = bbox.south;
          params.east = bbox.east;
          params.north = bbox.north;
        }
        if (projectId != null) params.project_id = projectId;
        const result = await apiGet<RiskSummary>("/risk/summary", params, {
          signal: controller.signal,
          nullSafe404: false,
        });
        if (!stale) setData(result);
      } catch (err) {
        if (stale || controller.signal.aborted) return;
        setError(
          err instanceof ApiRequestError
            ? err
            : new ApiRequestError(String(err), 0, null),
        );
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
