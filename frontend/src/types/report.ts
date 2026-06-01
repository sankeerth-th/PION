export type NumericValue = number | string | null;
export type MatchSource = "rule" | "gemma_assisted" | "manual_review";

export type ModelAnnotation = {
  match_source: MatchSource | string;
  model_decision: string | null;
  model_confidence: number | null;
  model_reason: string | null;
  risk_flags: string[];
  deterministic_veto_reason: string | null;
};

export type DocumentAnalysis = {
  page_count: number;
  pages: Array<{
    page: number;
    text_layer_detected: boolean;
    text_length: number;
    image_count: number;
    possible_scanned: boolean;
    tables_found: Record<string, number>;
    selected_strategy: string | null;
    strategy_scores: Array<Record<string, string | number | null>>;
    usable_row_count: number;
    math_pass_count: number;
    ocr_escalated: boolean;
    warnings: string[];
  }>;
  extractor_summaries: Array<{
    extractor: string;
    rows_found: number;
    tables_found: number;
    duration_ms: number;
    warnings: string[];
  }>;
  rejected_line_count: number;
  sample_rejected_lines: string[];
  rejected_reasons: string[];
  warnings: string[];
};

export type NormalizedRow = {
  id: string;
  job_id: string | null;
  document_type: "po" | "invoice";
  source: string;
  source_extractor: string | null;
  source_strategy: string | null;
  extraction_quality_score: number | null;
  line_number: string | null;
  item_number_raw: string | null;
  item_number: string | null;
  barcode_raw: string | null;
  barcode: string | null;
  sku_raw: string | null;
  sku: string | null;
  description_raw: string;
  description_norm: string;
  description: string;
  normalized_description: string;
  quantity_raw: string | null;
  quantity: NumericValue;
  unit_price_raw: string | null;
  unit_price: NumericValue;
  line_total_raw: string | null;
  line_total: NumericValue;
  calculated_line_total: NumericValue;
  unit_of_measure: string | null;
  case_pack: NumericValue;
  extraction_confidence: number;
  needs_review: boolean;
  warnings: string[];
  raw: Record<string, unknown>;
  raw_row_json: Record<string, unknown>;
};

export type TotalRow = {
  document_type: "po" | "invoice";
  kind: string;
  label: string;
  raw_value: string | null;
  amount: NumericValue;
  source_extractor: string;
  confidence: number;
  warnings: string[];
};

export type AdjustmentPolicy =
  | "keep_separate"
  | "allocate_all_by_quantity"
  | "allocate_all_by_line_total"
  | "allocate_group_by_quantity"
  | "allocate_group_by_line_total"
  | "manual_review";

export type AnalysisContext = {
  raw_notes: string | null;
  include_shipping_policy: AdjustmentPolicy;
  discount_policy: AdjustmentPolicy;
  tariff_policy: AdjustmentPolicy;
  product_group_keywords: string[];
  adjustment_type: "none" | "discount" | "shipping" | "freight" | "tariff" | "credit" | "missing_item" | "missing_quantity" | "other";
  adjustment_amount: NumericValue;
  adjustment_quantity: NumericValue;
  allocation_method: "none" | "by_quantity" | "by_line_total" | "by_unit" | "by_cost" | "manual_review";
  applies_to: "all_products" | "product_group" | "manual_review";
  user_flags: string[];
};

export type AdjustmentAllocation = {
  row_id: string;
  line: string | null;
  description: string;
  quantity: NumericValue;
  line_total: NumericValue;
  amount: NumericValue;
  effective_unit_delta: NumericValue;
  effective_unit_cost: NumericValue;
};

export type AdjustmentReview = {
  adjustment_id: string;
  adjustment_type: string;
  source: string;
  amount: NumericValue;
  quantity_adjustment: NumericValue;
  applies_to: string;
  matched_row_ids: string[];
  affected_descriptions: string[];
  allocation_method: string;
  total_allocated: NumericValue;
  per_row_allocations: AdjustmentAllocation[];
  status: "applied" | "manual_review" | "ignored" | "not_applicable";
  reason: string;
  warnings: string[];
};

export type BusinessAdjustmentsReview = {
  raw_notes: string | null;
  context: AnalysisContext;
  detected_charges: Array<{
    document_type: "po" | "invoice";
    kind: string;
    label: string;
    amount: NumericValue;
    source_extractor: string;
    warning: string | null;
  }>;
  items: AdjustmentReview[];
  warnings: string[];
};

export type ExactChange = ModelAnnotation & {
  po_line: string | null;
  invoice_line: string | null;
  item_key: string;
  description: string;
  current_po_quantity: NumericValue;
  invoice_quantity: NumericValue;
  current_po_unit_price: NumericValue;
  invoice_unit_price: NumericValue;
  current_po_line_total: NumericValue;
  invoice_line_total: NumericValue;
  difference: NumericValue;
  action_needed: string;
  confidence: string;
  confidence_score: number;
};

export type MissingItem = ModelAnnotation & {
  line: string | null;
  item_key: string;
  description: string;
  quantity: NumericValue;
  unit_price: NumericValue;
  line_total: NumericValue;
  action_needed: string;
  confidence: string;
  confidence_score: number;
};

export type NonMoneyDifference = ModelAnnotation & {
  po_line: string | null;
  invoice_line: string | null;
  item_key: string;
  po_description: string;
  invoice_description: string;
  note: string;
};

export type CorrectMatch = ModelAnnotation & {
  po_line: string | null;
  invoice_line: string | null;
  item_key: string;
  description: string;
  quantity: NumericValue;
  unit_price: NumericValue;
  line_total: NumericValue;
  confidence: string;
  confidence_score: number;
};

export type ProductGroupReview = ModelAnnotation & {
  family_key: string;
  po_line: string | null;
  po_description: string;
  invoice_lines: string[];
  invoice_descriptions: string[];
  po_quantity: NumericValue;
  invoice_quantity_sum: NumericValue;
  po_line_total: NumericValue;
  invoice_line_total_sum: NumericValue;
  difference: NumericValue;
  reason: string;
  suggested_action: string;
  confidence_score: number;
  po_row: NormalizedRow | null;
  invoice_rows: NormalizedRow[];
};

export type ManualReviewItem = ModelAnnotation & {
  po_line: string | null;
  invoice_line: string | null;
  item_key: string | null;
  description: string;
  reason: string;
  suggested_action: string;
  confidence_score: number | null;
  po_row: NormalizedRow | null;
  invoice_row: NormalizedRow | null;
};

export type DiscrepancyReport = {
  job_id: string;
  summary: {
    po_total: NumericValue;
    invoice_total: NumericValue;
    difference: NumericValue;
    po_total_source: "reported_total" | "line_sum" | "unavailable";
    invoice_total_source: "reported_total" | "line_sum" | "unavailable";
    po_reported_total: NumericValue;
    invoice_reported_total: NumericValue;
    reported_total_difference: NumericValue;
    po_line_sum: NumericValue;
    invoice_line_sum: NumericValue;
    po_line_sum_available: boolean;
    invoice_line_sum_available: boolean;
    matched_lines: number;
    mismatches: number;
    manual_review_count: number;
    main_reason: string;
  };
  correct_matches: CorrectMatch[];
  product_group_reviews: ProductGroupReview[];
  exact_po_changes_needed: ExactChange[];
  missing_on_po_present_on_invoice: MissingItem[];
  present_on_po_missing_on_invoice: MissingItem[];
  non_money_changing_differences: NonMoneyDifference[];
  needs_manual_review: ManualReviewItem[];
  business_adjustments_review: BusinessAdjustmentsReview;
  totals_charges_review: {
    po_line_sum: NumericValue;
    invoice_line_sum: NumericValue;
    po_reported_total: NumericValue;
    invoice_reported_total: NumericValue;
    line_sum_difference: NumericValue;
    reported_total_difference: NumericValue;
    items: Array<{
      document_type: "po" | "invoice";
      kind: string;
      label: string;
      amount: NumericValue;
      source_extractor: string;
      warning: string | null;
    }>;
    warnings: string[];
  };
  extraction_preview: {
    po_rows: NormalizedRow[];
    invoice_rows: NormalizedRow[];
    po_totals: TotalRow[];
    invoice_totals: TotalRow[];
    po_analysis: DocumentAnalysis | null;
    invoice_analysis: DocumentAnalysis | null;
  };
};

export type SavedAnalysis = {
  job_id: string;
  status: string;
  created_at: string;
  updated_at: string;
  po_total: NumericValue;
  invoice_total: NumericValue;
  difference: NumericValue;
  matched_lines: number;
  mismatches: number;
  manual_review_count: number;
  main_reason: string;
};

export type AnalyzeResponse = {
  job_id: string;
  status: string;
  report: DiscrepancyReport | null;
};

export type ModelSettings = {
  enabled?: boolean | null;
  use_local_model: boolean;
  use_extraction_repair: boolean;
  use_report_model_annotations: boolean;
  max_extraction_repair_rows: number;
  ollama_url?: string | null;
  ollama_base_url: string;
  selected_model?: string | null;
  ollama_model_name: string;
  recommended_model?: string;
  num_ctx: number;
  temperature: number;
  timeout_seconds: number;
  keep_alive?: string;
  max_prompt_chars?: number;
  max_rows_per_batch?: number;
  allow_remote_ollama?: boolean;
  model_source?: "ollama";
  strict_json_validation?: boolean;
};

export type OllamaModelInfo = {
  name: string;
  model: string | null;
  modified_at: string | null;
  size: number | null;
  digest: string | null;
  family: string | null;
  parameter_size: string | null;
  quantization_level: string | null;
  recommended: boolean;
  selected: boolean;
  likely_small_model: boolean;
  capability_unknown: boolean;
  details: Record<string, unknown>;
};

export type ModelStatus = {
  enabled: boolean;
  reachable: boolean;
  base_url: string;
  model_name: string;
  selected_model: string | null;
  recommended_model: string;
  selected_model_available: boolean;
  available_models: OllamaModelInfo[];
  model_loaded: boolean | null;
  error: string | null;
  last_tested_at: string;
  running_models: string[];
  warnings: string[];
  message: string;
};

export type PoVariationRequest = {
  query: string;
  match_mode: "strict" | "smart" | "broad";
  require_size_count_match: boolean;
  use_local_model_advisory: boolean;
};

export type PoVariation = {
  label: string;
  quantity: NumericValue;
  row_count: number;
  confidence: number;
  source: string;
};

export type PoVariationRow = {
  row_id: string;
  line_number: string | null;
  item_number: string | null;
  barcode: string | null;
  sku: string | null;
  description_raw: string;
  description_norm: string;
  detected_variation: string;
  quantity: NumericValue;
  unit_price: NumericValue;
  line_total: NumericValue;
  confidence: number;
  warnings: string[];
};

export type PoVariationResponse = {
  query: string;
  source_document: "po";
  match_mode: "strict" | "smart" | "broad";
  matched_count: number;
  total_quantity: NumericValue;
  total_line_total: NumericValue;
  detected_group: string;
  variations: PoVariation[];
  rows: PoVariationRow[];
  warnings: string[];
  model_advisory: Record<string, unknown> | null;
};
