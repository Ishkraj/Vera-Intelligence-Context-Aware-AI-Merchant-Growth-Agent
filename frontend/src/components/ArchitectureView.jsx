import React, { useState } from "react";
import { ArrowRight, Database, ShieldCheck, Cpu, Brain, FileCheck2, Zap, BarChart3 } from "lucide-react";

const NODES = [
  {
    id: "store",
    title: "1. Context Store",
    file: "vera/context_store.py",
    icon: Database,
    summary: "Thread-safe atomic storage keyed by (scope, context_id) with version conflict detection (HTTP 409) and automatic analytics cache invalidation on version bumps.",
    details: [
      "Idempotent (scope, context_id, version) tracking",
      "Strict separation between official /v1/* store and demo /api/lab/* store",
      "Maintains suppression keys, 30-day opt-outs, auto-reply fingerprints, and action ledger",
    ],
  },
  {
    id: "quality",
    title: "2. Data Quality & Consent",
    file: "vera/data_quality.py & consent_guard.py",
    icon: ShieldCheck,
    summary: "Validates field completeness, invalid CTR/stats, expired offers, cross-merchant ownership, and customer opt-in scopes before any message is drafted.",
    details: [
      "Blocks cross-merchant customer leaks",
      "Enforces scope-matched consent (recall_reminders, refill_reminders, etc.)",
      "Degrades gracefully when optional metrics are missing",
    ],
  },
  {
    id: "evidence",
    title: "3. Evidence Engine",
    file: "vera/evidence_engine.py",
    icon: Zap,
    summary: "Extracts verifiable facts, numeric tokens, and source citations across all 4 context layers with field_path and context_version provenance.",
    details: [
      "Matches trigger top_item_id/alert_id to category digest citations",
      "Extracts merchant 30d metrics, 7d deltas, active offers, and review themes",
      "Feeds grounded numeric whitelist to the Anti-Hallucination Firewall",
    ],
  },
  {
    id: "analytics",
    title: "4. Analytics & Trigger Ranker",
    file: "vera/analytics.py & trigger_ranker.py",
    icon: BarChart3,
    summary: "Computes CTR gap vs category peer median, health score, hypothetical growth opportunities, expiry filtering, fatigue cooldowns, and priority scores.",
    details: [
      "Suppresses expired triggers against simulated judge timestamp",
      "Enforces duplicate suppression_key and 3-unreplied-nudge fatigue guard",
      "Ranks triggers by urgency + evidence strength + relevance + actionability",
    ],
  },
  {
    id: "composer",
    title: "5. Hybrid Composer & Fallback",
    file: "vera/composer.py & llm_client.py",
    icon: Brain,
    summary: "Selects Next Best Action and composes category-voiced messages using temperature=0 LLM (when configured) with a deterministic grounded fallback engine.",
    details: [
      "Supports OpenAI, Anthropic, Gemini, DeepSeek, Groq, OpenRouter, Ollama",
      "Circuit breaker trips after 3 consecutive provider failures",
      "Zero external network dependency required for core reliability",
    ],
  },
  {
    id: "validator",
    title: "6. Anti-Hallucination Firewall",
    file: "vera/validator.py & security.py",
    icon: Cpu,
    summary: "Pre-flight Response Quality Gate blocking URLs, category taboos, ungrounded numbers, merchant data leaks to customers, verbatim repeats, and prompt injection.",
    details: [
      "Automatically repairs or falls back to verified deterministic draft on violation",
      "Neutralizes prompt injection and cross-merchant exfiltration attempts",
      "Internal scoring aligns with the 5 official rubric dimensions",
    ],
  },
  {
    id: "conversation",
    title: "7. Conversation & Action Ledger",
    file: "vera/conversation_engine.py & action_generator.py",
    icon: FileCheck2,
    summary: "Handles multi-turn memory, EN/HI/Hinglish auto-reply fingerprinting, immediate intent-to-action handoff, and human-in-the-loop draft approval.",
    details: [
      "Auto-reply progression: Turn 1 flag -> Turn 2 wait 24h -> Turn 3 end",
      "Immediate draft generation on merchant acceptance (zero re-qualification)",
      "Generates 8 real deliverable types clearly separated from external publishing",
    ],
  },
];

export default function ArchitectureView() {
  const [selectedId, setSelectedId] = useState("store");
  const active = NODES.find((n) => n.id === selectedId) || NODES[0];
  const ActiveIcon = active.icon;

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 py-6 space-y-6">
      <div>
        <h1 className="text-xl font-bold text-[#191524]">Interactive Backend Architecture</h1>
        <p className="text-xs text-slate-500">
          Click any stage in Vera Intelligence's deterministic + LLM hybrid pipeline to inspect its exact module and responsibilities.
        </p>
      </div>

      {/* Pipeline Strip */}
      <div className="bg-white rounded-2xl p-5 border border-purple-100 shadow-sm">
        <div className="flex flex-wrap items-center gap-2">
          {NODES.map((node, idx) => {
            const Icon = node.icon;
            const isSel = node.id === selectedId;
            return (
              <React.Fragment key={node.id}>
                <button
                  onClick={() => setSelectedId(node.id)}
                  className={`px-3.5 py-2.5 rounded-xl border text-left flex items-center gap-2 transition-all ${
                    isSel
                      ? "bg-[#4217BC] text-white border-[#4217BC] shadow-sm"
                      : "bg-[#F7F5FC] text-[#191524] border-purple-100 hover:border-[#4217BC]"
                  }`}
                >
                  <Icon className="w-4 h-4 shrink-0" />
                  <span className="text-xs font-semibold">{node.title}</span>
                </button>
                {idx < NODES.length - 1 && <ArrowRight className="w-4 h-4 text-slate-400 hidden sm:block" />}
              </React.Fragment>
            );
          })}
        </div>
      </div>

      {/* Active Node Details */}
      <div className="bg-white rounded-2xl p-6 border border-purple-100 shadow-sm space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-3">
            <div className="w-11 h-11 rounded-2xl bg-[#F2ECFF] text-[#4217BC] flex items-center justify-center">
              <ActiveIcon className="w-5 h-5" />
            </div>
            <div>
              <h2 className="font-bold text-base text-[#191524]">{active.title}</h2>
              <code className="text-xs text-[#ED1479] font-medium">{active.file}</code>
            </div>
          </div>
          <span className="text-xs px-3 py-1 rounded-full bg-[#F2ECFF] text-[#4217BC] font-medium">
            Production Module
          </span>
        </div>

        <p className="text-sm text-slate-700 leading-relaxed">{active.summary}</p>

        <div className="grid sm:grid-cols-3 gap-3 pt-2">
          {active.details.map((d, i) => (
            <div key={i} className="p-3.5 rounded-xl bg-[#F7F5FC] border border-purple-100 text-xs text-[#191524]">
              {d}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
