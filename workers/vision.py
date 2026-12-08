import base64
import logging
import os
import time
from contextlib import contextmanager
from pathlib import Path

import cv2
import numpy as np

from apps.api import config, store
from ml.assets import VIDEO_DIR
from ml.metrics import Stabilizer
from ml.model import Predictor, crop_zone

LOG = logging.getLogger("parkai.vision")
COLORS = {"free": (170, 235, 87), "occupied": (113, 141, 251),
          "unknown": (75, 191, 251), "unavailable": (143, 156, 166)}
MARKS = {"free": "L", "occupied": "O", "unknown": "?", "unavailable": "X"}
VIDEO_ERRORS = (OSError, ValueError, RuntimeError, KeyError, cv2.error)


@contextmanager
def worker_lock(path):
    with path.open("a+b") as stream:
        stream.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def infer(frame, zones, predictor, stabilizer):
    valid = []
    for zone in zones:
        crop = crop_zone(frame, zone["polygon"])
        if crop is not None:
            valid.append((zone["id"], crop))
    probs = predictor.predict([crop for _, crop in valid])
    by_id = dict(zip([key for key, _ in valid], probs, strict=True))
    return {zone["id"]: {"occupancy": stabilizer.update(zone["id"], predictor.label(by_id.get(zone["id"]))),
                        "probability": round(by_id[zone["id"]], 5) if zone["id"] in by_id else None}
            for zone in zones}


def preview_image(frame, zones, states, unavailable):
    width = min(frame.shape[1], 960)
    scale = width / frame.shape[1]
    small = cv2.resize(frame, (width, round(frame.shape[0] * scale)), interpolation=cv2.INTER_AREA)
    for zone in zones:
        identifier = zone["id"]
        pts = (np.array(zone["polygon"]) * scale).astype(np.int32)
        occupancy = "unavailable" if identifier in unavailable else states[identifier]["occupancy"]
        color = COLORS[occupancy]
        cv2.polylines(small, [pts], True, color, 2, cv2.LINE_AA)
        label = f"{identifier} {MARKS[occupancy]}"
        (label_width, label_height), baseline = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, .43, 1)
        x = max(0, min(int(pts.mean(axis=0)[0]) - label_width // 2, width - label_width - 5))
        y = max(label_height + 2, min(int(pts[:, 1].min()) + label_height + 2, small.shape[0] - baseline - 1))
        cv2.rectangle(small, (x, y - label_height - 2), (x + label_width + 4, y + baseline), (16, 20, 25), -1)
        cv2.putText(small, label, (x + 2, y), cv2.FONT_HERSHEY_SIMPLEX, .43, color, 1, cv2.LINE_AA)
    okay, jpg = cv2.imencode(".jpg", small, [cv2.IMWRITE_JPEG_QUALITY, 78])
    return base64.b64encode(jpg.tobytes()).decode("ascii") if okay else None


class Playback:
    def __init__(self, sample_hz=2, confirmations=3):
        if not 0.5 <= sample_hz <= 10 or not 1 <= confirmations <= 10:
            raise ValueError("Échantillonnage ou confirmation hors limites")
        self.interval = 1 / sample_hz
        self.confirmations = confirmations
        self.video = None
        self.begin = None
        self.predictor = None
        self.failed_command = None

    def release(self):
        if self.video is not None:
            self.video.release()
            self.video = None

    def start(self, state):
        self.release()
        if self.predictor is None:
            self.predictor = Predictor()
        camera = config.CAMERA_DEFINITIONS[state["source"]]
        self.zones = camera["zones"]
        plan = config.build_plan(camera["parking_id"])
        self.unavailable = {space["id"] for space in plan["spaces"] if not space["available"]}
        self.video = cv2.VideoCapture(str(VIDEO_DIR / camera["file"]))
        self.fps = self.video.get(cv2.CAP_PROP_FPS)
        self.frames = int(self.video.get(cv2.CAP_PROP_FRAME_COUNT))
        if not self.video.isOpened() or self.frames < 1 or self.fps <= 0:
            raise ValueError("Vidéo absente ou illisible")
        resolution = [int(self.video.get(prop)) for prop in (cv2.CAP_PROP_FRAME_WIDTH, cv2.CAP_PROP_FRAME_HEIGHT)]
        if resolution != camera["size"]:
            raise ValueError("Dimensions incompatibles avec la calibration")
        self.next_time = min(state["media_time_s"] or 0, (self.frames - 1) / self.fps)
        self.begin = state["run_id"]
        self.stabilizer = Stabilizer(self.confirmations)
        self.deadline = 0.0
        self.frame_cursor = -1

    @property
    def duration(self):
        return self.frames / self.fps

    def frame(self, media_time):
        index = min(round(media_time * self.fps), self.frames - 1)
        if index <= self.frame_cursor or index - self.frame_cursor > 32:
            self.video.set(cv2.CAP_PROP_POS_FRAMES, index)
        else:
            for _ in range(self.frame_cursor + 1, index):
                if not self.video.grab():
                    raise ValueError("Image intermédiaire illisible")
        okay, frame = self.video.read()
        if not okay:
            raise ValueError(f"Image {index} illisible")
        self.frame_cursor = index
        return index, frame

    def sample(self, state, media_time):
        index, frame = self.frame(media_time)
        start = time.perf_counter()
        places = infer(frame, self.zones, self.predictor, self.stabilizer)
        inference_ms = round(1000 * (time.perf_counter() - start), 2)
        image = preview_image(frame, self.zones, places, self.unavailable)
        return {**state, "status": "playing", "states": places, "preview": image,
                "frame_index": index, "media_time_s": round(index / self.fps, 3),
                "duration_s": round(self.duration, 3), "processed_at": time.time(),
                "inference_ms": inference_ms, "message": None}

    def tick(self, state):
        if self.begin != state["run_id"] or self.video is None:
            self.start(state)
        if time.monotonic() < self.deadline:
            return None
        if self.next_time >= self.duration:
            state = {**store.initial_state("video", state["source"]),
                     "loop_index": state["loop_index"] + 1, "speed": state["speed"]}
            self.start(state)
        start = time.monotonic()
        updated = self.sample(state, self.next_time)
        self.next_time += self.interval
        self.deadline = max(time.monotonic(), start + self.interval / state["speed"])
        return updated

    def run(self):
        stop = os.environ.get("PARKAI_WORKER_STOP_FILE")
        stop_path = Path(stop) if stop else None
        experiment = Experiment(self)
        try:
            while stop_path is None or not stop_path.exists():
                _, command_id, _, state = store.read()
                if state["data_mode"] == "experiment":
                    self.release()
                    updated = experiment.tick(state)
                    if updated:
                        store.publish(command_id, updated)
                else:
                    experiment.release()
                    if state["data_mode"] != "video" or state["status"] in {"error", "offline"}:
                        self.release()
                    elif state["status"] != "paused":
                        try:
                            updated = self.tick(state)
                            if updated and not store.publish(command_id, updated):
                                self.begin = None
                        except VIDEO_ERRORS as exc:
                            LOG.error("Source %s : %s", state["source"], exc)
                            self.release()
                            store.publish(command_id, failed_source(state))
                time.sleep(.035)
        finally:
            experiment.release()


def failed_source(state):
    return {**state, "status": "error", "states": {}, "preview": None,
            "frame_index": None, "media_time_s": None, "processed_at": time.time(),
            "message": "Données vidéo ou modèle indisponibles."}


class Experiment:
    def __init__(self, playback):
        self.playback = playback
        self.readers = {}
        self.run_id = None

    def release(self):
        for reader in self.readers.values():
            reader.release()
        self.readers.clear()
        self.run_id = None

    def start(self, state):
        self.release()
        self.run_id = state["run_id"]
        experiment = store.initial_experiment()
        channels = experiment["channels"]
        for source, channel in channels.items():
            reader = Playback(1 / self.playback.interval, self.playback.confirmations)
            try:
                if self.playback.predictor is None:
                    self.playback.predictor = Predictor()
                reader.predictor = self.playback.predictor
                reader.start(channel)
                self.readers[source] = reader
            except VIDEO_ERRORS as exc:
                LOG.error("Source %s : %s", source, exc)
                reader.release()
                channels[source] = failed_source(channel)
        self.durations = {
            region: max((reader.duration for source, reader in self.readers.items()
                         if config.SOURCE_REGIONS[source] == region), default=0)
            for region in config.REGIONS
        }
        self.started_at = time.monotonic()
        self.last_sample = {}
        clocks = {region: {**clock, "status": "starting" if self.durations[region] else "error"}
                  for region, clock in experiment["clocks"].items()}
        return {**state, "channels": channels, "clocks": clocks}

    def sample_region(self, region, duration, clock, channels, elapsed):
        if not duration:
            return None
        cycle, phase = divmod(elapsed, duration)
        cycle = int(cycle) + 1
        slot = int(phase / self.playback.interval)
        if self.last_sample.get(region) == (cycle, slot):
            return None
        self.last_sample[region] = cycle, slot
        phase = slot * self.playback.interval
        playing = False
        for source, reader in self.readers.items():
            if config.SOURCE_REGIONS[source] != region:
                continue
            channel = channels[source]
            loop, position = divmod(phase, reader.duration)
            if cycle != clock["cycle"] or loop != channel["loop_index"] or channel["status"] == "error":
                channel = {**store.initial_state("video", source), "loop_index": int(loop)}
                reader.stabilizer = Stabilizer(reader.confirmations)
            try:
                channels[source] = reader.sample(channel, position)
                playing = True
            except VIDEO_ERRORS as exc:
                LOG.error("Source %s : %s", source, exc)
                reader.frame_cursor = reader.frames
                channels[source] = failed_source(channel)
        return {**clock, "cycle": cycle, "time_s": round(phase, 3), "duration_s": round(duration, 3),
                "status": "playing" if playing else "error"}

    def tick(self, state):
        starting = self.run_id != state["run_id"]
        if starting:
            state = self.start(state)
        elapsed = time.monotonic() - self.started_at
        channels = state["channels"].copy()
        clocks = state["clocks"].copy()
        updated = starting
        for region, duration in self.durations.items():
            clock = self.sample_region(region, duration, clocks[region], channels, elapsed)
            if clock is not None:
                clocks[region] = clock
                updated = True
        if updated:
            status = "playing" if any(clock["status"] == "playing" for clock in clocks.values()) else "error"
            return {**state, "clocks": clocks, "status": status, "processed_at": time.time(), "channels": channels}
        return None


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    config.RUNTIME.mkdir(parents=True, exist_ok=True)
    with worker_lock(config.RUNTIME / "vision.lock"):
        store.init_db()
        worker = Playback(float(os.getenv("PARKAI_SAMPLE_HZ", "2")), int(os.getenv("PARKAI_CONFIRMATIONS", "3")))
        try:
            LOG.info("Worker ParkAI prêt")
            worker.run()
        finally:
            worker.release()


if __name__ == "__main__":
    main()
