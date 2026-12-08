from typing import Annotated, Literal

import networkx as nx
from pydantic import BaseModel, ConfigDict, Field

Dimension = Annotated[int, Field(ge=600, le=15000)]
MARGINS = {"length_mm": 500, "width_mm": 350, "height_mm": 100}
NAMES = {"length_mm": "Longueur", "width_mm": "Largeur", "height_mm": "Hauteur"}


class Vehicle(BaseModel):
    model_config = ConfigDict(extra="forbid")
    length_mm: Dimension | None = None
    width_mm: Dimension | None = None
    height_mm: Dimension | None = None


class RequestRoute(BaseModel):
    model_config = ConfigDict(extra="forbid")
    parking_id: str = Field(max_length=32)
    entrance_id: str = Field(max_length=32)
    vehicle: Vehicle = Field(default_factory=Vehicle)
    ev: bool = False
    pmr: bool = False


class Confirmation(RequestRoute):
    space_id: str = Field(max_length=32)
    run_id: str = Field(min_length=1, max_length=64)
    revision: int = Field(ge=1)


def check(vehicle, limits):
    problems, missing = [], []
    for key, maximum in limits.items():
        value = getattr(vehicle, key)
        name = NAMES[key]
        if value is None or maximum is None:
            missing.append(f"{name} à vérifier.")
        elif value + MARGINS[key] > maximum:
            problems.append(f"{name} requise {value + MARGINS[key]} mm, limite {maximum} mm.")
    return {"status": "incompatible" if problems else "unknown" if missing else "compatible",
            "reasons": problems + missing}


def all_routes(plan, snapshot, request):
    entry = next((item for item in plan["entrances"] if item["id"] == request.entrance_id), None)
    if entry is None:
        raise LookupError("Entrée introuvable.")
    entry_check = check(request.vehicle, entry["limits"])
    graph, possible, topology = nx.DiGraph(), nx.DiGraph(), nx.DiGraph()
    nodes = {node["id"]: node for node in plan["nodes"]}
    by_id = {}
    for network in (graph, possible, topology):
        network.add_nodes_from(nodes)
    for edge in plan["edges"]:
        if not edge["open"] or edge["id"] in snapshot["closed_edges"]:
            continue
        start, end = edge["from"], edge["to"]
        limit = check(request.vehicle, edge["limits"])["status"]
        by_id[start, end] = edge
        topology.add_edge(start, end)
        if limit != "incompatible":
            possible.add_edge(start, end)
        if limit == "compatible":
            graph.add_edge(start, end, weight=edge["length_m"])
    lengths, paths = nx.single_source_dijkstra(graph, entry["node"])
    reachable = nx.descendants(possible, entry["node"])
    accessible = nx.descendants(topology, entry["node"])
    routes, checks = [], {}
    for spot in plan["spaces"]:
        identifier, destination = spot["id"], spot["node"]
        space_check = check(request.vehicle, spot["limits"])
        reasons = entry_check["reasons"] + space_check["reasons"]
        if any(c["status"] == "incompatible" for c in (entry_check, space_check)):
            status = "incompatible"
        elif destination not in accessible:
            status = "incompatible"
            reasons.append("Aucun trajet ouvert depuis cette entrée.")
        elif destination not in reachable:
            status = "incompatible"
            reasons.append("Le gabarit dépasse une limite de voie ou de rampe.")
        elif destination not in paths or any(c["status"] == "unknown" for c in (entry_check, space_check)):
            status = "unknown"
            if not reasons:
                reasons.append("Gabarit des voies à vérifier.")
        else:
            status = "compatible"
        checks[identifier] = {"status": status, "reasons": list(dict.fromkeys(reasons))}
        if (status != "compatible" or snapshot["states"][identifier]["occupancy"] != "free"
                or request.ev and not spot["ev"] or request.pmr and not spot["pmr"]):
            continue
        path = paths[destination]
        steps = []
        for start, end in zip(path, path[1:]):
            edge = by_id[start, end]
            if steps and steps[-1]["instruction"] == edge["instruction"]:
                steps[-1]["distance_m"] += edge["length_m"]
            else:
                steps.append({"instruction": edge["instruction"], "distance_m": edge["length_m"],
                              "level": nodes[end]["level"], "ramp": edge["ramp"]})
        routes.append({"space_id": identifier, "level": spot["level"], "row": spot["row"],
                       "distance_m": lengths[destination], "steps": steps,
                       "path": [nodes[key] for key in path], "entrance_id": entry["id"]})
    return {"entry": entry_check, "checks": checks, "margins_mm": MARGINS,
            "routes": sorted(routes, key=lambda route: (route["distance_m"], route["space_id"])),
            "run_id": snapshot["run_id"], "revision": snapshot["revision"], "data_mode": snapshot["data_mode"]}
