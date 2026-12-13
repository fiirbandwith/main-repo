"use client";

import { useState, type FormEvent } from "react";
import { opsApi } from "@/lib/api";
import type { Zone } from "@/lib/types";
import type { FeedbackCategory } from "@/types/festival";

const CATEGORIES: Array<{ value: FeedbackCategory; label: string }> = [
  { value: "audio", label: "Audio / Sunet" },
  { value: "toilets", label: "Curățenie toalete" },
  { value: "climate", label: "Temperatură / Ventilație" },
  { value: "staff", label: "Atitudine staff" },
  { value: "suggestion", label: "Sugestie generală" },
];

const RATING_LABELS = ["Foarte slab", "Slab", "Acceptabil", "Bun", "Excelent"];

function distanceMeters(
  latitude: number,
  longitude: number,
  zone: Zone
): number {
  const [zoneLongitude, zoneLatitude] = zone.coords;
  const radians = (degrees: number) => degrees * Math.PI / 180;
  const latDelta = radians(zoneLatitude - latitude);
  const lngDelta = radians(zoneLongitude - longitude);
  const a = Math.sin(latDelta / 2) ** 2
    + Math.cos(radians(latitude)) * Math.cos(radians(zoneLatitude)) * Math.sin(lngDelta / 2) ** 2;
  return 6_371_000 * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
}

function nearestZone(latitude: number, longitude: number, zones: Zone[]): Zone | null {
  return zones.reduce<{ zone: Zone | null; distance: number }>(
    (nearest, zone) => {
      if (!Number.isFinite(zone.coords[0]) || !Number.isFinite(zone.coords[1])) return nearest;
      const distance = distanceMeters(latitude, longitude, zone);
      return distance < nearest.distance ? { zone, distance } : nearest;
    },
    { zone: null, distance: Number.POSITIVE_INFINITY }
  ).zone;
}

function getDevicePosition(): Promise<GeolocationPosition> {
  return new Promise((resolve, reject) => {
    if (!navigator.geolocation) {
      reject(new Error("Browserul nu oferă acces la locație."));
      return;
    }
    navigator.geolocation.getCurrentPosition(resolve, reject, {
      enableHighAccuracy: true,
      timeout: 10_000,
      maximumAge: 60_000,
    });
  });
}

export default function FeedbackForm({ zones }: { zones: Zone[] }) {
  const [category, setCategory] = useState<FeedbackCategory>("audio");
  const [rating, setRating] = useState(5);
  const [zoneId, setZoneId] = useState("");
  const [comment, setComment] = useState("");
  const [manualLocation, setManualLocation] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [message, setMessage] = useState<{ kind: "success" | "error"; text: string } | null>(null);

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setMessage(null);
    setSubmitting(true);

    try {
      let selectedZone = zones.find((zone) => zone.code === zoneId);
      if (!selectedZone && !manualLocation) {
        try {
          const position = await getDevicePosition();
          selectedZone = nearestZone(position.coords.latitude, position.coords.longitude, zones) ?? undefined;
          if (selectedZone) {
            setZoneId(selectedZone.code);
          }
        } catch {
          setManualLocation(true);
          setMessage({
            kind: "error",
            text: "Nu am putut detecta locația. Alege zona festivalului pentru a atașa locul raportării.",
          });
          return;
        }
      }

      if (!selectedZone) {
        setManualLocation(true);
        setMessage({ kind: "error", text: "Selectează zona în care te afli." });
        return;
      }

      await opsApi.submitFeedback({
        category,
        rating,
        zone_id: selectedZone.code,
        zone_name: selectedZone.name,
        comment: comment.trim(),
      });
      setComment("");
      setMessage({ kind: "success", text: "Mulțumim! Feedback-ul a fost trimis." });
    } catch (reason) {
      setMessage({
        kind: "error",
        text: reason instanceof Error ? reason.message : "Feedback-ul nu a putut fi trimis.",
      });
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <section id="sec-feedback" className="page-section live-feedback-section" aria-labelledby="feedback-title">
      <div className="live-feedback-intro">
        <p className="live-feedback-kicker">05 // PULSE &amp; QUALITY CHECK</p>
        <h2 id="feedback-title">CUM E EXPERIENȚA TA?</h2>
        <p>Trimite rapid un feedback. Zona este detectată automat, iar echipa poate interveni mai repede.</p>
      </div>

      <form className="live-feedback-form" onSubmit={(event) => void submit(event)}>
        <label className="live-feedback-field">
          <span>Ce vrei să semnalezi?</span>
          <select value={category} onChange={(event) => setCategory(event.target.value as FeedbackCategory)}>
            {CATEGORIES.map((item) => (
              <option key={item.value} value={item.value}>{item.label}</option>
            ))}
          </select>
        </label>

        <fieldset className="live-feedback-rating">
          <legend>Evaluare: {RATING_LABELS[rating - 1]} ({rating}/5)</legend>
          <div role="group" aria-label="Alege un rating de la 1 la 5">
            {RATING_LABELS.map((label, index) => {
              const value = index + 1;
              return (
                <button
                  key={value}
                  type="button"
                  className={value <= rating ? "is-selected" : ""}
                  aria-label={`${value} stele — ${label}`}
                  aria-pressed={rating === value}
                  onClick={() => setRating(value)}
                >
                  ★
                </button>
              );
            })}
          </div>
        </fieldset>

        {(manualLocation || zoneId) && (
          <label className="live-feedback-field">
            <span>Zonă detectată / corectare manuală</span>
            <select
              value={zoneId}
              onChange={(event) => {
                setZoneId(event.target.value);
                setManualLocation(true);
              }}
              required
            >
              <option value="">Alege zona</option>
              {zones.map((zone) => (
                <option key={zone.code} value={zone.code}>{zone.name}</option>
              ))}
            </select>
          </label>
        )}

        <label className="live-feedback-field">
          <span>Detalii (opțional)</span>
          <textarea
            value={comment}
            maxLength={300}
            rows={3}
            placeholder="Descrie pe scurt ce s-a întâmplat…"
            onChange={(event) => setComment(event.target.value)}
          />
        </label>

        <div className="live-feedback-footer">
          <span>Nu colectăm numele sau coordonatele GPS exacte.</span>
          <button type="submit" className="btn btn-primary" disabled={submitting || zones.length === 0}>
            {submitting ? "SE TRIMITE…" : "TRIMITE FEEDBACK →"}
          </button>
        </div>
        {message && (
          <p className={`live-feedback-message is-${message.kind}`} role={message.kind === "error" ? "alert" : "status"}>
            {message.text}
          </p>
        )}
      </form>
    </section>
  );
}
