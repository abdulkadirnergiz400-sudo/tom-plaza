"""Offline, long-only research simulation; no broker or network access."""
import csv
import math
from datetime import date
from pathlib import Path


def load_prices(path):
    path = Path(path)
    if path.stat().st_size > 5_000_000:
        raise ValueError('CSV too large')
    with path.open(encoding='utf-8-sig', newline='') as f:
        rows = [(date.fromisoformat(r['date']), float(r['close'])) for r in csv.DictReader(f)]
    if len(rows) < 3 or any(not math.isfinite(p) or p <= 0 for _, p in rows):
        raise ValueError('Invalid prices')
    if any(a[0] >= b[0] for a,b in zip(rows, rows[1:])):
        raise ValueError('Dates must be strictly increasing')
    return rows


def backtest(rows, *, capital=10000., window=20, fee_bps=10., max_drawdown=.15):
    if not (math.isfinite(capital) and capital > 0 and type(window) is int and 2 <= window < len(rows) and 0 <= fee_bps <= 1000 and 0 < max_drawdown <= 1):
        raise ValueError('Invalid parameters')
    if any(not math.isfinite(p) or p <= 0 for _,p in rows) or any(a[0]>=b[0] for a,b in zip(rows,rows[1:])):
        raise ValueError('Invalid series')
    cash, units, peak, worst, stopped = capital, 0., capital, 0., False
    trades, curve = [], []
    fee = fee_bps / 10000
    for i, (day, price) in enumerate(rows):
        equity = cash + units * price
        peak = max(peak, equity)
        if 1-equity/peak >= max_drawdown:
            stopped = True
        # Signal uses only closes available before execution day.
        target = not stopped and i >= window and rows[i-1][1] > sum(p for _,p in rows[i-window:i])/window
        if target and not units:
            units = cash / (price * (1+fee)); cash = 0.
            trades.append((str(day), 'BUY', price))
        elif not target and units:
            cash = units * price * (1-fee); units = 0.
            trades.append((str(day), 'SELL', price))
        equity = cash + units * price
        peak = max(peak, equity); worst = max(worst, 1-equity/peak)
        curve.append((str(day), equity))
    return dict(final_equity=equity, return_pct=100*(equity/capital-1), max_drawdown_pct=100*worst, risk_stopped=stopped, trades=trades, equity_curve=curve, simulated=True)
