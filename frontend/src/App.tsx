import { useEffect, useState } from "react";
import { checkHealth } from "./api";
import AdminQueuePage from "./pages/AdminQueuePage";
import AskPage from "./pages/AskPage";
import KbPage from "./pages/KbPage";
import type { Identity, Role } from "./types";

const IDENTITY_KEY = "smart-faq-identity";

function loadIdentity(): Identity {
  try {
    const saved = localStorage.getItem(IDENTITY_KEY);
    if (saved) return JSON.parse(saved) as Identity;
  } catch {
    // Storage unavailable: fall back to the default identity.
  }
  return { userId: "user-1", role: "user" };
}

export default function App() {
  const [identity, setIdentity] = useState<Identity>(loadIdentity);
  const [adminTab, setAdminTab] = useState<"queue" | "kb">("queue");
  const [apiUp, setApiUp] = useState<boolean | null>(null);

  useEffect(() => {
    try {
      localStorage.setItem(IDENTITY_KEY, JSON.stringify(identity));
    } catch {
      // Not critical.
    }
  }, [identity]);

  useEffect(() => {
    checkHealth().then(setApiUp);
  }, []);

  return (
    <div className="app">
      <header>
        <h1>Smart FAQ Manager</h1>
        {/* Mock authentication: design doc section 2. */}
        <div className="identity">
          <label>
            User id
            <input
              value={identity.userId}
              onChange={(e) => setIdentity({ ...identity, userId: e.target.value })}
            />
          </label>
          <label>
            Role
            <select
              value={identity.role}
              onChange={(e) => setIdentity({ ...identity, role: e.target.value as Role })}
            >
              <option value="user">User</option>
              <option value="admin">Admin</option>
            </select>
          </label>
          <span className={`api ${apiUp ? "up" : "down"}`}>
            API {apiUp === null ? "…" : apiUp ? "ok" : "unreachable"}
          </span>
        </div>
      </header>

      <p className="demo-note">Demo data: answers are not an official TP source.</p>

      {identity.role === "user" ? (
        <AskPage identity={identity} />
      ) : (
        <>
          <nav>
            <button
              className={adminTab === "queue" ? "active" : ""}
              onClick={() => setAdminTab("queue")}
            >
              Review queue
            </button>
            <button className={adminTab === "kb" ? "active" : ""} onClick={() => setAdminTab("kb")}>
              Knowledge base
            </button>
          </nav>
          {adminTab === "queue" ? (
            <AdminQueuePage identity={identity} />
          ) : (
            <KbPage identity={identity} />
          )}
        </>
      )}
    </div>
  );
}
