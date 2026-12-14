export interface Task {
  id: string;
  platform: string;
  site: string;
  locale: string;
  category: string;
  mode: string;
  data_source?: string;
  product_name: string | null;
  competitor_asins: string[];
  candidate_id?: string | null;
  candidate_title?: string | null;
  candidate_source?: string | null;
  status: string;
  current_node: string;
  content_revision: number;
  created_at: string;
  updated_at: string;
}

export interface GateInfo {
  code: string;
  status: string;
}

export interface TaskStateResponse {
  task_id: string;
  status: string;
  current_node: string;
  gate: GateInfo | null;
  next: string[];
  can_export: boolean;
  state: Record<string, any>;
}

export interface OpportunityCard {
  opportunity_id: string;
  product_id?: string | null;
  product_name: string;
  category: string;
  platform: string;
  site: string;
  score: Record<string, number>;
  price_band: string;
  estimated_margin: number;
  evidence_ids: string[];
  risks: string[];
  recommended_action: string;
}

export interface ProductBrief {
  brief_id: string;
  product_name: string;
  target_user: string;
  category: string;
  platform: string;
  target_market: string;
  target_locale: string;
  core_selling_point: string;
  secondary_points: string[];
  selling_point_basis?: string[];
  pain_points?: string[];
  cost_breakdown?: Record<string, number>;
  spec_table: Record<string, string>;
  target_price: number;
  break_even_price: number;
  target_margin: number;
  moq: number;
  lead_time_days: number;
  forbidden_words: string[];
  evidence_ids: string[];
}

export interface Claim {
  claim_id: string;
  field: string;
  text: string;
  evidence_ids: string[];
  status: string;
}

export interface LintIssue {
  code: string;
  level: string;
  field: string;
  message: string;
  rule_id?: string | null;
}

export interface ListingDraft {
  draft_id: string;
  task_id: string;
  content_revision: number;
  platform: string;
  locale: string;
  title: string;
  bullet_points: string[];
  description: string;
  search_terms: string;
  a_plus_outline: string[];
  claims: Claim[];
  lint_issues: LintIssue[];
  status: string;
}

export interface MaterialCandidate {
  material_id: string;
  asset_type: string;
  score: number;
  tags: string[];
}

export interface MaterialMatch {
  need_id: string;
  asset_type: string;
  material_id: string | null;
  rerank_score: number;
  status: string;
  candidates: MaterialCandidate[];
}

export interface ReviewIssue {
  issue_id: string;
  issue_type: string;
  level: string;
  target_field: string;
  target_need_id: string | null;
  responsible_node: string;
  message: string;
  suggestion: string;
  evidence_ids: string[];
  rule_id?: string | null;
  status: string;
}

export interface EvidenceItem {
  id: string;
  evidence_type: string;
  source_url: string | null;
  snapshot_date: string | null;
  locator: string | null;
  quote: string;
}

export interface RunEvent {
  id: number;
  node: string;
  event_type: string;
  status: string;
  input_summary?: string | null;
  output_summary: string | null;
  error: string | null;
  duration_ms: number | null;
  created_at: string;
}
