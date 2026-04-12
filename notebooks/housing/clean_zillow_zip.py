"""
clean_zillow_zip.py
Cleans Zillow ZHVI zip-code CSV and outputs housing scores for
all 94 Seattle sub-neighborhoods by mapping each sub-neighborhood
to its parent L_HOOD's zip codes.

Input:  zillow_zhvi_zip.csv
        neighborhoods_config.csv
Output:
  neighborhood_housing.csv         — one row per sub-neighborhood
  neighborhood_housing_history.csv — monthly history per L_HOOD
"""

import csv
import os
import sys

INPUT_ZHVI   = "zillow_zhvi_zip.csv"
CONFIG_FILE  = "../../map/output/neighborhoods_config.csv"
OUT_SUMMARY  = "neighborhood_housing.csv"
OUT_HISTORY  = "neighborhood_housing_history.csv"

# ---------------------------------------------------------------------------
# Zip codes → L_HOOD
# ---------------------------------------------------------------------------
ZIP_TO_LHOOD = {
    "98101": "Downtown",    "98104": "Downtown",    "98134": "Downtown",
    "98102": "Capitol Hill","98112": "Capitol Hill",
    "98107": "Ballard",     "98117": "Ballard",
    "98103": "North Central",
    "98109": "Queen Anne",  "98119": "Queen Anne",
    "98105": "University District", "98115": "University District",
    "98106": "West Seattle","98116": "West Seattle",
    "98126": "West Seattle","98136": "West Seattle",
    "98108": "Greater Duwamish",
    "98118": "Rainier Valley",
    "98122": "Central Area",
    "98125": "Lake City",   "98155": "Lake City",
    "98133": "Northwest",   "98177": "Northwest",
    "98199": "Magnolia",
    "98144": "Beacon Hill",
    "98146": "Delridge",
    "98166": "Delridge",
    "98121": "Cascade",
    "98110": "Interbay",
    "98056": "Northeast",    # Kennydale — proxy, close enough
    "98028": "Northgate",    # Kenmore — proxy
    "98178": "Seward Park",  # Skyway — proxy
}

def load_config(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))

def load_zhvi(path):
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        rows = []
        for row in reader:
            z = str(row.get("RegionName","")).strip().zfill(5)
            if z in ZIP_TO_LHOOD:
                row["_zip"]   = z
                row["_lhood"] = ZIP_TO_LHOOD[z]
                rows.append(row)
    return rows

def get_date_cols(row):
    return [k for k in row.keys() if k[:4].isdigit() and "-" in k]

def compute_lhood_metrics(lhood, zip_rows, date_cols):
    monthly = {}
    for col in date_cols:
        vals = []
        for row in zip_rows:
            v = row.get(col,"").strip()
            if v:
                try: vals.append(float(v))
                except ValueError: pass
        if vals:
            monthly[col] = sum(vals) / len(vals)

    if not monthly:
        return None, []

    series = sorted(monthly.items())
    cur_date, cur_val = series[-1]
    last_12 = [v for _,v in series[-12:]]
    avg_12m  = sum(last_12) / len(last_12)
    yoy = ((cur_val - series[-13][1]) / series[-13][1] * 100) if len(series)>=13 else None
    t3y = ((cur_val - series[-37][1]) / series[-37][1] * 100) if len(series)>=37 else None
    peak_val  = max(v for _,v in series)
    peak_date = next(d for d,v in series if v==peak_val)

    return {
        "l_hood":         lhood,
        "as_of_date":     cur_date,
        "current_zhvi":   round(cur_val),
        "avg_zhvi_12m":   round(avg_12m),
        "yoy_change_pct": round(yoy,1) if yoy is not None else None,
        "trend_3yr_pct":  round(t3y,1) if t3y is not None else None,
        "peak_zhvi":      round(peak_val),
        "peak_month":     peak_date,
    }, series

def add_affordability(metrics_list):
    prices = [m["current_zhvi"] for m in metrics_list if m["current_zhvi"]]
    mn, mx = min(prices), max(prices)
    for m in metrics_list:
        p = m["current_zhvi"]
        if p is None:
            m["affordability_score"] = None
        elif mx == mn:
            m["affordability_score"] = 50.0
        else:
            m["affordability_score"] = round((1-(p-mn)/(mx-mn))*100, 1)

def main():
    config = load_config(CONFIG_FILE)
    print(f"Config: {len(config)} sub-neighborhoods loaded")

    try:
        zhvi_rows = load_zhvi(INPUT_ZHVI)
    except FileNotFoundError:
        print(f"ERROR: '{INPUT_ZHVI}' not found.")
        sys.exit(1)

    print(f"ZHVI: {len(zhvi_rows)} Seattle zip rows found")
    date_cols = get_date_cols(zhvi_rows[0]) if zhvi_rows else []

    lhood_zips = {}
    for row in zhvi_rows:
        lhood_zips.setdefault(row["_lhood"], []).append(row)

    print("\nComputing L_HOOD metrics...")
    lhood_metrics_map = {}
    history_rows = []

    for lhood, zip_rows in sorted(lhood_zips.items()):
        metrics, series = compute_lhood_metrics(lhood, zip_rows, date_cols)
        if metrics is None:
            print(f"  {lhood}: no data")
            continue
        lhood_metrics_map[lhood] = metrics
        for date, val in series:
            history_rows.append([lhood, date, round(val)])
        yoy = f"{metrics['yoy_change_pct']:+.1f}%" if metrics["yoy_change_pct"] else "N/A"
        print(f"  {lhood:<24} ${metrics['current_zhvi']:>9,}  ({yoy} YoY)  [{len(zip_rows)} zip(s)]")

    add_affordability(list(lhood_metrics_map.values()))

    print(f"\nExpanding to {len(config)} sub-neighborhoods...")
    summary_rows = []
    unmatched = []

    for row in config:
        sub   = row["neighborhood"]
        lhood = row["l_hood"]
        m     = lhood_metrics_map.get(lhood)

        if m:
            summary_rows.append({
                "neighborhood":       sub,
                "l_hood":             lhood,
                "as_of_date":         m["as_of_date"],
                "current_zhvi":       m["current_zhvi"],
                "avg_zhvi_12m":       m["avg_zhvi_12m"],
                "yoy_change_pct":     m["yoy_change_pct"],
                "trend_3yr_pct":      m["trend_3yr_pct"],
                "peak_zhvi":          m["peak_zhvi"],
                "peak_month":         m["peak_month"],
                "affordability_score":m["affordability_score"],
                "data_source":        "ZHVI via parent L_HOOD",
            })
        else:
            unmatched.append(f"{sub} ({lhood})")
            summary_rows.append({
                "neighborhood":       sub,
                "l_hood":             lhood,
                "as_of_date":         None,
                "current_zhvi":       None,
                "avg_zhvi_12m":       None,
                "yoy_change_pct":     None,
                "trend_3yr_pct":      None,
                "peak_zhvi":          None,
                "peak_month":         None,
                "affordability_score":None,
                "data_source":        "no zip data",
            })

    if unmatched:
        print(f"\nNo zip data for {len(unmatched)} sub-neighborhoods:")
        for u in unmatched: print(f"  {u}")
        print("  Add their zip codes to ZIP_TO_LHOOD at the top of this script.")

    summary_fields = [
        "neighborhood","l_hood","as_of_date","current_zhvi","avg_zhvi_12m",
        "yoy_change_pct","trend_3yr_pct","peak_zhvi","peak_month",
        "affordability_score","data_source",
    ]
    with open(OUT_SUMMARY,"w",newline="") as f:
        w = csv.DictWriter(f, fieldnames=summary_fields)
        w.writeheader(); w.writerows(summary_rows)
    print(f"\nWritten: {OUT_SUMMARY}  ({len(summary_rows)} rows)")

    with open(OUT_HISTORY,"w",newline="") as f:
        w = csv.writer(f)
        w.writerow(["l_hood","date","zhvi"])
        w.writerows(history_rows)
    print(f"Written: {OUT_HISTORY}  ({len(history_rows)} rows)")

    print("\nDone.")

if __name__ == "__main__":
    main()