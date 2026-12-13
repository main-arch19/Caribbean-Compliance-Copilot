"use client";
import { useState } from "react";

type Citation = {
  doc_id: string;
  title: string;
  page: number;
  url: string;
  local_url: string;
  quote: string;
};
type Resp = {
  answer: string;
  citations: Citation[];
  confidence: string;
  refused: boolean;
  suggestion?: string;
  latency_ms: number;
};

const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

// Example questions, one or more per source document, all known to retrieve a
// cited answer. Clicking one fills the box and submits it.
const EXAMPLES = [
  "What counts as valid consent to processing under the Data Protection Act?",
  "What does the eighth data protection standard say about sending personal data overseas?",
  "What registration particulars must a data controller provide to the Commissioner?",
  "How long does a data controller have to respond to a data subject's written request for access to their personal data?",
  "How often must a financial institution update customer information for an ongoing business relationship?",
  "How much does it cost to get a TRN and how long does it take?",
  "What do I need to query or pay my property tax online, and is there a charge?",
  "If I'm applying for a TRN from overseas, how must my supporting documents be certified?",
  "What must a company already registered submit when applying for a TRN?",
  "If I use my birth certificate and a photo as ID for a TRN, can I send someone else to submit my application?",
];

// Extra questions, also verified to retrieve a cited answer, used only as
// follow-up suggestions below an answer. Kept separate from EXAMPLES so the
// pre-answer chips stay curated while follow-ups draw from these.
const FOLLOWUP_POOL = [
  "Which personal data are treated as sensitive personal data under the Act?",
  "When must a suspicious transaction report be made?",
  "What must an institution do to identify the beneficial owner of a customer?",
  "What is a politically exposed person?",
  "How do I pay my taxes online?",
  "Can I check my property tax balance online?",
  "Is there a fee to apply for a TRN?",
  "What documents does an individual need to apply for a TRN?",
  "What can I do on the TAJ online portal?",
];

// Pick n random questions from the follow-up pool, never repeating the one
// just asked. New set each call, so the suggestions change on every answer.
function pickFollowups(asked: string, n = 5): string[] {
  const pool = FOLLOWUP_POOL.filter((q) => q !== asked);
  for (let i = pool.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [pool[i], pool[j]] = [pool[j], pool[i]];
  }
  return pool.slice(0, n);
}

export default function Home() {
  const [q, setQ] = useState("");
  const [res, setRes] = useState<Resp | null>(null);
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [followups, setFollowups] = useState<string[]>([]);

  async function run(question: string) {
    const text = question.trim();
    if (!text || loading) return;
    setLoading(true);
    setRes(null);
    setErr(null);
    setFollowups([]);
    try {
      const r = await fetch(`${API}/ask`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question: text }),
      });
      if (!r.ok) throw new Error(`Server returned ${r.status}`);
      const data: Resp = await r.json();
      setRes(data);
      if (!data.refused) setFollowups(pickFollowups(text));
    } catch {
      setErr(
        "Something went wrong. The server may be waking up after being idle — wait a few seconds and try again."
      );
    } finally {
      setLoading(false);
    }
  }

  async function ask(e: React.FormEvent) {
    e.preventDefault();
    run(q);
  }

  function pickExample(question: string) {
    setQ(question);
    run(question);
  }

  return (
    <main style={{ maxWidth: 760, margin: "40px auto", fontFamily: "system-ui", padding: 16 }}>
      <h1>Caribbean Compliance Copilot</h1>
      <p style={{ color: "#666" }}>
        Answers from Jamaican data-protection, BOJ, FSC and TAJ documents, with page citations.
      </p>
      <form onSubmit={ask} style={{ display: "flex", gap: 8 }}>
        <input
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder="Ask a compliance question"
          style={{ flex: 1, padding: 10, fontSize: 16 }}
        />
        <button disabled={loading} style={{ padding: "10px 16px" }}>
          {loading ? "Searching..." : "Ask"}
        </button>
      </form>

      {loading && (
        <p style={{ fontSize: 13, color: "#888", marginTop: 10 }}>
          Searching the documents… the first question can take a moment while the
          server wakes up.
        </p>
      )}

      {err && (
        <div
          style={{
            background: "#fde8e8",
            color: "#9b1c1c",
            padding: 12,
            borderRadius: 8,
            marginTop: 12,
            fontSize: 14,
          }}
        >
          {err}
        </div>
      )}

      {!res && !loading && (
        <section style={{ marginTop: 20 }}>
          <p style={{ fontSize: 13, color: "#888", marginBottom: 8 }}>
            Try one of these:
          </p>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
            {EXAMPLES.map((ex, i) => (
              <button
                key={i}
                type="button"
                onClick={() => pickExample(ex)}
                style={{
                  textAlign: "left",
                  background: "#f4f4f5",
                  border: "1px solid #e4e4e7",
                  borderRadius: 999,
                  padding: "8px 14px",
                  fontSize: 13,
                  color: "#333",
                  cursor: "pointer",
                  maxWidth: "100%",
                }}
              >
                {ex}
              </button>
            ))}
          </div>
        </section>
      )}

      {res && (
        <section style={{ marginTop: 24 }}>
          {res.refused ? (
            <div style={{ background: "#fff7e6", padding: 16, borderRadius: 8 }}>
              <strong>Not covered by the documents.</strong>
              <p>{res.suggestion}</p>
            </div>
          ) : (
            <>
              <p style={{ whiteSpace: "pre-wrap", lineHeight: 1.6 }}>{res.answer}</p>
              <p style={{ fontSize: 13, color: "#666" }}>
                Confidence: {res.confidence} · {res.latency_ms} ms
              </p>
              <h3>Sources</h3>
              {res.citations.map((c, i) => (
                <a
                  key={i}
                  href={c.url}
                  target="_blank"
                  rel="noreferrer"
                  style={{
                    display: "block",
                    border: "1px solid #ddd",
                    borderRadius: 8,
                    padding: 12,
                    marginBottom: 8,
                    color: "inherit",
                    textDecoration: "none",
                  }}
                >
                  <strong>{c.title}</strong> — page {c.page}
                  <div style={{ fontSize: 14, color: "#555", marginTop: 4 }}>“{c.quote}”</div>
                </a>
              ))}

              {followups.length > 0 && (
                <div style={{ marginTop: 20 }}>
                  <p style={{ fontSize: 13, color: "#888", marginBottom: 8 }}>
                    Ask a follow-up:
                  </p>
                  <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
                    {followups.map((ex, i) => (
                      <button
                        key={i}
                        type="button"
                        onClick={() => pickExample(ex)}
                        style={{
                          textAlign: "left",
                          background: "#f4f4f5",
                          border: "1px solid #e4e4e7",
                          borderRadius: 999,
                          padding: "8px 14px",
                          fontSize: 13,
                          color: "#333",
                          cursor: "pointer",
                          maxWidth: "100%",
                        }}
                      >
                        {ex}
                      </button>
                    ))}
                  </div>
                </div>
              )}
            </>
          )}
          <p style={{ fontSize: 12, color: "#999" }}>
            Summarises public documents. Not legal advice.
          </p>
        </section>
      )}
    </main>
  );
}
