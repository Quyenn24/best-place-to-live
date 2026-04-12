import React, { useEffect, useMemo, useRef, useState } from "react";
import { GeoJSON, MapContainer, TileLayer, useMap } from "react-leaflet";
import "leaflet/dist/leaflet.css";

const SEATTLE_CENTER = [47.6062, -122.3321];

const DIMENSIONS = [
  { key: "score_coffee", label: "Coffee", emoji: "☕" },
  { key: "score_grocery", label: "Grocery", emoji: "🛒" },
  { key: "score_gym", label: "Gym", emoji: "💪" },
  { key: "score_hospital", label: "Hospital", emoji: "🏥" },
  { key: "score_park", label: "Parks", emoji: "🌳" },
  { key: "score_restaurant", label: "Restaurant", emoji: "🍽️" },
  { key: "score_bar", label: "Bars", emoji: "🍸" },
  { key: "score_school", label: "Schools", emoji: "🏫" },
  { key: "score_transit", label: "Transit", emoji: "🚌" },
  { key: "score_housing", label: "Affordability", emoji: "🏠" },
];

const DEFAULT_WEIGHTS = {
  score_coffee: 5,
  score_grocery: 5,
  score_gym: 5,
  score_hospital: 5,
  score_park: 5,
  score_restaurant: 5,
  score_bar: 5,
  score_school: 5,
  score_transit: 5,
  score_housing: 5,
};

function clamp(value, min, max) {
  return Math.max(min, Math.min(max, value));
}

function formatScore(value) {
  const num = Number(value || 0);
  return Number.isFinite(num) ? Math.round(num * 10) / 10 : 0;
}

function formatRawValue(key, value) {
  if (value === null || value === undefined || value === "") return "N/A";

  if (key === "current_zhvi") {
    return new Intl.NumberFormat("en-US", {
      style: "currency",
      currency: "USD",
      maximumFractionDigits: 0,
    }).format(Number(value));
  }

  if (key === "yoy_change_pct" || key === "trend_3yr_pct") {
    return `${Number(value).toFixed(1)}%`;
  }

  return Number.isFinite(Number(value)) ? Number(value).toLocaleString() : value;
}

function getRawField(dimKey) {
  const mapping = {
    score_coffee: "n_coffee",
    score_grocery: "n_grocery",
    score_gym: "n_gym",
    score_hospital: "n_hospital",
    score_park: "n_park",
    score_restaurant: "n_restaurant",
    score_bar: "n_bar",
    score_school: "n_school",
    score_transit: "n_transit_stops",
    score_housing: "current_zhvi",
  };
  return mapping[dimKey];
}

function getRawLabel(dimKey) {
  const mapping = {
    score_coffee: "Number of coffee places",
    score_grocery: "Number of grocery",
    score_gym: "Number of gyms",
    score_hospital: "Number of hospitals",
    score_park: "Number of parks",
    score_restaurant: "Number of restaurants",
    score_bar: "Number of bars",
    score_school: "Number of schools",
    score_transit: "Number of transit stops",
    score_housing: "ZHVI",
  };
  return mapping[dimKey];
}

function getColor(score) {
  if (score >= 80) return "#2458e6";
  if (score >= 60) return "#5b83ee";
  if (score >= 40) return "#8faaf5";
  return "#d7e2ff";
}

function weightedScore(properties, weights) {
  let weightedSum = 0;
  let totalWeight = 0;

  for (const dim of DIMENSIONS) {
    const weight = Number(weights[dim.key] || 0);
    const value = Number(properties[dim.key] || 0);
    weightedSum += value * weight;
    totalWeight += weight;
  }

  if (totalWeight === 0) return 0;
  return weightedSum / totalWeight;
}

function FlyToNeighborhood({ selectedFeature, layerRefs }) {
  const map = useMap();

  useEffect(() => {
    if (!selectedFeature) return;

    const layer = layerRefs.current[selectedFeature.properties.neighborhood];
    if (!layer) return;

    const bounds = layer.getBounds();
    const center = bounds.getCenter();

    map.flyTo(center, 13.5, {
      duration: 1.2,
    });
  }, [selectedFeature, map, layerRefs]);

  return null;
}

function ScoreBar({ value, color = "#2458e6" }) {
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
      <div
        style={{
          flex: 1,
          height: 6,
          background: "#e5e7eb",
          borderRadius: 999,
          overflow: "hidden",
        }}
      >
        <div
          style={{
            width: `${clamp(value, 0, 100)}%`,
            height: "100%",
            background: color,
            borderRadius: 999,
          }}
        />
      </div>
      <div style={{ width: 36, textAlign: "right", fontWeight: 600, fontSize: 12 }}>
        {formatScore(value)}
      </div>
    </div>
  );
}

export default function App() {
  const [geojson, setGeojson] = useState(null);
  const [weights, setWeights] = useState(DEFAULT_WEIGHTS);
  const [selectedName, setSelectedName] = useState(null);
  const [search, setSearch] = useState("");
  const layerRefs = useRef({});

  useEffect(() => {
    fetch("/neighborhoods_scored_full.geojson")
      .then((res) => {
        if (!res.ok) {
          throw new Error("Failed to load neighborhoods_scored_full.geojson");
        }
        return res.json();
      })
      .then((data) => {
        setGeojson(data);
        if (data.features?.length) {
          const topInitial = [...data.features].sort(
            (a, b) =>
              Number(b.properties?.composite_score || 0) -
              Number(a.properties?.composite_score || 0)
          )[0];
          setSelectedName(topInitial.properties.neighborhood);
        }
      })
      .catch((err) => {
        console.error(err);
      });
  }, []);

  const enrichedFeatures = useMemo(() => {
    if (!geojson?.features) return [];

    return geojson.features.map((feature) => {
      const customScore = weightedScore(feature.properties, weights);
      return {
        ...feature,
        properties: {
          ...feature.properties,
          custom_score: formatScore(customScore),
        },
      };
    });
  }, [geojson, weights]);

  const rankedFeatures = useMemo(() => {
    const term = search.trim().toLowerCase();

    return [...enrichedFeatures]
      .filter((feature) =>
        feature.properties.neighborhood.toLowerCase().includes(term)
      )
      .sort(
        (a, b) =>
          Number(b.properties.custom_score || 0) -
          Number(a.properties.custom_score || 0)
      )
      .map((feature, index) => ({
        ...feature,
        properties: {
          ...feature.properties,
          rank: index + 1,
        },
      }));
  }, [enrichedFeatures, search]);

  const allRankedLookup = useMemo(() => {
    const sorted = [...enrichedFeatures]
      .sort(
        (a, b) =>
          Number(b.properties.custom_score || 0) -
          Number(a.properties.custom_score || 0)
      )
      .map((feature, index) => ({
        name: feature.properties.neighborhood,
        custom_score: feature.properties.custom_score,
        rank: index + 1,
      }));

    const map = {};
    for (const item of sorted) {
      map[item.name] = item;
    }
    return map;
  }, [enrichedFeatures]);

  const selectedFeature = useMemo(() => {
    if (!enrichedFeatures.length) return null;
    return (
      enrichedFeatures.find((f) => f.properties.neighborhood === selectedName) ||
      enrichedFeatures[0]
    );
  }, [enrichedFeatures, selectedName]);

  const selectedDetails = useMemo(() => {
    if (!selectedFeature) return null;
    const name = selectedFeature.properties.neighborhood;
    return {
      ...selectedFeature.properties,
      rank: allRankedLookup[name]?.rank,
      custom_score: allRankedLookup[name]?.custom_score,
    };
  }, [selectedFeature, allRankedLookup]);

  const displayGeojson = useMemo(() => {
    if (!enrichedFeatures.length) return null;
    return {
      type: "FeatureCollection",
      features: enrichedFeatures,
    };
  }, [enrichedFeatures]);

  const handleSliderChange = (key, value) => {
    setWeights((prev) => ({
      ...prev,
      [key]: Number(value),
    }));
  };

  const resetWeights = () => {
    setWeights(DEFAULT_WEIGHTS);
  };

  const geoJsonStyle = (feature) => {
    const name = feature.properties.neighborhood;
    const currentScore =
      allRankedLookup[name]?.custom_score ?? feature.properties.custom_score ?? 0;
    const isSelected = name === selectedName;

    return {
      fillColor: getColor(Number(currentScore)),
      weight: isSelected ? 2.2 : 1.2,
      opacity: 1,
      color: isSelected ? "#1f2937" : "#7aa0ff",
      fillOpacity: isSelected ? 0.72 : 0.45,
    };
  };

  const onEachFeature = (feature, layer) => {
    const name = feature.properties.neighborhood;
    layerRefs.current[name] = layer;

    const score =
      allRankedLookup[name]?.custom_score ?? feature.properties.custom_score ?? 0;

    layer.bindTooltip(
      `${name}<br/>Custom score: ${formatScore(score)} / 100`,
      { sticky: true }
    );

    layer.on({
      click: () => {
        setSelectedName(name);
      },
      mouseover: () => {
        layer.setStyle({
          weight: 2.2,
          fillOpacity: 0.7,
        });
      },
      mouseout: () => {
        const isSelected = name === selectedName;
        layer.setStyle({
          weight: isSelected ? 2.2 : 1.2,
          fillOpacity: isSelected ? 0.72 : 0.45,
        });
      },
    });
  };

  return (
    <div
      style={{
        display: "grid",
        gridTemplateColumns: "320px 1fr 340px",
        height: "100vh",
        fontFamily:
          'Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif',
        background: "#f3f4f6",
      }}
    >
      <aside
        style={{
          background: "#f7f7f7",
          borderRight: "1px solid #ddd",
          overflowY: "auto",
          padding: 16,
        }}
      >
        <h1 style={{ margin: 0, fontSize: 28, fontWeight: 800 }}>Best Place to Live</h1>
        <div style={{ marginTop: 4, color: "#666", fontSize: 14 }}>
          Seattle — 94 neighborhoods — adjust to rerank
        </div>

        <div
          style={{
            marginTop: 20,
            fontSize: 12,
            fontWeight: 700,
            letterSpacing: 1.2,
            color: "#8a8a8a",
          }}
        >
          YOUR PRIORITIES
        </div>

        <div style={{ marginTop: 10 }}>
          {DIMENSIONS.map((dim) => (
            <div key={dim.key} style={{ marginBottom: 12 }}>
              <div
                style={{
                  display: "grid",
                  gridTemplateColumns: "22px 1fr 120px 24px",
                  alignItems: "center",
                  gap: 8,
                }}
              >
                <div style={{ fontSize: 16 }}>{dim.emoji}</div>
                <div style={{ fontSize: 14 }}>{dim.label}</div>
                <input
                  type="range"
                  min="0"
                  max="10"
                  step="1"
                  value={weights[dim.key]}
                  onChange={(e) => handleSliderChange(dim.key, e.target.value)}
                  style={{ width: "100%" }}
                />
                <div style={{ fontWeight: 700, fontSize: 14 }}>
                  {weights[dim.key]}
                </div>
              </div>
            </div>
          ))}
        </div>

        <div style={{ display: "flex", gap: 8, marginTop: 10 }}>
          <button
            onClick={resetWeights}
            style={{
              border: "1px solid #d1d5db",
              background: "white",
              borderRadius: 8,
              padding: "8px 12px",
              cursor: "pointer",
              fontWeight: 600,
            }}
          >
            Reset weights
          </button>
        </div>

        <div
          style={{
            marginTop: 24,
            paddingTop: 10,
            borderTop: "1px solid #ddd",
          }}
        >
          <div
            style={{
              fontSize: 12,
              fontWeight: 700,
              letterSpacing: 1.2,
              color: "#8a8a8a",
              marginBottom: 10,
            }}
          >
            NEIGHBORHOOD RANKING
          </div>

          <input
            type="text"
            placeholder="Search neighborhood"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            style={{
              width: "100%",
              marginBottom: 12,
              padding: "10px 12px",
              border: "1px solid #d1d5db",
              borderRadius: 10,
              outline: "none",
              fontSize: 14,
            }}
          />

          <div>
            {rankedFeatures.map((feature) => {
              const props = feature.properties;
              const active = props.neighborhood === selectedName;

              return (
                <button
                  key={props.neighborhood}
                  onClick={() => setSelectedName(props.neighborhood)}
                  style={{
                    width: "100%",
                    textAlign: "left",
                    padding: "10px 8px",
                    border: "none",
                    borderRadius: 10,
                    background: active ? "#e8eefc" : "transparent",
                    cursor: "pointer",
                    marginBottom: 4,
                  }}
                >
                  <div
                    style={{
                      display: "grid",
                      gridTemplateColumns: "22px 1fr 60px",
                      gap: 10,
                      alignItems: "center",
                    }}
                  >
                    <div style={{ color: "#999", fontSize: 13 }}>{props.rank}</div>
                    <div style={{ fontSize: 14, fontWeight: 600 }}>
                      {props.neighborhood}
                    </div>
                    <div style={{ textAlign: "right", fontWeight: 700 }}>
                      {formatScore(props.custom_score)}
                    </div>
                  </div>
                </button>
              );
            })}
          </div>
        </div>
      </aside>

      <main style={{ position: "relative" }}>
        <MapContainer
          center={SEATTLE_CENTER}
          zoom={11}
          zoomSnap={0.5}
          style={{ height: "100%", width: "100%" }}
        >
          <TileLayer url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" />
          {displayGeojson && (
            <>
              <GeoJSON
                key={JSON.stringify(weights)}
                data={displayGeojson}
                style={geoJsonStyle}
                onEachFeature={onEachFeature}
              />
              <FlyToNeighborhood
                selectedFeature={selectedFeature}
                layerRefs={layerRefs}
              />
            </>
          )}
        </MapContainer>

        <div
          style={{
            position: "absolute",
            top: 16,
            right: 16,
            background: "white",
            borderRadius: 12,
            padding: 12,
            boxShadow: "0 4px 18px rgba(0,0,0,0.12)",
            border: "1px solid #e5e7eb",
            width: 160,
            zIndex: 1000,
          }}
        >
          <div style={{ fontWeight: 700, marginBottom: 8, fontSize: 14 }}>
            Custom score
          </div>
          {[
            { color: "#2458e6", label: "80 - 100" },
            { color: "#5b83ee", label: "60 - 80" },
            { color: "#8faaf5", label: "40 - 60" },
            { color: "#d7e2ff", label: "0 - 40" },
          ].map((item) => (
            <div
              key={item.label}
              style={{
                display: "flex",
                alignItems: "center",
                gap: 8,
                marginBottom: 6,
                fontSize: 13,
              }}
            >
              <div
                style={{
                  width: 20,
                  height: 8,
                  borderRadius: 999,
                  background: item.color,
                }}
              />
              <div>{item.label}</div>
            </div>
          ))}
        </div>
      </main>

      <aside
        style={{
          background: "#f7f7f7",
          borderLeft: "1px solid #ddd",
          padding: 16,
          overflowY: "auto",
        }}
      >
        {selectedDetails ? (
          <div
            style={{
              background: "white",
              borderRadius: 16,
              padding: 16,
              boxShadow: "0 2px 12px rgba(0,0,0,0.06)",
              border: "1px solid #e5e7eb",
            }}
          >
            <div style={{ fontSize: 24, fontWeight: 800, marginBottom: 4 }}>
              {selectedDetails.neighborhood}
            </div>

            <div style={{ color: "#666", marginBottom: 16, lineHeight: 1.5 }}>
              Rank #{selectedDetails.rank} • Custom score:{" "}
              <strong>{formatScore(selectedDetails.custom_score)} / 100</strong>
              <br />
              Baseline score:{" "}
              <strong>{formatScore(selectedDetails.composite_score)} / 100</strong>
            </div>

            <div
              style={{
                background: "#f8fafc",
                border: "1px solid #e5e7eb",
                borderRadius: 12,
                padding: 12,
                marginBottom: 16,
              }}
            >
              <div style={{ fontWeight: 700, marginBottom: 8, fontSize: 14 }}>
                Housing details
              </div>
              <div style={{ fontSize: 14, color: "#374151", lineHeight: 1.7 }}>
                <div>
                  <strong>Affordability score:</strong>{" "}
                  {formatScore(selectedDetails.score_housing)}
                </div>
                <div>
                  <strong>ZHVI:</strong>{" "}
                  {formatRawValue("current_zhvi", selectedDetails.current_zhvi)}
                </div>
                <div>
                  <strong>YoY change:</strong>{" "}
                  {formatRawValue("yoy_change_pct", selectedDetails.yoy_change_pct)}
                </div>
                <div>
                  <strong>3-year trend:</strong>{" "}
                  {formatRawValue("trend_3yr_pct", selectedDetails.trend_3yr_pct)}
                </div>
              </div>
            </div>

            <div
              style={{
                fontSize: 12,
                fontWeight: 700,
                letterSpacing: 1.2,
                color: "#8a8a8a",
                marginTop: 18,
                marginBottom: 12,
              }}
            >
              ALL DIMENSIONS
            </div>

            <div style={{ display: "grid", gap: 14 }}>
              {DIMENSIONS.map((dim) => {
                const rawField = getRawField(dim.key);
                const rawLabel = getRawLabel(dim.key);

                return (
                  <div
                    key={dim.key}
                    style={{
                      border: "1px solid #e5e7eb",
                      borderRadius: 12,
                      padding: 12,
                      background: "#fafafa",
                    }}
                  >
                    <div
                      style={{
                        display: "flex",
                        justifyContent: "space-between",
                        alignItems: "center",
                        marginBottom: 8,
                        fontSize: 14,
                        fontWeight: 600,
                      }}
                    >
                      <div>
                        <span style={{ marginRight: 8 }}>{dim.emoji}</span>
                        {dim.label}
                      </div>
                      <div>{formatScore(selectedDetails[dim.key])} / 100</div>
                    </div>

                    <ScoreBar value={selectedDetails[dim.key] || 0} />

                    <div
                      style={{
                        marginTop: 8,
                        fontSize: 13,
                        color: "#4b5563",
                        lineHeight: 1.5,
                      }}
                    >
                      <strong>{rawLabel}:</strong>{" "}
                      {formatRawValue(rawField, selectedDetails[rawField])}
                    </div>

                    {dim.key === "score_housing" && (
                      <div
                        style={{
                          marginTop: 6,
                          fontSize: 12,
                          color: "#6b7280",
                        }}
                      >
                        Higher affordability score means lower housing cost.
                      </div>
                    )}

                    {dim.key === "score_transit" && (
                      <div
                        style={{
                          marginTop: 6,
                          fontSize: 12,
                          color: "#6b7280",
                        }}
                      >
                        Transit score is normalized from raw transit stop counts.
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          </div>
        ) : (
          <div style={{ color: "#666" }}>Select a neighborhood</div>
        )}
      </aside>
    </div>
  );
}