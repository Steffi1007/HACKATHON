import argparse
import csv
import hashlib
import re
import tarfile
from collections import Counter
from pathlib import Path
from zipfile import ZipFile

from ml.assets import EXPECTED, RAW, ROOT, digest, write_json

PROCESSED = ROOT / "data/processed"
FROZEN = ROOT / "data/annotations"
FIELDS = ["split", "label", "camera", "day", "frame", "zone", "source", "crop"]
PKLOT = re.compile(
    r"PKLot/PKLotSegmented/(PUC|UFPR04|UFPR05)/([^/]+)/(\d{4}-\d{2}-\d{2})/"
    r"(Empty|Occupied)/([^/#]+)#(\d+)\.jpg$", re.IGNORECASE
)
CNR = re.compile(r"PATCHES/[^/]+/(\d{4}-\d{2}-\d{2})/camera(\d+)/(.+)_(\d+)\.jpg$", re.IGNORECASE)


def bucket(value, n):
    return int.from_bytes(hashlib.sha256(value.encode()).digest()[:4], "big") % n


def record(rows, directory, source, split, label, camera, day, frame, zone, content):
    filename = hashlib.sha256(source.encode()).hexdigest()[:20] + ".jpg"
    crop = directory / filename
    crop.write_bytes(content)
    rows.append(dict(zip(FIELDS, (split, label, camera, day, frame, zone, source,
                                  crop.relative_to(ROOT).as_posix()), strict=True)))


def save(name, rows, info):
    if not rows:
        raise ValueError(f"Aucune image préparée : {name}")
    path = PROCESSED / (name + ".csv")
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    counts = Counter(f"{row['split']}/{row['label']}/{row['camera']}" for row in rows)
    write_json(PROCESSED / (name + ".json"), {
        **info, "samples": len(rows), "groups": dict(sorted(counts.items())), "split_sha256": digest(path)
    })
    print(name, len(rows), dict(sorted(counts.items())), flush=True)


def prepare_pklot():
    path = RAW / "PKLot.tar.gz"
    folder = PROCESSED / "pklot"
    folder.mkdir(parents=True, exist_ok=True)
    rows, counts, frames, days, seen = [], Counter(), Counter(), Counter(), set()
    limits = {"train": 1400, "validation": 350, "test": 650}
    expected_groups = {(part, label, camera)
                       for label in (0, 1)
                       for camera in ("UFPR04", "UFPR05")
                       for part in ("train", "validation")} | {
                           ("test", label, "PUC") for label in (0, 1)}
    with path.open("rb") as stream:
        initial_size = path.stat().st_size
        try:
            with tarfile.open(fileobj=stream, mode="r|gz") as archive:
                for member in archive:
                    match = PKLOT.fullmatch(member.name)
                    if not match or not member.isfile() or not 0 < member.size <= 2_000_000:
                        continue
                    camera, weather, day, tag, frame, zone = match.groups()
                    part = "test" if camera == "PUC" else (
                        "validation" if bucket(day, 5) == 0 else "train")
                    label = int(tag.lower() == "occupied")
                    group = part, label, camera
                    frame_key = camera, day, frame, label
                    day_key = group, day
                    if (counts[group] >= limits[part] or frames[frame_key] >= 5
                            or days[day_key] >= (160 if part == "train" else 85)):
                        continue
                    with archive.extractfile(member) as crop:
                        content = crop.read()
                    key = hashlib.sha256(content).digest()
                    if key in seen or not content.startswith(b"\xff\xd8"):
                        continue
                    seen.add(key)
                    record(rows, folder, member.name, part, label, camera, day, frame, zone, content)
                    counts[group] += 1
                    frames[frame_key] += 1
                    days[day_key] += 1
                    if all(counts[g] >= limits[g[0]] for g in expected_groups):
                        break
        except (tarfile.ReadError, EOFError):
            if initial_size >= EXPECTED["pklot"]:
                raise
        consumed = min(stream.tell(), initial_size)
    if any(counts[g] < 40 for g in expected_groups):
        raise ValueError(f"Couverture PKLot insuffisante : {dict(counts)}")
    balanced = {key: min(counts[(key[0], label, key[2])] for label in (0, 1)) for key in counts}
    used = Counter()
    subset = []
    for row in rows:
        key = row["split"], row["label"], row["camera"]
        if used[key] < balanced[key]:
            subset.append(row)
            used[key] += 1
    save("pklot", subset, {"compressed_bytes_read": consumed,
         "grouping": "PUC held out; UFPR grouped by acquisition day; SHA256 duplicates removed",
         "source": "official PKLot release, PKLotSegmented JPEGs"})


def restore_pklot():
    split = FROZEN / "pklot-split.csv"
    with split.open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    folder = PROCESSED / "pklot"
    folder.mkdir(parents=True, exist_ok=True)
    remaining = {row["source"]: row for row in rows}
    with tarfile.open(RAW / "PKLot.tar.gz", mode="r|gz") as archive:
        for member in archive:
            row = remaining.get(member.name)
            if row is None:
                continue
            if not member.isfile() or not 0 < member.size <= 2_000_000:
                raise ValueError(f"Vignette PKLot invalide : {member.name}")
            with archive.extractfile(member) as crop:
                content = crop.read()
            name = hashlib.sha256(member.name.encode()).hexdigest()[:20] + ".jpg"
            target = folder / name
            if row["crop"] != target.relative_to(ROOT).as_posix() or not content.startswith(b"\xff\xd8"):
                raise ValueError(f"Manifeste PKLot incohérent : {member.name}")
            target.write_bytes(content)
            del remaining[member.name]
            if not remaining:
                break
    if remaining:
        raise ValueError(f"{len(remaining)} vignettes du split manquent dans l’archive")
    (PROCESSED / "pklot.csv").write_bytes(split.read_bytes())
    (PROCESSED / "pklot.json").write_bytes((FROZEN / "pklot-split.json").read_bytes())
    print(f"{len(rows)} vignettes PKLot restaurées à l’identique", flush=True)


def prepare_cnr():
    folder = PROCESSED / "cnr"
    folder.mkdir(parents=True, exist_ok=True)
    rows, counts, seen = [], Counter(), set()
    with ZipFile(RAW / "CNR-EXT.zip") as archive:
        names = archive.namelist()
        labels_files = [name for name in names if "/LABELS/" in "/" + name.upper() and name.endswith(".txt")]
        labels_files.sort(key=lambda name: (not name.lower().endswith("/all.txt"), name))
        patches = {name[name.upper().index("PATCHES/"):].casefold(): name
                   for name in names if "PATCHES/" in name.upper() and name.lower().endswith(".jpg")}
        for labels in labels_files:
            for line in archive.read(labels).decode("utf-8-sig").splitlines():
                fields = line.strip().rsplit(maxsplit=1)
                if len(fields) != 2 or fields[1] not in {"0", "1"}:
                    continue
                image, tag = fields
                image = image.replace("\\", "/")
                path = image.casefold()
                key = path[path.index("patches/"):] if "patches/" in path else "patches/" + path
                match = CNR.fullmatch(key)
                if not match or key not in patches or key in seen:
                    continue
                day, camera, frame, zone = match.groups()
                label = int(tag)
                if counts[camera, label] >= 120 or bucket(key, 9) != 0:
                    continue
                source = patches[key]
                record(rows, folder, source, "external", label, "CNR-" + camera,
                       day, frame, zone, archive.read(source))
                counts[camera, label] += 1
                seen.add(key)
    save("cnr", rows, {"source": "CNR-EXT official patches and LABELS"})


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("dataset", choices=["pklot", "cnr"])
    parser.add_argument("--new-split", action="store_true", help="Échantillonner à nouveau PKLot.")
    args = parser.parse_args()
    if args.dataset == "cnr":
        prepare_cnr()
    elif not args.new_split and (FROZEN / "pklot-split.csv").exists():
        restore_pklot()
    else:
        prepare_pklot()
