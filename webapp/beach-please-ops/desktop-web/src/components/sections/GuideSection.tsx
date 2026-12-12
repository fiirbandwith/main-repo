"use client";

import { useState, type FormEvent } from "react";
import SectionHead from "@/components/ui/SectionHead";
import { resolveGuideAnswer } from "@/lib/guide";
import type { GuideData } from "@/lib/types";

const QUICK_QUESTIONS = [
  { key: "intrare", label: "Unde este intrarea?" },
  { key: "bratara", label: "Cum încarc brățara?" },
  { key: "plaja", label: "Pot sta pe plajă?" },
  { key: "transport", label: "Cum ajung noaptea?" }
];

const PLACEHOLDER = "Alege o întrebare de mai sus pentru detalii imediate.";

export default function GuideSection({ guide }: { guide: GuideData }) {
  const [activeKey, setActiveKey] = useState<string | null>(null);
  const [answer, setAnswer] = useState(PLACEHOLDER);
  const [query, setQuery] = useState("");

  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!query.trim()) return;
    setActiveKey(null);
    setAnswer(resolveGuideAnswer(query, guide));
    setQuery("");
  };

  return (
    <section id="sec-ghid" className="page-section">
      <SectionHead tag="03 // GHID RAPID" title="RĂSPUNSURI PE LOC" />

      <div className="card guide-card">
        <p className="guide-intro">
          Selectează o întrebare frecventă sau caută un cuvânt-cheie (ex: <em>intrare, brățară, plajă, tren</em>):
        </p>

        <div className="quick-pills">
          {QUICK_QUESTIONS.map(({ key, label }) => (
            <button
              key={key}
              type="button"
              className={`pill-btn${activeKey === key ? " active" : ""}`}
              onClick={() => {
                setActiveKey(key);
                if (guide.answers[key]) setAnswer(guide.answers[key]);
              }}
            >
              {label}
            </button>
          ))}
        </div>

        <div className="guide-output" role="status" aria-live="polite">
          {answer}
        </div>

        <form className="guide-form" onSubmit={onSubmit}>
          <label htmlFor="guide-input" className="sr-only">
            Caută în ghidul festivalului
          </label>
          <input
            type="text"
            id="guide-input"
            className="text-input"
            placeholder="Scrie aici (ex: apă, program, parcare)..."
            autoComplete="off"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
          <button type="submit" className="btn btn-primary">
            CAUTĂ
          </button>
        </form>
      </div>
    </section>
  );
}
