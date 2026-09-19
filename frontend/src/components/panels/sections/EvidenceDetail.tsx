"use client";

import * as React from "react";
import {
  ChevronDown,
  ChevronRight,
  Clock,
  FileText,
  Hash,
  Info,
  Percent,
  ShieldCheck,
} from "lucide-react";
import type {
  DocumentEvidence,
  EvidenceQualitySnapshot,
  ExtractedField,
} from "@/types/api";
import {
  EVIDENCE_PROVIDER_LABELS,
  EVIDENCE_QUALITY_EXPLANATION,
  EVIDENCE_QUALITY_LABELS,
  EVIDENCE_QUALITY_VARIANTS,
  EVIDENCE_VALIDATION_LABELS,
  EVIDENCE_VALIDATION_VARIANTS,
} from "@/types/api";
import { Badge } from "@/components/ui/Badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { Button } from "@/components/ui/Button";
import { ErrorState } from "@/components/ui/ErrorState";
import { ProgressBar } from "@/components/ui/ProgressBar";
import { cn } from "@/components/ui/cn";
import { maskSensitive } from "@/lib/privacy";

interface EvidenceDetailProps {
  evidence: DocumentEvidence | null;
  /** When provided, render the full history list below the summary. */
  history?: DocumentEvidence[];
  loading?: boolean;
  error?: Error | string | null;
  /** Optional retry callback for the loading-error state. */
  onRetry?: () => void;
  /** When true, render the compact summary (used inside the document card). */
  compact?: boolean;
  /**
   * Layer 5 / Step 6 — optional quality snapshot to render alongside
   * the evidence. When provided, an "Evidence Quality" panel appears
   * between the summary header and the extracted fields list.
   *
   * The quality snapshot is computed by the backend (Step 5). The
   * frontend NEVER recomputes quality — it is a presentation layer.
   */
  quality?: EvidenceQualitySnapshot | null;
  qualityLoading?: boolean;
  qualityError?: Error | string | null;
  onQualityRetry?: () => void;
}

/**
 * EvidenceDetail — read-only display of one evidence record.
 *
 * Shows:
 *   1. Summary header: version · provider · confidence · validation
 *   2. Evidence Quality panel (Step 6) — quality_status, confidence,
 *      field_completeness, provenance_completeness, validation,
 *      provider, extraction_version, assessed_at
 *   3. Validation errors (if present)
 *   4. Extracted fields with provenance (source_text, page, confidence)
 *   5. (Optional) Expandable extracted OCR text
 *   6. (Optional) History list
 *
 * CRITICAL: never fabricates a value. If field_value is null → "Not extracted".
 * If page is null → "Page information unavailable" (omitted in compact mode).
 *
 * Privacy: every string the backend returned is passed through
 * `maskSensitive()` before rendering — defense-in-depth against any
 * leaked Aadhaar/PAN.
 *
 * Quality: the quality panel renders values from the backend Step 5
 * service ONLY. The frontend does NOT compute quality_status,
 * field_completeness, provenance_completeness, or average_confidence.
 */
export function EvidenceDetail({
  evidence,
  history,
  loading,
  error,
  onRetry,
  compact,
  quality,
  qualityLoading,
  qualityError,
  onQualityRetry,
}: EvidenceDetailProps) {
  if (loading && !evidence) {
    return (
      <div className="space-y-2">
        <div className="h-3 w-3/4 animate-pulse rounded-sm bg-slate-200/80" />
        <div className="h-3 w-1/2 animate-pulse rounded-sm bg-slate-200/80" />
        <div className="h-3 w-2/3 animate-pulse rounded-sm bg-slate-200/80" />
      </div>
    );
  }

  if (error) {
    return (
      <ErrorState
        title="Cannot load evidence"
        error={error}
        onRetry={onRetry}
      />
    );
  }

  if (!evidence) {
    return (
      <div className="rounded-md border border-dashed border-slate-200 bg-slate-50/50 px-3 py-4 text-center">
        <p className="text-xs text-slate-500">No evidence available.</p>
      </div>
    );
  }

  const providerLabel =
    EVIDENCE_PROVIDER_LABELS[evidence.provider] ?? evidence.provider;
  const validationLabel =
    EVIDENCE_VALIDATION_LABELS[evidence.validation_status] ??
    evidence.validation_status;
  const validationVariant =
    EVIDENCE_VALIDATION_VARIANTS[evidence.validation_status] ?? "neutral";
  const confidencePct = Math.round(evidence.confidence * 100);

  return (
    <div className="space-y-2">
      {/* Summary header */}
      <div
        className={cn(
          "rounded-md border border-slate-200 bg-slate-50/50",
          compact ? "px-2.5 py-1.5" : "px-3 py-2",
        )}
      >
        <div className="flex flex-wrap items-center gap-2">
          <Badge variant="neutral">
            <Hash className="mr-1 h-3 w-3" aria-hidden />
            v{evidence.version}
          </Badge>
          <Badge variant="info">{providerLabel}</Badge>
          <Badge variant={validationVariant} title="Validation status — not legal validity">
            <ShieldCheck className="mr-1 h-3 w-3" aria-hidden />
            {validationLabel}
          </Badge>
          <span className="inline-flex items-center gap-1 text-[11px] text-slate-500">
            <Percent className="h-3 w-3" aria-hidden />
            <span className="font-medium tabular-nums text-slate-700">
              {confidencePct}%
            </span>
            <span className="text-slate-400">confidence</span>
          </span>
          <span className="inline-flex items-center gap-1 text-[10px] text-slate-400">
            <Clock className="h-3 w-3" aria-hidden />
            {new Date(evidence.extracted_at).toLocaleString()}
          </span>
        </div>

        {/* Confidence bar */}
        <div className="mt-2">
          <ProgressBar
            value={evidence.confidence}
            tone={confidencePct >= 85 ? "emerald" : confidencePct >= 60 ? "amber" : "slate"}
            label={`Extraction confidence: ${confidencePct}%`}
          />
        </div>

        {/* Validation errors */}
        {evidence.validation_errors.length > 0 ? (
          <ul className="mt-2 space-y-0.5 rounded-sm border border-amber-200 bg-amber-50/50 px-2 py-1">
            {evidence.validation_errors.map((e, i) => (
              <li key={i} className="text-[11px] text-amber-800">
                <span className="font-medium">Validation issue:</span>{" "}
                {maskSensitive(e)}
              </li>
            ))}
          </ul>
        ) : null}
      </div>

      {/* Layer 5 / Step 6 — Evidence Quality panel */}
      <EvidenceQualityPanel
        quality={quality}
        loading={qualityLoading}
        error={qualityError}
        onRetry={onQualityRetry}
        compact={compact}
      />

      {/* Extracted fields with provenance */}
      <FieldsList fields={evidence.fields} compact={compact} />

      {/* Expandable raw OCR text */}
      <RawTextSection text={evidence.extracted_text} />

      {/* History list */}
      {history && history.length > 1 ? (
        <HistoryList history={history} currentVersion={evidence.version} />
      ) : null}
    </div>
  );
}

// ---------------------------------------------------------------------------
// EvidenceQualityPanel — Layer 5 / Step 6
// ---------------------------------------------------------------------------

interface EvidenceQualityPanelProps {
  quality?: EvidenceQualitySnapshot | null;
  loading?: boolean;
  error?: Error | string | null;
  onRetry?: () => void;
  compact?: boolean;
}

/**
 * EvidenceQualityPanel — renders the Step 5 quality snapshot.
 *
 * Shows:
 *   - quality_status (high / medium / low / insufficient) as a labelled badge
 *   - confidence percentage + progress bar
 *   - field_completeness percentage
 *   - provenance_completeness percentage
 *   - validation status (mapped via EVIDENCE_VALIDATION_LABELS)
 *   - provider (mapped via EVIDENCE_PROVIDER_LABELS)
 *   - extraction_version (e.g. "5.3.0")
 *   - assessed_at timestamp
 *
 * CRITICAL: This component is a PRESENTATION LAYER. It does NOT compute
 * quality_status, field_completeness, provenance_completeness, or
 * average_confidence. All values come from the backend Step 5 service.
 *
 * States:
 *   - quality === null AND !loading → render nothing (no evidence yet).
 *     The parent component handles the "no evidence" empty state.
 *   - loading AND !quality → render a small skeleton.
 *   - error → render an inline ErrorState with retry. The rest of the
 *     EvidenceDetail remains usable.
 *   - quality → render the panel.
 */
function EvidenceQualityPanel({
  quality,
  loading,
  error,
  onRetry,
  compact,
}: EvidenceQualityPanelProps) {
  // No quality data and not loading → render nothing.
  // The parent's empty state ("No evidence available") handles the
  // no-evidence case — we don't duplicate it here.
  if (!quality && !loading && !error) {
    return null;
  }

  if (loading && !quality) {
    return (
      <div
        className={cn(
          "rounded-md border border-slate-200 bg-white",
          compact ? "px-2.5 py-1.5" : "px-3 py-2",
        )}
        aria-label="Evidence quality loading"
      >
        <div className="h-3 w-1/2 animate-pulse rounded-sm bg-slate-200/80" />
        <div className="mt-1 h-2 w-3/4 animate-pulse rounded-sm bg-slate-200/80" />
      </div>
    );
  }

  if (error && !quality) {
    return (
      <div
        className={cn(
          "rounded-md border border-amber-200 bg-amber-50/50",
          compact ? "px-2.5 py-1.5" : "px-3 py-2",
        )}
        aria-label="Evidence quality unavailable"
      >
        <div className="flex items-center gap-1.5 text-[11px] font-medium text-amber-800">
          <Info className="h-3 w-3" aria-hidden />
          Evidence quality unavailable
        </div>
        <p className="mt-0.5 text-[10px] text-amber-700">
          {error instanceof Error ? error.message : String(error)}
        </p>
        {onRetry ? (
          <button
            type="button"
            onClick={onRetry}
            className="mt-1 rounded-md border border-amber-300 bg-white px-2 py-0.5 text-[10px] font-medium text-amber-700 hover:bg-amber-50"
            aria-label="Retry loading evidence quality"
          >
            Retry
          </button>
        ) : null}
      </div>
    );
  }

  if (!quality) {
    return null;
  }

  const qualityLabel =
    EVIDENCE_QUALITY_LABELS[quality.quality_status] ?? quality.quality_status;
  const qualityVariant =
    EVIDENCE_QUALITY_VARIANTS[quality.quality_status] ?? "neutral";
  const providerLabel =
    EVIDENCE_PROVIDER_LABELS[quality.provider] ?? quality.provider;
  const validationLabel =
    EVIDENCE_VALIDATION_LABELS[quality.quality.validation] ??
    quality.quality.validation;
  const confPct = Math.round(quality.quality.confidence * 100);
  const fieldPct = Math.round(quality.quality.field_completeness * 100);
  const provPct = Math.round(quality.quality.provenance_completeness * 100);

  return (
    <div
      className={cn(
        "rounded-md border border-slate-200 bg-white",
        compact ? "px-2.5 py-1.5" : "px-3 py-2",
      )}
      aria-label="Evidence quality"
    >
      {/* Header row — quality status + explanation tooltip */}
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-[10px] font-semibold uppercase tracking-wide text-slate-500">
          Evidence quality
        </span>
        <Badge variant={qualityVariant} title={EVIDENCE_QUALITY_EXPLANATION}>
          {qualityLabel}
        </Badge>
        <span
          className="inline-flex items-center gap-0.5 text-[10px] text-slate-400"
          title={EVIDENCE_QUALITY_EXPLANATION}
          aria-label="Evidence quality explanation"
        >
          <Info className="h-2.5 w-2.5" aria-hidden />
          <span className="hidden sm:inline">What&apos;s this?</span>
        </span>
      </div>

      {/* Dimension rows */}
      <dl className="mt-2 grid grid-cols-2 gap-x-3 gap-y-1 text-[11px]">
        <QualityDimensionRow
          label="Confidence"
          value={`${confPct}%`}
          barValue={quality.quality.confidence}
          barTone={confPct >= 85 ? "emerald" : confPct >= 60 ? "amber" : "slate"}
          barLabel={`Extraction confidence: ${confPct}%`}
        />
        <QualityDimensionRow
          label="Fields"
          value={`${fieldPct}% complete`}
          barValue={quality.quality.field_completeness}
          barTone={fieldPct >= 85 ? "emerald" : fieldPct >= 60 ? "amber" : "slate"}
          barLabel={`Field completeness: ${fieldPct}%`}
        />
        <QualityDimensionRow
          label="Provenance"
          value={`${provPct}% complete`}
          barValue={quality.quality.provenance_completeness}
          barTone={provPct >= 85 ? "emerald" : provPct >= 60 ? "amber" : "slate"}
          barLabel={`Provenance completeness: ${provPct}%`}
        />
        <div className="flex items-center justify-between gap-2">
          <dt className="text-slate-500">Validation</dt>
          <dd className="font-medium text-slate-700">{validationLabel}</dd>
        </div>
      </dl>

      {/* Footer — provider, extraction version, assessed_at */}
      <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-0.5 text-[10px] text-slate-400">
        <span title="OCR extraction provider">
          Extraction: {providerLabel}
        </span>
        <span title="Schema/algorithm version">
          Version: {quality.extraction_version}
        </span>
        <span title="When the quality snapshot was calculated">
          Quality assessed:{" "}
          {new Date(quality.assessed_at).toLocaleString()}
        </span>
      </div>
    </div>
  );
}

function QualityDimensionRow({
  label,
  value,
  barValue,
  barTone,
  barLabel,
}: {
  label: string;
  value: string;
  barValue: number;
  barTone: "slate" | "emerald" | "amber" | "orange" | "red" | "sky";
  barLabel: string;
}) {
  return (
    <div className="flex flex-col gap-0.5">
      <div className="flex items-center justify-between gap-2">
        <dt className="text-slate-500">{label}</dt>
        <dd className="font-medium tabular-nums text-slate-700">{value}</dd>
      </div>
      <ProgressBar value={barValue} tone={barTone} label={barLabel} />
    </div>
  );
}

// ---------------------------------------------------------------------------
// FieldsList — extract fields with provenance
// ---------------------------------------------------------------------------

function FieldsList({
  fields,
  compact,
}: {
  fields: Record<string, ExtractedField>;
  compact?: boolean;
}) {
  const entries = Object.entries(fields);
  if (entries.length === 0) {
    return (
      <p className="text-xs text-slate-500 italic">
        No fields were extracted for this document type.
      </p>
    );
  }
  return (
    <ul className={cn("space-y-1", compact ? "text-[11px]" : "text-xs")}>
      {entries.map(([name, f]) => (
        <FieldRow key={name} name={name} field={f} compact={compact} />
      ))}
    </ul>
  );
}

function FieldRow({
  name,
  field,
  compact,
}: {
  name: string;
  field: ExtractedField;
  compact?: boolean;
}) {
  const value = field.field_value;
  const isMissing = value === null || value === undefined;
  const confPct = Math.round(field.confidence * 100);

  return (
    <li className="rounded-sm border border-slate-100 bg-white px-2 py-1">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0 flex-1">
          <div className="font-medium text-slate-800">{name}</div>
          <div
            className={cn(
              "mt-0.5 break-words",
              isMissing ? "text-slate-400 italic" : "text-slate-900",
            )}
          >
            {isMissing ? "Not extracted" : maskSensitive(String(value))}
          </div>
          {/* Provenance */}
          <div className="mt-1 flex flex-wrap items-center gap-2 text-[10px] text-slate-400">
            <span title="Field-level extraction confidence">
              <Percent className="mr-0.5 inline h-2.5 w-2.5" aria-hidden />
              {confPct}%
            </span>
            {field.page != null ? (
              <span title="Page number">
                <FileText className="mr-0.5 inline h-2.5 w-2.5" aria-hidden />
                Page {field.page}
              </span>
            ) : (
              <span title="Page information unavailable">
                <FileText className="mr-0.5 inline h-2.5 w-2.5" aria-hidden />
                Page information unavailable
              </span>
            )}
            {field.source_text ? (
              <span
                className="inline-block max-w-full truncate"
                title={maskSensitive(field.source_text)}
              >
                Source:{" "}
                <span className="font-mono">
                  {maskSensitive(field.source_text)}
                </span>
              </span>
            ) : null}
          </div>
        </div>
      </div>
    </li>
  );
}

// ---------------------------------------------------------------------------
// RawTextSection — expandable raw OCR text
// ---------------------------------------------------------------------------

function RawTextSection({ text }: { text: string }) {
  const [expanded, setExpanded] = React.useState(false);
  if (!text || text.trim().length === 0) return null;

  return (
    <div className="rounded-md border border-slate-100 bg-slate-50/50">
      <button
        type="button"
        onClick={() => setExpanded(!expanded)}
        aria-expanded={expanded}
        aria-label="Toggle extracted text"
        className="flex w-full items-center gap-1.5 px-2.5 py-1.5 text-left text-xs font-medium text-slate-600 hover:bg-slate-100"
      >
        {expanded ? (
          <ChevronDown className="h-3 w-3" aria-hidden />
        ) : (
          <ChevronRight className="h-3 w-3" aria-hidden />
        )}
        View extracted text
      </button>
      {expanded ? (
        <pre
          className="max-h-96 overflow-auto whitespace-pre-wrap break-words border-t border-slate-100 px-2.5 py-2 text-[11px] font-mono text-slate-700"
          aria-label="Extracted OCR text"
        >
          {maskSensitive(text)}
        </pre>
      ) : null}
    </div>
  );
}

// ---------------------------------------------------------------------------
// HistoryList — list of evidence versions (newest first)
// ---------------------------------------------------------------------------

function HistoryList({
  history,
  currentVersion,
}: {
  history: DocumentEvidence[];
  currentVersion: number;
}) {
  const sorted = [...history].sort((a, b) => b.version - a.version);
  return (
    <Card>
      <CardHeader>
        <CardTitle>Evidence history — {history.length} versions</CardTitle>
      </CardHeader>
      <CardContent>
        <ul className="space-y-1">
          {sorted.map((ev) => {
            const isLatest = ev.version === currentVersion;
            const providerLabel =
              EVIDENCE_PROVIDER_LABELS[ev.provider] ?? ev.provider;
            const validationLabel =
              EVIDENCE_VALIDATION_LABELS[ev.validation_status] ??
              ev.validation_status;
            return (
              <li
                key={ev.id}
                className={cn(
                  "flex flex-wrap items-center gap-2 rounded-sm border px-2 py-1 text-[11px]",
                  isLatest
                    ? "border-slate-300 bg-slate-50"
                    : "border-slate-100 bg-white",
                )}
              >
                <Badge variant={isLatest ? "neutral" : "neutral"}>
                  v{ev.version}
                  {isLatest ? " · latest" : ""}
                </Badge>
                <span className="text-slate-600">{providerLabel}</span>
                <Badge variant={EVIDENCE_VALIDATION_VARIANTS[ev.validation_status] ?? "neutral"}>
                  {validationLabel}
                </Badge>
                <span className="text-slate-500 tabular-nums">
                  {Math.round(ev.confidence * 100)}%
                </span>
                <span className="text-slate-400">
                  {new Date(ev.extracted_at).toLocaleString()}
                </span>
              </li>
            );
          })}
        </ul>
      </CardContent>
    </Card>
  );
}

// ---------------------------------------------------------------------------
// Small standalone card for the parent section to use
// ---------------------------------------------------------------------------

export function EvidenceDetailCard({
  evidence,
  history,
  loading,
  error,
  onRetry,
  onClose,
  quality,
  qualityLoading,
  qualityError,
  onQualityRetry,
}: EvidenceDetailProps & { onClose?: () => void }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>Evidence detail</CardTitle>
        {onClose ? (
          <Button size="sm" variant="ghost" onClick={onClose}>
            Close
          </Button>
        ) : null}
      </CardHeader>
      <CardContent>
        <EvidenceDetail
          evidence={evidence}
          history={history}
          loading={loading}
          error={error}
          onRetry={onRetry}
          quality={quality}
          qualityLoading={qualityLoading}
          qualityError={qualityError}
          onQualityRetry={onQualityRetry}
        />
      </CardContent>
    </Card>
  );
}
