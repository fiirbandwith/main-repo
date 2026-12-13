import SectionHead from "@/components/ui/SectionHead";
import type { ScheduleItem } from "@/lib/types";
import {
  detectConflicts,
  effectiveWindow,
  formatClock,
  type Slot,
  suggestSplit,
  WALK_MIN,
} from "./lineup";

interface Props {
  schedule: ScheduleItem[];
  favorites: string[];
  onToggleFavorite: (id: string) => void;
  canEnableNotifications: boolean;
  onEnableNotifications: () => void;
}

function timeRange(item: Slot): string {
  const window = effectiveWindow(item);
  return window ? `${formatClock(window.start)}–${formatClock(window.end)}` : item.time;
}

function ConflictCard({ a, b }: { a: Slot; b: Slot }) {
  const suggestion = suggestSplit(a, b);
  if (!suggestion) return null;

  return (
    <article className="card card-primary">
      <strong>
        Suprapunere: {a.title} × {b.title}
      </strong>
      {suggestion.kind === "same-stage" ? (
        <p className="detail-desc">
          Ambele apar pe {a.place} în același timp — probabil o eroare în program. Verifică la punctul Info.
        </p>
      ) : (
        <>
          <ol className="split-list">
            {suggestion.segments.map((segment) => (
              <li key={`${segment.item.id}-${segment.from}`}>
                {formatClock(segment.from)}–{formatClock(segment.to)} • {segment.item.title} ({segment.item.place})
              </li>
            ))}
          </ol>
          <p className="detail-desc">Include {WALK_MIN} min de mers între scene.</p>
        </>
      )}
    </article>
  );
}

export default function MyLineupSection({
  schedule,
  favorites,
  onToggleFavorite,
  canEnableNotifications,
  onEnableNotifications,
}: Props) {
  const mine = schedule
    .filter((item) => favorites.includes(item.id))
    .sort((a, b) => (effectiveWindow(a)?.start ?? 0) - (effectiveWindow(b)?.start ?? 0));

  return (
    <section id="sec-lineup" className="page-section">
      <SectionHead tag="03 // LINE-UP-UL MEU" title="PROGRAMUL TĂU PERSONAL" />

      <div className="card">
        {mine.length === 0 ? (
          <p className="detail-desc">Apasă ☆ lângă un moment din program ca să-l adaugi aici.</p>
        ) : (
          <ul className="lineup-list">
            {mine.map((item) => (
              <li key={item.id}>
                <strong className="text-secondary">{timeRange(item)}</strong>
                <span>
                  {item.title} • {item.place}{" "}
                  {item.delayMin > 0 && <span className="badge">+{item.delayMin} min</span>}
                </span>
                <button
                  type="button"
                  className="star-btn"
                  aria-label={`Scoate ${item.title} din line-up-ul meu`}
                  onClick={() => onToggleFavorite(item.id)}
                >
                  ★
                </button>
              </li>
            ))}
          </ul>
        )}

        {canEnableNotifications && (
          <button type="button" className="btn btn-secondary" onClick={onEnableNotifications}>
            Activează notificările
          </button>
        )}
      </div>

      {detectConflicts(mine).map(([a, b]) => (
        <ConflictCard key={`${a.id}|${b.id}`} a={a} b={b} />
      ))}
    </section>
  );
}
