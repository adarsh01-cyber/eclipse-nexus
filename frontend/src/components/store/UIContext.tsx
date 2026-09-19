"use client";

import * as React from "react";
import type { Bbox, Parcel, ParcelStats } from "@/types/api";

export type ActiveView = "overview" | "parcels" | "risk" | "alerts";

export interface AlertFilters {
  severity?: "low" | "medium" | "high" | "critical" | undefined;
  acknowledged?: boolean | undefined;
}

interface UIState {
  selectedProjectId: number | null;
  selectedParcelId: string | null;
  activeView: ActiveView;
  alertFilters: AlertFilters;
  drawerOpen: boolean;
  /** Current map viewport bbox — set by MapViewport on `moveend`. */
  mapBbox: Bbox | null;
  /** Viewport-filtered parcels (driven by useParcelsInBbox at the shell). */
  viewportParcels: Parcel[] | null;
  /** Viewport loading flag (for status-bar indicator). */
  viewportLoading: boolean;
  /** Server-side viewport stats (driven by useParcelStats at the shell). */
  viewportStats: ParcelStats | null;
  /** Viewport stats loading flag. */
  statsLoading: boolean;
  /** Viewport fetch error (preserves previous data; surfaced in status bar). */
  viewportError: string | null;
  /** Whether the user has requested nearby parcels for the selection. */
  showNearby: boolean;
}

interface UIActions {
  setSelectedProjectId: (id: number | null) => void;
  setSelectedParcelId: (id: string | null) => void;
  setActiveView: (view: ActiveView) => void;
  setAlertFilters: (f: AlertFilters) => void;
  setDrawerOpen: (open: boolean) => void;
  /** Convenience: select parcel AND switch to parcel-detail view. */
  selectParcel: (id: string) => void;
  /** Convenience: clear selection (back to overview). */
  clearParcelSelection: () => void;
  /** Set by MapViewport on `moveend`. */
  setMapBbox: (bbox: Bbox | null) => void;
  /** Set by the shell's useParcelsInBbox hook. */
  setViewportParcels: (parcels: Parcel[] | null) => void;
  setViewportLoading: (loading: boolean) => void;
  setViewportStats: (stats: ParcelStats | null) => void;
  setStatsLoading: (loading: boolean) => void;
  setViewportError: (msg: string | null) => void;
  setShowNearby: (v: boolean) => void;
}

type UIContextValue = UIState & UIActions;

const UIContext = React.createContext<UIContextValue | null>(null);

const DEFAULT_STATE: UIState = {
  selectedProjectId: null,
  selectedParcelId: null,
  activeView: "overview",
  alertFilters: { acknowledged: false },
  drawerOpen: false,
  mapBbox: null,
  viewportParcels: null,
  viewportLoading: false,
  viewportStats: null,
  statsLoading: false,
  viewportError: null,
  showNearby: false,
};

export function UIProvider({ children }: { children: React.ReactNode }) {
  const [state, setState] = React.useState<UIState>(DEFAULT_STATE);

  const actions = React.useMemo<UIActions>(
    () => ({
      setSelectedProjectId: (id) =>
        setState((s) => ({ ...s, selectedProjectId: id })),
      setSelectedParcelId: (id) =>
        setState((s) => ({ ...s, selectedParcelId: id })),
      setActiveView: (view) => setState((s) => ({ ...s, activeView: view })),
      setAlertFilters: (f) => setState((s) => ({ ...s, alertFilters: f })),
      setDrawerOpen: (open) => setState((s) => ({ ...s, drawerOpen: open })),
      selectParcel: (id) =>
        setState((s) => ({
          ...s,
          selectedParcelId: id,
          activeView: "parcels",
          drawerOpen: false,
        })),
      clearParcelSelection: () =>
        setState((s) => ({
          ...s,
          selectedParcelId: null,
          activeView: "overview",
          showNearby: false,
        })),
      setMapBbox: (bbox) => setState((s) => ({ ...s, mapBbox: bbox })),
      setViewportParcels: (parcels) =>
        setState((s) => ({ ...s, viewportParcels: parcels })),
      setViewportLoading: (loading) =>
        setState((s) => ({ ...s, viewportLoading: loading })),
      setViewportStats: (stats) =>
        setState((s) => ({ ...s, viewportStats: stats })),
      setStatsLoading: (loading) =>
        setState((s) => ({ ...s, statsLoading: loading })),
      setViewportError: (msg) => setState((s) => ({ ...s, viewportError: msg })),
      setShowNearby: (v) => setState((s) => ({ ...s, showNearby: v })),
    }),
    [],
  );

  const value = React.useMemo<UIContextValue>(
    () => ({ ...state, ...actions }),
    [state, actions],
  );

  return <UIContext.Provider value={value}>{children}</UIContext.Provider>;
}

export function useUI(): UIContextValue {
  const ctx = React.useContext(UIContext);
  if (!ctx) {
    throw new Error("useUI must be used inside <UIProvider>");
  }
  return ctx;
}
