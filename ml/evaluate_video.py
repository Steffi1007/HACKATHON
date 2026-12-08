import argparse
import json
import time

import numpy as np

from apps.api import store
from ml.assets import ROOT, write_json
from ml.metrics import metrics
from workers.vision import Playback

LABEL = {"F": "free", "O": "occupied", "?": "unknown"}


def annotations(config):
    rows = {}
    for place, labels in config["places"].items():
        for instant, label in zip(config["times"], labels, strict=True):
            rows[(place, instant)] = LABEL[label]
    for line in config["dense"]:
        for i, label in enumerate(line["labels"]):
            rows[(line["place"], line["start"] + i * line["step"])] = LABEL[label]
    return rows


def evaluate(source, labels):
    decoder = Playback()
    decoder.start(store.initial_state("video", source))
    timestamps, series, timings = [], {}, []
    try:
        while decoder.next_time < decoder.frames / decoder.fps:
            instant = decoder.next_time
            start = time.perf_counter()
            decoder.deadline = 0
            frame = decoder.tick(store.initial_state("video", source) | {"run_id": decoder.begin})
            timings.append(frame["inference_ms"])
            timestamps.append(instant)
            series[instant] = frame["states"], round(1000 * (time.perf_counter() - start), 2)
    finally:
        decoder.release()
    sampled = annotations(labels)
    stabilized, raw, dense = [], [], []
    for (place, time_s), actual in sampled.items():
        predicted = series[time_s][0][place]
        pair = (actual, predicted["occupancy"])
        stabilized.append(pair)
        raw.append((actual, decoder.predictor.label(predicted["probability"])))
        if time_s not in labels["times"]:
            dense.append(pair)
    changes = []
    for change in labels["transitions"]:
        start, end = change["first_clear_s"], change["until_s"]
        place, target = change["place"], change["to"]
        confirmed = next((t for t in timestamps if start <= t <= end
                          and series[t][0][place]["occupancy"] == target), None)
        changes.append({**change, "first_confirmed_s": confirmed,
                        "delay_media_s": round(confirmed - start, 2) if confirmed is not None else None})
    return {"samples": len(timestamps), "annotation_pairs": len(sampled),
            "raw": metrics(raw), "stabilized": metrics(stabilized), "around_changes": metrics(dense),
            "changes": changes, "p50_inference_ms": round(float(np.median(timings)), 2),
            "p95_inference_ms": round(float(np.percentile(timings, 95)), 2),
            "p95_decode_infer_and_preview_ms": round(float(np.percentile([v[1] for v in series.values()], 95)), 2)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", nargs="+", choices=["A", "B"], default=["A", "B"])
    args = parser.parse_args()
    labels = json.loads((ROOT / "configs/video-labels.json").read_text(encoding="utf-8"))
    report = {source: evaluate(source, labels[source]) for source in args.source}
    write_json(ROOT / "docs/metrics-video.json", report)
    for source, stats in report.items():
        print(source, stats["stabilized"]["macro_f1"], stats["stabilized"]["false_free"], stats["changes"])
