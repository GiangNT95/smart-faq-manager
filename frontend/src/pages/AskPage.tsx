import { useEffect, useState, type FormEvent } from "react";
import { api, ApiError } from "../api";
import type { Identity, Question } from "../types";

const QUESTION_MAX_LENGTH = 1000; // matches backend/app/schemas/questions.py

const STATUS_LABEL: Record<Question["status"], string> = {
  pending_review: "Waiting for review",
  answered: "Answered",
  rejected: "Rejected",
};

export default function AskPage({ identity }: { identity: Identity }) {
  const [text, setText] = useState("");
  const [questions, setQuestions] = useState<Question[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    let cancelled = false;
    api<Question[]>("/questions", identity)
      .then((data) => !cancelled && setQuestions(data))
      .catch((e: ApiError) => !cancelled && setError(e.message));
    return () => {
      cancelled = true;
    };
  }, [identity, reloadKey]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      await api<Question>("/questions", identity, {
        method: "POST",
        body: JSON.stringify({ text }),
      });
      setText("");
      setReloadKey((k) => k + 1);
    } catch (e) {
      setError((e as ApiError).message);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main>
      <form onSubmit={submit} className="card">
        <label htmlFor="question">Your question</label>
        <textarea
          id="question"
          value={text}
          maxLength={QUESTION_MAX_LENGTH}
          rows={4}
          onChange={(e) => setText(e.target.value)}
        />
        <div className="row">
          <small>
            {text.length}/{QUESTION_MAX_LENGTH}
          </small>
          <button type="submit" disabled={submitting || !text.trim()}>
            {submitting ? "Sending…" : "Ask"}
          </button>
        </div>
      </form>

      {error && <p className="error">{error}</p>}

      <h2>My questions</h2>
      {questions.length === 0 && <p className="muted">No questions yet.</p>}
      <ul className="list">
        {questions.map((q) => (
          <li key={q.id} className="card">
            <p>
              <strong>{q.text}</strong>
            </p>
            <span className={`status ${q.status}`}>{STATUS_LABEL[q.status]}</span>
            {q.answer && <p>{q.answer}</p>}
            {q.rejection_reason && <p className="muted">Reason: {q.rejection_reason}</p>}
          </li>
        ))}
      </ul>
    </main>
  );
}
