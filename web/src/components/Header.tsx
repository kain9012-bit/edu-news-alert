import { useEffect, useState } from "react";
import type { ActiveTab } from "../types";
import { Logo } from "./Logo";

const TABS: { id: ActiveTab; label: string }[] = [
  { id: "reports", label: "오늘의 교육동향" },
  { id: "archive", label: "전국 보도자료" },
  { id: "coverage", label: "전북 언론 게재현황" },
];

// 방문자 수는 서버 함수(/api/visits)로 읽는다. GoatCounter 공개 카운터는 응답을
// 최대 4시간 캐시해 오늘 수치가 늦게 반영되기 때문이다. 함수가 없거나 실패하면
// 공개 카운터로 대체한다(로컬 개발·토큰 미설정 상황).
const GC_ROOT = "https://jbe-edu-trends.goatcounter.com/counter//.json";

// 한국 시간 기준 오늘 날짜(YYYY-MM-DD).
function kstToday(): string {
  return new Date(Date.now() + 9 * 3600 * 1000).toISOString().slice(0, 10);
}

const format = (value: number | null) =>
  typeof value === "number" ? value.toLocaleString("ko-KR") : null;

function VisitorCounts() {
  const [total, setTotal] = useState<string | null>(null);
  const [today, setToday] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    const apply = (d: string | null, t: string | null) => {
      if (!alive) return;
      setToday(d);
      setTotal(t);
    };

    // 1) 서버 함수 — 캐시 지연이 없어 오늘 수치가 바로 반영된다
    fetch("/api/visits")
      .then((r) => (r.ok ? r.json() : null))
      .then((live) => {
        if (live && typeof live.total === "number") {
          apply(format(live.today ?? null), format(live.total));
          return;
        }
        // 2) 공개 카운터 — '/' 경로만 읽어 탭 주소가 섞이지 않게 한다
        // (최대 4시간 캐시라 오늘 수치는 늦게 반영된다)
        const read = (query: string) =>
          fetch(`${GC_ROOT}${query}`)
            .then((r) => (r.ok ? r.json() : null))
            .then((d) => (d && typeof d.count === "string" ? d.count : null))
            .catch(() => null);
        const day = kstToday();
        return Promise.all([read(""), read(`?start=${day}&end=${day}`)]).then(([t, d]) =>
          apply(d, t),
        );
      })
      .catch(() => {});

    return () => {
      alive = false;
    };
  }, []);

  if (total === null && today === null) return null;
  return (
    <span className="shrink-0 text-xs text-slate-500 whitespace-nowrap">
      오늘 <b className="text-slate-700">{today ?? "-"}</b>
      <span className="mx-1.5 text-slate-300">·</span>
      누적 <b className="text-slate-700">{total ?? "-"}</b>
    </span>
  );
}

interface HeaderProps {
  activeTab: ActiveTab;
  setActiveTab: (tab: ActiveTab) => void;
}

export function Header({ activeTab, setActiveTab }: HeaderProps) {
  return (
    <>
    <header className="bg-white">
      <div className="max-w-6xl mx-auto px-4 sm:px-6 lg:px-8">
        <div className="flex items-center justify-between gap-3 pt-2 text-xs text-slate-500">
          <span className="min-w-0 truncate">공개 보도자료를 AI로 선별·분석한 내부 검토 자료</span>
          <VisitorCounts />
        </div>
        <button
          type="button"
          onClick={() => setActiveTab("reports")}
          className="flex items-center gap-3 py-3 text-left"
        >
          <Logo className="w-10 h-10 shrink-0" />
          <span className="leading-tight">
            <span className="block font-display text-xl sm:text-2xl text-navy-800 whitespace-nowrap">오늘의 교육동향</span>
            <span className="block text-[0.75rem] text-slate-500 whitespace-nowrap">전북특별자치도교육청 정책기획과 빅데이터팀</span>
          </span>
        </button>
      </div>
    </header>

      <nav aria-label="주 메뉴" className="bg-navy-800 sticky top-0 z-30">
        <ul className="max-w-6xl mx-auto px-2 sm:px-6 lg:px-8 flex" role="tablist">
          {TABS.map(({ id, label }) => {
            const on = activeTab === id;
            return (
              <li key={id} role="presentation" className="flex-1 sm:flex-none">
                <button
                  type="button"
                  role="tab"
                  aria-selected={on}
                  onClick={() => setActiveTab(id)}
                  className={`relative w-full text-center px-2 sm:px-6 py-3 text-sm sm:text-base font-semibold whitespace-nowrap transition-colors ${
                    on ? "text-white" : "text-white/70 hover:text-white"
                  }`}
                >
                  {label}
                  {on && <span aria-hidden="true" className="absolute left-3 right-3 sm:left-6 sm:right-6 bottom-0 h-[3px] bg-point" />}
                </button>
              </li>
            );
          })}
        </ul>
      </nav>
    </>
  );
}
