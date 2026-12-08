import asyncio
import json
import math
from contextlib import asynccontextmanager
from ipaddress import ip_address
from typing import Literal
from urllib.parse import urlsplit

from fastapi import APIRouter, FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, model_validator

from apps.api import config, store
from apps.api.routing import Confirmation, Dimension, RequestRoute, Vehicle, all_routes


@asynccontextmanager
async def lifespan(_app):
    store.init_db()
    yield


app = FastAPI(title="ParkAI", version="0.1.0", lifespan=lifespan)
api = APIRouter(prefix="/api/v1")
DIST = config.ROOT / "apps/web/dist"


@api.get("/health")
def health():
    revision, _, _, state = store.read()
    clocks = store.experiment_clocks(state)
    return {"status": "ok", "database": "sqlite", "revision": revision, "data_mode": state["data_mode"],
            "model_present": (config.ROOT / "models/occupancy.safetensors").exists(),
            "map_style": config.MAP_STYLE, "center": config.CENTER, "clock": clocks.get("paris"), "clocks": clocks}


def get_plan(identifier):
    plan = store.plan_for(identifier)
    if plan is None:
        raise HTTPException(404, "Parking introuvable.")
    return plan


def current(plan, *, include_camera=False):
    revision, _, _, data = store.read()
    return store.snapshot(plan, revision, data, include_camera=include_camera)


def distance(lat, lon, park):
    a = math.sin(math.radians(park["lat"] - lat) / 2) ** 2
    a += math.cos(math.radians(lat)) * math.cos(math.radians(park["lat"])) * math.sin(math.radians(park["lon"] - lon) / 2) ** 2
    return round(12_742_000 * math.asin(math.sqrt(min(1, a))))


@api.get("/parkings")
def parkings(
    q: str = Query("", max_length=100), ev: bool = False, pmr: bool = False,
    region: Literal["paris", "usa"] = "paris",
    compatible: bool = False, length_mm: Dimension | None = None,
    width_mm: Dimension | None = None, height_mm: Dimension | None = None,
    lat: float = Query(config.CENTER["lat"], ge=-90, le=90),
    lon: float = Query(config.CENTER["lon"], ge=-180, le=180),
    radius_m: float | None = Query(None, gt=0, le=50000),
):
    revision, _, _, state = store.read()
    results = []
    vehicle = Vehicle(length_mm=length_mm, width_mm=width_mm, height_mm=height_mm)
    for data, plan in store.parks():
        if data["region"] != region:
            continue
        located = data["lat"] is not None and data["lon"] is not None and not data.get("location_reference")
        meters = distance(lat, lon, data) if located else None
        if q.casefold().strip() not in (data["name"] + " " + data["address"]).casefold():
            continue
        if radius_m is not None and (meters is None or meters > radius_m):
            continue
        if (ev or pmr) and not any((not ev or s["ev"]) and (not pmr or s["pmr"]) for s in plan["spaces"]):
            continue
        snapshot = store.snapshot(plan, revision, state)
        compatible_count = None
        if any(value is not None for value in (length_mm, width_mm, height_mm)):
            candidates = set()
            for entry in plan["entrances"]:
                results_for_entry = all_routes(plan, snapshot, RequestRoute(
                    parking_id=data["id"], entrance_id=entry["id"], vehicle=vehicle, ev=ev, pmr=pmr))
                candidates.update(route["space_id"] for route in results_for_entry["routes"])
            compatible_count = len(candidates)
        if compatible and not compatible_count:
            continue
        results.append({**data, "distance_m": meters, "counts": snapshot["counts"],
                        "freshness": snapshot["freshness"], "data_mode": snapshot["data_mode"],
                        "compatible_count": compatible_count, "duration_s": snapshot["duration_s"]})
    return sorted(results, key=lambda park: (park["distance_m"] is None, park["distance_m"] or 0, park["id"]))


@api.get("/parkings/{identifier}")
def detail(identifier: str):
    plan = get_plan(identifier)
    data = next(park for park, _ in store.parks() if park["id"] == identifier)
    return {**data, "entrances": plan["entrances"], "provenance": plan["provenance"]}


@api.get("/parkings/{identifier}/plan")
def plan(identifier: str):
    return get_plan(identifier)


@api.get("/parkings/{identifier}/states")
def states(identifier: str, response: Response, camera: bool = False):
    if camera:
        response.headers["Cache-Control"] = "no-store"
    return current(get_plan(identifier), include_camera=camera)


@api.get("/vehicles/makes")
def makes():
    return sorted({row["make"] for row in store.variants()})


@api.get("/vehicles/models")
def models(make: str = Query(max_length=100)):
    return sorted({row["model"] for row in store.variants() if row["make"] == make})


@api.get("/vehicles/variants")
def variants(make: str | None = Query(None, max_length=100), model: str | None = Query(None, max_length=100),
             offset: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=100)):
    rows = [row for row in store.variants() if (not make or row["make"] == make) and (not model or row["model"] == model)]
    return rows[offset:offset + limit]


def routing(body):
    plan = get_plan(body.parking_id)
    try:
        return all_routes(plan, current(plan), body)
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc


@api.post("/compatibility")
def compatibility(body: RequestRoute):
    result = routing(body)
    return {key: value for key, value in result.items() if key != "routes"}


@api.post("/recommendations")
def recommendations(body: RequestRoute):
    return routing(body)


@api.post("/routes/confirm")
def confirm(body: Confirmation):
    result = routing(body)
    if result["run_id"] != body.run_id or body.revision > result["revision"]:
        raise HTTPException(409, "La source a changé. Actualisez le plan.")
    route = next((route for route in result["routes"] if route["space_id"] == body.space_id), None)
    if route is None:
        raise HTTPException(409, "La place ou le trajet n’est plus disponible.")
    return {**route, "revision": result["revision"], "run_id": result["run_id"], "data_mode": result["data_mode"]}


@api.get("/events")
async def events(request: Request):
    async def stream():
        last, tick = None, 0
        while not await request.is_disconnected():
            revision, _, _, data = await asyncio.to_thread(store.read)
            freshness = store.freshness(data)
            if (revision, freshness) != last:
                last = revision, freshness
                clocks = store.experiment_clocks(data)
                message = json.dumps({"revision": revision, "freshness": freshness, "run_id": data["run_id"],
                                      "processed_at": data["processed_at"], "media_time_s": data["media_time_s"],
                                      "clock": clocks.get("paris"), "clocks": clocks})
                yield f"id: {revision}\nevent: snapshot\ndata: {message}\n\n"
            elif tick % 40 == 0:
                yield ": heartbeat\n\n"
            tick += 1
            await asyncio.sleep(.25)
    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


def is_local_control(request):
    if not config.DEMO_CONTROLS or not request.client:
        return False
    try:
        loopback = ip_address(request.client.host).is_loopback
    except ValueError:
        return False
    origin = request.headers.get("origin")
    return loopback and (not origin or urlsplit(origin).netloc == request.headers.get("host"))


class Playback(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["source", "scenario", "experiment", "case", "play", "pause", "restart", "seek", "speed", "fail"]
    source: str | None = Field(default=None, max_length=16)
    case: Literal["initial", "occupied", "closed", "full", "outage"] | None = None
    time_s: float | None = Field(default=None, ge=0, le=120)
    speed: Literal[0.5, 1, 2, 4] | None = None

    @model_validator(mode="after")
    def require_parameter(self):
        key = {"source": "source", "case": "case", "seek": "time_s", "speed": "speed"}.get(self.action)
        if key and getattr(self, key) is None:
            raise ValueError(f"{key} requis")
        if self.source is not None and self.source not in config.SOURCES:
            raise ValueError("Source vidéo inconnue.")
        return self


@api.get("/demo/sources")
def sources(request: Request):
    return {"controls": is_local_control(request), "sources": [
        {"id": "A", "name": "A · Vue aérienne", "parking_id": "bercy"},
        {"id": "B", "name": "B · Vue oblique", "parking_id": "cour"},
        *({"id": key, "name": camera["name"], "parking_id": camera["parking_id"], "region": camera["region"]}
          for key, camera in config.CAMERA_DEFINITIONS.items() if camera.get("region") == "usa"),
    ]}


@api.post("/demo/playback")
def playback(body: Playback, request: Request):
    if not is_local_control(request):
        raise HTTPException(403, "Commandes locales désactivées.")
    try:
        return {"revision": store.command(body.model_dump(exclude_none=True))}
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@api.get("/demo/preview")
def preview(request: Request, source: str | None = Query(None, max_length=16)):
    revision, _, _, data = store.read()
    if source is not None and source not in config.SOURCES:
        raise HTTPException(404, "Source vidéo inconnue.")
    channel = data
    if data["data_mode"] == "experiment":
        selected = source or "A"
        channel = data["channels"].get(selected) or store.initial_state("video", selected)
    clock = store.experiment_clocks(data).get(config.SOURCE_REGIONS.get(channel["source"], "paris"))
    public = store.state_without_images(channel)
    active = config.SOURCES.get(channel["source"], "bercy")
    snapshot = store.snapshot(get_plan(active), revision, data)
    return {**public, "revision": revision, "image": channel["preview"] if is_local_control(request) else None,
            "snapshot": snapshot, "freshness": store.freshness(channel), "clock": clock}


app.include_router(api)
if (DIST / "assets").exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="web-assets")


@app.get("/{path:path}", include_in_schema=False)
def spa(path: str):
    if path.startswith(("api/", "assets/")):
        raise HTTPException(404)
    index = DIST / "index.html"
    if not index.exists():
        raise HTTPException(503, "Compilez l’interface avec npm run build.")
    return FileResponse(index)
