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

export default function Home() {
  const [q, setQ] = useState("");
  const [res, setRes] = useState<Resp | null>(null);
  const [loading, setLoading] = useState(false);

  async function ask(e: React.FormEvent) {
    e.preventDefault();
    if (!q.trim()) return;
    setLoading(true);
    setRes(null);
    const r = await fetch(`${API}/ask`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question: q }),
    });
    setRes(await r.json());
    setLoading(false);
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
                  href={`${API}${c.local_url}`}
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
