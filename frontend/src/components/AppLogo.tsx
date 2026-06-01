type Props = {
  className?: string;
};

export function AppLogo({ className = "h-12 w-12" }: Props) {
  return (
    <div className={`${className} pion-logo relative shrink-0 overflow-hidden rounded-2xl`} aria-hidden="true">
      <svg viewBox="0 0 64 64" role="img" className="h-full w-full">
        <defs>
          <linearGradient id="pion-mark-bg" x1="9" y1="7" x2="57" y2="59" gradientUnits="userSpaceOnUse">
            <stop stopColor="#F8FBFF" />
            <stop offset="0.48" stopColor="#D9EEFF" />
            <stop offset="1" stopColor="#B9C7FF" />
          </linearGradient>
          <linearGradient id="pion-mark-stroke" x1="14" y1="12" x2="52" y2="55" gradientUnits="userSpaceOnUse">
            <stop stopColor="#0F172A" />
            <stop offset="1" stopColor="#2563EB" />
          </linearGradient>
          <radialGradient id="pion-spark" cx="0" cy="0" r="1" gradientUnits="userSpaceOnUse" gradientTransform="translate(47 16) rotate(90) scale(11)">
            <stop stopColor="#FFE8A3" />
            <stop offset="1" stopColor="#F59E0B" stopOpacity="0" />
          </radialGradient>
        </defs>
        <rect x="2" y="2" width="60" height="60" rx="18" fill="url(#pion-mark-bg)" />
        <rect x="2.75" y="2.75" width="58.5" height="58.5" rx="17.25" fill="white" fillOpacity="0.16" stroke="white" strokeOpacity="0.72" strokeWidth="1.5" />
        <path d="M17 20.5C17 18.6 18.6 17 20.5 17H36C43.2 17 48 21.1 48 27.4C48 33.8 43.2 37.9 36 37.9H27.7V47H17V20.5Z" fill="white" fillOpacity="0.7" />
        <path d="M25 25.6H35.5C38.6 25.6 40.3 27 40.3 29.2C40.3 31.5 38.6 32.9 35.5 32.9H25V25.6Z" fill="#0F172A" fillOpacity="0.88" />
        <path d="M17 47V20.5C17 18.6 18.6 17 20.5 17H36C43.2 17 48 21.1 48 27.4C48 33.8 43.2 37.9 36 37.9H27.7" fill="none" stroke="url(#pion-mark-stroke)" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" />
        <path d="M13.5 25.5H9.5V17.5H17.5" fill="none" stroke="#2563EB" strokeOpacity="0.72" strokeWidth="2" strokeLinecap="round" />
        <path d="M50.5 38.5H54.5V46.5H46.5" fill="none" stroke="#2563EB" strokeOpacity="0.56" strokeWidth="2" strokeLinecap="round" />
        <circle cx="47" cy="16" r="10" fill="url(#pion-spark)" />
        <path d="M47 10.5L48.6 14.4L52.5 16L48.6 17.6L47 21.5L45.4 17.6L41.5 16L45.4 14.4L47 10.5Z" fill="#F59E0B" />
        <path d="M14 12.5C23 8.5 40.5 8 52 18" fill="none" stroke="white" strokeOpacity="0.46" strokeWidth="2" strokeLinecap="round" />
      </svg>
    </div>
  );
}
