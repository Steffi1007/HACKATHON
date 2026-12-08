import csv
import random
import time
from collections import defaultdict

import cv2
import numpy as np
import torch
from safetensors.torch import save_file

from ml.assets import RAW, ROOT, digest, write_json
from ml.datasets import PROCESSED
from ml.metrics import metrics
from ml.model import IMAGE_SIZE, MANIFEST, WEIGHTS, Occupancy, Predictor, image_tensor, threads

SEED = 1842
LABELS = ["free", "occupied"]


def rows(name):
    with (PROCESSED / (name + ".csv")).open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


@torch.inference_mode()
def features(model, samples, augmented=False):
    vectors = []
    for start in range(0, len(samples), 80):
        images = [cv2.imread(str(ROOT / row["crop"])) for row in samples[start:start + 80]]
        if augmented:
            images = [cv2.convertScaleAbs(cv2.flip(image, 1), alpha=0.88, beta=9) for image in images]
        vectors.append(model.embed(image_tensor(images)))
    return torch.cat(vectors).clone()


def scores(samples, predictions, free, occupied):
    by_camera = defaultdict(list)
    all_pairs = []
    for row, prob in zip(samples, predictions, strict=True):
        label = "free" if prob <= free else "occupied" if prob >= occupied else "unknown"
        pair = LABELS[int(row["label"])], label
        by_camera[row["camera"]].append(pair)
        all_pairs.append(pair)
    return {"overall": metrics(all_pairs), "cameras": {key: metrics(pairs) for key, pairs in sorted(by_camera.items())}}


def main():
    started = time.perf_counter()
    threads()
    torch.manual_seed(SEED)
    random.seed(SEED)
    np.random.seed(SEED)
    by_split = defaultdict(list)
    for row in rows("pklot"):
        by_split[row["split"]].append(row)
    train, val, test = (by_split[part] for part in ("train", "validation", "test"))
    print("PKLot train/val/test:", len(train), len(val), len(test), flush=True)
    model = Occupancy(pretrained=True).eval()
    inputs = torch.cat((features(model, train), features(model, train, augmented=True)))
    inputs = inputs.clone()
    labels = torch.tensor([float(row["label"]) for row in train] * 2)
    val_inputs = features(model, val).clone()
    print("Descripteurs calculés", flush=True)
    opt = torch.optim.AdamW(model.head.parameters(), lr=0.006, weight_decay=0.001)
    criterion = torch.nn.BCEWithLogitsLoss()
    best_loss, best_params = float("inf"), None
    val_target = torch.tensor([float(row["label"]) for row in val])
    for epoch in range(16):
        for indices in torch.randperm(len(labels)).split(128):
            loss = criterion(model.head(inputs[indices]).squeeze(1), labels[indices])
            opt.zero_grad()
            loss.backward()
            opt.step()
        with torch.no_grad():
            val_loss = criterion(model.head(val_inputs).squeeze(1), val_target).item()
        if val_loss < best_loss:
            best_loss = val_loss
            best_params = {key: value.detach().clone() for key, value in model.head.state_dict().items()}
        if epoch in (0, 7, 15):
            print(f"Époque {epoch + 1}, perte de validation {val_loss:.4f}", flush=True)
    model.head.load_state_dict(best_params)
    WEIGHTS.parent.mkdir(parents=True, exist_ok=True)
    save_file(model.state_dict(), str(WEIGHTS))
    free, occupied = 0.20, 0.80
    write_json(MANIFEST, {"sha256": digest(WEIGHTS), "architecture": "MobileNetV3 Small, frozen ImageNet features, binary linear head",
                         "image_size": IMAGE_SIZE, "seed": SEED, "labels": LABELS,
                         "thresholds": {"free_max": free, "occupied_min": occupied},
                         "pretrained_sha256": digest(RAW / "mobilenet_v3_small-047dcff4.pth"),
                         "pklot_split_sha256": digest(PROCESSED / "pklot.csv"),
                         "train_samples": len(train), "validation_samples": len(val), "test_samples": len(test),
                         "validation_loss": best_loss, "device": "cpu", "fit_seconds": round(time.perf_counter() - started, 2)})
    predictor = Predictor()
    with torch.inference_mode():
        report = {}
        external = rows("cnr") if (PROCESSED / "cnr.csv").exists() else []
        for name, samples in (("PKLot validation", val), ("PKLot PUC test", test), ("CNR-EXT external", external)):
            if samples:
                probs = model.head(features(model, samples)).sigmoid().flatten().tolist()
                report[name] = {"binary_0_5": scores(samples, probs, 0.5, 0.5),
                                "with_abstention": scores(samples, probs, predictor.free, predictor.occupied)}
    write_json(ROOT / "docs/metrics-images.json", report)
    print({name: round(item["with_abstention"]["overall"]["macro_f1"], 4)
           for name, item in report.items()}, flush=True)


if __name__ == "__main__":
    main()
