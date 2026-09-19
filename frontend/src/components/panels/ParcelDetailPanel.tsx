"use client";

import * as React from "react";
import { ArrowLeft, MapPin } from "lucide-react";
import { useParcelDetail } from "@/hooks/useParcelDetail";
import { ErrorState } from "@/components/ui/ErrorState";
import { Skeleton, SkeletonLines } from "@/components/ui/Skeleton";
import { Button } from "@/components/ui/Button";
import { ParcelHeader } from "@/components/panels/sections/ParcelHeader";
import { LitigationSection } from "@/components/panels/sections/LitigationSection";
import { EncumbranceSection } from "@/components/panels/sections/EncumbranceSection";
import { CompensationSection } from "@/components/panels/sections/CompensationSection";
import { DocumentsSection } from "@/components/panels/sections/DocumentsSection";
import { DocumentEvidenceSection } from "@/components/panels/sections/DocumentEvidenceSection";
import { DecisionIntelligenceSection } from "@/components/panels/sections/DecisionIntelligenceSection";
import { IntelligenceSection } from "@/components/panels/sections/IntelligenceSection";
import { ActionsSection } from "@/components/panels/sections/ActionsSection";
import { NearbySection } from "@/components/panels/sections/NearbySection";
import { RiskIntelligenceSection } from "@/components/panels/sections/RiskIntelligenceSection";

interface ParcelDetailPanelProps {
  parcelId: string | null;
  onBack: () => void;
  /** Called when the user clicks a nearby parcel row. */
  onSelect?: (parcelId: string) => void;
}

/**
 * ParcelDetailPanel — full per-parcel view, shown when a parcel is
 * selected. Sections populate as their parallel fetches resolve.
 *
 * Layer 5 / Step 4: a new <DocumentEvidenceSection /> is added
 * immediately after the existing <DocumentsSection />. The existing
 * DocumentsSection continues to show the raw document list (metadata
 * only) — the new section shows the persisted evidence layer.
 */
export function ParcelDetailPanel({ parcelId, onBack, onSelect }: ParcelDetailPanelProps) {
  const detail = useParcelDetail(parcelId);

  if (!parcelId) {
    return null;
  }

  if (detail.loading && !detail.parcel) {
    return (
      <div className="space-y-3 p-3">
        <button
          type="button"
          onClick={onBack}
          className="inline-flex items-center gap-1 text-xs text-slate-500 hover:text-slate-700"
        >
          <ArrowLeft className="h-3 w-3" /> Back
        </button>
        <SkeletonLines count={4} />
        <Skeleton height="6rem" />
        <Skeleton height="6rem" />
        <Skeleton height="6rem" />
      </div>
    );
  }

  if (detail.error) {
    return (
      <div className="p-3">
        <button
          type="button"
          onClick={onBack}
          className="mb-2 inline-flex items-center gap-1 text-xs text-slate-500 hover:text-slate-700"
        >
          <ArrowLeft className="h-3 w-3" /> Back
        </button>
        <ErrorState
          title="Cannot load parcel"
          error={detail.error}
          onRetry={detail.refetch}
        />
      </div>
    );
  }

  if (!detail.parcel) {
    return (
      <div className="p-3">
        <button
          type="button"
          onClick={onBack}
          className="mb-2 inline-flex items-center gap-1 text-xs text-slate-500 hover:text-slate-700"
        >
          <ArrowLeft className="h-3 w-3" /> Back
        </button>
        <ErrorState
          title="Parcel not found"
          error={`Parcel ${parcelId} does not exist.`}
        />
      </div>
    );
  }

  const p = detail.parcel;

  return (
    <div className="flex h-full flex-col">
      {/* Header bar */}
      <div className="flex items-center justify-between border-b border-slate-200 px-3 py-2">
        <Button variant="ghost" size="sm" onClick={onBack}>
          <ArrowLeft className="h-3.5 w-3.5" /> Back
        </Button>
        <span className="text-[10px] uppercase tracking-wide text-slate-400">
          Parcel details
        </span>
      </div>

      {/* Scrollable content */}
      <div className="min-h-0 flex-1 space-y-3 overflow-y-auto px-3 py-3">
        <ParcelHeader parcel={p} />

        {/* Layer 4 — risk intelligence (structured assessment + breakdown) */}
        <RiskIntelligenceSection
          parcelId={p.parcel_id}
          onAssessed={detail.refetch}
        />

        {/* Layer 6 / Step 3 — decision intelligence (read-only snapshot) */}
        <DecisionIntelligenceSection parcelId={p.parcel_id} />

        {/* Layer 7 / Step 3 — contextual intelligence (read-only) */}
        <IntelligenceSection parcelId={p.parcel_id} />

        <LitigationSection
          litigation={detail.litigation}
          loading={detail.loading}
        />

        <EncumbranceSection
          encumbrances={detail.encumbrances}
          loading={detail.loading}
        />

        <CompensationSection
          awards={detail.awards}
          payments={detail.payments}
          loading={detail.loading}
        />

        <DocumentsSection
          documents={detail.documents}
          loading={detail.loading}
        />

        {/* Layer 5 / Step 4 — persisted document evidence */}
        <DocumentEvidenceSection parcelId={p.id} />

        <ActionsSection
          actions={detail.actions}
          loading={detail.loading}
        />

        {/* Layer 3 — on-demand nearby parcels (only fetches when user clicks) */}
        <NearbySection
          parcelId={p.parcel_id}
          onSelect={onSelect ?? (() => undefined)}
        />

        <div className="flex items-center gap-1 text-[10px] text-slate-400">
          <MapPin className="h-3 w-3" />
          Parcel internal id: {p.id}
        </div>
      </div>
    </div>
  );
}
