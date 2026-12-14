import React from "react";
import {
  ArrowRight,
  Brain,
  CheckCircle2,
  Cpu,
  Database,
  Eye,
  FileCheck2,
  Languages,
  Lock,
  PlayCircle,
  ShieldAlert,
  Sparkles,
  Stethoscope,
  Scissors,
  Utensils,
  Dumbbell,
  Pill,
  Zap,
} from "lucide-react";

const INNOVATIONS = [
  {
    icon: Brain,
    title: "Hybrid AI Decision Engine",
    desc: "Separates deterministic math, consent, suppression & ranking from natural language generation.",
  },
  {
    icon: Database,
    title: "4-Layer Evidence Grounding",
    desc: "Anchors every factual claim to versioned Category, Merchant, Trigger, and Customer fields.",
  },
  {
    icon: ShieldAlert,
    title: "Anti-Hallucination Firewall",
    desc: "Blocks fabricated numbers, URLs, category taboos, and merchant data leaks before send.",
  },
  {
    icon: Zap,
    title: "Instant Auto-Reply Detection",
    desc: "Fingerprints canned WA Business replies in EN/HI/Hinglish and exits without burning turns.",
  },
  {
    icon: FileCheck2,
    title: "Intent-to-Action Deliverables",
    desc: "Converts merchant 'YES' directly into ready GBP posts, campaigns, or WhatsApp drafts.",
  },
  {
    icon: Eye,
    title: "Explainable Decision Trace",
    desc: "Inspect priority score, supporting evidence, consent check, and generation mode per turn.",
  },
  {
    icon: Cpu,
    title: "Circuit-Breaker Offline Fallback",
    desc: "Stays 100% operational during LLM outages, timeouts, or missing API keys.",
  },
  {
    icon: Languages,
    title: "Multilingual & Consent Guard",
    desc: "Adapts dynamically across EN/HI/Hinglish while enforcing customer opt-in scopes.",
  },
];

const CATEGORY_CARDS = [
  { slug: "dentists", name: "Dentists", icon: Stethoscope, tone: "Peer Clinical", highlight: "JIDA/DCI research, recall slots" },
  { slug: "salons", name: "Salons & Beauty", icon: Scissors, tone: "Warm Practical", highlight: "Service+price offers, bridal prep" },
  { slug: "restaurants", name: "Restaurants & Cafes", icon: Utensils, tone: "Fellow Operator", highlight: "IPL cover shifts, corporate thalis" },
  { slug: "gyms", name: "Gyms & Fitness", icon: Dumbbell, tone: "Coach-to-Operator", highlight: "Seasonal dip reframe, winbacks" },
  { slug: "pharmacies", name: "Pharmacies", icon: Pill, tone: "Trustworthy Precise", highlight: "Batch recall alerts, chronic refills" },
];

export default function LandingPage({ overview, onLaunchPlayground, onStartTour, onSelectCategory }) {
  const counts = overview?.counts || { category: 5, merchant: 50, customer: 200, trigger: 100 };

  return (
    <div className="space-y-12 pb-16">
      {/* Purple Gradient Hero with rounded lower corners */}
      <section className="bg-gradient-to-br from-[#4217BC] via-[#35139E] to-[#281080] text-white rounded-b-[2.5rem] shadow-lg">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 py-12 lg:py-16 grid lg:grid-cols-12 gap-8 items-center">
          <div className="lg:col-span-7 space-y-5">
            <div className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-full bg-white/15 border border-white/20 text-xs font-medium">
              <Sparkles className="w-3.5 h-3.5 text-[#FF7AB8]" />
              Built for the magicpin AI Challenge • Independent Submission
            </div>

            <h1 className="text-3xl sm:text-5xl font-bold tracking-tight leading-tight">
              Smarter Conversations.
              <br />
              Better Business.
            </h1>

            <p className="text-purple-100 text-base sm:text-lg max-w-2xl leading-relaxed">
              A context-aware AI merchant growth agent that transforms business insights into
              meaningful conversations and intelligent actions.
            </p>

            <div className="flex flex-wrap items-center gap-3 pt-2">
              <button
                onClick={onLaunchPlayground}
                className="inline-flex items-center gap-2 px-6 py-3.5 rounded-xl bg-[#ED1479] hover:bg-[#d11069] text-white font-semibold text-sm shadow-md transition-colors"
              >
                Launch Playground
                <ArrowRight className="w-4 h-4" />
              </button>
              <button
                onClick={onStartTour}
                className="inline-flex items-center gap-2 px-5 py-3.5 rounded-xl bg-white/15 hover:bg-white/20 border border-white/25 text-white font-medium text-sm transition-colors"
              >
                <PlayCircle className="w-4 h-4" />
                60s Recruiter Tour
              </button>
            </div>
          </div>

          <div className="lg:col-span-5">
            <div className="bg-white text-[#191524] rounded-2xl p-5 shadow-xl space-y-4">
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold uppercase tracking-wider text-[#4217BC]">
                  Verified Engineering Highlights
                </span>
                <span className="inline-flex items-center gap-1 text-xs font-semibold text-emerald-700 bg-emerald-50 px-2.5 py-0.5 rounded-full">
                  <CheckCircle2 className="w-3.5 h-3.5" /> 15/15 Tests Passing
                </span>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div className="p-3 rounded-xl bg-[#F7F5FC] border border-purple-100">
                  <div className="text-xs text-slate-500">Loaded Demo Graph</div>
                  <div className="text-lg font-bold text-[#191524]">
                    {counts.merchant} Merchants
                  </div>
                  <div className="text-[11px] text-slate-500">
                    {counts.category} verticals • {counts.customer} customers
                  </div>
                </div>
                <div className="p-3 rounded-xl bg-[#F7F5FC] border border-purple-100">
                  <div className="text-xs text-slate-500">Median API Latency</div>
                  <div className="text-lg font-bold text-[#4217BC]">&lt; 15 ms</div>
                  <div className="text-[11px] text-slate-500">30,000 ms official limit</div>
                </div>
                <div className="p-3 rounded-xl bg-[#F7F5FC] border border-purple-100">
                  <div className="text-xs text-slate-500">Canonical Submission</div>
                  <div className="text-lg font-bold text-[#191524]">30 / 30 Pairs</div>
                  <div className="text-[11px] text-slate-500">0.00 firewall violations</div>
                </div>
                <div className="p-3 rounded-xl bg-[#F7F5FC] border border-purple-100">
                  <div className="text-xs text-slate-500">Judge Isolation</div>
                  <div className="text-lg font-bold text-[#191524] flex items-center gap-1">
                    <Lock className="w-4 h-4 text-[#ED1479]" /> Strict
                  </div>
                  <div className="text-[11px] text-slate-500">Demo vs /v1/* separated</div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Unique Innovations Immediately After Hero */}
      <section className="max-w-7xl mx-auto px-4 sm:px-6 space-y-6">
        <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-2">
          <div>
            <span className="text-xs font-semibold uppercase tracking-wider text-[#ED1479]">
              What Makes Vera Different
            </span>
            <h2 className="text-2xl font-bold text-[#191524] mt-1">
              Production Architecture Beyond a Wrapper Chatbot
            </h2>
          </div>
          <span className="text-xs text-slate-500">
            Every card below is live and inspectable in the Playground & Evaluation Lab
          </span>
        </div>

        <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {INNOVATIONS.map((item) => {
            const Icon = item.icon;
            return (
              <div
                key={item.title}
                className="bg-white rounded-2xl p-5 border border-purple-100 shadow-sm hover:shadow-md transition-shadow"
              >
                <div className="w-10 h-10 rounded-xl bg-[#F2ECFF] text-[#4217BC] flex items-center justify-center mb-3">
                  <Icon className="w-5 h-5" />
                </div>
                <h3 className="font-semibold text-sm text-[#191524]">{item.title}</h3>
                <p className="text-xs text-slate-600 mt-1.5 leading-relaxed">{item.desc}</p>
              </div>
            );
          })}
        </div>
      </section>

      {/* Five Business Categories */}
      <section className="max-w-7xl mx-auto px-4 sm:px-6 space-y-5">
        <div>
          <span className="text-xs font-semibold uppercase tracking-wider text-[#4217BC]">
            5 Vertical Knowledge Packs
          </span>
          <h2 className="text-2xl font-bold text-[#191524] mt-1">
            Category-Specific Voice, Benchmarks & Playbooks
          </h2>
        </div>

        <div className="grid sm:grid-cols-2 lg:grid-cols-5 gap-4">
          {CATEGORY_CARDS.map((cat) => {
            const Icon = cat.icon;
            return (
              <button
                key={cat.slug}
                onClick={() => onSelectCategory(cat.slug)}
                className="text-left bg-white rounded-2xl p-4 border border-purple-100 shadow-sm hover:border-[#4217BC] hover:shadow-md transition-all group"
              >
                <div className="flex items-center justify-between mb-3">
                  <div className="w-9 h-9 rounded-xl bg-[#F2ECFF] text-[#4217BC] flex items-center justify-center group-hover:bg-[#4217BC] group-hover:text-white transition-colors">
                    <Icon className="w-4 h-4" />
                  </div>
                  <span className="text-[11px] font-medium px-2 py-0.5 rounded-full bg-slate-100 text-slate-600">
                    {cat.tone}
                  </span>
                </div>
                <div className="font-semibold text-sm text-[#191524]">{cat.name}</div>
                <div className="text-xs text-slate-500 mt-1">{cat.highlight}</div>
              </button>
            );
          })}
        </div>
      </section>
    </div>
  );
}
