"use client";

import * as React from "react";
import mapboxgl from "mapbox-gl";
import type * as GeoJSON from "geojson";
import { useMapContext } from "@/components/map/MapProvider";
import type { Parcel } from "@/types/api";

interface ParcelLayerProps {
  parcels: Parcel[] | null;
  selectedParcelId: string | null;
  onSelectParcel: (parcelId: string) => void;
  onHoverParcel?: (parcelId: string | null) => void;
}

const SOURCE_ID = "parcels-source";
const FILL_LAYER_ID = "parcels-fill";
const LINE_LAYER_ID = "parcels-line";
const HIGHLIGHT_LAYER_ID = "parcels-highlight";

/** Build a GeoJSON FeatureCollection from the API's parcel list. */
function parcelsToFeatureCollection(
  parcels: Parcel[],
): GeoJSON.FeatureCollection {
  return {
    type: "FeatureCollection",
    features: parcels
      .filter((p) => p.geometry)
      .map((p) => ({
        type: "Feature" as const,
        geometry: p.geometry as GeoJSON.Geometry,
        properties: {
          parcel_id: p.parcel_id,
          id: p.id,
          owner_name: p.owner_name ?? "",
          risk_score: p.risk_score ?? 0,
          area_ha: p.area_ha ?? 0,
        },
      })),
  };
}

/**
 * ParcelLayer — manages the GeoJSON source and the fill/line/highlight
 * layers on the Mapbox map. Re-renders whenever the parcels list changes
 * by calling `setData` on the source (does NOT recreate layers).
 *
 * Layer colors (per architecture):
 *   0–29   → low      → emerald #10b981
 *   30–59  → medium   → amber   #f59e0b
 *   60–84  → high     → orange  #f97316
 *   85–100 → critical → red     #ef4444
 *
 * Highlight layer is filtered to the selected parcel_id only.
 */
export function ParcelLayer({
  parcels,
  selectedParcelId,
  onSelectParcel,
  onHoverParcel,
}: ParcelLayerProps) {
  const { map } = useMapContext();
  const popupRef = React.useRef<mapboxgl.Popup | null>(null);

  // --- Add source + layers once the map is ready ---
  React.useEffect(() => {
    if (!map) return;
    if (map.getSource(SOURCE_ID)) return; // already added

    map.addSource(SOURCE_ID, {
      type: "geojson",
      data: { type: "FeatureCollection", features: [] },
    });

    map.addLayer({
      id: FILL_LAYER_ID,
      type: "fill",
      source: SOURCE_ID,
      paint: {
        "fill-color": [
          "case",
          [">=", ["get", "risk_score"], 85], "#ef4444",
          [">=", ["get", "risk_score"], 60], "#f97316",
          [">=", ["get", "risk_score"], 30], "#f59e0b",
          "#10b981",
        ],
        "fill-opacity": 0.35,
      },
    });

    map.addLayer({
      id: LINE_LAYER_ID,
      type: "line",
      source: SOURCE_ID,
      paint: {
        "line-color": "#1e293b",
        "line-width": 0.5,
        "line-opacity": 0.5,
      },
    });

    map.addLayer({
      id: HIGHLIGHT_LAYER_ID,
      type: "fill",
      source: SOURCE_ID,
      filter: ["==", ["get", "parcel_id"], ""], // no selection yet
      paint: {
        "fill-color": "#0ea5e9",
        "fill-opacity": 0.4,
      },
    });
  }, [map]);

  // --- Update source data when parcels change ---
  React.useEffect(() => {
    if (!map) return;
    const source = map.getSource(SOURCE_ID) as
      | mapboxgl.GeoJSONSource
      | undefined;
    if (!source) return;
    if (!parcels || parcels.length === 0) {
      source.setData({ type: "FeatureCollection", features: [] });
      return;
    }
    source.setData(parcelsToFeatureCollection(parcels));
  }, [map, parcels]);

  // --- Update highlight filter when selection changes ---
  React.useEffect(() => {
    if (!map) return;
    if (!map.getLayer(HIGHLIGHT_LAYER_ID)) return;
    map.setFilter(
      HIGHLIGHT_LAYER_ID,
      ["==", ["get", "parcel_id"], selectedParcelId ?? ""],
    );
  }, [map, selectedParcelId]);

  // --- Click + hover interactions ---
  React.useEffect(() => {
    if (!map) return;
    if (!map.getLayer(FILL_LAYER_ID)) return;

    const onClick = (e: mapboxgl.MapMouseEvent & {
      features?: mapboxgl.MapboxGeoJSONFeature[];
    }) => {
      if (!e.features || e.features.length === 0) return;
      const props = (e.features[0].properties ?? {}) as Record<string, unknown>;
      const parcelId = props["parcel_id"];
      if (typeof parcelId === "string") {
        onSelectParcel(parcelId);
      }
    };

    const onMouseEnter = (e: mapboxgl.MapMouseEvent & {
      features?: mapboxgl.MapboxGeoJSONFeature[];
    }) => {
      if (!e.features || e.features.length === 0) return;
      const props = (e.features[0].properties ?? {}) as Record<string, unknown>;
      map.getCanvas().style.cursor = "pointer";
      const pid = props["parcel_id"];
      onHoverParcel?.(typeof pid === "string" ? pid : null);

      const popup = new mapboxgl.Popup({
        closeButton: false,
        closeOnClick: false,
        offset: 8,
      });
      const riskScore = Number(props["risk_score"] ?? 0);
      const riskLabel =
        riskScore >= 85 ? "Critical" :
        riskScore >= 60 ? "High" :
        riskScore >= 30 ? "Medium" :
        "Low";
      const riskColor =
        riskScore >= 85 ? "text-red-700" :
        riskScore >= 60 ? "text-orange-700" :
        riskScore >= 30 ? "text-amber-700" :
        "text-emerald-700";

      const pidStr = typeof props["parcel_id"] === "string" ? props["parcel_id"] : "";
      const ownerStr = typeof props["owner_name"] === "string" ? props["owner_name"] : "";
      const areaNum = Number(props["area_ha"] ?? 0);

      popup.setLngLat(e.lngLat).setHTML(
        `<div style="font-family: Inter, system-ui, sans-serif; font-size: 11px;">
          <div style="font-weight: 600; color: #0f172a;">${pidStr}</div>
          <div style="color: #475569;">Owner: ${ownerStr || "—"}</div>
          <div style="color: #475569;">Area: ${areaNum.toFixed(2)} ha</div>
          <div style="margin-top: 2px;">
            <span style="font-weight: 600;" class="${riskColor}">${riskLabel} (${riskScore})</span>
          </div>
        </div>`,
      );
      popup.addTo(map);
      popupRef.current = popup;
    };

    const onMouseLeave = () => {
      map.getCanvas().style.cursor = "";
      onHoverParcel?.(null);
      popupRef.current?.remove();
      popupRef.current = null;
    };

    map.on("click", FILL_LAYER_ID, onClick);
    map.on("mouseenter", FILL_LAYER_ID, onMouseEnter);
    map.on("mouseleave", FILL_LAYER_ID, onMouseLeave);

    return () => {
      map.off("click", FILL_LAYER_ID, onClick);
      map.off("mouseenter", FILL_LAYER_ID, onMouseEnter);
      map.off("mouseleave", FILL_LAYER_ID, onMouseLeave);
      popupRef.current?.remove();
    };
  }, [map, onSelectParcel, onHoverParcel]);

  return null;
}
