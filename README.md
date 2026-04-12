# 🏙️ Best Place to Live – Data-Driven Neighborhood Ranking App

## 📖 Overview
This project is a data-driven web application that evaluates and ranks neighborhoods based on multiple factors such as **housing affordability, transit accessibility, and nearby amenities**.  

Users can adjust weights to reflect their personal preferences and explore how different neighborhoods perform across key livability metrics.

---

## Objective
This project demonstrates how **data science + geospatial analysis** can be used to support **real-world decision-making** in housing, urban planning, and consumer choice. The goal of this project are:

### Decision Support Tool
- Transforms complex datasets into a **clear, interpretable scoring system**
- Enables users to make **data-informed housing decisions** based on personal priorities

### Personalization & User-Centric Design
- Weight-based scoring allows users to **customize results dynamically**
- Reflects real-world trade-offs (e.g., affordability vs. accessibility vs. lifestyle)

### Urban & Market Insights
- Identifies high-performing and underperforming neighborhoods
- Can support:
  - Real estate analysis
  - City planning decisions
  - Investment strategies

### Transparency & Explainability
- Provides both **raw and normalized scores**
- Ensures users understand *why* a neighborhood ranks highly
- Aligns with best practices in **interpretable analytics**

### Scalability Potential
- Framework can be extended to:
  - Multiple cities
  - Additional variables (crime, schools, healthcare access)
  - Machine learning-based recommendation systems

---

## Key Features
- **Composite Scoring System**  
  Combines multiple factors into a single livability score

- **Custom Weight Slider (Planned / In Progress)**  
  Users can prioritize:
  - Housing affordability
  - Transit access
  - Amenities

- **Neighborhood-Level Analysis**  
  Uses GeoJSON data for detailed geographic insights

- **Raw + Normalized Metrics**  
  Transparent scoring system with both raw values and standardized scores

---

## Tech Stack

### Frontend
- React (Vite)
- JavaScript (ES6+)
- HTML / CSS

### Backend / Data Processing
- Python
- Pandas
- GeoJSON processing

### Data Sources
- Zillow (ZHVI – housing price proxy)
- Transit datasets
- Points of Interest (POI) data

---

## How It Works

### 1. Data Collection
- Gather housing, transit, and amenities data from multiple sources

### 2. Data Cleaning & Processing
- Normalize and clean datasets using Python
- Merge into master datasets:
  - `master_raw.csv`
  - `master_scores.csv`

### 3. Scoring System
- Each category is standardized
- Composite score is calculated based on weighted factors

### 4. Visualization
- Data is exported to GeoJSON
- Frontend renders interactive neighborhood insights

---

## Additional Documentation
- Frontend setup: see `frontend/README.md`

