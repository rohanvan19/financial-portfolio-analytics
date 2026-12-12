# Financial Portfolio Analytics

A small financial technology project for exploring portfolio performance and market risk. It combines a Python API, a relational database, market price data, and an interactive dashboard.

The app starts with a sample portfolio and simulated price history, so it can be explored without configuring a market data account. From the dashboard, you can replace the sample history with adjusted daily prices from Yahoo Finance and compare the portfolio with the SPY S&P 500 ETF benchmark.

## What it does

- Stores portfolio assets, holdings, and daily prices in PostgreSQL. Local development can use SQLite.
- Provides portfolio valuation, cost basis, unrealized gain or loss, and holding allocation.
- Compares portfolio and SPY performance over dates present in both price series.
- Calculates annualized volatility, maximum drawdown, Sharpe ratio, and beta to SPY.
- Displays price source, market date, fetch time, and a freshness label for each holding.
- Provides REST endpoints through FastAPI, with interactive API documentation.

## Technology

- **Python** for the application and analytics
- **FastAPI** for the REST API
- **SQLAlchemy** for database access
- **PostgreSQL** for the Docker setup; **SQLite** for a simple local run
- **Pandas and NumPy** for working with price history and return calculations
- **Streamlit and Plotly** for the dashboard and charts
- **yfinance** for retrieving adjusted daily price history
- **Docker Compose** to run the app and database together

## Run with Docker

Install and start Docker Desktop, then run these commands from the project directory:

```bash
docker compose up --build
```

Open the dashboard and API documentation:

- Dashboard: [http://localhost:8501](http://localhost:8501)
- API docs: [http://localhost:8000/docs](http://localhost:8000/docs)
- API health: [http://localhost:8000/api/health](http://localhost:8000/api/health)

To stop the app, press `Ctrl+C` in the terminal. To start it in the background, use `docker compose up --build -d`; stop background containers with `docker compose down`.

The Docker setup stores PostgreSQL data in a named volume, so stopping the containers does not remove the database.

## Run locally with SQLite

Requires Python 3.11 or newer. In PowerShell, go to the project directory and install the dependencies:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Start the API in one terminal:

```powershell
uvicorn app.api:app --reload
```

Start the dashboard in a second terminal from the project directory, with the virtual environment activated:

```powershell
streamlit run dashboard.py
```

The API creates `portfolio.db` and seeds the sample portfolio on first startup. SQLite is the default for local development; no `.env` file is required.

## Using the dashboard

The initial prices are simulated sample data. To load adjusted daily history from Yahoo Finance, select **Refresh all + SPY** in the sidebar. The app reports the result for each ticker; a failed ticker keeps its previous data. A successful refresh replaces that ticker's previous price series and records the data source and fetch time.

Yahoo Finance data can be delayed or unavailable. The app is an educational demonstration, not an investment service or a source of trading advice.

## Analytics and assumptions

- Portfolio value is calculated from the sample holdings' share quantities and the latest available price for each asset.
- The performance comparison uses only dates where prices are available for both the portfolio and SPY. It rebases both series to `$10,000` on the first common date.
- The historical comparison holds the current share quantities constant. It does not model past trades, deposits, withdrawals, cash, fees, or taxes.
- Returns use daily simple returns. Annualized volatility and Sharpe use 252 trading days; Sharpe assumes a 0% risk-free rate.
- Beta is calculated as the sample covariance of portfolio and SPY daily returns divided by the variance of SPY daily returns.
- A Yahoo Finance price is labeled fresh when its market date is within four calendar days. Weekends and market holidays can affect this simple freshness rule.

These choices keep the demo understandable; results can differ from brokerage statements or analyses with different cash-flow, benchmark, or risk-free-rate assumptions.

## API routes

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/api/health` | Service health |
| `GET` | `/api/assets` | Portfolio assets and benchmark |
| `GET` | `/api/portfolio/summary` | Valuation, holdings, and portfolio risk summary |
| `GET` | `/api/portfolio/performance` | Daily portfolio value series |
| `GET` | `/api/portfolio/benchmark` | Portfolio and SPY performance and risk comparison |
| `POST` | `/api/market/refresh/{symbol}` | Refresh one holding or SPY price series |
| `POST` | `/api/market/refresh-all` | Refresh every holding and SPY; returns per-symbol results |

## Project structure

```text
app/
  api.py          FastAPI routes, ingestion, and analytics
  database.py     SQLAlchemy engine and session setup
  models.py       Asset, holding, and price tables
  seed.py         Sample portfolio, benchmark, and simulated history
dashboard.py      Streamlit dashboard
docker-compose.yml
Dockerfile
requirements.txt
```

## Possible next steps

- Add automated tests for analytics and API behavior.
- Add database migrations and CI checks.
- Support importing a user's own holdings and transactions.
- Add selectable analysis periods and additional benchmarks.
