"use client";

import * as React from "react";
import { useParams, useRouter } from "next/navigation";
import { ArrowLeft } from "lucide-react";
import { MapProvider } from "@/components/map/MapProvider";
import { UIProvider, useUI } from "@/components/store/UIContext";
import { Button } from "@/components/ui/Button";
import { ParcelDetailPanel } from "@/components/panels/ParcelDetailPanel";
import { ApiStatus } from "@/components/data/ApiStatus";
import { ErrorState } from "@/components/ui/ErrorState";

/**
 * /command-center/parcel/[parcelId] — deep-link to a selected parcel.
 *
 * On mount, sets selectedParcelId in the UI store and shows the
 * ParcelDetailPanel. The map (if mounted on a parent layout) would
 * highlight + fly to the parcel via the ParcelLayer / ParcelFlyTo
 * components — but this standalone page doesn't render the map, it
 * only shows the detail panel.
 */
export default function ParcelDetailPage() {
  const params = useParams<{ parcelId: string }>();
  const router = useRouter();
  const parcelId = params?.parcelId ?? null;

  return (
    <UIProvider>
      <MapProvider>
        <ParcelDetailStandalone
          parcelId={parcelId}
          onBack={() => router.push("/command-center")}
        />
      </MapProvider>
    </UIProvider>
  );
}

function ParcelDetailStandalone({
  parcelId,
  onBack,
}: {
  parcelId: string | null;
  onBack: () => void;
}) {
  const ui = useUI();

  // Sync the URL param into UI state so any descendant components that
  // read selectedParcelId (e.g. for highlight) work consistently.
  React.useEffect(() => {
    if (parcelId) ui.setSelectedParcelId(parcelId);
  }, [parcelId, ui]);

  return (
    <div className="flex h-screen w-screen flex-col overflow-hidden bg-slate-50 text-slate-900">
      <header className="flex h-14 shrink-0 items-center justify-between border-b border-slate-200 bg-white px-3">
        <div className="flex items-center gap-2">
          <Button variant="ghost" size="sm" onClick={onBack}>
            <ArrowLeft className="h-3.5 w-3.5" /> Command Center
          </Button>
          <div className="mx-2 h-6 w-px bg-slate-200" />
          <span className="text-xs font-semibold uppercase tracking-wide text-slate-900">
            Parcel
          </span>
          {parcelId ? (
            <span className="text-xs text-slate-500">{parcelId}</span>
          ) : null}
        </div>
      </header>

      <main className="min-h-0 flex-1 overflow-y-auto bg-slate-50">
        <div className="mx-auto w-full max-w-2xl px-3 py-3">
          {!parcelId ? (
            <ErrorState
              title="No parcel id"
              error="The URL does not include a parcel id."
            />
          ) : (
            <ParcelDetailPanel parcelId={parcelId} onBack={onBack} />
          )}
        </div>
      </main>

      <footer className="flex h-8 shrink-0 items-center justify-end border-t border-slate-200 bg-white px-3">
        <ApiStatus />
      </footer>
    </div>
  );
}
