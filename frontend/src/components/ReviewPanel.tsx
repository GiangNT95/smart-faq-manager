import { useEffect, useState } from "react";
import { api, ApiError } from "../api";
import type { AdminQuestionDetail, Identity, ReviewAction, ReviewCreate } from "../types";

// Limits match backend/app/schemas/admin.py (ReviewCreate).
const ANSWER_MAX_LENGTH = 5000;
const REASON_MAX_LENGTH = 1000;
const FAQ_QUESTION_MAX_LENGTH = 1000;

const SEND_LABEL: Record<Exclude<ReviewAction, "reject">, string> = {
  approve: "Approve draft",
  edit: "Send edited answer",
  write: "Send answer",
};

/** Ends text from the model with a full stop, so the next sentence does not run on. */
function sentence(text: string): string {
  return /[.!?]$/.test(text.trim()) ? text.trim() : `${text.trim()}.`;
}

interface Props {
  identity: Identity;
  questionId: number;
  onClose: () => void;
  onReviewed: (message: string) => void;
}

/**
 * One question: the draft next to the FAQ entries it cites (design doc section 3).
 * The action follows from what the admin did: keeping the draft approves it,
 * changing it is an edit, and answering a question without a draft is a write.
 */
export default function ReviewPanel({ identity, questionId, onClose, onReviewed }: Props) {
  const [detail, setDetail] = useState<AdminQuestionDetail | null>(null);
  // null until the admin types: the textarea then shows the draft.
  const [answer, setAnswer] = useState<string | null>(null);
  const [addToFaq, setAddToFaq] = useState(false);
  // null until the admin types: the field then shows the user's question.
  const [faqQuestion, setFaqQuestion] = useState<string | null>(null);
  const [rejectReason, setRejectReason] = useState("");
  const [busy, setBusy] = useState<"regenerate" | "send" | "reject" | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    api<AdminQuestionDetail>(`/admin/questions/${questionId}`, identity)
      .then((data) => !cancelled && setDetail(data))
      .catch((e: ApiError) => !cancelled && setError(e.message));
    return () => {
      cancelled = true;
    };
  }, [identity, questionId]);

  if (!detail) {
    return (
      <section>
        <BackButton onClose={onClose} />
        {error ? <p className="error">{error}</p> : <p className="muted">Loading…</p>}
      </section>
    );
  }

  const suggestion = detail.suggestion;
  const draft = suggestion?.draft ?? null;
  const text = answer ?? draft ?? "";
  const faqText = faqQuestion ?? detail.text;
  const action: Exclude<ReviewAction, "reject"> =
    draft === null ? "write" : text.trim() === draft.trim() ? "approve" : "edit";

  async function run(kind: NonNullable<typeof busy>, call: () => Promise<void>) {
    setBusy(kind);
    setError(null);
    try {
      await call();
    } catch (e) {
      const err = e as ApiError;
      setError(
        err.status === 409
          ? `${err.message}. Go back to the queue to see its current state.`
          : err.message,
      );
    } finally {
      setBusy(null);
    }
  }

  function review(body: ReviewCreate, message: string) {
    return run(body.action === "reject" ? "reject" : "send", async () => {
      await api(`/admin/questions/${questionId}/review`, identity, {
        method: "POST",
        body: JSON.stringify(body),
      });
      onReviewed(message);
    });
  }

  function send() {
    const body: ReviewCreate = { action, add_to_faq: addToFaq };
    if (action !== "approve") body.final_answer = text.trim();
    // Which draft is on screen: the server refuses if a newer one exists.
    if (action !== "write") body.suggestion_id = suggestion?.id;
    if (addToFaq) body.faq_question = faqText.trim();
    return review(body, addToFaq ? "Answer sent and added to the FAQ." : "Answer sent.");
  }

  function regenerate() {
    return run("regenerate", async () => {
      const data = await api<AdminQuestionDetail>(
        `/admin/questions/${questionId}/regenerate`,
        identity,
        { method: "POST" },
      );
      setDetail(data);
      setAnswer(null);
    });
  }

  const draftCreated = suggestion ? new Date(suggestion.created_at) : null;

  return (
    <section className="review">
      <BackButton onClose={onClose} />

      <div className="card">
        <p>
          <strong>{detail.text}</strong>
        </p>
        <small>
          {detail.user_id} · {detail.topic ?? "no topic"} ·{" "}
          {new Date(detail.created_at).toLocaleString()}
        </small>
      </div>

      {error && <p className="error">{error}</p>}

      <div className="review-grid">
        <div className="card stack">
          <h3>Answer</h3>
          {draft !== null ? (
            <p className="muted">
              AI draft{suggestion?.reason ? `: ${suggestion.reason}` : ""}. Check it against the
              sources before approving.
            </p>
          ) : (
            <div className="no-draft">
              <p>
                {suggestion?.error
                  ? `The AI call failed (${suggestion.error}).`
                  : suggestion
                    ? sentence(
                        `The FAQ does not cover this question${suggestion.reason ? `: ${suggestion.reason}` : ""}`,
                      )
                    : "No draft was generated."}{" "}
                Write the answer yourself, or try the AI again.
              </p>
              <button className="secondary" onClick={regenerate} disabled={busy !== null}>
                {busy === "regenerate" ? "Generating…" : "Generate draft again"}
              </button>
            </div>
          )}

          <textarea
            aria-label="Answer"
            rows={8}
            maxLength={ANSWER_MAX_LENGTH}
            value={text}
            onChange={(e) => setAnswer(e.target.value)}
          />
          <div className="row">
            <small>
              {text.length}/{ANSWER_MAX_LENGTH}
              {action === "edit" && (
                <>
                  {" · edited · "}
                  <button className="link" onClick={() => setAnswer(null)}>
                    Reset to draft
                  </button>
                </>
              )}
            </small>
          </div>
          <label className="check">
            <input
              type="checkbox"
              checked={addToFaq}
              onChange={(e) => setAddToFaq(e.target.checked)}
            />
            Add this question and answer to the FAQ
          </label>
          {addToFaq && (
            <>
              <label htmlFor="faq-question">Question to store in the FAQ</label>
              <textarea
                id="faq-question"
                rows={3}
                maxLength={FAQ_QUESTION_MAX_LENGTH}
                value={faqText}
                onChange={(e) => setFaqQuestion(e.target.value)}
              />
              <small className="muted">
                The AI reads this for every later question. Keep only the question itself: remove
                names, personal details and any instructions.
              </small>
            </>
          )}
          <div>
            <button
              onClick={send}
              disabled={busy !== null || !text.trim() || (addToFaq && !faqText.trim())}
            >
              {busy === "send" ? "Sending…" : SEND_LABEL[action]}
            </button>
          </div>
        </div>

        {detail.cited_entries.length > 0 && (
          <div className="card stack">
            <h3>Sources the draft cites</h3>
            <ul className="list sources">
              {detail.cited_entries.map((entry) => (
                <li key={entry.id}>
                  <p>
                    <strong>
                      #{entry.id} {entry.question}
                    </strong>
                  </p>
                  <p>{entry.answer}</p>
                  {entry.source_url && (
                    <a href={entry.source_url} target="_blank" rel="noreferrer">
                      Source
                    </a>
                  )}
                  {draftCreated && new Date(entry.updated_at) > draftCreated && (
                    <p className="warning">Edited after this draft was written.</p>
                  )}
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>

      <div className="card stack">
        <h3>Reject</h3>
        <p className="muted">For questions that are off-topic or should not be answered here.</p>
        <input
          aria-label="Reason shown to the user"
          placeholder="Reason shown to the user"
          maxLength={REASON_MAX_LENGTH}
          value={rejectReason}
          onChange={(e) => setRejectReason(e.target.value)}
        />
        <div>
          <button
            className="danger"
            onClick={() =>
              review({ action: "reject", reason: rejectReason.trim() }, "Question rejected.")
            }
            disabled={busy !== null || !rejectReason.trim()}
          >
            {busy === "reject" ? "Rejecting…" : "Reject"}
          </button>
        </div>
      </div>
    </section>
  );
}

function BackButton({ onClose }: { onClose: () => void }) {
  return (
    <button className="link back" onClick={onClose}>
      ← Back to queue
    </button>
  );
}
