"use client";

import { useEffect, useState } from "react";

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
        min="0.5"
        max="10"
        step="0.5"
        value={draft}
        disabled={disabled || value == null}
        onChange={(event) => setDraft(Number(event.target.value))}
        onPointerUp={commit}
        onKeyUp={commit}
        onBlur={commit}
      />
      <span className="fci-density-threshold-hint">
        Heatmap în pers/m² pe pătrate de 5×5 m: roșu = pragul, verde ≈ jumătate. Peste prag, FCI dă alertă de densitate critică.
      </span>
    </div>
  );
}
