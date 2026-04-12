"""
amenities_poi.py
Foursquare POI collector — reads neighborhood centers from neighborhoods_config.csv.
 
Usage:
    python amenities_poi.py
 
Requires:
    pip install requests python-dotenv
    FOURSQUARE_API_KEY in .env or environment
"""
import os
import time
import json
import csv                          
import requests
import pandas as pd
from typing import List, Iterable, Tuple
from requests.exceptions import (    
    ChunkedEncodingError,
    ConnectionError,
    ReadTimeout,
    RequestException,
)

# Config
try:
    from dotenv import load_dotenv
    load_dotenv()
except Exception:
    pass

API_KEY = os.getenv("FOURSQUARE_SERVICE_KEY")
BASE = "https://places-api.foursquare.com"
API_VERSION = "2025-06-17"
CONFIG_FILE    = "../../map/output/neighborhoods_config.csv"

if not API_KEY:
    raise ValueError("Missing FOURSQUARE_SERVICE_KEY in environment variables.")

HEADERS = {
    "Authorization": f"Bearer {API_KEY}",
    "Accept": "application/json",
    "X-Places-Api-Version": API_VERSION,
    "Accept-Encoding": "identity",
    "Connection": "close",
    "User-Agent": "best-place-to-live/1.0",
}

CATS_PATH = "fsq_places_category_mapping_guide.tsv"
OUTPUT_DIR = "./data"
os.makedirs(OUTPUT_DIR, exist_ok=True)

def make_session():
    s = requests.Session()
    s.headers.update(HEADERS)
    return s

FIELDNAMES = [
    "neighborhood","l_hood","center_lat","center_lon",
    "amenity_type","fsq_place_id","poi_name","categories",
    "address","city","state","postcode","country",
    "poi_lat","poi_lon","distance_m","search_radius_m",
]

# Neighborhoods for MVP
# Scalability: can replace this with a CSV or GeoJSON
# NEIGHBORHOODS = [
#     {"neighborhood": "Downtown", "lat": 47.6062, "lon": -122.3321},
#     {"neighborhood": "Capitol Hill", "lat": 47.6230, "lon": -122.3190},
#     {"neighborhood": "Ballard", "lat": 47.6687, "lon": -122.3860},
#     {"neighborhood": "Fremont", "lat": 47.6515, "lon": -122.3493},
#     {"neighborhood": "Queen Anne", "lat": 47.6376, "lon": -122.3561},
#     {"neighborhood": "University District", "lat": 47.6613, "lon": -122.3132},
#     {"neighborhood": "West Seattle", "lat": 47.5764, "lon": -122.3862},
# ]
def load_neighborhoods(path):
    with open(path, newline="") as f:
        return [
            {
                "neighborhood": r["neighborhood"],
                "l_hood":       r["l_hood"],
                "lat":          float(r["center_lat"]),
                "lon":          float(r["center_lon"]),
            }
            for r in csv.DictReader(f)
        ]
    
NEIGHBORHOODS = load_neighborhoods(CONFIG_FILE) 

# Category mapping
def load_cats_map(cats_path: str) -> pd.DataFrame:
    df = pd.read_csv(cats_path, sep="\t", dtype=str, engine="python")
    for c in ("fsq_places_category_id", "category_name", "category_label"):
        if c in df.columns:
            df[c] = df[c].astype(str).str.strip()
    return df

def search_ids_by_keywords(
    taxonomy: pd.DataFrame,
    keywords: Iterable[str],
    excludes: Iterable[str] = (),
) -> Tuple[List[str], pd.DataFrame]:
    if not keywords:
        raise ValueError("Provide at least one keyword.")

    inc = [k.strip().lower() for k in keywords if str(k).strip()]
    exc = [k.strip().lower() for k in excludes if str(k).strip()]

    s = taxonomy["category_name"].astype(str).str.lower()
    inc_mask = s.apply(lambda x: any(k in x for k in inc))

    if exc:
        exc_mask = s.apply(lambda x: any(k in x for k in exc))
        mask = inc_mask & ~exc_mask
    else:
        mask = inc_mask

    matched = taxonomy.loc[
        mask, ["fsq_places_category_id", "category_name", "category_label"]
    ].drop_duplicates()

    ids = matched["fsq_places_category_id"].dropna().unique().tolist()
    return ids, matched


def filter_places(df: pd.DataFrame, excludes: List[str]) -> pd.DataFrame:
    if df.empty or not excludes:
        return df

    exc = [e.lower() for e in excludes]
    mask = ~df["categories"].fillna("").str.lower().apply(
        lambda s: any(e in s for e in exc)
    )
    return df.loc[mask].reset_index(drop=True)

# Foursquare fetch helpers
def safe_get(url: str, params: dict, retries: int = 5, timeout: int = 30):
    last_error = None

    for attempt in range(retries):
        session = make_session()
        try:
            # stream=True avoids the ChunkedEncodingError on buffered reads
            r = session.get(url, params=params, timeout=timeout, stream=True)

            if r.status_code == 429:
                wait = int(r.headers.get("Retry-After", "2"))
                print(f"429 rate limited. Waiting {wait}s...")
                time.sleep(wait)
                continue

            if 500 <= r.status_code < 600:
                wait = 2 ** attempt
                print(f"Server error {r.status_code}. Retrying in {wait}s...")
                time.sleep(wait)
                continue

            if r.status_code >= 400:
                try:
                    print("Error body:", r.text[:500])
                except Exception:
                    pass
                r.raise_for_status()

            # Read body in chunks — avoids IncompleteRead on truncated responses
            raw = b"".join(r.iter_content(chunk_size=8192))
            return json.loads(raw)

        except (ChunkedEncodingError, ConnectionError, ReadTimeout) as e:
            last_error = e
            wait = 2 ** attempt
            print(f"Network error: {type(e).__name__}. Retrying in {wait}s... ({attempt + 1}/{retries})")
            time.sleep(wait)

        except (ValueError, json.JSONDecodeError) as e:
            last_error = e
            print(f"JSON decode error: {e}")
            time.sleep(2 ** attempt)

        except RequestException as e:
            last_error = e
            print(f"Request failed: {type(e).__name__}: {e}")
            break

        finally:
            session.close()

    if last_error is not None:
        raise last_error
    raise RuntimeError("Request failed and no response was returned.")
    
def fetch_one_location(
    category_ids: List[str],
    lat: float,
    lon: float,
    radius: int = 800,
    limit: int = 20,
) -> List[dict]:
    all_results = []
    cids = [c for c in dict.fromkeys(category_ids) if c]
    chunk_size = 5

    for i in range(0, len(cids), chunk_size):
        chunk = cids[i:i + chunk_size]
        if not chunk:
            continue

        params = {
            "ll": f"{lat},{lon}",
            "radius": int(radius),
            "limit": min(int(limit), 50),
            "fsq_category_ids": ",".join(chunk),
            "sort": "DISTANCE",
            "fields": "fsq_place_id,name,latitude,longitude,location,categories,distance",
        }

        data = safe_get(f"{BASE}/places/search", params)
        all_results.extend(data.get("results", []))
        time.sleep(0.1)

    return all_results

# Normalization for neighborhood-based project
def normalize_places(results: List[dict], amenity: str, place_row: dict) -> pd.DataFrame:
    rows = []

    for p in results:
        loc = p.get("location") or {}
        cats = sorted(
            {
                (c.get("name") or "").strip()
                for c in (p.get("categories") or [])
                if c.get("name")
            }
        )

        rows.append(
            {
                "neighborhood": place_row["neighborhood"],
                "center_lat": place_row["lat"],
                "center_lon": place_row["lon"],
                "amenity_type": amenity,
                "fsq_place_id": p.get("fsq_place_id"),
                "poi_name": p.get("name"),
                "categories": ", ".join(cats),
                "address": loc.get("address"),
                "city": loc.get("locality"),
                "state": loc.get("region"),
                "postcode": loc.get("postcode"),
                "country": loc.get("country"),
                "poi_lat": p.get("latitude"),
                "poi_lon": p.get("longitude"),
                "distance_m": p.get("distance"),
            }
        )

    df = pd.DataFrame(rows)
    if not df.empty:
        df = df.drop_duplicates(
            subset=["neighborhood", "amenity_type", "fsq_place_id"]
        ).reset_index(drop=True)

    return df


def fetch_amenity_for_neighborhoods(
    taxonomy: pd.DataFrame,
    amenity_keywords: List[str],
    neighborhoods: List[dict],
    *,
    excludes: List[str] = None,
    radius: int = 1500,
    limit: int = 50,
    pause_s: float = 0.2,
    amenity_label: str = "amenity",
) -> Tuple[pd.DataFrame, pd.DataFrame]:
    excludes = excludes or []

    ids, matched = search_ids_by_keywords(
        taxonomy, amenity_keywords, excludes=excludes
    )
    if not ids:
        raise ValueError(
            f"No fsq category IDs found for keywords={amenity_keywords} "
            f"(after excludes={excludes})"
        )

    print(f"[{amenity_label}] category IDs found: {ids}")

    dfs = []
    for n in neighborhoods:
        results = fetch_one_location(
            ids, n["lat"], n["lon"], radius=radius, limit=limit
        )
        df = normalize_places(results, amenity=amenity_label, place_row=n)
        df = filter_places(df, excludes)
        dfs.append(df)
        time.sleep(pause_s)

    out = (
        pd.concat([d for d in dfs if not d.empty], axis=0, ignore_index=True)
        if dfs
        else pd.DataFrame()
    )
    return out, matched

# Build summary table for scoring
def build_neighborhood_summary(
    poi_df: pd.DataFrame,
    neighborhoods: List[dict],
    amenity_types: List[str],
) -> pd.DataFrame:
    base = pd.DataFrame(neighborhoods).copy()

    if poi_df.empty:
        for amenity in amenity_types:
            base[f"num_{amenity}"] = 0
        return base

    counts = (
        poi_df.groupby(["neighborhood", "amenity_type"])["fsq_place_id"]
        .nunique()
        .reset_index(name="count")
    )

    pivot = counts.pivot(
        index="neighborhood", columns="amenity_type", values="count"
    ).fillna(0)

    pivot.columns = [f"num_{col}" for col in pivot.columns]
    pivot = pivot.reset_index()

    summary = base.merge(pivot, on="neighborhood", how="left").fillna(0)

    for amenity in amenity_types:
        col = f"num_{amenity}"
        if col not in summary.columns:
            summary[col] = 0

    return summary

# Main
if __name__ == "__main__":
    cats_map = load_cats_map(CATS_PATH)

    AMENITIES = {
        "grocery": dict(
            keywords=["supermarket", "grocery", "market"],
            excludes=["wholesale", "distribution center", "market service", "marketing service", "market research", "marketing"],
        ),
        "park": dict(
            keywords=["park", "urban park", "public park"],
            excludes=["theme park", "water park", "national park", "amusement park", "RV park", "trailer park", "parking"],
        ),
        "coffee": dict(
            keywords=["cafe", "coffee shop"],
            excludes=["tea plantation", "online", "cafeteria"],
        ),
        "restaurant": dict(
            keywords=["restaurant"],
            excludes=["cafeteria"],
        ),
        "bar": dict(
            keywords=["night club", "cocktail bar"],
            excludes=[],
        ),
        "gym": dict(
            keywords=["gym", "fitness", "health club"],
            excludes=["school gym", "university", "college gym"],
        ),
        "hospital": dict(
            keywords=["hospital", "urgent care"],
            excludes=["clinic", "pet hospital", "veteran hospital"],
        ),
        "school": dict(
            keywords=["school"],
            excludes=["daycare", "school library", "school book store", "cafeteria", "online", "home school"],
        ),
    }

    all_pois = []
    all_matches = []

    for amenity, cfg in AMENITIES.items():
        poi_df, matches_df = fetch_amenity_for_neighborhoods(
            taxonomy=cats_map,
            amenity_keywords=cfg["keywords"],
            neighborhoods=NEIGHBORHOODS,
            excludes=cfg.get("excludes", []),
            radius=1500,
            limit=50,
            pause_s=0.2,
            amenity_label=amenity,
        )

        if not poi_df.empty:
            all_pois.append(poi_df.assign(search_radius_m=1500))

        if not matches_df.empty:
            all_matches.append(matches_df.assign(amenity_type=amenity))

    poi_out = (
        pd.concat(all_pois, axis=0, ignore_index=True)
        if all_pois
        else pd.DataFrame()
    )
    match_out = (
        pd.concat(all_matches, axis=0, ignore_index=True)
        if all_matches
        else pd.DataFrame()
    )

    summary_out = build_neighborhood_summary(
        poi_df=poi_out,
        neighborhoods=NEIGHBORHOODS,
        amenity_types=list(AMENITIES.keys()),
    )

    print("\nTotal POIs found:", len(poi_out))
    print("Neighborhoods covered:", summary_out["neighborhood"].nunique())
    print("\nNeighborhood summary:")
    print(summary_out)

    poi_out.to_csv(f"{OUTPUT_DIR}/neighborhood_pois.csv", index=False)
    match_out.to_csv(f"{OUTPUT_DIR}/category_matches_lookup.csv", index=False)
    summary_out.to_csv(f"{OUTPUT_DIR}/neighborhood_amenity_counts.csv", index=False)