import { useEffect, useState } from "react";
import { api, ApiError } from "../api";
import ReviewPanel from "../components/ReviewPanel";
import type { AdminQuestionSummary, Identity, Stats } from "../types";

/**
 * Review queue, oldest first, with the admin stats (design doc section 3).
 * The topic filter works on the loaded queue: it is small, and filtering here
 * means the list of topics comes from the same data.
 */
export default function AdminQueuePage({ identity }: { identity: Identity }) {
  const [items, setItems] = useState<AdminQuestionSummary[]>([]);
  const [stats, setStats] = useState<Stats | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [topic, setTopic] = useState("");
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    let cancelled = false;
    Promise.all([
      api<AdminQuestionSummary[]>("/admin/questions?status=pending_review", identity),
      api<Stats>("/admin/stats", identity),
    ])
      .then(([queue, latest]) => {
        if (cancelled) return;
        setItems(queue);
        setStats(latest);
        setError(null);
      })
      .catch((e: ApiError) => !cancelled && setError(e.message));
    return () => {
      cancelled = true;
    };
  }, [identity, reloadKey]);

  const topics = [...new Set(items.flatMap((q) => (q.topic ? [q.topic] : [])))].sort();
  // A topic with no questions left falls back to showing everything.
  const activeTopic = topics.includes(topic) ? topic : "";
  const visible = activeTopic ? items.filter((q) => q.topic === activeTopic) : items;

  function open(id: number) {
    setNotice(null);
    setSelectedId(id);
  }

  function close(message: string | null = null) {
    setNotice(message);
    setSelectedId(null);
    setReloadKey((k) => k + 1); // the question may have changed, e.g. after regenerate
  }

  return (
    <main>
      {stats && <StatsBar stats={stats} />}
      {notice && <p className="notice">{notice}</p>}

      {selectedId !== null ? (
        <ReviewPanel
          key={selectedId}
          identity={identity}
          questionId={selectedId}
          onClose={() => close()}
          onReviewed={close}
        />
      ) : (
        <>
          <div className="row">
            <h2>Review queue</h2>
            {topics.length > 0 && (
              <label className="filter">
                Topic
                <select value={activeTopic} onChange={(e) => setTopic(e.target.value)}>
                  <option value="">All</option>
                  {topics.map((t) => (
                    <option key={t} value={t}>
                      {t}
                    </option>
                  ))}
                </select>
              </label>
            )}
          </div>
          {error && <p className="error">{error}</p>}
          {!error && visible.length === 0 && <p className="muted">Nothing to review.</p>}
          <ul className="list">
            {visible.map((q) => (
              <li key={q.id}>
                <button className="card item" onClick={() => open(q.id)}>
                  <p>
                    <strong>{q.text}</strong>
                  </p>
                  <small>
                    {q.topic ?? "no topic"} ·{" "}
                    <span className={q.has_draft ? "" : "warning"}>
                      {q.has_draft ? "draft ready" : "no draft"}
                    </span>{" "}
                    · {q.user_id} · {new Date(q.created_at).toLocaleString()}
                  </small>
                </button>
              </li>
            ))}
          </ul>
        </>
      )}
    </main>
  );
}

function StatsBar({ stats }: { stats: Stats }) {
  const share = stats.approved_without_edits_share;
  return (
    <dl className="stats">
      <div className="card">
        <dt>Waiting for review</dt>
        <dd>{stats.queue_size}</dd>
      </div>
      <div className="card" title="Approved as is, out of reviewed questions that had a draft">
        <dt>Drafts approved without edits</dt>
        <dd>{share === null ? "–" : `${Math.round(share * 100)}%`}</dd>
      </div>
      <div className="card">
        <dt>AI errors, last 24 h</dt>
        <dd className={stats.llm_errors_last_24h > 0 ? "error" : ""}>
          {stats.llm_errors_last_24h}
        </dd>
      </div>
    </dl>
  );
}
