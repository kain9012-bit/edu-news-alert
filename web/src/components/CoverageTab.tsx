import { useEffect, useMemo, useState } from "react";
import { ChevronDown, ChevronRight, ExternalLink, FileText, Search } from "lucide-react";
import type { Coverage, CoverageItem } from "../types";
import { fetchCoverage } from "../lib/data";
import { DateRange } from "./DateRange";

// 도교육청 본청 부서가 아닌 곳(학교·교육지원청·직속기관 등)은 부서별 집계에서 '기타'로 묶는다.
const NON_OFFICE_DEPT = /(학교|유치원|교육지원청|도서관|교육원|연구원|연구정보원|수련원|교육문화관|과학관)$/;
// 부서 필터 순서: 도교육청 누리집 부서안내의 정식 순서(직속 → 정책국 → 교육국 → 행정국).
const DEPT_ORDER = [
  "대변인", "감사관", "전북교육인권센터",
  "정책기획과", "미래교육과", "학교안전과", "예산과", "교육협력과",
  "중등교육과", "유초등특수교육과", "교원인사과", "문예체건강과", "창의인재교육과", "민주시민교육과",
  "총무과", "행정과", "재무과", "노사협력과", "시설과",
];
function deptGroup(name?: string | null): string {
  if (!name) return "미확인";
  return NON_OFFICE_DEPT.test(name) ? "기타" : name;
}

// 도넛 그래프 반지름 46 기준 원둘레.
const DONUT_CIRC = 2 * Math.PI * 46;

function Stat({ label, value, accent }: { label: string; value: string; accent?: boolean }) {
  return (
    <div className="bg-slate-50 rounded-lg p-3">
      <p className="text-xs text-slate-500 break-keep">{label}</p>
      <p className={`text-lg sm:text-xl font-bold ${accent ? "text-blue-700" : "text-slate-900"}`}>
        {value}
      </p>
    </div>
  );
}

function ReleaseRow({ item }: { item: CoverageItem }) {
  const [open, setOpen] = useState(false);
  const covered = item.articleCount > 0;
  return (
    <li className="border-b border-slate-100 last:border-0">
      <div className="flex items-start">
      <button
        type="button"
        onClick={() => covered && setOpen((v) => !v)}
        className={`min-w-0 flex-1 text-left pl-4 pr-2 py-3 flex items-start gap-3 ${
          covered ? "hover:bg-slate-50 cursor-pointer" : "cursor-default"
        }`}
        aria-expanded={open}
      >
        <span className="shrink-0 mt-0.5 w-4 text-slate-400">
          {covered ? (
            open ? <ChevronDown className="w-4 h-4" /> : <ChevronRight className="w-4 h-4" />
          ) : null}
        </span>

        <span className="min-w-0 flex-1">
          <span className="block text-slate-800 break-keep">{item.title}</span>
          <span className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-slate-500">
            <span className="whitespace-nowrap">{item.date}</span>
            {item.department && (
              <span className="px-1.5 py-0.5 rounded bg-blue-50 text-blue-700 font-bold whitespace-nowrap">
                {item.department}
              </span>
            )}
            {/* 모바일에선 제목 폭을 넓히려고 게재 표시를 아래 줄로 내린다. */}
            <span
              className={`sm:hidden font-bold px-2 py-0.5 rounded-full whitespace-nowrap ${
                covered ? "bg-green-50 text-green-700" : "bg-slate-100 text-slate-400"
              }`}
            >
              {covered ? `게재 ${item.articleCount}` : "확인 안 됨"}
            </span>
          </span>
        </span>

        <span
          className={`hidden sm:inline shrink-0 text-xs font-bold px-2 py-0.5 rounded-full whitespace-nowrap ${
            covered ? "bg-green-50 text-green-700" : "bg-slate-100 text-slate-400"
          }`}
        >
          {covered ? `게재 ${item.articleCount}` : "확인 안 됨"}
        </span>
      </button>
      {item.url && (
        <a
          href={item.url}
          target="_blank"
          rel="noopener noreferrer"
          title="교육청 누리집의 보도자료 게시글로 이동"
          className="shrink-0 mt-2.5 mr-3 inline-flex items-center gap-1 px-2 py-0.5 rounded-md border border-blue-200 bg-white text-xs font-bold text-blue-700 whitespace-nowrap hover:bg-blue-50 hover:border-blue-300"
        >
          <FileText className="w-3.5 h-3.5" aria-hidden />
          <span className="hidden sm:inline">게시글 바로가기</span>
          <span className="sm:hidden">게시글</span>
        </a>
      )}
      </div>

      {open && covered && (
        <ul className="mb-3 ml-11 mr-4 pl-4 border-l-2 border-slate-100 space-y-1.5">
          {item.articles.map((a, i) => (
            <li key={`${a.url}-${i}`} className="text-sm flex flex-wrap items-baseline gap-x-2">
              <span className="font-bold text-slate-500 whitespace-nowrap">{a.publisher}</span>
              <a
                href={a.url}
                target="_blank"
                rel="noopener noreferrer"
                className="text-slate-700 hover:text-blue-700 hover:underline break-keep inline-flex items-baseline gap-1"
              >
                {a.title}
                <ExternalLink className="w-3 h-3 shrink-0 self-center text-slate-300" />
              </a>
              {a.publishedAt && (
                <span className="text-xs text-slate-400 whitespace-nowrap">{a.publishedAt}</span>
              )}
            </li>
          ))}
        </ul>
      )}
    </li>
  );
}

export function CoverageTab() {
  const [data, setData] = useState<Coverage | null>(null);
  const [loading, setLoading] = useState(true);
  const [q, setQ] = useState("");
  const [range, setRange] = useState({ from: "", to: "" });
  const [dept, setDept] = useState("all");
  const [uncoveredOnly, setUncoveredOnly] = useState(false);
  const [statsOpen, setStatsOpen] = useState(false);

  useEffect(() => {
    fetchCoverage().then((d) => {
      setData(d);
      setLoading(false);
    });
  }, []);

  const items = data?.items || [];

  const depts = useMemo(() => {
    const names = new Set<string>();
    for (const it of items) if (it.department) names.add(deptGroup(it.department));
    // 도교육청 정식 순서(누리집 부서안내) → 그 밖의 부서(가나다) → '기타' 맨 뒤.
    const rank = (n: string) => {
      if (n === "기타") return 1e4;
      const i = DEPT_ORDER.indexOf(n);
      return i >= 0 ? i : 1e3;
    };
    return [...names].sort((a, b) => rank(a) - rank(b) || (a < b ? -1 : a > b ? 1 : 0));
  }, [items]);

  // 날짜 입력의 선택 가능 범위는 실제 자료가 있는 구간으로 제한한다.
  const bounds = useMemo(() => {
    const dates = items.map((it) => it.date).filter(Boolean).sort();
    return { min: dates[0] || "", max: dates[dates.length - 1] || "" };
  }, [items]);

  const filtered = useMemo(() => {
    const query = q.trim().toLowerCase();
    return items.filter((it) => {
      if (range.from && it.date < range.from) return false;
      if (range.to && it.date > range.to) return false;
      if (dept !== "all" && deptGroup(it.department) !== dept) return false;
      if (uncoveredOnly && it.articleCount > 0) return false;
      if (!query) return true;
      if (it.title.toLowerCase().includes(query)) return true;
      return it.articles.some(
        (a) =>
          a.title.toLowerCase().includes(query) || a.publisher.toLowerCase().includes(query)
      );
    });
  }, [items, q, dept, uncoveredOnly, range]);

  // 아래 통계 패널도 지금 보고 있는 조건을 그대로 따른다.
  const publisherStats = useMemo(() => {
    const counts = new Map<string, number>();
    for (const it of filtered)
      for (const a of it.articles) counts.set(a.publisher, (counts.get(a.publisher) || 0) + 1);
    return [...counts.entries()]
      .map(([name, count]) => ({ name, count }))
      .sort((a, b) => b.count - a.count || (a.name < b.name ? -1 : 1));
  }, [filtered]);

  const deptStats = useMemo(() => {
    const rows = new Map<string, { releaseCount: number; coveredCount: number; articleCount: number }>();
    for (const it of filtered) {
      const name = deptGroup(it.department);
      const row = rows.get(name) || { releaseCount: 0, coveredCount: 0, articleCount: 0 };
      row.releaseCount += 1;
      row.articleCount += it.articleCount;
      if (it.articleCount > 0) row.coveredCount += 1;
      rows.set(name, row);
    }
    return [...rows.entries()]
      .map(([name, row]) => ({ name, ...row }))
      // 순위는 부서가 배포한 보도자료 건수 기준으로 매긴다.
      .sort(
        (a, b) =>
          b.releaseCount - a.releaseCount ||
          b.articleCount - a.articleCount ||
          (a.name < b.name ? -1 : 1)
      );
  }, [filtered]);

  // 일별 보도자료 배포 건수 추이(빈 날은 0으로 채워 흐름을 그대로 보여준다).
  const dailyStats = useMemo(() => {
    const byDay = new Map<string, number>();
    for (const it of filtered) {
      if (it.date) byDay.set(it.date, (byDay.get(it.date) || 0) + 1);
    }
    const keys = [...byDay.keys()].sort();
    if (!keys.length) return [] as { key: string; label: string; count: number; monday: boolean }[];
    const out: { key: string; label: string; count: number; monday: boolean }[] = [];
    const cursor = new Date(`${keys[0]}T00:00:00+09:00`);
    const last = new Date(`${keys[keys.length - 1]}T00:00:00+09:00`);
    while (cursor <= last) {
      const key = cursor.toISOString().slice(0, 10);
      const [, m, dd] = key.split("-");
      out.push({
        key,
        label: `${Number(m)}/${Number(dd)}`,
        count: byDay.get(key) || 0,
        monday: (cursor.getDay() + 6) % 7 === 0,
      });
      cursor.setDate(cursor.getDate() + 1);
    }
    return out;
  }, [filtered]);
  const dailyMax = Math.max(1, ...dailyStats.map((d) => d.count));

  // 부서별 보도자료 수 도넛. 부서를 빼거나 묶지 않고 모두 보여 주고,
  // 본청 밖(학교·교육지원청 등) '기타'와 '미확인'만 맨 뒤에 둔다.
  const donutData = useMemo(() => {
    const palette = [
      "#256ef4", "#0b50d0", "#4c87f6", "#228738", "#9e6a00",
      "#d95f5f", "#7a5fd9", "#2a9d8f", "#b1518e", "#e07b39",
      "#3f8f5f", "#c2a100", "#5a6fd6", "#c4466b", "#1f7a8c",
      "#8c5a3c", "#6b8e23", "#a05ec4", "#d17a9e", "#4a6378",
    ];
    const tail = (n: string) => (n === "기타" ? 2 : n === "미확인" ? 3 : 0);
    const rows = [...deptStats]
      .sort((a, b) => tail(a.name) - tail(b.name))
      .map((d) => ({
        name: d.name === "기타" ? "기타(학교·교육지원청 등)" : d.name,
        count: d.releaseCount,
      }));
    const total = rows.reduce((s, r) => s + r.count, 0);
    let offset = 0;
    const slices = rows.map((r, i) => {
      const length = total ? (r.count / total) * DONUT_CIRC : 0;
      const color = r.name.startsWith("기타") || r.name === "미확인" ? "#8a949e" : palette[i % palette.length];
      const slice = { ...r, color, length, offset };
      offset += length;
      return slice;
    });
    return { total, slices };
  }, [deptStats]);

  if (loading) return <p className="text-slate-500 py-16 text-center">언론 게재현황을 불러오는 중…</p>;
  if (!data || !items.length)
    return (
      <p className="text-slate-500 py-16 text-center">
        아직 수집된 언론 보도 자료가 없습니다.
      </p>
    );

  // 통계는 지금 보고 있는 조건(기간·부서)에 맞춰 계산한다.
  const shown = {
    releases: filtered.length,
    covered: filtered.filter((it) => it.articleCount > 0).length,
    articles: filtered.reduce((sum, it) => sum + it.articleCount, 0),
  };
  const rate = shown.releases ? Math.round((shown.covered / shown.releases) * 100) : 0;

  return (
    <div>
      <div className="mb-4">
        <h1 className="text-2xl font-bold text-slate-900">전북 언론 게재현황</h1>
        <p className="text-slate-500 text-sm mt-1 break-keep">
          전북교육청 보도자료를 어느 언론사가 기사로 다뤘는지 모아봅니다. 제목을 누르면 기사 목록이 열립니다.
        </p>
      </div>

      <div className="grid grid-cols-3 gap-2 sm:gap-3 mb-5">
        <Stat label="보도자료" value={`${shown.releases}건`} />
        <Stat label="게재율" value={`${rate}%`} accent />
        <Stat label="게재 기사" value={`${shown.articles}건`} />
      </div>

      <div className="bg-white border border-slate-200 rounded-xl p-3 sm:p-4 flex flex-wrap items-end gap-3 mb-5">
        <DateRange from={range.from} to={range.to} min={bounds.min} max={bounds.max} onChange={setRange} />
        <label className="flex flex-col gap-1 flex-1 min-w-0 sm:flex-none">
          <span className="text-xs font-bold text-slate-500">부서</span>
          <select
            value={dept}
            onChange={(e) => setDept(e.target.value)}
            className="w-full h-10 border border-slate-200 rounded-lg px-3 text-sm bg-white sm:max-w-[180px]"
          >
            <option value="all">전체 부서</option>
            {depts.map((d) => (
              <option key={d} value={d}>{d}</option>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-1 w-full sm:w-auto sm:flex-1 sm:min-w-[180px]">
          <span className="text-xs font-bold text-slate-500">검색</span>
          <span className="relative">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              value={q}
              onChange={(e) => setQ(e.target.value)}
              type="search"
              placeholder="보도자료 제목, 기사 제목, 언론사"
              className="w-full h-10 border border-slate-200 rounded-lg pl-9 pr-3 text-sm"
            />
          </span>
        </label>
        <label className="inline-flex items-center gap-2 h-10 text-sm text-slate-700 whitespace-nowrap w-full sm:w-auto">
          <input
            type="checkbox"
            checked={uncoveredOnly}
            onChange={(e) => setUncoveredOnly(e.target.checked)}
            className="w-4 h-4 accent-blue-600"
          />
          확인 안 된 자료만
        </label>
      </div>

      <div className="mb-5">
        <button
          type="button"
          onClick={() => setStatsOpen((v) => !v)}
          aria-expanded={statsOpen}
          className="w-full flex items-center gap-2 px-4 py-3 bg-white border border-slate-200 rounded-xl text-left hover:bg-slate-50 transition-colors"
        >
          {statsOpen ? (
            <ChevronDown className="w-4 h-4 text-slate-400 shrink-0" />
          ) : (
            <ChevronRight className="w-4 h-4 text-slate-400 shrink-0" />
          )}
          <span className="font-bold text-slate-800">보도자료 추이 · 부서별 비중</span>
          <span className="ml-auto text-xs text-slate-400 whitespace-nowrap">
            부서 {deptStats.length}곳
          </span>
        </button>
        {statsOpen && (
          <div className="mt-3">
            <div className="grid gap-4 sm:grid-cols-2">
        <section className="bg-white border border-slate-200 rounded-xl p-4 flex flex-col">
          <h2 className="text-sm font-bold text-blue-700 border-b-2 border-blue-100 pb-1.5 mb-3">
            일별 보도자료 수 추이
          </h2>
          {dailyStats.length ? (
            <div className="flex-1 flex flex-col">
              <div className="relative flex-1 min-h-36 w-full">
                {/* 그래프 본체: 패널 폭에 맞춰 늘어난다 */}
                <svg
                  viewBox="0 0 100 100"
                  preserveAspectRatio="none"
                  className="absolute inset-0 w-full h-full"
                  aria-hidden
                >
                  {dailyStats.map((d, i) =>
                    d.monday ? (
                      <line
                        key={`g-${d.key}`}
                        x1={(i / Math.max(1, dailyStats.length - 1)) * 100}
                        x2={(i / Math.max(1, dailyStats.length - 1)) * 100}
                        y1="2" y2="100"
                        stroke="#e6e8ea" strokeWidth="1" vectorEffect="non-scaling-stroke"
                      />
                    ) : null
                  )}
                  <polygon
                    fill="#256ef4" opacity="0.08" stroke="none"
                    points={`0,100 ${dailyStats
                      .map((d, i) =>
                        `${(i / Math.max(1, dailyStats.length - 1)) * 100},${100 - (d.count / dailyMax) * 92}`
                      )
                      .join(" ")} 100,100`}
                  />
                  <polyline
                    fill="none" stroke="#256ef4" strokeWidth="2"
                    strokeLinejoin="round" strokeLinecap="round" vectorEffect="non-scaling-stroke"
                    points={dailyStats
                      .map((d, i) =>
                        `${(i / Math.max(1, dailyStats.length - 1)) * 100},${100 - (d.count / dailyMax) * 92}`
                      )
                      .join(" ")}
                  />
                  <line x1="0" y1="100" x2="100" y2="100" stroke="#cdd1d5" strokeWidth="1" vectorEffect="non-scaling-stroke" />
                </svg>
                {/* 점(HTML이라 비율 왜곡 없음) + 날짜·건수 툴팁 */}
                {dailyStats.map((d, i) =>
                  d.count ? (
                    <span
                      key={`p-${d.key}`}
                      title={`${d.key} · ${d.count}건`}
                      className="absolute w-2 h-2 rounded-full bg-blue-700 -translate-x-1/2 translate-y-1/2 hover:scale-150 transition-transform"
                      style={{
                        left: `${(i / Math.max(1, dailyStats.length - 1)) * 100}%`,
                        bottom: `${(d.count / dailyMax) * 92}%`,
                      }}
                    />
                  ) : null
                )}
                {/* 최고점 값 */}
                {dailyStats.map((d, i) =>
                  d.count === dailyMax ? (
                    <span
                      key={`m-${d.key}`}
                      className="absolute -translate-x-1/2 text-[11px] font-bold text-blue-700"
                      style={{
                        left: `${(i / Math.max(1, dailyStats.length - 1)) * 100}%`,
                        bottom: `calc(${(d.count / dailyMax) * 92}% + 8px)`,
                      }}
                    >
                      {d.count}
                    </span>
                  ) : null
                )}
              </div>
              {/* 날짜 라벨(월요일) */}
              <div className="relative h-4 w-full mt-1 shrink-0">
                {dailyStats.map((d, i) =>
                  d.monday ? (
                    <span
                      key={`l-${d.key}`}
                      className="absolute -translate-x-1/2 text-[10px] text-slate-400 whitespace-nowrap"
                      style={{ left: `${(i / Math.max(1, dailyStats.length - 1)) * 100}%` }}
                    >
                      {d.label}
                    </span>
                  ) : null
                )}
              </div>
            </div>
          ) : (
            <p className="text-sm text-slate-400 py-8 text-center">표시할 자료가 없습니다.</p>
          )}
          <p className="mt-3 text-xs text-slate-400 break-keep">
            날짜별 배포 건수이며, 세로 눈금은 월요일입니다. 점에 마우스를 올리면 날짜와 건수가 표시됩니다.
          </p>
        </section>

        <section className="bg-white border border-slate-200 rounded-xl p-4">
          <h2 className="text-sm font-bold text-blue-700 border-b-2 border-blue-100 pb-1.5 mb-3">
            부서별 보도자료 비중
          </h2>
          {donutData.total ? (
            <div className="flex flex-wrap items-center gap-4">
              <svg viewBox="0 0 120 120" className="w-36 h-36 shrink-0" role="img" aria-label="부서별 보도자료 비중">
                {donutData.slices.map((sl) => (
                  <circle
                    key={sl.name}
                    cx="60" cy="60" r="46" fill="none"
                    stroke={sl.color} strokeWidth="20"
                    strokeDasharray={`${sl.length} ${DONUT_CIRC - sl.length}`}
                    strokeDashoffset={-sl.offset}
                    transform="rotate(-90 60 60)"
                  >
                    <title>{`${sl.name} ${sl.count}건`}</title>
                  </circle>
                ))}
                <text x="60" y="57" textAnchor="middle" className="fill-slate-900" fontSize="15" fontWeight="700">
                  {donutData.total}건
                </text>
                <text x="60" y="72" textAnchor="middle" className="fill-slate-400" fontSize="9">
                  보도자료
                </text>
              </svg>
              <ul className="flex-1 min-w-[150px] space-y-1">
                {donutData.slices.map((sl) => (
                  <li key={sl.name} className="flex items-center gap-2 text-sm">
                    <span className="w-2.5 h-2.5 rounded-sm shrink-0" style={{ background: sl.color }} aria-hidden />
                    <span className="flex-1 min-w-0 truncate text-slate-700">{sl.name}</span>
                    <span className="font-bold text-slate-900 tabular-nums">{sl.count}건</span>
                  </li>
                ))}
              </ul>
            </div>
          ) : (
            <p className="text-sm text-slate-400 py-8 text-center">표시할 자료가 없습니다.</p>
          )}
          <p className="mt-3 text-xs text-slate-400 break-keep">
            부서는 보도자료 게시판에 표시된 담당 부서를 따릅니다.
          </p>
        </section>
            </div>
          </div>
        )}
      </div>
      <ul className="bg-white border border-slate-200 rounded-xl overflow-hidden mb-6">
        {filtered.length ? (
          filtered.map((it) => <ReleaseRow key={it.newsId} item={it} />)
        ) : (
          <li className="px-4 py-10 text-center text-slate-500">조건에 맞는 자료가 없습니다.</li>
        )}
      </ul>
    </div>
  );
}
