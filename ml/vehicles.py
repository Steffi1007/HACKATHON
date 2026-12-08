from io import BytesIO
from zipfile import ZipFile

import pandas as pd

from ml.assets import RAW, ROOT, digest, write_json

MAKES = {
    "Peugeot": "208", "Renault": "Clio", "Toyota": "Yaris", "Volkswagen": "Golf",
    "Ford": "Puma", "Tesla": "Model 3", "Audi": "A3", "BMW": "X1",
    "Dacia": "Sandero", "Fiat": "500", "Hyundai": "Kona", "Kia": "Niro",
    "Nissan": "Qashqai", "Volvo": "XC40",
}
FIELDS = {"length_mm": (2400, 6700), "width_mm": (1100, 2500), "height_mm": (950, 2900)}
SOURCE = "https://github.com/gor3a/vehicle-makes-models/releases/tag/v1.0.3"


def main():
    path = RAW / "vehicles.zip"
    with ZipFile(path) as archive:
        raw = archive.read("csv/engines.csv")
    frame = pd.read_csv(BytesIO(raw))
    audit = {}
    clean = pd.Series(True, index=frame.index)
    for key, (low, high) in FIELDS.items():
        column = pd.to_numeric(frame[key], errors="coerce")
        coherent = column.between(low, high)
        clean &= coherent
        audit[key] = {"numeric": int(column.notna().sum()), "missing": int(column.isna().sum()),
                      "outside_screening_range": int((column.notna() & ~coherent).sum()),
                      "min": float(column.min()), "max": float(column.max()), "screening_range_mm": [low, high]}
    selected = []
    for make, model in MAKES.items():
        eligible = frame[clean & frame.make.str.casefold().eq(make.casefold())
                         & frame.model.str.casefold().eq(model.casefold())].dropna(subset=["generation", "engine_label"])
        row = eligible.sort_values(["gen_year_start", "engine_label"], ascending=[False, True]).iloc[0]
        selected.append({"id": f"{make}-{model}".lower().replace(" ", "-"), "make": make, "model": model,
                         "generation": row.generation, "year": int(row.gen_year_start), "variant": row.engine_label,
                         **{key: int(row[key]) for key in FIELDS},
                         "source": SOURCE, "version": "v1.0.3", "mirrors": "unknown"})
    write_json(ROOT / "configs/vehicles.json", sorted(selected, key=lambda row: row["id"]))
    write_json(ROOT / "docs/vehicle-audit.json", {"source": SOURCE, "license": "ODbL", "units": "mm",
               "archive_sha256": digest(path), "rows": len(frame), "rows_passing_screening": int(clean.sum()),
               "dimensions": audit, "selected": len(selected),
               "ambiguous_dimensions_by_model": int((frame[clean].groupby(["make", "model"])[list(FIELDS)]
                                                      .nunique().gt(1).any(axis=1)).sum())})
    print(f"{len(selected)} variantes importées", flush=True)


if __name__ == "__main__":
    main()
