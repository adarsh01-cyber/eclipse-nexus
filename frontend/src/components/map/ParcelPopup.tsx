"use client";

/**
 * ParcelPopup — re-exports `ParcelFlyTo` from its new home in
 * `ParcelFlyTo.tsx`.
 *
 * This file exists for backward compatibility with Layer 2 imports.
 * New code should import from `@/components/map/ParcelFlyTo` directly.
 *
 * Layer 3 replaced the client-side polygon-averaging centroid with a
 * server-computed `ST_PointOnSurface` centroid. See ParcelFlyTo.tsx
 * for the implementation.
 */

export { ParcelFlyTo } from "@/components/map/ParcelFlyTo";
