import React, { useEffect, useRef, useState } from "react";
import { Loader2, Send } from "lucide-react";
import ApprovalDialog from "./ApprovalDialog";

const SUGGESTED_QUESTIONS = [
  "Which follow-ups are overdue?",
  "How is the team performing against December targets?",
  "Tell me about D-1011",
  "Check D-1017 and draft a follow-up",
  "Change follow-up date for D-1002 to 2026-12-18",
  "Show unassigned or missing-date opportunities",
];

export default function ChatPanel({
  messages,
  loading,
  error,
  pendingApproval,
  approvalSubmitting,
  onSendMessage,
  onApprovalDecision,
  onDismissError,
}) {
  const [input, setInput] = useState("");
  const endRef = useRef(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, loading, pendingApproval]);

  const handleSubmit = (e) => {
    e.preventDefault();
    const trimmed = input.trim();
    if (!trimmed || loading) return;
    setInput("");
    onSendMessage(trimmed);
  };

  return (
    <section className="panel" aria-label="Sales Operations Chat">
      <div className="panel-header">
        <h2>Sales Manager Assistant</h2>
        <span style={{ fontSize: "0.76rem", color: "#64748b" }}>
          All calculations verified in Python
        </span>
      </div>

      <div className="suggested-bar" aria-label="Suggested questions">
        {SUGGESTED_QUESTIONS.map((q) => (
          <button
            key={q}
            type="button"
            className="chip-btn"
            disabled={loading}
            onClick={() => onSendMessage(q)}
          >
            {q}
          </button>
        ))}
      </div>

      <div className="messages-list">
        {messages.map((msg, idx) => (
          <div key={idx} className={`msg-row ${msg.role}`}>
            <div className="msg-bubble">{msg.content}</div>
            {msg.role === "assistant" && (
              <div className="msg-meta">
                {msg.simulated !== undefined && (
                  <span>
                    {msg.simulated ? "Demo Mode (Simulated AI)" : "Live LLM"} · Ref:{" "}
                    {msg.referenceDate}
                  </span>
                )}
                {msg.toolCalls?.map((tc, tIdx) => (
                  <span key={tIdx} className="tool-pill" title={tc.summary}>
                    {tc.tool_name}
                  </span>
                ))}
              </div>
            )}
          </div>
        ))}

        {loading && (
          <div className="msg-row assistant">
            <div className="msg-bubble" style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <Loader2 size={16} className="spin" />
              Analyzing sales records and playbook rules...
            </div>
          </div>
        )}
        <div ref={endRef} />
      </div>

      {error && (
        <div className="error-banner" role="alert">
          <span>{error}</span>
          <button
            type="button"
            onClick={onDismissError}
            style={{
              background: "transparent",
              border: "none",
              color: "inherit",
              fontWeight: 700,
              cursor: "pointer",
            }}
          >
            Dismiss
          </button>
        </div>
      )}

      <ApprovalDialog
        approval={pendingApproval}
        submitting={approvalSubmitting}
        onDecision={onApprovalDecision}
      />

      <form className="chat-input-form" onSubmit={handleSubmit}>
        <input
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Ask about overdue follow-ups, December targets, record IDs (e.g. D-1011), or propose a date change..."
          disabled={loading}
        />
        <button type="submit" className="btn-primary" disabled={loading || !input.trim()}>
          <Send size={15} />
          Send
        </button>
      </form>
    </section>
  );
}
