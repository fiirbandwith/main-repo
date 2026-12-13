"use client";

import { useEffect, useRef, useState } from "react";
import {
  AiCrowdAlert,
  CameraDetectionResult,
  CameraInfo,
  FestivalCmsData,
  FeedbackAlert,
  FeedbackSummary,
  HeatmapZone,
} from "@/types/festival";

interface OpsSocketHandlers {
  onInitialState?: (payload: {
    cms: FestivalCmsData;
    heatmap: HeatmapZone[];
    cameras: CameraInfo[];
    aiAlert: AiCrowdAlert;
    feedbackSummary: FeedbackSummary;
  }) => void;
  onCmsUpdated?: (cms: FestivalCmsData) => void;
  onHeatmapUpdated?: (zones: HeatmapZone[]) => void;
  onCctvDetection?: (det: CameraDetectionResult) => void;
  onAiAlertUpdated?: (alert: AiCrowdAlert) => void;
  onFeedbackUpdated?: (summary: FeedbackSummary) => void;
  onFeedbackAlert?: (alert: FeedbackAlert) => void;
}

export function useOpsSocket(handlers: OpsSocketHandlers) {
  const [connected, setConnected] = useState(false);
  const handlersRef = useRef(handlers);
  handlersRef.current = handlers;

  useEffect(() => {
    const wsUrl = process.env.NEXT_PUBLIC_WS_URL || "ws://localhost:8000/ws/ops";
    let socket: WebSocket | null = null;
    let reconnectTimer: ReturnType<typeof setTimeout> | null = null;
    let pingTimer: ReturnType<typeof setInterval> | null = null;
    let unmounted = false;

    const connect = () => {
      if (unmounted) return;
      try {
        socket = new WebSocket(wsUrl);

        socket.onopen = () => {
          setConnected(true);
          pingTimer = setInterval(() => {
            if (socket?.readyState === WebSocket.OPEN) {
              socket.send("PING");
            }
          }, 20000);
        };

        socket.onmessage = (event) => {
          try {
            const msg = JSON.parse(event.data);
            switch (msg.type) {
              case "INITIAL_STATE":
                handlersRef.current.onInitialState?.(msg.data);
                break;
              case "CMS_UPDATED":
                handlersRef.current.onCmsUpdated?.(msg.data);
                break;
              case "HEATMAP_UPDATED":
                handlersRef.current.onHeatmapUpdated?.(msg.data);
                break;
              case "CCTV_DETECTION":
                handlersRef.current.onCctvDetection?.(msg.data);
                break;
              case "AI_ALERT_UPDATED":
                handlersRef.current.onAiAlertUpdated?.(msg.data);
                break;
              case "FEEDBACK_UPDATED":
                handlersRef.current.onFeedbackUpdated?.(msg.data);
                break;
              case "FEEDBACK_ALERT":
                handlersRef.current.onFeedbackAlert?.(msg.data);
                break;
            }
          } catch {
            // Ignorăm mesajele malformate
          }
        };

        socket.onclose = () => {
          setConnected(false);
          if (pingTimer) clearInterval(pingTimer);
          if (!unmounted) {
            reconnectTimer = setTimeout(connect, 2500);
          }
        };

        socket.onerror = () => {
          socket?.close();
        };
      } catch {
        reconnectTimer = setTimeout(connect, 3000);
      }
    };

    connect();

    return () => {
      unmounted = true;
      if (pingTimer) clearInterval(pingTimer);
      if (reconnectTimer) clearTimeout(reconnectTimer);
      socket?.close();
    };
  }, []);

  return { connected };
}
