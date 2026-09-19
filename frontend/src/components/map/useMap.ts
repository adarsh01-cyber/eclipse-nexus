"use client";

import * as React from "react";
import type mapboxgl from "mapbox-gl";
import { useMapContext } from "@/components/map/MapProvider";

/**
 * useMap — returns the singleton Mapbox instance from context.
 * Returns null until the MapCanvas has fired `onReady`.
 *
 * Convenience wrapper around useMapContext for callers that just need
 * the instance and not the setter.
 */
export function useMap(): mapboxgl.Map | null {
  const { map } = useMapContext();
  return map;
}
