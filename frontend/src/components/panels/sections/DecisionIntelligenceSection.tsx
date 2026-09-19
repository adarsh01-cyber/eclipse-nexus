"use client";

import * as React from "react";
import {
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Clock,
  FileText,
  Gauge,
  Info,
  ShieldAlert,
  ShieldCheck,
} from "lucide-react";
import { useDecision } from "@/hooks/useDecision";
import {
  DECISION_CLASSIFICATION_LABELS,
  DECISION_CLASSIFICATION_VARIANTS,
  DECISION_FACTOR_STATUS_LABELS,
  DECISION_INTELLIGENCE_EXPLANATION,
  DECISION_STATE_LABELS,
  DECISION_STATE_VARIANTS,
  EVIDENCE_PROVIDER_LABELS,
} from "@/types/api";
import type {
  BlockingCondition,
  DecisionFactor,
  DecisionIntelligenceSnapshot,
  EvidenceReference,
  UnresolvedCondition,
} from "@/types/api";
import { Badge } from "@/components/ui/Badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { EmptyState } from "@/components/ui/EmptyState";
import { ErrorState } from "@/components/ui/ErrorState";
import { ProgressBar } from "@/components/ui/ProgressBar";
import { Skeleton, SkeletonLines } from "@/components/ui/Skeleton";
import { cn } from "@/components/ui/cn";

interface DecisionIntelligenceSectionProps {
  /** The business parcel_id string (e.g. "PARC001"). */
  parcelId: string | null;
}

/**
 * DecisionIntelligenceSection — Layer 6 / Step 3
 *
 * Renders the Decision Intelligence Snapshot from
 * GET /api/v1/parcels/{parcel_id}/decision.
 *
 * The frontend is a PURE PRESENTATION layer. It NEVER calculates:
 * - decision_state
 * - risk_score
 * - decision factors
 * - blocking conditions
 * - data completeness
 * - thresholds
 *
 * All values come from the backend DecisionEngine.
 */
export function DecisionIntelligenceSection({
  parcelId,
}: DecisionIntelligenceSectionProps) {
  const { data, loading, error, refetch } = useDecision(parcelId);

  if (parcelId === null) {
    return null;
  }

  if (loading && !data) {
    return (
      <Card>
        <CardHeader>
          <CardTitle>Decision intelligence</CardTitle>
        </CardHeader>
        <CardContent>
          <SkeletonLines count={4} />
        </CardContent>
      </Card>
    );
  }

  if (error) {
    return (
      <Card>
        <CardHeader>
          <CardTitle>Decision intelligence</CardTitle>
        </CardHeader>
        <CardContent>
          <ErrorState
            title="Decision intelligence unavailable"
            error={error}
            onRetry={refetch}
          />
        </CardContent>
      </Card>
    );
  }

  if (!data) {
    return null;
  }

  return (
    <>
      {/* Main decision state card */}
      <Card>
        <CardHeader>
          <CardTitle>Decision intelligence</CardTitle>
          <span
            className="inline-flex items-center gap-0.5 text-[10px] text-slate-400"
            title={DECISION_INTELLIGENCE_EXPLANATION}
          >
            <Info className="h-2.5 w-2.5" aria-hidden />
            <span className="hidden sm:inline">What&apos;s this?</span>
          </span>
        </CardHeader>
        <CardContent>
          <DecisionStateDisplay snapshot={data} />

          {/* Data completeness */}
          <div className="mt-3">
            <div className="flex items-center justify-between gap-2 text-[11px]">
              <span className="text-slate-500">Data completeness</span>
              <span className="font-medium tabular-nums text-slate-700">
                {Math.round(data.data_completeness * 100)}%
              </span>
            </div>
            <ProgressBar
              value={data.data_completeness}
              tone={
                data.data_completeness >= 0.8
                  ? "emerald"
                  : data.data_completeness >= 0.4
                    ? "amber"
                    : "slate"
              }
              label={`Data completeness: ${Math.round(data.data_completeness * 100)}%`}
            />
          </div>

          {/* Methodology version */}
          <div className="mt-2 text-[10px] text-slate-400">
            Decision methodology: {data.methodology_version}
          </div>
        </CardContent>
      </Card>

      {/* Decision factors */}
      {data.decision_factors.length > 0 ? (
        <Card>
          <CardHeader>
            <CardTitle>Decision factors — {data.decision_factors.length}</CardTitle>
          </CardHeader>
          <CardContent>
            <ul className="space-y-1">
              {data.decision_factors.map((f) => (
                <FactorRow key={f.factor_key} factor={f} />
              ))}
            </ul>
          </CardContent>
        </Card>
      ) : null}

      {/* Blocking conditions */}
      {data.blocking_conditions.length > 0 ? (
        <Card>
          <CardHeader>
            <CardTitle>
              Blocking conditions — {data.blocking_conditions.length}
            </CardTitle>
          </CardHeader>
          <CardContent>
            <ul className="space-y-1">
              {data.blocking_conditions.map((bc, i) => (
                <BlockingConditionRow key={i} condition={bc} />
              ))}
            </ul>
          </CardContent>
        </Card>
      ) : null}

      {/* Unresolved conditions */}
      {data.unresolved_conditions.length > 0 ? (
        <Card>
          <CardHeader>
            <CardTitle>
              Unresolved conditions — {data.unresolved_conditions.length}
            </CardTitle>
          </CardHeader>
          <CardContent>
            <ul className="space-y-1">
              {data.unresolved_conditions.map((uc, i) => (
                <UnresolvedConditionRow key={i} condition={uc} />
              ))}
            </ul>
          </CardContent>
        </Card>
      ) : null}

      {/* References + provenance */}
      <Card>
        <CardHeader>
          <CardTitle>References &amp; provenance</CardTitle>
        </CardHeader>
        <CardContent>
          <ReferencesAndProvenance snapshot={data} />
        </CardContent>
      </Card>
    </>
  );
}

// ---------------------------------------------------------------------------
// DecisionStateDisplay — the primary state badge + summary text
// ---------------------------------------------------------------------------

function DecisionStateDisplay({
  snapshot,
}: {
  snapshot: DecisionIntelligenceSnapshot;
}) {
  const stateLabel =
    DECISION_STATE_LABELS[snapshot.decision_state] ?? snapshot.decision_state;
  const stateVariant =
    DECISION_STATE_VARIANTS[snapshot.decision_state] ?? "neutral";

  const icon = (() => {
    switch (snapshot.decision_state) {
      case "BLOCKED":
        return <ShieldAlert className="h-5 w-5 text-red-500" aria-hidden />;
      case "INSUFFICIENT_INFORMATION":
        return <Info className="h-5 w-5 text-slate-400" aria-hidden />;
      case "REVIEW_REQUIRED":
        return <AlertTriangle className="h-5 w-5 text-amber-500" aria-hidden />;
      case "READY_FOR_REVIEW":
        return <CheckCircle2 className="h-5 w-5 text-emerald-500" aria-hidden />;
      default:
        return <Info className="h-5 w-5 text-slate-400" aria-hidden />;
    }
  })();

  return (
    <div>
      <div className="flex items-center gap-2">
        {icon}
        <Badge variant={stateVariant} title={DECISION_INTELLIGENCE_EXPLANATION}>
          {stateLabel}
        </Badge>
      </div>
      <p className="mt-2 text-xs text-slate-600">
        {snapshot.decision_summary}
      </p>
    </div>
  );
}

// ---------------------------------------------------------------------------
// FactorRow — one decision factor
// ---------------------------------------------------------------------------

function FactorRow({ factor }: { factor: DecisionFactor }) {
  const [expanded, setExpanded] = React.useState(false);
  const classLabel =
    DECISION_CLASSIFICATION_LABELS[factor.classification] ??
    factor.classification;
  const classVariant =
    DECISION_CLASSIFICATION_VARIANTS[factor.classification] ?? "neutral";
  const statusLabel =
    DECISION_FACTOR_STATUS_LABELS[factor.status] ?? factor.status;

  const hasDetails =
    factor.findings_count > 0 ||
    factor.critical_findings > 0 ||
    factor.missing_data.length > 0 ||
    factor.description;

  return (
    <li className="rounded-sm border border-slate-100 bg-white px-2 py-1">
      <button
        type="button"
        onClick={() => hasDetails && setExpanded(!expanded)}
        className={cn(
          "flex w-full items-center gap-2 text-left",
          hasDetails && "cursor-pointer hover:bg-slate-50",
        )}
        aria-expanded={expanded}
        aria-label={`Toggle details for ${factor.factor_label}`}
      >
        {hasDetails ? (
          expanded ? (
            <ChevronDown className="h-3 w-3 shrink-0 text-slate-400" aria-hidden />
          ) : (
            <ChevronRight className="h-3 w-3 shrink-0 text-slate-400" aria-hidden />
          )
        ) : (
          <span className="w-3 shrink-0" />
        )}
        <span className="w-28 shrink-0 truncate text-xs font-medium text-slate-700">
          {factor.factor_label}
        </span>
        <Badge variant={classVariant}>{classLabel}</Badge>
        <span className="text-[10px] text-slate-400">{statusLabel}</span>
        {factor.risk_score !== null ? (
          <span className="ml-auto shrink-0 text-[10px] tabular-nums text-slate-500">
            score: {factor.risk_score}
          </span>
        ) : null}
      </button>
      {expanded && hasDetails ? (
        <div className="mt-1 border-t border-slate-100 px-1 py-1 text-[11px] text-slate-500">
          {factor.description ? (
            <p className="mb-1">{factor.description}</p>
          ) : null}
          {factor.findings_count > 0 ? (
            <p>
              Findings: {factor.findings_count}
              {factor.critical_findings > 0
                ? ` (${factor.critical_findings} critical)`
                : ""}
            </p>
          ) : null}
          {factor.missing_data.length > 0 ? (
            <p className="text-amber-600">
              Missing: {factor.missing_data.join(", ")}
            </p>
          ) : null}
          {factor.evidence_verified ? (
            <p className="text-emerald-600">
              Evidence verified
              {factor.evidence_quality
                ? ` (quality: ${factor.evidence_quality})`
                : ""}
            </p>
          ) : null}
          {factor.provenance.risk_findings.length > 0 ? (
            <p className="font-mono text-[10px] text-slate-400">
              Rules: {factor.provenance.risk_findings.join(", ")}
            </p>
          ) : null}
        </div>
      ) : null}
    </li>
  );
}

// ---------------------------------------------------------------------------
// BlockingConditionRow
// ---------------------------------------------------------------------------

function BlockingConditionRow({ condition }: { condition: BlockingCondition }) {
  return (
    <li className="rounded-sm border border-red-200 bg-red-50/50 px-2 py-1">
      <div className="flex items-center gap-1.5">
        <ShieldAlert className="h-3 w-3 text-red-500" aria-hidden />
        <span className="text-xs font-medium text-red-900">
          {condition.condition}
        </span>
        <span className="text-[10px] text-slate-400">({condition.source})</span>
      </div>
      <p className="mt-0.5 text-[11px] text-red-700">{condition.detail}</p>
      {condition.risk_assessment_id ? (
        <p className="text-[10px] text-slate-400">
          Risk assessment: #{condition.risk_assessment_id}
        </p>
      ) : null}
      {condition.alert_id ? (
        <p className="text-[10px] text-slate-400">
          Alert: #{condition.alert_id}
        </p>
      ) : null}
    </li>
  );
}

// ---------------------------------------------------------------------------
// UnresolvedConditionRow
// ---------------------------------------------------------------------------

function UnresolvedConditionRow({
  condition,
}: {
  condition: UnresolvedCondition;
}) {
  return (
    <li className="rounded-sm border border-amber-200 bg-amber-50/50 px-2 py-1">
      <div className="flex items-center gap-1.5">
        <AlertTriangle className="h-3 w-3 text-amber-500" aria-hidden />
        <span className="text-xs font-medium text-amber-900">
          {condition.condition}
        </span>
        <span className="text-[10px] text-slate-400">({condition.source})</span>
      </div>
      <p className="mt-0.5 text-[11px] text-amber-700">{condition.detail}</p>
      {condition.risk_assessment_id ? (
        <p className="text-[10px] text-slate-400">
          Risk assessment: #{condition.risk_assessment_id}
        </p>
      ) : null}
    </li>
  );
}

// ---------------------------------------------------------------------------
// ReferencesAndProvenance — risk ref, alert ref, evidence summary, provenance
// ---------------------------------------------------------------------------

function ReferencesAndProvenance({
  snapshot,
}: {
  snapshot: DecisionIntelligenceSnapshot;
}) {
  const [showEvidence, setShowEvidence] = React.useState(false);
  const [showProvenance, setShowProvenance] = React.useState(false);

  return (
    <div className="space-y-2 text-[11px]">
      {/* Risk reference */}
      {snapshot.risk_reference ? (
        <div>
          <div className="flex items-center gap-1.5 text-slate-500">
            <ShieldCheck className="h-3 w-3" aria-hidden />
            <span className="font-medium">Risk assessment reference</span>
          </div>
          <div className="mt-0.5 flex flex-wrap gap-x-3 gap-y-0.5 text-slate-600">
            <span>
              ID: {snapshot.risk_reference.risk_assessment_id}
            </span>
            <span>
              Score: {snapshot.risk_reference.risk_score}
            </span>
            <span>Level: {snapshot.risk_reference.risk_level}</span>
            <span>
              Assessed:{" "}
              {new Date(snapshot.risk_reference.assessed_at).toLocaleString()}
            </span>
          </div>
        </div>
      ) : (
        <p className="text-slate-400 italic">
          No risk assessment available.
        </p>
      )}

      {/* Alert reference */}
      <div>
        <div className="flex items-center gap-1.5 text-slate-500">
          <AlertTriangle className="h-3 w-3" aria-hidden />
          <span className="font-medium">Active alerts</span>
        </div>
        <div className="mt-0.5 text-slate-600">
          {snapshot.alert_reference.active_alert_count > 0 ? (
            <>
              <span>
                {snapshot.alert_reference.active_alert_count} active alert(s)
              </span>
              {snapshot.alert_reference.max_severity ? (
                <span className="ml-2">
                  Max severity: {snapshot.alert_reference.max_severity}
                </span>
              ) : null}
              {snapshot.alert_reference.alert_types.length > 0 ? (
                <span className="ml-2 text-slate-400">
                  ({snapshot.alert_reference.alert_types.join(", ")})
                </span>
              ) : null}
            </>
          ) : (
            <span className="text-emerald-600">No active alerts</span>
          )}
        </div>
      </div>

      {/* Evidence summary */}
      <div>
        <div className="flex items-center gap-1.5 text-slate-500">
          <FileText className="h-3 w-3" aria-hidden />
          <span className="font-medium">Evidence coverage</span>
        </div>
        <div className="mt-0.5 flex flex-wrap gap-x-3 gap-y-0.5 text-slate-600">
          <span>
            {snapshot.evidence_reference.documents_with_evidence} /{" "}
            {snapshot.evidence_reference.total_documents} with evidence
          </span>
          <span>
            Eligible:{" "}
            {snapshot.evidence_reference.documents_with_eligible_evidence}
          </span>
          <span>
            Avg confidence:{" "}
            {Math.round(snapshot.evidence_reference.average_confidence * 100)}%
          </span>
        </div>
        {Object.entries(snapshot.evidence_reference.quality_distribution).some(
          ([, v]) => v > 0,
        ) ? (
          <div className="mt-0.5 flex flex-wrap gap-1">
            {Object.entries(snapshot.evidence_reference.quality_distribution).map(
              ([k, v]) =>
                v > 0 ? (
                  <Badge key={k} variant="neutral">
                    {k}: {v}
                  </Badge>
                ) : null,
            )}
          </div>
        ) : null}
      </div>

      {/* Supporting evidence (expandable) */}
      {snapshot.supporting_evidence.length > 0 ? (
        <div>
          <button
            type="button"
            onClick={() => setShowEvidence(!showEvidence)}
            aria-expanded={showEvidence}
            aria-label="Toggle supporting evidence"
            className="flex items-center gap-1 text-slate-500 hover:text-slate-700"
          >
            {showEvidence ? (
              <ChevronDown className="h-3 w-3" aria-hidden />
            ) : (
              <ChevronRight className="h-3 w-3" aria-hidden />
            )}
            <span className="font-medium">
              Supporting evidence ({snapshot.supporting_evidence.length})
            </span>
          </button>
          {showEvidence ? (
            <ul className="mt-1 space-y-0.5">
              {snapshot.supporting_evidence.map((ev) => (
                <EvidenceRefRow key={ev.evidence_id} evidence={ev} />
              ))}
            </ul>
          ) : null}
        </div>
      ) : null}

      {/* Provenance (expandable) */}
      <div>
        <button
          type="button"
          onClick={() => setShowProvenance(!showProvenance)}
          aria-expanded={showProvenance}
          aria-label="Toggle provenance details"
          className="flex items-center gap-1 text-slate-500 hover:text-slate-700"
        >
          {showProvenance ? (
            <ChevronDown className="h-3 w-3" aria-hidden />
          ) : (
            <ChevronRight className="h-3 w-3" aria-hidden />
          )}
          <span className="font-medium">Provenance</span>
        </button>
        {showProvenance ? (
          <div className="mt-1 space-y-0.5 text-slate-500">
            {snapshot.provenance.risk_assessment_id ? (
              <p>
                Risk assessment: #{snapshot.provenance.risk_assessment_id}
                {snapshot.provenance.risk_assessment_assessed_at
                  ? ` (${new Date(snapshot.provenance.risk_assessment_assessed_at).toLocaleString()})`
                  : ""}
              </p>
            ) : null}
            {snapshot.provenance.evidence_ids_considered.length > 0 ? (
              <p>
                Evidence IDs:{" "}
                {snapshot.provenance.evidence_ids_considered.join(", ")}
              </p>
            ) : null}
            {Object.keys(snapshot.provenance.evidence_versions).length > 0 ? (
              <p>
                Evidence versions:{" "}
                {Object.entries(snapshot.provenance.evidence_versions)
                  .map(([id, ver]) => `ev#${id} v${ver}`)
                  .join(", ")}
              </p>
            ) : null}
            {snapshot.provenance.alert_ids.length > 0 ? (
              <p>Alert IDs: {snapshot.provenance.alert_ids.join(", ")}</p>
            ) : null}
            <p>Methodology: {snapshot.provenance.methodology_version}</p>
            <p>Engine: {snapshot.provenance.engine_version}</p>
          </div>
        ) : null}
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// EvidenceRefRow — one supporting evidence reference
// ---------------------------------------------------------------------------

function EvidenceRefRow({ evidence }: { evidence: EvidenceReference }) {
  return (
    <li className="flex flex-wrap items-center gap-2 text-[10px] text-slate-500">
      <span className="font-mono">ev#{evidence.evidence_id}</span>
      <span>doc#{evidence.document_id}</span>
      <span>v{evidence.version}</span>
      <span className="truncate">{evidence.document_type}</span>
      <Badge variant={evidence.eligible ? "low" : "neutral"}>
        {evidence.quality_status}
      </Badge>
      <span className="tabular-nums">
        {Math.round(evidence.confidence * 100)}%
      </span>
    </li>
  );
}
