"use client";

import * as React from "react";
import { useRouter } from "next/navigation";
import { MapProvider } from "@/components/map/MapProvider";
import { UIProvider, useUI } from "@/components/store/UIContext";
import { CommandCenterShell } from "@/components/shell/CommandCenterShell";
import { TopBar } from "@/components/shell/TopBar";
import { LeftNav } from "@/components/shell/LeftNav";
import { StatusBar, StatusItem } from "@/components/shell/StatusBar";
import { MapCanvas } from "@/components/shell/MapCanvas";
import { ParcelLayer } from "@/components/map/ParcelLayer";
import { ParcelFlyTo } from "@/components/map/ParcelPopup";
import { MapViewport } from "@/components/map/MapViewport";
import { MapLegend } from "@/components/map/MapLegend";
import { OverviewPanel } from "@/components/panels/OverviewPanel";
import { ParcelListPanel } from "@/components/panels/ParcelListPanel";
import { RiskPanel } from "@/components/panels/RiskPanel";
import { AlertPanel } from "@/components/panels/AlertPanel";
import { ParcelDetailPanel } from "@/components/panels/ParcelDetailPanel";
import { ApiStatus } from "@/components/data/ApiStatus";
import { useApi } from "@/hooks/useApi";
import { useParcelsInBbox } from "@/hooks/useParcelsInBbox";
import { useParcelStats } from "@/hooks/useParcelStats";
import type { Alert, Project } from "@/types/api";

/**
 * CommandCenterPage — wires the shell, map, panels, and state together.
 *
 * Layer 3: viewport-aware parcel loading. The shell no longer fetches
 * all 1000 parcels at startup. Instead:
 *   1. MapViewport reads the map's bounds on `moveend` (debounced 300ms).
 *   2. useParcelsInBbox fetches only parcels intersecting the viewport.
 *   3. useParcelStats fetches server-aggregated statistics for the viewport.
 *   4. The map's GeoJSON source is updated via `source.setData()` — the
 *      map instance is NOT recreated.
 *
 * Previous data is preserved during refetch so the map never blanks out.
 */
export default function CommandCenterPage() {
  return (
    <UIProvider>
      <MapProvider>
        <CommandCenterShellInner />
      </MapProvider>
    </UIProvider>
  );
}

function CommandCenterShellInner() {
  const router = useRouter();
  const ui = useUI();

  // Top-level fetch for projects + unack alerts (still global, not viewport-scoped).
  const projectsApi = useApi<Project[]>("/projects/", { limit: 1000 });
  const unackAlertsApi = useApi<Alert[]>("/alerts/", {
    acknowledged: false,
    limit: 1000,
  });

  // Viewport-aware parcel + stats fetchers.
  const parcelsInBbox = useParcelsInBbox(ui.mapBbox, ui.selectedProjectId);
  const parcelStats = useParcelStats(ui.mapBbox, ui.selectedProjectId);

  // Push viewport results into the UI store so descendants (OverviewPanel,
  // ParcelListPanel, RiskPanel, StatusBar) can consume them without
  // re-fetching.
  React.useEffect(() => {
    ui.setViewportParcels(parcelsInBbox.data);
  }, [parcelsInBbox.data, ui]);
  React.useEffect(() => {
    ui.setViewportLoading(parcelsInBbox.loading);
  }, [parcelsInBbox.loading, ui]);
  React.useEffect(() => {
    ui.setViewportStats(parcelStats.stats);
  }, [parcelStats.stats, ui]);
  React.useEffect(() => {
    ui.setStatsLoading(parcelStats.loading);
  }, [parcelStats.loading, ui]);
  React.useEffect(() => {
    ui.setViewportError(
      parcelsInBbox.error ? parcelsInBbox.error.message : null,
    );
  }, [parcelsInBbox.error, ui]);

  const projectName = React.useMemo(() => {
    if (!projectsApi.data || projectsApi.data.length === 0) return null;
    const selected = ui.selectedProjectId
      ? projectsApi.data.find((p) => p.id === ui.selectedProjectId)
      : null;
    return (selected ?? projectsApi.data[0])?.name ?? null;
  }, [projectsApi.data, ui.selectedProjectId]);

  // Right panel content
  const rightPanel = ui.selectedParcelId ? (
    <ParcelDetailPanel
      parcelId={ui.selectedParcelId}
      onBack={ui.clearParcelSelection}
      onSelect={ui.selectParcel}
    />
  ) : ui.activeView === "overview" ? (
    <OverviewPanel />
  ) : ui.activeView === "parcels" ? (
    <ParcelListPanel
      selectedParcelId={ui.selectedParcelId}
      onSelect={ui.selectParcel}
    />
  ) : ui.activeView === "risk" ? (
    <RiskPanel
      selectedParcelId={ui.selectedParcelId}
      onSelect={ui.selectParcel}
    />
  ) : (
    <AlertPanel />
  );

  // Total parcels in current viewport (for status bar).
  const viewportParcelCount = parcelsInBbox.data?.length ?? null;
  const hasViewportError = parcelsInBbox.error != null;

  return (
    <CommandCenterShell
      topBar={
        <TopBar
          projectName={projectName}
          projects={projectsApi.data}
          selectedProjectId={ui.selectedProjectId}
          onSelectProject={ui.setSelectedProjectId}
          unackAlertCount={unackAlertsApi.data?.length ?? 0}
          onAlertsClick={() => router.push("/command-center/alerts")}
        />
      }
      leftNav={
        <LeftNav
          active={ui.activeView}
          onChange={(v) => {
            if (v === "alerts") {
              router.push("/command-center/alerts");
            } else {
              ui.clearParcelSelection();
              ui.setActiveView(v);
            }
          }}
        />
      }
      map={
        <>
          <MapCanvas />
          {/* Headless: reports map bounds on `moveend` → drives bbox fetches */}
          <MapViewport onBboxChange={ui.setMapBbox} />
          <ParcelLayer
            parcels={parcelsInBbox.data}
            selectedParcelId={ui.selectedParcelId}
            onSelectParcel={ui.selectParcel}
          />
          {/* Server-side centroid — replaces the old client-side averaging */}
          <ParcelFlyTo parcelId={ui.selectedParcelId} />
          <MapLegend />
        </>
      }
      rightPanel={rightPanel}
      statusBar={
        <>
          <div className="flex items-center gap-4">
            <StatusItem
              label="Parcels in view"
              value={
                viewportParcelCount == null
                  ? "—"
                  : viewportParcelCount.toString()
              }
            />
            {ui.viewportLoading ? (
              <StatusItem
                label="Loading"
                value="…"
                tone="warn"
              />
            ) : null}
            {hasViewportError ? (
              <StatusItem
                label="Map fetch"
                value="error"
                tone="danger"
              />
            ) : null}
            <StatusItem
              label="Unack alerts"
              value={unackAlertsApi.data?.length ?? "—"}
              tone={
                (unackAlertsApi.data?.length ?? 0) > 0 ? "warn" : "neutral"
              }
            />
            <StatusItem
              label="Projects"
              value={projectsApi.data?.length ?? "—"}
            />
          </div>
          <div className="flex items-center gap-4">
            <ApiStatus />
          </div>
        </>
      }
      drawer={rightPanel}
      drawerOpen={ui.drawerOpen}
      onDrawerClose={() => ui.setDrawerOpen(false)}
    />
  );
}
