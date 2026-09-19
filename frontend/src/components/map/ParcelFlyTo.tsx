"use client";

import * as React from "react";
import { useMapContext } from "@/components/map/MapProvider";
import { apiGet } from "@/lib/api";

interface ParcelFlyToProps {
  /** The selected parcel; we fetch its centroid from the server. */
  parcelId: string | null;
}

// Module-level cache so we don't refetch the centroid every time the
// user selects the same parcel. Keyed by parcel_id.
const centroidCache = new Map<string, [number, number]>();

/**
 * ParcelFlyTo — headless component that flies the map to the selected
 * parcel whenever `parcelId` changes.
 *
 * The centroid is **server-computed** via `GET /api/v1/parcels/{id}/centroid`
 * (which uses PostGIS `ST_PointOnSurface`). The previous client-side
 * polygon-averaging code has been removed — no JS centroid calculation.
 *
 * Results are cached per parcel_id in a module-level `Map` so that
 * re-selecting the same parcel doesn't trigger a network round-trip.
 *
 * If the centroid request fails (network error, 404, null centroid),
 * the flyTo is skipped gracefully — the Command Center does not crash.
 *
 * Renders nothing.
 */
export function ParcelFlyTo({ parcelId }: ParcelFlyToProps) {
  const { map } = useMapContext();
  const [fetching, setFetching] = React.useState<string | null>(null);

  React.useEffect(() => {
    if (!map || !parcelId) return;

    // If we already have the centroid cached, fly immediately.
    const cached = centroidCache.get(parcelId);
    if (cached) {
      const [lng, lat] = cached;
      map.flyTo({
        center: [lng, lat],
        zoom: 14,
        duration: 800,
        essential: true,
      });
      return;
    }

    // Fetch the server-computed centroid.
    let cancelled = false;
    setFetching(parcelId);

    apiGet<{ parcel_id: string; centroid: { type: string; coordinates: [number, number] } | null }>(
      `/parcels/${encodeURIComponent(parcelId)}/centroid`,
      undefined,
      { nullSafe404: true },
    )
      .then((result) => {
        if (cancelled || !result) return;
        const centroid = result.centroid;
        if (!centroid || !Array.isArray(centroid.coordinates) || centroid.coordinates.length < 2) {
          // No geometry — skip flyTo gracefully.
          return;
        }
        const [lng, lat] = centroid.coordinates;
        centroidCache.set(parcelId, [lng, lat]);
        map.flyTo({
          center: [lng, lat],
          zoom: 14,
          duration: 800,
          essential: true,
        });
      })
      .catch(() => {
        // Network or server error — skip flyTo gracefully.
        // The Command Center continues to work; the user just doesn't
        // get the auto-zoom. No console.error to keep noise down in
        // production (the API status pill already reports backend state).
      })
      .finally(() => {
        if (!cancelled) setFetching(null);
      });

    return () => {
      cancelled = true;
    };
  }, [map, parcelId]);

  // `fetching` is currently unused for rendering, but kept for future
  // status-bar integration. Suppress the unused-var lint.
  void fetching;

  return null;
}
