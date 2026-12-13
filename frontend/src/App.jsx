import React, { useEffect, useState } from "react";
import { Bot, RefreshCw } from "lucide-react";
import ChatPanel from "./components/ChatPanel";
import EvidencePanel from "./components/EvidencePanel";

const INITIAL_MESSAGE = {
  role: "assistant",
  content:
    "Welcome to the Infinitology AI Sales Operations Agent.\n\n" +
    "Ask about overdue follow-ups, December 2026 target progress, specific opportunities (e.g. D-1011, D-1017), " +
    "customer searches, follow-up drafts, or propose a follow-up date change (which always requires your explicit approval).",
};

export default function App() {
  const [health, setHealth] = useState({
    default_reference_date: "2026-12-11",
    ai_mode: "demo",
    live_configured: false,
    llm_model: "gpt-4o-mini",
    record_count: 24,
  });
  const [referenceDate, setReferenceDate] = useState("2026-12-11");
  const [mode, setMode] = useState("demo");
  const [messages, setMessages] = useState([INITIAL_MESSAGE]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [evidence, setEvidence] = useState([]);
  const [playbookReferences, setPlaybookReferences] = useState([]);
  const [dataQualityFlags, setDataQualityFlags] = useState([]);
  const [pendingApproval, setPendingApproval] = useState(null);
  const [approvalSubmitting, setApprovalSubmitting] = useState(false);

  useEffect(() => {
    fetch("/api/health")
      .then((res) => (res.ok ? res.json() : Promise.reject(new Error("Backend unreachable"))))
      .then((data) => {
        setHealth(data);
        if (data.default_reference_date) setReferenceDate(data.default_reference_date);
        if (data.ai_mode === "live" && data.live_configured) setMode("live");
      })
      .catch(() => {
        setError("Cannot reach backend API at /api/health. Start FastAPI on port 8000.");
      });
  }, []);

  const handleSendMessage = async (text) => {
    setError("");
    const userMsg = { role: "user", content: text };
    const nextMessages = [...messages, userMsg];
    setMessages(nextMessages);
    setLoading(true);

    try {
      const historyPayload = nextMessages
        .slice(-8)
        .map((m) => ({ role: m.role, content: m.content }));

      const res = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          message: text,
          reference_date: referenceDate,
          mode,
          history: historyPayload,
        }),
      });

      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.detail || "Failed to process chat request.");
      }

      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: data.reply,
          simulated: data.simulated,
          referenceDate: data.reference_date,
          toolCalls: data.tool_calls || [],
        },
      ]);
      setEvidence(data.evidence || []);
      setPlaybookReferences(data.playbook_references || []);
      setDataQualityFlags(data.data_quality_flags || []);
      if (data.pending_approval) {
        setPendingApproval(data.pending_approval);
      }
    } catch (err) {
      setError(err.message || "Unexpected error communicating with backend.");
    } finally {
      setLoading(false);
    }
  };

  const handleApprovalDecision = async (approvalId, decision) => {
    setError("");
    setApprovalSubmitting(true);
    try {
      const res = await fetch("/api/approvals", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ approval_id: approvalId, decision }),
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.detail || "Failed to process approval decision.");
      }

      setPendingApproval(null);
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: data.message,
          simulated: mode === "demo",
          referenceDate,
          toolCalls: [
            {
              tool_name: "resolve_follow_up_approval",
              summary: `Decision: ${data.status}`,
            },
          ],
        },
      ]);
      if (data.updated_record) {
        setEvidence([data.updated_record]);
      }
      if (data.playbook_reference) {
        setPlaybookReferences([data.playbook_reference]);
      }
    } catch (err) {
      setError(err.message || "Approval request failed.");
    } finally {
      setApprovalSubmitting(false);
    }
  };

  const handleResetData = async () => {
    setError("");
    try {
      const res = await fetch("/api/reset", { method: "POST" });
      if (!res.ok) throw new Error("Failed to reset dataset.");
      setPendingApproval(null);
      setMessages([
        INITIAL_MESSAGE,
        {
          role: "assistant",
          content: "Dataset reset to original sales_records.csv state.",
          simulated: mode === "demo",
          referenceDate,
        },
      ]);
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <div className="app-shell">
      <header className="top-bar">
        <div className="brand">
          <div className="brand-icon">
            <Bot size={20} />
          </div>
          <div>
            <h1>Infinitology AI — Sales Operations Agent</h1>
            <p>
              {health.record_count} opportunities · INR · Grounded in Data Dictionary &amp; Sales Playbook
            </p>
          </div>
        </div>

        <div className="controls-bar">
          <label className="control-group">
            <span>Reference Date:</span>
            <input
              type="date"
              value={referenceDate}
              onChange={(e) => setReferenceDate(e.target.value)}
            />
          </label>

          <label className="control-group">
            <span>AI Mode:</span>
            <select
              value={mode}
              onChange={(e) => setMode(e.target.value)}
              title={
                health.live_configured
                  ? `Live LLM configured (${health.llm_model})`
                  : "Set LLM_API_KEY in backend/.env to enable Live LLM mode"
              }
            >
              <option value="demo">Demo Mode (Simulated AI)</option>
              <option value="live" disabled={!health.live_configured}>
                Live LLM ({health.live_configured ? health.llm_model : "API key not set"})
              </option>
            </select>
          </label>

          <span className={`mode-badge ${mode}`}>
            {mode === "demo" ? "Simulated AI · No API Key" : `Live LLM · ${health.llm_model}`}
          </span>

          <button type="button" className="btn-secondary" onClick={handleResetData}>
            <RefreshCw size={14} />
            Reset CSV
          </button>
        </div>
      </header>

      <main className="workspace-grid">
        <ChatPanel
          messages={messages}
          loading={loading}
          error={error}
          pendingApproval={pendingApproval}
          approvalSubmitting={approvalSubmitting}
          onSendMessage={handleSendMessage}
          onApprovalDecision={handleApprovalDecision}
          onDismissError={() => setError("")}
        />

        <EvidencePanel
          evidence={evidence}
          playbookReferences={playbookReferences}
          dataQualityFlags={dataQualityFlags}
        />
      </main>
    </div>
  );
}
