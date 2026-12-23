// 오늘의 교육동향 표지: 남색 바탕에 아침 해(오늘), 기사 줄(보도자료), 오르는 선(동향).
export function Logo({ className = "w-9 h-9" }: { className?: string }) {
  return (
    <svg viewBox="0 0 64 64" className={className} aria-hidden="true">
      <rect width="64" height="64" rx="14" fill="#023064" />
      <circle cx="45" cy="21" r="9" fill="#fecd20" />
      <rect x="12" y="15" width="20" height="5" rx="2.5" fill="#ffffff" />
      <rect x="12" y="26" width="14" height="4" rx="2" fill="#9db6e0" />
      <polyline
        points="12,49 24,40 33,44 50,31"
        fill="none"
        stroke="#ffffff"
        strokeWidth="5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <circle cx="50" cy="31" r="4" fill="#fecd20" />
    </svg>
  );
}
