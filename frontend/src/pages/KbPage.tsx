import { useEffect, useState, type FormEvent } from "react";
import { api, ApiError } from "../api";
import type { Identity, KbEntry } from "../types";

// Limits match backend/app/schemas/kb.py (KbEntryIn).
const QUESTION_MAX_LENGTH = 1000;
const ANSWER_MAX_LENGTH = 5000;
const URL_MAX_LENGTH = 500;

type EntryInput = Pick<KbEntry, "question" | "answer" | "source_url">;

/**
 * FAQ management (design doc section 3, API: /admin/kb). Every active entry is
 * sent to the AI with each question, so changes apply from the next draft.
 * Archiving hides an entry; past drafts that cited it can still show it.
 */
export default function KbPage({ identity }: { identity: Identity }) {
  const [entries, setEntries] = useState<KbEntry[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  // Only one form is open at a time: a new entry, or the entry being edited.
  const [editing, setEditing] = useState<number | "new" | null>(null);
  const [search, setSearch] = useState("");

  useEffect(() => {
    let cancelled = false;
    api<KbEntry[]>("/admin/kb", identity)
      .then((data) => !cancelled && setEntries(data))
      .catch((e: ApiError) => !cancelled && setError(e.message))
      .finally(() => !cancelled && setLoading(false));
    return () => {
      cancelled = true;
    };
  }, [identity]);

  async function create(input: EntryInput) {
    const created = await api<KbEntry>("/admin/kb", identity, {
      method: "POST",
      body: JSON.stringify(input),
    });
    setEntries((list) => [...list, created]);
    setEditing(null);
  }

  async function update(id: number, input: EntryInput) {
    const updated = await api<KbEntry>(`/admin/kb/${id}`, identity, {
      method: "PUT",
      body: JSON.stringify(input),
    });
    setEntries((list) => list.map((e) => (e.id === id ? updated : e)));
    setEditing(null);
  }

  async function archive(entry: KbEntry) {
    if (!window.confirm(`Archive "${entry.question}"? The AI will stop using it.`)) return;
    setError(null);
    try {
      await api<void>(`/admin/kb/${entry.id}`, identity, { method: "DELETE" });
      setEntries((list) => list.filter((e) => e.id !== entry.id));
    } catch (e) {
      setError((e as ApiError).message);
    }
  }

  const query = search.trim().toLowerCase();
  const visible = query
    ? entries.filter((e) => `${e.question} ${e.answer}`.toLowerCase().includes(query))
    : entries;

  return (
    <main>
      <div className="row">
        <h2>Knowledge base</h2>
        <button onClick={() => setEditing("new")} disabled={editing === "new"}>
          New entry
        </button>
      </div>
      <p className="muted">
        The AI drafts answers only from these entries. Changes apply to the next draft; drafts
        already in the review queue are not updated.
      </p>

      {editing === "new" && (
        <EntryForm submitLabel="Add entry" onSubmit={create} onCancel={() => setEditing(null)} />
      )}

      {entries.length > 0 && (
        <input
          className="search"
          type="search"
          aria-label="Search entries"
          placeholder={`Search ${entries.length} entries`}
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
      )}

      {error && <p className="error">{error}</p>}
      {loading && <p className="muted">Loading…</p>}
      {!loading && !error && entries.length === 0 && (
        <p className="muted">No entries yet. Add one, or add answers to the FAQ while reviewing.</p>
      )}
      {query && visible.length === 0 && <p className="muted">No entries match.</p>}

      <ul className="list">
        {visible.map((entry) =>
          editing === entry.id ? (
            <li key={entry.id}>
              <EntryForm
                initial={entry}
                submitLabel="Save"
                onSubmit={(input) => update(entry.id, input)}
                onCancel={() => setEditing(null)}
              />
            </li>
          ) : (
            <li key={entry.id} className="card stack">
              <p>
                <strong>
                  #{entry.id} {entry.question}
                </strong>
              </p>
              <p className="pre-line">{entry.answer}</p>
              <small>
                {entry.source_url && (
                  <>
                    <a href={entry.source_url} target="_blank" rel="noreferrer">
                      Source
                    </a>
                    {" · "}
                  </>
                )}
                Updated {new Date(entry.updated_at).toLocaleString()}
              </small>
              <div className="actions">
                <button className="secondary" onClick={() => setEditing(entry.id)}>
                  Edit
                </button>
                <button className="link danger-link" onClick={() => archive(entry)}>
                  Archive
                </button>
              </div>
            </li>
          ),
        )}
      </ul>
    </main>
  );
}

interface EntryFormProps {
  initial?: EntryInput;
  submitLabel: string;
  onSubmit: (input: EntryInput) => Promise<void>;
  onCancel: () => void;
}

function EntryForm({ initial, submitLabel, onSubmit, onCancel }: EntryFormProps) {
  const [question, setQuestion] = useState(initial?.question ?? "");
  const [answer, setAnswer] = useState(initial?.answer ?? "");
  const [sourceUrl, setSourceUrl] = useState(initial?.source_url ?? "");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setSaving(true);
    setError(null);
    try {
      await onSubmit({
        question: question.trim(),
        answer: answer.trim(),
        source_url: sourceUrl.trim() || null,
      });
    } catch (e) {
      setError((e as ApiError).message);
      setSaving(false);
    }
  }

  return (
    <form className="card" onSubmit={submit}>
      <label>
        Question
        <textarea
          rows={2}
          required
          maxLength={QUESTION_MAX_LENGTH}
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
        />
      </label>
      <label>
        Answer
        <textarea
          rows={5}
          required
          maxLength={ANSWER_MAX_LENGTH}
          value={answer}
          onChange={(e) => setAnswer(e.target.value)}
        />
      </label>
      <label>
        Source URL (optional)
        <input
          type="url"
          maxLength={URL_MAX_LENGTH}
          value={sourceUrl}
          onChange={(e) => setSourceUrl(e.target.value)}
        />
      </label>
      {error && <p className="error">{error}</p>}
      <div className="actions">
        <button type="submit" disabled={saving || !question.trim() || !answer.trim()}>
          {saving ? "Saving…" : submitLabel}
        </button>
        <button type="button" className="secondary" onClick={onCancel} disabled={saving}>
          Cancel
        </button>
      </div>
    </form>
  );
}
