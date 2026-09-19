"use client";

import * as React from "react";
import { useMapContext } from "@/components/map/MapProvider";
import type { Bbox } from "@/types/api";

interface MapViewportProps {
  /** Called with the new viewport bbox whenever the map stops moving. */
  onBboxChange: (bbox: Bbox | null) => void;
  /** Debounce window in ms. Default 300ms. */
  debounceMs?: number;
}

/**
 * MapViewport — headless component that listens for Mapbox `moveend`
 * events and reports the current viewport bounding box to the parent.
 *
 * Responsibilities:
 *   - Read current Mapbox bounds via `map.getBounds()`
 *   - Convert bounds to `{west, south, east, north}`
 *   - Debounce repeated moveend events (default 300ms)
 *   - Fire an initial bbox report when the map first becomes ready
 *
 * The map instance is NOT recreated — this component only attaches
 * event listeners to the existing singleton in `MapContext`.
 *
 * Renders nothing.
 */
export function MapViewport({ onBboxChange, debounceMs = 300 }: MapViewportProps) {
  const { map } = useMapContext();
  const debounceRef = React.useRef<ReturnType<typeof setTimeout> | null>(null);
  const onBboxChangeRef = React.useRef(onBboxChange);
  onBboxChangeRef.current = onBboxChange;

  const readBbox = React.useCallback((): Bbox | null => {
    if (!map) return null;
    try {
      const b = map.getBounds();
      if (!b) return null;
      const west = b.getWest();
      const south = b.getSouth();
      const east = b.getEast();
      const north = b.getNorth();
      // Reject NaN values (map not fully initialised yet).
      if (
        Number.isNaN(west) ||
        Number.isNaN(south) ||
        Number.isNaN(east) ||
        Number.isNaN(north)
      ) {
        return null;
      }
      return { west, south, east, north };
    } catch {
      return null;
    }
  }, [map]);

  React.useEffect(() => {
    if (!map) return;

    // Initial report — fire immediately when the map becomes ready.
    const initial = readBbox();
    if (initial) {
      onBboxChangeRef.current(initial);
    }

    const handleMoveEnd = () => {
      if (debounceRef.current) clearTimeout(debounceRef.current);
      debounceRef.current = setTimeout(() => {
        const bbox = readBbox();
        if (bbox) onBboxChangeRef.current(bbox);
      }, debounceMs);
    };

    map.on("moveend", handleMoveEnd);

    return () => {
      map.off("moveend", handleMoveEnd);
      if (debounceRef.current) clearTimeout(debounceRef.current);
    };
  }, [map, readBbox, debounceMs]);

  return null;
}
