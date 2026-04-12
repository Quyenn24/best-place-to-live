import csv
import json
import os

BOUNDARY_GEOJSON = "./raw/Neighborhood_Map_Atlas_Neighborhoods.geojson"
MASTER_RAW_CSV = "../notebooks/merge/master_raw.csv"
MASTER_SCORES_CSV = "../notebooks/merge/master_scores.csv"
OUT_GEOJSON = "./output/neighborhoods_scored_full.geojson"


def load_csv_as_dict(path, key_field="neighborhood"):
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    out = {}
    for row in rows:
        key = row[key_field].strip()
        cleaned = {}
        for k, v in row.items():
            if k == key_field:
                cleaned[k] = v.strip()
                continue

            if v is None or str(v).strip() == "":
                cleaned[k] = None
                continue

            try:
                num = float(str(v).strip())
                if num.is_integer():
                    cleaned[k] = int(num)
                else:
                    cleaned[k] = round(num, 1)
            except ValueError:
                cleaned[k] = v
        out[key] = cleaned
    return out


def main():
    if not os.path.exists(BOUNDARY_GEOJSON):
        raise FileNotFoundError(f"Missing boundary geojson: {BOUNDARY_GEOJSON}")
    if not os.path.exists(MASTER_RAW_CSV):
        raise FileNotFoundError(f"Missing raw csv: {MASTER_RAW_CSV}")
    if not os.path.exists(MASTER_SCORES_CSV):
        raise FileNotFoundError(f"Missing scores csv: {MASTER_SCORES_CSV}")

    with open(BOUNDARY_GEOJSON, encoding="utf-8") as f:
        geo = json.load(f)

    raw_map = load_csv_as_dict(MASTER_RAW_CSV)
    score_map = load_csv_as_dict(MASTER_SCORES_CSV)

    unmatched = []
    matched = 0

    for feature in geo["features"]:
        props = feature.get("properties", {})
        hood = (props.get("neighborhood") or props.get("S_HOOD") or "").strip()

        if not hood:
            unmatched.append("(missing neighborhood name)")
            continue

        raw = raw_map.get(hood, {})
        scored = score_map.get(hood, {})

        if not raw and not scored:
            unmatched.append(hood)
            continue

        matched += 1

        feature["properties"] = {
            "neighborhood": hood,
            **raw,
            **scored,
        }

    os.makedirs(os.path.dirname(OUT_GEOJSON), exist_ok=True)
    with open(OUT_GEOJSON, "w", encoding="utf-8") as f:
        json.dump(geo, f)

    print(f"Matched neighborhoods: {matched}")
    print(f"Unmatched neighborhoods: {len(unmatched)}")
    if unmatched:
        print("Examples:", unmatched[:10])
    print(f"Written: {OUT_GEOJSON}")


if __name__ == "__main__":
    main()