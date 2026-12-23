// 오늘의 교육동향 표지: 겹쳐 놓은 신문(제호 띠·사진·기사 줄).
export function Logo({ className = "w-9 h-9" }: { className?: string }) {
  return (
    <svg viewBox="0 0 64 64" className={className} aria-hidden="true">
      <rect x="13" y="6" width="45" height="52" rx="5" fill="#2259c8" />
      <rect x="6" y="10" width="45" height="50" rx="5" fill="#ffffff" stroke="#023064" strokeWidth="3.5" />
      <rect x="12" y="16" width="33" height="7" rx="1.5" fill="#023064" />
      <rect x="12" y="28" width="15" height="13" rx="1.5" fill="#fecd20" />
      <rect x="30" y="28" width="15" height="3" rx="1.5" fill="#023064" />
      <rect x="30" y="33" width="15" height="3" rx="1.5" fill="#9db6e0" />
      <rect x="30" y="38" width="11" height="3" rx="1.5" fill="#9db6e0" />
      <rect x="12" y="46" width="33" height="3" rx="1.5" fill="#9db6e0" />
      <rect x="12" y="51" width="24" height="3" rx="1.5" fill="#9db6e0" />
    </svg>
  );
}
