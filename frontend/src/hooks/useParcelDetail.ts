"use client";

import * as React from "react";
import { apiGet } from "@/lib/api";
import type {
  Award,
  Document,
  Encumbrance,
  LitigationCase,
  OfficerAction,
  Parcel,
  Payment,
  RiskAssessment,
} from "@/types/api";

interface UseParcelDetailResult {
  parcel: Parcel | null;
  litigation: LitigationCase[];
  encumbrances: Encumbrance[];
  awards: Award[];
  payments: Payment[];
  risk: RiskAssessment[];
  documents: Document[];
  actions: OfficerAction[];
  loading: boolean;
  error: Error | null;
  refetch: () => void;
}

/**
 * useParcelDetail — fetches a Parcel and all its related child rows
 * in parallel.
 *
 * The seven requests are fired together via Promise.allSettled so a
 * single slow endpoint doesn't block the others. Failures are surfaced
 * as partial results (the failed sub-fetch returns []).
 *
 * Re-fetches whenever `parcelId` changes. Pass null to disable.
 */
export function useParcelDetail(
  parcelId: string | null,
): UseParcelDetailResult {
  const [parcel, setParcel] = React.useState<Parcel | null>(null);
  const [litigation, setLitigation] = React.useState<LitigationCase[]>([]);
  const [encumbrances, setEncumbrances] = React.useState<Encumbrance[]>([]);
  const [awards, setAwards] = React.useState<Award[]>([]);
  const [payments, setPayments] = React.useState<Payment[]>([]);
  const [risk, setRisk] = React.useState<RiskAssessment[]>([]);
  const [documents, setDocuments] = React.useState<Document[]>([]);
  const [actions, setActions] = React.useState<OfficerAction[]>([]);
  const [loading, setLoading] = React.useState<boolean>(parcelId !== null);
  const [error, setError] = React.useState<Error | null>(null);
  const [refetchToken, setRefetchToken] = React.useState(0);

  const refetch = React.useCallback(() => setRefetchToken((t) => t + 1), []);

  React.useEffect(() => {
    if (parcelId === null) {
      setParcel(null);
      setLitigation([]);
      setEncumbrances([]);
      setAwards([]);
      setPayments([]);
      setRisk([]);
      setDocuments([]);
      setActions([]);
      setLoading(false);
      return;
    }

    const effectiveParcelId: string = parcelId;
    const controller = new AbortController();
    let cancelled = false;

    async function run() {
      setLoading(true);
      setError(null);

      // First fetch the parcel itself (need its existence validated).
      let p: Parcel | null = null;
      try {
        p = await apiGet<Parcel>(`/parcels/${encodeURIComponent(effectiveParcelId)}`, undefined, {
          signal: controller.signal,
          nullSafe404: true,
        });
      } catch (err) {
        if (cancelled) return;
        setError(err instanceof Error ? err : new Error(String(err)));
        setParcel(null);
        setLoading(false);
        return;
      }

      if (cancelled) return;
      setParcel(p);
      if (p === null) {
        // 404 — clear children, stop loading.
        setLitigation([]);
        setEncumbrances([]);
        setAwards([]);
        setPayments([]);
        setRisk([]);
        setDocuments([]);
        setActions([]);
        setLoading(false);
        return;
      }

      // Fire 6 child fetches in parallel + (after awards) fetch payments.
      const [litRes, encRes, awdRes, riskRes, docRes, actRes] =
        await Promise.allSettled([
          apiGet<LitigationCase[]>(
            `/parcels/${encodeURIComponent(effectiveParcelId)}/litigation`,
            undefined,
            { signal: controller.signal, nullSafe404: true },
          ),
          apiGet<Encumbrance[]>(
            `/parcels/${encodeURIComponent(effectiveParcelId)}/encumbrances`,
            undefined,
            { signal: controller.signal, nullSafe404: true },
          ),
          apiGet<Award[]>(
            `/parcels/${encodeURIComponent(effectiveParcelId)}/awards`,
            undefined,
            { signal: controller.signal, nullSafe404: true },
          ),
          apiGet<RiskAssessment[]>(
            `/parcels/${encodeURIComponent(effectiveParcelId)}/risk`,
            undefined,
            { signal: controller.signal, nullSafe404: true },
          ),
          apiGet<Document[]>(
            `/parcels/${encodeURIComponent(effectiveParcelId)}/documents`,
            undefined,
            { signal: controller.signal, nullSafe404: true },
          ),
          apiGet<OfficerAction[]>(
            `/parcels/${encodeURIComponent(effectiveParcelId)}/actions`,
            undefined,
            { signal: controller.signal, nullSafe404: true },
          ),
        ]);

      if (cancelled) return;

      const lit = litRes.status === "fulfilled" ? (litRes.value ?? []) : [];
      const enc = encRes.status === "fulfilled" ? (encRes.value ?? []) : [];
      const awd = awdRes.status === "fulfilled" ? (awdRes.value ?? []) : [];
      const rsk = riskRes.status === "fulfilled" ? (riskRes.value ?? []) : [];
      const doc = docRes.status === "fulfilled" ? (docRes.value ?? []) : [];
      const act = actRes.status === "fulfilled" ? (actRes.value ?? []) : [];

      setLitigation(lit);
      setEncumbrances(enc);
      setAwards(awd);
      setRisk(rsk);
      setDocuments(doc);
      setActions(act);

      // Fetch payments for each award (in parallel).
      if (awd.length > 0) {
        const payResults = await Promise.allSettled(
          awd.map((a) =>
            apiGet<Payment[]>(
              `/awards/${a.id}/payments`,
              undefined,
              { signal: controller.signal, nullSafe404: true },
            ),
          ),
        );
        if (cancelled) return;
        const flat: Payment[] = [];
        for (const r of payResults) {
          if (r.status === "fulfilled" && r.value) flat.push(...r.value);
        }
        setPayments(flat);
      } else {
        setPayments([]);
      }

      setLoading(false);
    }

    run();

    return () => {
      cancelled = true;
      controller.abort();
    };
  }, [parcelId, refetchToken]);

  return {
    parcel,
    litigation,
    encumbrances,
    awards,
    payments,
    risk,
    documents,
    actions,
    loading,
    error,
    refetch,
  };
}
