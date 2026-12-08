"""Reproducible acquisitions for the local demo."""
import argparse
import hashlib
import json
import shutil
import subprocess
from pathlib import Path, PurePosixPath
from urllib.request import urlopen
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw"
VIDEO_DIR = RAW / "videos"
SOURCES = {
    "pklot": ("PKLot.tar.gz", "https://www.inf.ufpr.br/vri/databases/PKLot.tar.gz"),
    "cnr": ("CNR-EXT.zip", "https://github.com/fabiocarrara/deep-parking/releases/download/archive/CNR-EXT-Patches-150x150.zip"),
    "vehicles": ("vehicles.zip", "https://github.com/gor3a/vehicle-makes-models/releases/download/v1.0.3/vehicle-data-csv.zip"),
    "weights": ("mobilenet_v3_small-047dcff4.pth", "https://pytorch.s3.amazonaws.com/models/mobilenet_v3_small-047dcff4.pth"),
}
EXPECTED = {"pklot": 4898276304, "cnr": 449502403}


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def fetch(key):
    filename, url = SOURCES[key]
    target = RAW / filename
    with target.open("rb") as stream:
        magic = stream.read(4)
    if key == "pklot" and magic[:2] != b"\x1f\x8b":
        raise ValueError("Format PKLot invalide")
    if key in {"cnr", "vehicles"}:
        with ZipFile(target) as archive:
            if archive.testzip() is not None:
                raise ValueError("Archive invalide")
    if key in EXPECTED and target.stat().st_size != EXPECTED[key]:
        raise ValueError("Téléchargement incomplet")
    sha = digest(target)
    if key == "weights" and not sha.startswith("047dcff4"):
        raise ValueError("Empreinte des poids officiels invalide")
    write_json(RAW / (filename + ".json"), {
        "url": url, "bytes": target.stat().st_size, "sha256": sha,
    })


def download(key):
    filename, url = SOURCES[key]
    RAW.mkdir(parents=True, exist_ok=True)
    target = RAW / filename
    if key == "weights" and (not target.exists() or not digest(target).startswith("047dcff4")):
        temp = target.with_suffix(".part")
        with urlopen(url, timeout=30) as response, temp.open("wb") as stream:
            shutil.copyfileobj(response, stream)
        if not digest(temp).startswith("047dcff4"):
            raise ValueError("Empreinte des poids officiels invalide")
        temp.replace(target)
    elif not target.exists() or key in EXPECTED and target.stat().st_size != EXPECTED[key]:
        subprocess.run(["curl.exe" if shutil.which("curl.exe") else "curl", "--fail", "--location",
                        "--retry", "4", "--continue-at", "-", "--output", str(target), url], check=True)
    fetch(key)


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def import_videos(source):
    VIDEO_DIR.mkdir(parents=True, exist_ok=True)
    with ZipFile(source) as archive:
        seen = set()
        for item in archive.infolist():
            path = PurePosixPath(item.filename)
            if (len(path.parts) != 2 or path.parts[0] != "ParkAI_videos"
                    or ".." in path.parts or "\\" in item.filename or ":" in item.filename
                    or item.is_dir() or path.name.casefold() in seen or item.file_size > 64_000_000):
                raise ValueError(f"Entrée ZIP inattendue : {item.filename}")
            seen.add(path.name.casefold())
        provenance = json.loads(archive.read("ParkAI_videos/sources_et_sha256.json"))
        for row in provenance:
            content = archive.read("ParkAI_videos/" + row["file"])
            if hashlib.sha256(content).hexdigest() != row["sha256"]:
                raise ValueError(f"Empreinte incorrecte : {row['file']}")
        for item in archive.infolist():
            (VIDEO_DIR / PurePosixPath(item.filename).name).write_bytes(archive.read(item))
    print(f"{len(seen)} fichiers importés, {len(provenance)} empreintes contrôlées")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["download", "verify", "videos"])
    parser.add_argument("items", nargs="*")
    args = parser.parse_args()
    if args.action == "videos":
        import_videos(Path(args.items[0]) if args.items else ROOT.parent / "ParkAI_videos_et_zones.zip")
    else:
        for key in args.items or SOURCES:
            (download if args.action == "download" else fetch)(key)


if __name__ == "__main__":
    main()
