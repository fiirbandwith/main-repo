"use client";

import React from "react";

interface GhidWindowProps {
  guideAnswers: Record<string, string>;
  defaultGuideAnswer: string;
  onChangeAnswer: (key: string, val: string) => void;
  onChangeDefault: (val: string) => void;
}

const QUESTIONS = [
  { key: "intrare", title: "Unde este intrarea?" },
  { key: "bratara", title: "Cum încarc brățara?" },
  { key: "plaja", title: "Pot sta pe plajă?" },
  { key: "transport", title: "Cum ajung noaptea?" },
];

export function GhidWindow({
  guideAnswers,
  defaultGuideAnswer,
  onChangeAnswer,
  onChangeDefault,
}: GhidWindowProps) {
  return (
    <section className="view-section" aria-label="Fereastra Întrebări Frecvente">
      <div className="panel-box panel-box--full">
        <div className="panel-header">
          <span>4. ÎNTREBĂRI FRECVENTE</span>
          <span>GHID PUBLIC</span>
        </div>

        <div className="panel-scroll-body">
          {QUESTIONS.map((q) => (
            <div key={q.key} className="compact-item-card">
              <div className="field-stack">
                <label className="field-label-sm">{q.title}</label>
                <textarea
                  className="textarea-fit"
                  value={guideAnswers[q.key] || ""}
                  onChange={(e) => onChangeAnswer(q.key, e.target.value)}
                />
              </div>
            </div>
          ))}

          <div className="compact-item-card">
            <div className="field-stack">
              <label className="field-label-sm">Răspuns general (alte întrebări)</label>
              <textarea
                className="textarea-fit"
                value={defaultGuideAnswer}
                onChange={(e) => onChangeDefault(e.target.value)}
              />
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
