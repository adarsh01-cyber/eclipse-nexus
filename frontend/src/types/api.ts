/**
 * TypeScript types mirroring the backend Pydantic response schemas 1:1.
 *
 * Hand-written (no code generation) so the dependency surface stays
 * minimal. Every nullable field is `T | null`; every optional field is
 * `T | undefined`. We use `| null` consistently to match the wire
 * format — Pydantic serializes missing values as `null` for fields
 * declared `Optional[T]` with a `None` default.
 *
 * Source of truth: backend/app/schemas/*.py
 */

export interface Project {
  id: number;
  code: string;
  name: string;
  description: string | null;
  status: string;
  budget_allocation: number | null;
  created_at: string | null;
  updated_at: string | null;
}

export interface Owner {
  id: number;
  name: string;
  aadhaar_number: string | null;
  pan_number: string | null;
  phone: string | null;
  email: string | null;
  address: string | null;
  created_at: string | null;
  updated_at: string | null;
}

/** GeoJSON Polygon geometry as returned by the API. */
export interface GeoJSONPolygon {
  type: "Polygon";
  coordinates: number[][][];
}

export interface Parcel {
  id: number;
  parcel_id: string;
  project_id: number | null;
  owner_name: string | null;
  area_ha: number | null;
  /** GeoJSON Polygon dict on output; may be null for unlocated parcels. */
  geometry: GeoJSONPolygon | null;
  mutation_chain: string | null;
  encumbrance: string | null;
  litigation: string | null;
  award_amount: number | null;
  paid_amount: number | null;
  satellite_change_alert: boolean | null;
  risk_score: number | null;
  ai_explanation: string | null;
  statutory_recommendation: string | null;
  officer_action: string | null;
  created_at: string | null;
  updated_at: string | null;
}

export interface Mutation {
  id: number;
  parcel_id: number;
  mutation_date: string;
  mutation_type: string;
  from_owner: string | null;
  to_owner: string | null;
  document_ref: string | null;
  notes: string | null;
  created_at: string | null;
  updated_at: string | null;
}

export interface Encumbrance {
  id: number;
  parcel_id: number;
  encumbrance_type: string;
  description: string | null;
  amount: number | null;
  status: string;
  created_at: string | null;
  updated_at: string | null;
}

export interface LitigationCase {
  id: number;
  parcel_id: number;
  case_number: string;
  court_name: string | null;
  filed_date: string | null;
  status: string;
  summary: string | null;
  created_at: string | null;
  updated_at: string | null;
}

export interface Award {
  id: number;
  parcel_id: number;
  award_number: string;
  award_date: string;
  award_amount: number;
  authority: string | null;
  status: string;
  created_at: string | null;
  updated_at: string | null;
}

export interface Payment {
  id: number;
  award_id: number;
  payment_ref: string;
  payment_date: string;
  amount: number;
  payment_mode: string | null;
  status: string;
  created_at: string | null;
  updated_at: string | null;
}

export interface RiskAssessment {
  id: number;
  parcel_id: number;
  risk_score: number;
  risk_level: string | null;
  explanation: string | null;
  assessed_at: string | null;
  created_at: string | null;
  updated_at: string | null;
}

export interface Alert {
  id: number;
  parcel_id: number;
  alert_type: string;
  severity: string;
  description: string | null;
  triggered_at: string | null;
  acknowledged: boolean;
  created_at: string | null;
  updated_at: string | null;
}

export interface Document {
  id: number;
  parcel_id: number;
  document_type: string;
  file_ref: string;
  file_size: number | null;
  mime_type: string | null;
  uploaded_at: string | null;
  created_at: string | null;
  updated_at: string | null;
}

export interface OfficerAction {
  id: number;
  parcel_id: number;
  officer_name: string;
  officer_designation: string | null;
  action_type: string;
  action_details: string | null;
  action_date: string | null;
  created_at: string | null;
  updated_at: string | null;
}

export interface AuditLog {
  id: number;
  entity_type: string;
  entity_id: number;
  action: string;
  changes: string | null;
  actor: string | null;
  ip_address: string | null;
  created_at: string | null;
}

/** Error shape returned by FastAPI on 422 validation errors. */
export interface ApiValidationError {
  detail: Array<{
    loc: Array<string | number>;
    msg: string;
    type: string;
  }>;
}

/** Error shape returned by FastAPI on 404 / 409 / 400. */
export interface ApiError {
  detail: string;
}

/** Risk buckets used by the UI for coloring and grouping. */
export type RiskLevel = "low" | "medium" | "high" | "critical" | "unknown";

export function riskLevelFromScore(score: number | null | undefined): RiskLevel {
  if (score == null) return "unknown";
  if (score <= 29) return "low";
  if (score <= 59) return "medium";
  if (score <= 84) return "high";
  return "critical";
}

// ---------------------------------------------------------------------------
// Layer 3 GIS schemas — mirror backend/app/schemas/gis.py exactly.
// ---------------------------------------------------------------------------

/** GeoJSON Point geometry returned by the centroid endpoint. */
export interface GeoJSONPoint {
  type: "Point";
  coordinates: [number, number];
}

/** Response from `GET /api/v1/parcels/{parcel_id}/centroid`. */
export interface ParcelCentroid {
  parcel_id: string;
  /** GeoJSON Point, or null when the parcel has no geometry. */
  centroid: GeoJSONPoint | null;
}

/** One risk-bucket row inside `ParcelStats.risk_buckets`. */
export interface ParcelStatsBucket {
  count: number;
  area_ha: number | null;
}

/**
 * Response from `GET /api/v1/parcels/stats`.
 *
 * All values are computed server-side via SQL/PostGIS aggregation —
 * the frontend never loops over all parcels in JS to compute them.
 */
export interface ParcelStats {
  total_parcels: number;
  total_area_ha: number | null;
  acquisition_area_ha: number | null;
  paid_area_ha: number | null;
  risk_buckets: Record<RiskLevel, ParcelStatsBucket>;
  /** Echoes the bbox the stats were computed for, if any. */
  bbox: { west: number; south: number; east: number; north: number } | null;
  /** Echoes the project_id filter, if any. */
  project_id: number | null;
}

/** Bounding-box viewport filter passed to the parcels + stats endpoints. */
export interface Bbox {
  west: number;
  south: number;
  east: number;
  north: number;
}

// ---------------------------------------------------------------------------
// Layer 4 Risk Intelligence schemas — mirror backend response shapes.
// ---------------------------------------------------------------------------

/** A single rule evaluation finding (from the structured explanation JSON). */
export interface RiskFinding {
  dimension: string;
  rule_id: string;
  severity: string;
  points: number;
  description: string;
  evidence: Record<string, unknown>;
  missing_data: string[];
}

/** Per-dimension result (from the structured explanation JSON). */
export interface DimensionResult {
  score: number;
  weight: number;
  contribution: number;
  findings: RiskFinding[];
  confidence: number;
}

/** Response from POST /risk/assess and GET /risk/latest. */
export interface RiskAssessmentSnapshot {
  parcel_id: string;
  risk_assessment_id: number;
  overall_score: number;
  risk_level: string;
  confidence: number;
  dimensions: Record<string, DimensionResult>;
  assessed_at: string;
}

/** Per-dimension summary in the risk summary response. */
export interface RiskDimensionSummary {
  average_score: number;
  high_or_above_count: number;
}

/** Response from GET /risk/summary. */
export interface RiskSummary {
  total_parcels: number;
  total_assessed: number;
  unassessed_parcels: number;
  low: number;
  medium: number;
  high: number;
  critical: number;
  dimension_summaries: Record<string, RiskDimensionSummary>;
  active_alerts: number;
  active_alerts_by_severity: Record<string, number>;
  active_alerts_by_type: Record<string, number>;
  summary: string;
  bbox: Bbox | null;
  project_id: number | null;
}

// ---------------------------------------------------------------------------
// Layer 5 / Step 3 — Document Evidence schemas.
// Mirror backend/app/schemas/document_evidence.py +
// backend/app/intelligence/models.py (ExtractedField) exactly.
// ---------------------------------------------------------------------------

/**
 * A single extracted field with provenance.
 *
 * Mirrors backend `ExtractedField`:
 *   - `field_value` is `null` when the field was not found in the OCR text.
 *   - `source_text` is `null` when no regex match was made.
 *   - `page` is always `null` (per Step 2 contract: do not fabricate page numbers).
 */
export interface ExtractedField {
  field_name: string;
  field_value: string | boolean | number | null;
  confidence: number; // 0.0..1.0
  source_text: string | null;
  page: number | null;
}

/** Response from GET /documents/{id}/evidence/latest and POST /documents/{id}/evidence. */
export interface DocumentEvidence {
  id: number;
  document_id: number;
  parcel_id: number;
  /** Per-document 1-based version number. */
  version: number;
  document_type: string;
  extracted_text: string;
  /** Extracted fields keyed by field name (with provenance). */
  fields: Record<string, ExtractedField>;
  confidence: number; // 0.0..1.0
  validation_status: string; // valid / invalid / incomplete / uncertain
  validation_errors: string[];
  /** OCR provider used: mock / mock-fallback / pdf-text / tesseract / text-file / real-unavailable. */
  provider: string;
  /** Schema/algorithm version that produced this evidence. */
  extraction_version: string;
  extracted_at: string;
  created_at: string;
  updated_at: string;
}

/** Response from GET /documents/{id}/evidence (history). */
export interface DocumentEvidenceHistory {
  document_id: number;
  parcel_id: number;
  total: number;
  /** Highest version number, or null if no evidence exists. */
  latest_version: number | null;
  /** All evidence versions, oldest-first. */
  evidence: DocumentEvidence[];
}

/** One item in the parcel-evidence view: latest evidence per document. */
export interface ParcelEvidenceItem {
  parcel_id: number;
  document_id: number;
  document_type: string;
  file_ref: string;
  /** The highest-version evidence record for this document, or null if no evidence yet. */
  latest_evidence: DocumentEvidence | null;
}

/** Response from GET /parcels/{parcel_id}/evidence. */
export interface ParcelEvidence {
  parcel_id: number;
  total_documents: number;
  documents_with_evidence: number;
  documents: ParcelEvidenceItem[];
}

/**
 * Validation-status label mapping used by the UI.
 *
 * Per the Step 4 spec — NEVER reinterpret the meaning. "valid" means
 * the deterministic validator passed, NOT legal validity.
 */
export const EVIDENCE_VALIDATION_LABELS: Record<string, string> = {
  valid: "Validated",
  invalid: "Validation Issues",
  incomplete: "Incomplete",
  uncertain: "Uncertain",
};

/** Badge variant for each validation status — never color-only. */
export const EVIDENCE_VALIDATION_VARIANTS: Record<
  string,
  "neutral" | "low" | "medium" | "high" | "critical" | "info"
> = {
  valid: "low",
  invalid: "high",
  incomplete: "medium",
  uncertain: "neutral",
};

/** Human-readable label for each OCR provider. */
export const EVIDENCE_PROVIDER_LABELS: Record<string, string> = {
  mock: "Mock (deterministic)",
  "mock-fallback": "Mock fallback",
  "pdf-text": "PDF Text",
  tesseract: "Tesseract OCR",
  "text-file": "Text File",
  "real-unavailable": "Real OCR Unavailable",
};

// ---------------------------------------------------------------------------
// Layer 5 / Step 5 — Evidence Quality schemas.
// Mirror backend/app/intelligence/evidence_quality.py exactly.
// ---------------------------------------------------------------------------

/**
 * Per-dimension quality metrics for a single evidence record.
 *
 * Mirrors backend `EvidenceQualityDimensions`. All values are
 * deterministic — computed by the backend from the persisted evidence.
 * The frontend NEVER recomputes these.
 */
export interface EvidenceQualityDimensions {
  confidence: number; // 0.0..1.0
  validation: string; // valid / invalid / incomplete / uncertain
  field_completeness: number; // 0.0..1.0
  provenance_completeness: number; // 0.0..1.0
}

/**
 * The safe structured evidence contract.
 *
 * Mirrors backend `EvidenceQualitySnapshot`. Intended for FUTURE
 * RiskEngine consumption. Contains NO risk_score, NO risk_level,
 * NO risk_assessment_id, NO statutory_recommendation, NO alert info.
 *
 * This contract is EVIDENCE-ONLY.
 *
 * The frontend is a presentation layer — it does NOT recompute
 * quality_status, field_completeness, provenance_completeness, or
 * average_confidence. All values come from the backend Step 5 service.
 */
export interface EvidenceQualitySnapshot {
  evidence_id: number;
  document_id: number;
  parcel_id: number;
  version: number; // 1-based
  document_type: string;
  provider: string; // mock / mock-fallback / pdf-text / tesseract / text-file / real-unavailable
  extraction_version: string; // e.g. "5.3.0"
  quality: EvidenceQualityDimensions;
  quality_status: string; // high / medium / low / insufficient
  assessed_at: string; // ISO timestamp — when quality was calculated
  validation_errors: string[]; // informational, from the evidence row
}

/**
 * Parcel-level aggregate of evidence quality.
 *
 * Mirrors backend `ParcelEvidenceQualitySummary`. Aggregates the LATEST
 * evidence per document for a parcel. This is NOT a parcel risk score —
 * it is a document evidence quality aggregate.
 */
export interface ParcelEvidenceQualitySummary {
  parcel_id: number;
  total_documents: number;
  documents_with_evidence: number;
  documents_valid: number;
  documents_incomplete: number;
  documents_uncertain: number;
  documents_invalid: number;
  average_confidence: number; // 0.0..1.0
  /** Count of documents by quality_status: {high, medium, low, insufficient}. */
  quality_status_counts: Record<string, number>;
  /** One quality snapshot per document (only for documents with evidence). */
  documents: EvidenceQualitySnapshot[];
}

/**
 * Quality status → UI label mapping.
 *
 * Per the Step 6 spec: these labels are EVIDENCE QUALITY labels, NOT
 * risk labels. They must NEVER be called "Low Risk", "High Risk",
 * "Safe", "Dangerous", "Legally Valid", or "Legally Invalid".
 */
export const EVIDENCE_QUALITY_LABELS: Record<string, string> = {
  high: "High Evidence Quality",
  medium: "Medium Evidence Quality",
  low: "Low Evidence Quality",
  insufficient: "Insufficient Evidence Quality",
};

/**
 * Badge variant for each quality status.
 *
 * Quality tiers use distinct names from Layer 4 risk levels
 * (`low`/`medium`/`high`/`critical`) to prevent confusion:
 * - Layer 4 worst tier = `critical` (red)
 * - Layer 5 worst tier = `insufficient` (slate/neutral)
 *
 * Variants are deliberately different from the risk-badge variants
 * so the two systems remain visually distinct.
 */
export const EVIDENCE_QUALITY_VARIANTS: Record<
  string,
  "neutral" | "low" | "medium" | "high" | "critical" | "info"
> = {
  high: "low", // emerald — high quality is "good"
  medium: "medium", // amber
  low: "high", // orange
  insufficient: "neutral", // slate — not "critical" (that's a risk label)
};

/**
 * Non-legal explanatory tooltip text for the quality panel.
 *
 * Per Step 6 spec: small, non-legal, no excessive explanation.
 */
export const EVIDENCE_QUALITY_EXPLANATION =
  "Evidence quality measures extraction confidence, field completeness, " +
  "provenance completeness and deterministic validation status. It is " +
  "not a legal validity determination or risk score.";

// ---------------------------------------------------------------------------
// Layer 6 / Step 2 — Decision Intelligence schemas.
// Mirror backend/app/decision/models.py exactly.
// ---------------------------------------------------------------------------

/** Provenance for a single decision factor. */
export interface FactorProvenance {
  risk_dimension: string | null;
  risk_findings: string[];
  evidence_ids: number[];
  alert_ids: number[];
}

/** One factor contributing to the decision state. */
export interface DecisionFactor {
  factor_key: string;
  factor_label: string;
  classification: string; // blocking / review / informational
  status: string; // verified_clear / verified_risk / not_verified / insufficient_data
  risk_score: number | null;
  risk_level: string | null;
  findings_count: number;
  critical_findings: number;
  missing_data: string[];
  evidence_verified: boolean;
  evidence_quality: string | null;
  description: string;
  provenance: FactorProvenance;
}

/** A condition that blocks decision readiness. */
export interface BlockingCondition {
  condition: string;
  source: string;
  detail: string;
  risk_assessment_id: number | null;
  alert_id: number | null;
}

/** A condition that is not blocking but requires attention. */
export interface UnresolvedCondition {
  condition: string;
  source: string;
  detail: string;
  risk_assessment_id: number | null;
}

/** Safe reference to supporting evidence. */
export interface EvidenceReference {
  evidence_id: number;
  document_id: number;
  version: number;
  document_type: string;
  quality_status: string;
  confidence: number;
  eligible: boolean;
}

/** Reference to the latest RiskAssessment used. */
export interface RiskReference {
  risk_assessment_id: number;
  risk_score: number;
  risk_level: string;
  confidence: number;
  assessed_at: string;
}

/** Summary of active alerts. */
export interface AlertReference {
  active_alert_count: number;
  alert_types: string[];
  max_severity: string | null;
}

/** Summary of evidence coverage for the parcel. */
export interface EvidenceSummary {
  total_documents: number;
  documents_with_evidence: number;
  documents_with_eligible_evidence: number;
  average_confidence: number;
  quality_distribution: Record<string, number>;
}

/** Full provenance for the decision snapshot. */
export interface DecisionProvenance {
  risk_assessment_id: number | null;
  risk_assessment_assessed_at: string | null;
  evidence_ids_considered: number[];
  evidence_versions: Record<string, number>;
  alert_ids: number[];
  methodology_version: string;
  engine_version: string;
}

/**
 * The output of the Decision Intelligence Engine.
 *
 * Computed on-demand from authoritative upstream data.
 * Contains NO risk_score recalculation, NO legal conclusions,
 * NO raw OCR/PII. Safe for API responses + audit logs.
 */
export interface DecisionIntelligenceSnapshot {
  parcel_id: string;
  parcel_internal_id: number;
  generated_at: string;
  decision_state: string;
  decision_summary: string;
  decision_factors: DecisionFactor[];
  blocking_conditions: BlockingCondition[];
  unresolved_conditions: UnresolvedCondition[];
  supporting_evidence: EvidenceReference[];
  risk_reference: RiskReference | null;
  alert_reference: AlertReference;
  evidence_reference: EvidenceSummary;
  provenance: DecisionProvenance;
  data_completeness: number;
  methodology_version: string;
}

/** Decision state → UI label mapping. */
export const DECISION_STATE_LABELS: Record<string, string> = {
  BLOCKED: "Blocked",
  INSUFFICIENT_INFORMATION: "Insufficient Information",
  REVIEW_REQUIRED: "Review Required",
  READY_FOR_REVIEW: "Ready for Review",
};

/** Decision state → Badge variant. */
export const DECISION_STATE_VARIANTS: Record<
  string,
  "neutral" | "low" | "medium" | "high" | "critical" | "info"
> = {
  BLOCKED: "critical",
  INSUFFICIENT_INFORMATION: "neutral",
  REVIEW_REQUIRED: "medium",
  READY_FOR_REVIEW: "low",
};

/** Factor classification → UI label. */
export const DECISION_CLASSIFICATION_LABELS: Record<string, string> = {
  blocking: "Blocking",
  review: "Review Required",
  informational: "Informational",
};

/** Factor classification → Badge variant. */
export const DECISION_CLASSIFICATION_VARIANTS: Record<
  string,
  "neutral" | "low" | "medium" | "high" | "critical" | "info"
> = {
  blocking: "critical",
  review: "medium",
  informational: "low",
};

/** Factor status → UI label. */
export const DECISION_FACTOR_STATUS_LABELS: Record<string, string> = {
  verified_clear: "Verified Clear",
  verified_risk: "Verified Risk",
  not_verified: "Not Verified",
  insufficient_data: "Insufficient Data",
};

/**
 * Non-legal explanatory text for the Decision Intelligence panel.
 *
 * Per the architecture: the system provides decision SUPPORT, not
 * autonomous decisions.
 */
export const DECISION_INTELLIGENCE_EXPLANATION =
  "Decision Intelligence aggregates verified risk assessment, evidence " +
  "quality, and active alerts into a decision readiness summary. It is " +
  "decision support, not an autonomous or legal decision.";

// ---------------------------------------------------------------------------
// Layer 7 / Step 2 — Contextual Intelligence schemas.
// Mirror backend/app/intelligence_layer/models.py exactly.
// ---------------------------------------------------------------------------

export interface SignalProvenance {
  source_id: string;
  provider: string;
  source_reference: string | null;
  normalization_version: string;
  retrieved_at: string;
  observed_at: string | null;
}

export interface IntelligenceQuality {
  source_available: boolean;
  spatial_confidence: number;
  temporal_freshness: string; // CURRENT / RECENT / STALE / UNKNOWN
  data_completeness: number;
  provider_reliability: string;
}

export interface IntelligenceSignal {
  signal_id: string;
  parcel_id: string;
  source_id: string;
  signal_type: string;
  title: string;
  description: string;
  value: string | number | boolean | null;
  unit: string | null;
  severity: string; // info / advisory / caution
  status: string;
  observed_at: string | null;
  effective_at: string | null;
  retrieved_at: string;
  spatial_relation: string | null;
  distance_meters: number | null;
  source_reference: string | null;
  provenance: SignalProvenance;
  quality: IntelligenceQuality;
}

export interface IntelligenceSource {
  source_id: string;
  source_name: string;
  provider: string;
  data_category: string;
  coverage: string;
  license: string;
  access_method: string;
  update_frequency: string;
  authentication_required: boolean;
  free_tier_available: boolean;
  retrieved_at: string;
  source_reference: string | null;
}

export interface IntelligenceSummary {
  total_signals: number;
  by_category: Record<string, number>;
  by_severity: Record<string, number>;
}

export interface IntelligenceSnapshotProvenance {
  methodology_version: string;
  engine_version: string;
  sources_consulted: string[];
  normalization_version: string;
}

export interface IntelligenceSnapshot {
  parcel_id: string;
  generated_at: string;
  signals: IntelligenceSignal[];
  sources: IntelligenceSource[];
  summary: IntelligenceSummary;
  provenance: IntelligenceSnapshotProvenance;
  methodology_version: string;
}

// ---------------------------------------------------------------------------
// Layer 7 — UI label mappings
// ---------------------------------------------------------------------------

export const INTELLIGENCE_SEVERITY_LABELS: Record<string, string> = {
  info: "Informational",
  advisory: "Advisory",
  caution: "Caution",
};

export const INTELLIGENCE_SEVERITY_VARIANTS: Record<
  string,
  "neutral" | "low" | "medium" | "high" | "critical" | "info"
> = {
  info: "info",
  advisory: "medium",
  caution: "high",
};

export const INTELLIGENCE_FRESHNESS_LABELS: Record<string, string> = {
  CURRENT: "Current",
  RECENT: "Recent",
  STALE: "Stale",
  UNKNOWN: "Unknown",
};

export const INTELLIGENCE_FRESHNESS_VARIANTS: Record<
  string,
  "neutral" | "low" | "medium" | "high" | "critical" | "info"
> = {
  CURRENT: "low",
  RECENT: "info",
  STALE: "medium",
  UNKNOWN: "neutral",
};
