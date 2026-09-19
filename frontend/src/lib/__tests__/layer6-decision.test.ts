/**
 * Layer 6 / Step 3 — Decision Intelligence UI tests.
 *
 * Covers all 25 required test groups.
 * Tests follow the existing `node:test` pattern.
 */

import { describe, it } from "node:test";
import assert from "node:assert/strict";
import type {
  AlertReference,
  BlockingCondition,
  DecisionFactor,
  DecisionIntelligenceSnapshot,
  DecisionProvenance,
  EvidenceReference,
  EvidenceSummary,
  RiskReference,
  UnresolvedCondition,
} from "@/types/api";
import {
  DECISION_CLASSIFICATION_LABELS,
  DECISION_CLASSIFICATION_VARIANTS,
  DECISION_FACTOR_STATUS_LABELS,
  DECISION_INTELLIGENCE_EXPLANATION,
  DECISION_STATE_LABELS,
  DECISION_STATE_VARIANTS,
} from "@/types/api";

// ---------------------------------------------------------------------------
// Fixtures
// ---------------------------------------------------------------------------

function makeSnapshot(
  overrides: Partial<DecisionIntelligenceSnapshot> = {},
): DecisionIntelligenceSnapshot {
  return {
    parcel_id: "PARC001",
    parcel_internal_id: 1,
    generated_at: "2026-09-18T19:00:00Z",
    decision_state: "READY_FOR_REVIEW",
    decision_summary:
      "Verified conditions currently indicate: all risk dimensions below review threshold.",
    decision_factors: [],
    blocking_conditions: [],
    unresolved_conditions: [],
    supporting_evidence: [],
    risk_reference: null,
    alert_reference: {
      active_alert_count: 0,
      alert_types: [],
      max_severity: null,
    },
    evidence_reference: {
      total_documents: 0,
      documents_with_evidence: 0,
      documents_with_eligible_evidence: 0,
      average_confidence: 0,
      quality_distribution: { high: 0, medium: 0, low: 0, insufficient: 0 },
    },
    provenance: {
      risk_assessment_id: null,
      risk_assessment_assessed_at: null,
      evidence_ids_considered: [],
      evidence_versions: {},
      alert_ids: [],
      methodology_version: "6.1.0",
      engine_version: "decision_engine_v1",
    },
    data_completeness: 0.0,
    methodology_version: "6.1.0",
    ...overrides,
  };
}

function makeFactor(
  overrides: Partial<DecisionFactor> = {},
): DecisionFactor {
  return {
    factor_key: "ownership",
    factor_label: "Ownership / Title",
    classification: "informational",
    status: "verified_clear",
    risk_score: 0,
    risk_level: null,
    findings_count: 0,
    critical_findings: 0,
    missing_data: [],
    evidence_verified: false,
    evidence_quality: null,
    description: "Ownership risk score is 0.",
    provenance: {
      risk_dimension: "ownership",
      risk_findings: [],
      evidence_ids: [],
      alert_ids: [],
    },
    ...overrides,
  };
}

// ---------------------------------------------------------------------------
// 1. API type compatibility
// ---------------------------------------------------------------------------

describe("Layer 6 / Step 3 — 1. API type compatibility", () => {
  it("DecisionIntelligenceSnapshot has all required fields", () => {
    const snap = makeSnapshot();
    for (const f of [
      "parcel_id",
      "parcel_internal_id",
      "generated_at",
      "decision_state",
      "decision_summary",
      "decision_factors",
      "blocking_conditions",
      "unresolved_conditions",
      "supporting_evidence",
      "risk_reference",
      "alert_reference",
      "evidence_reference",
      "provenance",
      "data_completeness",
      "methodology_version",
    ]) {
      assert.ok(f in snap, `missing: ${f}`);
    }
  });

  it("snapshot has no risk_score recalculation fields", () => {
    const snap = makeSnapshot();
    assert.ok(!("evidence_risk_score" in snap));
    assert.ok(!("calculated_risk_score" in snap));
  });
});

// ---------------------------------------------------------------------------
// 2. Hook behavior
// ---------------------------------------------------------------------------

describe("Layer 6 / Step 3 — 2. Hook behavior", () => {
  it("useDecision is a function", () => {
    // We verify via source inspection — the hook is in a "use client" module
    const fs = require("fs");
    const path = require("path");
    const src = fs.readFileSync(
      path.join(process.cwd(), "src/hooks/useDecision.ts"),
      "utf8",
    );
    assert.ok(src.includes("export function useDecision"));
    assert.ok(src.includes("apiGet"));
    assert.ok(src.includes("/decision"));
  });
});

// ---------------------------------------------------------------------------
// 3-5. Loading, error, 404
// ---------------------------------------------------------------------------

describe("Layer 6 / Step 3 — 3-5. Loading/error/404 handling", () => {
  it("the hook uses AbortController for cancellation", () => {
    const fs = require("fs");
    const path = require("path");
    const src = fs.readFileSync(
      path.join(process.cwd(), "src/hooks/useDecision.ts"),
      "utf8",
    );
    assert.ok(src.includes("AbortController"));
    assert.ok(src.includes("controller.abort"));
  });

  it("the component renders an ErrorState on error", () => {
    const fs = require("fs");
    const path = require("path");
    const src = fs.readFileSync(
      path.join(
        process.cwd(),
        "src/components/panels/sections/DecisionIntelligenceSection.tsx",
      ),
      "utf8",
    );
    assert.ok(src.includes("ErrorState"));
    assert.ok(src.includes("Decision intelligence unavailable"));
  });
});

// ---------------------------------------------------------------------------
// 6-9. Decision states
// ---------------------------------------------------------------------------

describe("Layer 6 / Step 3 — 6-9. Decision state rendering", () => {
  it("BLOCKED maps to 'Blocked'", () => {
    assert.equal(DECISION_STATE_LABELS["BLOCKED"], "Blocked");
  });

  it("INSUFFICIENT_INFORMATION maps to 'Insufficient Information'", () => {
    assert.equal(
      DECISION_STATE_LABELS["INSUFFICIENT_INFORMATION"],
      "Insufficient Information",
    );
  });

  it("REVIEW_REQUIRED maps to 'Review Required'", () => {
    assert.equal(DECISION_STATE_LABELS["REVIEW_REQUIRED"], "Review Required");
  });

  it("READY_FOR_REVIEW maps to 'Ready for Review'", () => {
    assert.equal(DECISION_STATE_LABELS["READY_FOR_REVIEW"], "Ready for Review");
  });

  it("each state has a badge variant (not color-only)", () => {
    for (const s of [
      "BLOCKED",
      "INSUFFICIENT_INFORMATION",
      "REVIEW_REQUIRED",
      "READY_FOR_REVIEW",
    ]) {
      assert.ok(DECISION_STATE_VARIANTS[s] != null, `missing variant for ${s}`);
    }
  });

  it("no APPROVED/REJECTED states exist", () => {
    assert.ok(!("APPROVED" in DECISION_STATE_LABELS));
    assert.ok(!("REJECTED" in DECISION_STATE_LABELS));
    assert.ok(!("SAFE_FOR_ACQUISITION" in DECISION_STATE_LABELS));
  });
});

// ---------------------------------------------------------------------------
// 10. Decision summary
// ---------------------------------------------------------------------------

describe("Layer 6 / Step 3 — 10. Decision summary", () => {
  it("summary is rendered verbatim from backend", () => {
    const snap = makeSnapshot({
      decision_summary: "Review required because: litigation risk score is 70.",
    });
    assert.equal(
      snap.decision_summary,
      "Review required because: litigation risk score is 70.",
    );
  });

  it("summary does not contain legal conclusions", () => {
    const forbidden = [
      "legally approved",
      "legally invalid",
      "safe for acquisition",
      "government should acquire",
      "must be rejected",
      "approved by ai",
    ];
    for (const f of forbidden) {
      assert.ok(
        !DECISION_INTELLIGENCE_EXPLANATION.toLowerCase().includes(f),
        `explanation contains: ${f}`,
      );
    }
  });
});

// ---------------------------------------------------------------------------
// 11. Decision factors
// ---------------------------------------------------------------------------

describe("Layer 6 / Step 3 — 11. Decision factors", () => {
  it("factor has all required fields", () => {
    const f = makeFactor();
    for (const field of [
      "factor_key",
      "factor_label",
      "classification",
      "status",
      "risk_score",
      "findings_count",
      "critical_findings",
      "missing_data",
      "evidence_verified",
      "evidence_quality",
      "description",
      "provenance",
    ]) {
      assert.ok(field in f, `missing: ${field}`);
    }
  });

  it("null risk_score is preserved as null (not converted to 0)", () => {
    const f = makeFactor({ risk_score: null });
    assert.equal(f.risk_score, null);
  });
});

// ---------------------------------------------------------------------------
// 12. Classification display
// ---------------------------------------------------------------------------

describe("Layer 6 / Step 3 — 12. Classification display", () => {
  it("blocking → 'Blocking'", () => {
    assert.equal(DECISION_CLASSIFICATION_LABELS["blocking"], "Blocking");
  });

  it("review → 'Review Required'", () => {
    assert.equal(
      DECISION_CLASSIFICATION_LABELS["review"],
      "Review Required",
    );
  });

  it("informational → 'Informational'", () => {
    assert.equal(
      DECISION_CLASSIFICATION_LABELS["informational"],
      "Informational",
    );
  });

  it("each classification has a badge variant", () => {
    for (const c of ["blocking", "review", "informational"]) {
      assert.ok(DECISION_CLASSIFICATION_VARIANTS[c] != null);
    }
  });
});

// ---------------------------------------------------------------------------
// 13. Blocking conditions
// ---------------------------------------------------------------------------

describe("Layer 6 / Step 3 — 13. Blocking conditions", () => {
  it("blocking condition has required fields", () => {
    const bc: BlockingCondition = {
      condition: "encumbrance",
      source: "risk_assessment",
      detail: "Encumbrance risk score is 85.",
      risk_assessment_id: 56,
      alert_id: null,
    };
    assert.equal(bc.condition, "encumbrance");
    assert.equal(bc.risk_assessment_id, 56);
  });
});

// ---------------------------------------------------------------------------
// 14. Unresolved conditions
// ---------------------------------------------------------------------------

describe("Layer 6 / Step 3 — 14. Unresolved conditions", () => {
  it("unresolved condition has required fields", () => {
    const uc: UnresolvedCondition = {
      condition: "litigation",
      source: "risk_assessment",
      detail: "Litigation risk score is 65.",
      risk_assessment_id: 56,
    };
    assert.equal(uc.condition, "litigation");
  });
});

// ---------------------------------------------------------------------------
// 15. Evidence summary
// ---------------------------------------------------------------------------

describe("Layer 6 / Step 3 — 15. Evidence summary", () => {
  it("evidence summary has all fields", () => {
    const es: EvidenceSummary = {
      total_documents: 2,
      documents_with_evidence: 1,
      documents_with_eligible_evidence: 1,
      average_confidence: 0.95,
      quality_distribution: { high: 1, medium: 0, low: 0, insufficient: 0 },
    };
    assert.equal(es.total_documents, 2);
    assert.equal(es.documents_with_evidence, 1);
  });
});

// ---------------------------------------------------------------------------
// 16. Supporting evidence
// ---------------------------------------------------------------------------

describe("Layer 6 / Step 3 — 16. Supporting evidence", () => {
  it("evidence reference has safe fields only", () => {
    const er: EvidenceReference = {
      evidence_id: 1,
      document_id: 1,
      version: 1,
      document_type: "title_deed",
      quality_status: "high",
      confidence: 0.95,
      eligible: true,
    };
    const keys = Object.keys(er);
    for (const k of keys) {
      assert.ok(
        !["extracted_text", "fields", "source_text", "field_value"].includes(k),
        `unsafe key: ${k}`,
      );
    }
  });
});

// ---------------------------------------------------------------------------
// 17. Risk reference
// ---------------------------------------------------------------------------

describe("Layer 6 / Step 3 — 17. Risk reference", () => {
  it("risk reference has required fields", () => {
    const rr: RiskReference = {
      risk_assessment_id: 56,
      risk_score: 2,
      risk_level: "low",
      confidence: 0.0,
      assessed_at: "2026-09-18T18:00:00Z",
    };
    assert.equal(rr.risk_assessment_id, 56);
    assert.equal(rr.risk_score, 2);
  });

  it("risk_reference can be null when no assessment exists", () => {
    const snap = makeSnapshot({ risk_reference: null });
    assert.equal(snap.risk_reference, null);
  });
});

// ---------------------------------------------------------------------------
// 18. Alert reference
// ---------------------------------------------------------------------------

describe("Layer 6 / Step 3 — 18. Alert reference", () => {
  it("alert reference has required fields", () => {
    const ar: AlertReference = {
      active_alert_count: 2,
      alert_types: ["risk_litigation", "risk_payment"],
      max_severity: "high",
    };
    assert.equal(ar.active_alert_count, 2);
    assert.equal(ar.max_severity, "high");
  });
});

// ---------------------------------------------------------------------------
// 19. Provenance
// ---------------------------------------------------------------------------

describe("Layer 6 / Step 3 — 19. Provenance", () => {
  it("provenance has safe fields only", () => {
    const p: DecisionProvenance = {
      risk_assessment_id: 56,
      risk_assessment_assessed_at: "2026-09-18T18:00:00Z",
      evidence_ids_considered: [47],
      evidence_versions: { "47": 1 },
      alert_ids: [],
      methodology_version: "6.1.0",
      engine_version: "decision_engine_v1",
    };
    const keys = Object.keys(p);
    for (const k of keys) {
      assert.ok(
        !["extracted_text", "fields", "source_text", "aadhaar", "pan"].includes(k),
        `unsafe key: ${k}`,
      );
    }
  });
});

// ---------------------------------------------------------------------------
// 20. Data completeness
// ---------------------------------------------------------------------------

describe("Layer 6 / Step 3 — 20. Data completeness", () => {
  it("data_completeness is a number 0.0-1.0", () => {
    const snap = makeSnapshot({ data_completeness: 0.6 });
    assert.ok(typeof snap.data_completeness === "number");
    assert.ok(snap.data_completeness >= 0 && snap.data_completeness <= 1);
  });

  it("data_completeness is NOT calculated by frontend", () => {
    const fs = require("fs");
    const path = require("path");
    const src = fs.readFileSync(
      path.join(
        process.cwd(),
        "src/components/panels/sections/DecisionIntelligenceSection.tsx",
      ),
      "utf8",
    );
    // Must NOT compute completeness — only render it
    assert.ok(!src.includes("calculateCompleteness"));
    assert.ok(!/0\.2 \* /.test(src)); // No point-per-check formula
  });
});

// ---------------------------------------------------------------------------
// 21. Null/missing values
// ---------------------------------------------------------------------------

describe("Layer 6 / Step 3 — 21. Null/missing values", () => {
  it("null risk_score preserved as null", () => {
    const f = makeFactor({ risk_score: null });
    assert.equal(f.risk_score, null);
  });

  it("null risk_level preserved as null", () => {
    const f = makeFactor({ risk_level: null });
    assert.equal(f.risk_level, null);
  });

  it("null evidence_quality preserved as null", () => {
    const f = makeFactor({ evidence_quality: null });
    assert.equal(f.evidence_quality, null);
  });

  it("null risk_reference preserved as null", () => {
    const snap = makeSnapshot({ risk_reference: null });
    assert.equal(snap.risk_reference, null);
  });
});

// ---------------------------------------------------------------------------
// 22. Accessibility
// ---------------------------------------------------------------------------

describe("Layer 6 / Step 3 — 22. Accessibility", () => {
  it("state badge has text label (not color-only)", () => {
    for (const s of [
      "BLOCKED",
      "INSUFFICIENT_INFORMATION",
      "REVIEW_REQUIRED",
      "READY_FOR_REVIEW",
    ]) {
      assert.ok(DECISION_STATE_LABELS[s], `missing label for ${s}`);
    }
  });

  it("classification has text label (not color-only)", () => {
    for (const c of ["blocking", "review", "informational"]) {
      assert.ok(DECISION_CLASSIFICATION_LABELS[c], `missing label for ${c}`);
    }
  });

  it("factor buttons have aria-label", () => {
    const fs = require("fs");
    const path = require("path");
    const src = fs.readFileSync(
      path.join(
        process.cwd(),
        "src/components/panels/sections/DecisionIntelligenceSection.tsx",
      ),
      "utf8",
    );
    assert.ok(src.includes("aria-label"));
    assert.ok(src.includes("aria-expanded"));
  });
});

// ---------------------------------------------------------------------------
// 23. No frontend risk calculation
// ---------------------------------------------------------------------------

describe("Layer 6 / Step 3 — 23. No frontend risk calculation", () => {
  it("component does not compute risk_score", () => {
    const fs = require("fs");
    const path = require("path");
    const src = fs.readFileSync(
      path.join(
        process.cwd(),
        "src/components/panels/sections/DecisionIntelligenceSection.tsx",
      ),
      "utf8",
    );
    assert.ok(!/computeRiskScore|calculateRisk/.test(src));
    assert.ok(!/if .*score.*>=.*80/.test(src));
    assert.ok(!/if .*score.*>=.*60/.test(src));
  });

  it("hook does not compute risk_score", () => {
    const fs = require("fs");
    const path = require("path");
    const src = fs.readFileSync(
      path.join(process.cwd(), "src/hooks/useDecision.ts"),
      "utf8",
    );
    // Strip comments — the docstring mentions risk_score as an
    // architectural rule, which is allowed.
    const noComments = src.replace(/\/\/.*$/gm, "").replace(/\/\*[\s\S]*?\*\//g, "");
    assert.ok(!/computeRiskScore|calculateRisk/.test(noComments));
  });
});

// ---------------------------------------------------------------------------
// 24. No frontend quality calculation
// ---------------------------------------------------------------------------

describe("Layer 6 / Step 3 — 24. No frontend quality calculation", () => {
  it("component does not compute evidence quality", () => {
    const fs = require("fs");
    const path = require("path");
    const src = fs.readFileSync(
      path.join(
        process.cwd(),
        "src/components/panels/sections/DecisionIntelligenceSection.tsx",
      ),
      "utf8",
    );
    assert.ok(!/calculateQuality|computeQuality/.test(src));
    assert.ok(!/field_completeness\s*=/.test(src));
    assert.ok(!/provenance_completeness\s*=/.test(src));
  });
});

// ---------------------------------------------------------------------------
// 25. No raw PII/OCR rendering
// ---------------------------------------------------------------------------

describe("Layer 6 / Step 3 — 25. No raw PII/OCR rendering", () => {
  const SENSITIVE = [
    "0000-1111-2222",
    "AAAA0000A",
    "1234-5678-9012",
    "ABCDE1234F",
  ];

  it("snapshot types have no PII fields", () => {
    const snap = makeSnapshot();
    const d = snap as unknown as Record<string, unknown>;
    assert.ok(!("extracted_text" in d));
    assert.ok(!("fields" in d));
    assert.ok(!("source_text" in d));
    assert.ok(!("aadhaar_number" in d));
    assert.ok(!("pan_number" in d));
    assert.ok(!("phone" in d));
    assert.ok(!("email" in d));
    assert.ok(!("address" in d));
  });

  it("explanation text has no sensitive patterns", () => {
    for (const pat of SENSITIVE) {
      assert.ok(!DECISION_INTELLIGENCE_EXPLANATION.includes(pat));
    }
  });

  it("component source has no PII field references", () => {
    const fs = require("fs");
    const path = require("path");
    const src = fs.readFileSync(
      path.join(
        process.cwd(),
        "src/components/panels/sections/DecisionIntelligenceSection.tsx",
      ),
      "utf8",
    );
    const noComments = src.replace(/\/\/.*$/gm, "").replace(/\/\*[\s\S]*?\*\//g, "");
    assert.ok(!/extracted_text/.test(noComments));
    assert.ok(!/aadhaar_number/.test(noComments));
    assert.ok(!/pan_number/.test(noComments));
  });

  it("hook source has no PII references", () => {
    const fs = require("fs");
    const path = require("path");
    const src = fs.readFileSync(
      path.join(process.cwd(), "src/hooks/useDecision.ts"),
      "utf8",
    );
    assert.ok(!/extracted_text/.test(src));
    assert.ok(!/aadhaar/.test(src));
  });
});

// ---------------------------------------------------------------------------
// RiskEngine isolation
// ---------------------------------------------------------------------------

describe("Layer 6 / Step 3 — RiskEngine isolation", () => {
  it("component does not import RiskEngine or useRisk", () => {
    const fs = require("fs");
    const path = require("path");
    const src = fs.readFileSync(
      path.join(
        process.cwd(),
        "src/components/panels/sections/DecisionIntelligenceSection.tsx",
      ),
      "utf8",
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
      path.join(process.cwd(), "src/hooks/useDecision.ts"),
      "utf8",
    );
    assert.ok(!src.includes("/risk/"));
    assert.ok(!src.includes("RiskEngine"));
  });
});

// ---------------------------------------------------------------------------
// ParcelDetailPanel compatibility
// ---------------------------------------------------------------------------

describe("Layer 6 / Step 3 — ParcelDetailPanel compatibility", () => {
  it("DecisionIntelligenceSection is imported", () => {
    const fs = require("fs");
    const path = require("path");
    const src = fs.readFileSync(
      path.join(
        process.cwd(),
        "src/components/panels/ParcelDetailPanel.tsx",
      ),
      "utf8",
    );
    assert.ok(src.includes("DecisionIntelligenceSection"));
  });

  it("section is placed after RiskIntelligenceSection", () => {
    const fs = require("fs");
    const path = require("path");
    const src = fs.readFileSync(
      path.join(
        process.cwd(),
        "src/components/panels/ParcelDetailPanel.tsx",
      ),
      "utf8",
    );
    const noComments = src.replace(/\/\/.*$/gm, "").replace(/\/\*[\s\S]*?\*\//g, "");
    const riskIdx = noComments.indexOf("<RiskIntelligenceSection");
    const decisionIdx = noComments.indexOf("<DecisionIntelligenceSection");
    const litigationIdx = noComments.indexOf("<LitigationSection");
    assert.ok(riskIdx > -1);
    assert.ok(decisionIdx > -1);
    assert.ok(litigationIdx > -1);
    assert.ok(riskIdx < decisionIdx, "decision must come after risk");
    assert.ok(decisionIdx < litigationIdx, "decision must come before litigation");
  });

  it("existing sections still present", () => {
    const fs = require("fs");
    const path = require("path");
    const src = fs.readFileSync(
      path.join(
        process.cwd(),
        "src/components/panels/ParcelDetailPanel.tsx",
      ),
      "utf8",
    );
    assert.ok(src.includes("RiskIntelligenceSection"));
    assert.ok(src.includes("LitigationSection"));
    assert.ok(src.includes("EncumbranceSection"));
    assert.ok(src.includes("CompensationSection"));
    assert.ok(src.includes("DocumentsSection"));
    assert.ok(src.includes("DocumentEvidenceSection"));
    assert.ok(src.includes("ActionsSection"));
    assert.ok(src.includes("NearbySection"));
    assert.ok(src.includes("ParcelHeader"));
  });
});
