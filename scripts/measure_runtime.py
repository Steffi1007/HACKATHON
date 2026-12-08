"""Measure local HTTP and SSE delivery against the running demo."""
import json
import statistics
import time
from pathlib import Path
from urllib.request import Request, urlopen

BASE = "http://127.0.0.1:8000/api/v1"
OUT = Path(__file__).resolve().parents[1] / "docs/runtime-metrics.json"


def post(path, body):
    request = Request(BASE + path, data=json.dumps(body).encode(), method="POST",
                      headers={"Content-Type": "application/json"})
    with urlopen(request, timeout=8) as response:
        return json.load(response)


def summary(values):
    ordered = sorted(values)
    return {"samples": len(ordered), "median_ms": round(statistics.median(ordered), 2),
            "p95_ms": round(ordered[(95 * len(ordered) + 99) // 100 - 1], 2)}


def main():
    post("/demo/playback", {"action": "scenario"})
    route = {"parking_id": "bercy", "entrance_id": "sud",
             "vehicle": {"length_mm": 4054, "width_mm": 1745, "height_mm": 1430}}
    times = []
    for _ in range(25):
        start = time.perf_counter()
        assert post("/recommendations", route)["routes"]
        times.append(1000 * (time.perf_counter() - start))
    post("/demo/playback", {"action": "source", "source": "A"})
    try:
        delivered, snapshot = [], []
        with urlopen(BASE + "/events", timeout=10) as stream:
            for line in stream:
                if not line.startswith(b"data: "):
                    continue
                event = json.loads(line[6:])
                if event["freshness"] != "recent" or event["media_time_s"] is None:
                    continue
                received = time.time()
                delivered.append(1000 * (received - event["processed_at"]))
                with urlopen(BASE + "/parkings/bercy/states", timeout=5) as response:
                    state = json.load(response)
                assert state["revision"] >= event["revision"]
                snapshot.append(1000 * (time.time() - event["processed_at"]))
                if len(delivered) == 12:
                    break
        report = {"deterministic_recommendations_local_http": summary(times), "worker_to_sse_local": summary(delivered),
                  "worker_to_snapshot_http_local": summary(snapshot)}
        OUT.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(report)
    finally:
        post("/demo/playback", {"action": "scenario"})


if __name__ == "__main__":
    main()
