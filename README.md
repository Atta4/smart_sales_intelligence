# Smart Sales Intelligence System
### End-to-End Sales Analytics with AI — Flask + PostgreSQL + Claude API

---

## Tech Stack
| Layer | Technology |
|-------|-----------|
| Backend | Python 3.10+ / Flask |
| Database | PostgreSQL (via SQLAlchemy + psycopg2) |
| Data Processing | Pandas, NumPy |
| Machine Learning | scikit-learn, SciPy |
| AI / NL→SQL | Anthropic Claude API |
| PDF Reports | ReportLab |
| Frontend | Vanilla JS + Chart.js (served by Flask) |

---

## Project Structure
```
smart_sales_intelligence/
├── run.py                          ← Entry point
├── requirements.txt
├── .env.example                    ← Copy to .env and fill in
├── app/
│   ├── __init__.py                 ← Flask app factory
│   ├── models/__init__.py          ← All SQLAlchemy models
│   ├── routes/
│   │   ├── auth.py                 ← JWT login/register
│   │   ├── ingestion.py            ← CSV upload + ETL
│   │   ├── analytics.py            ← KPIs, trends, segments
│   │   ├── ai_insights.py          ← Claude insights
│   │   ├── chatbot.py              ← NL→SQL chatbot
│   │   ├── anomaly.py              ← Anomaly detection
│   │   ├── prediction.py           ← Forecasting
│   │   ├── reports.py              ← PDF reports
│   │   └── dashboard.py            ← Summary endpoint
│   └── services/
│       ├── etl_service.py          ← CSV → schema detect → PostgreSQL
│       ├── analytics_service.py    ← Pandas analytics engine
│       ├── anomaly_service.py      ← Z-Score, IQR, Moving Avg
│       ├── prediction_service.py   ← scikit-learn forecasting
│       ├── ai_service.py           ← Claude API insights
│       ├── chatbot_service.py      ← NL→SQL via Claude
│       └── report_service.py       ← ReportLab PDF
├── frontend/
│   └── templates/index.html        ← Full SPA frontend
├── uploads/                        ← Uploaded CSVs
└── reports/                        ← Generated PDFs
```

---

## Setup & Run

### 1. PostgreSQL Setup
```sql
CREATE DATABASE smart_sales_db;
CREATE USER postgres WITH PASSWORD 'password';
GRANT ALL PRIVILEGES ON DATABASE smart_sales_db TO postgres;
```

### 2. Environment Variables
```bash
cp .env.example .env
# Edit .env and fill in:
# DATABASE_URL=postgresql://postgres:password@localhost:5432/smart_sales_db
# ANTHROPIC_API_KEY=sk-ant-your-key-here
# SECRET_KEY=any-random-string
```

### 3. Install Dependencies
```bash
pip install -r requirements.txt
```

### 4. Run the App
```bash
python run.py
```

Open browser: **http://localhost:5000**

Default login: `admin` / `admin123` (auto-created on first login)

---

## API Endpoints

### Auth
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/auth/register` | Register user |
| POST | `/api/auth/login` | Login, get JWT |
| GET | `/api/auth/me` | Current user |

### Ingestion
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/ingestion/preview` | Preview schema without loading |
| POST | `/api/ingestion/upload` | Upload CSV + run ETL |
| GET | `/api/ingestion/tables` | List all tables |
| DELETE | `/api/ingestion/tables/<name>` | Drop a table |
| GET | `/api/ingestion/logs` | ETL history |

### Analytics
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/analytics/<table>/kpis` | KPI summary |
| GET | `/api/analytics/<table>/trend` | Revenue over time |
| GET | `/api/analytics/<table>/top` | Top N by group |
| GET | `/api/analytics/<table>/regions` | Regional performance |
| GET | `/api/analytics/<table>/segments` | Customer segmentation |
| GET | `/api/analytics/<table>/correlation` | Correlation matrix |
| GET | `/api/analytics/<table>/stats` | Descriptive statistics |
| GET | `/api/analytics/<table>/data` | Paginated raw data |

### AI
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/ai/<table>/insights` | Generate Claude insights |
| POST | `/api/ai/<table>/recommendations` | Generate recommendations |
| GET | `/api/ai/<table>/insights` | Fetch saved insights |

### Chatbot
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/chatbot/ask` | NL question → SQL → answer |
| GET | `/api/chatbot/history` | Chat history |

### Anomaly Detection
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/anomaly/<table>/detect` | Run detection (zscore/iqr/moving_avg) |
| GET | `/api/anomaly/alerts` | Get stored alerts |
| PATCH | `/api/anomaly/alerts/<id>/resolve` | Mark alert resolved |

### Prediction
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/prediction/<table>/forecast` | Generate forecast (linear/moving_avg/exp_smoothing) |

### Reports
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/reports/generate` | Generate PDF report |
| GET | `/api/reports/download/<id>` | Download PDF |
| GET | `/api/reports/list` | Report history |

### Dashboard
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/dashboard/summary` | Overall system summary |

---

## CSV Upload Flow

1. Upload any CSV file
2. Backend auto-detects column types:
   - `text` → `VARCHAR` / `TEXT`
   - `int` / `float` → `INTEGER` / `DECIMAL`
   - `date` / `datetime` → `DATE` / `TIMESTAMP`
   - `bool` → `BOOLEAN`
3. Generates `CREATE TABLE` SQL dynamically
4. Cleans data (nulls, duplicates, normalization)
5. Bulk inserts into PostgreSQL via pandas `.to_sql()`
6. Registers table in `dynamic_tables` registry

---

## Features

- ✅ Any CSV → auto schema detection → PostgreSQL
- ✅ ETL pipeline with pandas (clean, normalize, deduplicate)
- ✅ Analytics: KPIs, trends, top-N, regions, segmentation, correlation
- ✅ Anomaly detection: Z-Score (scipy), IQR, Moving Average
- ✅ ML Forecasting: Linear Regression, Moving Average, Exponential Smoothing (scikit-learn)
- ✅ AI Insights: Claude generates business intelligence from your data
- ✅ NL Chatbot: Ask questions in English → Claude generates SQL → results returned
- ✅ PDF Reports: ReportLab generates professional reports
- ✅ JWT Authentication with role-based access (admin/analyst/business)
- ✅ Full REST API — can be integrated with Power BI or any BI tool
