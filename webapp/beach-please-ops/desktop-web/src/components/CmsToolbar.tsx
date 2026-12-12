"use client";

import React, { useState } from "react";

interface CmsToolbarProps {
  statusText: string;
  onCopyBackup: () => void;
  onConfirmReset: () => void;
}

export function CmsToolbar({
  statusText,
  onCopyBackup,
  onConfirmReset,
}: CmsToolbarProps) {
  const [resetArmed, setResetArmed] = useState(false);

  const handleResetClick = () => {
    if (!resetArmed) {
      setResetArmed(true);
      setTimeout(() => setResetArmed(false), 4500);
      return;
    }
    setResetArmed(false);
    onConfirmReset();
  };

  return (
    <div className="save-bar">
      <div className="save-status-text">{statusText}</div>
      <div className="save-buttons">
        <button type="button" onClick={onCopyBackup} className="btn btn-outline btn-xs">
          COPIAZĂ BACKUP
        </button>
        <button type="button" onClick={handleResetClick} className="btn btn-outline btn-xs">
          {resetArmed ? "CONFIRMĂ RESETAREA" : "REVINO LA INIȚIAL"}
        </button>
      </div>
    </div>
  );
}
