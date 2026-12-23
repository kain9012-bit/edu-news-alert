import type { ReactNode } from "react";

// 각 탭 첫머리: 위치 표시 → 큰 제목 → 가는 구분선 → 설명.
export function PageHead({ section, title, children }: { section: string; title: string; children?: ReactNode }) {
  return (
    <div className="mb-6">
      <p className="text-xs text-slate-500">
        오늘의 교육동향 <span className="mx-1 text-slate-300">›</span>
        <b className="text-slate-700 font-semibold">{section}</b>
      </p>
      <h1 className="mt-3 font-display text-[1.75rem] sm:text-[2.125rem] leading-tight text-navy-900">{title}</h1>
      <hr className="mt-4 border-0 border-t border-rule" />
      {children ? <div className="mt-3 text-sm text-slate-600 break-keep">{children}</div> : null}
    </div>
  );
}

// 숫자 요약: 회색 상자 셋 대신 위아래 선으로 묶은 한 줄 표.
export function StatStrip({ items }: { items: { label: string; value: string; accent?: boolean }[] }) {
  return (
    <dl className="grid grid-cols-3 mb-6 border-y-2 border-navy-800">
      {items.map((it, i) => (
        <div key={it.label} className={`px-3 sm:px-5 py-3 ${i ? "border-l border-line" : ""}`}>
          <dt className="text-xs text-slate-500 break-keep">{it.label}</dt>
          <dd className={`mt-0.5 font-display text-xl sm:text-2xl ${it.accent ? "text-blue-600" : "text-navy-900"}`}>
            {it.value}
          </dd>
        </div>
      ))}
    </dl>
  );
}
