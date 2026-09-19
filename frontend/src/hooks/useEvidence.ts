"use client";

import * as React from "react";
import { ApiRequestError, apiGet, apiPost } from "@/lib/api";
import type {
  DocumentEvidence,
  DocumentEvidenceHistory,
  EvidenceQualitySnapshot,
  ParcelEvidence,
  ParcelEvidenceQualitySummary,
} from "@/types/api";

// ---------------------------------------------------------------------------
// useParcelEvidence — GET /parcels/{parcelId}/evidence
// ---------------------------------------------------------------------------

export function useParcelEvidence(parcelId: number | null) {
  const [data, setData] = React.useState<ParcelEvidence | null>(null);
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
        const result = await apiGet<ParcelEvidence>(
          `/parcels/${parcelId}/evidence`,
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
// useDocumentEvidence — GET /documents/{documentId}/evidence (full history)
// ---------------------------------------------------------------------------

export function useDocumentEvidence(documentId: number | null) {
  const [data, setData] = React.useState<DocumentEvidenceHistory | null>(null);
  const [loading, setLoading] = React.useState<boolean>(documentId !== null);
  const [error, setError] = React.useState<ApiRequestError | null>(null);
  const [refetchToken, setRefetchToken] = React.useState(0);

  const refetch = React.useCallback(() => setRefetchToken((t) => t + 1), []);

  React.useEffect(() => {
    if (documentId === null) {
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
        const result = await apiGet<DocumentEvidenceHistory>(
          `/documents/${documentId}/evidence`,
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
  }, [documentId, refetchToken]);

  return { data, loading, error, refetch };
}

// ---------------------------------------------------------------------------
// useLatestDocumentEvidence — GET /documents/{documentId}/evidence/latest
// ---------------------------------------------------------------------------

export function useLatestDocumentEvidence(documentId: number | null) {
  const [data, setData] = React.useState<DocumentEvidence | null>(null);
  const [loading, setLoading] = React.useState<boolean>(documentId !== null);
  const [error, setError] = React.useState<ApiRequestError | null>(null);
  const [refetchToken, setRefetchToken] = React.useState(0);

  const refetch = React.useCallback(() => setRefetchToken((t) => t + 1), []);

  React.useEffect(() => {
    if (documentId === null) {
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
        // 404 (no evidence yet) → null rather than throw
        const result = await apiGet<DocumentEvidence | null>(
          `/documents/${documentId}/evidence/latest`,
          undefined,
          { signal: controller.signal, nullSafe404: true },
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
  }, [documentId, refetchToken]);

  return { data, loading, error, refetch };
}

// ---------------------------------------------------------------------------
// usePersistEvidence — POST /documents/{documentId}/evidence
// ---------------------------------------------------------------------------

export function usePersistEvidence() {
  const [loading, setLoading] = React.useState(false);
  const [error, setError] = React.useState<ApiRequestError | null>(null);
  const [lastResult, setLastResult] = React.useState<DocumentEvidence | null>(
    null,
  );

  const persist = React.useCallback(
    async (documentId: number): Promise<DocumentEvidence | null> => {
      setLoading(true);
      setError(null);
      try {
        const result = await apiPost<DocumentEvidence>(
          `/documents/${documentId}/evidence`,
        );
        setLastResult(result);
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

  const reset = React.useCallback(() => {
    setError(null);
    setLastResult(null);
    setLoading(false);
  }, []);

  return { persist, loading, error, lastResult, reset };
}

// ===========================================================================
// Layer 5 / Step 6 — Evidence Quality hooks.
//
// These hooks call the Step 5 backend quality endpoints. They are
// READ-ONLY — quality is computed by the backend, never by the frontend.
// ===========================================================================

// ---------------------------------------------------------------------------
// useLatestEvidenceQuality — GET /documents/{documentId}/evidence/latest/quality
// ---------------------------------------------------------------------------

export function useLatestEvidenceQuality(documentId: number | null) {
  const [data, setData] = React.useState<EvidenceQualitySnapshot | null>(
    null,
  );
  const [loading, setLoading] = React.useState<boolean>(documentId !== null);
  const [error, setError] = React.useState<ApiRequestError | null>(null);
  const [refetchToken, setRefetchToken] = React.useState(0);

  const refetch = React.useCallback(() => setRefetchToken((t) => t + 1), []);

  React.useEffect(() => {
    if (documentId === null) {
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
        // 404 (no evidence yet) → null rather than throw
        const result = await apiGet<EvidenceQualitySnapshot | null>(
          `/documents/${documentId}/evidence/latest/quality`,
          undefined,
          { signal: controller.signal, nullSafe404: true },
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
  }, [documentId, refetchToken]);

  return { data, loading, error, refetch };
}

// ---------------------------------------------------------------------------
// useEvidenceQuality — GET /documents/{documentId}/evidence/{evidenceId}/quality
// ---------------------------------------------------------------------------

export function useEvidenceQuality(
  documentId: number | null,
  evidenceId: number | null,
) {
  const [data, setData] = React.useState<EvidenceQualitySnapshot | null>(
    null,
  );
  const [loading, setLoading] = React.useState<boolean>(
    documentId !== null && evidenceId !== null,
  );
  const [error, setError] = React.useState<ApiRequestError | null>(null);
  const [refetchToken, setRefetchToken] = React.useState(0);

  const refetch = React.useCallback(() => setRefetchToken((t) => t + 1), []);

  React.useEffect(() => {
    if (documentId === null || evidenceId === null) {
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
        const result = await apiGet<EvidenceQualitySnapshot>(
          `/documents/${documentId}/evidence/${evidenceId}/quality`,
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
  }, [documentId, evidenceId, refetchToken]);

  return { data, loading, error, refetch };
}

// ---------------------------------------------------------------------------
// useParcelEvidenceQuality — GET /parcels/{parcelId}/evidence/quality
// ---------------------------------------------------------------------------

export function useParcelEvidenceQuality(parcelId: number | null) {
  const [data, setData] = React.useState<ParcelEvidenceQualitySummary | null>(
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
        // 404 (no documents on parcel) → null rather than throw
        const result = await apiGet<ParcelEvidenceQualitySummary | null>(
          `/parcels/${parcelId}/evidence/quality`,
          undefined,
          { signal: controller.signal, nullSafe404: true },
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
