"use client";

import * as React from "react";
import {
  ChevronDown,
  ChevronRight,
  Database,
  FileText,
  Gauge,
  PlayCircle,
  RefreshCw,
} from "lucide-react";
import {
  useDocumentEvidence,
  useLatestEvidenceQuality,
  useParcelEvidence,
  useParcelEvidenceQuality,
  usePersistEvidence,
} from "@/hooks/useEvidence";
import {
  EVIDENCE_PROVIDER_LABELS,
  EVIDENCE_QUALITY_LABELS,
  EVIDENCE_QUALITY_VARIANTS,
  EVIDENCE_VALIDATION_LABELS,
  EVIDENCE_VALIDATION_VARIANTS,
} from "@/types/api";
import type {
  DocumentEvidence,
  ParcelEvidenceItem,
  ParcelEvidenceQualitySummary,
} from "@/types/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { EmptyState } from "@/components/ui/EmptyState";
import { ErrorState } from "@/components/ui/ErrorState";
import { Skeleton, SkeletonLines } from "@/components/ui/Skeleton";
import { cn } from "@/components/ui/cn";
import { EvidenceDetail } from "@/components/panels/sections/EvidenceDetail";

interface DocumentEvidenceSectionProps {
  /** The integer PK of the parcel — matches the backend endpoint. */
  parcelId: number | null;
}

/**
 * DocumentEvidenceSection — Layer 5 / Step 4 + Step 6
 *
 * Reads-only display of persisted document evidence for a parcel.
 * Shows one card per document; clicking a card opens the evidence
 * detail view (with extracted fields, provenance, validation, history,
 * and Step 6 quality panel).
 *
 * Layer 5 / Step 6 additions:
 *   - Parcel-level quality summary at the top of the section.
 *   - Each document's expanded detail now fetches + renders the
 *     Step 5 quality snapshot via `EvidenceDetail`'s `quality` prop.
 *   - "Extract & Save" refreshes both parcel evidence AND parcel quality.
 *
 * CRITICAL: This component is READ-ONLY with respect to the RiskEngine.
 * It does NOT modify risk_score, RiskAssessment, Alert, or statutory
 * recommendation. The "Extract & Save" action only persists a new
 * evidence version.
 *
 * The frontend NEVER recomputes quality — all quality values come
 * from the backend Step 5 service.
 */
export function DocumentEvidenceSection({
  parcelId,
}: DocumentEvidenceSectionProps) {
  const { data, loading, error, refetch } = useParcelEvidence(parcelId);
  const {
    data: qualitySummary,
    loading: qualityLoading,
    error: qualityError,
    refetch: refetchQuality,
  } = useParcelEvidenceQuality(parcelId);
  const [selectedDocId, setSelectedDocId] = React.useState<number | null>(
    null,
  );

  // Auto-clear selection when the parcel changes
  React.useEffect(() => {
    setSelectedDocId(null);
  }, [parcelId]);

  // Refresh both evidence + quality together after a persist.
  const handlePersisted = React.useCallback(() => {
    refetch();
    refetchQuality();
  }, [refetch, refetchQuality]);

  if (parcelId === null) {
    return null;
  }

  if (loading && !data) {
    return (
      <Card>
        <CardHeader>
          <CardTitle>Document evidence</CardTitle>
        </CardHeader>
        <CardContent>
          <SkeletonLines count={3} />
        </CardContent>
      </Card>
    );
  }

  if (error) {
    return (
      <Card>
        <CardHeader>
          <CardTitle>Document evidence</CardTitle>
        </CardHeader>
        <CardContent>
          <ErrorState
            title="Cannot load evidence"
            error={error}
            onRetry={refetch}
          />
        </CardContent>
      </Card>
    );
  }

  if (!data || data.documents.length === 0) {
    return (
      <Card>
        <CardHeader>
          <CardTitle>Document evidence</CardTitle>
        </CardHeader>
        <CardContent>
          <EmptyState
            title="No documents"
            description="This parcel has no documents to extract evidence from."
            icon={<FileText className="h-5 w-5" />}
          />
        </CardContent>
      </Card>
    );
  }

  return (
    <>
      <Card>
        <CardHeader>
          <CardTitle>Document evidence</CardTitle>
          <span className="text-[10px] uppercase tracking-wide text-slate-400">
            {data.documents_with_evidence} / {data.total_documents} with
            evidence
          </span>
        </CardHeader>
        <CardContent>
          {/* Layer 5 / Step 6 — Parcel-level quality summary */}
          <ParcelQualitySummary
            summary={qualitySummary}
            loading={qualityLoading}
            error={qualityError}
            onRetry={refetchQuality}
          />

          <ul className="space-y-2">
            {data.documents.map((item) => (
              <DocumentCard
                key={item.document_id}
                item={item}
                isSelected={selectedDocId === item.document_id}
                onSelect={() =>
                  setSelectedDocId(
                    selectedDocId === item.document_id
                      ? null
                      : item.document_id,
                  )
                }
                onPersisted={handlePersisted}
              />
            ))}
          </ul>
        </CardContent>
      </Card>

      {selectedDocId !== null ? (
        <DocumentEvidenceDetail
          documentId={selectedDocId}
          onClose={() => setSelectedDocId(null)}
          onPersisted={handlePersisted}
        />
      ) : null}
    </>
  );
}

// ---------------------------------------------------------------------------
// ParcelQualitySummary — compact aggregate at the top of the section
// ---------------------------------------------------------------------------

function ParcelQualitySummary({
  summary,
  loading,
  error,
  onRetry,
}: {
  summary: ParcelEvidenceQualitySummary | null;
  loading: boolean;
  error: Error | string | null;
  onRetry: () => void;
}) {
  if (loading && !summary) {
    return (
      <div
        className="mb-3 rounded-md border border-slate-200 bg-white px-2.5 py-1.5"
        aria-label="Parcel evidence quality loading"
      >
        <Skeleton height="2rem" />
      </div>
    );
  }

  // If the parcel has documents but the quality endpoint returned 404
  // (no evidence at all), show a minimal "no quality yet" hint rather
  // than an error. This is the legitimate empty state — absence of
  // evidence is NOT low-quality evidence.
  if (!summary && !error) {
    return null;
  }

  if (error && !summary) {
    return (
      <div
        className="mb-3 rounded-md border border-amber-200 bg-amber-50/50 px-2.5 py-1.5"
        aria-label="Parcel evidence quality unavailable"
      >
        <div className="flex items-center gap-1.5 text-[11px] font-medium text-amber-800">
          <Gauge className="h-3 w-3" aria-hidden />
          Evidence quality summary unavailable
        </div>
        <p className="mt-0.5 text-[10px] text-amber-700">
          {error instanceof Error ? error.message : String(error)}
        </p>
        <button
          type="button"
          onClick={onRetry}
          className="mt-1 rounded-md border border-amber-300 bg-white px-2 py-0.5 text-[10px] font-medium text-amber-700 hover:bg-amber-50"
          aria-label="Retry loading parcel evidence quality"
        >
          Retry
        </button>
      </div>
    );
  }

  if (!summary) return null;

  const avgPct = Math.round(summary.average_confidence * 100);
  const counts = summary.quality_status_counts ?? {};

  return (
    <div
      className="mb-3 rounded-md border border-slate-200 bg-slate-50/50 px-2.5 py-2"
      aria-label="Parcel evidence quality summary"
    >
      <div className="flex items-center gap-1.5">
        <Gauge className="h-3 w-3 text-slate-400" aria-hidden />
        <span className="text-[10px] font-semibold uppercase tracking-wide text-slate-500">
          Document evidence quality
        </span>
      </div>
      <div className="mt-1 grid grid-cols-2 gap-x-3 gap-y-0.5 text-[11px] text-slate-600">
        <div>
          <span className="font-medium text-slate-700">
            {summary.total_documents}
          </span>{" "}
          documents
        </div>
        <div>
          <span className="font-medium text-slate-700">
            {summary.documents_with_evidence}
          </span>{" "}
          with evidence
        </div>
        <div>
          Validated:{" "}
          <span className="font-medium text-slate-700">
            {summary.documents_valid}
          </span>
        </div>
        <div>
          Incomplete:{" "}
          <span className="font-medium text-slate-700">
            {summary.documents_incomplete}
          </span>
        </div>
        <div>
          Uncertain:{" "}
          <span className="font-medium text-slate-700">
            {summary.documents_uncertain}
          </span>
        </div>
        <div>
          Invalid:{" "}
          <span className="font-medium text-slate-700">
            {summary.documents_invalid}
          </span>
        </div>
      </div>
      <div className="mt-1 text-[11px] text-slate-600">
        Average extraction confidence:{" "}
        <span className="font-medium tabular-nums text-slate-700">
          {avgPct}%
        </span>
      </div>
      {/* Quality status counts — only render the 4 known statuses */}
      <div className="mt-1 flex flex-wrap items-center gap-1.5">
        <span className="text-[10px] text-slate-400">Quality:</span>
        {(["high", "medium", "low", "insufficient"] as const).map((s) => {
          const n = counts[s] ?? 0;
          if (n === 0) return null;
          return (
            <Badge
              key={s}
              variant={EVIDENCE_QUALITY_VARIANTS[s] ?? "neutral"}
              title={EVIDENCE_QUALITY_LABELS[s] ?? s}
            >
              {EVIDENCE_QUALITY_LABELS[s]?.replace(" Evidence Quality", "") ?? s}:{" "}
              {n}
            </Badge>
          );
        })}
        {Object.values(counts).every((n) => n === 0) ? (
          <span className="text-[10px] text-slate-400 italic">
            No evidence yet
          </span>
        ) : null}
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// DocumentCard — one row per document, with latest evidence summary
// ---------------------------------------------------------------------------

function DocumentCard({
  item,
  isSelected,
  onSelect,
  onPersisted,
}: {
  item: ParcelEvidenceItem;
  isSelected: boolean;
  onSelect: () => void;
  onPersisted: () => void;
}) {
  const evidence = item.latest_evidence;
  const hasEvidence = evidence !== null;

  // Determine evidence status
  let statusLabel = "No Evidence";
  let statusVariant: "neutral" | "low" | "medium" | "high" | "critical" | "info" = "neutral";
  if (hasEvidence && evidence) {
    statusLabel =
      EVIDENCE_VALIDATION_LABELS[evidence.validation_status] ??
      evidence.validation_status;
    statusVariant =
      EVIDENCE_VALIDATION_VARIANTS[evidence.validation_status] ?? "neutral";
  }

  // If real-unavailable, override
  if (hasEvidence && evidence && evidence.provider === "real-unavailable") {
    statusLabel = "Extraction Failed";
    statusVariant = "high";
  }

  const providerLabel = evidence
    ? (EVIDENCE_PROVIDER_LABELS[evidence.provider] ?? evidence.provider)
    : null;
  const confPct = evidence ? Math.round(evidence.confidence * 100) : null;

  return (
    <li className="rounded-md border border-slate-100 bg-slate-50/50">
      {/* Header row */}
      <button
        type="button"
        onClick={onSelect}
        aria-expanded={isSelected}
        aria-label={`Toggle evidence for document ${item.document_id}`}
        className="flex w-full items-center gap-2 px-2.5 py-1.5 text-left hover:bg-slate-100"
      >
        {isSelected ? (
          <ChevronDown className="h-3 w-3 shrink-0 text-slate-400" aria-hidden />
        ) : (
          <ChevronRight className="h-3 w-3 shrink-0 text-slate-400" aria-hidden />
        )}
        <FileText className="h-3 w-3 shrink-0 text-slate-400" aria-hidden />
        <span className="w-32 shrink-0 truncate text-xs font-medium text-slate-900">
          {item.document_type}
        </span>
        <Badge variant={statusVariant}>{statusLabel}</Badge>
        {evidence ? (
          <>
            <span className="text-[10px] text-slate-500">v{evidence.version}</span>
            {providerLabel ? (
              <span className="text-[10px] text-slate-500">{providerLabel}</span>
            ) : null}
            {confPct !== null ? (
              <span className="text-[10px] tabular-nums text-slate-500">
                {confPct}%
              </span>
            ) : null}
          </>
        ) : null}
        <span className="ml-auto shrink-0 text-[10px] text-slate-400">
          doc #{item.document_id}
        </span>
      </button>

      {/* Expanded detail (inline summary) — Step 6: fetches quality */}
      {isSelected && evidence ? (
        <div className="border-t border-slate-100 px-2.5 py-2">
          <InlineEvidenceDetail
            documentId={item.document_id}
            evidence={evidence}
          />
          <div className="mt-2 flex items-center gap-2">
            <ExtractButton
              documentId={item.document_id}
              onPersisted={onPersisted}
              variant="outline"
              label="Re-extract & Save"
            />
          </div>
        </div>
      ) : null}

      {/* No-evidence state — show Extract & Save */}
      {isSelected && !evidence ? (
        <div className="border-t border-slate-100 px-2.5 py-2">
          <p className="mb-2 text-[11px] text-slate-500">
            No evidence has been persisted for this document yet. Run
            extraction to create version 1.
          </p>
          <ExtractButton
            documentId={item.document_id}
            onPersisted={onPersisted}
            variant="primary"
            label="Extract & Save Evidence"
          />
        </div>
      ) : null}
    </li>
  );
}

// ---------------------------------------------------------------------------
// InlineEvidenceDetail — wraps EvidenceDetail with a quality fetch
// ---------------------------------------------------------------------------

/**
 * Renders `EvidenceDetail` for the document's latest evidence, with
 * the Step 5 quality snapshot fetched via `useLatestEvidenceQuality`.
 *
 * The quality is fetched ONCE per document selection. When the parent
 * refreshes after a re-extraction (which creates a new version), this
 * component re-renders and re-fetches quality for the new evidence_id.
 */
function InlineEvidenceDetail({
  documentId,
  evidence,
}: {
  documentId: number;
  evidence: DocumentEvidence;
}) {
  const {
    data: quality,
    loading: qLoading,
    error: qError,
    refetch: qRefetch,
  } = useLatestEvidenceQuality(documentId);

  return (
    <EvidenceDetail
      evidence={evidence}
      compact
      quality={quality}
      qualityLoading={qLoading}
      qualityError={qError}
      onQualityRetry={qRefetch}
    />
  );
}

// ---------------------------------------------------------------------------
// ExtractButton — POST /documents/{id}/evidence with loading + error states
// ---------------------------------------------------------------------------

function ExtractButton({
  documentId,
  onPersisted,
  variant,
  label,
}: {
  documentId: number;
  onPersisted: () => void;
  variant: "primary" | "outline";
  label: string;
}) {
  const { persist, loading, error } = usePersistEvidence();

  const handle = React.useCallback(async () => {
    const result = await persist(documentId);
    if (result) {
      onPersisted();
    }
  }, [persist, documentId, onPersisted]);

  return (
    <>
      <Button size="sm" variant={variant} onClick={handle} disabled={loading}>
        {loading ? (
          <RefreshCw className="h-3 w-3 animate-spin" aria-hidden />
        ) : (
          <PlayCircle className="h-3 w-3" aria-hidden />
        )}
        {loading ? "Extracting…" : label}
      </Button>
      {error ? (
        <div className="mt-1">
          <ErrorState title="Extraction failed" error={error} />
        </div>
      ) : null}
    </>
  );
}

// ---------------------------------------------------------------------------
// DocumentEvidenceDetail — full history + detail for one document
// ---------------------------------------------------------------------------

function DocumentEvidenceDetail({
  documentId,
  onClose,
  onPersisted,
}: {
  documentId: number;
  onClose: () => void;
  onPersisted: () => void;
}) {
  const { data, loading, error, refetch } = useDocumentEvidence(documentId);
  const {
    data: quality,
    loading: qLoading,
    error: qError,
    refetch: qRefetch,
  } = useLatestEvidenceQuality(documentId);

  const latest = data?.evidence?.[data.evidence.length - 1] ?? null;
  const history = data?.evidence ?? [];

  // After a successful persist, refresh history + quality together.
  const handlePersisted = React.useCallback(() => {
    refetch();
    qRefetch();
    onPersisted();
  }, [refetch, qRefetch, onPersisted]);

  return (
    <Card>
      <CardHeader>
        <CardTitle>Evidence detail — document #{documentId}</CardTitle>
        <Button size="sm" variant="ghost" onClick={onClose}>
          Close
        </Button>
      </CardHeader>
      <CardContent>
        {loading && !data ? (
          <Skeleton height="6rem" />
        ) : error ? (
          <ErrorState
            title="Cannot load evidence history"
            error={error}
            onRetry={refetch}
          />
        ) : !data || data.total === 0 ? (
          <EmptyState
            title="No evidence yet"
            description="Run extraction to create the first evidence version."
            icon={<Database className="h-5 w-5" />}
            action={
              <ExtractButton
                documentId={documentId}
                onPersisted={handlePersisted}
                variant="primary"
                label="Extract & Save Evidence"
              />
            }
          />
        ) : (
          <EvidenceDetail
            evidence={latest}
            history={history}
            loading={loading}
            quality={quality}
            qualityLoading={qLoading}
            qualityError={qError}
            onQualityRetry={qRefetch}
          />
        )}
        {/* Always show the Extract & Save button when evidence exists */}
        {data && data.total > 0 ? (
          <div className="mt-3 flex items-center gap-2">
            <ExtractButton
              documentId={documentId}
              onPersisted={handlePersisted}
              variant="outline"
              label="Re-extract & Save"
            />
          </div>
        ) : null}
      </CardContent>
    </Card>
  );
}
