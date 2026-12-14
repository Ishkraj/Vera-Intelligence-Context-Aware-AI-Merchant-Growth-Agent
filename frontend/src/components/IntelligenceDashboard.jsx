import React, { useEffect, useState } from "react";
import { BarChart3, TrendingUp, Sparkles, FileText, CheckCircle2, AlertCircle } from "lucide-react";
import { api } from "../api";

function BenchmarkBar({ label, value, peerValue, unit = "", formatFn }) {
  const maxVal = Math.max(value || 0, peerValue || 0, 1);
  const vPct = Math.min(100, Math.round(((value || 0) / maxVal) * 100));
  const pPct = Math.min(100, Math.round(((peerValue || 0) / maxVal) * 100));
  const fmt = formatFn || ((v) => `${v}${unit}`);
  return (
    <div className="space-y-1.5">
      <div className="flex items-center justify-between text-xs">
        <span className="font-medium text-[#191524]">{label}</span>
        <span className="text-slate-600">
          <strong className="text-[#4217BC]">{fmt(value)}</strong> vs peer {fmt(peerValue)}
        </span>
      </div>
      <div className="space-y-1">
        <div className="h-2.5 bg-slate-100 rounded-full overflow-hidden">
          <div className="h-full bg-[#4217BC] rounded-full" style={{ width: `${vPct}%` }} />
        </div>
        <div className="h-1.5 bg-slate-100 rounded-full overflow-hidden">
          <div className="h-full bg-slate-400 rounded-full" style={{ width: `${pPct}%` }} />
        </div>
      </div>
    </div>
  );
}

export default function IntelligenceDashboard({ overview, selectedMerchantId, onMerchantChange }) {
  const [detail, setDetail] = useState(null);
  const [generatingId, setGeneratingId] = useState(null);
  const [latestDraft, setLatestDraft] = useState(null);

  useEffect(() => {
    if (!selectedMerchantId) return;
    api.merchantDetail(selectedMerchantId).then(setDetail).catch(() => {});
  }, [selectedMerchantId]);

  const handleGenerate = async (opp) => {
    setGeneratingId(opp.id);
    try {
      const res = await api.generateDraft(selectedMerchantId, opp.recommended_action_type, opp.title);
      setLatestDraft(res.draft);
      const updated = await api.merchantDetail(selectedMerchantId);
      setDetail(updated);
    } finally {
      setGeneratingId(null);
    }
  };

  const a = detail?.analytics;
  const m = detail?.merchant;

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 py-6 space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-[#191524]">Merchant Intelligence Dashboard</h1>
          <p className="text-xs text-slate-500">
            Deterministic performance diagnostics, peer benchmarks, and opportunity modeling from merchant context.
          </p>
        </div>
        <select
          value={selectedMerchantId}
          onChange={(e) => onMerchantChange(e.target.value)}
          className="rounded-xl border border-purple-200 px-3.5 py-2 text-xs bg-white font-medium focus:outline-none focus:border-[#4217BC]"
        >
          {(overview?.merchants || []).map((mer) => (
            <option key={mer.merchant_id} value={mer.merchant_id}>
              [{mer.category_slug}] {mer.name} ({mer.city})
            </option>
          ))}
        </select>
      </div>

      {a && m && (
        <>
          {/* KPI Row */}
          <div className="grid sm:grid-cols-2 lg:grid-cols-5 gap-4">
            <div className="bg-white rounded-2xl p-4 border border-purple-100 shadow-sm">
              <div className="text-xs text-slate-500">30d Profile Views</div>
              <div className="text-2xl font-bold text-[#191524] mt-1">{a.views_30d.toLocaleString()}</div>
              <div className="text-[11px] text-slate-500 mt-1">
                7d delta: {(a.views_delta_7d * 100).toFixed(0)}%
              </div>
            </div>
            <div className="bg-white rounded-2xl p-4 border border-purple-100 shadow-sm">
              <div className="text-xs text-slate-500">30d Calls</div>
              <div className="text-2xl font-bold text-[#191524] mt-1">{a.calls_30d}</div>
              <div className="text-[11px] text-slate-500 mt-1">
                7d delta: {(a.calls_delta_7d * 100).toFixed(0)}%
              </div>
            </div>
            <div className="bg-white rounded-2xl p-4 border border-purple-100 shadow-sm">
              <div className="text-xs text-slate-500">Click-Through Rate</div>
              <div className="text-2xl font-bold text-[#4217BC] mt-1">{(a.ctr * 100).toFixed(1)}%</div>
              <div className="text-[11px] text-slate-500 mt-1">
                Peer median: {(a.peer_avg_ctr * 100).toFixed(1)}%
              </div>
            </div>
            <div className="bg-white rounded-2xl p-4 border border-purple-100 shadow-sm">
              <div className="text-xs text-slate-500">Customer Retention</div>
              <div className="text-2xl font-bold text-[#191524] mt-1">
                {a.retention_pct != null ? `${a.retention_pct}%` : "N/A"}
              </div>
              <div className="text-[11px] text-slate-500 mt-1">
                {a.peer_retention_pct != null ? `Peer: ${a.peer_retention_pct}%` : "Category baseline"}
              </div>
            </div>
            <div className="bg-gradient-to-br from-[#4217BC] to-[#281080] text-white rounded-2xl p-4 shadow-sm">
              <div className="text-xs text-purple-200">Account Health Score</div>
              <div className="text-2xl font-bold mt-1">{a.health_score} / 100</div>
              <div className="text-[11px] text-purple-200 mt-1">
                {a.active_offers_count} active offer(s)
              </div>
            </div>
          </div>

          <div className="grid lg:grid-cols-12 gap-6">
            {/* Benchmarks + Review Themes */}
            <div className="lg:col-span-5 space-y-4">
              <div className="bg-white rounded-2xl p-5 border border-purple-100 shadow-sm space-y-4">
                <div className="flex items-center gap-2 font-semibold text-sm text-[#191524]">
                  <BarChart3 className="w-4 h-4 text-[#4217BC]" />
                  Performance vs Category Peer Benchmarks
                </div>
                <BenchmarkBar label="Monthly Profile Views" value={a.views_30d} peerValue={Math.round(a.peer_avg_views)} />
                <BenchmarkBar label="Monthly Inbound Calls" value={a.calls_30d} peerValue={Math.round(a.peer_avg_calls)} />
                <BenchmarkBar
                  label="Listing CTR"
                  value={a.ctr}
                  peerValue={a.peer_avg_ctr}
                  formatFn={(v) => `${(v * 100).toFixed(1)}%`}
                />
                <div className="flex items-center gap-4 text-[11px] text-slate-500 pt-1">
                  <span className="flex items-center gap-1.5">
                    <span className="w-3 h-2 rounded bg-[#4217BC]" /> Merchant
                  </span>
                  <span className="flex items-center gap-1.5">
                    <span className="w-3 h-2 rounded bg-slate-400" /> Peer Median
                  </span>
                </div>
              </div>

              <div className="bg-white rounded-2xl p-5 border border-purple-100 shadow-sm space-y-3">
                <div className="font-semibold text-sm text-[#191524]">Offers & Review Signals</div>
                <div className="flex flex-wrap gap-1.5">
                  {(m.offers || []).map((o) => (
                    <span
                      key={o.id}
                      className={`text-xs px-2.5 py-1 rounded-xl ${
                        o.status === "active"
                          ? "bg-[#F2ECFF] text-[#4217BC] font-medium"
                          : "bg-slate-100 text-slate-500 line-through"
                      }`}
                    >
                      {o.title}
                    </span>
                  ))}
                </div>
                {(m.review_themes || []).length > 0 && (
                  <div className="space-y-1.5 pt-2">
                    {m.review_themes.map((rt, i) => (
                      <div
                        key={i}
                        className={`p-2.5 rounded-xl text-xs flex items-center justify-between ${
                          rt.sentiment === "neg" ? "bg-rose-50 text-rose-800" : "bg-emerald-50 text-emerald-800"
                        }`}
                      >
                        <span>
                          <strong>{rt.theme.replace("_", " ")}</strong>
                          {rt.common_quote ? ` — "${rt.common_quote}"` : ""}
                        </span>
                        <span className="font-semibold">{rt.occurrences_30d}x</span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>

            {/* Growth Opportunities Identified by Vera */}
            <div className="lg:col-span-7 bg-white rounded-2xl p-5 border border-purple-100 shadow-sm space-y-4">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2 font-semibold text-sm text-[#191524]">
                  <TrendingUp className="w-4 h-4 text-[#ED1479]" />
                  Growth Opportunities Identified by Vera
                </div>
                <span className="text-[11px] text-slate-500">Hypothetical simulations (non-guaranteed)</span>
              </div>

              {a.opportunities.length === 0 ? (
                <div className="p-6 rounded-xl bg-emerald-50 text-emerald-800 text-xs flex items-center gap-2">
                  <CheckCircle2 className="w-4 h-4" />
                  This merchant is outperforming benchmarks with active offers and verified GBP!
                </div>
              ) : (
                <div className="space-y-3">
                  {a.opportunities.map((opp) => (
                    <div
                      key={opp.id}
                      className="p-4 rounded-2xl bg-[#F7F5FC] border border-purple-100 flex flex-col sm:flex-row sm:items-center justify-between gap-3"
                    >
                      <div className="space-y-1">
                        <div className="flex items-center gap-2">
                          <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-[#4217BC] text-white">
                            P{opp.priority}
                          </span>
                          <span className="font-semibold text-sm text-[#191524]">{opp.title}</span>
                        </div>
                        <div className="text-xs font-medium text-[#4217BC]">{opp.impact_estimate}</div>
                        <div className="text-[11px] text-slate-500">{opp.assumptions}</div>
                      </div>
                      <button
                        onClick={() => handleGenerate(opp)}
                        disabled={generatingId === opp.id}
                        className="shrink-0 px-3.5 py-2 rounded-xl bg-[#ED1479] hover:bg-[#d11069] text-white text-xs font-semibold inline-flex items-center gap-1.5"
                      >
                        <Sparkles className="w-3.5 h-3.5" />
                        {generatingId === opp.id ? "Drafting..." : "Generate Draft"}
                      </button>
                    </div>
                  ))}
                </div>
              )}

              {latestDraft && (
                <div className="p-4 rounded-2xl bg-[#F2ECFF] border border-purple-200 space-y-1.5">
                  <div className="flex items-center justify-between text-xs font-semibold text-[#4217BC]">
                    <span className="flex items-center gap-1.5">
                      <FileText className="w-4 h-4" />
                      {latestDraft.title}
                    </span>
                    <span>{latestDraft.status}</span>
                  </div>
                  <pre className="text-xs text-[#191524] whitespace-pre-wrap font-sans">{latestDraft.content}</pre>
                </div>
              )}
            </div>
          </div>
        </>
      )}
    </div>
  );
}
