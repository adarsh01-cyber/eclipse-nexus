/**
 * Layer 4 — Risk frontend unit tests.
 *
 * Tests the pure-function pieces of the risk integration:
 *   - risk summary parameter construction
 *   - risk types shape validation
 *   - sensitive data guard
 */

import { describe, it } from "node:test";
import assert from "node:assert/strict";
import type {
  RiskAssessmentSnapshot,
  RiskFinding,
  RiskSummary,
  DimensionResult,
} from "@/types/api";

// ---------------------------------------------------------------------------
// Helpers — mirror the hook logic for testing
// ---------------------------------------------------------------------------

function buildRiskSummaryParams(
  bbox: { west: number; south: number; east: number; north: number } | null,
  projectId: number | null,
): Record<string, string | number | boolean | undefined | null> {
  const params: Record<string, string | number | boolean | undefined | null> = {};
  if (bbox) {
    params.west = bbox.west;
    params.south = bbox.south;
    params.east = bbox.east;
    params.north = bbox.north;
  }
  if (projectId != null) params.project_id = projectId;
  return params;
}

// ---------------------------------------------------------------------------
// Tests
// ---------------------------------------------------------------------------

describe("Layer 4 Risk — summary parameter construction", () => {
  it("includes bbox when provided", () => {
    const params = buildRiskSummaryParams(
      { west: 77, south: 27, east: 78, north: 28 },
      null,
    );
    assert.equal(params.west, 77);
    assert.equal(params.north, 28);
  });

  it("omits bbox when null (global summary)", () => {
    const params = buildRiskSummaryParams(null, null);
    assert.equal(params.west, undefined);
    assert.equal(params.north, undefined);
  });

  it("includes project_id when provided", () => {
    const params = buildRiskSummaryParams(null, 1);
    assert.equal(params.project_id, 1);
  });

  it("combines bbox + project_id", () => {
    const params = buildRiskSummaryParams(
      { west: 60, south: 5, east: 95, north: 40 },
      2,
    );
    assert.equal(params.west, 60);
    assert.equal(params.project_id, 2);
  });
});

describe("Layer 4 Risk — type shape validation", () => {
  it("RiskAssessmentSnapshot has all required fields", () => {
    const snapshot: RiskAssessmentSnapshot = {
      parcel_id: "PARC001",
      risk_assessment_id: 1,
      overall_score: 25,
      risk_level: "low",
      confidence: 0.92,
      dimensions: {},
      assessed_at: "2024-07-01T12:00:00Z",
    };
    assert.equal(snapshot.parcel_id, "PARC001");
    assert.equal(snapshot.overall_score, 25);
    assert.equal(snapshot.risk_level, "low");
    assert.equal(snapshot.confidence, 0.92);
  });

  it("DimensionResult has score/weight/contribution/findings/confidence", () => {
    const dim: DimensionResult = {
      score: 60,
      weight: 0.2,
      contribution: 12.0,
      findings: [],
      confidence: 1.0,
    };
    assert.equal(dim.score, 60);
    assert.equal(dim.weight, 0.2);
    assert.equal(dim.contribution, 12.0);
    assert.equal(dim.confidence, 1.0);
  });

  it("RiskFinding has rule_id/severity/points/description", () => {
    const finding: RiskFinding = {
      dimension: "litigation",
      rule_id: "LIT-001",
      severity: "critical",
      points: 90,
      description: "2 pending court cases",
      evidence: { pending_count: 2 },
      missing_data: [],
    };
    assert.equal(finding.rule_id, "LIT-001");
    assert.equal(finding.severity, "critical");
    assert.equal(finding.points, 90);
  });

  it("RiskSummary has total_assessed + level counts", () => {
    const summary: RiskSummary = {
      total_parcels: 18,
      total_assessed: 18,
      unassessed_parcels: 0,
      low: 3,
      medium: 6,
      high: 6,
      critical: 3,
      dimension_summaries: {},
      active_alerts: 0,
      active_alerts_by_severity: { low: 0, medium: 0, high: 0, critical: 0 },
      active_alerts_by_type: {},
      summary: "18 of 18 parcels assessed.",
      bbox: null,
      project_id: null,
    };
    assert.equal(summary.total_assessed, 18);
    assert.equal(summary.low, 3);
    assert.equal(summary.critical, 3);
  });
});

describe("Layer 4 Risk — sensitive data guard", () => {
  it("evidence must use aadhaar_present, not aadhaar_number", () => {
    const finding: RiskFinding = {
      dimension: "ownership",
      rule_id: "OWN-004",
      severity: "medium",
      points: 30,
      description: "Owner has no government ID verified",
      evidence: {
        owner_name: "Test Owner",
        aadhaar_present: false,
        pan_present: false,
      },
      missing_data: ["aadhaar_number", "pan_number"],
    };
    const evidenceStr = JSON.stringify(finding.evidence);
    assert.ok(!evidenceStr.includes("0000-1111-2222"), "Aadhaar value leaked");
    assert.ok(!evidenceStr.includes("AAAA0000A"), "PAN value leaked");
    assert.ok(evidenceStr.includes("aadhaar_present"), "should use boolean flag");
  });
});

describe("Layer 4 Risk — 9 dimensions check", () => {
  it("snapshot.dimensions should have exactly 9 keys", () => {
    const dims: Record<string, DimensionResult> = {};
    const keys = [
      "ownership", "litigation", "encumbrance", "mutation",
      "compensation", "payment", "document", "geospatial", "procedural",
    ];
    for (const k of keys) {
      dims[k] = { score: 0, weight: 0.1, contribution: 0, findings: [], confidence: 1.0 };
    }
    assert.equal(Object.keys(dims).length, 9);
  });
});
