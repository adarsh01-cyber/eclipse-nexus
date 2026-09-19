"use client";

import * as React from "react";
import mapboxgl from "mapbox-gl";
import "mapbox-gl/dist/mapbox-gl.css";
import { useMapContext } from "@/components/map/MapProvider";
import { cn } from "@/components/ui/cn";

interface MapCanvasProps {
  /** Optional className to position the map div. */
  className?: string;
}

/**
 * MapCanvas — owns the Mapbox instance lifecycle.
 *
 * - Creates the map exactly once.
 * - Registers the instance in MapContext so descendants (ParcelLayer,
 *   ParcelFlyTo, etc.) can use it.
 * - Cleans up on unmount.
 *
 * If NEXT_PUBLIC_MAPBOX_TOKEN is missing, renders a functional placeholder
 * so the rest of the shell (panels, statusbar) keeps working.
 *
 * MUST be rendered inside <MapProvider>.
 */
export function MapCanvas({ className }: MapCanvasProps) {
  const { setMap } = useMapContext();
  const containerRef = React.useRef<HTMLDivElement | null>(null);
  const mapRef = React.useRef<mapboxgl.Map | null>(null);

  React.useEffect(() => {
    const token = process.env.NEXT_PUBLIC_MAPBOX_TOKEN;
    if (!token) return; // placeholder will render
    if (!containerRef.current) return;
    if (mapRef.current) return; // already initialised

    mapboxgl.accessToken = token;
    const map = new mapboxgl.Map({
      container: containerRef.current,
      style: "mapbox://styles/mapbox/light-v11",
      center: [78.9629, 20.5937],
      zoom: 4.5,
      attributionControl: true,
    });

    mapRef.current = map;

   map.on("load", () => {
  console.log("[ECLIPSE] Mapbox loaded — registering map");
  setMap(map);
   });

    return () => {
      setMap(null);
      map.remove();
      mapRef.current = null;
    };
  }, [setMap]);

  const token = process.env.NEXT_PUBLIC_MAPBOX_TOKEN;

  if (!token) {
    return (
      <div
        className={cn(
          "flex h-full w-full items-center justify-center bg-slate-100 p-6 text-center",
          className,
        )}
      >
        <div className="max-w-sm">
          <div className="text-sm font-semibold text-slate-700">
            Map unavailable
          </div>
          <p className="mt-1 text-xs text-slate-500">
            Set{" "}
            <code className="rounded bg-slate-200 px-1 py-0.5">
              NEXT_PUBLIC_MAPBOX_TOKEN
            </code>{" "}
            in the environment to enable the map. Other panels continue to work.
          </p>
        </div>
      </div>
    );
  }

  return (
    <div
      ref={containerRef}
      className={cn("h-full w-full", className)}
      role="application"
      aria-label="Parcel map"
    />
  );
}
