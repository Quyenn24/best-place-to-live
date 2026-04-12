import json
import csv
from pathlib import Path
from shapely.geometry import shape


def extract_neighborhood_centroids(input_path: Path) -> list[dict]:
    with input_path.open("r", encoding="utf-8") as f:
        data = json.load(f)

    rows = []
    for feature in data["features"]:
        geom = shape(feature["geometry"])
        centroid = geom.centroid

        rows.append({
            "L_HOOD": feature["properties"]["L_HOOD"],
            "S_HOOD": feature["properties"]["S_HOOD"],
            "lat": round(centroid.y, 6),
            "lon": round(centroid.x, 6),
        })

    rows.sort(key=lambda r: (r["L_HOOD"], r["S_HOOD"]))
    return rows


def write_csv(rows: list[dict], output_path: Path, fieldnames: list[str], column_map: dict[str, str]) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with output_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()

        for row in rows:
            writer.writerow({new_col: row[old_col] for new_col, old_col in column_map.items()})


def main():
    input_path = Path("./raw/Neighborhood_Map_Atlas_Neighborhoods.geojson")

    rows = extract_neighborhood_centroids(input_path)

    # Output 1: Neighborhoods centroid file
    write_csv(
        rows=rows,
        output_path=Path("./output/neighborhood_centroids.csv"),
        fieldnames=["L_HOOD", "S_HOOD", "lat", "lon"],
        column_map={
            "L_HOOD": "L_HOOD",
            "S_HOOD": "S_HOOD",
            "lat": "lat",
            "lon": "lon",
        },
    )

    # Output 2: Neighborhoods config file
    write_csv(
        rows=rows,
        output_path=Path("./output/neighborhoods_config.csv"),
        fieldnames=["neighborhood", "l_hood", "center_lat", "center_lon"],
        column_map={
            "neighborhood": "S_HOOD",
            "l_hood": "L_HOOD",
            "center_lat": "lat",
            "center_lon": "lon",
        },
    )

    print(f"Completed. Total neighborhoods: {len(rows)}")

if __name__ == "__main__":
    main()