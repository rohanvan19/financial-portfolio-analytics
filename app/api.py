from contextlib import asynccontextmanager
from datetime import date, datetime, timezone
import math

import pandas as pd
import yfinance as yf
from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy import DateTime, delete, inspect, select, text
from sqlalchemy.orm import Session, joinedload

from app.database import Base, engine, get_db, SessionLocal
from app.models import Asset, Holding, Price
from app.seed import seed_demo_data


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(bind=engine)
    # Additive migration for databases created before fetch provenance was recorded.
    if "fetched_at" not in {column["name"] for column in inspect(engine).get_columns("prices")}:
        timestamp_type = DateTime(timezone=True).compile(dialect=engine.dialect)
        with engine.begin() as connection:
            connection.execute(text(f"ALTER TABLE prices ADD COLUMN fetched_at {timestamp_type} NULL"))
    db = next(get_db())
    try:
        seed_demo_data(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title="Northstar Portfolio API",
    description="Market price ingestion and portfolio analytics for a sample investment portfolio.",
    version="1.0.0",
    lifespan=lifespan,
)


def _holdings(db: Session):
    return db.scalars(select(Holding).options(joinedload(Holding.asset))).unique().all()


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/portfolio/summary")
def portfolio_summary(db: Session = Depends(get_db)):
    holdings = _holdings(db)
    if not holdings:
        raise HTTPException(status_code=404, detail="Portfolio is empty")

    rows = []
    for holding in holdings:
        latest = db.scalar(
            select(Price).where(Price.asset_id == holding.asset_id).order_by(Price.date.desc()).limit(1)
        )
        if latest is None:
            continue
        value = holding.shares * latest.close
        cost = holding.shares * holding.average_cost
        rows.append({
            "symbol": holding.asset.symbol,
            "name": holding.asset.name,
            "sector": holding.asset.sector,
            "shares": holding.shares,
            "average_cost": holding.average_cost,
            "price": latest.close,
            "price_date": latest.date.isoformat(),
            "source": latest.source,
            "fetched_at": latest.fetched_at.isoformat() if latest.fetched_at else None,
            "freshness": _freshness(latest),
            "market_value": value,
            "cost_basis": cost,
            "gain_loss": value - cost,
            "return_pct": (value / cost - 1) * 100 if cost else 0,
        })
    total_value = sum(row["market_value"] for row in rows)
    total_cost = sum(row["cost_basis"] for row in rows)
    history = _performance(db)
    values = pd.Series([item["value"] for item in history], dtype=float)
    daily_returns = values.pct_change().dropna()
    volatility = float(daily_returns.std() * (252 ** 0.5) * 100) if len(daily_returns) > 1 else 0.0
    drawdown = values / values.cummax() - 1 if len(values) else pd.Series(dtype=float)
    max_drawdown = float(drawdown.min() * 100) if len(drawdown) else 0.0
    first_value = float(values.iloc[0]) if len(values) else total_value
    return {
        "as_of": max(row["price_date"] for row in rows),
        "market_value": total_value,
        "cost_basis": total_cost,
        "gain_loss": total_value - total_cost,
        "return_pct": (total_value / total_cost - 1) * 100 if total_cost else 0,
        "historical_return_pct": (total_value / first_value - 1) * 100 if first_value else 0,
        "annualized_volatility_pct": volatility,
        "max_drawdown_pct": max_drawdown,
        "prices": [{
            "symbol": row["symbol"],
            "date": row["price_date"],
            "source": row["source"],
            "fetched_at": row["fetched_at"],
            "freshness": row["freshness"],
        } for row in rows],
        "assets": rows,
    }


def _freshness(price: Price) -> str:
    if price.source == "demo":
        return "sample"
    age_days = (date.today() - price.date).days
    return "fresh" if age_days <= 4 else "stale"


def _performance(db: Session):
    holdings = _holdings(db)
    if not holdings:
        return []
    asset_ids = [h.asset_id for h in holdings]
    records = db.scalars(
        select(Price).where(Price.asset_id.in_(asset_ids)).order_by(Price.date)
    ).all()
    prices_by_date: dict[date, dict[int, float]] = {}
    for price in records:
        prices_by_date.setdefault(price.date, {})[price.asset_id] = price.close
    output = []
    for day, prices in sorted(prices_by_date.items()):
        if all(h.asset_id in prices for h in holdings):
            output.append({
                "date": day.isoformat(),
                "value": round(sum(h.shares * prices[h.asset_id] for h in holdings), 2),
            })
    return output


@app.get("/api/portfolio/performance")
def portfolio_performance(db: Session = Depends(get_db)):
    return _performance(db)


@app.get("/api/portfolio/benchmark")
def portfolio_benchmark(db: Session = Depends(get_db)):
    portfolio = {row["date"]: row["value"] for row in _performance(db)}
    benchmark = db.scalar(select(Asset).where(Asset.symbol == "SPY"))
    if benchmark is None:
        raise HTTPException(status_code=404, detail="SPY benchmark data is not initialized")
    benchmark_prices = db.scalars(
        select(Price).where(Price.asset_id == benchmark.id).order_by(Price.date)
    ).all()
    spy = {price.date.isoformat(): price.close for price in benchmark_prices}
    common_dates = sorted(portfolio.keys() & spy.keys())
    if len(common_dates) < 3:
        raise HTTPException(status_code=422, detail="At least three common daily prices are required")

    p = pd.Series([portfolio[day] for day in common_dates], index=common_dates, dtype=float)
    b = pd.Series([spy[day] for day in common_dates], index=common_dates, dtype=float)
    p_returns = p.pct_change().dropna()
    b_returns = b.pct_change().dropna()
    aligned = pd.concat([p_returns.rename("portfolio"), b_returns.rename("benchmark")], axis=1).dropna()
    risk_free_daily = (1 + 0.0) ** (1 / 252) - 1
    excess_daily = aligned["portfolio"] - risk_free_daily
    sharpe = float(excess_daily.mean() / aligned["portfolio"].std() * math.sqrt(252)) if len(aligned) > 1 and aligned["portfolio"].std() else 0.0
    beta = float(aligned["portfolio"].cov(aligned["benchmark"]) / aligned["benchmark"].var()) if len(aligned) > 1 and aligned["benchmark"].var() else 0.0
    p_growth = p / p.iloc[0] * 10_000
    b_growth = b / b.iloc[0] * 10_000
    p_dd = p / p.cummax() - 1
    b_dd = b / b.cummax() - 1
    return {
        "start_date": common_dates[0],
        "end_date": common_dates[-1],
        "observations": len(common_dates),
        "benchmark_source": benchmark_prices[-1].source if benchmark_prices else "unknown",
        "benchmark_fetched_at": benchmark_prices[-1].fetched_at.isoformat() if benchmark_prices and benchmark_prices[-1].fetched_at else None,
        "benchmark_freshness": _freshness(benchmark_prices[-1]) if benchmark_prices else "missing",
        "portfolio_return_pct": float((p.iloc[-1] / p.iloc[0] - 1) * 100),
        "benchmark_return_pct": float((b.iloc[-1] / b.iloc[0] - 1) * 100),
        "excess_return_pct": float(((p.iloc[-1] / p.iloc[0] - 1) - (b.iloc[-1] / b.iloc[0] - 1)) * 100),
        "portfolio_volatility_pct": float(p_returns.std() * math.sqrt(252) * 100),
        "benchmark_volatility_pct": float(b_returns.std() * math.sqrt(252) * 100),
        "sharpe_ratio": sharpe,
        "beta": beta,
        "portfolio_max_drawdown_pct": float(p_dd.min() * 100),
        "benchmark_max_drawdown_pct": float(b_dd.min() * 100),
        "series": [
            {"date": day, "portfolio": round(float(p_growth.loc[day]), 2), "benchmark": round(float(b_growth.loc[day]), 2)}
            for day in common_dates
        ],
    }


def _refresh_asset(asset: Asset) -> int:
    try:
        history = yf.Ticker(asset.symbol).history(period="1y", auto_adjust=True)
    except Exception as exc:
        raise RuntimeError(f"Market data provider failed: {exc}") from exc
    if history.empty or "Close" not in history:
        raise RuntimeError(f"No market data returned for {asset.symbol}")

    fetched_at = datetime.now(timezone.utc)
    prices = []
    for timestamp, close in history["Close"].dropna().items():
        if not math.isfinite(float(close)) or float(close) <= 0:
            continue
        day = timestamp.date()
        prices.append(Price(asset_id=asset.id, date=day, close=float(close), source="yahoo_finance", fetched_at=fetched_at))
    if not prices:
        raise RuntimeError(f"No valid closing prices returned for {asset.symbol}")
    # Replace the old series so sample weekdays and live exchange sessions are not mixed.
    with SessionLocal.begin() as write_db:
        write_db.execute(delete(Price).where(Price.asset_id == asset.id))
        write_db.add_all(prices)
    return len(prices)


@app.post("/api/market/refresh/{symbol}")
def refresh_market_data(symbol: str, db: Session = Depends(get_db)):
    symbol = symbol.upper().strip()
    asset = db.scalar(select(Asset).where(Asset.symbol == symbol))
    if asset is None:
        raise HTTPException(status_code=404, detail=f"{symbol} is not in this portfolio or benchmark")
    try:
        updated = _refresh_asset(asset)
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return {"symbol": symbol, "rows_updated": updated, "source": "Yahoo Finance", "fetched_at": datetime.now(timezone.utc).isoformat()}


@app.post("/api/market/refresh-all")
def refresh_all_market_data(db: Session = Depends(get_db)):
    assets = db.scalars(select(Asset).order_by(Asset.symbol)).all()
    results = []
    for asset in assets:
        try:
            count = _refresh_asset(asset)
            results.append({"symbol": asset.symbol, "rows_updated": count, "status": "updated"})
        except RuntimeError as exc:
            results.append({"symbol": asset.symbol, "rows_updated": 0, "status": "failed", "error": str(exc)})
    succeeded = sum(result["status"] == "updated" for result in results)
    return {
        "source": "Yahoo Finance",
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "updated_assets": succeeded,
        "total_assets": len(assets),
        "results": results,
    }


@app.get("/api/assets")
def list_assets(db: Session = Depends(get_db)):
    return [
        {"symbol": asset.symbol, "name": asset.name, "sector": asset.sector, "benchmark": asset.symbol == "SPY"}
        for asset in db.scalars(select(Asset).order_by(Asset.symbol)).all()
    ]
