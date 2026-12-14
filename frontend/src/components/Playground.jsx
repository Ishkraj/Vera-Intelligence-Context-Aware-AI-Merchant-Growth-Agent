import React, { useEffect, useMemo, useState } from "react";
import {
  Send,
  RotateCcw,
  Sparkles,
  CheckCircle2,
  XCircle,
  Clock,
  ShieldCheck,
  AlertTriangle,
  FileText,
  UserCheck,
  Zap,
  RefreshCw,
} from "lucide-react";
import { api } from "../api";

export default function Playground({
  overview,
  selectedCategory,
  onCategoryChange,
  selectedMerchantId,
  onMerchantChange,
}) {
  const [merchantDetail, setMerchantDetail] = useState(null);
  const [selectedTriggerId, setSelectedTriggerId] = useState("");
  const [selectedCustomerId, setSelectedCustomerId] = useState("");
  const [languagePref, setLanguagePref] = useState("");
  const [conversation, setConversation] = useState(null);
  const [trace, setTrace] = useState(null);
  const [drafts, setDrafts] = useState([]);
  const [quickReplies, setQuickReplies] = useState([]);
  const [replyInput, setReplyInput] = useState("");
  const [lastBotState, setLastBotState] = useState("idle"); // idle | send | wait | end
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const categories = overview?.categories || [];
  const filteredMerchants = useMemo(() => {
    const all = overview?.merchants || [];
    return selectedCategory ? all.filter((m) => m.category_slug === selectedCategory) : all;
  }, [overview, selectedCategory]);

  // Keep selectedMerchantId aligned when category changes
  useEffect(() => {
    if (filteredMerchants.length > 0 && !filteredMerchants.some((m) => m.merchant_id === selectedMerchantId)) {
      onMerchantChange(filteredMerchants[0].merchant_id);
    }
  }, [filteredMerchants, selectedMerchantId, onMerchantChange]);

  // Load merchant detail
  useEffect(() => {
    if (!selectedMerchantId) return;
    let active = true;
    setError("");
    api
      .merchantDetail(selectedMerchantId)
      .then((data) => {
        if (!active) return;
        setMerchantDetail(data);
        setDrafts(data.drafts || []);
        const trigs = data.triggers || [];
        const firstTrig = trigs[0]?.id || "";
        setSelectedTriggerId(firstTrig);
        setSelectedCustomerId(trigs[0]?.customer_id || "");
        setConversation(null);
        setTrace(null);
        setLastBotState("idle");
        setQuickReplies([]);
      })
      .catch((e) => {
        if (active) setError(e.message);
      });
    return () => {
      active = false;
    };
  }, [selectedMerchantId]);

  // Sync customer when trigger changes
  useEffect(() => {
    const trig = (merchantDetail?.triggers || []).find((t) => t.id === selectedTriggerId);
    if (trig) {
      setSelectedCustomerId(trig.customer_id || "");
    }
  }, [selectedTriggerId, merchantDetail]);

  const handleGenerateProactive = async () => {
    if (!selectedMerchantId) return;
    setLoading(true);
    setError("");
    try {
      const res = await api.proactive({
        merchant_id: selectedMerchantId,
        trigger_id: selectedTriggerId || null,
        customer_id: selectedCustomerId || null,
        language_override: languagePref || null,
      });
      setConversation(res.conversation);
      setTrace(res.trace);
      setDrafts(res.drafts || []);
      setQuickReplies(res.quick_replies || []);
      setLastBotState("send");
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  };

  const handleSendReply = async (textOverride) => {
    const msgText = (textOverride ?? replyInput).trim();
    if (!msgText || !conversation) return;
    setLoading(true);
    setError("");
    if (!textOverride) setReplyInput("");
    try {
      const nextTurn = (conversation.turns?.length || 1) + 1;
      const fromRole = conversation.send_as === "merchant_on_behalf" ? "customer" : "merchant";
      const res = await api.reply({
        conversation_id: conversation.conversation_id,
        merchant_id: selectedMerchantId,
        customer_id: conversation.customer_id || null,
        from_role: fromRole,
        message: msgText,
        turn_number: nextTurn,
      });
      setConversation(res.conversation);
      if (res.trace) setTrace(res.trace);
      if (res.drafts) setDrafts(res.drafts);
      setLastBotState(res.reply?.action || "send");
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  };

  const handleDraftDecision = async (draftId, status) => {
    try {
      const res = await api.updateDraftStatus(draftId, status);
      setDrafts((prev) => prev.map((d) => (d.draft_id === draftId ? res.draft : d)));
    } catch (e) {
      setError(e.message);
    }
  };

  const handleReset = () => {
    setConversation(null);
    setTrace(null);
    setLastBotState("idle");
    setQuickReplies([]);
    setReplyInput("");
    setError("");
  };

  const merchant = merchantDetail?.merchant;
  const activeCustomer = (merchantDetail?.customers || []).find(
    (c) => c.customer_id === selectedCustomerId
  );

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 py-6 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-[#191524]">Interactive AI Playground</h1>
          <p className="text-xs text-slate-500">
            Test live 4-context composition, WhatsApp multi-turn memory, auto-reply detection, and inspect every backend decision.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={handleGenerateProactive}
            disabled={loading || !selectedMerchantId}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-[#ED1479] hover:bg-[#d11069] disabled:opacity-50 text-white text-xs font-semibold shadow-sm transition-colors"
          >
            <Zap className="w-3.5 h-3.5" />
            {loading ? "Composing..." : "Generate Proactive Message"}
          </button>
          <button
            onClick={handleReset}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl bg-white border border-purple-200 hover:bg-purple-50 text-xs font-medium text-[#191524]"
          >
            <RotateCcw className="w-3.5 h-3.5" />
            Reset Chat
          </button>
        </div>
      </div>

      {error && (
        <div className="p-3 rounded-xl bg-red-50 border border-red-200 text-red-700 text-xs flex items-center gap-2">
          <AlertTriangle className="w-4 h-4 shrink-0" />
          {error}
        </div>
      )}

      {/* 3-Panel Interface */}
      <div className="grid lg:grid-cols-12 gap-4 items-start">
        {/* LEFT PANEL — Merchant Context */}
        <div className="lg:col-span-3 bg-white rounded-2xl border border-purple-100 shadow-sm p-4 space-y-4">
          <div className="flex items-center justify-between border-b border-purple-50 pb-2.5">
            <h2 className="font-semibold text-sm text-[#191524]">1. Merchant Context</h2>
            <span className="text-[11px] font-medium px-2 py-0.5 rounded-full bg-[#F2ECFF] text-[#4217BC]">
              v{merchantDetail?.merchant_version || 1}
            </span>
          </div>

          <div className="space-y-3">
            <div>
              <label className="block text-[11px] font-medium text-slate-500 mb-1">Category</label>
              <select
                value={selectedCategory}
                onChange={(e) => onCategoryChange(e.target.value)}
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs bg-white focus:outline-none focus:border-[#4217BC]"
              >
                {categories.map((c) => (
                  <option key={c.slug} value={c.slug}>
                    {c.display_name} ({c.tone})
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-[11px] font-medium text-slate-500 mb-1">
                Merchant ({filteredMerchants.length})
              </label>
              <select
                value={selectedMerchantId}
                onChange={(e) => onMerchantChange(e.target.value)}
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs bg-white focus:outline-none focus:border-[#4217BC]"
              >
                {filteredMerchants.map((m) => (
                  <option key={m.merchant_id} value={m.merchant_id}>
                    {m.name} — {m.locality}, {m.city}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-[11px] font-medium text-slate-500 mb-1">Trigger</label>
              <select
                value={selectedTriggerId}
                onChange={(e) => setSelectedTriggerId(e.target.value)}
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs bg-white focus:outline-none focus:border-[#4217BC]"
              >
                {(merchantDetail?.triggers || []).length === 0 ? (
                  <option value="">curious_ask_due (auto-fallback)</option>
                ) : (
                  (merchantDetail?.triggers || []).map((t) => (
                    <option key={t.id} value={t.id}>
                      {t.kind} ({t.scope}, urg {t.urgency})
                    </option>
                  ))
                )}
              </select>
            </div>

            <div>
              <label className="block text-[11px] font-medium text-slate-500 mb-1">
                Preferred Language
              </label>
              <select
                value={languagePref}
                onChange={(e) => setLanguagePref(e.target.value)}
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs bg-white focus:outline-none focus:border-[#4217BC]"
              >
                <option value="">Auto (from merchant/customer)</option>
                <option value="en">English</option>
                <option value="hi-en mix">Hinglish (hi-en mix)</option>
              </select>
            </div>
          </div>

          {merchant && (
            <div className="space-y-3 pt-2 border-t border-purple-50 text-xs">
              <div className="bg-[#F7F5FC] rounded-xl p-3 space-y-1.5">
                <div className="font-semibold text-[#191524] flex items-center justify-between">
                  <span>30d Performance</span>
                  <span
                    className={`text-[10px] px-2 py-0.5 rounded-full ${
                      merchant.identity?.verified
                        ? "bg-emerald-100 text-emerald-700"
                        : "bg-amber-100 text-amber-700"
                    }`}
                  >
                    {merchant.identity?.verified ? "GBP Verified" : "Unverified"}
                  </span>
                </div>
                <div className="grid grid-cols-3 gap-2 pt-1">
                  <div>
                    <div className="text-[10px] text-slate-500">Views</div>
                    <div className="font-bold">{merchant.performance?.views?.toLocaleString()}</div>
                  </div>
                  <div>
                    <div className="text-[10px] text-slate-500">Calls</div>
                    <div className="font-bold">{merchant.performance?.calls}</div>
                  </div>
                  <div>
                    <div className="text-[10px] text-slate-500">CTR</div>
                    <div className="font-bold">
                      {((merchant.performance?.ctr || 0) * 100).toFixed(1)}%
                    </div>
                  </div>
                </div>
              </div>

              <div>
                <div className="text-[11px] font-medium text-slate-500 mb-1">Existing Offers</div>
                {(merchant.offers || []).length === 0 ? (
                  <div className="text-[11px] text-slate-400 italic">No active offers configured</div>
                ) : (
                  <div className="flex flex-wrap gap-1">
                    {merchant.offers.map((o) => (
                      <span
                        key={o.id}
                        className={`text-[11px] px-2 py-0.5 rounded-lg ${
                          o.status === "active"
                            ? "bg-purple-50 text-[#4217BC] border border-purple-200"
                            : "bg-slate-100 text-slate-500 line-through"
                        }`}
                      >
                        {o.title}
                      </span>
                    ))}
                  </div>
                )}
              </div>

              {activeCustomer && (
                <div className="bg-purple-50/70 border border-purple-100 rounded-xl p-3 space-y-1">
                  <div className="font-semibold text-[#4217BC] flex items-center gap-1">
                    <UserCheck className="w-3.5 h-3.5" />
                    Customer: {activeCustomer.identity?.name}
                  </div>
                  <div className="text-[11px] text-slate-600">
                    State: <span className="font-medium">{activeCustomer.state}</span> • Lang:{" "}
                    {activeCustomer.identity?.language_pref}
                  </div>
                  <div className="text-[11px] text-slate-600">
                    Consent:{" "}
                    {activeCustomer.preferences?.reminder_opt_in
                      ? (activeCustomer.consent?.scope || []).join(", ")
                      : "Opted Out"}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>

        {/* CENTER PANEL — Vera Conversation */}
        <div className="lg:col-span-5 bg-white rounded-2xl border border-purple-100 shadow-sm flex flex-col min-h-[600px]">
          <div className="px-4 py-3 border-b border-purple-100 flex items-center justify-between bg-gradient-to-r from-[#4217BC] to-[#281080] text-white rounded-t-2xl">
            <div className="flex items-center gap-2.5">
              <div className="w-8 h-8 rounded-full bg-white/20 flex items-center justify-center">
                <Sparkles className="w-4 h-4" />
              </div>
              <div>
                <div className="text-sm font-semibold">
                  {conversation?.send_as === "merchant_on_behalf"
                    ? `${merchant?.identity?.name || "Merchant"} (via Vera)`
                    : "Vera Growth Assistant"}
                </div>
                <div className="text-[11px] text-purple-200">
                  {merchant ? `${merchant.identity?.name} • WhatsApp Session` : "Select a merchant"}
                </div>
              </div>
            </div>
            <span
              className={`text-[11px] font-semibold px-2.5 py-0.5 rounded-full uppercase ${
                lastBotState === "end"
                  ? "bg-rose-500/30 text-white"
                  : lastBotState === "wait"
                  ? "bg-amber-400/30 text-white"
                  : "bg-emerald-400/25 text-white"
              }`}
            >
              {lastBotState}
            </span>
          </div>

          {/* Chat Thread */}
          <div className="flex-1 p-4 space-y-3 overflow-y-auto bg-[#F7F5FC]/70 max-h-[430px]">
            {!conversation ? (
              <div className="h-full flex flex-col items-center justify-center text-center py-12 px-4 space-y-3">
                <div className="w-12 h-12 rounded-2xl bg-[#F2ECFF] text-[#4217BC] flex items-center justify-center">
                  <Sparkles className="w-6 h-6" />
                </div>
                <div className="text-sm font-semibold text-[#191524]">
                  Ready to Compose Grounded Outreach
                </div>
                <p className="text-xs text-slate-500 max-w-sm">
                  Click <strong>Generate Proactive Message</strong> above to trigger Vera's 4-context composition engine, then reply as the merchant or customer.
                </p>
              </div>
            ) : (
              conversation.turns.map((turn, idx) => {
                const isBot = turn.role === "vera" || turn.role === "merchant_on_behalf";
                return (
                  <div key={idx} className={`flex ${isBot ? "justify-start" : "justify-end"}`}>
                    <div
                      className={`max-w-[85%] rounded-2xl px-4 py-2.5 text-xs leading-relaxed shadow-sm whitespace-pre-wrap ${
                        isBot
                          ? "bg-white text-[#191524] border border-purple-100 rounded-tl-sm"
                          : "bg-[#4217BC] text-white rounded-tr-sm"
                      }`}
                    >
                      <div className="text-[10px] opacity-70 mb-1 font-medium">
                        {isBot
                          ? turn.role === "merchant_on_behalf"
                            ? "Sent on behalf of Merchant"
                            : "Vera"
                          : turn.role === "customer"
                          ? "Customer"
                          : "Merchant"}
                      </div>
                      {turn.body}
                    </div>
                  </div>
                );
              })
            )}

            {lastBotState === "wait" && (
              <div className="flex justify-center">
                <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-amber-50 border border-amber-200 text-amber-800 text-[11px] font-medium">
                  <Clock className="w-3.5 h-3.5" />
                  Bot entered WAIT state (avoiding wasted turns)
                </span>
              </div>
            )}
            {lastBotState === "end" && (
              <div className="flex justify-center">
                <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-rose-50 border border-rose-200 text-rose-700 text-[11px] font-medium">
                  <XCircle className="w-3.5 h-3.5" />
                  Conversation ended & suppressed cleanly
                </span>
              </div>
            )}
          </div>

          {/* Action Drafts Ledger Display */}
          {drafts.length > 0 && (
            <div className="px-4 py-2.5 bg-[#F2ECFF]/60 border-t border-purple-100 space-y-2 max-h-40 overflow-y-auto">
              <div className="text-[11px] font-semibold text-[#4217BC] flex items-center gap-1">
                <FileText className="w-3.5 h-3.5" />
                Action Draft Ledger ({drafts.length})
              </div>
              {drafts.slice(-2).map((d) => (
                <div key={d.draft_id} className="bg-white rounded-xl p-2.5 border border-purple-100 text-[11px] space-y-1.5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-[#191524] truncate">{d.title}</span>
                    <span
                      className={`px-2 py-0.5 rounded-full text-[10px] font-semibold ${
                        d.status === "approved"
                          ? "bg-emerald-100 text-emerald-700"
                          : d.status === "rejected"
                          ? "bg-rose-100 text-rose-700"
                          : "bg-amber-100 text-amber-700"
                      }`}
                    >
                      {d.status}
                    </span>
                  </div>
                  <div className="text-slate-600 line-clamp-2 whitespace-pre-wrap">{d.content}</div>
                  {d.status === "awaiting_approval" && (
                    <div className="flex items-center gap-1.5 pt-0.5">
                      <button
                        onClick={() => handleDraftDecision(d.draft_id, "approved")}
                        className="px-2 py-0.5 rounded-lg bg-emerald-600 text-white text-[10px] font-medium hover:bg-emerald-700"
                      >
                        Approve Draft
                      </button>
                      <button
                        onClick={() => handleDraftDecision(d.draft_id, "postponed")}
                        className="px-2 py-0.5 rounded-lg bg-slate-200 text-slate-700 text-[10px] font-medium hover:bg-slate-300"
                      >
                        Postpone
                      </button>
                      <button
                        onClick={() => handleDraftDecision(d.draft_id, "rejected")}
                        className="px-2 py-0.5 rounded-lg bg-rose-100 text-rose-700 text-[10px] font-medium hover:bg-rose-200"
                      >
                        Reject
                      </button>
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}

          {/* Quick Replies + Input */}
          <div className="p-3 border-t border-purple-100 space-y-2 bg-white rounded-b-2xl">
            {quickReplies.length > 0 && lastBotState !== "end" && (
              <div className="flex flex-wrap gap-1.5">
                {quickReplies.map((qr) => (
                  <button
                    key={qr}
                    onClick={() => handleSendReply(qr)}
                    disabled={loading}
                    className="text-[11px] px-2.5 py-1 rounded-full bg-[#F2ECFF] hover:bg-purple-200/70 text-[#4217BC] font-medium transition-colors"
                  >
                    {qr}
                  </button>
                ))}
              </div>
            )}

            <form
              onSubmit={(e) => {
                e.preventDefault();
                handleSendReply();
              }}
              className="flex gap-2"
            >
              <input
                type="text"
                value={replyInput}
                onChange={(e) => setReplyInput(e.target.value)}
                disabled={!conversation || loading || lastBotState === "end"}
                placeholder={
                  lastBotState === "end"
                    ? "Conversation closed"
                    : conversation
                    ? "Type merchant/customer reply..."
                    : "Generate proactive message first..."
                }
                className="flex-1 rounded-xl border border-slate-200 px-3 py-2 text-xs focus:outline-none focus:border-[#4217BC] disabled:bg-slate-50"
              />
              <button
                type="submit"
                disabled={!conversation || !replyInput.trim() || loading || lastBotState === "end"}
                className="px-4 py-2 rounded-xl bg-[#ED1479] hover:bg-[#d11069] disabled:opacity-40 text-white text-xs font-semibold inline-flex items-center gap-1"
              >
                <Send className="w-3.5 h-3.5" />
                Send
              </button>
            </form>
          </div>
        </div>

        {/* RIGHT PANEL — AI Decision Inspector */}
        <div className="lg:col-span-4 bg-white rounded-2xl border border-purple-100 shadow-sm p-4 space-y-4">
          <div className="flex items-center justify-between border-b border-purple-50 pb-2.5">
            <h2 className="font-semibold text-sm text-[#191524]">3. AI Decision Inspector</h2>
            {trace && (
              <span className="text-[11px] font-medium px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700">
                {trace.latency_ms} ms
              </span>
            )}
          </div>

          {!trace ? (
            <div className="py-12 text-center text-xs text-slate-400">
              Decision metadata, evidence provenance, grounding validation, and strategy rationale will appear here.
            </div>
          ) : (
            <div className="space-y-3 text-xs">
              {/* Why Vera Chose This Action */}
              <div className="p-3 rounded-xl bg-gradient-to-br from-[#F2ECFF] to-purple-50 border border-purple-200 space-y-1">
                <div className="font-semibold text-[#4217BC] flex items-center gap-1.5">
                  <Sparkles className="w-3.5 h-3.5" />
                  Why Vera Chose This Action
                </div>
                <p className="text-[11px] text-[#191524] leading-relaxed">
                  {trace.why_vera_chose_this}
                </p>
              </div>

              {/* Metadata Grid */}
              <div className="grid grid-cols-2 gap-2">
                <div className="p-2.5 rounded-xl bg-[#F7F5FC]">
                  <div className="text-[10px] text-slate-500">Selected Trigger</div>
                  <div className="font-semibold truncate">{trace.trigger_kind || "direct_reply"}</div>
                </div>
                <div className="p-2.5 rounded-xl bg-[#F7F5FC]">
                  <div className="text-[10px] text-slate-500">Priority Score</div>
                  <div className="font-semibold">{trace.priority_score ?? "—"}</div>
                </div>
                <div className="p-2.5 rounded-xl bg-[#F7F5FC]">
                  <div className="text-[10px] text-slate-500">Detected Intent</div>
                  <div className="font-semibold">{trace.detected_intent || "proactive_open"}</div>
                </div>
                <div className="p-2.5 rounded-xl bg-[#F7F5FC]">
                  <div className="text-[10px] text-slate-500">Conversation State</div>
                  <div className="font-semibold">{trace.conversation_state}</div>
                </div>
                <div className="p-2.5 rounded-xl bg-[#F7F5FC]">
                  <div className="text-[10px] text-slate-500">Strategy</div>
                  <div className="font-semibold truncate">{trace.engagement_strategy}</div>
                </div>
                <div className="p-2.5 rounded-xl bg-[#F7F5FC]">
                  <div className="text-[10px] text-slate-500">Generation Mode</div>
                  <div className="font-semibold">{trace.generation_mode}</div>
                </div>
                <div className="p-2.5 rounded-xl bg-[#F7F5FC]">
                  <div className="text-[10px] text-slate-500">Consent Status</div>
                  <div className="font-semibold truncate">{trace.consent_status}</div>
                </div>
                <div className="p-2.5 rounded-xl bg-[#F7F5FC]">
                  <div className="text-[10px] text-slate-500">Grounding Firewall</div>
                  <div className="font-semibold flex items-center gap-1 text-emerald-700">
                    <ShieldCheck className="w-3.5 h-3.5" />
                    {trace.grounding_passed ? "Verified" : "Repaired"}
                  </div>
                </div>
              </div>

              {/* Context Versions */}
              <div className="flex flex-wrap gap-1.5">
                {Object.entries(trace.context_versions || {}).map(([k, v]) => (
                  <span
                    key={k}
                    className="text-[10px] px-2 py-0.5 rounded-md bg-slate-100 text-slate-600 font-medium"
                  >
                    {k}: v{v}
                  </span>
                ))}
                <span className="text-[10px] px-2 py-0.5 rounded-md bg-purple-100 text-[#4217BC] font-medium">
                  lang: {trace.detected_language}
                </span>
              </div>

              {/* Business Insight */}
              <div className="p-2.5 rounded-xl border border-purple-100 bg-white">
                <div className="text-[10px] font-semibold text-slate-500 uppercase">Business Insight</div>
                <div className="text-[11px] text-[#191524] mt-0.5">{trace.business_insight}</div>
              </div>

              {/* Supporting Evidence */}
              {trace.supporting_evidence?.length > 0 && (
                <div className="space-y-1.5">
                  <div className="text-[11px] font-semibold text-slate-600">
                    Supporting Evidence ({trace.supporting_evidence.length})
                  </div>
                  <div className="max-h-44 overflow-y-auto space-y-1.5 pr-1">
                    {trace.supporting_evidence.map((ev, i) => (
                      <div key={i} className="p-2 rounded-xl bg-[#F7F5FC] border border-purple-100 text-[11px]">
                        <div className="flex items-center justify-between text-[10px] font-semibold text-[#4217BC]">
                          <span>
                            {ev.layer} • {ev.field_path}
                          </span>
                          <span>v{ev.context_version}</span>
                        </div>
                        <div className="text-slate-700 mt-0.5">{ev.fact}</div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
