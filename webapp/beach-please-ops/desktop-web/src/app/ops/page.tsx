"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import { CmsToolbar } from "@/components/CmsToolbar";
import { toFestivalMinutes } from "@/components/features/smart-lineup/lineup";
import { SidebarNav } from "@/components/SidebarNav";
import { AiAlertWindow } from "@/components/windows/AiAlertWindow";
import { FeedbackWindow } from "@/components/windows/FeedbackWindow";
import { CctvWindow } from "@/components/windows/CctvWindow";
import { GhidWindow } from "@/components/windows/GhidWindow";
import { HeatmapWindow } from "@/components/windows/HeatmapWindow";
import MachineVisionPanel from "@/components/features/machine-vision/MachineVisionPanel";
import LiveMusicConsole from "@/components/features/live-lyrics/LiveMusicConsole";
import { ProgramWindow } from "@/components/windows/ProgramWindow";
import { RepereWindow } from "@/components/windows/RepereWindow";
import { ZoneWindow } from "@/components/windows/ZoneWindow";
import { opsApi } from "@/lib/api";
import { useOpsSocket } from "@/lib/useOpsSocket";
import {
  AiCrowdAlert,
  CameraDetectionResult,
  CameraInfo,
  FeedbackAlert,
  FeedbackSummary,
  FestivalCmsData,
  HeatmapZone,
  MainTabId,
} from "@/types/festival";

const FALLBACK_CMS: FestivalCmsData = {
  highlights: [
    { time: "17:30", text: "Deschiderea porților și warm-up pe nisip" },
    { time: "20:45", text: "Apusul pe scena principală, chiar lângă mare" },
    { time: "00:30", text: "Show-urile cap de afiș și artificii pe plajă" },
  ],
  schedule: [
    {
      id: "17-30-deschiderea-portilor-warm-up",
      durationMin: 105,
      delayMin: 0,
      time: "17:30",
      title: "Deschiderea Porților & Warm-Up",
      place: "Intrarea Nord",
      category: "beach",
      desc: "Accesul în festival, preluarea brățărilor și primele seturi chill aproape de nisip.",
    },
    {
      id: "20-45-apus-la-malul-marii",
      durationMin: 90,
      delayMin: 0,
      time: "20:45",
      title: "Apus la Malul Mării",
      place: "Main Stage",
      category: "main",
      desc: "Cel mai fotografiat moment al serii: muzică live chiar când soarele coboară peste mare.",
    },
  ],
  zones: [
    {
      code: "ZONA 01",
      tag: "ENERGIE MAXIMĂ",
      name: "Scena Principală",
      desc: "Locul unde au loc concertele mari ale serii și show-urile de lumini.",
      items: ["Scena principală cu ecrane LED gigant"],
    },
  ],
  guideAnswers: {
    intrare: "Intrarea principală este în zona de Nord din Costinești.",
    bratara: "Îți poți încărca brățara la punctele Top-Up.",
    plaja: "Accesul spre zona de plajă este deschis pe tot parcursul serii.",
    transport: "După ora 01:00 circulă microbuze și trenuri suplimentare.",
  },
  defaultGuideAnswer: "Punctul Info de lângă intrarea principală este deschis non-stop.",
};

/** Preia doar întârzierile de pe server, păstrând modificările nepublicate. */
function mergeDelays(draft: FestivalCmsData, server: FestivalCmsData): FestivalCmsData {
  const delays = new Map(server.schedule.map((item) => [item.id, item.delayMin]));
  return {
    ...draft,
    schedule: draft.schedule.map((item) => ({ ...item, delayMin: delays.get(item.id) ?? item.delayMin })),
  };
}

export default function OrganizerDashboardPage() {
  const [activeTab, setActiveTab] = useState<MainTabId>("win-program");
  // Once opened, Crowd Intelligence stays mounted (hidden) on other tabs so the
  // camera video keeps playing and feeding FCI, and the heatmap stays live.
  const [machineVisionOpened, setMachineVisionOpened] = useState(false);
  useEffect(() => {
    if (activeTab === "win-machine-vision") setMachineVisionOpened(true);
  }, [activeTab]);
  const [cms, setCms] = useState<FestivalCmsData>(FALLBACK_CMS);
  const [heatmapZones, setHeatmapZones] = useState<HeatmapZone[]>([]);
  const [cameras, setCameras] = useState<CameraInfo[]>([]);
  const [aiAlert, setAiAlert] = useState<AiCrowdAlert | null>(null);
  const [latestDetection, setLatestDetection] = useState<CameraDetectionResult | null>(null);
  const [feedbackSummary, setFeedbackSummary] = useState<FeedbackSummary | null>(null);
  const [feedbackError, setFeedbackError] = useState<string | null>(null);
  const [statusText, setStatusText] = useState("Modificările sunt pregătite pentru publicare.");
  const [toastMsg, setToastMsg] = useState<string | null>(null);
  // true cât timp există modificări CMS nepublicate.
  const dirtyRef = useRef(false);
  const updateDraft = (patch: Partial<FestivalCmsData>) => {
    dirtyRef.current = true;
    setCms((prev) => ({ ...prev, ...patch }));
  };

  const showToast = useCallback((msg: string) => {
    setToastMsg(msg);
    setTimeout(() => setToastMsg(null), 3800);
  }, []);

  useEffect(() => {
    Promise.all([
      opsApi.getCms(),
      opsApi.getHeatmap(),
      opsApi.getCameras(),
      opsApi.getAiAlert(),
    ])
      .then(([cmsData, zonesData, camsData, alertData]) => {
        setCms(cmsData);
        setHeatmapZones(zonesData);
        setCameras(camsData);
        setAiAlert(alertData);
      })
      .catch(() => {
        setStatusText("Mod offline local (pornește backend-ul FastAPI pe portul 8000).");
      });
  }, []);

  useEffect(() => {
    opsApi.getFeedbackSummary()
      .then((summary) => {
        setFeedbackSummary(summary);
        setFeedbackError(null);
      })
      .catch((reason: unknown) => {
        setFeedbackError(reason instanceof Error ? reason.message : "Feedback-ul live nu este disponibil.");
      });
  }, []);

  const { connected } = useOpsSocket({
    onInitialState: (state) => {
      setCms(state.cms);
      setHeatmapZones(state.heatmap);
      setCameras(state.cameras);
      setAiAlert(state.aiAlert);
      setFeedbackSummary(state.feedbackSummary);
      setFeedbackError(null);
    },
    onCmsUpdated: (updatedCms) => {
      setCms((prev) => (dirtyRef.current ? mergeDelays(prev, updatedCms) : updatedCms));
    },
    onHeatmapUpdated: (updatedZones) => {
      setHeatmapZones(updatedZones);
    },
    onCctvDetection: (det) => {
      setLatestDetection(det);
    },
    onAiAlertUpdated: (alert) => {
      setAiAlert(alert);
    },
    onFeedbackUpdated: (summary) => {
      setFeedbackSummary(summary);
      setFeedbackError(null);
    },
    onFeedbackAlert: (alert: FeedbackAlert) => {
      showToast(`${alert.target_team}: ${alert.message}`);
    },
  });

  const handleDelay = async (itemId: string, delayMin: number) => {
    try {
      const saved = await opsApi.delaySchedule(itemId, delayMin);
      setCms((prev) => (dirtyRef.current ? mergeDelays(prev, saved) : saved));
      showToast(delayMin ? `Întârziere de ${delayMin} min anunțată ✓` : "Întârziere anulată ✓");
    } catch (error) {
      const unpublished = error instanceof Error && error.message.includes("failed (404");
      showToast(unpublished ? "Publică mai întâi momentul nou." : "Nu s-a putut anunța întârzierea.");
    }
  };

  const handleSavePublic = async () => {
    if (cms.schedule.some((item) => toFestivalMinutes(item.time) === null)) {
      showToast("Corectează orele din program (format HH:MM).");
      return;
    }
    try {
      const saved = await opsApi.saveCms(cms);
      dirtyRef.current = false;
      setCms(saved);
      const now = new Date();
      const hh = String(now.getHours()).padStart(2, "0");
      const mm = String(now.getMinutes()).padStart(2, "0");
      const msg = `Salvat și publicat la ora ${hh}:${mm} ✓`;
      setStatusText(msg);
      showToast(msg);
    } catch {
      showToast("Eroare la conectarea cu FastAPI backend.");
    }
  };

  const handleCopyBackup = async () => {
    try {
      await navigator.clipboard.writeText(JSON.stringify(cms, null, 2));
      showToast("Backup JSON copiat în clipboard ✓");
    } catch {
      showToast("Nu s-au putut copia datele.");
    }
  };

  const handleResetDefault = async () => {
    try {
      const resetData = await opsApi.resetCms();
      dirtyRef.current = false;
      setCms(resetData);
      setStatusText("Datele au revenit la varianta inițială.");
      showToast("Datele au revenit la varianta inițială.");
    } catch {
      showToast("Nu s-a putut reseta starea.");
    }
  };

  const handleApplyPreset = async (preset: "concert" | "apus" | "pauza") => {
    try {
      const updated = await opsApi.applyPreset(preset);
      setHeatmapZones(updated);
    } catch {
      showToast("Backend indisponibil pentru preset heatmap.");
    }
  };

  const handleUpdateZoneDensity = async (zoneId: string, density: number) => {
    setHeatmapZones((prev) =>
      prev.map((z) => (z.id === zoneId ? { ...z, density } : z))
    );
    try {
      const updated = await opsApi.updateHeatmap({ [zoneId]: density }, "desktop-slider");
      setHeatmapZones(updated);
    } catch {
      // Ignorăm eroarea tranzitorie la drag rapid
    }
  };

  const handleSyncVisionToHeatmap = async (zoneId: string, density: number) => {
    await handleUpdateZoneDensity(zoneId, density);
    showToast(`Densitatea din YOLO (${density}%) a fost sincronizată pe hartă ✓`);
  };

  const handleReanalyzeAi = async () => {
    try {
      const freshAlert = await opsApi.triggerAiAnalyze();
      setAiAlert(freshAlert);
      showToast("Analiza AI a fost actualizată ✓");
    } catch {
      showToast("Nu s-a putut contacta modulul AI.");
    }
  };

  const isCmsWindow =
    activeTab === "win-program" ||
    activeTab === "win-repere" ||
    activeTab === "win-zone" ||
    activeTab === "win-ghid";

  return (
    <div className="ops-shell">
      <SidebarNav
        activeTab={activeTab}
        onSelectTab={setActiveTab}
        onSavePublic={handleSavePublic}
        wsConnected={connected}
      />

      <main className="ops-main">
        {isCmsWindow && (
          <CmsToolbar
            statusText={statusText}
            onCopyBackup={handleCopyBackup}
            onConfirmReset={handleResetDefault}
          />
        )}

        {activeTab === "win-program" && (
          <ProgramWindow
            schedule={cms.schedule}
            onChange={(schedule) => updateDraft({ schedule })}
            onNotify={showToast}
            onDelay={handleDelay}
          />
        )}

        {activeTab === "win-repere" && (
          <RepereWindow
            highlights={cms.highlights}
            onChange={(highlights) => updateDraft({ highlights })}
            onNotify={showToast}
          />
        )}

        {activeTab === "win-zone" && (
          <ZoneWindow
            zones={cms.zones}
            onChange={(zones) => updateDraft({ zones })}
          />
        )}

        {activeTab === "win-ghid" && (
          <GhidWindow
            guideAnswers={cms.guideAnswers}
            defaultGuideAnswer={cms.defaultGuideAnswer}
            onChangeAnswer={(key, val) =>
              updateDraft({ guideAnswers: { ...cms.guideAnswers, [key]: val } })
            }
            onChangeDefault={(defaultGuideAnswer) =>
              updateDraft({ defaultGuideAnswer })
            }
          />
        )}

        {activeTab === "win-cctv" && (
          <CctvWindow
            cameras={cameras}
            latestDetection={latestDetection}
            onApplyDensityFromVision={handleSyncVisionToHeatmap}
          />
        )}

        {activeTab === "win-ai" && (
          <AiAlertWindow alert={aiAlert} onReanalyze={handleReanalyzeAi} />
        )}

        {activeTab === "win-feedback" && (
          <FeedbackWindow summary={feedbackSummary} connected={connected} error={feedbackError} />
        )}

        {activeTab === "win-harta" && (
          <HeatmapWindow
            zones={heatmapZones}
            onApplyPreset={handleApplyPreset}
            onUpdateZoneDensity={handleUpdateZoneDensity}
          />
        )}

        {machineVisionOpened && <MachineVisionPanel hidden={activeTab !== "win-machine-vision"} />}

        {activeTab === "win-live-music" && <LiveMusicConsole />}
      </main>

      {toastMsg && (
        <div className="toast-banner" role="status" aria-live="polite">
          {toastMsg}
        </div>
      )}
    </div>
  );
}
