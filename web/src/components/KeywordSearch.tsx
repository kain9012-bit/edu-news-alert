import { Search } from "lucide-react";
import type { KeywordMode } from "../lib/keywords";

// 검색창 앞에 '하나라도(OR) / 모두(AND)' 선택을 둔다. 기본은 하나라도.
export function KeywordSearch({
  label,
  value,
  onChange,
  mode,
  onModeChange,
  placeholder,
  className = "",
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  mode: KeywordMode;
  onModeChange: (m: KeywordMode) => void;
  placeholder: string;
  className?: string;
}) {
  const options: { id: KeywordMode; text: string; title: string }[] = [
    { id: "or", text: "하나라도", title: "키워드 중 하나만 들어가도 찾습니다(OR)" },
    { id: "and", text: "모두", title: "키워드가 모두 들어간 것만 찾습니다(AND)" },
  ];
  return (
    <div className={`flex flex-col gap-1 ${className}`}>
      <span className="text-xs font-bold text-slate-500">
        {label}
        <span className="ml-1.5 font-normal text-slate-400">쉼표(,)나 ;로 여러 개</span>
      </span>
      <div className="flex gap-2">
        <div role="radiogroup" aria-label="키워드 조건" className="flex shrink-0 h-10 rounded-lg border border-slate-200 bg-white p-0.5">
          {options.map((o) => (
            <button
              key={o.id}
              type="button"
              role="radio"
              aria-checked={mode === o.id}
              title={o.title}
              onClick={() => onModeChange(o.id)}
              className={`px-2.5 rounded-md text-sm whitespace-nowrap transition-colors ${
                mode === o.id ? "bg-navy-800 text-white font-semibold" : "text-slate-600 hover:text-slate-900"
              }`}
            >
              {o.text}
            </button>
          ))}
        </div>
        <span className="relative flex-1 min-w-0">
          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            value={value}
            onChange={(e) => onChange(e.target.value)}
            type="search"
            aria-label={label}
            placeholder={placeholder}
            className="w-full h-10 border border-slate-200 rounded-lg pl-9 pr-3 text-sm bg-white"
          />
        </span>
      </div>
    </div>
  );
}
