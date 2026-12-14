import React, { useState } from "react";
import { X, ChevronRight, ChevronLeft, Sparkles } from "lucide-react";

const TOUR_STEPS = [
  {
    tab: "playground",
    title: "1. Merchant Context Selection",
    desc: "We're in the 3-panel AI Playground with Dr. Meera's Dental Clinic selected. Notice the 30d performance (2,410 views, 2.1% CTR vs 3.0% peer) and active offer.",
  },
  {
    tab: "playground",
    title: "2. Personalized Proactive Message",
    desc: "Click 'Generate Proactive Message' in the top bar to see Vera compose a source-cited JIDA research outreach tailored to her clinical voice and high-risk adult cohort.",
  },
  {
    tab: "playground",
    title: "3. Merchant Acceptance -> Immediate Action",
    desc: "Click the quick reply 'Ok lets do it. Whats next?' — Vera immediately switches from pitch mode to action mode and creates a deliverable draft with zero extra qualifying questions.",
  },
  {
    tab: "playground",
    title: "4. Action Draft Ledger & Approval",
    desc: "Below the chat thread, inspect the Action Draft Ledger where merchants can Approve, Postpone, or Reject drafted campaigns before anything is published externally.",
  },
  {
    tab: "playground",
    title: "5. AI Decision Inspector",
    desc: "On the right panel, review 'Why Vera Chose This Action', supporting evidence with context versions, priority score, consent status, and grounding verification.",
  },
  {
    tab: "context-lab",
    title: "6. Live Context Modification",
    desc: "Here in the Context Injection Lab, mutate CTR, add an unseen research digest item, or toggle customer consent to test atomic context replacement.",
  },
  {
    tab: "context-lab",
    title: "7. Version Bump & Cache Invalidation",
    desc: "Submitting an update bumps the context version, increments real stale-cache invalidations, and shows side-by-side Before vs After messages.",
  },
  {
    tab: "dashboard",
    title: "8. Merchant Intelligence & Opportunities",
    desc: "Explore peer benchmark comparisons and ranked 'Growth Opportunities Identified by Vera' with 1-click draft generation.",
  },
  {
    tab: "eval-lab",
    title: "9. Automated Evaluation & Safety Lab",
    desc: "Finally, inspect all 11 live safety & behavior tests (auto-reply hell, STOP, consent withdrawal, hallucination firewall) plus Baseline vs Vera results.",
  },
];

export default function RecruiterTour({ open, onClose, onNavigateTab }) {
  const [stepIdx, setStepIdx] = useState(0);
  if (!open) return null;

  const step = TOUR_STEPS[stepIdx];
  const goTo = (idx) => {
    setStepIdx(idx);
    onNavigateTab(TOUR_STEPS[idx].tab);
  };

  return (
    <div className="fixed bottom-5 right-5 z-50 w-[92vw] max-w-md bg-white rounded-2xl shadow-2xl border-2 border-[#4217BC] p-5 space-y-3">
      <div className="flex items-center justify-between">
        <span className="inline-flex items-center gap-1.5 text-xs font-bold text-[#4217BC]">
          <Sparkles className="w-4 h-4 text-[#ED1479]" />
          Recruiter Quick Tour ({stepIdx + 1}/{TOUR_STEPS.length})
        </span>
        <button
          onClick={onClose}
          className="text-slate-400 hover:text-[#191524] text-xs inline-flex items-center gap-1"
        >
          Skip <X className="w-4 h-4" />
        </button>
      </div>

      <div className="h-1.5 bg-purple-100 rounded-full overflow-hidden">
        <div
          className="h-full bg-[#ED1479] transition-all"
          style={{ width: `${((stepIdx + 1) / TOUR_STEPS.length) * 100}%` }}
        />
      </div>

      <div>
        <h3 className="font-bold text-sm text-[#191524]">{step.title}</h3>
        <p className="text-xs text-slate-600 mt-1 leading-relaxed">{step.desc}</p>
      </div>

      <div className="flex items-center justify-between pt-1">
        <button
          onClick={() => goTo(Math.max(0, stepIdx - 1))}
          disabled={stepIdx === 0}
          className="px-3 py-1.5 rounded-xl border border-slate-200 text-xs font-medium disabled:opacity-40 inline-flex items-center gap-1"
        >
          <ChevronLeft className="w-3.5 h-3.5" /> Back
        </button>
        {stepIdx < TOUR_STEPS.length - 1 ? (
          <button
            onClick={() => goTo(stepIdx + 1)}
            className="px-4 py-1.5 rounded-xl bg-[#4217BC] text-white text-xs font-semibold inline-flex items-center gap-1 hover:bg-[#281080]"
          >
            Next <ChevronRight className="w-3.5 h-3.5" />
          </button>
        ) : (
          <button
            onClick={onClose}
            className="px-4 py-1.5 rounded-xl bg-[#ED1479] text-white text-xs font-semibold hover:bg-[#d11069]"
          >
            Finish Tour
          </button>
        )}
      </div>
    </div>
  );
}
