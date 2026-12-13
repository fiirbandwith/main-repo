"use client";

import { useEffect, useState } from "react";
import { useHeatmapSensitivity } from "./useHeatmapSensitivity";

/**
 * Slider for the FCI critical density threshold (persons per m²). The value is
 * saved when the user releases the slider, not on every step while dragging.
 */
export default function DensityThresholdSlider({
  value,
  maxDensity,
  disabled = false,
  onCommit
}: {
  value: number | null;
  /** Current highest measured density, shown next to the threshold. */
  maxDensity?: number | null;
  disabled?: boolean;
  onCommit: (value: number) => void;
}) {
  const [draft, setDraft] = useState(value ?? 3.5);
  const [sensitivity, setSensitivity] = useHeatmapSensitivity();

  useEffect(() => {
    if (value != null) setDraft(value);
  }, [value]);

  const commit = () => {
    if (value == null || draft === value) return;
    onCommit(draft);
  };

  return (
    <div className="fci-density-threshold">
      <label htmlFor="fci-density-threshold">
        Maxim persoane / m²: <strong>{draft.toFixed(1)}</strong>
        {maxDensity != null && <span> · acum maxim {maxDensity.toFixed(2)} pers/m²</span>}
      </label>
      <input
        id="fci-density-threshold"
        type="range"
        min="0.1"
        // A saved threshold above 6 (old slider went to 10) must still show correctly.
        max={Math.max(6, value ?? 0)}
        step="0.1"
        value={draft}
        disabled={disabled || value == null}
        onChange={(event) => setDraft(Number(event.target.value))}
        onPointerUp={commit}
        onKeyUp={commit}
        onBlur={commit}
      />
      <label htmlFor="fci-heatmap-sensitivity">
        Sensibilitate heatmap: <strong>×{sensitivity.toFixed(1)}</strong>
        <span> · roșu de la ~{((draft) / (sensitivity * sensitivity)).toFixed(2)} pers/m²</span>
      </label>
      <input
        id="fci-heatmap-sensitivity"
        type="range"
        min="1"
        max="5"
        step="0.5"
        value={sensitivity}
        onChange={(event) => setSensitivity(Number(event.target.value))}
      />
      <span className="fci-density-threshold-hint">
        Heatmap în pers/m² pe pătrate de 5×5 m. Peste prag, FCI dă alertă de densitate critică; sensibilitatea schimbă doar culorile hărții (×1 = roșu exact la prag).
      </span>
    </div>
  );
}
