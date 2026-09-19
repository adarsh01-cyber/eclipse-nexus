"use client";

import * as React from "react";
import { Map as MapIcon } from "lucide-react";
import { useNearbyParcels } from "@/hooks/useNearbyParcels";
import { useUI } from "@/components/store/UIContext";
import type { Parcel } from "@/types/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Card";
import { RiskBadge } from "@/components/data/RiskBadge";
import { Button } from "@/components/ui/Button";
import { EmptyState } from "@/components/ui/EmptyState";
import { SkeletonLines } from "@/components/ui/Skeleton";

interface NearbySectionProps {
  parcelId: string;
  onSelect: (parcelId: string) => void;
}

/**
 * NearbySection — on-demand nearby-parcel display.
 *
 * Layer 3: integrates `GET /api/v1/parcels/{id}/nearby?radius_meters=500&limit=20`.
 *
 * The nearby request is **only fired when the user clicks "Show nearby"**.
 * It is NOT automatically requested on every map move or every parcel
 * selection. This honours the architecture's "do not continuously poll
 * nearby parcels" rule.
 *
 * Results are listed with their risk badge; clicking a row selects that
 * parcel (which triggers the server-side centroid flyTo via `ParcelFlyTo`).
 */
export function NearbySection({ parcelId, onSelect }: NearbySectionProps) {
  const ui = useUI();
  const show = ui.showNearby;
  const { nearby, loading, error } = useNearbyParcels(
    parcelId,
    500,
    20,
    show,
  );

  return (
    <Card>
      <CardHeader>
        <CardTitle>Nearby parcels (500 m)</CardTitle>
      </CardHeader>
      <CardContent>
        {!show ? (
          <div className="space-y-2">
            <p className="text-[11px] text-slate-500">
              Find parcels within 500 metres of this one. The request is
              only sent when you click the button below.
            </p>
            <Button
              size="sm"
              variant="outline"
              onClick={() => ui.setShowNearby(true)}
            >
              <MapIcon className="h-3 w-3" /> Show nearby
            </Button>
          </div>
        ) : loading ? (
          <SkeletonLines count={3} />
        ) : error ? (
          <EmptyState
            title="Cannot load nearby parcels"
            description={error.message}
          />
        ) : !nearby || nearby.length === 0 ? (
          <EmptyState
            title="No nearby parcels"
            description="No other parcels are within 500 metres of this one."
          />
        ) : (
          <ul className="divide-y divide-slate-100">
            {nearby.map((p: Parcel) => (
              <li key={p.id}>
                <button
                  type="button"
                  onClick={() => onSelect(p.parcel_id)}
                  className="flex w-full items-center justify-between gap-2 px-1 py-1.5 text-left hover:bg-slate-50"
                >
                  <div className="min-w-0">
                    <div className="truncate text-xs font-medium text-slate-900">
                      {p.parcel_id}
                    </div>
                    <div className="truncate text-[11px] text-slate-500">
                      {p.owner_name ?? "Owner unknown"}
                    </div>
                  </div>
                  <RiskBadge score={p.risk_score} />
                </button>
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}
