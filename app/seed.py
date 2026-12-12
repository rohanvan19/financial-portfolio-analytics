from datetime import date

import numpy as np
import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Asset, Holding, Price


DEMO_ASSETS = [
    ("AAPL", "Apple Inc.", "Technology", 12, 186.50, 190.20, 0.00035, 0.017),
    ("MSFT", "Microsoft Corp.", "Technology", 8, 408.00, 425.10, 0.00040, 0.014),
    ("NVDA", "NVIDIA Corp.", "Semiconductors", 10, 118.00, 132.40, 0.00065, 0.028),
    ("JPM", "JPMorgan Chase", "Financials", 14, 205.00, 214.80, 0.00025, 0.013),
    ("VOO", "Vanguard S&P 500 ETF", "ETF", 9, 486.00, 502.30, 0.00030, 0.009),
]
BENCHMARK = ("SPY", "SPDR S&P 500 ETF", "Benchmark", 0.00032, 0.010)


def seed_demo_data(db: Session) -> None:
    rng = np.random.default_rng(19)
    end = date.today()
    dates = [d.date() for d in pd.bdate_range(end=end, periods=252)]
    if db.scalar(select(Asset.id).limit(1)) is None:
        for symbol, name, sector, shares, cost, latest, drift, volatility in DEMO_ASSETS:
            asset = Asset(symbol=symbol, name=name, sector=sector)
            db.add(asset)
            db.flush()
            returns = rng.normal(drift, volatility, len(dates))
            path = np.exp(np.cumsum(returns))
            closes = latest * path / path[-1]
            db.add(Holding(asset_id=asset.id, shares=shares, average_cost=cost))
            db.add_all(
                Price(asset_id=asset.id, date=day, close=round(float(close), 2), source="demo")
                for day, close in zip(dates, closes)
            )

    # Also add the benchmark to databases created by earlier app versions.
    if db.scalar(select(Asset.id).where(Asset.symbol == "SPY")) is None:
        symbol, name, sector, drift, volatility = BENCHMARK
        benchmark = Asset(symbol=symbol, name=name, sector=sector)
        db.add(benchmark)
        db.flush()
        returns = rng.normal(drift, volatility, len(dates))
        path = np.exp(np.cumsum(returns))
        closes = 590 * path / path[-1]
        db.add_all(
            Price(asset_id=benchmark.id, date=day, close=round(float(close), 2), source="demo")
            for day, close in zip(dates, closes)
        )
    db.commit()
