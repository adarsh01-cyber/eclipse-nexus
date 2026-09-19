"use client";

import * as React from "react";
import {
  ChevronDown,
  ChevronRight,
  Clock,
  Globe,
  Info,
  MapPin,
  Ruler,
  ShieldAlert,
} from "lucide-react";
import { useIntelligence } from "@/hooks/useIntelligence";
import {
  INTELLIGENCE_FRESHNESS_LABELS,
  INTELLIGENCE_FRESHNESS_VARIANTS,
  INTELLIGENCE_SEVERITY_LABELS,
  INTELLIGENCE_SEVERITY_VARIANTS,
} from "@/types/api";
import type {
  IntelligenceSignal,
  IntelligenceSource,
} from "@/types/api";
import { Badge } from "@/components/ui/Badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { EmptyState } from "@/components/ui/EmptyState";
import { ErrorState } from "@/components/ui/ErrorState";
import { SkeletonLines } from "@/components/ui/Skeleton";

interface IntelligenceSectionProps {
  parcelId: string | null;
}

/**
 * IntelligenceSection — Layer 7 / Step 3
 *
 * Renders contextual intelligence signals from
 * GET /api/v1/parcels/{parcel_id}/intelligence.
 *
 * The frontend is a PURE PRESENTATION layer. It NEVER calculates:
 * - intelligence signals
 * - distance
 * - quality
 * - freshness
 * - severity
 * All values come from the backend IntelligenceEngine.
 */
export function IntelligenceSection({ parcelId }: IntelligenceSectionProps) {
  const { data, loading, error, refetch } = useIntelligence(parcelId);

  if (parcelId === null) {
    return null;
  }

  if (loading && !data) {
    return (
      <Card>
        <CardHeader>
          <CardTitle>Contextual intelligence</CardTitle>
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
          <CardTitle>Contextual intelligence</CardTitle>
        </CardHeader>
        <CardContent>
          <ErrorState
            title="Contextual intelligence unavailable"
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

  const hasSignals = data.signals.length > 0;

  return (
    <>
      <Card>
        <CardHeader>
          <CardTitle>Contextual intelligence</CardTitle>
          {hasSignals ? (
            <span className="text-[10px] uppercase tracking-wide text-slate-400">
              {data.summary.total_signals} signal(s)
            </span>
          ) : null}
        </CardHeader>
        <CardContent>
          {!hasSignals ? (
            <EmptyState
              title="No contextual intelligence signals available."
              description="No external context matched this parcel. This does not imply safety or risk."
              icon={<Globe className="h-5 w-5" />}
            />
          ) : (
            <ul className="space-y-2">
              {data.signals.map((sig) => (
                <SignalCard
                  key={sig.signal_id}
                  signal={sig}
                  sources={data.sources}
                />
              ))}
            </ul>
          )}

          {/* Sources + provenance */}
          {data.sources.length > 0 ? (
            <SourcesAndProvenance data={data} />
          ) : null}
        </CardContent>
      </Card>
    </>
  );
}

// ---------------------------------------------------------------------------
// SignalCard — one intelligence signal
// ---------------------------------------------------------------------------

function SignalCard({
  signal,
  sources,
}: {
  signal: IntelligenceSignal;
  sources: IntelligenceSource[];
}) {
  const [expanded, setExpanded] = React.useState(false);

  const sevLabel =
    INTELLIGENCE_SEVERITY_LABELS[signal.severity] ?? signal.severity;
  const sevVariant =
    INTELLIGENCE_SEVERITY_VARIANTS[signal.severity] ?? "neutral";
  const freshLabel =
    INTELLIGENCE_FRESHNESS_LABELS[signal.quality.temporal_freshness] ??
    signal.quality.temporal_freshness;
  const freshVariant =
    INTELLIGENCE_FRESHNESS_VARIANTS[signal.quality.temporal_freshness] ??
    "neutral";

  // Find source for this signal
  const source = sources.find((s) => s.source_id === signal.source_id);
  const isFixture =
    source?.provider === "fixture" || source?.license === "fixture";

  return (
    <li className="rounded-md border border-slate-100 bg-slate-50/50">
      <button
        type="button"
        onClick={() => setExpanded(!expanded)}
        aria-expanded={expanded}
        aria-label={`Toggle details for ${signal.title}`}
        className="flex w-full items-center gap-2 px-2.5 py-1.5 text-left hover:bg-slate-100"
      >
        {expanded ? (
          <ChevronDown className="h-3 w-3 shrink-0 text-slate-400" aria-hidden />
        ) : (
          <ChevronRight className="h-3 w-3 shrink-0 text-slate-400" aria-hidden />
        )}
        <span className="min-w-0 flex-1">
          <span className="block truncate text-xs font-medium text-slate-900">
            {signal.title}
          </span>
          <span className="block truncate text-[10px] text-slate-400">
            {signal.signal_type}
            {source ? ` · ${source.data_category}` : ""}
          </span>
        </span>
        <Badge variant={sevVariant}>{sevLabel}</Badge>
        <Badge variant={freshVariant} title="Temporal freshness">
          {freshLabel}
        </Badge>
      </button>

      {expanded ? (
        <div className="border-t border-slate-100 px-2.5 py-2 text-[11px] text-slate-600">
          {/* Description */}
          <p className="mb-1.5">{signal.description}</p>

          {/* Spatial + distance */}
          <div className="mb-1 flex flex-wrap items-center gap-x-3 gap-y-0.5 text-[10px] text-slate-400">
            {signal.spatial_relation ? (
              <span title="Spatial relationship" className="inline-flex items-center gap-0.5">
                <MapPin className="h-2.5 w-2.5" aria-hidden />
                {signal.spatial_relation}
              </span>
            ) : null}
            {signal.distance_meters !== null ? (
              <span title="Distance" className="inline-flex items-center gap-0.5">
                <Ruler className="h-2.5 w-2.5" aria-hidden />
                {formatDistance(signal.distance_meters)}
              </span>
            ) : (
              <span className="text-slate-300">Distance unavailable</span>
            )}
            {signal.value !== null && signal.value !== undefined ? (
              <span>
                Value: {String(signal.value)}
                {signal.unit ? ` ${signal.unit}` : ""}
              </span>
            ) : null}
          </div>

          {/* Quality */}
          <div className="mb-1 flex flex-wrap items-center gap-x-3 gap-y-0.5 text-[10px] text-slate-400">
            <span title="Source available">
              Source: {signal.quality.source_available ? "available" : "unavailable"}
            </span>
            <span>
              Spatial confidence: {Math.round(signal.quality.spatial_confidence * 100)}%
            </span>
            <span>
              Data completeness: {Math.round(signal.quality.data_completeness * 100)}%
            </span>
            <span>Provider: {signal.quality.provider_reliability}</span>
          </div>

          {/* Timing */}
          <div className="mb-1 flex flex-wrap items-center gap-x-3 gap-y-0.5 text-[10px] text-slate-400">
            {signal.observed_at ? (
              <span title="Observed at">
                <Clock className="mr-0.5 inline h-2.5 w-2.5" aria-hidden />
                Observed: {new Date(signal.observed_at).toLocaleDateString()}
              </span>
            ) : null}
            <span title="Retrieved at">
              Retrieved: {new Date(signal.retrieved_at).toLocaleDateString()}
            </span>
          </div>

          {/* Source info */}
          {source ? (
            <div className="mt-1 rounded-sm bg-white px-2 py-1 text-[10px] text-slate-500">
              <span className="font-medium">{source.source_name}</span>
              {isFixture ? (
                <span className="ml-1 text-amber-600">(SYNTHETIC fixture)</span>
              ) : null}
              <span className="ml-2 text-slate-400">{source.provider}</span>
              <span className="ml-2 text-slate-400">{source.license}</span>
            </div>
          ) : null}

          {/* Per-signal provenance */}
          <div className="mt-0.5 font-mono text-[9px] text-slate-300">
            norm: {signal.provenance.normalization_version} ·
            src: {signal.provenance.source_id}
          </div>
        </div>
      ) : null}
    </li>
  );
}

// ---------------------------------------------------------------------------
// SourcesAndProvenance
// ---------------------------------------------------------------------------

function SourcesAndProvenance({
  data,
}: {
  data: import("@/types/api").IntelligenceSnapshot;
}) {
  const [showSources, setShowSources] = React.useState(false);

  return (
    <div className="mt-3 border-t border-slate-100 pt-2">
      <button
        type="button"
        onClick={() => setShowSources(!showSources)}
        aria-expanded={showSources}
        aria-label="Toggle sources and provenance"
        className="flex items-center gap-1 text-[10px] font-medium text-slate-500 hover:text-slate-700"
      >
        {showSources ? (
          <ChevronDown className="h-3 w-3" aria-hidden />
        ) : (
          <ChevronRight className="h-3 w-3" aria-hidden />
        )}
        Sources &amp; provenance
      </button>

      {showSources ? (
        <div className="mt-1 space-y-2 text-[10px] text-slate-500">
          {/* Source list */}
          <div>
            <span className="font-medium text-slate-600">Sources consulted:</span>
            <ul className="mt-0.5 space-y-0.5">
              {data.sources.map((src) => (
                <li key={src.source_id} className="flex flex-wrap items-center gap-1.5">
                  <span className="font-medium text-slate-600">{src.source_name}</span>
                  <span className="text-slate-400">{src.data_category}</span>
                  <span className="text-slate-400">{src.provider}</span>
                  {src.provider === "fixture" || src.license === "fixture" ? (
                    <span className="text-amber-600">SYNTHETIC</span>
                  ) : null}
                </li>
              ))}
            </ul>
          </div>

          {/* Snapshot provenance */}
          <div>
            <span className="font-medium text-slate-600">Provenance:</span>
            <div className="mt-0.5 flex flex-wrap gap-x-3 gap-y-0.5">
              <span>Methodology: {data.provenance.methodology_version}</span>
              <span>Engine: {data.provenance.engine_version}</span>
              <span>Normalization: {data.provenance.normalization_version}</span>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function formatDistance(meters: number): string {
  if (meters < 1000) {
    return `${Math.round(meters)} m`;
  }
  return `${(meters / 1000).toFixed(1)} km`;
}
