import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RUNTIME = Path(os.environ.get("PARKAI_RUNTIME", ROOT / "data/runtime"))
CATALOG = ROOT / "configs/vehicles.json"
CAMERAS = ROOT / "configs/cameras.json"
TTL = float(os.environ.get("PARKAI_TTL_SECONDS", "5"))
DEMO_CONTROLS = os.environ.get("PARKAI_DEMO_CONTROLS") == "1"
MAP_STYLE = os.environ.get("PARKAI_MAP_STYLE", "https://tiles.openfreemap.org/styles/dark")

PARKINGS = (
    ("bercy", "Bercy Village", "Cour Saint-Émilion", 48.83363, 2.38655),
    ("cour", "Les Jardins de Bercy", "Rue Joseph Kessel", 48.83753, 2.38128),
    ("seine", "Quai de Seine", "Quai de Bercy", 48.83287, 2.37524),
    ("quai", "Port de la Gare", "Quai François Mauriac", 48.83385, 2.37060),
)
CENTER = {"lat": 48.835, "lon": 2.3818}
CAMERA_DEFINITIONS = {
    **json.loads(CAMERAS.read_text(encoding="utf-8")),
    **json.loads((ROOT / "configs/camera-us.json").read_text(encoding="utf-8")),
}
SOURCES = {source: camera["parking_id"] for source, camera in CAMERA_DEFINITIONS.items()}
SOURCE_REGIONS = {source: camera.get("region", "paris") for source, camera in CAMERA_DEFINITIONS.items()}
REGIONS = tuple(dict.fromkeys(SOURCE_REGIONS.values()))
USA_CAMERAS = {camera["parking_id"]: camera for camera in CAMERA_DEFINITIONS.values() if camera.get("region") == "usa"}
PARKINGS += tuple((identifier, camera["parking_name"], "États-Unis · site de captation non publié", None, None)
                  for identifier, camera in USA_CAMERAS.items())
PARIS_LAYOUTS = {
    "bercy": (630, 405, 192, 0, "indoor"),
    "cour": (650, 401, 204, 12, "outdoor"),
    "seine": (680, 431, 211, 0, "indoor"),
    "quai": (740, 377, 176, 18, "outdoor"),
}


def build_usa_plan(identifier):
    camera = USA_CAMERAS[identifier]
    layout = camera["plan"]
    spaces, nodes = [], []
    for zone in camera["zones"]:
        place = zone["id"]
        row, position = place[0], int(place[1:]) - 1
        x, y = layout["rows"][row]
        x += 60 * position
        nodes.append({"id": place, "level": 0, "x": x + 24, "y": y + 34, "kind": "space"})
        spaces.append({"id": place, "level": 0, "row": row, "node": place,
                       "polygon": [[x, y], [x + 48, y], [x + 48, y + 68], [x, y + 68]],
                       "limits": {"length_mm": None, "width_mm": None, "height_mm": None},
                       "ev": False, "pmr": False, "available": True})
    return {"parking_id": identifier, "version": camera["version"],
            "levels": [{"id": 0, "label": "Extérieur", "width": layout["width"], "height": layout["height"],
                        "aisle_y": layout["aisle_y"], "surface": "outdoor", "islands": layout["islands"]}],
            "entrances": [], "spaces": spaces, "nodes": nodes, "edges": [],
            "provenance": f"Plan des {len(spaces)} places observées · tracé d’après la caméra"}


def build_plan(parking_id):
    if parking_id in USA_CAMERAS:
        return build_usa_plan(parking_id)
    multilevel = parking_id == "seine"
    width_px, height_px, aisle, row_shift, surface = PARIS_LAYOUTS[parking_id]
    west, east = 51, width_px - 50
    levels, nodes, edges, spaces, entrances = [], [], [], [], []

    def node(level, name, x, y, kind="junction"):
        identifier = f"{level}-{name}"
        nodes.append({"id": identifier, "level": level, "x": x, "y": y, "kind": kind})
        return identifier

    def edge(a, b, distance, instruction, *, width=2900, height=2100, open_=True, ramp=False):
        edges.append({"id": f"{a}>{b}", "from": a, "to": b, "length_m": distance,
                      "limits": {"width_mm": width, "height_mm": height},
                      "open": open_, "instruction": instruction, "ramp": ramp})

    for level in ([-1, -2] if multilevel else [-1]):
        islands = [[112, 28, width_px - 224, 18]] if surface == "outdoor" else [
            [column * width_px // 4 - 9, 47, 18, 12] for column in range(1, 4)
        ]
        levels.append({"id": level, "label": f"Niveau {level}".replace("-", "−"),
                       "width": width_px, "height": height_px, "aisle_y": aisle,
                       "surface": surface, "islands": islands})
        south = node(level, "sud", west, height_px - 40, "entrance" if level == -1 else "ramp")
        north = node(level, "nord", east, 41, "entrance" if level == -1 else "junction")
        left = node(level, "ouest", west, aisle)
        right = node(level, "est", east, aisle)
        if level == -1:
            entrances.extend([
                {"id": "sud", "name": "Entrée Sud", "node": south,
                 "limits": {"height_mm": 2100, "width_mm": 2800}},
                {"id": "nord", "name": "Entrée Nord", "node": north,
                 "limits": {"height_mm": 1950, "width_mm": 2650}},
            ])
        edge(south, left, 16, "Avancez jusqu’à l’allée centrale, puis tournez à droite.")
        edge(north, right, 16, "Avancez jusqu’à l’allée centrale, puis tournez à droite.", height=1950)
        edge(right, north, 16, "Remontez vers l’entrée Nord.", height=1950)
        centers = [round(west + 63 + i * (east - west - 126) / 7) for i in range(8)]
        access = [node(level, f"voie-{i}", x, aisle, "access") for i, x in enumerate(centers)]
        for a, b in zip([left, *access], [*access, right], strict=True):
            edge(a, b, 6, "Suivez l’allée centrale vers l’est.")
            if a != access[2]:
                edge(b, a, 6, "Suivez l’allée centrale vers l’ouest.")
        if level == -1:
            bypass_left = node(level, "detour-ouest", centers[2], aisle + 32)
            bypass_right = node(level, "detour-est", centers[3], aisle + 32)
            edge(access[3], bypass_right, 15, "Tournez vers l’allée de contournement.")
            edge(bypass_right, bypass_left, 6, "Suivez le contournement vers l’ouest.")
            edge(bypass_left, access[2], 15, "Rejoignez l’allée centrale.")
        if level == -2:
            edge("-1-est", south, 22, "Prenez la rampe et descendez au niveau −2.", width=2700, height=2000, ramp=True)
        for row, y in (("A", aisle - 107), ("B", aisle + 55)):
            for i, access_node in enumerate(access):
                name = f"{row}{i + 1:02}"
                identifier = name if level == -1 else f"C{i + 1:02}" if row == "A" else f"D{i + 1:02}"
                x = centers[i] - 23 + (row_shift if row == "B" else 0)
                spot = node(level, identifier, x + 23, y + 34, "space")
                edge(access_node, spot, 5,
                     f"Tournez vers la place {identifier}, rangée {identifier[0]}.", width=2650)
                spaces.append({
                    "id": identifier, "level": level, "row": identifier[0], "node": spot,
                    "polygon": [[x, y], [x + 46, y], [x + 46, y + 68], [x, y + 68]],
                    "limits": {"length_mm": 5050 if i in (0, 3) else 5400,
                               "width_mm": 2400 if i in (0, 3) else 2600 if i < 6 else 3100,
                               "height_mm": None if i == 6 and row == "B" else 2100},
                    "ev": i in (4, 5), "pmr": i == 7, "available": not (i == 6 and row == "A"),
                })
    return {"parking_id": parking_id, "version": "schema-demo-v2", "levels": levels,
            "entrances": entrances, "spaces": spaces, "nodes": nodes, "edges": edges,
            "provenance": "Plan et gabarits synthétiques"}
