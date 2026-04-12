import json
import csv
from pathlib import Path
from shapely.geometry import shape, mapping


def load_scores(scores_path: Path) -> dict:
    scores = {}
    with scores_path.open("r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            scores[row["neighborhood"]] = row
    return scores


def load_geojson(geojson_path: Path) -> dict:
    with geojson_path.open("r", encoding="utf-8") as f:
        return json.load(f)


def build_features(geo: dict, scores: dict) -> tuple[list, list]:
    features = []
    unmatched = []

    for feat in geo["features"]:
        name = feat["properties"]["S_HOOD"]

        if name not in scores:
            unmatched.append(name)
            continue

        geom = shape(feat["geometry"]).simplify(0.0002, preserve_topology=True)

        props = {"neighborhood": name}
        for key, value in scores[name].items():
            if key == "neighborhood":
                continue
            try:
                props[key] = round(float(value), 1)
            except (ValueError, TypeError):
                props[key] = value

        features.append({
            "type": "Feature",
            "geometry": mapping(geom),
            "properties": props
        })

    return features, unmatched


def write_geojson(features: list, output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)

    output = {
        "type": "FeatureCollection",
        "features": features
    }

    with output_path.open("w", encoding="utf-8") as f:
        json.dump(output, f)


def main():
    scores_path = Path("../notebooks/merge/master_scores.csv")
    geojson_path = Path("./raw/Neighborhood_Map_Atlas_Neighborhoods.geojson")
    output_path = Path("./output/neighborhoods_scored.geojson")

    scores = load_scores(scores_path)
    geo = load_geojson(geojson_path)
    features, unmatched = build_features(geo, scores)

    write_geojson(features, output_path)


if __name__ == "__main__":
    main()