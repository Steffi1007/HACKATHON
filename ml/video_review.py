"""Reproduce the geometry review strips and decode diagnostics from the supplied clips."""
import argparse
import json

import cv2
import numpy as np

from ml.assets import ROOT, VIDEO_DIR, write_json
from ml.model import crop_zone

CONFIG = ROOT / "configs/cameras.json"
SAMPLES = {"A": [0, 4, 8, 12, 16, 20, 24, 27.5], "B": [0, 2, 4, 6, 8, 10, 12, 14]}


def frame_at(video, time_s):
    fps = video.get(cv2.CAP_PROP_FPS)
    index = min(round(time_s * fps), int(video.get(cv2.CAP_PROP_FRAME_COUNT)) - 1)
    video.set(cv2.CAP_PROP_POS_FRAMES, index)
    okay, frame = video.read()
    if not okay:
        raise ValueError(f"Image {index} illisible")
    return frame, index, fps


def review(source, times, out, places=None):
    config = json.loads(CONFIG.read_text(encoding="utf-8"))[source]
    zones = [zone for zone in config["zones"] if not places or zone["id"] in places]
    video = cv2.VideoCapture(str(VIDEO_DIR / config["file"]))
    frames = [frame_at(video, t)[0] for t in times]
    video.release()
    out.mkdir(parents=True, exist_ok=True)
    for frame, instant in zip(frames, times, strict=True):
        overlay = frame.copy()
        for zone in zones:
            pts = np.array(zone["polygon"], np.int32)
            cv2.polylines(overlay, [pts], True, (0, 220, 255), 2)
            cv2.putText(overlay, zone["id"], tuple(pts[0] + [4, 16]),
                        cv2.FONT_HERSHEY_SIMPLEX, .65, (0, 255, 255), 2, cv2.LINE_AA)
        cv2.imwrite(str(out / f"{source}-{instant:g}.jpg"), cv2.resize(overlay, (1440, 810)))
    width, height = 145, 78
    strips = []
    for zone in zones:
        strip = np.zeros((height, width * len(times) + 56, 3), np.uint8)
        cv2.putText(strip, zone["id"], (4, 43), cv2.FONT_HERSHEY_SIMPLEX, .6, (255, 255, 255), 1)
        for i, (frame, time_s) in enumerate(zip(frames, times, strict=True)):
            crop = crop_zone(frame, zone["polygon"])
            x = 56 + i * width
            strip[18:height, x:x + width - 3] = cv2.resize(crop, (width - 3, height - 18))
            cv2.putText(strip, f"{time_s:g}s", (x + 4, 14),
                        cv2.FONT_HERSHEY_SIMPLEX, .44, (220, 240, 240), 1)
        strips.append(strip)
    cv2.imwrite(str(out / f"{source}-review.jpg"), np.concatenate(strips))


def decode():
    checks = []
    for info in json.loads((VIDEO_DIR / "video_metadata.json").read_text(encoding="utf-8")):
        video = cv2.VideoCapture(str(VIDEO_DIR / info["file"]))
        try:
            frames = [frame_at(video, row["time_s"]) for row in info["samples"]]
            frame, _, fps = frames[0]
            checks.append({"file": info["file"], "resolution": [frame.shape[1], frame.shape[0]],
                           "fps": fps, "frame_count": int(video.get(cv2.CAP_PROP_FRAME_COUNT)),
                           "decoded_frames": [index for _, index, _ in frames]})
        finally:
            video.release()
    write_json(ROOT / "docs/video-decode.json", checks)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", choices=["A", "B"])
    parser.add_argument("--times", type=float, nargs="+")
    parser.add_argument("--places", nargs="+")
    args = parser.parse_args()
    if args.source:
        review(args.source, args.times or SAMPLES[args.source], ROOT / "data/processed/review", args.places)
    else:
        decode()
        for source, times in SAMPLES.items():
            review(source, times, ROOT / "data/processed/review")
