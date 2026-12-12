import json
import os
import time
import cv2
import numpy as np
import streamlit as st
from calibrate import generate_placeholder_map
from core_metrics import CrowdAnalyticsEngine
from model_adapters import DETECTOR_REGISTRY, VLMAnomalyVerifier

st.set_page_config(page_title="Festival AI / Machine Vision Sandbox", layout="wide")


@st.cache_resource
def load_detector(model_label: str):
    return DETECTOR_REGISTRY[model_label]()


def render_annotated_video(frame: np.ndarray, tracks, zones: list[dict], alerts: list[dict]) -> np.ndarray:
    vis = frame.copy()

    # Deseneaza poligoanele ROI (#1 Cozi / #2 Tranzit)
    for z in zones:
        pts = np.array(z["video_polygon"], dtype=np.int32)
        cv2.polylines(vis, [pts], True, (255, 200, 0), 2)
        cv2.putText(vis, z["zone_id"], tuple(pts[0]), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (255, 200, 0), 2)

    # Deseneaza persoanele detectate + punctul de contact cu solul
    for t in tracks:
        x1, y1, x2, y2 = map(int, t.bbox)
        color = (0, 0, 255) if t.is_pose_fallen else (0, 230, 118)
        cv2.rectangle(vis, (x1, y1), (x2, y2), color, 2)
        fx, fy = map(int, t.foot_point)
        cv2.circle(vis, (fx, fy), 4, (255, 255, 0), -1)
        cv2.putText(vis, f"#{t.track_id}", (x1, max(y1 - 6, 12)), cv2.FONT_HERSHEY_SIMPLEX, 0.45, color, 1)

    # Evidentiaza alertele critice de anomalie (#8)
    for a in alerts:
        if a["type"] == "ANOMALY" and "bbox" in a:
            ax1, ay1, ax2, ay2 = map(int, a["bbox"])
            cv2.rectangle(vis, (ax1 - 4, ay1 - 4), (ax2 + 4, ay2 + 4), (0, 0, 255), 3)
            cv2.putText(vis, "ALERTA ANOMALIE", (ax1, max(ay1 - 12, 18)), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0, 0, 255), 2)

    return cv2.cvtColor(vis, cv2.COLOR_BGR2RGB)


def render_heatmap_on_map(
    map_bgr: np.ndarray,
    telemetry: dict,
    radius: int = 35,
    alpha: float = 0.55,
) -> np.ndarray:
    h, w, _ = map_bgr.shape
    heat_acc = np.zeros((h, w), dtype=np.float32)

    for pt in telemetry["points_2d"]:
        px, py = int(pt["x"]), int(pt["y"])
        if 0 <= px < w and 0 <= py < h:
            cv2.circle(heat_acc, (px, py), radius, 1.0, -1)

    if np.max(heat_acc) > 0:
        heat_blur = cv2.GaussianBlur(heat_acc, (0, 0), sigmaX=radius * 0.6)
        heat_norm = np.clip((heat_blur / np.max(heat_blur)) * 255, 0, 255).astype(np.uint8)
        heat_color = cv2.applyColorMap(heat_norm, cv2.COLORMAP_JET)

        # Aplica overlay doar unde exista densitate > 0
        mask = heat_norm > 15
        blended = map_bgr.copy()
        blended[mask] = cv2.addWeighted(map_bgr, 1.0 - alpha, heat_color, alpha, 0)[mask]
    else:
        blended = map_bgr.copy()

    # Deseneaza badge-uri pentru cozi (#1)
    for q in telemetry["queues"]:
        cx, cy = map(int, q["map_center"])
        badge_color = (46, 204, 113) if q["status"] == "LOW" else ((0, 191, 255) if q["status"] == "MODERATE" else (0, 0, 255))
        cv2.circle(blended, (cx, cy), 14, badge_color, -1)
        cv2.putText(
            blended,
            f"{q['zone_id']}: {q['est_wait_min']}m ({q['count']})",
            (cx + 18, cy + 5),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            (255, 255, 255),
            2,
        )

    # Deseneaza pin-uri pentru alerte (#2/#8)
    for a in telemetry["alerts"]:
        ax, ay = int(a["x"]), int(a["y"])
        cv2.circle(blended, (ax, ay), 18, (0, 0, 255), 3)
        cv2.putText(blended, a["type"], (ax + 20, ay), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 255), 2)

    return cv2.cvtColor(blended, cv2.COLOR_BGR2RGB)


def main():
    st.title("Festival Crowd Intelligence — AI / Machine Vision Sandbox")

    # --- SIDEBAR: Selectie Modele & Parametri ---
    with st.sidebar:
        st.header("1. Fisiere Intrare")
        video_path = st.text_input("Video Festival (.mp4)", value="festival_crowd.mp4")
        map_path = st.text_input("Harta Temporara 2D (.png)", value="festival_map.png")
        calib_path = st.text_input("Fisier Calibrare (.json)", value="calibration.json")

        st.header("2. Selectie Modele AI / CV")
        selected_model = st.selectbox("Model Computer Vision", list(DETECTOR_REGISTRY.keys()), index=1)
        vlm_mode = st.selectbox(
            "Verificare Anomalii VLM (#8)",
            ["Mock VLM (Demo)", "Heuristic Only", "Gemini VLM (API)"],
            index=0,
        )

        st.header("3. Praguri & Performanta")
        conf_thresh = st.slider("Confidence Threshold CV", 0.15, 0.85, 0.35, 0.05)
        frame_step = st.slider("Proceseaza 1 din N cadre", 1, 15, 3, 1)
        density_thresh = st.slider("Prag Alerta Densitate (pers/mp)", 1.5, 6.0, 3.5, 0.5)
        heat_radius = st.slider("Raza Punct Heatmap (px)", 15, 80, 35, 5)

        col_btn1, col_btn2 = st.columns(2)
        run_stream = col_btn1.checkbox("Ruleaza Video", value=False)
        step_once = col_btn2.button("Pas +1 Cadru")

    if not os.path.exists(map_path):
        generate_placeholder_map(map_path)
    map_bgr = cv2.imread(map_path)

    if not os.path.exists(video_path):
        st.error(f"Fisierul video '{video_path}' nu a fost gasit. Plaseaza un video stock in folder si reincearca.")
        st.stop()

    # Initializare stare sesiune
    if "frame_idx" not in st.session_state:
        st.session_state.frame_idx = 0
    if "engine" not in st.session_state or st.session_state.get("last_calib") != calib_path:
        st.session_state.engine = CrowdAnalyticsEngine(calib_path, density_threshold_sqm=density_thresh)
        st.session_state.last_calib = calib_path

    engine: CrowdAnalyticsEngine = st.session_state.engine
    engine.density_threshold_sqm = density_thresh

    if engine.is_fallback_calibration:
        st.warning(
            "Rulezi fara calibrare omografica (`calibration.json` lipseste). "
            "Ruleaza `python calibrate.py --video festival_crowd.mp4` pentru proiectie reala pe harta."
        )

    detector = load_detector(selected_model)
    vlm_verifier = VLMAnomalyVerifier(mode=vlm_mode)

    # --- ZONA DE AFISARE ---
    kpi_cols = st.columns(4)
    kpi_fps = kpi_cols[0].empty()
    kpi_people = kpi_cols[1].empty()
    kpi_density = kpi_cols[2].empty()
    kpi_queues = kpi_cols[3].empty()

    view_col1, view_col2 = st.columns(2)
    video_slot = view_col1.empty()
    map_slot = view_col2.empty()

    st.subheader("Alerte Automate (#4 & #8) & Payload Telemetrie (Contract Leaflet)")
    alert_slot = st.empty()
    json_slot = st.empty()

    cap = cv2.VideoCapture(video_path)
    fps_video = cap.get(cv2.CAP_PROP_FPS) or 25.0
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))

    def process_single_step():
        if st.session_state.frame_idx >= total_frames:
            st.session_state.frame_idx = 0

        cap.set(cv2.CAP_PROP_POS_FRAMES, st.session_state.frame_idx)
        ret, frame = cap.read()
        if not ret:
            return False

        t0 = time.perf_counter()
        tracks = detector.detect_and_track(frame, conf=conf_thresh)
        infer_ms = (time.perf_counter() - t0) * 1000.0

        ts_sec = st.session_state.frame_idx / fps_video
        telemetry = engine.process_frame(
            frame=frame,
            tracks=tracks,
            timestamp_sec=ts_sec,
            frame_idx=st.session_state.frame_idx,
            inference_ms=infer_ms,
            vlm_verifier=vlm_verifier,
        )

        # Actualizare KPI-uri
        actual_fps = 1000.0 / max(infer_ms, 1.0)
        kpi_fps.metric("Viteza Inferenta CV", f"{actual_fps:.1f} FPS", f"{infer_ms:.1f} ms/cadru")
        kpi_people.metric("Persoane Detectate", telemetry["total_people"])
        kpi_density.metric("Densitate Maxima", f"{telemetry['max_density_sqm']} pers/mp")

        if telemetry["queues"]:
            q_summary = " | ".join([f"{q['zone_id']}: {q['est_wait_min']}m" for q in telemetry["queues"]])
        else:
            q_summary = "Nicio zona definita"
        kpi_queues.metric("Timp Asteptare Baruri (#1)", q_summary)

        # Actualizare vizualizari split-screen
        video_rgb = render_annotated_video(frame, tracks, engine.zones, telemetry["alerts"])
        map_rgb = render_heatmap_on_map(map_bgr, telemetry, radius=heat_radius)

        video_slot.image(video_rgb, caption=f"Flux Video & Detecții ({selected_model})", use_container_width=True)
        map_slot.image(map_rgb, caption="Harta 2D Temporara & Live Heatmap (#3)", use_container_width=True)

        # Afisare alerte & contract JSON pentru etapa Leaflet
        if telemetry["alerts"]:
            alert_lines = "\n".join(
                [f"- **[{a['severity']}] {a['type']}**: {a['message']} *(Acțiune: {a['recommended_action']})*" for a in telemetry["alerts"]]
            )
            alert_slot.error(alert_lines)
        else:
            alert_slot.success("Flux normal — nicio imbulzeala critica sau anomalie detectata.")

        json_slot.code(json.dumps(telemetry, indent=2), language="json")
        st.session_state.frame_idx += frame_step
        return True

    if run_stream:
        while run_stream:
            ok = process_single_step()
            if not ok:
                break
            time.sleep(0.02)
    else:
        process_single_step()

    cap.release()


if __name__ == "__main__":
    main()
