"use client";

import * as React from "react";
import { ApiRequestError, apiGet } from "@/lib/api";

interface UseApiOptions {
  /** Skip fetching if false; defaults to true. */
  enabled?: boolean;
  /** Treat 404 as null rather than throwing. Defaults to true. */
  nullSafe404?: boolean;
  /** Disable refetch on window focus (defaults to true — disabled). */
  refetchOnFocus?: boolean;
}

interface UseApiResult<T> {
  data: T | null;
  loading: boolean;
  error: ApiRequestError | null;
  refetch: () => void;
}

/**
 * useApi — minimal data-fetching hook with AbortController.
 *
 * Intentionally NOT a React Query replacement. Sufficient for the
 * Command Center's small data volume.
 *
 * Usage:
 *   const { data, loading, error, refetch } = useApi<Parcel[]>("/parcels/", { limit: 1000 });
 */
export function useApi<T>(
  path: string | null,
  params?: Record<string, string | number | boolean | undefined | null>,
  options: UseApiOptions = {},
): UseApiResult<T> {
  const { enabled = true, nullSafe404 = true } = options;

  // Serialise params into a stable string key for deps array.
  const paramsKey = React.useMemo(
    () => (params ? JSON.stringify(params) : ""),
    [params],
  );

  const [data, setData] = React.useState<T | null>(null);
  const [loading, setLoading] = React.useState<boolean>(enabled && path !== null);
  const [error, setError] = React.useState<ApiRequestError | null>(null);
  const [refetchToken, setRefetchToken] = React.useState(0);

  const refetch = React.useCallback(() => setRefetchToken((t) => t + 1), []);

  React.useEffect(() => {
    if (!enabled || path === null) return;

    const controller = new AbortController();
    const effectivePath = path;

    async function run() {
      setLoading(true);
      setError(null);
      try {
        const parsedParams = paramsKey
          ? (JSON.parse(paramsKey) as Record<
              string,
              string | number | boolean | undefined | null
            >)
          : undefined;
        const result = await apiGet<T>(effectivePath, parsedParams, {
          signal: controller.signal,
          nullSafe404,
        });
        setData(result);
      } catch (err) {
        if (controller.signal.aborted) return;
        setError(err instanceof ApiRequestError ? err : new ApiRequestError(String(err), 0, null));
        setData(null);
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    }

    run();

    return () => controller.abort();
  }, [path, paramsKey, enabled, nullSafe404, refetchToken]);

  return { data, loading, error, refetch };
}
