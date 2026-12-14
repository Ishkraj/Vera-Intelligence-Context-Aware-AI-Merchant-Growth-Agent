import React, { useEffect, useState } from "react";
import { CheckCircle2, XCircle, Play, ShieldCheck, ArrowLeftRight } from "lucide-react";
import { api } from "../api";

export default function EvaluationLab() {
  const [evalData, setEvalData] = useState(null);
  const [baselineData, setBaselineData] = useState(null);
  const [loading, setLoading] = useState(false);

  const runAll = async () => {
    setLoading(true);
    try {
      const [ev, bl] = await Promise.all([api.runEvalScenarios(), api.baselineComparison()]);
      setEvalData(ev);
      setBaselineData(bl);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    runAll();
  }, []);

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 py-6 space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-[#191524]">AI Evaluation Lab</h1>
          <p className="text-xs text-slate-500">
            Live backend execution of 11 edge-case scenarios plus reproducible Baseline vs Vera comparison.
          </p>
        </div>
        <button
          onClick={runAll}
          disabled={loading}
          className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-[#ED1479] hover:bg-[#d11069] text-white text-xs font-semibold shadow-sm"
        >
          <Play className="w-3.5 h-3.5" />
          {loading ? "Executing..." : "Re-Run All Scenarios"}
        </button>
      </div>

      {evalData && (
        <div className="grid sm:grid-cols-3 gap-4">
          <div className="bg-white rounded-2xl p-4 border border-purple-100 shadow-sm">
            <div className="text-xs text-slate-500">Live Scenario Suite</div>
            <div className="text-2xl font-bold text-emerald-700 mt-1">
              {evalData.passed} / {evalData.total} Passed
            </div>
          </div>
          <div className="bg-white rounded-2xl p-4 border border-purple-100 shadow-sm">
            <div className="text-xs text-slate-500">Total Execution Time</div>
            <div className="text-2xl font-bold text-[#4217BC] mt-1">{evalData.elapsed_ms} ms</div>
          </div>
          <div className="bg-white rounded-2xl p-4 border border-purple-100 shadow-sm">
            <div className="text-xs text-slate-500">Quality Gate Violations (Vera)</div>
            <div className="text-2xl font-bold text-[#191524] mt-1">
              {baselineData ? baselineData.vera_avg.violations : "0.0"}
            </div>
          </div>
        </div>
      )}

      {/* 11 Scenarios */}
      {evalData && (
        <div className="bg-white rounded-2xl border border-purple-100 shadow-sm overflow-hidden">
          <div className="px-5 py-3.5 border-b border-purple-100 flex items-center gap-2 font-semibold text-sm text-[#191524]">
            <ShieldCheck className="w-4 h-4 text-[#4217BC]" />
            Executable Behavioral & Safety Scenarios
          </div>
          <div className="divide-y divide-purple-50">
            {evalData.scenarios.map((sc) => (
              <div key={sc.id} className="p-4 grid md:grid-cols-12 gap-3 items-start text-xs">
                <div className="md:col-span-3 space-y-1">
                  <div className="flex items-center gap-1.5 font-semibold text-[#191524]">
                    {sc.passed ? (
                      <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
                    ) : (
                      <XCircle className="w-4 h-4 text-rose-600 shrink-0" />
                    )}
                    {sc.title}
                  </div>
                  <span
                    className={`inline-block text-[10px] font-semibold px-2 py-0.5 rounded-full ${
                      sc.passed ? "bg-emerald-100 text-emerald-700" : "bg-rose-100 text-rose-700"
                    }`}
                  >
                    {sc.passed ? "PASS" : "FAIL"}
                  </span>
                </div>
                <div className="md:col-span-3 text-slate-600">
                  <span className="font-semibold text-slate-500 block text-[10px] uppercase">Input</span>
                  {sc.input}
                </div>
                <div className="md:col-span-3 text-slate-600">
                  <span className="font-semibold text-slate-500 block text-[10px] uppercase">Expected</span>
                  {sc.expected}
                </div>
                <div className="md:col-span-3 text-[#191524]">
                  <span className="font-semibold text-[#4217BC] block text-[10px] uppercase">Observed</span>
                  <div>{sc.observed}</div>
                  {sc.output_preview && (
                    <div className="mt-1 p-2 rounded-lg bg-[#F7F5FC] text-[11px] text-slate-700 line-clamp-2">
                      {sc.output_preview}
                    </div>
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Baseline vs Vera Comparison */}
      {baselineData && (
        <div className="bg-white rounded-2xl p-5 border border-purple-100 shadow-sm space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 font-semibold text-sm text-[#191524]">
              <ArrowLeftRight className="w-4 h-4 text-[#ED1479]" />
              Baseline Single-Prompt Bot vs Vera Intelligence ({baselineData.cases_evaluated} Cases)
            </div>
            <span className="text-[11px] text-slate-500">{baselineData.note}</span>
          </div>

          <div className="grid sm:grid-cols-2 lg:grid-cols-6 gap-3">
            {["specificity", "category_fit", "merchant_fit", "trigger_relevance", "engagement_compulsion", "violations"].map(
              (metric) => (
                <div key={metric} className="p-3 rounded-xl bg-[#F7F5FC] border border-purple-100 text-xs">
                  <div className="text-[10px] uppercase text-slate-500 font-semibold">
                    {metric.replace("_", " ")}
                  </div>
                  <div className="mt-1.5 flex items-baseline justify-between">
                    <span className="text-slate-500">Base: {baselineData.baseline_avg[metric]}</span>
                    <span className="font-bold text-[#4217BC]">Vera: {baselineData.vera_avg[metric]}</span>
                  </div>
                </div>
              )
            )}
          </div>

          <div className="grid md:grid-cols-2 gap-4 pt-2">
            {baselineData.samples.slice(0, 2).map((s) => (
              <div key={s.case_index} className="p-4 rounded-2xl border border-purple-100 space-y-2 text-xs">
                <div className="font-semibold text-[#191524]">
                  Sample #{s.case_index}: {s.merchant_id} ({s.trigger_kind})
                </div>
                <div className="p-2.5 rounded-xl bg-rose-50/70 border border-rose-100 text-slate-700">
                  <span className="text-[10px] font-bold text-rose-700 block mb-0.5">
                    Baseline (Internal Gate {s.baseline_internal_score}/50 • {s.baseline_violations.length} violations)
                  </span>
                  {s.baseline_body}
                </div>
                <div className="p-2.5 rounded-xl bg-[#F2ECFF]/70 border border-purple-200 text-[#191524]">
                  <span className="text-[10px] font-bold text-[#4217BC] block mb-0.5">
                    Vera Intelligence (Internal Gate {s.vera_internal_score}/50 • {s.evidence_count} evidence items)
                  </span>
                  {s.vera_body}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
