"use client";

import * as React from "react";
import { Map as MapIcon, Search } from "lucide-react";
import { useUI } from "@/components/store/UIContext";
import type { Parcel } from "@/types/api";
import { RiskBadge } from "@/components/data/RiskBadge";
import { EmptyState } from "@/components/ui/EmptyState";
import { cn } from "@/components/ui/cn";

interface ParcelListPanelProps {
  selectedParcelId: string | null;
  onSelect: (parcelId: string) => void;
}

/**
 * ParcelListPanel — searchable list of parcels currently in the map viewport.
 *
 * Layer 3: the list now reflects the **viewport dataset** rather than
 * fetching all parcels. The data comes from `UIContext.viewportParcels`,
 * which the shell populates via `useParcelsInBbox`.
 *
 * A header chip clearly indicates this is the current map area, not the
 * entire national dataset. If the viewport is empty (no parcels visible),
 * an empty state is shown instead of fake rows.
 */
export function ParcelListPanel({
  selectedParcelId,
  onSelect,
}: ParcelListPanelProps) {
  const ui = useUI();
  const data: Parcel[] | null = ui.viewportParcels;
  const loading = ui.viewportLoading;
  const error = ui.viewportError;
  const [query, setQuery] = React.useState("");

  const filtered = React.useMemo(() => {
    if (!data) return [];
    const q = query.trim().toLowerCase();
    if (!q) return data;
    return data.filter((p) => {
      const fields = [
        p.parcel_id,
        p.owner_name ?? "",
        p.encumbrance ?? "",
        p.litigation ?? "",
      ];
      return fields.some((f) => f.toLowerCase().includes(q));
    });
  }, [data, query]);

  if (loading && !data) {
    return <ParcelListSkeleton />;
  }
  if (error && !data) {
    return (
      <div className="px-3 py-3">
        <EmptyState
          title="Cannot load parcels"
          description={error}
          icon={<MapIcon className="h-5 w-5" />}
        />
      </div>
    );
  }
  if (!data || data.length === 0) {
    return (
      <div className="px-3 py-3">
        <EmptyState
          title="No parcels in current map area"
          description="Pan or zoom the map to a region with parcels. The list shows only what's visible in the viewport."
          icon={<MapIcon className="h-5 w-5" />}
        />
      </div>
    );
  }

  return (
    <div className="flex h-full flex-col">
      {/* Header — indicates viewport scope */}
      <div className="border-b border-slate-200 bg-slate-50 px-3 py-1.5">
        <div className="text-[10px] font-semibold uppercase tracking-wide text-slate-500">
          Current map area
        </div>
        <div className="text-[11px] text-slate-400">
          {data.length} parcels in viewport
        </div>
      </div>

      {/* Search */}
      <div className="border-b border-slate-200 p-3">
        <div className="relative">
          <Search className="absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-400" />
          <input
            type="search"
            placeholder="Search by ID, owner, status…"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            className="w-full rounded-md border border-slate-200 bg-white py-1.5 pl-8 pr-3 text-xs text-slate-900 placeholder:text-slate-400 focus:border-slate-400 focus:outline-none"
          />
        </div>
        <div className="mt-1.5 text-[11px] text-slate-500">
          {filtered.length} of {data.length} parcels
        </div>
      </div>

      {/* List */}
      <div className="min-h-0 flex-1 overflow-y-auto">
        {filtered.length === 0 ? (
          <div className="px-3 py-3">
            <EmptyState
              title="No matches"
              description={`No parcels in viewport match "${query}".`}
            />
          </div>
        ) : (
          <ul className="divide-y divide-slate-100">
            {filtered.map((p) => {
              const isSelected = p.parcel_id === selectedParcelId;
              return (
                <li key={p.id}>
                  <button
                    type="button"
                    onClick={() => onSelect(p.parcel_id)}
                    className={cn(
                      "w-full px-3 py-2 text-left transition-colors hover:bg-slate-50",
                      isSelected && "bg-sky-50 hover:bg-sky-50",
                    )}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0">
                        <div className="truncate text-xs font-semibold text-slate-900">
                          {p.parcel_id}
                        </div>
                        <div className="truncate text-[11px] text-slate-500">
                          {p.owner_name ?? "Owner unknown"}
                        </div>
                        <div className="mt-0.5 text-[10px] text-slate-400">
                          {p.area_ha != null
                            ? `${p.area_ha.toFixed(2)} ha`
                            : "Area N/A"}
                        </div>
                      </div>
                      <RiskBadge score={p.risk_score} />
                    </div>
                  </button>
                </li>
              );
            })}
          </ul>
        )}
      </div>
    </div>
  );
}

function ParcelListSkeleton() {
  return (
    <div className="space-y-2 p-3">
      <div className="h-6 w-full animate-pulse rounded-md bg-slate-200/80" />
      <div className="h-8 w-full animate-pulse rounded-md bg-slate-200/80" />
      <div className="h-8 w-full animate-pulse rounded-md bg-slate-200/80" />
      <div className="h-8 w-full animate-pulse rounded-md bg-slate-200/80" />
    </div>
  );
}
