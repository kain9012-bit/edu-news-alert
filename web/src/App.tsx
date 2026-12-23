import { useEffect, useState } from "react";
import { ArrowUp } from "lucide-react";
import type { ActiveTab } from "./types";
import { Header } from "./components/Header";
import { ReportsTab } from "./components/ReportsTab";
import { ArchiveTab } from "./components/ArchiveTab";
import { CoverageTab } from "./components/CoverageTab";
import { countTabEvent } from "./lib/analytics";

function initialTab(): ActiveTab {
  const params = new URLSearchParams(window.location.search);
  const value = (params.get("tab") || window.location.hash.replace("#", "")).toLowerCase();
  if (value === "archive") return "archive";
  if (value === "coverage") return "coverage";
  return "reports";
}

export default function App() {
  const [activeTab, setActiveTab] = useState<ActiveTab>(initialTab);

  useEffect(() => {
    window.scrollTo({ top: 0, behavior: "auto" });
    // 현재 탭을 URL에 반영해 새로고침·공유 시에도 같은 탭이 열리게 한다.
    const url = new URL(window.location.href);
    url.searchParams.set("tab", activeTab);
    window.history.replaceState(null, "", url);
    // 어느 탭을 보는지는 이벤트로만 남긴다(방문자 수와 분리).
    countTabEvent(activeTab);
  }, [activeTab]);

  return (
    <div className="min-h-screen bg-white text-[#383c50] font-sans antialiased flex flex-col selection:bg-navy-800 selection:text-white">
      <a href="#container" className="krds-skip">
        본문 바로가기
      </a>

      <Header activeTab={activeTab} setActiveTab={setActiveTab} />

      <main id="container" className="flex-1 max-w-6xl w-full mx-auto px-4 sm:px-6 lg:px-8 pt-8 pb-12">
        {activeTab === "reports" ? (
          <ReportsTab />
        ) : activeTab === "archive" ? (
          <ArchiveTab />
        ) : (
          <CoverageTab />
        )}
      </main>

      <footer className="bg-navy-900">
        <div className="max-w-6xl mx-auto px-4 sm:px-6 lg:px-8 py-7 text-xs text-white/60 leading-relaxed">
          <p className="mb-2 text-sm font-semibold text-white/90">오늘의 교육동향 · 전북특별자치도교육청 정책기획과 빅데이터팀</p>
          <p>이 문서는 공개 보도자료를 AI로 요약·분석한 내부 검토 자료입니다. 적용 검토안은 확정된 정책이나 업무 지시가 아닙니다.</p>
          <p className="mt-1">보도자료 제목과 원문 링크의 저작권은 각 기관에 있습니다.</p>
        </div>
      </footer>

      <button
        type="button"
        onClick={() => window.scrollTo({ top: 0, behavior: "smooth" })}
        aria-label="맨 위로"
        className="fixed bottom-5 right-5 w-11 h-11 rounded-full bg-navy-800 text-white flex items-center justify-center shadow-md hover:bg-navy-700 transition-colors"
      >
        <ArrowUp className="w-5 h-5" />
      </button>
    </div>
  );
}
