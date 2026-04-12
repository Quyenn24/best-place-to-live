"""
merge_all.py
Merges amenities, housing, and transit data into a single scoring-ready master CSV.

Run from the project root:
    python merge_all.py

Inputs (relative paths):
    notebooks/amenities/data/neighborhood_pois.csv
    notebooks/housing/neighborhood_housing.csv
    notebooks/transit/transit_by_neighborhoods.csv
    neighborhoods/output/neighborhoods_config.csv

Outputs:
    notebooks/merge/master_scores.csv   — one row per neighborhood, all scores
    notebooks/merge/master_raw.csv      — same but with raw counts before normalization
"""

import csv
import os
from collections import defaultdict

# File paths
BASE    = "./notebooks"
PATHS   = {
    "pois":    f"../amenities/output/neighborhood_pois.csv",
    "housing": f"../housing/neighborhood_housing.csv",
    "transit": f"../transit/transit_by_neighborhood.csv",
    "config":  "../../neighborhoods/output/neighborhoods_config.csv",      
}
OUT_SCORES = f"./master_scores.csv"
OUT_RAW    = f"./master_raw.csv"

AMENITY_TYPES = [                                            
    "coffee", "grocery", "gym", "hospital", "park",
    "restaurant", "bar", "school",
]

# Loaders
def load_csv(path):
    if not os.path.exists(path):
        raise FileNotFoundError(f"Missing: {path}")
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))

def load_neighborhoods(config_rows):                         
    return [r["neighborhood"] for r in config_rows]

# Amenities — count POIs per neighborhood per amenity_type
def build_amenity_counts(pois_rows):
    counts = defaultdict(lambda: defaultdict(int))
    for row in pois_rows:
        hood    = row["neighborhood"].strip()
        amenity = row["amenity_type"].strip().lower()
        counts[hood][amenity] += 1
    return counts

# 2. Housing — extract key fields per neighborhood
def build_housing_map(housing_rows):
    mapping = {}
    for row in housing_rows:
        hood = row["neighborhood"].strip()
        mapping[hood] = {
            "current_zhvi":        safe_float(row.get("current_zhvi")),
            "yoy_change_pct":      safe_float(row.get("yoy_change_pct")),
            "trend_3yr_pct":       safe_float(row.get("trend_3yr_pct")),
            "affordability_score": safe_float(row.get("affordability_score")),
        }
    return mapping

# 3. Transit — read stops count per neighborhood
def build_transit_map(transit_rows):
    mapping = {}
    for row in transit_rows:
        hood = row["neighborhood"].strip()
        mapping[hood] = {
            "n_transit_stops": safe_float(row.get("n_transit_stops")) or 0,
            "transit_service_freq": safe_float(row.get("transit_service_freq")) or 0,
            "avg_service_freq_per_stop": safe_float(row.get("avg_service_freq_per_stop")) or 0,
        }
    return mapping

# Normalize a dict of {neighborhood: raw_value} -> {neighborhood: 0-100 score}
# Higher raw value = higher score (pass invert=True to flip, e.g. for price)
def normalize(values_dict, invert=False):
    valid = {k: v for k, v in values_dict.items() if v is not None}
    if not valid:
        return {k: None for k in values_dict}
    mn, mx = min(valid.values()), max(valid.values())
    scores = {}
    for hood, val in values_dict.items():
        if val is None:
            scores[hood] = None
        elif mx == mn:
            scores[hood] = 50.0
        else:
            norm = (val - mn) / (mx - mn)
            scores[hood] = round((1 - norm if invert else norm) * 100, 1)
    return scores

def safe_float(val):
    try:
        return float(str(val).strip())
    except (TypeError, ValueError):
        return None

# Build master table
def build_master(amenity_counts, housing_map, transit_map, neighborhoods):
    # --- Raw counts ---
    raw = {}
    for hood in neighborhoods:
        a = amenity_counts.get(hood, {})
        h = housing_map.get(hood, {})
        raw[hood] = {
            "neighborhood": hood,
            **{f"n_{am}": a.get(am, 0) for am in AMENITY_TYPES},
            "n_transit_stops": transit_map.get(hood, {}).get("n_transit_stops", 0),
            "transit_service_freq": transit_map.get(hood, {}).get("transit_service_freq", 0),
            "avg_service_events_per_stop": transit_map.get(hood, {}).get("avg_service_freq_per_stop", 0),
            "current_zhvi":        h.get("current_zhvi"),
            "yoy_change_pct":      h.get("yoy_change_pct"),
            "trend_3yr_pct":       h.get("trend_3yr_pct"),
            "affordability_score": h.get("affordability_score"),
        }

    # --- Normalize each dimension to 0-100 ---
    def extract(field):
        return {h: raw[h][field] for h in neighborhoods}

    all_scores = {}
    for am in AMENITY_TYPES:
        all_scores[f"score_{am}"] = normalize(extract(f"n_{am}"))

    all_scores["score_transit"] = normalize(extract("transit_service_freq"))

    # For housing: use pre-computed affordability_score if available, else normalize ZHVI inverted
    precomputed = extract("affordability_score")
    if any(v is not None for v in precomputed.values()):
        all_scores["score_housing"] = precomputed
    else:
        all_scores["score_housing"] = normalize(extract("current_zhvi"), invert=True)

    score_keys = [f"score_{am}" for am in AMENITY_TYPES] + ["score_transit", "score_housing"]

    # --- Assemble scored rows ---
    scored = {}
    for hood in neighborhoods:
        dim_vals = [all_scores[k][hood] for k in score_keys if all_scores[k].get(hood) is not None]
        scored[hood] = {
            "neighborhood": hood,
            **{k: all_scores[k].get(hood) for k in score_keys},
            # composite uses only dimensions that have data <- dynamic
            "composite_score": round(sum(dim_vals) / len(dim_vals), 1) if dim_vals else None,
        }

    return raw, scored

# Write CSVs
def write_csv(rows_dict, fieldnames, path, neighborhoods):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        w.writeheader()
        for hood in neighborhoods:
            if hood in rows_dict:
                w.writerow(rows_dict[hood])
    print(f"  Written: {path}")

# Main
def main():
    print("Loading data files...")
    for label, path in PATHS.items():
        exists = "OK" if os.path.exists(path) else "MISSING"
        print(f"  [{exists}] {path}")

    missing = [p for p in PATHS.values() if not os.path.exists(p)]
    if missing:
        print(f"\n{len(missing)} file(s) missing -- check paths above.")
        return

    config_rows   = load_csv(PATHS["config"])
    neighborhoods = load_neighborhoods(config_rows)           
    pois_rows     = load_csv(PATHS["pois"])
    housing_rows  = load_csv(PATHS["housing"])
    transit_rows  = load_csv(PATHS["transit"])

    print(f"\n  Neighborhoods: {len(neighborhoods)}")
    print(f"  POI rows:      {len(pois_rows)}")
    print(f"  Housing rows:  {len(housing_rows)}")
    print(f"  Transit rows:  {len(transit_rows)}")

    print("\nAggregating...")
    amenity_counts = build_amenity_counts(pois_rows)
    housing_map    = build_housing_map(housing_rows)
    transit_map = build_transit_map(transit_rows)

    raw, scored = build_master(amenity_counts, housing_map, transit_map, neighborhoods)

    # --- Print top 10 ---
    ranked = sorted(scored.values(), key=lambda r: r["composite_score"] or 0, reverse=True)
    print(f"\n--- Top 10 neighborhoods (equal weights) ---")
    print(f"  {'Neighborhood':<28} {'Composite':>9}")
    print("  " + "-" * 40)
    for r in ranked[:10]:
        score = f"{r['composite_score']:.1f}" if r["composite_score"] is not None else "N/A"
        print(f"  {r['neighborhood']:<28} {score:>9}")

    print("\nWriting output files...")
    score_keys = [f"score_{am}" for am in AMENITY_TYPES] + ["score_transit", "score_housing"]
    raw_fields = (
        ["neighborhood"]
        + [f"n_{a}" for a in AMENITY_TYPES]
        + [
            "n_transit_stops",
            "transit_service_events",
            "avg_service_events_per_stop",
            "current_zhvi",
            "yoy_change_pct",
            "trend_3yr_pct",
            "affordability_score",
        ]
    )
    score_fields = ["neighborhood"] + score_keys + ["composite_score"]

    write_csv(raw,    raw_fields,   OUT_RAW,    neighborhoods)
    write_csv(scored, score_fields, OUT_SCORES, neighborhoods)

    print("\nDone!")

if __name__ == "__main__":
    main()