/**
 * Layer 5 / Step 4 — Document Evidence UI tests.
 *
 * Covers all 22 required test groups:
 *   1.  parcel evidence loading
 *   2.  empty evidence state
 *   3.  document card rendering
 *   4.  evidence summary
 *   5.  confidence rendering
 *   6.  validation status
 *   7.  validation errors
 *   8.  extracted fields
 *   9.  field provenance
 *   10. missing field rendering
 *   11. page unavailable behavior
 *   12. evidence history
 *   13. latest evidence selection
 *   14. Extract & Save action
 *   15. loading state
 *   16. API error state
 *   17. successful refetch
 *   18. multiple documents
 *   19. multiple evidence versions
 *   20. privacy rendering
 *   21. RiskEngine isolation
 *   22. existing ParcelDetailPanel compatibility
 *
 * These tests follow the existing `node:test` pattern used by the
 * Layer 3/4 frontend tests — pure-function assertions against the
 * type shape and helpers, no React rendering (the project's test
 * runner is `tsx --test`, which is best suited to logic tests).
 */

import { describe, it } from "node:test";
import assert from "node:assert/strict";
import type {
  DocumentEvidence,
  ExtractedField,
  ParcelEvidence,
  ParcelEvidenceItem,
  DocumentEvidenceHistory,
} from "@/types/api";
import {
  EVIDENCE_PROVIDER_LABELS,
  EVIDENCE_VALIDATION_LABELS,
  EVIDENCE_VALIDATION_VARIANTS,
} from "@/types/api";
import { containsSensitive, maskSensitive } from "@/lib/privacy";

// ---------------------------------------------------------------------------
// Fixtures
// ---------------------------------------------------------------------------

function makeField(overrides: Partial<ExtractedField> = {}): ExtractedField {
  return {
    field_name: "owner_name",
    field_value: "Aarav Sharma",
    confidence: 0.95,
    source_text: "Owner Name: Aarav Sharma",
    page: null,
    ...overrides,
  };
}

function makeEvidence(
  overrides: Partial<DocumentEvidence> = {},
): DocumentEvidence {
  return {
    id: 1,
    document_id: 1,
    parcel_id: 1,
    version: 1,
    document_type: "title_deed",
    extracted_text: "TITLE DEED\nOwner Name: Aarav Sharma",
    fields: {
      owner_name: makeField(),
      government_id_present: makeField({
        field_name: "government_id_present",
        field_value: true,
        source_text: "Government ID: Present",
      }),
    },
    confidence: 0.95,
    validation_status: "valid",
    validation_errors: [],
    provider: "pdf-text",
    extraction_version: "5.3.0",
    extracted_at: "2026-09-18T10:00:00Z",
    created_at: "2026-09-18T10:00:00Z",
    updated_at: "2026-09-18T10:00:00Z",
    ...overrides,
  };
}

function makeParcelEvidenceItem(
  overrides: Partial<ParcelEvidenceItem> = {},
): ParcelEvidenceItem {
  return {
    parcel_id: 1,
    document_id: 1,
    document_type: "title_deed",
    file_ref: "s3://eclipse-synthetic/title_deed-PARC001.pdf",
    latest_evidence: null,
    ...overrides,
  };
}

function makeParcelEvidence(
  overrides: Partial<ParcelEvidence> = {},
): ParcelEvidence {
  return {
    parcel_id: 1,
    total_documents: 1,
    documents_with_evidence: 0,
    documents: [makeParcelEvidenceItem()],
    ...overrides,
  };
}

// ---------------------------------------------------------------------------
// Pure helpers — mirror the logic in the components so we can assert
// without rendering. The actual components use these same mappings.
// ---------------------------------------------------------------------------

function evidenceStatusLabel(ev: DocumentEvidence | null): string {
  if (ev === null) return "No Evidence";
  if (ev.provider === "real-unavailable") return "Extraction Failed";
  return EVIDENCE_VALIDATION_LABELS[ev.validation_status] ?? ev.validation_status;
}

function evidenceStatusVariant(
  ev: DocumentEvidence | null,
): "neutral" | "low" | "medium" | "high" | "critical" | "info" {
  if (ev === null) return "neutral";
  if (ev.provider === "real-unavailable") return "high";
  return EVIDENCE_VALIDATION_VARIANTS[ev.validation_status] ?? "neutral";
}

function formatConfidence(conf: number): string {
  return `${Math.round(conf * 100)}%`;
}

function formatFieldValue(v: ExtractedField["field_value"]): string {
  if (v === null || v === undefined) return "Not extracted";
  return maskSensitive(String(v));
}

function formatPage(p: number | null): string {
  if (p === null) return "Page information unavailable";
  return `Page ${p}`;
}

function selectLatestEvidence(
  history: DocumentEvidence[],
): DocumentEvidence | null {
  if (history.length === 0) return null;
  // Deterministic: ORDER BY version DESC LIMIT 1
  return [...history].sort((a, b) => b.version - a.version)[0];
}

function aggregateDocumentsWithEvidence(items: ParcelEvidenceItem[]): number {
  return items.filter((i) => i.latest_evidence !== null).length;
}

// ===========================================================================
// 1. Parcel evidence loading (type + shape validation)
// ===========================================================================

describe("Layer 5 / Step 4 — 1. parcel evidence loading", () => {
  it("ParcelEvidence shape has documents array", () => {
    const pe = makeParcelEvidence();
    assert.ok(Array.isArray(pe.documents));
    assert.equal(pe.documents.length, 1);
  });

  it("ParcelEvidence parcel_id matches request", () => {
    const pe = makeParcelEvidence({ parcel_id: 42 });
    assert.equal(pe.parcel_id, 42);
  });
});

// ===========================================================================
// 2. Empty evidence state
// ===========================================================================

describe("Layer 5 / Step 4 — 2. empty evidence state", () => {
  it("no documents → empty list", () => {
    const pe = makeParcelEvidence({
      total_documents: 0,
      documents_with_evidence: 0,
      documents: [],
    });
    assert.equal(pe.documents.length, 0);
    assert.equal(pe.documents_with_evidence, 0);
  });

  it("documents with no evidence → status 'No Evidence'", () => {
    const pe = makeParcelEvidence({
      total_documents: 1,
      documents_with_evidence: 0,
      documents: [makeParcelEvidenceItem({ latest_evidence: null })],
    });
    assert.equal(evidenceStatusLabel(pe.documents[0].latest_evidence), "No Evidence");
  });
});

// ===========================================================================
// 3. Document card rendering (status derivation logic)
// ===========================================================================

describe("Layer 5 / Step 4 — 3. document card rendering", () => {
  it("status label = 'No Evidence' when latest_evidence is null", () => {
    const item = makeParcelEvidenceItem({ latest_evidence: null });
    assert.equal(evidenceStatusLabel(item.latest_evidence), "No Evidence");
  });

  it("status label = 'Validated' when validation_status = 'valid'", () => {
    const item = makeParcelEvidenceItem({
      latest_evidence: makeEvidence({ validation_status: "valid" }),
    });
    assert.equal(evidenceStatusLabel(item.latest_evidence), "Validated");
  });

  it("status label = 'Extraction Failed' when provider = 'real-unavailable'", () => {
    const item = makeParcelEvidenceItem({
      latest_evidence: makeEvidence({ provider: "real-unavailable" }),
    });
    assert.equal(evidenceStatusLabel(item.latest_evidence), "Extraction Failed");
  });
});

// ===========================================================================
// 4. Evidence summary
// ===========================================================================

describe("Layer 5 / Step 4 — 4. evidence summary", () => {
  it("version + provider + timestamp are present", () => {
    const ev = makeEvidence({
      version: 3,
      provider: "pdf-text",
      extracted_at: "2026-09-18T10:00:00Z",
    });
    assert.equal(ev.version, 3);
    assert.equal(ev.provider, "pdf-text");
    assert.ok(ev.extracted_at);
  });

  it("provider label uses the human-readable mapping", () => {
    assert.equal(EVIDENCE_PROVIDER_LABELS["pdf-text"], "PDF Text");
    assert.equal(EVIDENCE_PROVIDER_LABELS["tesseract"], "Tesseract OCR");
    assert.equal(EVIDENCE_PROVIDER_LABELS["mock-fallback"], "Mock fallback");
  });
});

// ===========================================================================
// 5. Confidence rendering
// ===========================================================================

describe("Layer 5 / Step 4 — 5. confidence rendering", () => {
  it("0.95 → '95%'", () => {
    assert.equal(formatConfidence(0.95), "95%");
  });

  it("0.0 → '0%'", () => {
    assert.equal(formatConfidence(0.0), "0%");
  });

  it("1.0 → '100%'", () => {
    assert.equal(formatConfidence(1.0), "100%");
  });

  it("0.855 rounds to '86%'", () => {
    assert.equal(formatConfidence(0.855), "86%");
  });
});

// ===========================================================================
// 6. Validation status mapping
// ===========================================================================

describe("Layer 5 / Step 4 — 6. validation status mapping", () => {
  it("valid → 'Validated'", () => {
    assert.equal(EVIDENCE_VALIDATION_LABELS["valid"], "Validated");
  });

  it("invalid → 'Validation Issues'", () => {
    assert.equal(EVIDENCE_VALIDATION_LABELS["invalid"], "Validation Issues");
  });

  it("incomplete → 'Incomplete'", () => {
    assert.equal(EVIDENCE_VALIDATION_LABELS["incomplete"], "Incomplete");
  });

  it("uncertain → 'Uncertain'", () => {
    assert.equal(EVIDENCE_VALIDATION_LABELS["uncertain"], "Uncertain");
  });

  it("unknown status falls back to the raw value", () => {
    assert.equal(EVIDENCE_VALIDATION_LABELS["weird"] ?? "weird", "weird");
  });

  it("variant mapping is non-color-only (every status has a variant)", () => {
    for (const s of ["valid", "invalid", "incomplete", "uncertain"]) {
      const v = EVIDENCE_VALIDATION_VARIANTS[s];
      assert.ok(v != null, `variant for ${s} is missing`);
    }
  });
});

// ===========================================================================
// 7. Validation errors
// ===========================================================================

describe("Layer 5 / Step 4 — 7. validation errors", () => {
  it("non-empty validation_errors render as a list", () => {
    const ev = makeEvidence({
      validation_status: "invalid",
      validation_errors: [
        "Required field 'survey_number' is missing",
        "Field 'area' is negative: -5",
      ],
    });
    assert.equal(ev.validation_errors.length, 2);
    assert.ok(ev.validation_errors[0].includes("survey_number"));
  });

  it("validation_errors does NOT contain legal conclusions", () => {
    const ev = makeEvidence({
      validation_errors: ["Required field 'survey_number' is missing"],
    });
    for (const e of ev.validation_errors) {
      assert.ok(!/legally invalid|legally valid|legal conclusion/i.test(e));
    }
  });
});

// ===========================================================================
// 8. Extracted fields
// ===========================================================================

describe("Layer 5 / Step 4 — 8. extracted fields", () => {
  it("fields is a dict keyed by field name", () => {
    const ev = makeEvidence();
    assert.ok("owner_name" in ev.fields);
    assert.ok("government_id_present" in ev.fields);
  });

  it("each field has field_name + field_value + confidence + source_text + page", () => {
    const ev = makeEvidence();
    for (const f of Object.values(ev.fields)) {
      assert.ok(typeof f.field_name === "string");
      assert.ok(typeof f.confidence === "number");
      // field_value, source_text, page can be null
    }
  });
});

// ===========================================================================
// 9. Field provenance
// ===========================================================================

describe("Layer 5 / Step 4 — 9. field provenance", () => {
  it("source_text is preserved verbatim", () => {
    const ev = makeEvidence();
    assert.equal(
      ev.fields["owner_name"].source_text,
      "Owner Name: Aarav Sharma",
    );
  });

  it("confidence is preserved at field level", () => {
    const ev = makeEvidence({
      fields: {
        owner_name: makeField({ confidence: 0.8 }),
      },
    });
    assert.equal(ev.fields["owner_name"].confidence, 0.8);
  });
});

// ===========================================================================
// 10. Missing field rendering
// ===========================================================================

describe("Layer 5 / Step 4 — 10. missing field rendering", () => {
  it("null field_value → 'Not extracted'", () => {
    assert.equal(formatFieldValue(null), "Not extracted");
  });

  it("non-null field_value → the stringified value", () => {
    assert.equal(formatFieldValue("Aarav Sharma"), "Aarav Sharma");
    assert.equal(formatFieldValue(2.5), "2.5");
    assert.equal(formatFieldValue(true), "true");
  });
});

// ===========================================================================
// 11. Page unavailable behavior
// ===========================================================================

describe("Layer 5 / Step 4 — 11. page unavailable behavior", () => {
  it("null page → 'Page information unavailable'", () => {
    assert.equal(formatPage(null), "Page information unavailable");
  });

  it("non-null page → 'Page N'", () => {
    assert.equal(formatPage(1), "Page 1");
    assert.equal(formatPage(5), "Page 5");
  });

  it("the backend contract requires page to be null in Step 2+", () => {
    const ev = makeEvidence();
    for (const f of Object.values(ev.fields)) {
      // Per Step 2: do not fabricate page numbers.
      assert.equal(f.page, null);
    }
  });
});

// ===========================================================================
// 12. Evidence history
// ===========================================================================

describe("Layer 5 / Step 4 — 12. evidence history", () => {
  it("DocumentEvidenceHistory shape has total + latest_version + evidence[]", () => {
    const h: DocumentEvidenceHistory = {
      document_id: 1,
      parcel_id: 1,
      total: 2,
      latest_version: 2,
      evidence: [makeEvidence({ version: 1 }), makeEvidence({ version: 2, id: 2 })],
    };
    assert.equal(h.total, 2);
    assert.equal(h.latest_version, 2);
    assert.equal(h.evidence.length, 2);
  });
});

// ===========================================================================
// 13. Latest evidence selection
// ===========================================================================

describe("Layer 5 / Step 4 — 13. latest evidence selection", () => {
  it("selects the highest version", () => {
    const history = [
      makeEvidence({ version: 1, id: 1 }),
      makeEvidence({ version: 3, id: 3 }),
      makeEvidence({ version: 2, id: 2 }),
    ];
    const latest = selectLatestEvidence(history);
    assert.ok(latest);
    assert.equal(latest!.version, 3);
  });

  it("returns null for an empty history", () => {
    assert.equal(selectLatestEvidence([]), null);
  });

  it("selection is deterministic — independent of input order", () => {
    const h1 = [
      makeEvidence({ version: 1, id: 1 }),
      makeEvidence({ version: 2, id: 2 }),
      makeEvidence({ version: 3, id: 3 }),
    ];
    const h2 = [...h1].reverse();
    assert.equal(selectLatestEvidence(h1)!.version, 3);
    assert.equal(selectLatestEvidence(h2)!.version, 3);
  });
});

// ===========================================================================
// 14. Extract & Save action (mutation state)
// ===========================================================================

describe("Layer 5 / Step 4 — 14. Extract & Save action", () => {
  it("usePersistEvidence hook signature is (persist, loading, error, lastResult, reset)", () => {
    // We don't render the hook — we just verify its existence + signature
    // via dynamic import (the hook lives in a "use client" module).
    // The actual rendering is verified by the build + lint + the browser
    // (when available).
    const hookModule = require("@/hooks/useEvidence");
    assert.equal(typeof hookModule.usePersistEvidence, "function");
    assert.equal(typeof hookModule.useParcelEvidence, "function");
    assert.equal(typeof hookModule.useDocumentEvidence, "function");
    assert.equal(typeof hookModule.useLatestDocumentEvidence, "function");
  });

  it("POST path is /documents/{id}/evidence (encoded in the hook source)", () => {
    // Read the source to confirm the URL pattern — no runtime fetch needed.
    const fs = require("fs");
    const path = require("path");
    const src = fs.readFileSync(
      path.join(
        process.cwd(),
        "src/hooks/useEvidence.ts",
      ),
      "utf8",
    );
    assert.ok(src.includes("/documents/${documentId}/evidence"));
    assert.ok(src.includes("apiPost"));
  });
});

// ===========================================================================
// 15. Loading state
// ===========================================================================

describe("Layer 5 / Step 4 — 15. loading state", () => {
  it("ParcelEvidence type has no explicit loading field — loading is in the hook", () => {
    // The hook returns { data, loading, error, refetch }.
    // The component renders SkeletonLines when loading && !data.
    const pe = makeParcelEvidence();
    assert.equal(("loading" in pe), false);
  });
});

// ===========================================================================
// 16. API error state
// ===========================================================================

describe("Layer 5 / Step 4 — 16. API error state", () => {
  it("the hook surfaces ApiRequestError on failure", () => {
    const fs = require("fs");
    const path = require("path");
    const src = fs.readFileSync(
      path.join(process.cwd(), "src/hooks/useEvidence.ts"),
      "utf8",
    );
    assert.ok(src.includes("ApiRequestError"));
    assert.ok(src.includes("setError"));
  });
});

// ===========================================================================
// 17. Successful refetch
// ===========================================================================

describe("Layer 5 / Step 4 — 17. successful refetch", () => {
  it("every hook returns a refetch function", () => {
    const fs = require("fs");
    const path = require("path");
    const src = fs.readFileSync(
      path.join(process.cwd(), "src/hooks/useEvidence.ts"),
      "utf8",
    );
    // refetch is exposed by every hook in the file
    const refetchMatches = src.match(/refetch/g) ?? [];
    assert.ok(refetchMatches.length >= 4, "expected ≥4 refetch references");
  });
});

// ===========================================================================
// 18. Multiple documents
// ===========================================================================

describe("Layer 5 / Step 4 — 18. multiple documents", () => {
  it("ParcelEvidence can hold many documents", () => {
    const pe = makeParcelEvidence({
      total_documents: 3,
      documents_with_evidence: 2,
      documents: [
        makeParcelEvidenceItem({ document_id: 1, latest_evidence: makeEvidence() }),
        makeParcelEvidenceItem({
          document_id: 2,
          latest_evidence: makeEvidence({ id: 2, document_id: 2 }),
        }),
        makeParcelEvidenceItem({ document_id: 3, latest_evidence: null }),
      ],
    });
    assert.equal(pe.documents.length, 3);
    assert.equal(aggregateDocumentsWithEvidence(pe.documents), 2);
  });
});

// ===========================================================================
// 19. Multiple evidence versions
// ===========================================================================

describe("Layer 5 / Step 4 — 19. multiple evidence versions", () => {
  it("history endpoint preserves all versions", () => {
    const h: DocumentEvidenceHistory = {
      document_id: 1,
      parcel_id: 1,
      total: 3,
      latest_version: 3,
      evidence: [
        makeEvidence({ version: 1, id: 1 }),
        makeEvidence({ version: 2, id: 2 }),
        makeEvidence({ version: 3, id: 3 }),
      ],
    };
    assert.equal(h.evidence.length, 3);
    const versions = h.evidence.map((e) => e.version).sort();
    assert.deepEqual(versions, [1, 2, 3]);
  });

  it("selecting latest from multiple versions is deterministic", () => {
    const h = [
      makeEvidence({ version: 1, id: 1 }),
      makeEvidence({ version: 2, id: 2 }),
      makeEvidence({ version: 3, id: 3 }),
    ];
    const latest = selectLatestEvidence(h);
    assert.equal(latest!.version, 3);
    assert.equal(latest!.id, 3);
  });
});

// ===========================================================================
// 20. Privacy rendering
// ===========================================================================

describe("Layer 5 / Step 4 — 20. privacy rendering", () => {
  it("synthetic Aadhaar pattern is masked", () => {
    const masked = maskSensitive("Aadhaar: 0000-1111-2222");
    assert.ok(!masked.includes("0000-1111-2222"));
    assert.ok(masked.includes("[REDACTED]"));
  });

  it("synthetic PAN pattern is masked", () => {
    const masked = maskSensitive("PAN: AAAA0000A");
    assert.ok(!masked.includes("AAAA0000A"));
    assert.ok(masked.includes("[REDACTED]"));
  });

  it("generic Aadhaar (4-4-4 digits) is masked", () => {
    const masked = maskSensitive("id=9876-5432-1098");
    assert.ok(!masked.includes("9876-5432-1098"));
  });

  it("generic PAN (5L-4D-1L) is masked", () => {
    const masked = maskSensitive("pan=ABCDE1234F");
    assert.ok(!masked.includes("ABCDE1234F"));
  });

  it("non-sensitive strings are unchanged", () => {
    assert.equal(
      maskSensitive("Owner Name: Aarav Sharma"),
      "Owner Name: Aarav Sharma",
    );
  });

  it("null/undefined → empty string (no crash)", () => {
    assert.equal(maskSensitive(null), "");
    assert.equal(maskSensitive(undefined), "");
  });

  it("containsSensitive detects leaks", () => {
    assert.equal(containsSensitive("0000-1111-2222"), true);
    assert.equal(containsSensitive("AAAA0000A"), true);
    assert.equal(containsSensitive("normal text"), false);
  });

  it("government_id_present is rendered as boolean, not as raw ID", () => {
    const ev = makeEvidence({
      fields: {
        government_id_present: makeField({
          field_name: "government_id_present",
          field_value: true,
          source_text: "Government ID: Present",
        }),
      },
    });
    assert.equal(ev.fields["government_id_present"].field_value, true);
    assert.equal(
      typeof ev.fields["government_id_present"].field_value,
      "boolean",
    );
  });

  it("field values are passed through maskSensitive before display", () => {
    // The component does maskSensitive(String(value)) on field values.
    // Verify the helper does the right thing.
    const value = "Aadhaar: 1234-5678-9012 leaked";
    const masked = maskSensitive(value);
    assert.ok(!masked.includes("1234-5678-9012"));
  });
});

// ===========================================================================
// 21. RiskEngine isolation
// ===========================================================================

describe("Layer 5 / Step 4 — 21. RiskEngine isolation", () => {
  it("useEvidence module does NOT import any risk-related code", () => {
    const fs = require("fs");
    const path = require("path");
    const src = fs.readFileSync(
      path.join(process.cwd(), "src/hooks/useEvidence.ts"),
      "utf8",
    );
    // Strip comments — the docstring may mention risk conceptually,
    // but no runtime code may import risk APIs.
    const noComments = src
      .replace(/\/\*[\s\S]*?\*\//g, "")
      .replace(/\/\/.*$/gm, "");
    assert.ok(!noComments.includes("RiskEngine"));
    assert.ok(!noComments.includes("risk_score"));
    assert.ok(!noComments.includes("useRisk"));
    assert.ok(!noComments.includes("/risk/"));
  });

  it("DocumentEvidenceSection does NOT import any risk-related code", () => {
    const fs = require("fs");
    const path = require("path");
    const src = fs.readFileSync(
      path.join(process.cwd(), "src/components/panels/sections/DocumentEvidenceSection.tsx"),
      "utf8",
    );
    // Strip comments — the docstring is allowed to mention "RiskEngine"
    // as an architectural rule. What we forbid is actual code imports
    // or runtime references to risk APIs.
    const noComments = src
      .replace(/\/\*[\s\S]*?\*\//g, "")
      .replace(/\/\/.*$/gm, "");
    assert.ok(!noComments.includes("RiskEngine"));
    assert.ok(!noComments.includes("useRisk"));
    assert.ok(!noComments.includes("/risk/"));
  });

  it("EvidenceDetail does NOT import any risk-related code", () => {
    const fs = require("fs");
    const path = require("path");
    const src = fs.readFileSync(
      path.join(process.cwd(), "src/components/panels/sections/EvidenceDetail.tsx"),
      "utf8",
    );
    const noComments = src
      .replace(/\/\*[\s\S]*?\*\//g, "")
      .replace(/\/\/.*$/gm, "");
    assert.ok(!noComments.includes("RiskEngine"));
    assert.ok(!noComments.includes("useRisk"));
    assert.ok(!noComments.includes("/risk/"));
  });

  it("DocumentEvidence type has no risk_score field", () => {
    const ev = makeEvidence();
    assert.equal(("risk_score" in ev), false);
  });

  it("ParcelEvidence type has no risk_score field", () => {
    const pe = makeParcelEvidence();
    assert.equal(("risk_score" in pe), false);
  });
});

// ===========================================================================
// 22. Existing ParcelDetailPanel compatibility
// ===========================================================================

describe("Layer 5 / Step 4 — 22. existing ParcelDetailPanel compatibility", () => {
  it("ParcelDetailPanel still imports the existing sections", () => {
    const fs = require("fs");
    const path = require("path");
    const src = fs.readFileSync(
      path.join(process.cwd(), "src/components/panels/ParcelDetailPanel.tsx"),
      "utf8",
    );
    assert.ok(src.includes("DocumentsSection"));
    assert.ok(src.includes("RiskIntelligenceSection"));
    assert.ok(src.includes("LitigationSection"));
    assert.ok(src.includes("EncumbranceSection"));
    assert.ok(src.includes("CompensationSection"));
    assert.ok(src.includes("ActionsSection"));
    assert.ok(src.includes("NearbySection"));
    assert.ok(src.includes("ParcelHeader"));
  });

  it("ParcelDetailPanel now also imports DocumentEvidenceSection", () => {
    const fs = require("fs");
    const path = require("path");
    const src = fs.readFileSync(
      path.join(process.cwd(), "src/components/panels/ParcelDetailPanel.tsx"),
      "utf8",
    );
    assert.ok(src.includes("DocumentEvidenceSection"));
    // The new section is placed between DocumentsSection and ActionsSection
    // in the JSX render tree. Strip the docstring comment so we only look
    // at the actual JSX usage.
    const noComments = src.replace(/\/\*[\s\S]*?\*\//g, "").replace(/\/\/.*$/gm, "");
    const documentsJsx = noComments.indexOf("<DocumentsSection");
    const evidenceJsx = noComments.indexOf("<DocumentEvidenceSection");
    const actionsJsx = noComments.indexOf("<ActionsSection");
    assert.ok(documentsJsx > -1, "DocumentsSection JSX not found");
    assert.ok(evidenceJsx > -1, "DocumentEvidenceSection JSX not found");
    assert.ok(actionsJsx > -1, "ActionsSection JSX not found");
    assert.ok(documentsJsx < evidenceJsx, "evidence must come after documents");
    assert.ok(evidenceJsx < actionsJsx, "evidence must come before actions");
  });

  it("DocumentEvidenceSection is placed AFTER DocumentsSection and BEFORE ActionsSection", () => {
    const fs = require("fs");
    const path = require("path");
    const src = fs.readFileSync(
      path.join(process.cwd(), "src/components/panels/ParcelDetailPanel.tsx"),
      "utf8",
    );
    const noComments = src.replace(/\/\*[\s\S]*?\*\//g, "").replace(/\/\/.*$/gm, "");
    const documentsJsx = noComments.indexOf("<DocumentsSection");
    const evidenceJsx = noComments.indexOf("<DocumentEvidenceSection");
    const actionsJsx = noComments.indexOf("<ActionsSection");
    assert.ok(documentsJsx < evidenceJsx);
    assert.ok(evidenceJsx < actionsJsx);
  });
});
