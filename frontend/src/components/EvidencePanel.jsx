import React, { useState } from "react";
import { AlertTriangle, BookOpen, Database } from "lucide-react";

function formatInr(value) {
  if (value === null || value === undefined) return "N/A";
  return `INR ${Number(value).toLocaleString("en-IN")}`;
}

export default function EvidencePanel({
  evidence,
  playbookReferences,
  dataQualityFlags,
}) {
  const [activeTab, setActiveTab] = useState("evidence");

  return (
    <section className="panel" aria-label="Evidence and Playbook Inspector">
      <div className="panel-header">
        <h2>Evidence &amp; Playbook Inspector</h2>
        <span style={{ fontSize: "0.76rem", color: "#64748b" }}>
          Grounded in CSV &amp; Playbook
        </span>
      </div>

      <div className="tabs-row" role="tablist">
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === "evidence"}
          className={`tab-btn ${activeTab === "evidence" ? "active" : ""}`}
          onClick={() => setActiveTab("evidence")}
        >
          <Database size={13} style={{ verticalAlign: "middle", marginRight: 4 }} />
          Evidence ({evidence.length})
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === "playbook"}
          className={`tab-btn ${activeTab === "playbook" ? "active" : ""}`}
          onClick={() => setActiveTab("playbook")}
        >
          <BookOpen size={13} style={{ verticalAlign: "middle", marginRight: 4 }} />
          Playbook ({playbookReferences.length})
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === "flags"}
          className={`tab-btn ${activeTab === "flags" ? "active" : ""}`}
          onClick={() => setActiveTab("flags")}
        >
          <AlertTriangle size={13} style={{ verticalAlign: "middle", marginRight: 4 }} />
          Flags ({dataQualityFlags.length})
        </button>
      </div>

      <div className="inspector-body">
        {activeTab === "evidence" && (
          <>
            {evidence.length === 0 ? (
              <div className="empty-state">
                Ask a question to inspect supporting opportunity records or owner target calculations.
              </div>
            ) : (
              evidence.map((item, idx) => {
                if (item.owner_id && !item.record_id) {
                  return (
                    <div key={`${item.owner_id}-${idx}`} className="evidence-card">
                      <div className="evidence-card-top">
                        <span className="record-tag">
                          {item.owner_name} ({item.owner_id})
                        </span>
                        <span className="stage-pill">
                          {item.achievement_pct !== null ? `${item.achievement_pct}%` : "N/A"}
                        </span>
                      </div>
                      <div>
                        Team: {item.team || "N/A"} · Achieved: {formatInr(item.achieved_inr)} /{" "}
                        {formatInr(item.monthly_target_inr)}
                      </div>
                      <div style={{ color: "#64748b", marginTop: 4 }}>
                        Qualifying Won Deals:{" "}
                        {item.qualifying_won_records?.length
                          ? item.qualifying_won_records
                              .map((w) => `${w.record_id} (${formatInr(w.deal_value_inr)})`)
                              .join(", ")
                          : "None"}
                      </div>
                    </div>
                  );
                }

                return (
                  <div key={`${item.record_id || idx}`} className="evidence-card">
                    <div className="evidence-card-top">
                      <span className="record-tag">
                        {item.record_id} · {item.customer_name}
                      </span>
                      <span
                        className={`stage-pill ${item.days_overdue > 0 || item.is_overdue ? "overdue" : ""}`}
                      >
                        {item.deal_stage}
                        {item.days_overdue > 0 ? ` · ${item.days_overdue}d overdue` : ""}
                      </span>
                    </div>
                    <div>
                      Value: <strong>{formatInr(item.deal_value_inr)}</strong> · Owner:{" "}
                      {item.owner_name || "Unassigned"} · City: {item.city || "N/A"}
                    </div>
                    <div style={{ color: "#475569", marginTop: 2 }}>
                      Last interaction: {item.last_interaction_date || "N/A"} · Next follow-up:{" "}
                      <strong>{item.next_follow_up_date || "Blank (unknown)"}</strong>
                    </div>
                    {item.notes && (
                      <div
                        style={{
                          marginTop: 6,
                          paddingTop: 6,
                          borderTop: "1px dashed #cbd5e1",
                          color: "#475569",
                          fontSize: "0.78rem",
                        }}
                      >
                        Note (untrusted data): {item.notes}
                      </div>
                    )}
                  </div>
                );
              })
            )}
          </>
        )}

        {activeTab === "playbook" && (
          <>
            {playbookReferences.length === 0 ? (
              <div className="empty-state">
                Cited sections from <code>sales_playbook.txt</code> will appear here.
              </div>
            ) : (
              playbookReferences.map((sec) => (
                <div key={sec.section_id} className="playbook-card">
                  <h4>
                    Section {sec.section_id}: {sec.title}
                  </h4>
                  <p style={{ margin: 0, color: "#334155" }}>{sec.content}</p>
                </div>
              ))
            )}
          </>
        )}

        {activeTab === "flags" && (
          <>
            {dataQualityFlags.length === 0 ? (
              <div className="empty-state">
                No missing, conflicting, unassigned, or untrusted-instruction flags in the current view.
              </div>
            ) : (
              dataQualityFlags.map((flag, idx) => (
                <div key={`${flag.record_id}-${idx}`} className="flag-card">
                  <strong>
                    {flag.record_id} · {flag.issue_type.replaceAll("_", " ")}
                  </strong>
                  <div style={{ marginTop: 2 }}>{flag.description}</div>
                </div>
              ))
            )}
          </>
        )}
      </div>
    </section>
  );
}
