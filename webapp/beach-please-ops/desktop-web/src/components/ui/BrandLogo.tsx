/** Logo vectorial BEACH, PLEASE! pentru cadranul Hero. */
export default function BrandLogo() {
  return (
    <div className="hero-logo-banner" aria-label="Logo BEACH, PLEASE! Costinești">
      <div className="bp-logo-lockup">
        <svg className="bp-logo-emblem" viewBox="0 0 64 64" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
          <defs>
            <linearGradient id="bpSunGrad" x1="32" y1="8" x2="32" y2="42" gradientUnits="userSpaceOnUse">
              <stop offset="0%" stopColor="#d4ff50" />
              <stop offset="55%" stopColor="#ff5ce1" />
              <stop offset="100%" stopColor="#f12aff" />
            </linearGradient>
          </defs>
          {/* Soare apus vaporwave cu dungi */}
          <circle cx="32" cy="26" r="16" fill="url(#bpSunGrad)" />
          <rect x="14" y="27" width="36" height="2.2" fill="#0d0914" />
          <rect x="14" y="32" width="36" height="3" fill="#0d0914" />
          <rect x="14" y="38" width="36" height="4" fill="#0d0914" />
          {/* Orizont & valuri stilizate */}
          <line x1="6" y1="42" x2="58" y2="42" stroke="#56ff50" strokeWidth="2.5" />
          <path d="M8 49L16 45L24 49L32 45L40 49L48 45L56 49" stroke="#f12aff" strokeWidth="2.4" />
          <path d="M10 56L18 52L26 56L34 52L42 56L54 52" stroke="#56ff50" strokeWidth="2" />
        </svg>

        <div className="bp-logo-words">
          <span className="bp-word-top">BEACH,</span>
          <span className="bp-word-bottom">PLEASE!</span>
        </div>
      </div>

      <div className="bp-logo-tag">
        <span>COSTINEȘTI</span>
        <span>FESTIVAL • RO</span>
      </div>
    </div>
  );
}
