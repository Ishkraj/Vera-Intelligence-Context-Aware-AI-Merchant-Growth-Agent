import React from "react";
import {
  Sparkles,
  MessageSquare,
  BarChart3,
  FlaskConical,
  ShieldCheck,
  GitBranch,
  PlayCircle,
  Home,
} from "lucide-react";

const NAV_ITEMS = [
  { id: "landing", label: "Overview", icon: Home },
  { id: "playground", label: "AI Playground", icon: MessageSquare },
  { id: "dashboard", label: "Merchant Intelligence", icon: BarChart3 },
  { id: "context-lab", label: "Context Lab", icon: FlaskConical },
  { id: "eval-lab", label: "Evaluation Lab", icon: ShieldCheck },
  { id: "architecture", label: "Architecture", icon: GitBranch },
];

export default function Navbar({ activeTab, onNavigate, onStartTour, llmMode }) {
  return (
    <header className="sticky top-0 z-40 bg-white/95 backdrop-blur border-b border-purple-100 shadow-sm">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between gap-4">
        <button
          onClick={() => onNavigate("landing")}
          className="flex items-center gap-2.5 text-left focus:outline-none"
        >
          <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-[#4217BC] to-[#281080] flex items-center justify-center text-white shadow-sm">
            <Sparkles className="w-5 h-5" />
          </div>
          <div>
            <div className="font-bold text-base leading-tight text-[#191524]">
              Vera <span className="text-[#4217BC]">Intelligence</span>
            </div>
            <div className="text-[11px] text-slate-500 leading-tight">
              magicpin AI Challenge Submission
            </div>
          </div>
        </button>

        <nav className="hidden lg:flex items-center gap-1">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = activeTab === item.id;
            return (
              <button
                key={item.id}
                onClick={() => onNavigate(item.id)}
                className={`px-3 py-2 rounded-xl text-xs font-medium flex items-center gap-1.5 transition-colors ${
                  active
                    ? "bg-[#F2ECFF] text-[#4217BC]"
                    : "text-slate-600 hover:bg-slate-50 hover:text-[#191524]"
                }`}
              >
                <Icon className="w-3.5 h-3.5" />
                {item.label}
              </button>
            );
          })}
        </nav>

        <div className="flex items-center gap-2.5">
          {llmMode && (
            <span className="hidden md:inline-flex items-center px-2.5 py-1 rounded-full text-[11px] font-medium bg-[#F2ECFF] text-[#4217BC] border border-purple-200">
              {llmMode}
            </span>
          )}
          <button
            onClick={onStartTour}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-semibold bg-[#ED1479] text-white hover:bg-[#d11069] transition-colors shadow-sm"
          >
            <PlayCircle className="w-3.5 h-3.5" />
            Quick Tour
          </button>
        </div>
      </div>

      {/* Mobile Nav */}
      <div className="lg:hidden border-t border-purple-50 px-3 py-1.5 flex overflow-x-auto gap-1">
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          const active = activeTab === item.id;
          return (
            <button
              key={item.id}
              onClick={() => onNavigate(item.id)}
              className={`px-2.5 py-1.5 rounded-lg text-xs font-medium whitespace-nowrap flex items-center gap-1 ${
                active ? "bg-[#F2ECFF] text-[#4217BC]" : "text-slate-600"
              }`}
            >
              <Icon className="w-3.5 h-3.5" />
              {item.label}
            </button>
          );
        })}
      </div>
    </header>
  );
}
