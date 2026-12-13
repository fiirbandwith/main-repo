"use client";

import type { FeedbackSummary } from "@/types/festival";

export function FeedbackWindow({
  summary,
  connected,
  error,
}: {
  summary: FeedbackSummary | null;
  connected: boolean;
  error: string | null;
}) {
  const maxCategoryCount = Math.max(1, ...(summary?.categories.map((item) => item.count) ?? []));

  return (
    <section className="view-section feedback-ops-window" aria-label="Feedback Live — Pulse & Quality Check">
      <header className="feedback-ops-header">
        <div>
          <p>LIVE // FEEDBACK DE LA PARTICIPANȚI</p>
          <h2>PULSE &amp; QUALITY CHECK</h2>
        </div>
        <span className={`feedback-live-badge${connected ? " is-live" : ""}`}>
          {connected ? "WS LIVE" : "SE CONECTEAZĂ"}
        </span>
      </header>

      <div className="feedback-ops-stats">
        <article>
          <span>RAPOARTE · ULTIMA ORĂ</span>
          <strong>{summary?.total_reports ?? "—"}</strong>
        </article>
        <article>
          <span>RATING MEDIU</span>
          <strong>{summary?.average_rating == null ? "—" : `${summary.average_rating.toFixed(1)} / 5`}</strong>
        </article>
        <article>
          <span>ALERTE ACTIVE</span>
          <strong>{summary?.active_alerts.length ?? "—"}</strong>
        </article>
      </div>

      <div className="feedback-ops-grid">
        <section className="feedback-ops-card" aria-label="Feedback pe categorii">
          <h3>BAROMETRU PE CATEGORII</h3>
          {!summary ? (
            <p className="feedback-empty">{error ?? "Datele de feedback nu sunt disponibile."}</p>
          ) : (
            <div className="feedback-category-list">
              {summary.categories.map((item) => (
                <article key={item.category} className="feedback-category-row">
                  <div className="feedback-category-copy">
                    <strong>{item.label}</strong>
                    <span>{item.count} raportări · {item.average_rating == null ? "—" : `${item.average_rating.toFixed(1)}★`}</span>
                  </div>
                  <div className="feedback-bar-track" aria-hidden="true">
                    <div className="feedback-bar-fill" style={{ width: `${item.count / maxCategoryCount * 100}%` }} />
                  </div>
                </article>
              ))}
            </div>
          )}
        </section>

        <section className="feedback-ops-card" aria-label="Feedback pe zone">
          <h3>ZONE ȘI PROBLEME RECENTE</h3>
          {!summary?.issues.length ? (
            <p className="feedback-empty">{error ?? "Nu există raportări în ultima oră."}</p>
          ) : (
            <ul className="feedback-issue-list">
              {summary.issues.slice(0, 10).map((issue) => (
                <li key={`${issue.category}:${issue.zone_id}`}>
                  <div>
                    <strong>{issue.label} · {issue.zone_name}</strong>
                    <span>{issue.count} raportări · rating mediu {issue.average_rating.toFixed(1)} / 5</span>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="feedback-ops-card feedback-alert-card" aria-label="Alerte către echipe">
          <h3>ALERTE ECHIPE</h3>
          {!summary?.active_alerts.length ? (
            <p className="feedback-empty">Nicio problemă repetată activă.</p>
          ) : (
            <ul className="feedback-issue-list">
              {summary.active_alerts.map((alert) => (
                <li key={alert.id} role="alert">
                  <div>
                    <strong>{alert.target_team} · {alert.label} · {alert.zone_name}</strong>
                    <span>{alert.message}</span>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
      <p className="feedback-window-note">
        Barometrul include ultimele {summary?.window_minutes ?? 60} minute. Alertele se declanșează la cel puțin
        trei evaluări de 1–2 stele pentru aceeași categorie și zonă în 10 minute.
      </p>
    </section>
  );
}
