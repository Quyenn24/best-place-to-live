# Frontend – Best Place to Live

This is the frontend application for the **Best Place to Live** project.  
It provides an interactive interface for exploring neighborhood-level data and livability scores.

---

## Tech Stack

- React (Vite)
- JavaScript (ES6+)
- HTML / CSS

---

## Features

- Display neighborhood-level data from GeoJSON
- Visualize composite livability scores
- Inspect raw vs normalized metrics (planned / in progress)
- Interactive weight sliders for user preferences (planned)

---

## Getting Started

### 1. Install dependencies
npm install 

### 2. Run development server
npm run dev
Vite will provide a local URL

---

## Data Integration

- This frontend consumes processed data from the backend pipeline:
    - master_raw.csv
    - master_scores.csv
    - neighborhoods_scored_full.geojson
Make sure the GeoJSON file is correctly placed and accessible by the frontend.

---

## Related
For full project details, see the main repository README