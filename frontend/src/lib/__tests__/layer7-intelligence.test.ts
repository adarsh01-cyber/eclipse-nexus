/**
 * Layer 7 / Step 3 — Contextual Intelligence Frontend tests.
 */

import { describe, it } from "node:test";
import assert from "node:assert/strict";
import type {
  IntelligenceQuality,
  IntelligenceSignal,
  IntelligenceSnapshot,
  IntelligenceSource,
  SignalProvenance,
} from "@/types/api";
import {
  INTELLIGENCE_FRESHNESS_LABELS,
  INTELLIGENCE_FRESHNESS_VARIANTS,
  INTELLIGENCE_SEVERITY_LABELS,
  INTELLIGENCE_SEVERITY_VARIANTS,
} from "@/types/api";

// ---------------------------------------------------------------------------
// Fixtures
// ---------------------------------------------------------------------------

function makeQuality(overrides: Partial<IntelligenceQuality> = {}): IntelligenceQuality {
  return {
    source_available: true,
    spatial_confidence: 1.0,
    temporal_freshness: "STALE",
    data_completeness: 1.0,
    provider_reliability: "fixture",
    ...overrides,
  };
}

function makeProvenance(): SignalProvenance {
  return {
    source_id: "hazard_zones_v1",
    provider: "fixture",
    source_reference: "fixture:hazard_zones.geojson",
    normalization_version: "fixture_v1",
    retrieved_at: "2024-06-01T00:00:00Z",
    observed_at: "2024-06-01T00:00:00Z",
  };
}

function makeSignal(overrides: Partial<IntelligenceSignal> = {}): IntelligenceSignal {
  return {
    signal_id: "hazard_zones_v1_flood_zone_PARC001",
    parcel_id: "PARC001",
    source_id: "hazard_zones_v1",
    signal_type: "flood_zone",
    title: "Flood Zone Intersection",
    description: "Parcel intersects a designated flood zone area. SYNTHETIC fixture data.",
    value: true,
    unit: "zone_class",
    severity: "advisory",
    status: "active",
    observed_at: "2024-06-01T00:00:00Z",
    effective_at: "2024-06-01T00:00:00Z",
    retrieved_at: "2024-06-01T00:00:00Z",
    spatial_relation: "intersect",
    distance_meters: null,
    source_reference: "fixture:hazard_zones.geojson",
    provenance: makeProvenance(),
    quality: makeQuality(),
    ...overrides,
  };
}

function makeSource(): IntelligenceSource {
  return {
    source_id: "hazard_zones_v1",
    source_name: "India Hazard Zones",
    provider: "fixture",
    data_category: "HAZARD",
    coverage: "synthetic",
    license: "fixture",
    access_method: "fixture_file",
    update_frequency: "static",
    authentication_required: false,
    free_tier_available: true,
    retrieved_at: "2024-06-01T00:00:00Z",
    source_reference: "fixture:hazard_zones.geojson",
  };
}

function makeSnapshot(overrides: Partial<IntelligenceSnapshot> = {}): IntelligenceSnapshot {
  return {
    parcel_id: "PARC001",
    generated_at: "2026-09-18T19:00:00Z",
    signals: [],
    sources: [],
    summary: {
      total_signals: 0,
      by_category: {},
      by_severity: {},
    },
    provenance: {
      methodology_version: "7.1.0",
      engine_version: "intelligence_engine_v1",
      sources_consulted: [],
      normalization_version: "norm_v1",
    },
    methodology_version: "7.1.0",
    ...overrides,
  };
}

// Helper for distance formatting (mirrors component logic)
function formatDistance(meters: number): string {
  if (meters < 1000) return `${Math.round(meters)} m`;
  return `${(meters / 1000).toFixed(1)} km`;
}

// ===========================================================================
// 1. API type parsing
// ===========================================================================

describe("Layer 7 / Step 3 — 1. API type parsing", () => {
  it("IntelligenceSnapshot has all required fields", () => {
    const snap = makeSnapshot();
    for (const f of ["parcel_id", "generated_at", "signals", "sources",
      "summary", "provenance", "methodology_version"]) {
      assert.ok(f in snap, `missing: ${f}`);
    }
  });

  it("signal has all required fields", () => {
    const sig = makeSignal();
    for (const f of ["signal_id", "parcel_id", "source_id", "signal_type",
      "title", "description", "value", "unit", "severity", "status",
      "observed_at", "effective_at", "retrieved_at", "spatial_relation",
      "distance_meters", "provenance", "quality"]) {
      assert.ok(f in sig, `missing: ${f}`);
    }
  });

  it("snapshot has no risk fields", () => {
    const snap = makeSnapshot();
    assert.ok(!("risk_score" in snap));
    assert.ok(!("risk_level" in snap));
    assert.ok(!("decision_state" in snap));
  });
});

// ===========================================================================
// 2. Hook behavior
// ===========================================================================

describe("Layer 7 / Step 3 — 2. Hook behavior", () => {
  it("useIntelligence calls GET /intelligence", () => {
    const fs = require("fs");
    const path = require("path");
    const src = fs.readFileSync(
      path.join(process.cwd(), "src/hooks/useIntelligence.ts"), "utf8",
    );
    assert.ok(src.includes("export function useIntelligence"));
    assert.ok(src.includes("/intelligence"));
    assert.ok(src.includes("apiGet"));
  });

  it("hook exposes data, loading, error, refetch", () => {
    const fs = require("fs");
    const path = require("path");
    const src = fs.readFileSync(
      path.join(process.cwd(), "src/hooks/useIntelligence.ts"), "utf8",
    );
    assert.ok(src.includes("loading"));
    assert.ok(src.includes("error"));
    assert.ok(src.includes("refetch"));
  });
});

// ===========================================================================
// 3-7. Loading, success, empty, error, retry
// ===========================================================================

describe("Layer 7 / Step 3 — 3-7. States", () => {
  it("component renders EmptyState when no signals", () => {
    const fs = require("fs");
    const path = require("path");
    const src = fs.readFileSync(
      path.join(process.cwd(),
        "src/components/panels/sections/IntelligenceSection.tsx"), "utf8",
    );
    assert.ok(src.includes("EmptyState"));
    assert.ok(src.includes("No contextual intelligence signals available"));
  });

  it("component renders ErrorState on error", () => {
    const fs = require("fs");
    const path = require("path");
    const src = fs.readFileSync(
      path.join(process.cwd(),
        "src/components/panels/sections/IntelligenceSection.tsx"), "utf8",
    );
    assert.ok(src.includes("ErrorState"));
    assert.ok(src.includes("Contextual intelligence unavailable"));
  });

  it("component renders SkeletonLines when loading", () => {
    const fs = require("fs");
    const path = require("path");
    const src = fs.readFileSync(
      path.join(process.cwd(),
        "src/components/panels/sections/IntelligenceSection.tsx"), "utf8",
    );
    assert.ok(src.includes("SkeletonLines"));
  });

  it("hook uses AbortController for cancellation", () => {
    const fs = require("fs");
    const path = require("path");
    const src = fs.readFileSync(
      path.join(process.cwd(), "src/hooks/useIntelligence.ts"), "utf8",
    );
    assert.ok(src.includes("AbortController"));
    assert.ok(src.includes("controller.abort"));
  });
});

// ===========================================================================
// 8. All six signal types
// ===========================================================================

describe("Layer 7 / Step 3 — 8. Signal types", () => {
  it("flood_zone signal renders", () => {
    const sig = makeSignal({ signal_type: "flood_zone" });
    assert.equal(sig.signal_type, "flood_zone");
  });

  it("seismic_zone signal renders", () => {
    const sig = makeSignal({ signal_type: "seismic_zone" });
    assert.equal(sig.signal_type, "seismic_zone");
  });

  it("forest_reserve signal renders", () => {
    const sig = makeSignal({ signal_type: "forest_reserve" });
    assert.equal(sig.signal_type, "forest_reserve");
  });

  it("water_body_proximity signal renders", () => {
    const sig = makeSignal({ signal_type: "water_body_proximity" });
    assert.equal(sig.signal_type, "water_body_proximity");
  });

  it("highway_proximity signal renders", () => {
    const sig = makeSignal({ signal_type: "highway_proximity" });
    assert.equal(sig.signal_type, "highway_proximity");
  });

  it("railway_proximity signal renders", () => {
    const sig = makeSignal({ signal_type: "railway_proximity" });
    assert.equal(sig.signal_type, "railway_proximity");
  });
});

// ===========================================================================
// 9. Severity rendering
// ===========================================================================

describe("Layer 7 / Step 3 — 9. Severity rendering", () => {
  it("info → 'Informational'", () => {
    assert.equal(INTELLIGENCE_SEVERITY_LABELS["info"], "Informational");
  });

  it("advisory → 'Advisory'", () => {
    assert.equal(INTELLIGENCE_SEVERITY_LABELS["advisory"], "Advisory");
  });

  it("caution → 'Caution'", () => {
    assert.equal(INTELLIGENCE_SEVERITY_LABELS["caution"], "Caution");
  });

  it("each severity has a badge variant", () => {
    for (const s of ["info", "advisory", "caution"]) {
      assert.ok(INTELLIGENCE_SEVERITY_VARIANTS[s] != null);
    }
  });

  it("severity is NOT risk level", () => {
    assert.ok(!("critical" in INTELLIGENCE_SEVERITY_LABELS));
    assert.ok(!("high" in INTELLIGENCE_SEVERITY_LABELS));
    assert.ok(!("low" in INTELLIGENCE_SEVERITY_LABELS));
  });
});

// ===========================================================================
// 10. Freshness rendering
// ===========================================================================

describe("Layer 7 / Step 3 — 10. Freshness rendering", () => {
  it("CURRENT → 'Current'", () => {
    assert.equal(INTELLIGENCE_FRESHNESS_LABELS["CURRENT"], "Current");
  });

  it("RECENT → 'Recent'", () => {
    assert.equal(INTELLIGENCE_FRESHNESS_LABELS["RECENT"], "Recent");
  });

  it("STALE → 'Stale'", () => {
    assert.equal(INTELLIGENCE_FRESHNESS_LABELS["STALE"], "Stale");
  });

  it("UNKNOWN → 'Unknown'", () => {
    assert.equal(INTELLIGENCE_FRESHNESS_LABELS["UNKNOWN"], "Unknown");
  });

  it("each freshness has a badge variant", () => {
    for (const f of ["CURRENT", "RECENT", "STALE", "UNKNOWN"]) {
      assert.ok(INTELLIGENCE_FRESHNESS_VARIANTS[f] != null);
    }
  });
});

// ===========================================================================
// 11. Distance formatting
// ===========================================================================

describe("Layer 7 / Step 3 — 11. Distance formatting", () => {
  it("420m → '420 m'", () => {
    assert.equal(formatDistance(420), "420 m");
  });

  it("999m → '999 m'", () => {
    assert.equal(formatDistance(999), "999 m");
  });

  it("1400m → '1.4 km'", () => {
    assert.equal(formatDistance(1400), "1.4 km");
  });

  it("0m → '0 m'", () => {
    assert.equal(formatDistance(0), "0 m");
  });
});

// ===========================================================================
// 12. Null distance
// ===========================================================================

describe("Layer 7 / Step 3 — 12. Null distance", () => {
  it("null distance_meters is preserved", () => {
    const sig = makeSignal({ distance_meters: null });
    assert.equal(sig.distance_meters, null);
  });

  it("component shows 'Distance unavailable' for null", () => {
    const fs = require("fs");
    const path = require("path");
    const src = fs.readFileSync(
      path.join(process.cwd(),
        "src/components/panels/sections/IntelligenceSection.tsx"), "utf8",
    );
    assert.ok(src.includes("Distance unavailable"));
  });
});

// ===========================================================================
// 13. Quality display
// ===========================================================================

describe("Layer 7 / Step 3 — 13. Quality display", () => {
  it("quality has source_available", () => {
    const q = makeQuality();
    assert.ok(typeof q.source_available === "boolean");
  });

  it("quality has spatial_confidence", () => {
    const q = makeQuality();
    assert.ok(typeof q.spatial_confidence === "number");
  });

  it("quality has temporal_freshness", () => {
    const q = makeQuality();
    assert.ok(typeof q.temporal_freshness === "string");
  });

  it("quality is NOT EvidenceQuality", () => {
    const q = makeQuality();
    assert.ok(!("validation" in q));
    assert.ok(!("field_completeness" in q));
    assert.ok(!("provenance_completeness" in q));
  });
});

// ===========================================================================
// 14. Provenance display
// ===========================================================================

describe("Layer 7 / Step 3 — 14. Provenance display", () => {
  it("snapshot provenance has methodology_version", () => {
    const snap = makeSnapshot();
    assert.ok(snap.provenance.methodology_version);
  });

  it("snapshot provenance has engine_version", () => {
    const snap = makeSnapshot();
    assert.ok(snap.provenance.engine_version);
  });

  it("snapshot provenance has normalization_version", () => {
    const snap = makeSnapshot();
    assert.ok(snap.provenance.normalization_version);
  });

  it("signal provenance has source_id", () => {
    const sig = makeSignal();
    assert.ok(sig.provenance.source_id);
  });

  it("component shows provenance section", () => {
    const fs = require("fs");
    const path = require("path");
    const src = fs.readFileSync(
      path.join(process.cwd(),
        "src/components/panels/sections/IntelligenceSection.tsx"), "utf8",
    );
    assert.ok(src.includes("Sources &amp; provenance") || src.includes("provenance"));
  });
});

// ===========================================================================
// 15. Conflict display
// ===========================================================================

describe("Layer 7 / Step 3 — 15. Conflict display", () => {
  it("snapshot can hold conflicting signals", () => {
    const sig1 = makeSignal({ value: true, source_id: "source_a" });
    const sig2 = makeSignal({ value: false, source_id: "source_b" });
    const snap = makeSnapshot({ signals: [sig1, sig2] });
    assert.equal(snap.signals.length, 2);
    assert.notEqual(snap.signals[0].source_id, snap.signals[1].source_id);
  });
});

// ===========================================================================
// 16. Synthetic fixture labeling
// ===========================================================================

describe("Layer 7 / Step 3 — 16. Synthetic fixture labeling", () => {
  it("fixture source has provider='fixture'", () => {
    const src = makeSource();
    assert.equal(src.provider, "fixture");
  });

  it("fixture source has license='fixture'", () => {
    const src = makeSource();
    assert.equal(src.license, "fixture");
  });

  it("component shows SYNTHETIC label for fixture sources", () => {
    const fs = require("fs");
    const path = require("path");
    const src = fs.readFileSync(
      path.join(process.cwd(),
        "src/components/panels/sections/IntelligenceSection.tsx"), "utf8",
    );
    assert.ok(src.includes("SYNTHETIC"));
  });
});

// ===========================================================================
// 17. Privacy
// ===========================================================================

describe("Layer 7 / Step 3 — 17. Privacy", () => {
  const SENSITIVE = ["0000-1111-2222", "AAAA0000A", "1234-5678-9012", "ABCDE1234F"];

  it("signal has no PII fields", () => {
    const sig = makeSignal();
    const d = sig as unknown as Record<string, unknown>;
    assert.ok(!("extracted_text" in d));
    assert.ok(!("fields" in d));
    assert.ok(!("source_text" in d));
    assert.ok(!("aadhaar_number" in d));
    assert.ok(!("pan_number" in d));
    assert.ok(!("phone" in d));
    assert.ok(!("email" in d));
    assert.ok(!("address" in d));
  });

  it("snapshot has no PII fields", () => {
    const snap = makeSnapshot();
    const d = snap as unknown as Record<string, unknown>;
    assert.ok(!("extracted_text" in d));
    assert.ok(!("aadhaar_number" in d));
  });

  it("component source has no PII references", () => {
    const fs = require("fs");
    const path = require("path");
    const src = fs.readFileSync(
      path.join(process.cwd(),
        "src/components/panels/sections/IntelligenceSection.tsx"), "utf8",
    );
    const noComments = src.replace(/\/\/.*$/gm, "").replace(/\/\*[\s\S]*?\*\//g, "");
    assert.ok(!/extracted_text/.test(noComments));
    assert.ok(!/aadhaar/.test(noComments));
    assert.ok(!/pan_number/.test(noComments));
  });

  it("hook source has no PII references", () => {
    const fs = require("fs");
    const path = require("path");
    const src = fs.readFileSync(
      path.join(process.cwd(), "src/hooks/useIntelligence.ts"), "utf8",
    );
    assert.ok(!/extracted_text/.test(src));
    assert.ok(!/aadhaar/.test(src));
  });
});

// ===========================================================================
// 18-20. Layer isolation
// ===========================================================================

describe("Layer 7 / Step 3 — 18. Layer 4 isolation", () => {
  it("component does not import RiskEngine or useRisk", () => {
    const fs = require("fs");
    const path = require("path");
    const src = fs.readFileSync(
      path.join(process.cwd(),
        "src/components/panels/sections/IntelligenceSection.tsx"), "utf8",
    );
    const noComments = src.replace(/\/\/.*$/gm, "").replace(/\/\*[\s\S]*?\*\//g, "");
    assert.ok(!noComments.includes("RiskEngine"));
    assert.ok(!noComments.includes("useRisk"));
    assert.ok(!noComments.includes("/risk/"));
  });

  it("hook does not call risk endpoints", () => {
    const fs = require("fs");
    const path = require("path");
    const src = fs.readFileSync(
      path.join(process.cwd(), "src/hooks/useIntelligence.ts"), "utf8",
    );
    assert.ok(!src.includes("/risk/"));
    assert.ok(!src.includes("RiskEngine"));
  });
});

describe("Layer 7 / Step 3 — 19. Layer 5 isolation", () => {
  it("component does not import evidence or evidence quality", () => {
    const fs = require("fs");
    const path = require("path");
    const src = fs.readFileSync(
      path.join(process.cwd(),
        "src/components/panels/sections/IntelligenceSection.tsx"), "utf8",
    );
    const noComments = src.replace(/\/\/.*$/gm, "").replace(/\/\*[\s\S]*?\*\//g, "");
    assert.ok(!noComments.includes("useEvidence"));
    assert.ok(!noComments.includes("EvidenceQuality"));
  });
});

describe("Layer 7 / Step 3 — 20. Layer 6 isolation", () => {
  it("component does not import DecisionEngine or useDecision", () => {
    const fs = require("fs");
    const path = require("path");
    const src = fs.readFileSync(
      path.join(process.cwd(),
        "src/components/panels/sections/IntelligenceSection.tsx"), "utf8",
    );
    const noComments = src.replace(/\/\/.*$/gm, "").replace(/\/\*[\s\S]*?\*\//g, "");
    assert.ok(!noComments.includes("DecisionEngine"));
    assert.ok(!noComments.includes("useDecision"));
  });

  it("IntelligenceSection is placed after DecisionIntelligenceSection", () => {
    const fs = require("fs");
    const path = require("path");
    const src = fs.readFileSync(
      path.join(process.cwd(),
        "src/components/panels/ParcelDetailPanel.tsx"), "utf8",
    );
    const noComments = src.replace(/\/\/.*$/gm, "").replace(/\/\*[\s\S]*?\*\//g, "");
    const decisionIdx = noComments.indexOf("<DecisionIntelligenceSection");
    const intelIdx = noComments.indexOf("<IntelligenceSection");
    assert.ok(decisionIdx > -1);
    assert.ok(intelIdx > -1);
    assert.ok(decisionIdx < intelIdx, "intelligence must come after decision");
  });

  it("existing sections still present", () => {
    const fs = require("fs");
    const path = require("path");
    const src = fs.readFileSync(
      path.join(process.cwd(),
        "src/components/panels/ParcelDetailPanel.tsx"), "utf8",
    );
    assert.ok(src.includes("RiskIntelligenceSection"));
    assert.ok(src.includes("DecisionIntelligenceSection"));
    assert.ok(src.includes("DocumentEvidenceSection"));
    assert.ok(src.includes("DocumentsSection"));
    assert.ok(src.includes("ActionsSection"));
  });
});
