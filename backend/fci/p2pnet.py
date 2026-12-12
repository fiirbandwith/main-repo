"""Numărarea mulțimilor cu P2PNet: un punct pe fiecare cap, și în mulțimi foarte dense.

Arhitectura reproduce exact modelul original (Song et al., ICCV 2021,
https://github.com/TencentYoutuResearch/CrowdCounting-P2PNet, licență în stil BSD; vezi THIRD_PARTY_NOTICES.md),
ca greutățile publicate SHTechA.pth să se încarce fără modificări. Codul de antrenare nu este inclus.
"""
import os
import threading
from pathlib import Path

import numpy as np

from .geometry import CANVAS_H, CANVAS_W

MODELS_DIR = Path(os.getenv("FCI_MODELS_DIR", Path(__file__).resolve().parent.parent / "models"))
WEIGHTS_FILE = os.getenv("FCI_P2PNET_WEIGHTS", str(MODELS_DIR / "p2pnet_SHTechA.pth"))
WEIGHTS_URL = "https://github.com/TencentYoutuResearch/CrowdCounting-P2PNet/raw/main/weights/SHTechA.pth"
MEAN = np.array([0.485, 0.456, 0.406], np.float32)
STD = np.array([0.229, 0.224, 0.225], np.float32)


class P2PNetUnavailable(RuntimeError):
    pass


def build_model():
    import torch
    import torchvision
    from torch import nn

    class Backbone(nn.Module):
        def __init__(self):
            super().__init__()
            features = list(torchvision.models.vgg16_bn(weights=None).features.children())
            self.body1 = nn.Sequential(*features[:13])
            self.body2 = nn.Sequential(*features[13:23])
            self.body3 = nn.Sequential(*features[23:33])
            self.body4 = nn.Sequential(*features[33:43])

        def forward(self, x):
            out = []
            for layer in (self.body1, self.body2, self.body3, self.body4):
                x = layer(x)
                out.append(x)
            return out

    def head(n_in, n_out):
        m = nn.Module()
        for i in range(1, 5):  # conv3/conv4 există în greutăți, dar modelul original nu le folosește
            setattr(m, f"conv{i}", nn.Conv2d(n_in if i == 1 else 256, 256, 3, padding=1))
        m.output = nn.Conv2d(256, n_out, 3, padding=1)
        return m

    def run_head(m, x):
        x = torch.relu(m.conv2(torch.relu(m.conv1(x))))
        return m.output(x).permute(0, 2, 3, 1)

    class Decoder(nn.Module):
        def __init__(self):
            super().__init__()
            self.P5_1, self.P5_2 = nn.Conv2d(512, 256, 1), nn.Conv2d(256, 256, 3, padding=1)
            self.P4_1, self.P4_2 = nn.Conv2d(512, 256, 1), nn.Conv2d(256, 256, 3, padding=1)
            self.P3_1, self.P3_2 = nn.Conv2d(256, 256, 1), nn.Conv2d(256, 256, 3, padding=1)

        def forward(self, c3, c4, c5):
            up = lambda t: torch.nn.functional.interpolate(t, scale_factor=2, mode="nearest")
            p5 = self.P5_1(c5)
            p4 = self.P4_1(c4) + up(p5)
            return self.P4_2(p4)  # P2PNet folosește doar nivelul P4 (pas 8 față de imagine)

    class P2PNet(nn.Module):
        def __init__(self):
            super().__init__()
            self.backbone = Backbone()
            self.regression = head(256, 4 * 2)
            self.classification = head(256, 4 * 2)
            self.fpn = Decoder()

        def forward(self, x):
            f = self.backbone(x)
            p4 = self.fpn(f[1], f[2], f[3])
            b = x.shape[0]
            reg = run_head(self.regression, p4).reshape(b, -1, 2) * 100
            cls = run_head(self.classification, p4).reshape(b, -1, 2)
            return reg, cls

    return P2PNet()


def anchor_points(h, w, stride=8, row=2, line=2):
    """Punctele de ancorare ale P2PNet (2x2 pe fiecare celulă de 8 px), identice cu implementarea originală."""
    step_x, step_y = stride / line, stride / row
    ax = (np.arange(1, line + 1) - 0.5) * step_x - stride / 2
    ay = (np.arange(1, row + 1) - 0.5) * step_y - stride / 2
    ax, ay = np.meshgrid(ax, ay)
    anchors = np.stack([ax.ravel(), ay.ravel()], 1)
    gh, gw = (h + stride - 1) // stride, (w + stride - 1) // stride
    sx, sy = np.meshgrid((np.arange(gw) + 0.5) * stride, (np.arange(gh) + 0.5) * stride)
    shifts = np.stack([sx.ravel(), sy.ravel()], 1)
    return (anchors[None] + shifts[:, None]).reshape(-1, 2).astype(np.float32)


def tile_cores(length, tile, overlap):
    """Împarte [0, length) în decupaje de cel mult `tile`, cu suprapunere.

    Întoarce (start, end, core_start, core_end): un punct se păstrează doar în decupajul al cărui miez îl conține,
    deci fiecare cap se numără o singură dată.
    """
    if length <= tile:
        return [(0, length, 0, length)]
    n = int(np.ceil((length - overlap) / (tile - overlap)))
    starts = [round(i * (length - tile) / (n - 1)) for i in range(n)]
    out = []
    for i, s in enumerate(starts):
        e = s + tile
        cs = 0 if i == 0 else (starts[i - 1] + tile + s) // 2
        ce = length if i == n - 1 else (s + tile + starts[i + 1]) // 2
        out.append((s, e, cs, ce))
    return out


class P2PNetCounter:
    TILE = 1024        # latura unui decupaj (memorie / viteză)
    OVERLAP = 96

    def __init__(self, weights=None):
        self.weights = weights or WEIGHTS_FILE
        self._model = None
        self._device = None
        self._lock = threading.Lock()

    def _ensure_weights(self):
        path = Path(self.weights)
        if path.exists():
            return path
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            import torch
            tmp = path.with_suffix(".part")
            torch.hub.download_url_to_file(WEIGHTS_URL, str(tmp), progress=False)
            tmp.replace(path)
        except Exception as e:
            raise P2PNetUnavailable(
                f"Nu pot descărca greutățile P2PNet ({e}). Descarcă manual {WEIGHTS_URL} și salvează-l ca {path}") from e
        return path

    def _load(self):
        if self._model is not None:
            return self._model
        try:
            import torch  # noqa: F401
            import torchvision  # noqa: F401
        except ImportError as e:
            raise P2PNetUnavailable("PyTorch/torchvision nu sunt instalate: pip install -r requirements.txt") from e
        import torch
        path = self._ensure_weights()
        model = build_model()
        ckpt = torch.load(str(path), map_location="cpu", weights_only=True)  # doar tensori, fără cod
        state = ckpt.get("model", ckpt)
        missing, unexpected = model.load_state_dict(state, strict=False)
        # P3_* și capetele nefolosite pot lipsi din model, dar nimic din model nu are voie să lipsească din fișier
        if missing:
            raise P2PNetUnavailable(f"Greutățile P2PNet nu se potrivesc cu modelul (lipsesc {missing[:4]}...)")
        self._device = "cuda" if torch.cuda.is_available() else "mps" if getattr(torch.backends, "mps", None) and torch.backends.mps.is_available() else "cpu"
        self._model = model.eval().to(self._device)
        return self._model

    def _infer(self, rgb):
        """rgb: float32 normalizat (H, W, 3), H și W multipli de 128. Întoarce (puncte Nx2, scoruri N)."""
        import torch
        model = self._load()
        h, w = rgb.shape[:2]
        x = torch.from_numpy(rgb.transpose(2, 0, 1)[None].copy()).to(self._device)
        with torch.inference_mode():
            reg, cls = model(x)
        scores = torch.softmax(cls, -1)[0, :, 1].float().cpu().numpy()
        pts = reg[0].float().cpu().numpy() + anchor_points(h, w)
        return pts, scores

    def count(self, img, region=None, threshold=0.5, scale=1.0, max_side=2560):
        """img: BGR uint8. region: (x, y, w, h) în pixeli de imagine. Întoarce [(x, y, scor)] în pixeli de imagine."""
        import cv2
        H, W = img.shape[:2]
        rx, ry, rw, rh = region or (0, 0, W, H)
        crop = img[ry:ry + rh, rx:rx + rw]
        k = float(scale)
        if max(rw, rh) * k > max_side:
            k = max_side / max(rw, rh)
        if abs(k - 1) > 1e-3:
            crop = cv2.resize(crop, (max(1, round(rw * k)), max(1, round(rh * k))),
                              interpolation=cv2.INTER_CUBIC if k > 1 else cv2.INTER_AREA)
        rgb = (cv2.cvtColor(crop, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0 - MEAN) / STD
        ch, cw = rgb.shape[:2]
        found = []
        with self._lock:
            for ys, ye, ycs, yce in tile_cores(ch, self.TILE, self.OVERLAP):
                for xs, xe, xcs, xce in tile_cores(cw, self.TILE, self.OVERLAP):
                    tile = rgb[ys:ye, xs:xe]
                    th, tw = tile.shape[:2]
                    ph, pw = -th % 128, -tw % 128  # rețeaua cere multipli de 128: completează, nu tăia
                    if ph or pw:
                        tile = np.pad(tile, ((0, ph), (0, pw), (0, 0)))
                    pts, sc = self._infer(tile)
                    keep = sc > threshold
                    for (px, py), s in zip(pts[keep], sc[keep]):
                        gx, gy = px + xs, py + ys
                        if xcs <= gx < xce and ycs <= gy < yce and px < tw and py < th:
                            found.append((float(gx / k + rx), float(gy / k + ry), float(s)))
        return found


def points_to_detections(points, img_w, img_h, size=None):
    """Puncte (capete) -> detecții în spațiul canvas. Caseta e mică și centrată pe cap; piciorul ≈ capul (vedere de sus)."""
    sx, sy = CANVAS_W / img_w, CANVAS_H / img_h
    r = size or 3.0
    return [{"bbox": [float(x * sx - r), float(y * sy - r), float(x * sx + r), float(y * sy + r)], "score": float(s), "kind": "point"}
            for x, y, s in points]
