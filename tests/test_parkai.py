import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event

from apps.api import config, store
from apps.api.main import app
from apps.api.routing import Vehicle, check
from ml.metrics import Stabilizer, metrics

PROFILE = {"length_mm": 4054, "width_mm": 1745, "height_mm": 1430}
REQUEST = {"parking_id": "bercy", "entrance_id": "sud", "vehicle": PROFILE}


@pytest.fixture
def client(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{(tmp_path / 'test.sqlite3').as_posix()}")
    event.listen(engine, "connect", store.sqlite_settings)
    monkeypatch.setattr(store, "engine", engine)
    monkeypatch.setattr(config, "DEMO_CONTROLS", True)
    with TestClient(app, client=("127.0.0.1", 50000)) as http:
        yield http
    engine.dispose()


def api(client, method, path, **kwargs):
    return client.request(method, "/api/v1" + path, **kwargs)


def test_catalogue_and_parkings(client):
    parks = api(client, "GET", "/parkings").json()
    assert len(parks) == 4 and all(park["is_demo"] for park in parks)
    assert api(client, "GET", "/parkings", params={"lat": 43.1, "lon": 4.1, "radius_m": 2000}).json() == []
    assert api(client, "GET", "/parkings/bercy/plan").json()["parking_id"] == "bercy"
    assert api(client, "GET", "/parkings/missing").status_code == 404
    assert api(client, "GET", "/parkings", params={"lat": 180}).status_code == 422
    cars = api(client, "GET", "/vehicles/variants", params={"make": "Peugeot", "model": "208"}).json()
    assert cars[0]["version"] == "v1.0.3"


def test_american_map_has_reference_markers_and_camera_plans(client):
    results = api(client, "GET", "/parkings", params={"region": "usa"}).json()
    assert results and all(park["region"] == "usa" and park["distance_m"] is None for park in results)
    assert all(park["data_mode"] == "unavailable" for park in results)
    assert {park["marker_label"] for park in results} == {"Austin", "Richland"}
    assert all(park["location_reference"] and park["lat"] is not None and park["lon"] is not None for park in results)
    sources = api(client, "GET", "/demo/sources").json()["sources"]
    assert {park["id"] for park in results} == {item["parking_id"] for item in sources if item.get("region") == "usa"}
    for park in results:
        plan = api(client, "GET", f"/parkings/{park['id']}/plan").json()
        assert plan["levels"][0]["id"] == 0 and not plan["entrances"]
        assert plan["spaces"]


def test_gabarit_inclusive_boundary_and_unknown():
    limits = {"width_mm": 2300, "height_mm": 2000}
    assert check(Vehicle(width_mm=1950, height_mm=1900), limits)["status"] == "compatible"
    assert check(Vehicle(width_mm=1951), limits)["status"] == "incompatible"
    assert check(Vehicle(width_mm=1950), limits)["status"] == "unknown"


def test_recommendation_directed_and_constrained(client):
    result = api(client, "POST", "/recommendations", json=REQUEST).json()
    first = result["routes"][0]
    assert first["space_id"] == "A01"
    assert first["distance_m"] == 27
    assert result["checks"]["B07"]["status"] == "unknown"
    assert all(route["space_id"] != "A07" for route in result["routes"])
    height = api(client, "POST", "/recommendations", json=REQUEST | {"vehicle": PROFILE | {"height_mm": 2200}}).json()
    assert height["entry"]["status"] == "incompatible" and not height["routes"]
    missing = api(client, "POST", "/recommendations", json=REQUEST | {"vehicle": {}}).json()
    assert missing["entry"]["status"] == "unknown" and not missing["routes"]
    assisted = api(client, "POST", "/recommendations", json=REQUEST | {"pmr": True}).json()
    assert {route["space_id"] for route in assisted["routes"]} == {"B08"}
    for route in result["routes"]:
        pairs = {(start["id"], end["id"]) for start, end in zip(route["path"], route["path"][1:])}
        assert ("-1-voie-3", "-1-voie-2") not in pairs


def test_confirmation_revalidates_occupation_and_run(client):
    result = api(client, "POST", "/recommendations", json=REQUEST).json()
    body = REQUEST | {"space_id": "A01", "run_id": result["run_id"], "revision": result["revision"]}
    assert api(client, "POST", "/routes/confirm", json=body).status_code == 200
    assert api(client, "POST", "/demo/playback", json={"action": "case", "case": "occupied"}).status_code == 200
    assert api(client, "POST", "/routes/confirm", json=body).status_code == 409
    options = api(client, "POST", "/recommendations", json=REQUEST).json()
    alternative = options["routes"][0]["space_id"]
    assert alternative != "A01"
    assert api(client, "POST", "/demo/playback", json={"action": "scenario"}).status_code == 200
    assert api(client, "POST", "/routes/confirm", json=body | {"space_id": alternative}).status_code == 409


@pytest.mark.parametrize("case", ["closed", "full", "outage"])
def test_scenario_no_false_recommendation(client, case):
    api(client, "POST", "/demo/playback", json={"action": "case", "case": case})
    assert not api(client, "POST", "/recommendations", json=REQUEST).json()["routes"]


def test_expiration_and_old_worker_commit(client):
    store.command({"action": "source", "source": "A"})
    _, token, _, data = store.read()
    fresh = {**data, "status": "playing", "states": {"A01": {"occupancy": "free", "probability": .02}}}
    assert store.publish(token, fresh)
    rev, _, _, data = store.read()
    assert store.snapshot(store.plan_for("bercy"), rev, data)["states"]["A01"]["occupancy"] == "free"
    assert store.snapshot(store.plan_for("bercy"), rev, data, now=data["processed_at"] + 6)["counts"]["free"] == 0
    store.command({"action": "seek", "time_s": 1})
    assert not store.publish(token, fresh)
    assert store.read()[3]["run_id"] != data["run_id"]


def test_experiment_keeps_video_states_separate(client):
    assert api(client, "POST", "/demo/playback", json={"action": "experiment"}).status_code == 200
    revision, token, _, data = store.read()
    assert api(client, "GET", "/health").json()["clock"]["time_s"] == 0
    assert api(client, "GET", "/parkings/bercy/states").json()["states"]["A01"]["occupancy"] == "unknown"
    for source, value in (("A", "free"), ("B", "occupied")):
        data["channels"][source].update(status="playing", states={"A01": {"occupancy": value}},
                                        media_time_s=4.5, frame_index=135, preview=f"image-{source}")
    assert store.publish(token, data)
    a = api(client, "GET", "/demo/preview", params={"source": "A"}).json()
    b = api(client, "GET", "/demo/preview", params={"source": "B"}).json()
    assert a["revision"] == b["revision"] == revision + 1
    assert a["snapshot"]["states"]["A01"]["occupancy"] == "free"
    assert b["snapshot"]["states"]["A01"]["occupancy"] == "occupied"
    assert (a["image"], b["image"]) == ("image-A", "image-B")
    for snapshot, image in ((a["snapshot"], "image-A"), (b["snapshot"], "image-B")):
        path = f"/parkings/{snapshot['parking_id']}/states"
        assert "camera" not in api(client, "GET", path).json()
        response = api(client, "GET", path, params={"camera": True})
        frame = response.json()
        assert response.headers["cache-control"] == "no-store"
        assert frame["camera"] == {"image": image, "frame_index": 135, "media_time_s": 4.5}
        assert frame["revision"] == snapshot["revision"]
        assert frame["states"] == snapshot["states"]
    unavailable = api(client, "GET", "/parkings/seine/states", params={"camera": True}).json()
    assert unavailable["counts"]["free"] == 0 and unavailable["camera"] is None
    expired = store.snapshot(store.plan_for("bercy"), revision + 1, data,
                             data["channels"]["A"]["processed_at"] + 6, include_camera=True)
    assert expired["camera"] is None and expired["states"]["A01"]["occupancy"] == "unknown"
    assert api(client, "GET", "/health").json()["data_mode"] == "experiment"


def test_demo_off_and_cross_origin(client, monkeypatch):
    response = api(client, "POST", "/demo/playback", json={"action": "scenario"}, headers={"origin": "http://other"})
    assert response.status_code == 403
    monkeypatch.setattr(config, "DEMO_CONTROLS", False)
    assert api(client, "GET", "/demo/sources").json()["controls"] is False
    assert api(client, "POST", "/demo/playback", json={"action": "scenario"}).status_code == 403


def test_multilevel_ramp(client):
    options = api(client, "POST", "/recommendations", json=REQUEST | {"parking_id": "seine"}).json()["routes"]
    route = next(route for route in options if route["level"] == -2)
    assert any(step["ramp"] for step in route["steps"])
    assert route["path"][0]["level"] == -1 and route["path"][-1]["level"] == -2


def test_stabilizer_and_false_free_metric():
    stable = Stabilizer()
    assert [stable.update("A01", val) for val in ("free", "free", "free", "occupied", "occupied", "occupied")] == [
        "unknown", "unknown", "free", "unknown", "unknown", "occupied"]
    result = metrics([("free", "free"), ("occupied", "free"), ("unknown", "free"), ("free", "unknown")])
    assert result["false_free"] == {"count": 1, "denominator": 2, "rate": .5}
    assert result["unknown_rate"] == pytest.approx(1 / 3)
