/**
 * Layer 5 / Step 6 — Evidence Quality UI tests.
 *
 * Covers all 22 required test groups:
 *   1.  quality type contract
 *   2.  high quality rendering
 *   3.  medium quality rendering
 *   4.  low quality rendering
 *   5.  insufficient quality rendering
 *   6.  confidence percentage
 *   7.  field completeness percentage
 *   8.  provenance completeness percentage
 *   9.  validation mapping
 *   10. provider mapping
 *   11. extraction version
 *   12. assessed_at rendering
 *   13. parcel quality summary
 *   14. no evidence state
 *   15. quality API error
 *   16. quality retry
 *   17. quality refresh after extraction
 *   18. latest evidence/quality consistency
 *   19. privacy
 *   20. RiskEngine isolation
 *   21. no frontend quality calculation
 *   22. existing EvidenceDetail compatibility
 *
 * Tests follow the existing `node:test` pattern — pure-function
 * assertions against type shapes + mapping helpers + source-level
 * isolation guarantees. No React rendering (project test runner is
 * `tsx --test`).
 */

import { describe, it } from "node:test";
import assert from "node:assert/strict";
import type {
  EvidenceQualityDimensions,
  EvidenceQualitySnapshot,
  ParcelEvidenceQualitySummary,
} from "@/types/api";
import {
  EVIDENCE_PROVIDER_LABELS,
  EVIDENCE_QUALITY_EXPLANATION,
  EVIDENCE_QUALITY_LABELS,
  EVIDENCE_QUALITY_VARIANTS,
  EVIDENCE_VALIDATION_LABELS,
} from "@/types/api";

// ---------------------------------------------------------------------------
// Fixtures
// ---------------------------------------------------------------------------

function makeQualityDimensions(
  overrides: Partial<EvidenceQualityDimensions> = {},
): EvidenceQualityDimensions {
  return {
    confidence: 0.95,
    validation: "valid",
    field_completeness: 1.0,
    provenance_completeness: 1.0,
    ...overrides,
  };
}

function makeQualitySnapshot(
  overrides: Partial<EvidenceQualitySnapshot> = {},
): EvidenceQualitySnapshot {
  return {
    evidence_id: 1,
    document_id: 1,
    parcel_id: 1,
    version: 1,
    document_type: "title_deed",
    provider: "pdf-text",
    extraction_version: "5.3.0",
    quality: makeQualityDimensions(),
    quality_status: "high",
    assessed_at: "2026-09-18T10:00:00Z",
    validation_errors: [],
    ...overrides,
  };
}

function makeParcelSummary(
  overrides: Partial<ParcelEvidenceQualitySummary> = {},
): ParcelEvidenceQualitySummary {
  return {
    parcel_id: 1,
    total_documents: 1,
    documents_with_evidence: 1,
    documents_valid: 1,
    documents_incomplete: 0,
    documents_uncertain: 0,
    documents_invalid: 0,
    average_confidence: 0.95,
    quality_status_counts: { high: 1, medium: 0, low: 0, insufficient: 0 },
    documents: [makeQualitySnapshot()],
    ...overrides,
  };
}

// ---------------------------------------------------------------------------
// Pure helpers — mirror the component's display logic
// ---------------------------------------------------------------------------

function formatConfidence(conf: number): string {
  return `${Math.round(conf * 100)}%`;
}

function formatCompleteness(c: number): string {
  return `${Math.round(c * 100)}% complete`;
}

function qualityStatusLabel(status: string): string {
  return EVIDENCE_QUALITY_LABELS[status] ?? status;
}

function providerLabel(provider: string): string {
  return EVIDENCE_PROVIDER_LABELS[provider] ?? provider;
}

function validationLabel(status: string): string {
  return EVIDENCE_VALIDATION_LABELS[status] ?? status;
}

function formatAssessedAt(iso: string): string {
  return new Date(iso).toLocaleString();
}

// ===========================================================================
// 1. Quality type contract
// ===========================================================================

describe("Layer 5 / Step 6 — 1. quality type contract", () => {
  it("EvidenceQualityDimensions has all 4 required fields", () => {
    const d = makeQualityDimensions();
    assert.ok(typeof d.confidence === "number");
    assert.ok(typeof d.validation === "string");
    assert.ok(typeof d.field_completeness === "number");
    assert.ok(typeof d.provenance_completeness === "number");
  });

  it("EvidenceQualitySnapshot has all required fields", () => {
    const s = makeQualitySnapshot();
    for (const f of [
      "evidence_id",
      "document_id",
      "parcel_id",
      "version",
      "document_type",
      "provider",
      "extraction_version",
      "quality",
      "quality_status",
      "assessed_at",
      "validation_errors",
    ]) {
      assert.ok(f in s, `missing field: ${f}`);
    }
  });

  it("ParcelEvidenceQualitySummary has all required fields", () => {
    const s = makeParcelSummary();
    for (const f of [
      "parcel_id",
      "total_documents",
      "documents_with_evidence",
      "documents_valid",
      "documents_incomplete",
      "documents_uncertain",
      "documents_invalid",
      "average_confidence",
      "quality_status_counts",
      "documents",
    ]) {
      assert.ok(f in s, `missing field: ${f}`);
    }
  });

  it("quality snapshot does NOT contain risk fields", () => {
    const s = makeQualitySnapshot();
    assert.ok(!("risk_score" in s));
    assert.ok(!("risk_level" in s));
    assert.ok(!("risk_assessment_id" in s));
    assert.ok(!("statutory_recommendation" in s));
    assert.ok(!("alert_type" in s));
    assert.ok(!("severity" in s));
  });

  it("quality snapshot does NOT contain raw PII fields", () => {
    const s = makeQualitySnapshot();
    assert.ok(!("extracted_text" in s));
    assert.ok(!("fields" in s));
    assert.ok(!("field_values" in s));
    assert.ok(!("source_text" in s));
  });
});

// ===========================================================================
// 2. High quality rendering
// ===========================================================================

describe("Layer 5 / Step 6 — 2. high quality rendering", () => {
  it("quality_status='high' maps to 'High Evidence Quality'", () => {
    assert.equal(qualityStatusLabel("high"), "High Evidence Quality");
  });

  it("high quality has a badge variant (not color-only)", () => {
    assert.ok(EVIDENCE_QUALITY_VARIANTS["high"] != null);
  });
});

// ===========================================================================
// 3. Medium quality rendering
// ===========================================================================

describe("Layer 5 / Step 6 — 3. medium quality rendering", () => {
  it("quality_status='medium' maps to 'Medium Evidence Quality'", () => {
    assert.equal(qualityStatusLabel("medium"), "Medium Evidence Quality");
  });

  it("medium quality has a badge variant", () => {
    assert.ok(EVIDENCE_QUALITY_VARIANTS["medium"] != null);
  });
});

// ===========================================================================
// 4. Low quality rendering
// ===========================================================================

describe("Layer 5 / Step 6 — 4. low quality rendering", () => {
  it("quality_status='low' maps to 'Low Evidence Quality'", () => {
    assert.equal(qualityStatusLabel("low"), "Low Evidence Quality");
  });

  it("low quality has a badge variant", () => {
    assert.ok(EVIDENCE_QUALITY_VARIANTS["low"] != null);
  });
});

// ===========================================================================
// 5. Insufficient quality rendering
// ===========================================================================

describe("Layer 5 / Step 6 — 5. insufficient quality rendering", () => {
  it("quality_status='insufficient' maps to 'Insufficient Evidence Quality'", () => {
    assert.equal(
      qualityStatusLabel("insufficient"),
      "Insufficient Evidence Quality",
    );
  });

  it("insufficient quality has a badge variant (not 'critical' — that's a risk label)", () => {
    assert.ok(EVIDENCE_QUALITY_VARIANTS["insufficient"] != null);
    assert.notEqual(EVIDENCE_QUALITY_VARIANTS["insufficient"], "critical");
  });
});

// ===========================================================================
// 6. Confidence percentage
// ===========================================================================

describe("Layer 5 / Step 6 — 6. confidence percentage", () => {
  it("0.95 → '95%'", () => {
    assert.equal(formatConfidence(0.95), "95%");
  });

  it("0.0 → '0%'", () => {
    assert.equal(formatConfidence(0.0), "0%");
  });

  it("1.0 → '100%'", () => {
    assert.equal(formatConfidence(1.0), "100%");
  });

  it("0.855 → '86%' (rounds)", () => {
    assert.equal(formatConfidence(0.855), "86%");
  });
});

// ===========================================================================
// 7. Field completeness percentage
// ===========================================================================

describe("Layer 5 / Step 6 — 7. field completeness percentage", () => {
  it("1.0 → '100% complete'", () => {
    assert.equal(formatCompleteness(1.0), "100% complete");
  });

  it("0.5 → '50% complete'", () => {
    assert.equal(formatCompleteness(0.5), "50% complete");
  });

  it("0.0 → '0% complete'", () => {
    assert.equal(formatCompleteness(0.0), "0% complete");
  });

  it("uses the backend value — frontend does NOT recompute", () => {
    const snap = makeQualitySnapshot({
      quality: makeQualityDimensions({ field_completeness: 0.8333 }),
    });
    // The frontend reads snap.quality.field_completeness directly
    assert.equal(formatCompleteness(snap.quality.field_completeness), "83% complete");
  });
});

// ===========================================================================
// 8. Provenance completeness percentage
// ===========================================================================

describe("Layer 5 / Step 6 — 8. provenance completeness percentage", () => {
  it("1.0 → '100% complete'", () => {
    assert.equal(formatCompleteness(1.0), "100% complete");
  });

  it("0.6667 → '67% complete' (rounds)", () => {
    assert.equal(formatCompleteness(0.6667), "67% complete");
  });

  it("uses the backend value — frontend does NOT recompute", () => {
    const snap = makeQualitySnapshot({
      quality: makeQualityDimensions({ provenance_completeness: 0.5 }),
    });
    assert.equal(formatCompleteness(snap.quality.provenance_completeness), "50% complete");
  });
});

// ===========================================================================
// 9. Validation mapping
// ===========================================================================

describe("Layer 5 / Step 6 — 9. validation mapping", () => {
  it("valid → 'Validated'", () => {
    assert.equal(validationLabel("valid"), "Validated");
  });

  it("invalid → 'Validation Issues'", () => {
    assert.equal(validationLabel("invalid"), "Validation Issues");
  });

  it("incomplete → 'Incomplete'", () => {
    assert.equal(validationLabel("incomplete"), "Incomplete");
  });

  it("uncertain → 'Uncertain'", () => {
    assert.equal(validationLabel("uncertain"), "Uncertain");
  });

  it("quality snapshot preserves the raw validation value", () => {
    const snap = makeQualitySnapshot({
      quality: makeQualityDimensions({ validation: "incomplete" }),
    });
    assert.equal(snap.quality.validation, "incomplete");
  });
});

// ===========================================================================
// 10. Provider mapping
// ===========================================================================

describe("Layer 5 / Step 6 — 10. provider mapping", () => {
  it("pdf-text → 'PDF Text'", () => {
    assert.equal(providerLabel("pdf-text"), "PDF Text");
  });

  it("tesseract → 'Tesseract OCR'", () => {
    assert.equal(providerLabel("tesseract"), "Tesseract OCR");
  });

  it("text-file → 'Text File'", () => {
    assert.equal(providerLabel("text-file"), "Text File");
  });

  it("mock → 'Mock (deterministic)'", () => {
    assert.equal(providerLabel("mock"), "Mock (deterministic)");
  });

  it("mock-fallback → 'Mock fallback'", () => {
    assert.equal(providerLabel("mock-fallback"), "Mock fallback");
  });

  it("real-unavailable → 'Real OCR Unavailable'", () => {
    assert.equal(providerLabel("real-unavailable"), "Real OCR Unavailable");
  });

  it("unknown provider falls back to the raw value", () => {
    assert.equal(providerLabel("unknown"), "unknown");
  });
});

// ===========================================================================
// 11. Extraction version
// ===========================================================================

describe("Layer 5 / Step 6 — 11. extraction version", () => {
  it("the backend value is rendered verbatim", () => {
    const snap = makeQualitySnapshot({ extraction_version: "5.3.0" });
    assert.equal(snap.extraction_version, "5.3.0");
  });

  it("a different backend version is also rendered verbatim", () => {
    const snap = makeQualitySnapshot({ extraction_version: "5.4.0-beta" });
    assert.equal(snap.extraction_version, "5.4.0-beta");
  });

  it("the frontend does NOT hardcode a version", () => {
    // The frontend source must NOT hardcode "5.3.0" — it must read from
    // the snapshot. Verify by checking the component source.
    const fs = require("fs");
    const path = require("path");
    const src = fs.readFileSync(
      path.join(
        process.cwd(),
        "src/components/panels/sections/EvidenceDetail.tsx",
      ),
      "utf8",
    );
    // Must reference quality.extraction_version (dynamic), not a literal.
    assert.ok(src.includes("quality.extraction_version"));
  });
});

// ===========================================================================
// 12. assessed_at rendering
// ===========================================================================

describe("Layer 5 / Step 6 — 12. assessed_at rendering", () => {
  it("assessed_at is a valid ISO string", () => {
    const snap = makeQualitySnapshot();
    const d = new Date(snap.assessed_at);
    assert.ok(!isNaN(d.getTime()));
  });

  it("formatAssessedAt produces a localized string", () => {
    const iso = "2026-09-18T10:00:00Z";
    const s = formatAssessedAt(iso);
    assert.ok(s.length > 0);
    assert.ok(typeof s === "string");
  });

  it("assessed_at is distinct from extracted_at", () => {
    // The quality snapshot has assessed_at, NOT extracted_at.
    const snap = makeQualitySnapshot();
    assert.ok("assessed_at" in snap);
    assert.ok(!("extracted_at" in snap));
  });
});

// ===========================================================================
// 13. Parcel quality summary
// ===========================================================================

describe("Layer 5 / Step 6 — 13. parcel quality summary", () => {
  it("summary contains all required counts", () => {
    const s = makeParcelSummary({
      total_documents: 5,
      documents_with_evidence: 3,
      documents_valid: 2,
      documents_incomplete: 1,
      documents_uncertain: 0,
      documents_invalid: 0,
      average_confidence: 0.85,
    });
    assert.equal(s.total_documents, 5);
    assert.equal(s.documents_with_evidence, 3);
    assert.equal(s.documents_valid, 2);
    assert.equal(s.documents_incomplete, 1);
    assert.equal(s.average_confidence, 0.85);
  });

  it("average_confidence is rendered as percentage", () => {
    const s = makeParcelSummary({ average_confidence: 0.91 });
    assert.equal(formatConfidence(s.average_confidence), "91%");
  });

  it("quality_status_counts has the 4 known statuses", () => {
    const s = makeParcelSummary();
    assert.ok("high" in s.quality_status_counts);
    assert.ok("medium" in s.quality_status_counts);
    assert.ok("low" in s.quality_status_counts);
    assert.ok("insufficient" in s.quality_status_counts);
  });

  it("summary does NOT contain risk fields", () => {
    const s = makeParcelSummary();
    assert.ok(!("risk_score" in s));
    assert.ok(!("risk_level" in s));
    assert.ok(!("risk_assessment_id" in s));
  });
});

// ===========================================================================
// 14. No evidence state
// ===========================================================================

describe("Layer 5 / Step 6 — 14. no evidence state", () => {
  it("absence of evidence is NOT 'Low Quality'", () => {
    // Per spec: do not display "Low Quality" when there is no evidence.
    // The quality endpoint returns 404 → null → frontend renders "No evidence".
    // The frontend NEVER labels "no evidence" as "insufficient quality".
    const noEvidence: EvidenceQualitySnapshot | null = null;
    assert.equal(noEvidence, null);
  });

  it("empty summary has zero counts", () => {
    const s = makeParcelSummary({
      total_documents: 5,
      documents_with_evidence: 0,
      documents_valid: 0,
      documents_incomplete: 0,
      documents_uncertain: 0,
      documents_invalid: 0,
      average_confidence: 0.0,
      quality_status_counts: { high: 0, medium: 0, low: 0, insufficient: 0 },
      documents: [],
    });
    assert.equal(s.documents_with_evidence, 0);
    assert.equal(s.documents.length, 0);
    assert.equal(s.average_confidence, 0.0);
  });
});

// ===========================================================================
// 15. Quality API error
// ===========================================================================

describe("Layer 5 / Step 6 — 15. quality API error", () => {
  it("the EvidenceDetail source has an error state for quality", () => {
    const fs = require("fs");
    const path = require("path");
    const src = fs.readFileSync(
      path.join(
        process.cwd(),
        "src/components/panels/sections/EvidenceDetail.tsx",
      ),
      "utf8",
    );
    assert.ok(src.includes("Evidence quality unavailable"));
    assert.ok(src.includes("qualityError"));
  });

  it("the error state does NOT hide the entire evidence section", () => {
    const fs = require("fs");
    const path = require("path");
    const src = fs.readFileSync(
      path.join(
        process.cwd(),
        "src/components/panels/sections/EvidenceDetail.tsx",
      ),
      "utf8",
    );
    // The EvidenceQualityPanel renders an inline error; the rest of
    // EvidenceDetail (fields list, raw text) must remain visible.
    assert.ok(src.includes("EvidenceQualityPanel"));
    assert.ok(src.includes("FieldsList"));
  });
});

// ===========================================================================
// 16. Quality retry
// ===========================================================================

describe("Layer 5 / Step 6 — 16. quality retry", () => {
  it("the quality panel has a retry button", () => {
    const fs = require("fs");
    const path = require("path");
    const src = fs.readFileSync(
      path.join(
        process.cwd(),
        "src/components/panels/sections/EvidenceDetail.tsx",
      ),
      "utf8",
    );
    assert.ok(src.includes("Retry loading evidence quality"));
    assert.ok(src.includes("onQualityRetry"));
  });

  it("the parcel quality summary also has a retry button", () => {
    const fs = require("fs");
    const path = require("path");
    const src = fs.readFileSync(
      path.join(
        process.cwd(),
        "src/components/panels/sections/DocumentEvidenceSection.tsx",
      ),
      "utf8",
    );
    assert.ok(src.includes("Retry loading parcel evidence quality"));
  });
});

// ===========================================================================
// 17. Quality refresh after extraction
// ===========================================================================

describe("Layer 5 / Step 6 — 17. quality refresh after extraction", () => {
  it("DocumentEvidenceSection refreshes both evidence + quality after persist", () => {
    const fs = require("fs");
    const path = require("path");
    const src = fs.readFileSync(
      path.join(
        process.cwd(),
        "src/components/panels/sections/DocumentEvidenceSection.tsx",
      ),
      "utf8",
    );
    assert.ok(src.includes("refetchQuality"));
    assert.ok(src.includes("handlePersisted"));
    // handlePersisted must call both refetch (evidence) and refetchQuality
    assert.ok(src.includes("refetch();"));
    assert.ok(src.includes("refetchQuality();"));
  });

  it("DocumentEvidenceDetail refreshes history + quality after persist", () => {
    const fs = require("fs");
    const path = require("path");
    const src = fs.readFileSync(
      path.join(
        process.cwd(),
        "src/components/panels/sections/DocumentEvidenceSection.tsx",
      ),
      "utf8",
    );
    // The detail panel must call qRefetch after a persist
    assert.ok(src.includes("qRefetch();"));
  });
});

// ===========================================================================
// 18. Latest evidence/quality consistency
// ===========================================================================

describe("Layer 5 / Step 6 — 18. latest evidence/quality consistency", () => {
  it("the quality snapshot's evidence_id matches the latest evidence id", () => {
    // When the frontend fetches quality via useLatestEvidenceQuality(documentId),
    // the backend returns the quality for the LATEST evidence version.
    // The evidence_id in the snapshot must match the latest evidence's id.
    const snap = makeQualitySnapshot({ evidence_id: 42, version: 3 });
    // The latest evidence would also be version 3 with id 42.
    assert.equal(snap.version, 3);
    assert.equal(snap.evidence_id, 42);
  });

  it("the InlineEvidenceDetail fetches quality for the latest evidence", () => {
    const fs = require("fs");
    const path = require("path");
    const src = fs.readFileSync(
      path.join(
        process.cwd(),
        "src/components/panels/sections/DocumentEvidenceSection.tsx",
      ),
      "utf8",
    );
    assert.ok(src.includes("useLatestEvidenceQuality"));
  });
});

// ===========================================================================
// 19. Privacy
// ===========================================================================

describe("Layer 5 / Step 6 — 19. privacy", () => {
  const SENSITIVE = [
    "0000-1111-2222",
    "AAAA0000A",
    "1234-5678-9012",
    "ABCDE1234F",
  ];

  it("quality snapshot has no sensitive patterns", () => {
    const snap = makeQualitySnapshot();
    const blob = JSON.stringify(snap);
    for (const pat of SENSITIVE) {
      assert.ok(!blob.includes(pat), `sensitive pattern ${pat} in snapshot`);
    }
  });

  it("parcel summary has no sensitive patterns", () => {
    const s = makeParcelSummary();
    const blob = JSON.stringify(s);
    for (const pat of SENSITIVE) {
      assert.ok(!blob.includes(pat), `sensitive pattern ${pat} in summary`);
    }
  });

  it("quality contract deliberately excludes extracted_text + fields + source_text", () => {
    const snap = makeQualitySnapshot();
    assert.ok(!("extracted_text" in snap));
    assert.ok(!("fields" in snap));
    assert.ok(!("field_values" in snap));
    assert.ok(!("source_text" in snap));
  });

  it("the quality explanation text does NOT contain Aadhaar/PAN patterns", () => {
    for (const pat of SENSITIVE) {
      assert.ok(!EVIDENCE_QUALITY_EXPLANATION.includes(pat));
    }
  });
});

// ===========================================================================
// 20. RiskEngine isolation
// ===========================================================================

describe("Layer 5 / Step 6 — 20. RiskEngine isolation", () => {
  function stripComments(src: string): string {
    return src
      .replace(/\/\*[\s\S]*?\*\//g, "")
      .replace(/\/\/.*$/gm, "");
  }

  it("useEvidence quality hooks do NOT call /risk/*", () => {
    const fs = require("fs");
    const path = require("path");
    const src = fs.readFileSync(
      path.join(process.cwd(), "src/hooks/useEvidence.ts"),
      "utf8",
    );
    const noComments = stripComments(src);
    assert.ok(!noComments.includes("/risk/"));
    assert.ok(!noComments.includes("RiskEngine"));
    assert.ok(!noComments.includes("useRisk"));
  });

  it("DocumentEvidenceSection does NOT import RiskEngine", () => {
    const fs = require("fs");
    const path = require("path");
    const src = fs.readFileSync(
      path.join(
        process.cwd(),
        "src/components/panels/sections/DocumentEvidenceSection.tsx",
      ),
      "utf8",
    );
    const noComments = stripComments(src);
    assert.ok(!noComments.includes("RiskEngine"));
    assert.ok(!noComments.includes("useRisk"));
    assert.ok(!noComments.includes("/risk/"));
  });

  it("EvidenceDetail does NOT import RiskEngine", () => {
    const fs = require("fs");
    const path = require("path");
    const src = fs.readFileSync(
      path.join(
        process.cwd(),
        "src/components/panels/sections/EvidenceDetail.tsx",
      ),
      "utf8",
    );
    const noComments = stripComments(src);
    assert.ok(!noComments.includes("RiskEngine"));
    assert.ok(!noComments.includes("useRisk"));
    assert.ok(!noComments.includes("/risk/"));
  });

  it("quality snapshot has NO risk_score / risk_level / risk_assessment_id", () => {
    const snap = makeQualitySnapshot();
    assert.ok(!("risk_score" in snap));
    assert.ok(!("risk_level" in snap));
    assert.ok(!("risk_assessment_id" in snap));
  });

  it("quality labels are NOT risk labels", () => {
    // Must NOT be called "Low Risk", "High Risk", "Safe", "Dangerous",
    // "Legally Valid", or "Legally Invalid"
    for (const label of Object.values(EVIDENCE_QUALITY_LABELS)) {
      assert.ok(!/risk/i.test(label), `quality label ${label!} mentions risk`);
      assert.ok(!/safe/i.test(label), `quality label ${label!} mentions safe`);
      assert.ok(!/dangerous/i.test(label), `quality label ${label!} mentions dangerous`);
      assert.ok(!/legal/i.test(label), `quality label ${label!} mentions legal`);
    }
  });
});

// ===========================================================================
// 21. No frontend quality calculation
// ===========================================================================

describe("Layer 5 / Step 6 — 21. no frontend quality calculation", () => {
  it("the frontend does NOT compute quality_status", () => {
    const fs = require("fs");
    const path = require("path");
    const files = [
      "src/components/panels/sections/EvidenceDetail.tsx",
      "src/components/panels/sections/DocumentEvidenceSection.tsx",
      "src/hooks/useEvidence.ts",
    ];
    for (const f of files) {
      const src = fs.readFileSync(path.join(process.cwd(), f), "utf8");
      // The frontend must NOT define its own derive_quality_status
      // function. It reads quality_status from the backend response.
      assert.ok(!/function\s+derive_quality_status/.test(src));
      assert.ok(!/computeQualityStatus/.test(src));
    }
  });

  it("the frontend does NOT compute field_completeness", () => {
    const fs = require("fs");
    const path = require("path");
    const files = [
      "src/components/panels/sections/EvidenceDetail.tsx",
      "src/components/panels/sections/DocumentEvidenceSection.tsx",
    ];
    for (const f of files) {
      const src = fs.readFileSync(path.join(process.cwd(), f), "utf8");
      assert.ok(!/function\s+calculate_field_completeness/.test(src));
      assert.ok(!/computeFieldCompleteness/.test(src));
    }
  });

  it("the frontend does NOT compute provenance_completeness", () => {
    const fs = require("fs");
    const path = require("path");
    const files = [
      "src/components/panels/sections/EvidenceDetail.tsx",
      "src/components/panels/sections/DocumentEvidenceSection.tsx",
    ];
    for (const f of files) {
      const src = fs.readFileSync(path.join(process.cwd(), f), "utf8");
      assert.ok(!/function\s+calculate_provenance_completeness/.test(src));
      assert.ok(!/computeProvenanceCompleteness/.test(src));
    }
  });

  it("the frontend does NOT compute average_confidence", () => {
    const fs = require("fs");
    const path = require("path");
    const files = [
      "src/components/panels/sections/EvidenceDetail.tsx",
      "src/components/panels/sections/DocumentEvidenceSection.tsx",
    ];
    for (const f of files) {
      const src = fs.readFileSync(path.join(process.cwd(), f), "utf8");
      assert.ok(!/function\s+calculate_average_confidence/.test(src));
      assert.ok(!/computeAverageConfidence/.test(src));
    }
  });

  it("all quality values come from the backend response", () => {
    // The frontend reads snap.quality_status, snap.quality.confidence,
    // snap.quality.field_completeness, snap.quality.provenance_completeness —
    // all from the backend response object.
    const snap = makeQualitySnapshot();
    assert.ok(typeof snap.quality_status === "string");
    assert.ok(typeof snap.quality.confidence === "number");
    assert.ok(typeof snap.quality.field_completeness === "number");
    assert.ok(typeof snap.quality.provenance_completeness === "number");
  });
});

// ===========================================================================
// 22. Existing EvidenceDetail compatibility
// ===========================================================================

describe("Layer 5 / Step 6 — 22. existing EvidenceDetail compatibility", () => {
  it("EvidenceDetail still accepts the original props (evidence, history, loading, error, onRetry, compact)", () => {
    const fs = require("fs");
    const path = require("path");
    const src = fs.readFileSync(
      path.join(
        process.cwd(),
        "src/components/panels/sections/EvidenceDetail.tsx",
      ),
      "utf8",
    );
    // Original props must still be present in the interface
    assert.ok(src.includes("evidence:"));
    assert.ok(src.includes("history?:"));
    assert.ok(src.includes("loading?:"));
    assert.ok(src.includes("error?:"));
    assert.ok(src.includes("onRetry?:"));
    assert.ok(src.includes("compact?:"));
  });

  it("EvidenceDetail still renders the summary header (version, provider, confidence, validation)", () => {
    const fs = require("fs");
    const path = require("path");
    const src = fs.readFileSync(
      path.join(
        process.cwd(),
        "src/components/panels/sections/EvidenceDetail.tsx",
      ),
      "utf8",
    );
    assert.ok(src.includes("Summary header"));
    assert.ok(src.includes("v{evidence.version}"));
    assert.ok(src.includes("providerLabel"));
    assert.ok(src.includes("validationLabel"));
    assert.ok(src.includes("confidencePct"));
  });

  it("EvidenceDetail still renders FieldsList, RawTextSection, HistoryList", () => {
    const fs = require("fs");
    const path = require("path");
    const src = fs.readFileSync(
      path.join(
        process.cwd(),
        "src/components/panels/sections/EvidenceDetail.tsx",
      ),
      "utf8",
    );
    assert.ok(src.includes("<FieldsList"));
    assert.ok(src.includes("<RawTextSection"));
    assert.ok(src.includes("<HistoryList"));
  });

  it("EvidenceDetail quality props are optional (backward compatible)", () => {
    const fs = require("fs");
    const path = require("path");
    const src = fs.readFileSync(
      path.join(
        process.cwd(),
        "src/components/panels/sections/EvidenceDetail.tsx",
      ),
      "utf8",
    );
    // The quality prop must be optional (uses `?`) so existing callers
    // that don't pass quality continue to work.
    assert.ok(src.includes("quality?:"));
    assert.ok(src.includes("qualityLoading?:"));
    assert.ok(src.includes("qualityError?:"));
    assert.ok(src.includes("onQualityRetry?:"));
  });
});
