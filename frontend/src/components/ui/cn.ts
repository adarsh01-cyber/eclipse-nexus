import { type ClassValue, clsx } from "clsx";
import { twMerge } from "tailwind-merge";

/**
 * cn — conditional className helper.
 * Combines clsx (conditional joins) with tailwind-merge (de-dupes
 * conflicting Tailwind classes so later classes win, e.g.
 * cn("px-2", "px-4") → "px-4").
 */
export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}
