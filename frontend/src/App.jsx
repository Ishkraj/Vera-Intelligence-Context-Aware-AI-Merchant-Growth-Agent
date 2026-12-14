import React, { useEffect, useState } from "react";
import { api } from "./api";
import Navbar from "./components/Navbar";
import LandingPage from "./components/LandingPage";
import Playground from "./components/Playground";
import IntelligenceDashboard from "./components/IntelligenceDashboard";
import ContextInjectionLab from "./components/ContextInjectionLab";
import EvaluationLab from "./components/EvaluationLab";
import ArchitectureView from "./components/ArchitectureView";
import RecruiterTour from "./components/RecruiterTour";

export default function App() {
  const [activeTab, setActiveTab] = useState("landing");
  const [overview, setOverview] = useState(null);
  const [selectedCategory, setSelectedCategory] = useState("dentists");
  const [selectedMerchantId, setSelectedMerchantId] = useState("m_001_drmeera_dentist_delhi");
  const [tourOpen, setTourOpen] = useState(false);

  useEffect(() => {
    api.overview().then(setOverview).catch(() => {});
  }, []);

  const handleSelectCategory = (slug) => {
    setSelectedCategory(slug);
    const match = (overview?.merchants || []).find((m) => m.category_slug === slug);
    if (match) setSelectedMerchantId(match.merchant_id);
    setActiveTab("playground");
  };

  const handleStartTour = () => {
    setSelectedCategory("dentists");
    setSelectedMerchantId("m_001_drmeera_dentist_delhi");
    setActiveTab("playground");
    setTourOpen(true);
  };

  return (
    <div className="min-h-screen flex flex-col bg-[#F7F5FC] text-[#191524]">
      <Navbar
        activeTab={activeTab}
        onNavigate={setActiveTab}
        onStartTour={handleStartTour}
        llmMode={overview?.llm_mode}
      />

      <main className="flex-1">
        {activeTab === "landing" && (
          <LandingPage
            overview={overview}
            onLaunchPlayground={() => setActiveTab("playground")}
            onStartTour={handleStartTour}
            onSelectCategory={handleSelectCategory}
          />
        )}
        {activeTab === "playground" && (
          <Playground
            overview={overview}
            selectedCategory={selectedCategory}
            onCategoryChange={setSelectedCategory}
            selectedMerchantId={selectedMerchantId}
            onMerchantChange={setSelectedMerchantId}
          />
        )}
        {activeTab === "dashboard" && (
          <IntelligenceDashboard
            overview={overview}
            selectedMerchantId={selectedMerchantId}
            onMerchantChange={setSelectedMerchantId}
          />
        )}
        {activeTab === "context-lab" && (
          <ContextInjectionLab
            overview={overview}
            selectedMerchantId={selectedMerchantId}
            onMerchantChange={setSelectedMerchantId}
          />
        )}
        {activeTab === "eval-lab" && <EvaluationLab />}
        {activeTab === "architecture" && <ArchitectureView />}
      </main>

      <footer className="border-t border-purple-100 bg-white py-4 px-4 text-center text-xs text-slate-500">
        Vera Intelligence — Independent Submission for the magicpin AI Challenge • Official APIs at{" "}
        <code className="text-[#4217BC]">/v1/*</code>
      </footer>

      <RecruiterTour
        open={tourOpen}
        onClose={() => setTourOpen(false)}
        onNavigateTab={setActiveTab}
      />
    </div>
  );
}
