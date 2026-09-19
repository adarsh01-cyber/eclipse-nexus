import { redirect } from "next/navigation";

/**
 * Root route — redirect to the Command Center.
 *
 * The original Layer 0 page was a standalone full-screen Mapbox map. The
 * Layer 2 Command Center replaces it as the primary interface; the map
 * now lives inside the shell.
 */
export default function RootPage() {
  redirect("/command-center");
}
