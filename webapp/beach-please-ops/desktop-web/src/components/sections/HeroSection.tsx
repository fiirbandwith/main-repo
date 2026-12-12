import BrandLogo from "@/components/ui/BrandLogo";
import NavButton from "@/components/ui/NavButton";
import type { Highlight } from "@/lib/types";

export default function HeroSection({ highlights }: { highlights: Highlight[] }) {
  return (
    <section id="sec-acasa" className="page-section">
      <div className="hero-layout">
        <article className="card card-primary">
          <BrandLogo />

          <div className="eyebrow">
            <span className="status-dot" />
            <span>EDIȚIA DE VARĂ • MAREA NEAGRĂ</span>
          </div>

          <h1 className="hero-title">
            APUS PE PLAJĂ.
            <br />
            <span className="text-primary">NOAPTE</span> DE <span className="text-secondary">FESTIVAL.</span>
          </h1>

          <p className="hero-lead">
            Ghidul tău rapid pentru Costinești: orele concertelor, zonele de relaxare pe nisip și informații utile ca să
            te bucuri de festival fără griji.
          </p>

          <div className="hero-actions">
            <NavButton href="/#sec-program" className="btn btn-primary">
              VEZI PROGRAMUL ZILEI →
            </NavButton>
            <NavButton href="/harta" className="btn btn-secondary">
              VEZI HARTA
            </NavButton>
          </div>
        </article>

        <aside className="card card-secondary">
          <div className="card-header">
            <span>REPERE AZI</span>
            <span className="badge">LIVE</span>
          </div>
          <ul className="highlights-list">
            {highlights.map((item) => (
              <li key={item.time}>
                <strong className="text-secondary">{item.time}</strong> — {item.text}
              </li>
            ))}
          </ul>
          <div className="tip-box">
            💡 <strong>Sfat rapid:</strong> Încarcă-ți brățara din timp ca să eviți cozile la bar.
          </div>
        </aside>
      </div>
    </section>
  );
}
