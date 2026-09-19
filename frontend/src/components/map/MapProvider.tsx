"use client";

import * as React from "react";
import type mapboxgl from "mapbox-gl";

/**
 * MapContext — exposes the singleton Mapbox instance to any descendant.
 *
 * The instance is registered by MapProvider once the underlying MapCanvas
 * fires `onReady`. Descendants consume it via the `useMap()` hook.
 */

interface MapContextValue {
  map: mapboxgl.Map | null;
  setMap: (map: mapboxgl.Map | null) => void;
}

const MapContext = React.createContext<MapContextValue | null>(null);

export function MapProvider({ children }: { children: React.ReactNode }) {
  const [map, setMap] = React.useState<mapboxgl.Map | null>(null);
  const value = React.useMemo(() => ({ map, setMap }), [map]);
  return <MapContext.Provider value={value}>{children}</MapContext.Provider>;
}

export function useMapContext(): MapContextValue {
  const ctx = React.useContext(MapContext);
  if (!ctx) {
    throw new Error("useMapContext must be used inside <MapProvider>");
  }
  return ctx;
}
