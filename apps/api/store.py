import json
import time
import uuid
from datetime import datetime, timezone

from sqlalchemy import (JSON, Column, Float, ForeignKey, ForeignKeyConstraint, Integer,
                        MetaData, String, Table, create_engine, event, select, update)
from sqlalchemy.dialects.sqlite import insert

from apps.api.config import CATALOG, PARKINGS, REGIONS, ROOT, RUNTIME, SOURCES, TTL, USA_CAMERAS, build_plan

RUNTIME.mkdir(parents=True, exist_ok=True)
engine = create_engine(f"sqlite:///{(RUNTIME / 'parkai.sqlite3').as_posix()}", connect_args={"timeout": 10})
schema = MetaData()
parking = Table("parking", schema, Column("id", String, primary_key=True),
                Column("data", JSON, nullable=False), Column("plan", JSON, nullable=False))
space = Table("space", schema, Column("parking_id", ForeignKey("parking.id"), primary_key=True),
              Column("id", String, primary_key=True), Column("data", JSON, nullable=False))
vehicle = Table("vehicle", schema, Column("id", String, primary_key=True), Column("data", JSON, nullable=False))
replay = Table("replay", schema, Column("id", String, primary_key=True), Column("data", JSON, nullable=False))
runtime = Table("runtime", schema, Column("id", Integer, primary_key=True),
                Column("revision", Integer, nullable=False), Column("command_id", Integer, nullable=False),
                Column("command", JSON, nullable=False), Column("data", JSON, nullable=False))
occupancy = Table("occupancy_event", schema, Column("id", Integer, primary_key=True),
                  Column("run_id", ForeignKey("replay.id"), nullable=False),
                  Column("parking_id", String, nullable=False), Column("space_id", String, nullable=False),
                  Column("revision", Integer, nullable=False), Column("processed_at", Float, nullable=False),
                  Column("data", JSON, nullable=False),
                  ForeignKeyConstraint(["parking_id", "space_id"], ["space.parking_id", "space.id"]))


@event.listens_for(engine, "connect")
def sqlite_settings(connection, _):
    cursor = connection.cursor()
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


def now_text(value=None):
    return datetime.fromtimestamp(value if value is not None else time.time(), timezone.utc).isoformat()


def run_id():
    return uuid.uuid4().hex


def initial_state(mode="scenario", source=None):
    return {"data_mode": mode, "source": source, "run_id": run_id(), "loop_index": 0,
            "frame_index": None, "media_time_s": None, "duration_s": None,
            "status": "ready" if mode == "scenario" else "starting", "speed": 1,
            "processed_at": time.time(), "states": {}, "scenario": "initial",
            "closed_edges": [], "preview": None, "message": None}


def initial_experiment():
    return {**initial_state("experiment"), "channels": {source: initial_state("video", source) for source in SOURCES},
            "clocks": {region: {"start_hour": 9, "time_s": 0, "duration_s": None, "cycle": 1,
                               "status": "starting"} for region in REGIONS}}


def video_states(state):
    if state["data_mode"] == "experiment":
        return state["channels"]
    return {state["source"]: state} if state["source"] else {}


def init_db():
    from alembic import command
    from alembic.config import Config

    config = Config()
    config.set_main_option("script_location", str(ROOT / "apps/api/migrations"))
    with engine.begin() as conn:
        config.attributes["connection"] = conn
        command.upgrade(config, "head")
        for identifier, name, address, lat, lon in PARKINGS:
            plan = build_plan(identifier)
            region = "usa" if identifier in USA_CAMERAS else "paris"
            data = {"id": identifier, "name": name, "address": address, "lat": lat, "lon": lon,
                    "region": region, "is_demo": True}
            reference = USA_CAMERAS.get(identifier, {}).get("map_reference")
            if reference:
                data.update(address=reference["label"], lat=reference["lat"], lon=reference["lon"],
                            marker_label=reference["city"], location_reference=reference["description"])
            parked = insert(parking).values(id=identifier, data=data, plan=plan)
            conn.execute(parked.on_conflict_do_update(index_elements=["id"],
                         set_={"data": parked.excluded.data, "plan": parked.excluded.plan}))
            spots = insert(space)
            conn.execute(spots.on_conflict_do_update(index_elements=["parking_id", "id"], set_={"data": spots.excluded.data}),
                         [{"parking_id": identifier, "id": item["id"], "data": item} for item in plan["spaces"]])
        if CATALOG.exists():
            conn.execute(insert(vehicle).on_conflict_do_nothing(),
                         [{"id": row["id"], "data": row} for row in json.loads(CATALOG.read_text(encoding="utf-8"))])
        state = initial_state()
        conn.execute(insert(runtime).values(id=1, revision=1, command_id=0,
                     command={"action": "scenario"}, data=state).on_conflict_do_nothing())


def plan_for(identifier):
    with engine.connect() as conn:
        return conn.scalar(select(parking.c.plan).where(parking.c.id == identifier))


def parks():
    with engine.connect() as conn:
        return conn.execute(select(parking.c.data, parking.c.plan).order_by(parking.c.id)).all()


def variants():
    with engine.connect() as conn:
        return list(conn.scalars(select(vehicle.c.data).order_by(vehicle.c.id)))


def read():
    with engine.connect() as conn:
        row = conn.execute(select(runtime).where(runtime.c.id == 1)).one()
    return row.revision, row.command_id, row.command, row.data


def command(action):
    with engine.begin() as conn:
        # Acquire the SQLite write lock before reading the previous command and run.
        conn.execute(update(runtime).where(runtime.c.id == 1).values(command_id=runtime.c.command_id + 1))
        row = conn.execute(select(runtime).where(runtime.c.id == 1)).one()
        state = row.data.copy()
        name = action["action"]
        if name == "scenario":
            state = initial_state()
        elif name == "experiment":
            state = initial_experiment()
        elif name == "source":
            state = initial_state("video", action["source"])
        elif name in {"restart", "seek"}:
            if state["data_mode"] != "video":
                raise ValueError("Sélectionnez une vidéo.")
            state = {**initial_state("video", state["source"]), "speed": state["speed"],
                     "media_time_s": action.get("time_s", 0)}
        elif name == "case":
            if state["data_mode"] != "scenario":
                raise ValueError("Activez le mode scénario.")
            state.update(scenario=action["case"], processed_at=time.time())
            state["closed_edges"] = ["-1-sud>-1-ouest"] if action["case"] == "closed" else []
        elif state["data_mode"] != "video":
            raise ValueError("Sélectionnez une vidéo.")
        elif name == "pause":
            if state["status"] not in {"playing", "paused"}:
                raise ValueError("La lecture doit être active.")
            state["status"] = "paused"
        elif name == "play":
            state.update(status="starting", processed_at=time.time())
        elif name == "speed":
            state["speed"] = action["speed"]
        elif name == "fail":
            state.update(status="offline", states={}, preview=None, frame_index=None,
                         message="Panne simulée", processed_at=time.time())
        commit(conn, row, state, command=action)
    return row.revision + 1


def commit(conn, row, state, command=None):
    revision = row.revision + 1
    conn.execute(insert(replay).values(id=state["run_id"], data=state_without_images(state))
                 .on_conflict_do_update(index_elements=["id"], set_={"data": state_without_images(state)}))
    previous_channels = video_states(row.data)
    changes = []
    for source, channel in video_states(state).items():
        previous = previous_channels.get(source)
        old = previous["states"] if previous and previous["run_id"] == channel["run_id"] else {}
        for key in old.keys() | channel["states"].keys():
            before = old.get(key, {}).get("occupancy", "unknown")
            after = channel["states"].get(key, {}).get("occupancy", "unknown")
            if before != after:
                changes.append({"run_id": state["run_id"], "parking_id": SOURCES[source], "space_id": key,
                                "revision": revision, "processed_at": channel["processed_at"],
                                "data": {"from": before, "to": after, "media_time_s": channel["media_time_s"]}})
    if changes:
        conn.execute(insert(occupancy), changes)
    values = {"data": state, "revision": revision}
    if command is not None:
        values["command"] = command
    conn.execute(update(runtime).where(runtime.c.id == 1).values(**values))


def state_without_images(state):
    return {key: value for key, value in state.items() if key not in {"preview", "states", "channels"}}


def publish(command_id, state):
    with engine.begin() as conn:
        lock = conn.execute(update(runtime).where(runtime.c.id == 1, runtime.c.command_id == command_id)
                            .values(command_id=runtime.c.command_id))
        if lock.rowcount != 1:
            return False
        row = conn.execute(select(runtime).where(runtime.c.id == 1)).one()
        commit(conn, row, state)
    return True


def freshness(state, now=None):
    if state["data_mode"] == "scenario":
        return "simulated"
    if state["status"] == "paused" and state["preview"]:
        return "paused"
    if state["status"] in {"offline", "error"}:
        return "unknown"
    if (now if now is not None else time.time()) - state["processed_at"] > TTL:
        return "stale"
    if state["status"] != "playing":
        return "unknown"
    return "recent"


def experiment_clocks(state):
    clocks = state.get("clocks")
    if clocks is None:
        legacy = state.get("clock")
        clocks = {"paris": {**legacy, "status": state["status"]}} if legacy else {}
    if freshness(state) == "stale":
        return {region: {**clock, "status": "stale"} if clock["status"] == "playing" else clock
                for region, clock in clocks.items()}
    return clocks


def scenario_status(spot, case):
    if not spot["available"]:
        return "unavailable"
    identifier = spot["id"]
    if case == "outage":
        return "unknown"
    if case == "full" or case == "occupied" and identifier == "A01":
        return "occupied"
    if identifier in {"B02", "B04", "A05", "A08", "C02", "D03", "C08"}:
        return "occupied"
    return "unknown" if identifier in {"B03", "C04"} else "free"


def snapshot(plan, revision, state, now=None, *, include_camera=False):
    if state["data_mode"] == "experiment":
        channel = next((channel for source, channel in video_states(state).items()
                        if SOURCES[source] == plan["parking_id"]), None)
        if channel is not None:
            return snapshot(plan, revision, channel, now, include_camera=include_camera)
    fresh = freshness(state, now)
    active = SOURCES.get(state["source"]) == plan["parking_id"]
    simulated = state["data_mode"] == "scenario" and plan["parking_id"] not in USA_CAMERAS
    source_mode = "scenario" if simulated else "video" if active else "unavailable"
    place_states = {}
    for spot in plan["spaces"]:
        sample = state["states"].get(spot["id"], {}) if active and fresh in {"recent", "paused"} else {}
        value = scenario_status(spot, state["scenario"]) if source_mode == "scenario" else sample.get("occupancy", "unknown")
        if not spot["available"]:
            value = "unavailable"
        place_states[spot["id"]] = {
            "occupancy": value, "probability": sample.get("probability") if spot["available"] else None,
            "data_mode": source_mode, "freshness": fresh if source_mode != "unavailable" else "unknown",
            "observed_at": now_text(state["processed_at"]) if sample or source_mode == "scenario" else None,
            "media_time_s": state["media_time_s"] if sample else None,
        }
    counts = {name: 0 for name in ("free", "occupied", "unknown", "unavailable")}
    for item in place_states.values():
        counts[item["occupancy"]] += 1
    result = {"parking_id": plan["parking_id"], "revision": revision, "run_id": state["run_id"], "is_demo": True,
              "data_mode": source_mode, "source": state["source"] if active else None,
              "freshness": fresh if source_mode != "unavailable" else "unknown", "status": state["status"],
              "counts": counts, "states": place_states, "closed_edges": state["closed_edges"],
              "duration_s": state["duration_s"] if active else None}
    if include_camera:
        result["camera"] = None
        if active and fresh in {"recent", "paused"} and state["preview"]:
            result["camera"] = {"image": state["preview"], "frame_index": state["frame_index"],
                                "media_time_s": state["media_time_s"]}
    return result
