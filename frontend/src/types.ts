// Mirrors backend/app/schemas. Keep them in sync.

export type Role = "user" | "admin";

export interface Identity {
  userId: string;
  role: Role;
}

export type QuestionStatus = "pending_review" | "answered" | "rejected";

export interface Question {
  id: number;
  text: string;
  status: QuestionStatus;
  answer: string | null;
  rejection_reason: string | null;
  created_at: string;
}

export interface KbEntry {
  id: number;
  question: string;
  answer: string;
  source_url: string | null;
  updated_at: string;
}

export interface Suggestion {
  id: number;
  draft: string | null;
  cited_entry_ids: number[];
  reason: string | null;
  model: string | null;
  error: string | null;
  created_at: string;
}

export interface AdminQuestionSummary {
  id: number;
  user_id: string;
  text: string;
  status: QuestionStatus;
  topic: string | null;
  has_draft: boolean;
  created_at: string;
}

export interface Review {
  admin_id: string;
  action: ReviewAction;
  final_answer: string | null;
  reason: string | null;
  created_at: string;
}

export interface AdminQuestionDetail extends AdminQuestionSummary {
  suggestion: Suggestion | null;
  cited_entries: KbEntry[];
  latest_review: Review | null;
}

export type ReviewAction = "approve" | "edit" | "write" | "reject";

export interface ReviewCreate {
  action: ReviewAction;
  final_answer?: string;
  reason?: string;
  suggestion_id?: number;
  add_to_faq?: boolean;
  faq_question?: string;
}

export interface Stats {
  queue_size: number;
  approved_without_edits_share: number | null;
  llm_errors_last_24h: number;
}
