"""
build_transit_wieght.py

Accurately counts GTFS transit stops per Seattle neighborhood polygon and optionally
computes a service-frequency metric using stop_times.txt.

Setup:
  1. Download GTFS zip from https://kingcounty.gov/en/dept/metro/rider-tools/information-for-developers
  2. Unzip it — Get stops.txt (and optionally stop_times.txt for frequency)
  3. pip install geopandas pyogrio pyproj
  4. Run: python build_transit_weight.py

Example:
    python build_transit_scores.py \
        --geojson Neighborhood_Map_Atlas_Neighborhoods.geojson \
        --stops stops.txt \
        --stop-times stop_times.txt \
        --out transit_by_neighborhood.csv
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

import pandas as pd
import geopandas as gpd
from shapely.geometry import Point


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--geojson",
        required=True,
        help="Neighborhood polygon GeoJSON used by the frontend/scoring pipeline",
    )
    parser.add_argument(
        "--stops",
        required=True,
        help="GTFS stops.txt path",
    )
    parser.add_argument(
        "--stop-times",
        default=None,
        help="Optional GTFS stop_times.txt path for frequency-weighted service counts",
    )
    parser.add_argument(
        "--out",
        default="transit_by_neighborhood.csv",
        help="Output CSV path",
    )
    parser.add_argument(
        "--name-field",
        default="S_HOOD",
        help="Neighborhood name field in the GeoJSON properties",
    )
    parser.add_argument(
        "--keep-duplicates",
        action="store_true",
        help="Keep multiple stop_ids even if they represent the same physical stop name/location",
    )
    return parser.parse_args()


def load_neighborhoods(geojson_path: str, name_field: str) -> gpd.GeoDataFrame:
    gdf = gpd.read_file(geojson_path, engine="pyogrio")

    if name_field not in gdf.columns:
        raise ValueError(
            f"Neighborhood field '{name_field}' not found. "
            f"Available columns: {list(gdf.columns)}"
        )

    gdf = gdf[[name_field, "geometry"]].copy()
    gdf = gdf.rename(columns={name_field: "neighborhood"})
    gdf = gdf.dropna(subset=["neighborhood", "geometry"])

    # Dissolve in case a neighborhood is split into multiple polygons
    gdf = gdf.dissolve(by="neighborhood", as_index=False)

    # Normalize CRS to WGS84 for GTFS lat/lon join
    if gdf.crs is None:
        gdf = gdf.set_crs(epsg=4326)
    else:
        gdf = gdf.to_crs(epsg=4326)

    return gdf


def load_stops(stops_path: str) -> gpd.GeoDataFrame:
    usecols = [
        "stop_id",
        "stop_code",
        "stop_name",
        "stop_desc",
        "stop_lat",
        "stop_lon",
        "zone_id",
        "wheelchair_boarding",
    ]

    df = pd.read_csv(stops_path, usecols=lambda c: c in usecols, dtype=str)
    df["stop_lat"] = pd.to_numeric(df["stop_lat"], errors="coerce")
    df["stop_lon"] = pd.to_numeric(df["stop_lon"], errors="coerce")
    df = df.dropna(subset=["stop_lat", "stop_lon"]).copy()

    # Build point geometries
    gdf = gpd.GeoDataFrame(
        df,
        geometry=gpd.points_from_xy(df["stop_lon"], df["stop_lat"]),
        crs="EPSG:4326",
    )

    return gdf


def dedupe_physical_stops(stops_gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """
    Optional dedupe step:
    Many GTFS feeds contain opposite-direction bays / platforms / repeated stop names nearby.
    We keep one row per (stop_name, rounded lat/lon) to reduce overcounting of platforms.
    """
    df = stops_gdf.copy()

    df["lat_round"] = df["stop_lat"].round(5)
    df["lon_round"] = df["stop_lon"].round(5)
    df["stop_name_norm"] = (
        df["stop_name"]
        .fillna("")
        .str.strip()
        .str.lower()
    )

    df = df.drop_duplicates(subset=["stop_name_norm", "lat_round", "lon_round"]).copy()
    df = df.drop(columns=["lat_round", "lon_round", "stop_name_norm"])

    return df


def load_stop_frequency(stop_times_path: str) -> pd.DataFrame:
    """
    Counts how many scheduled stop_time records each stop_id has.
    This is a rough service-intensity proxy.
    """
    usecols = ["trip_id", "arrival_time", "departure_time", "stop_id"]

    df = pd.read_csv(stop_times_path, usecols=lambda c: c in usecols, dtype=str)
    df = df.dropna(subset=["stop_id"]).copy()

    freq = (
        df.groupby("stop_id", as_index=False)
        .size()
        .rename(columns={"size": "service_freq"})
    )
    return freq


def spatial_join_stops_to_neighborhoods(
    stops_gdf: gpd.GeoDataFrame,
    neighborhoods_gdf: gpd.GeoDataFrame,
) -> gpd.GeoDataFrame:
    """
    Assign each stop to exactly one neighborhood polygon where possible.
    predicate='within' is usually best for point-in-polygon.
    """
    joined = gpd.sjoin(
        stops_gdf,
        neighborhoods_gdf[["neighborhood", "geometry"]],
        how="left",
        predicate="within",
    )

    return joined


def build_summary(joined: gpd.GeoDataFrame, neighborhoods_gdf: gpd.GeoDataFrame) -> pd.DataFrame:
    stop_counts = (
        joined.dropna(subset=["neighborhood"])
        .groupby("neighborhood", as_index=False)
        .agg(
            n_transit_stops=("stop_id", "nunique"),
            n_transit_rows=("stop_id", "size"),
        )
    )

    summary = neighborhoods_gdf[["neighborhood"]].merge(
        stop_counts,
        on="neighborhood",
        how="left",
    )

    summary["n_transit_stops"] = summary["n_transit_stops"].fillna(0).astype(int)
    summary["n_transit_rows"] = summary["n_transit_rows"].fillna(0).astype(int)

    return summary


def add_service_metrics(
    joined: gpd.GeoDataFrame,
    summary: pd.DataFrame,
    stop_times_path: str,
) -> pd.DataFrame:
    freq = load_stop_frequency(stop_times_path)

    enriched = joined.merge(freq, on="stop_id", how="left")
    enriched["service_freq"] = enriched["service_freq"].fillna(0)

    service = (
        enriched.dropna(subset=["neighborhood"])
        .groupby("neighborhood", as_index=False)
        .agg(
            transit_service_freq=("service_freq", "sum"),
            avg_service_freq_per_stop=("service_freq", "mean"),
        )
    )

    out = summary.merge(service, on="neighborhood", how="left")
    out["transit_service_freq"] = out["transit_service_freq"].fillna(0).astype(int)
    out["avg_service_freq_per_stop"] = out["avg_service_freq_per_stop"].fillna(0).round(2)

    return out


def main() -> int:
    args = parse_args()

    geojson_path = Path(args.geojson)
    stops_path = Path(args.stops)
    stop_times_path = Path(args.stop_times) if args.stop_times else None
    out_path = Path(args.out)

    if not geojson_path.exists():
        raise FileNotFoundError(f"GeoJSON not found: {geojson_path}")
    if not stops_path.exists():
        raise FileNotFoundError(f"stops.txt not found: {stops_path}")
    if stop_times_path and not stop_times_path.exists():
        raise FileNotFoundError(f"stop_times.txt not found: {stop_times_path}")

    print("Loading neighborhoods...")
    neighborhoods = load_neighborhoods(str(geojson_path), args.name_field)
    print(f"Loaded {len(neighborhoods)} neighborhood polygons")

    print("Loading GTFS stops...")
    stops = load_stops(str(stops_path))
    print(f"Loaded {len(stops)} GTFS stop rows")

    if not args.keep_duplicates:
        before = len(stops)
        stops = dedupe_physical_stops(stops)
        after = len(stops)
        print(f"Deduped physical stops: {before} -> {after}")

    print("Spatially joining stops to neighborhoods...")
    joined = spatial_join_stops_to_neighborhoods(stops, neighborhoods)

    inside = joined["neighborhood"].notna().sum()
    outside = joined["neighborhood"].isna().sum()
    print(f"Stops assigned to neighborhoods: {inside}")
    print(f"Stops outside neighborhood polygons: {outside}")

    summary = build_summary(joined, neighborhoods)

    if stop_times_path:
        print("Adding service-frequency metrics from stop_times.txt...")
        summary = add_service_metrics(joined, summary, str(stop_times_path))

    summary = summary.sort_values(
        by=["n_transit_stops", "neighborhood"],
        ascending=[False, True],
    ).reset_index(drop=True)

    summary.to_csv(out_path, index=False)
    print(f"Wrote: {out_path}")

    print("\nTop 15 neighborhoods by raw transit stops:")
    print(summary.head(15).to_string(index=False))

    print("\nSample rows with zero stops:")
    print(summary[summary["n_transit_stops"] == 0].head(10).to_string(index=False))

    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as e:
        print(f"ERROR: {e}", file=sys.stderr)
        raise
# # Seattle neighborhoods — same centers as your Foursquare script
# NEIGHBORHOODS = [
#     {"name": "Downtown",            "lat": 47.6062, "lon": -122.3321},
#     {"name": "Capitol Hill",        "lat": 47.6253, "lon": -122.3222},
#     {"name": "Ballard",             "lat": 47.6677, "lon": -122.3829},
#     {"name": "Fremont",             "lat": 47.6516, "lon": -122.3501},
#     {"name": "Queen Anne",          "lat": 47.6373, "lon": -122.3564},
#     {"name": "University District", "lat": 47.6613, "lon": -122.3132},
#     {"name": "West Seattle",        "lat": 47.5764, "lon": -122.3862},
# ]

# SEARCH_RADIUS_M = 1500  

# # Haversine distance (meters) between two lat/lon points
# def haversine(lat1, lon1, lat2, lon2):
#     R = 6_371_000
#     phi1, phi2 = math.radians(lat1), math.radians(lat2)
#     dphi = math.radians(lat2 - lat1)
#     dlambda = math.radians(lon2 - lon1)
#     a = math.sin(dphi/2)**2 + math.cos(phi1)*math.cos(phi2)*math.sin(dlambda/2)**2
#     return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))

# # Load GTFS stops
# def load_stops(gtfs_stops_path="stops.txt"):
#     df = pd.read_csv(gtfs_stops_path, dtype=str)
#     df["stop_lat"] = pd.to_numeric(df["stop_lat"], errors="coerce")
#     df["stop_lon"] = pd.to_numeric(df["stop_lon"], errors="coerce")
#     df = df.dropna(subset=["stop_lat", "stop_lon"])

#     # King County Metro GTFS covers a wide area — filter to Seattle bounding box
#     df = df[
#         (df["stop_lat"].between(47.49, 47.74)) &
#         (df["stop_lon"].between(-122.46, -122.22))
#     ]
#     print(f"Loaded {len(df)} stops within Seattle bounding box")
#     return df

# # Match stops to neighborhoods
# def match_stops(stops_df, neighborhoods, radius_m):
#     rows = []
#     for hood in neighborhoods:
#         hood_stops = []
#         for _, stop in stops_df.iterrows():
#             dist = haversine(hood["lat"], hood["lon"], stop["stop_lat"], stop["stop_lon"])
#             if dist <= radius_m:
#                 hood_stops.append({
#                     "neighborhood":    hood["name"],
#                     "center_lat":      hood["lat"],
#                     "center_lon":      hood["lon"],
#                     "amenity_type":    "transit_stop",
#                     "fsq_place_id":    stop.get("stop_id", ""),
#                     "poi_name":        stop.get("stop_name", ""),
#                     "categories":      "Bus Stop",
#                     "address":         stop.get("stop_desc", ""),
#                     "city":            "Seattle",
#                     "state":           "WA",
#                     "postcode":        "",
#                     "country":         "US",
#                     "poi_lat":         stop["stop_lat"],
#                     "poi_lon":         stop["stop_lon"],
#                     "distance_m":      round(dist),
#                     "search_radius_m": radius_m,
#                 })
#         print(f"  {hood['name']}: {len(hood_stops)} transit stops")
#         rows.extend(hood_stops)
#     return rows

# # Main
# def main():
#     stops_df = load_stops("./google_transit/stops.txt")

#     print("\nMatching stops to neighborhoods...")
#     rows = match_stops(stops_df, NEIGHBORHOODS, SEARCH_RADIUS_M)

#     out_path = "transit_stops_pois.csv"
#     fieldnames = [
#         "neighborhood","center_lat","center_lon","amenity_type",
#         "fsq_place_id","poi_name","categories","address","city","state",
#         "postcode","country","poi_lat","poi_lon","distance_m","search_radius_m"
#     ]
#     with open(out_path, "w", newline="") as f:
#         writer = csv.DictWriter(f, fieldnames=fieldnames)
#         writer.writeheader()
#         writer.writerows(rows)

#     print(f"\nDone — {len(rows)} rows written to {out_path}")
#     print("Merge with your neighborhood_pois.csv using:")
#     print("  import pandas as pd")
#     print("  combined = pd.concat([pd.read_csv('neighborhood_pois.csv'), pd.read_csv('transit_stops_pois.csv')])")
#     print("  combined.to_csv('all_pois.csv', index=False)")

# if __name__ == "__main__":
#     main()