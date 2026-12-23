import { useEffect, useMemo, useState } from "react";
import { ChevronDown, ChevronRight, ExternalLink } from "lucide-react";
import type { ReportIndexEntry } from "../types";
import { DATA_BASE, fetchReportIndex, weekday } from "../lib/data";
import { PageHead } from "./PageHead";

// 지난 호가 계속 쌓여 목록이 끝없이 길어지므로,
// 맨 위에 가장 최근 호를 크게 두고 그 아래는 달별로 접어 둔다(가장 최근 달만 펼침).
function reportUrl(date: string): string {
  return `${DATA_BASE}reports/${date}.html`;
}

function Counts({ r }: { r: ReportIndexEntry }) {
  return (
    <span className="text-sm text-slate-600 break-keep">
      <span className="whitespace-nowrap">
        교육동향 <b className="text-slate-900">{r.trendCount}</b>건
      </span>
      {r.ownOfficeCount ? (
        <span className="whitespace-nowrap">
          {" · "}전북 <b className="text-slate-900">{r.ownOfficeCount}</b>건
        </span>
      ) : null}
    </span>
  );
}

export function ReportsTab() {
  const [index, setIndex] = useState<ReportIndexEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [open, setOpen] = useState<Set<string>>(new Set());

  useEffect(() => {
    fetchReportIndex().then((d) => {
      const sorted = (d?.reports || []).slice().sort((a, b) => (a.date < b.date ? 1 : -1));
      setIndex(sorted);
      if (sorted.length) setOpen(new Set([sorted[0].date.slice(0, 7)]));
      setLoading(false);
    });
  }, []);

  const latest = index[0];
  const months = useMemo(() => {
    const by = new Map<string, ReportIndexEntry[]>();
    for (const r of index.slice(1)) {
      const key = r.date.slice(0, 7);
      by.set(key, [...(by.get(key) || []), r]);
    }
    return [...by.entries()];
  }, [index]);

  const toggle = (key: string) =>
    setOpen((prev) => {
      const next = new Set(prev);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });

  if (loading) return <p className="text-slate-500 py-16 text-center">지난 호 목록을 불러오는 중…</p>;
  if (!latest) return <p className="text-slate-500 py-16 text-center">아직 발행된 지난 호가 없습니다.</p>;

  return (
    <div>
      <PageHead section="지난 호" title="오늘의 교육동향">
        날짜를 선택하면 그날 발행된 보고서가 새 탭으로 열립니다. 지금까지 {index.length}회 발행했습니다.
      </PageHead>

      <a
        href={reportUrl(latest.date)}
        target="_blank"
        rel="noopener noreferrer"
        className="group block mb-8 rounded-lg bg-navy-800 text-white px-5 sm:px-8 py-6 hover:bg-navy-700 transition-colors"
      >
        <span className="block text-sm text-white/70">가장 최근 호</span>
        <span className="mt-1 flex flex-wrap items-end gap-x-5 gap-y-2">
          <span className="font-display text-2xl sm:text-3xl whitespace-nowrap">
            {Number(latest.date.slice(5, 7))}월 <span className="text-point">{Number(latest.date.slice(8, 10))}일</span>
            <span className="text-white/60 text-lg"> ({weekday(latest.date)})</span>
          </span>
          <span className="text-sm text-white/80 pb-1">
            교육동향 <b className="text-white">{latest.trendCount}</b>건
            {latest.ownOfficeCount ? (
              <>
                {" · "}전북 <b className="text-white">{latest.ownOfficeCount}</b>건
              </>
            ) : null}
          </span>
          <span className="sm:ml-auto inline-flex items-center gap-1.5 rounded bg-point text-navy-900 px-3 py-1.5 text-sm font-bold whitespace-nowrap">
            보고서 보기 <ExternalLink className="w-4 h-4" />
          </span>
        </span>
      </a>

      <div className="space-y-3">
        {months.map(([key, rows]) => {
          const isOpen = open.has(key);
          const [y, m] = key.split("-");
          return (
            <section key={key} className="bg-white border-t-2 border-navy-800 border-x border-b border-x-line border-b-line">
              <button
                type="button"
                onClick={() => toggle(key)}
                aria-expanded={isOpen}
                className="w-full flex items-center gap-2 px-4 sm:px-5 py-3 text-left bg-head hover:bg-blue-100/60 transition-colors"
              >
                {isOpen ? (
                  <ChevronDown className="w-4 h-4 text-slate-400" />
                ) : (
                  <ChevronRight className="w-4 h-4 text-slate-400" />
                )}
                <span className="font-bold text-slate-800">
                  {y}년 {Number(m)}월
                </span>
                <span className="text-sm text-slate-400">· {rows.length}회</span>
              </button>
              {isOpen && (
                <ul className="border-t border-line divide-y divide-line">
                  {rows.map((r) => (
                    <li key={r.date}>
                      <a
                        href={reportUrl(r.date)}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="w-full flex items-center gap-4 px-4 sm:px-5 py-3 text-left hover:bg-slate-50 transition-colors"
                      >
                        <span className="text-blue-700 font-bold shrink-0 whitespace-nowrap">
                          {r.date}
                          <span className="text-slate-400 text-sm font-semibold"> ({weekday(r.date)})</span>
                        </span>
                        <span className="flex-1">
                          <Counts r={r} />
                        </span>
                        <ExternalLink className="w-4 h-4 text-slate-300 shrink-0 hidden sm:block" />
                      </a>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          );
        })}
      </div>
    </div>
  );
}
