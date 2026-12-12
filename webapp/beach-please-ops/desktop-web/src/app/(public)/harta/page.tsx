import FestivalMap from "@/components/map/FestivalMap";
import NavButton from "@/components/ui/NavButton";
import SectionHead from "@/components/ui/SectionHead";
import "maplibre-gl/dist/maplibre-gl.css";

export const metadata = { title: "Harta Festivalului — BEACH, PLEASE!" };

export default function MapPage() {
  return (
    <div className="content-container map-wide">
      <section className="page-section">
        <SectionHead tag="05 // ORIENTARE & PERIMETRU INTERACTIV" title="HARTA FESTIVALULUI" />

        <div className="card card-primary map-shell-card">
          <div className="map-toolbar">
            <span className="map-toolbar-left">
              <span className="status-dot" />
              <span>HARTĂ INTERACTIVĂ</span>
            </span>
            <span className="map-coords">COSTINEȘTI ARENA • 43.9424° N, 28.6353° E</span>
          </div>

          <div className="interactive-map-stage">
            <FestivalMap />
          </div>
        </div>

        <div className="footer-strip">
          <span>PAGINĂ DEDICATĂ HARTĂ • BEACH, PLEASE!</span>
          <NavButton href="/#sec-acasa" className="btn btn-secondary">
            ← ÎNAPOI LA PAGINA PRINCIPALĂ
          </NavButton>
        </div>
      </section>
    </div>
  );
}
