# EpiCase

**Computational Epidemiology Platform for Surveillance Analytics**

EpiCase is a research-oriented computational epidemiology framework designed to study surveillance data reliability, signal emergence, data distortion, forecast robustness, and decision-aware interpretation. The platform leverages machine learning, time-series analysis, and robust statistical methods to provide actionable insights from epidemiological data.

> **Note**: This project focuses on classical ML and statistical approaches. It does not use LLMs, RAG, or agent-based frameworks.

---

## Current Implementation Status

### Layer 1: Surveillance & Data Reality 

The first analytical layer focuses on understanding the ground truth of surveillance data:

- **Rolling Baseline Trend**: Configurable rolling-mean smoother to extract underlying signal
- **Robust Anomaly Detection**: MAD-based z-score detection (threshold |z| ≥ 3) to identify unusual data points
- **Disease Fingerprint**: Automatic extraction of key metrics including peak week, volatility (CV), strongest weekly growth, and anomaly count
- **API Endpoint**: `/api/understanding` returns trend analysis, fingerprint, and detected anomalies

### Layer 2: Data Distortion & Bias (Planned)

Future layer to stress-test data quality under simulated distortions:

- Missing data simulation
- Noise injection
- Under-reporting scenarios
- API Endpoint: `/api/stress_test` (planned)

### Frontend Dashboard 

Interactive visualization built with:

- **React 18** with hooks-based state management
- **Vite** for fast development builds
- **Recharts** for time-series visualization
- State-level disease exploration with real-time API integration

---

## Architecture Overview

```
epicase/
├── backend/           # Flask analytics API
│   ├── app.py         # API endpoints and Layer-1 analytics
│   └── scripts/       # Data processing utilities
├── frontend/          # React visualization dashboard
│   └── src/
│       └── App.jsx    # Main dashboard component
└── data/
    └── standardized/  # Weekly aggregated datasets (versioned)
```

| Component | Technology | Purpose |
|-----------|------------|---------|
| Backend | Flask + Pandas + NumPy | Analytics API, data processing |
| Frontend | React + Vite + Recharts | Interactive visualization |
| Data Layer | CSV (standardized format) | Weekly disease case data |

---

## Data Source

COVID-19 state-wise surveillance data sourced from [covid19india.org](https://covid19india.org), converted into a standardized weekly format with the following schema:

| Column | Description |
|--------|-------------|
| `disease` | Disease identifier (e.g., `covid`) |
| `state` | Indian state code |
| `district` | District name (optional) |
| `week_start` | ISO date of week start |
| `cases` | Confirmed case count |

---

## How to Run

### Backend

```bash
cd backend
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

The API server starts at `http://127.0.0.1:8000`

### Frontend

```bash
cd frontend
npm install
npm run dev
```

The dashboard opens at `http://localhost:5173`

---

## API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/health` | GET | Service health check |
| `/api/locations` | GET | List available states and districts for a disease |
| `/api/timeseries` | GET | Raw weekly case time series for a location |
| `/api/understanding` | GET | Layer-1 analytics: trend, fingerprint, anomalies |

### Query Parameters

| Parameter | Required | Description |
|-----------|----------|-------------|
| `disease_key` | Yes | Disease identifier (e.g., `covid`) |
| `state` | Yes* | State code for timeseries/understanding |
| `district` | No | Optional district filter |
| `roll_weeks` | No | Rolling window size (default: 4, max: 12) |

---

## Research Focus

EpiCase prioritizes **reliability, robustness, and limits of epidemiological inference** over raw prediction accuracy. Key research questions:

1. **Data Reality**: How accurately does surveillance data reflect true disease burden?
2. **Signal vs. Noise**: When can we trust apparent patterns in case counts?
3. **Anomaly Interpretation**: What constitutes a meaningful deviation from baseline?
4. **Forecast Boundaries**: Under what conditions do predictions remain reliable?

---

## Roadmap

| Layer | Focus Area | Status |
|-------|------------|--------|
| 1 | Surveillance & Data Reality | ✅ Implemented |
| 2 | Data Distortion & Bias | 🔄 Planned |
| 3 | Signal Emergence Detection | 📋 Planned |
| 4 | Forecast Reliability Bounds | 📋 Planned |
| 5 | Decision-Aware Interpretability | 📋 Planned |

---

## Security Note

Credentials, API keys, environment variables, and local configuration files are intentionally excluded from version control via `.gitignore`. Environment-specific settings should be configured locally and never committed.

---

## License

Research and educational use. Contact for collaboration inquiries.
