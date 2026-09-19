/**
 * Privacy guard for evidence rendering.
 *
 * Even though the backend extractor already converts any
 * "Government ID:" pattern to a boolean `government_id_present`
 * field (and never returns raw Aadhaar/PAN), this module adds
 * defense-in-depth rendering protection on the frontend.
 *
 * If a sensitive pattern somehow appears in an extracted_text or
 * field value, the renderer MUST mask it before display.
 *
 * Sensitive patterns covered (synthetic test fixtures):
 *   - Aadhaar-like:  "0000-1111-2222" or "1234-5678-9012"
 *   - PAN-like:       "AAAA0000A"      or "ABCDE1234F"
 *
 * Also covers the generic Aadhaar pattern (4-4-4 digits) and PAN
 * pattern (5 letters + 4 digits + 1 letter) to catch real-world
 * values that might leak through a future extractor change.
 */

// Synthetic patterns used by our own tests + fixtures
const SYNTHETIC_AADHAAR = ["0000-1111-2222", "1234-5678-9012"];
const SYNTHETIC_PAN = ["AAAA0000A", "ABCDE1234F"];

// Generic Aadhaar: 4 digits - 4 digits - 4 digits (NOT matching years
// like 2024-01-15 which are 4-2-2).
const GENERIC_AADHAAR = /\b\d{4}-\d{4}-\d{4}\b/g;

// Generic PAN: 5 uppercase letters + 4 digits + 1 uppercase letter
const GENERIC_PAN = /\b[A-Z]{5}\d{4}[A-Z]\b/g;

const REDACTED = "[REDACTED]";

/**
 * Mask any sensitive government-identifier pattern in a string before
 * rendering. Returns the input string with sensitive patterns replaced
 * by `[REDACTED]`.
 *
 * Call this on:
 *   - `extracted_text` before rendering
 *   - `field_value` (if it's a string) before rendering
 *   - `source_text` before rendering
 *
 * This is a defense-in-depth measure; in normal operation the backend
 * already prevents these patterns from appearing.
 */
export function maskSensitive(input: string | null | undefined): string {
  if (input == null) return "";
  let out = input;
  for (const p of SYNTHETIC_AADHAAR) {
    out = out.split(p).join(REDACTED);
  }
  for (const p of SYNTHETIC_PAN) {
    out = out.split(p).join(REDACTED);
  }
  out = out.replace(GENERIC_AADHAAR, REDACTED);
  out = out.replace(GENERIC_PAN, REDACTED);
  return out;
}

/**
 * Returns true if the input contains any sensitive pattern.
 * Used by tests to verify the guard fires.
 */
export function containsSensitive(input: string | null | undefined): boolean {
  if (input == null) return false;
  for (const p of SYNTHETIC_AADHAAR) {
    if (input.includes(p)) return true;
  }
  for (const p of SYNTHETIC_PAN) {
    if (input.includes(p)) return true;
  }
  if (GENERIC_AADHAAR.test(input)) return true;
  if (GENERIC_PAN.test(input)) return true;
  return false;
}
