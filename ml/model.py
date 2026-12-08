import hashlib
import json
import os

import cv2
import numpy as np
import torch
from safetensors.torch import load_file
from torch import nn
from torchvision.models import mobilenet_v3_small

from ml.assets import RAW, ROOT

WEIGHTS = ROOT / "models/occupancy.safetensors"
MANIFEST = ROOT / "models/occupancy.json"
IMAGE_SIZE = 128
MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)


def threads():
    torch.set_num_threads(int(os.environ.get("PARKAI_TORCH_THREADS", "6")))
    cv2.setNumThreads(1)


def image_tensor(images):
    transformed = []
    for image in images:
        if image.shape[1] > image.shape[0] * 1.15:
            image = cv2.rotate(image, cv2.ROTATE_90_CLOCKWISE)
        small = cv2.resize(image, (IMAGE_SIZE, IMAGE_SIZE), interpolation=cv2.INTER_AREA)
        transformed.append(small[:, :, ::-1])
    rgb = np.asarray(transformed, dtype=np.float32) / 255.0
    return torch.from_numpy(np.ascontiguousarray(((rgb - MEAN) / STD).transpose(0, 3, 1, 2)))


def crop_zone(frame, polygon):
    points = np.asarray(polygon, dtype=np.float32)
    if points.shape != (4, 2) or not np.isfinite(points).all():
        return None
    h, w = frame.shape[:2]
    if (points < 0).any() or (points >= [w, h]).any() or abs(cv2.contourArea(points)) < 35:
        return None
    # Config order is top-left, top-right, bottom-right, bottom-left.
    width = max(4, round(max(np.linalg.norm(points[1] - points[0]), np.linalg.norm(points[2] - points[3]))))
    height = max(4, round(max(np.linalg.norm(points[3] - points[0]), np.linalg.norm(points[2] - points[1]))))
    target = np.float32([[0, 0], [width - 1, 0], [width - 1, height - 1], [0, height - 1]])
    return cv2.warpPerspective(frame, cv2.getPerspectiveTransform(points, target), (width, height))


class Occupancy(nn.Module):
    def __init__(self, pretrained=False):
        super().__init__()
        base = mobilenet_v3_small()
        if pretrained:
            path = RAW / "mobilenet_v3_small-047dcff4.pth"
            if not hashlib.sha256(path.read_bytes()).hexdigest().startswith("047dcff4"):
                raise ValueError("Poids torchvision non conformes")
            base.load_state_dict(torch.load(path, map_location="cpu", weights_only=True))
        self.features = base.features
        self.pool = base.avgpool
        self.head = nn.Linear(576, 1)

    def embed(self, inputs):
        return self.pool(self.features(inputs)).flatten(1)

    def forward(self, inputs):
        return self.head(self.embed(inputs)).squeeze(1)


class Predictor:
    def __init__(self, path=WEIGHTS, manifest=MANIFEST):
        threads()
        self.manifest = json.loads(manifest.read_text(encoding="utf-8"))
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != self.manifest["sha256"]:
            raise ValueError("Empreinte du modèle ParkAI incorrecte")
        self.model = Occupancy()
        self.model.load_state_dict(load_file(str(path)))
        self.model.eval()
        self.free = self.manifest["thresholds"]["free_max"]
        self.occupied = self.manifest["thresholds"]["occupied_min"]

    @torch.inference_mode()
    def predict(self, images):
        if not images:
            return []
        return self.model(image_tensor(images)).sigmoid().tolist()

    def label(self, p):
        if p is None:
            return "unknown"
        if p <= self.free:
            return "free"
        if p >= self.occupied:
            return "occupied"
        return "unknown"
