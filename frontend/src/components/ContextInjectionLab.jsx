import React, { useState } from "react";
import { FlaskConical, RefreshCw, ShieldAlert, ArrowRight } from "lucide-react";
import { api } from "../api";

export default function ContextInjectionLab({ overview, selectedMerchantId, onMerchantChange }) {
  const [newCtr, setNewCtr] = useState("0.015");
  const [newOffer, setNewOffer] = useState("Teeth Whitening @ ₹1,499");
  const [newLanguage, setNewLanguage] = useState("hi-en mix");
  const [newDigestTitle, setNewDigestTitle] = useState("");
  const [newDigestSource, setNewDigestSource] = useState("JIDA Live Supplement 2026");
  const [selectedCustomerId, setSelectedCustomerId] = useState("");
  const [withdrawConsent, setWithdrawConsent] = useState(false);
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);

  const customers = (overview?.customers || []).filter((c) => c.merchant_id === selectedMerchantId);

  const handleMutate = async (e) => {
    e.preventDefault();
    setLoading(true);
    try {
      const res = await api.mutateContext({
        merchant_id: selectedMerchantId,
        new_ctr: newCtr ? parseFloat(newCtr) : null,
        new_offer: newOffer || null,
        new_language: newLanguage || null,
        new_digest_title: newDigestTitle || null,
        new_digest_source: newDigestSource || null,
        customer_id: selectedCustomerId || null,
        withdraw_customer_consent: selectedCustomerId ? withdrawConsent : null,
        new_trigger_kind: selectedCustomerId ? "recall_due" : null,
      });
      setResult(res);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 py-6 space-y-6">
      <div>
        <h1 className="text-xl font-bold text-[#191524]">Live Context Injection Lab</h1>
        <p className="text-xs text-slate-500">
          Mutate merchant metrics, offers, research digests, language, or customer consent at runtime — inspect version bumps, cache invalidation, and real before/after adaptation.
        </p>
      </div>

      <div className="grid lg:grid-cols-12 gap-6 items-start">
        <form
          onSubmit={handleMutate}
          className="lg:col-span-4 bg-white rounded-2xl p-5 border border-purple-100 shadow-sm space-y-3.5"
        >
          <div className="font-semibold text-sm text-[#191524] flex items-center gap-2">
            <FlaskConical className="w-4 h-4 text-[#4217BC]" />
            Inject Live Context Update
          </div>

          <div>
            <label className="block text-[11px] font-medium text-slate-500 mb-1">Target Merchant</label>
            <select
              value={selectedMerchantId}
              onChange={(e) => {
                onMerchantChange(e.target.value);
                setSelectedCustomerId("");
              }}
              className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs bg-white"
            >
              {(overview?.merchants || []).map((m) => (
                <option key={m.merchant_id} value={m.merchant_id}>
                  [{m.category_slug}] {m.name}
                </option>
              ))}
            </select>
          </div>

          <div className="grid grid-cols-2 gap-2.5">
            <div>
              <label className="block text-[11px] font-medium text-slate-500 mb-1">Updated CTR (0–1)</label>
              <input
                type="number"
                step="0.001"
                min="0.001"
                max="0.5"
                value={newCtr}
                onChange={(e) => setNewCtr(e.target.value)}
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs"
              />
            </div>
            <div>
              <label className="block text-[11px] font-medium text-slate-500 mb-1">Language Override</label>
              <select
                value={newLanguage}
                onChange={(e) => setNewLanguage(e.target.value)}
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs bg-white"
              >
                <option value="">Keep existing</option>
                <option value="hi-en mix">hi-en mix</option>
                <option value="en">en</option>
              </select>
            </div>
          </div>

          <div>
            <label className="block text-[11px] font-medium text-slate-500 mb-1">Inject Active Offer</label>
            <input
              type="text"
              value={newOffer}
              onChange={(e) => setNewOffer(e.target.value)}
              placeholder="e.g., Hair Spa @ ₹499"
              className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs"
            />
          </div>

          <div>
            <label className="block text-[11px] font-medium text-slate-500 mb-1">
              Inject Unseen Research Digest Item (optional)
            </label>
            <input
              type="text"
              value={newDigestTitle}
              onChange={(e) => setNewDigestTitle(e.target.value)}
              placeholder="e.g., New study shows 42% higher repeat visits with recall"
              className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs"
            />
          </div>

          {customers.length > 0 && (
            <div className="p-3 rounded-xl bg-[#F7F5FC] border border-purple-100 space-y-2">
              <label className="block text-[11px] font-medium text-slate-600">
                Customer Consent Test (optional)
              </label>
              <select
                value={selectedCustomerId}
                onChange={(e) => setSelectedCustomerId(e.target.value)}
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs bg-white"
              >
                <option value="">Merchant-facing mode (no customer)</option>
                {customers.map((c) => (
                  <option key={c.customer_id} value={c.customer_id}>
                    {c.name} ({c.state})
                  </option>
                ))}
              </select>
              {selectedCustomerId && (
                <label className="flex items-center gap-2 text-xs text-rose-700 font-medium cursor-pointer">
                  <input
                    type="checkbox"
                    checked={withdrawConsent}
                    onChange={(e) => setWithdrawConsent(e.target.checked)}
                  />
                  Withdraw customer reminder consent
                </label>
              )}
            </div>
          )}

          <button
            type="submit"
            disabled={loading}
            className="w-full py-2.5 rounded-xl bg-[#ED1479] hover:bg-[#d11069] text-white text-xs font-semibold inline-flex items-center justify-center gap-2 shadow-sm"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} />
            {loading ? "Applying Version Bump..." : "Inject Context & Compare"}
          </button>
        </form>

        <div className="lg:col-span-8 space-y-4">
          {!result ? (
            <div className="bg-white rounded-2xl p-10 border border-purple-100 text-center text-xs text-slate-500">
              Submit a context mutation on the left to observe atomic version replacement, cache invalidations, and real-time response adaptation.
            </div>
          ) : (
            <>
              <div className="grid sm:grid-cols-3 gap-3">
                <div className="bg-white rounded-2xl p-3.5 border border-purple-100">
                  <div className="text-[11px] text-slate-500">Merchant Context Version</div>
                  <div className="text-lg font-bold text-[#4217BC]">v{result.versions.merchant_version}</div>
                </div>
                <div className="bg-white rounded-2xl p-3.5 border border-purple-100">
                  <div className="text-[11px] text-slate-500">Category Context Version</div>
                  <div className="text-lg font-bold text-[#191524]">v{result.versions.category_version}</div>
                </div>
                <div className="bg-white rounded-2xl p-3.5 border border-purple-100">
                  <div className="text-[11px] text-slate-500">Stale Cache Invalidations</div>
                  <div className="text-lg font-bold text-emerald-700">
                    +{result.cache_invalidations_delta} (total {result.total_cache_invalidations})
                  </div>
                </div>
              </div>

              <div className="grid md:grid-cols-2 gap-4">
                <div className="bg-white rounded-2xl p-4 border border-slate-200 space-y-2">
                  <div className="text-xs font-semibold text-slate-500 uppercase">Before Mutation</div>
                  <div className="p-3 rounded-xl bg-slate-50 text-xs text-[#191524] leading-relaxed whitespace-pre-wrap">
                    {result.before.message.body}
                  </div>
                  <div className="text-[11px] text-slate-500">{result.before.trace.why_vera_chose_this}</div>
                </div>

                <div
                  className={`rounded-2xl p-4 border space-y-2 ${
                    result.consent_blocked
                      ? "bg-rose-50 border-rose-200"
                      : "bg-[#F2ECFF]/60 border-purple-200"
                  }`}
                >
                  <div className="text-xs font-semibold text-[#4217BC] uppercase flex items-center justify-between">
                    <span>After Atomic Update</span>
                    {result.consent_blocked && (
                      <span className="inline-flex items-center gap-1 text-rose-700">
                        <ShieldAlert className="w-3.5 h-3.5" /> Consent Blocked
                      </span>
                    )}
                  </div>
                  <div className="p-3 rounded-xl bg-white text-xs text-[#191524] leading-relaxed whitespace-pre-wrap border border-purple-100">
                    {result.after.message.body}
                  </div>
                  <div className="text-[11px] text-[#4217BC]">{result.after.trace.why_vera_chose_this}</div>
                </div>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
