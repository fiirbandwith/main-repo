import argparse
import json
import os
import cv2
import numpy as np

IMAGE_EXTENSIONS = (".png", ".jpg", ".jpeg", ".bmp", ".webp")


def load_first_frame(source_path: str) -> np.ndarray:
    """Incarca imaginea statica sau primul cadru dintr-un fisier video."""
    if not os.path.exists(source_path):
        raise FileNotFoundError(f"Fisierul sursa nu a fost gasit: {source_path}")

    if source_path.lower().endswith(IMAGE_EXTENSIONS):
        frame = cv2.imread(source_path)
        if frame is None:
            raise ValueError(f"Nu s-a putut decoda imaginea: {source_path}")
        return frame

    cap = cv2.VideoCapture(source_path)
    ret, first_frame = cap.read()
    cap.release()
    if not ret or first_frame is None:
        raise ValueError(f"Nu s-a putut citi videoclipul: {source_path}")
    return first_frame


def generate_placeholder_map(output_path: str, width: int = 1200, height: int = 800) -> None:
    """Genereaza o harta 2D temporara a festivalului pentru testare rapida."""
    canvas = np.full((height, width, 3), (34, 39, 46), dtype=np.uint8)

    for x in range(0, width, 50):
        cv2.line(canvas, (x, 0), (x, height), (48, 54, 61), 1)
    for y in range(0, height, 50):
        cv2.line(canvas, (0, y), (width, y), (48, 54, 61), 1)

    cv2.rectangle(canvas, (400, 40), (800, 140), (130, 80, 220), -1)
    cv2.putText(canvas, "MAINSTAGE", (515, 100), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (255, 255, 255), 2)

    cv2.rectangle(canvas, (100, 250), (260, 350), (40, 140, 220), -1)
    cv2.putText(canvas, "BAR NORD", (120, 308), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)

    cv2.rectangle(canvas, (940, 250), (1100, 350), (40, 140, 220), -1)
    cv2.putText(canvas, "BAR EST", (968, 308), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)

    cv2.rectangle(canvas, (450, 720), (750, 780), (60, 170, 90), -1)
    cv2.putText(canvas, "POARTA ACCES B", (495, 758), cv2.FONT_HERSHEY_SIMPLEX, 0.75, (255, 255, 255), 2)

    cv2.imwrite(output_path, canvas)
    print(f"[INFO] Harta temporara generata la: {output_path}")


def collect_points(window_name: str, image: np.ndarray, max_points: int, instruction: str) -> list[list[int]]:
    points: list[list[int]] = []
    display = image.copy()

    def on_mouse(event, x, y, flags, param):
        if event == cv2.EVENT_LBUTTONDOWN and len(points) < max_points:
            points.append([int(x), int(y)])
            cv2.circle(display, (x, y), 6, (0, 255, 0), -1)
            cv2.putText(
                display,
                f"P{len(points)}",
                (x + 8, y - 8),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.7,
                (0, 255, 0),
                2,
            )
            cv2.imshow(window_name, display)

    cv2.namedWindow(window_name, cv2.WINDOW_NORMAL)
    cv2.setMouseCallback(window_name, on_mouse)
    cv2.imshow(window_name, display)
    print(f"\n>>> {instruction}")

    while len(points) < max_points:
        key = cv2.waitKey(50) & 0xFF
        if key == 27:
            break

    cv2.waitKey(300)
    cv2.destroyWindow(window_name)
    return points


def collect_polygons(image: np.ndarray) -> list[dict]:
    zones: list[dict] = []
    base_img = image.copy()
    current_poly: list[list[int]] = []

    def redraw():
        vis = base_img.copy()
        for z in zones:
            pts = np.array(z["video_polygon"], dtype=np.int32)
            cv2.polylines(vis, [pts], True, (255, 200, 0), 2)
            cv2.putText(vis, z["zone_id"], tuple(pts[0]), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 200, 0), 2)

        if current_poly:
            for pt in current_poly:
                cv2.circle(vis, tuple(pt), 5, (0, 255, 255), -1)
            if len(current_poly) > 1:
                cv2.polylines(vis, [np.array(current_poly, dtype=np.int32)], False, (0, 255, 255), 2)

        cv2.imshow("Definire Zone ROI (Click = punct, ENTER = inchide poligon, S = Salveaza)", vis)

    def on_mouse(event, x, y, flags, param):
        if event == cv2.EVENT_LBUTTONDOWN:
            current_poly.append([int(x), int(y)])
            redraw()

    win = "Definire Zone ROI (Click = punct, ENTER = inchide poligon, S = Salveaza)"
    cv2.namedWindow(win, cv2.WINDOW_NORMAL)
    cv2.setMouseCallback(win, on_mouse)
    redraw()

    print("\n>>> Deseneaza poligoane pentru baruri / porti:")
    print("    - Click stanga pe imagine pentru colturile zonei.")
    print("    - Apasa ENTER pentru a finaliza poligonul curent.")
    print("    - Apasa S cand ai terminat toate zonele.")

    while True:
        key = cv2.waitKey(50) & 0xFF
        if key in (13, 10) and len(current_poly) >= 3:
            zone_id = input("Introdu ID-ul zonei (ex: bar_nord, bar_est, poarta_b): ").strip() or f"zone_{len(zones)+1}"
            zone_type = input("Tip zona ('queue' pentru bar/merch sau 'transit' pentru poarta): ").strip() or "queue"
            zones.append({
                "zone_id": zone_id,
                "zone_type": zone_type,
                "video_polygon": current_poly.copy(),
            })
            current_poly.clear()
            redraw()
        elif key in (ord("s"), ord("S")):
            break

    cv2.destroyWindow(win)
    return zones


def main():
    parser = argparse.ArgumentParser(description="Calibrare Camera (Imagine/Video) -> Harta 2D Festival")
    parser.add_argument(
        "--source",
        "--video",
        dest="source",
        type=str,
        default="festival_view.png",
        help="Calea catre imaginea (.png/.jpg) sau videoclipul (.mp4)",
    )
    parser.add_argument("--map", type=str, default="festival_map.png", help="Calea catre imaginea hartii 2D")
    parser.add_argument("--output", type=str, default="calibration.json", help="Fisierul JSON rezultat")
    args = parser.parse_args()

    if not os.path.exists(args.map):
        generate_placeholder_map(args.map)

    first_frame = load_first_frame(args.source)
    map_img = cv2.imread(args.map)
    if map_img is None:
        raise FileNotFoundError(f"Nu s-a putut citi harta: {args.map}")

    src_pts = collect_points(
        "1. Selecteaza 4 puncte fixe in IMAGINE (ordinea acelor de ceasornic)",
        first_frame,
        4,
        "Click pe 4 puncte fixe din imagine (ex: colturi Mainstage, Bar Nord, Bar Est, Poarta B).",
    )
    dst_pts = collect_points(
        "2. Selecteaza ACELEASI 4 puncte pe HARTA 2D",
        map_img,
        4,
        "Click pe aceleasi 4 puncte corespondente pe harta 2D (in aceeasi ordine!).",
    )

    if len(src_pts) != 4 or len(dst_pts) != 4:
        raise ValueError("Calibrarea necesita exact 4 puncte pe imagine si 4 puncte pe harta.")

    H, _ = cv2.findHomography(np.array(src_pts, dtype=np.float32), np.array(dst_pts, dtype=np.float32))

    pixel_dist = float(np.linalg.norm(np.array(dst_pts[0]) - np.array(dst_pts[1])))
    real_meters_str = input("\nIntrodu distanta reala aproximativa in metri intre P1 si P2 (default 40m): ").strip()
    real_meters = float(real_meters_str) if real_meters_str else 40.0
    meters_per_map_pixel = real_meters / max(pixel_dist, 1.0)

    zones = collect_polygons(first_frame)

    for z in zones:
        poly_np = np.array(z["video_polygon"], dtype=np.float32).reshape(-1, 1, 2)
        mapped_poly = cv2.perspectiveTransform(poly_np, H).reshape(-1, 2)
        z["map_center"] = [float(np.mean(mapped_poly[:, 0])), float(np.mean(mapped_poly[:, 1]))]

    calibration_data = {
        "video_resolution": [int(first_frame.shape[1]), int(first_frame.shape[0])],
        "map_resolution": [int(map_img.shape[1]), int(map_img.shape[0])],
        "homography_matrix": H.tolist(),
        "meters_per_map_pixel": meters_per_map_pixel,
        "zones": zones,
    }

    with open(args.output, "w", encoding="utf-8") as f:
        json.dump(calibration_data, f, indent=2)

    print(f"\n[SUCCES] Calibrarea a fost salvata in {args.output} (1 pixel harta = {meters_per_map_pixel:.4f} m).")


if __name__ == "__main__":
    main()
